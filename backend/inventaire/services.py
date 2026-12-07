"""
Logique métier de PAOSITRA SMART ASSET (Mois 2).

Toutes les règles sensibles vivent ICI, jamais dans les vues ni dans l'admin :
- entrée en stock (individualisé / consommable) ;
- workflow du Bon de Sortie, ligne par ligne :
      Demande -> Choix du validateur par le DSID -> Décision DG/DGA/Directeur DSID -> Sortie physique CAME ;
- stock réservé / stock disponible pour autorisation ;
- sortie physique (seule opération qui diminue réellement le stock).

Chaque fonction qui écrit en base le fait dans UNE transaction : soit tout
réussit, soit rien n'est écrit. Les vérifications se font AVANT les écritures.
"""

import csv
import io
from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from .justificatifs import generer_justificatif_reparation
from .models import (
    Article, BonSortie, Entite, Entree, Intervient, LigneBSortie, LigneEntree,
    LigneSortie, Mouvement, ProblemeReparation, Reparation, SolutionReparation,
    Sortie, TypeArticle, Utilisateur,
)

import logging

logger = logging.getLogger(__name__)

# Rôles des étapes du workflow. Le choix DSID et la décision de l'autorité
# exigent le rôle exact : un administrateur ne peut pas se substituer à eux.
ROLES_SOUMISSION = {'demandeur', 'agent_direction'}
ROLES_CHOIX_AUTORITE = {'agent_dsid'}
ROLES_AUTORISATION = {'dg', 'dga', 'directeur_dsid'}
ROLES_SORTIE = {'agent_came'}
# La réception physique d'une entrée est confirmée par le CAME.
ROLES_RECEPTION = {'agent_came'}
# L'import CSV suit la règle de saisie des entrées : agent DSID et CAME.
ROLES_IMPORT_ENTREE = {'agent_dsid', 'agent_came'}
# Les actions de réparation sont réservées à l'agent de maintenance (pas au CAME).
ROLES_MAINTENANCE = {'agent_maintenance'}
# Envoi en réparation : CAME (stock CAME ou article détenu) et demandeur (article
# de son entité). L'agent de maintenance ne crée pas de dossier : il le suit et le clôture.
ROLES_ENVOI_REPARATION = {'agent_came', 'demandeur'}


def _verifier_role(utilisateur, roles_autorises, action):
    if not utilisateur.actif:
        raise PermissionDenied("Compte désactivé.")
    if utilisateur.is_superuser or utilisateur.role == 'admin' or utilisateur.role in roles_autorises:
        return
    raise PermissionDenied(f"Votre rôle ne permet pas de {action}.")


def _verifier_role_strict(utilisateur, roles_autorises, action):
    """Exige exactement l'un des rôles autorisés, sans passe-droit administrateur."""
    if not utilisateur.actif:
        raise PermissionDenied("Compte désactivé.")
    if utilisateur.role in roles_autorises:
        return
    raise PermissionDenied(f"Votre rôle ne permet pas de {action}.")


def _verifier_administrateur(utilisateur, action):
    if not utilisateur.actif:
        raise PermissionDenied("Compte désactivé.")
    if utilisateur.role == 'admin':
        return
    raise PermissionDenied(f"Votre rôle ne permet pas de {action}.")


def _verrouiller_type(type_article):
    """Relit le type en base avec un verrou : sérialise les opérations de stock concurrentes."""
    return TypeArticle.objects.select_for_update().get(pk=type_article.pk)


# ---------------------------------------------------------------------------
# STOCK
# ---------------------------------------------------------------------------

def stock_disponible(type_article: TypeArticle) -> int:
    """Stock PHYSIQUE du type (TypeArticle.quantite_stock)."""
    return type_article.quantite_stock


def stock_reserve(type_article: TypeArticle) -> int:
    """Stock autorisé restant à remettre, après déduction des sorties partielles."""
    total = 0
    lignes = LigneBSortie.objects.filter(
        type_article=type_article,
        etat_ligne__in=('autorisee', 'validee', 'partiellement_sortie'),
    ).prefetch_related('lignes_sortie')
    for ligne in lignes:
        autorise = ligne.quantite_autorisee or ligne.quantite_validee or 0
        deja_livre = sum(ls.quantite_livree for ls in ligne.lignes_sortie.all())
        total += max(0, autorise - deja_livre)
    return total


def stock_disponible_pour_autorisation(type_article: TypeArticle) -> int:
    """Stock physique - stock réservé : ce que le DSID peut encore autoriser."""
    return type_article.quantite_stock - stock_reserve(type_article)


# ---------------------------------------------------------------------------
# ENTRÉES
# ---------------------------------------------------------------------------

def _preparer_identites(type_article, quantite, articles):
    """Valide les références reçues et génère automatiquement le QR code à partir de la référence."""
    articles = list(articles or [])
    if not type_article.gestion_individuelle:
        if articles:
            raise ValidationError(
                f"'{type_article}' est géré en quantité : aucune référence individuelle n'est attendue."
            )
        return []

    if len(articles) != quantite:
        raise ValidationError(
            f"Pour '{type_article}', indiquez la référence unique de chacun des "
            f"{quantite} exemplaire(s) reçu(s) ({len(articles)} fourni(s))."
        )

    identites = []
    references_vues = set()
    series_vues = set()
    for index, article in enumerate(articles, start=1):
        if not isinstance(article, dict):
            raise ValidationError(f"Identité invalide pour l'exemplaire n°{index}.")
        reference = (article.get('ref_article') or '').strip()
        num_serie = (article.get('num_serie') or '').strip()

        if not reference:
            raise ValidationError(
                f"Exemplaire n°{index} de '{type_article}' : la référence unique est obligatoire."
            )

        cle_ref = reference.casefold()
        if cle_ref in references_vues:
            raise ValidationError(f"Référence en double dans cette réception : '{reference}'.")
        if Article.objects.filter(ref_article__iexact=reference).exists():
            raise ValidationError(f"La référence '{reference}' existe déjà.")
        if Article.objects.filter(qr_code__iexact=reference).exists():
            raise ValidationError(
                f"Un code QR identique à la référence '{reference}' existe déjà."
            )

        if num_serie:
            cle_serie = num_serie.casefold()
            if cle_serie in series_vues:
                raise ValidationError(f"Numéro de série en double dans cette réception : '{num_serie}'.")
            if Article.objects.filter(num_serie__iexact=num_serie).exists():
                raise ValidationError(f"Le numéro de série '{num_serie}' existe déjà.")
            series_vues.add(cle_serie)

        references_vues.add(cle_ref)
        identites.append({
            'ref_article': reference,
            'qr_code': reference,
            'num_serie': num_serie or None,
        })
    return identites


def _crediter_reception(ligne, quantite, utilisateur, nom_agent='', identites=None):
    """Crée le stock, les articles et les mouvements d'une quantité reçue. À appeler dans une transaction."""
    type_verrouille = _verrouiller_type(ligne.type_article)
    ligne.quantite_recue = quantite
    ligne.save(update_fields=['quantite_recue'])

    type_verrouille.quantite_stock += quantite
    type_verrouille.save(update_fields=['quantite_stock'])

    if type_verrouille.gestion_individuelle:
        articles_crees = []
        for i in range(quantite):
            identite = (identites or [])[i] if identites else None
            ref_article = (
                identite['ref_article']
                if identite
                else f"{ligne.entree.ref_entree}-{type_verrouille.id}-{i + 1:03d}"
            )
            qr_code = ref_article
            article = Article.objects.create(
                ref_article=ref_article,
                qr_code=qr_code,
                num_serie=identite['num_serie'] if identite else None,
                type_article=type_verrouille,
                ligne_entree=ligne,
            )
            Mouvement.objects.create(
                type_mouvement='entree',
                article=article,
                utilisateur=utilisateur,
                utilisateur_nom_saisi=nom_agent or utilisateur.get_full_name() or 'Nom non renseigné',
                utilisateur_role_saisi=utilisateur.get_role_display(),
                operation_ref=f"ENT-{ligne.entree.ref_entree}-L{ligne.id}",
            )
            articles_crees.append(article)
        return type_verrouille, articles_crees

    Mouvement.objects.create(
        type_mouvement='entree',
        type_article=type_verrouille,
        quantite=quantite,
        utilisateur=utilisateur,
        utilisateur_nom_saisi=nom_agent or utilisateur.get_full_name() or 'Nom non renseigné',
        utilisateur_role_saisi=utilisateur.get_role_display(),
        operation_ref=f"ENT-{ligne.entree.ref_entree}-L{ligne.id}",
    )
    return type_verrouille, []


def generer_qr_retroactifs(dry_run=False):
    """Génère automatiquement le QR code (égal à ref_article) pour les articles
    individualisés qui n'en possèdent pas encore, sans écraser les QR existants.
    """
    rapport = {
        'dry_run': bool(dry_run),
        'traites': 0,
        'generes': 0,
        'deja_presents': 0,
        'ignores_non_individuels': 0,
        'articles_generes': [],
        'anomalies': [],
        'conflits': [],
    }

    with transaction.atomic():
        articles = list(
            Article.objects.select_for_update(of=('self',))
            .select_related('type_article')
            .order_by('id')
        )
        qr_existants = {
            (a.qr_code or '').strip().casefold()
            for a in articles
            if (a.qr_code or '').strip()
        }

        for article in articles:
            rapport['traites'] += 1
            if not article.type_article.gestion_individuelle:
                rapport['ignores_non_individuels'] += 1
                continue

            qr_actuel = (article.qr_code or '').strip()
            if qr_actuel:
                rapport['deja_presents'] += 1
                continue

            ref = (article.ref_article or '').strip()
            if not ref:
                rapport['anomalies'].append({
                    'article_id': article.id,
                    'raison': "Référence d'article manquante : QR non généré.",
                })
                continue

            cle = ref.casefold()
            if cle in qr_existants:
                rapport['conflits'].append({
                    'article_id': article.id,
                    'ref_article': ref,
                    'raison': f"Le code QR « {ref} » est déjà attribué à un autre article.",
                })
                continue

            if not dry_run:
                article.qr_code = ref
                article.save(update_fields=['qr_code'])
            qr_existants.add(cle)
            rapport['generes'] += 1
            rapport['articles_generes'].append({
                'id': article.id,
                'ref_article': ref,
                'qr_code': ref,
            })

        if dry_run:
            transaction.set_rollback(True)

    return rapport


def ajouter_ligne_entree_en_attente(entree, type_article: TypeArticle, quantite: int):
    """Enregistre une ligne théorique : le stock ne change qu'à la confirmation CAME."""
    if quantite <= 0:
        raise ValidationError("La quantité doit être strictement positive.")

    with transaction.atomic():
        entree_db = Entree.objects.select_for_update().get(pk=entree.pk)
        if entree_db.statut != 'en_attente_reception':
            raise ValidationError(
                "Cette entrée a déjà été réceptionnée : créez une nouvelle entrée pour un complément."
            )
        return LigneEntree.objects.create(
            entree=entree_db, type_article=type_article, quantite=quantite,
        )


def confirmer_reception_entree(entree, utilisateur, receptions, nom_agent=''):
    """Le CAME confirme, ligne par ligne, les quantités physiquement reçues.

    receptions = {id_ligne_entree: quantite_recue}
    Seules les quantités reçues entrent en stock et créent les mouvements.
    """
    _verifier_role(utilisateur, ROLES_RECEPTION, "confirmer la réception physique d'une entrée")
    saisies = {}
    for cle, valeur in (receptions or {}).items():
        if isinstance(valeur, dict):
            saisies[int(cle)] = {
                'quantite_recue': int(valeur.get('quantite_recue', 0)),
                'articles': valeur.get('articles') or [],
            }
        else:
            saisies[int(cle)] = {'quantite_recue': int(valeur), 'articles': []}

    with transaction.atomic():
        entree_db = Entree.objects.select_for_update().get(pk=entree.pk)
        if entree_db.statut != 'en_attente_reception':
            raise ValidationError("La réception de cette entrée a déjà été confirmée.")

        lignes = list(
            entree_db.lignes.select_for_update().select_related('type_article').order_by('id')
        )
        if not lignes:
            raise ValidationError("Aucune ligne à réceptionner sur cette entrée.")

        inconnues = set(saisies) - {ligne.id for ligne in lignes}
        if inconnues:
            raise ValidationError(f"Ligne(s) inconnue(s) : {sorted(inconnues)}.")

        plan = []
        for ligne in lignes:
            if ligne.id not in saisies:
                raise ValidationError(
                    f"Indiquez la quantité reçue pour '{ligne.type_article}'."
                )
            saisie = saisies[ligne.id]
            recue = saisie['quantite_recue']
            if recue < 0 or recue > ligne.quantite:
                raise ValidationError(
                    f"Quantité reçue invalide pour '{ligne.type_article}' : {recue} "
                    f"(entre 0 et {ligne.quantite})."
                )
            identites = _preparer_identites(
                ligne.type_article, recue, saisie['articles']
            )
            plan.append((ligne, recue, identites))

        if sum(recue for _, recue, _ in plan) <= 0:
            raise ValidationError(
                "Aucune quantité reçue : la réception ne peut pas être confirmée."
            )

        for ligne, recue, identites in plan:
            if recue == 0:
                ligne.quantite_recue = 0
                ligne.save(update_fields=['quantite_recue'])
            else:
                _crediter_reception(ligne, recue, utilisateur, nom_agent, identites)

        entree_db.statut = 'receptionnee'
        entree_db.reception_confirmee_par = utilisateur
        entree_db.reception_confirmee_le = timezone.now()
        entree_db.save(update_fields=['statut', 'reception_confirmee_par', 'reception_confirmee_le'])

    return entree_db


def enregistrer_ligne_entree(entree, type_article: TypeArticle, quantite: int, utilisateur, nom_agent=''):
    """Réception immédiate (tests et scripts) : équivaut à une ligne créée puis confirmée."""
    if quantite <= 0:
        raise ValidationError("La quantité doit être strictement positive.")

    with transaction.atomic():
        ligne = LigneEntree.objects.create(entree=entree, type_article=type_article, quantite=quantite)
        type_verrouille, articles = _crediter_reception(ligne, quantite, utilisateur, nom_agent)
        entree_db = Entree.objects.select_for_update().get(pk=entree.pk)
        entree_db.statut = 'receptionnee'
        entree_db.reception_confirmee_par = utilisateur
        entree_db.reception_confirmee_le = timezone.now()
        entree_db.save(update_fields=['statut', 'reception_confirmee_par', 'reception_confirmee_le'])
        type_article.quantite_stock = type_verrouille.quantite_stock
        return ligne, articles


# ---------------------------------------------------------------------------
# IMPORT CSV DES ENTRÉES
# ---------------------------------------------------------------------------

IMPORT_CSV_TAILLE_MAX = 2 * 1024 * 1024
IMPORT_CSV_LIGNES_MAX = 2000
IMPORT_CSV_COLONNES = ('type_article', 'ref_article', 'qr_code', 'num_serie', 'quantite')


def _lire_lignes_csv(fichier):
    """Décode et découpe le fichier importé ; refuse taille, encodage ou en-têtes invalides."""
    if fichier is None:
        raise ValidationError("Choisissez le fichier CSV à importer.")
    try:
        fichier.seek(0)
        contenu = fichier.read()
    except (AttributeError, OSError):
        raise ValidationError("Le fichier CSV est illisible.")
    if len(contenu) > IMPORT_CSV_TAILLE_MAX:
        raise ValidationError("Fichier trop volumineux : 2 Mo maximum.")
    try:
        texte = contenu.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValidationError(
            "Le fichier doit être enregistré en UTF-8 (dans Excel : « CSV UTF-8 »)."
        )
    if not texte.strip():
        raise ValidationError("Le fichier CSV est vide.")

    premiere_ligne = texte.splitlines()[0]
    try:
        separateur = csv.Sniffer().sniff(premiere_ligne, delimiters=';,').delimiter
    except csv.Error:
        separateur = ';'

    lignes = list(csv.reader(io.StringIO(texte), delimiter=separateur))
    entete = [cellule.strip().lower() for cellule in lignes[0]]
    if 'type_article' not in entete:
        raise ValidationError(
            "Colonne obligatoire manquante dans l'en-tête : type_article."
        )
    inconnues = [colonne for colonne in entete if colonne and colonne not in IMPORT_CSV_COLONNES]
    if inconnues:
        raise ValidationError(
            "Colonne(s) inconnue(s) : " + ', '.join(inconnues)
            + ". Colonnes attendues : " + ', '.join(IMPORT_CSV_COLONNES) + "."
        )
    return entete, lignes[1:]


def _index_types_article():
    index = {}
    for type_article in TypeArticle.objects.select_related('categorie'):
        index.setdefault(type_article.nom_type_article.strip().casefold(), []).append(type_article)
    return index


def _resoudre_type_article(valeur, index):
    libelle = (valeur or '').strip()
    if not libelle:
        return None, "Le type d'article est obligatoire."
    if libelle.endswith(')') and '(' in libelle:
        nom, _, categorie = libelle.rpartition('(')
        candidats = [
            type_article
            for type_article in index.get(nom.strip().casefold(), [])
            if type_article.categorie.nom_categorie.strip().casefold()
            == categorie[:-1].strip().casefold()
        ]
    else:
        candidats = index.get(libelle.casefold(), [])
    if len(candidats) == 1:
        return candidats[0], None
    if candidats:
        return None, (
            f"Plusieurs types portent le nom « {libelle} » : "
            f"précisez « {libelle} (catégorie) »."
        )
    return None, f"Type d'article inconnu : « {libelle} »."


def analyser_import_csv(fichier):
    """Contrôle un CSV d'exemplaires reçus, sans rien écrire.

    Renvoie (groupes, rapport) :
    - groupes : liste ordonnée {type_article, quantite, identites} prête pour la réception ;
    - rapport : {lignes, valide, types, erreurs}.
    """
    entete, lignes = _lire_lignes_csv(fichier)
    if len(lignes) > IMPORT_CSV_LIGNES_MAX:
        raise ValidationError(f"Le fichier dépasse {IMPORT_CSV_LIGNES_MAX} lignes.")
    index_types = _index_types_article()
    positions = {colonne: entete.index(colonne) for colonne in IMPORT_CSV_COLONNES if colonne in entete}

    def valeur(ligne, colonne):
        position = positions.get(colonne)
        if position is None or position >= len(ligne):
            return ''
        return ligne[position].strip()

    erreurs = []
    groupes = {}
    ordre = []
    references = {}
    num_series = {}
    lignes_utiles = 0

    for numero, ligne in enumerate(lignes, start=2):
        if not any(cellule.strip() for cellule in ligne):
            continue
        lignes_utiles += 1

        def ajouter_erreur(colonne, message):
            erreurs.append({'ligne': numero, 'colonne': colonne, 'message': message})

        type_article, erreur = _resoudre_type_article(valeur(ligne, 'type_article'), index_types)
        if erreur:
            ajouter_erreur('type_article', erreur)
            continue

        reference = valeur(ligne, 'ref_article')
        qr_code = valeur(ligne, 'qr_code')
        num_serie = valeur(ligne, 'num_serie')
        quantite_brute = valeur(ligne, 'quantite')

        if len(reference) > 150:
            ajouter_erreur('ref_article', "Référence trop longue (150 caractères maximum).")
            continue
        if len(qr_code) > 255:
            ajouter_erreur('qr_code', "Code QR trop long (255 caractères maximum).")
            continue
        if len(num_serie) > 150:
            ajouter_erreur('num_serie', "Numéro de série trop long (150 caractères maximum).")
            continue

        if quantite_brute:
            try:
                quantite_ligne = int(quantite_brute)
            except ValueError:
                ajouter_erreur('quantite', f"Quantité invalide : « {quantite_brute} ».")
                continue
            if quantite_ligne < 1:
                ajouter_erreur('quantite', "La quantité doit être au moins 1.")
                continue
        else:
            quantite_ligne = 1

        if type_article.gestion_individuelle:
            if quantite_ligne != 1:
                ajouter_erreur(
                    'quantite',
                    f"« {type_article} » est géré individuellement : une ligne par exemplaire "
                    "(quantité 1).",
                )
                continue
            if not reference:
                ajouter_erreur(
                    'ref_article',
                    "La référence unique de l'exemplaire est obligatoire (le QR est généré automatiquement).",
                )
                continue
            cle_ref = reference.casefold()
            if cle_ref in references:
                ajouter_erreur(
                    'ref_article',
                    f"Référence « {reference} » déjà présente ligne {references[cle_ref]['ligne']}.",
                )
                continue
            if num_serie:
                cle_serie = num_serie.casefold()
                if cle_serie in num_series:
                    ajouter_erreur(
                        'num_serie',
                        f"Numéro de série « {num_serie} » déjà présent ligne {num_series[cle_serie]['ligne']}.",
                    )
                    continue
                num_series[cle_serie] = {'ligne': numero, 'valeur': num_serie}
            references[cle_ref] = {'ligne': numero, 'valeur': reference}
            # Le QR code est toujours généré automatiquement à partir de la référence.
            identite = {'ref_article': reference, 'qr_code': reference, 'num_serie': num_serie}
        else:
            if reference or qr_code or num_serie:
                ajouter_erreur(
                    'ref_article',
                    f"« {type_article} » n'est pas géré individuellement : "
                    "renseignez uniquement la quantité.",
                )
                continue
            identite = None

        if type_article.id not in groupes:
            groupes[type_article.id] = {
                'type_article': type_article,
                'quantite': 0,
                'identites': [],
            }
            ordre.append(type_article.id)
        groupes[type_article.id]['quantite'] += quantite_ligne
        if identite:
            groupes[type_article.id]['identites'].append(identite)

    if lignes_utiles == 0:
        raise ValidationError("Le fichier ne contient aucune ligne de données.")

    if references:
        for ref_existante in Article.objects.values_list('ref_article', flat=True):
            cle = (ref_existante or '').strip().casefold()
            if cle in references:
                info = references[cle]
                erreurs.append({
                    'ligne': info['ligne'],
                    'colonne': 'ref_article',
                    'message': f"La référence « {info['valeur']} » existe déjà dans le stock.",
                })
        for qr_existant in Article.objects.filter(qr_code__isnull=False).exclude(qr_code='').values_list('qr_code', flat=True):
            cle = qr_existant.strip().casefold()
            if cle in references:
                info = references[cle]
                erreurs.append({
                    'ligne': info['ligne'],
                    'colonne': 'ref_article',
                    'message': f"Un code QR correspondant à « {info['valeur']} » existe déjà dans le stock.",
                })
    if num_series:
        for serie_existante in Article.objects.filter(num_serie__isnull=False).exclude(num_serie='').values_list('num_serie', flat=True):
            cle = serie_existante.strip().casefold()
            if cle in num_series:
                info = num_series[cle]
                erreurs.append({
                    'ligne': info['ligne'],
                    'colonne': 'num_serie',
                    'message': f"Le numéro de série « {info['valeur']} » existe déjà dans le stock.",
                })

    erreurs.sort(key=lambda erreur: erreur['ligne'])
    rapport = {
        'lignes': lignes_utiles,
        'valide': not erreurs,
        'types': [
            {
                'type_article': groupes[type_id]['type_article'].nom_type_article,
                'gestion_individuelle': groupes[type_id]['type_article'].gestion_individuelle,
                'quantite': groupes[type_id]['quantite'],
            }
            for type_id in ordre
        ],
        'erreurs': erreurs,
    }
    return [groupes[type_id] for type_id in ordre], rapport


def importer_reception_csv(*, fichier, utilisateur, ref_entree, date_entree, origine,
                           fournisseur=None, nom_agent='', verifier_seulement=False):
    """Importe un CSV d'exemplaires reçus dans une nouvelle entrée.

    Mêmes règles que la saisie manuelle : une ligne par type d'article, stock
    crédité à la confirmation CAME. Un agent DSID peut créer l'entrée : elle
    reste en attente et le fichier est joint pour la confirmation CAME.
    Aucune écriture en mode vérification ni si le rapport contient des erreurs.
    """
    _verifier_role(utilisateur, ROLES_IMPORT_ENTREE, "réaliser cet import d'entrées")
    if origine == 'achat' and not fournisseur:
        raise ValidationError(
            "Un fournisseur doit être indiqué pour une entrée provenant d'un achat."
        )

    groupes, rapport = analyser_import_csv(fichier)
    if verifier_seulement or not rapport['valide']:
        return None, rapport

    peut_confirmer = (
        utilisateur.is_superuser
        or utilisateur.role == 'admin'
        or utilisateur.role in ROLES_RECEPTION
    )

    with transaction.atomic():
        if Entree.objects.filter(ref_entree=ref_entree).exists():
            raise ValidationError(f"Une entrée porte déjà la référence « {ref_entree} ».")

        fichier.seek(0)
        entree = Entree.objects.create(
            ref_entree=ref_entree,
            date_entree=date_entree,
            origine=origine,
            fournisseur=fournisseur,
            utilisateur=utilisateur,
            document_fichier=fichier,
        )
        lignes = []
        for groupe in groupes:
            ligne = LigneEntree.objects.create(
                entree=entree,
                type_article=groupe['type_article'],
                quantite=groupe['quantite'],
            )
            lignes.append((ligne, groupe))

        if peut_confirmer:
            receptions = {
                ligne.id: {
                    'quantite_recue': groupe['quantite'],
                    'articles': groupe['identites'],
                }
                for ligne, groupe in lignes
            }
            entree = confirmer_reception_entree(entree, utilisateur, receptions, nom_agent)

        rapport['entree_id'] = entree.id
        rapport['ref_entree'] = entree.ref_entree
        rapport['receptionnee'] = peut_confirmer

    return entree, rapport


# ---------------------------------------------------------------------------
# WORKFLOW DU BON DE SORTIE
# ---------------------------------------------------------------------------

def _recalculer_statut_decision_dsid(bon_sortie):
    """Refuse directement le bon si le DSID a refusé toutes les lignes."""
    if bon_sortie.statut != 'en_attente_decision_dsid':
        return
    etats = list(bon_sortie.lignes.values_list('etat_ligne', flat=True))
    if 'demandee' in etats:
        return
    if 'autorisee' not in etats:
        bon_sortie.statut = 'refuse'
        bon_sortie.save(update_fields=['statut'])


def _recalculer_statut(bon_sortie):
    """Après les décisions de l'autorité, le BS devient validé ou refusé."""
    if bon_sortie.statut != 'en_attente_autorisation':
        return
    etats = list(bon_sortie.lignes.values_list('etat_ligne', flat=True))
    if 'demandee' in etats or 'autorisee' in etats:
        return
    bon_sortie.statut = 'valide' if 'validee' in etats else 'refuse'
    bon_sortie.save(update_fields=['statut'])


def choisir_autorite(bon_sortie, utilisateur, autorite):
    """Après avoir fixé les quantités, le DSID choisit une seule autorité pour le bon."""
    if not utilisateur.actif or utilisateur.role not in ROLES_CHOIX_AUTORITE:
        raise PermissionDenied("Seul un compte Agent DSID actif peut choisir l'autorité.")
    choix_valides = {code for code, _ in BonSortie.AUTORITE_CHOICES}
    if autorite not in choix_valides:
        raise ValidationError("Autorité invalide. Choisissez DG, DGA ou Directeur DSID.")

    with transaction.atomic():
        bs = BonSortie.objects.select_for_update().get(pk=bon_sortie.pk)
        if bs.statut != 'en_attente_decision_dsid':
            raise ValidationError(
                "Le choix de l'autorité n'est possible qu'après la soumission du bon "
                "et la décision du DSID sur toutes les lignes."
            )
        if bs.autorite_choisie:
            raise ValidationError("Une autorité a déjà été choisie pour ce bon de sortie.")

        etats = list(bs.lignes.values_list('etat_ligne', flat=True))
        if 'demandee' in etats:
            raise ValidationError(
                "Décidez d'abord de la quantité autorisée sur chaque ligne de demande."
            )
        if 'autorisee' not in etats:
            raise ValidationError(
                "Toutes les lignes ont été refusées par le DSID : le bon est refusé et "
                "ne peut pas être soumis à une autorité."
            )

        bs.autorite_choisie = autorite
        bs.autorite_choisie_par = utilisateur
        bs.autorite_choisie_le = timezone.now()
        bs.statut = 'en_attente_autorisation'
        bs.save(update_fields=['autorite_choisie', 'autorite_choisie_par', 'autorite_choisie_le', 'statut'])
    bon_sortie.refresh_from_db()
    return bon_sortie


def soumettre_bon_sortie(bon_sortie, utilisateur):
    """BROUILLON -> EN_ATTENTE_DECISION_DSID (par le demandeur qui a créé le BS)."""
    _verifier_role(utilisateur, ROLES_SOUMISSION, "soumettre un bon de sortie")
    with transaction.atomic():
        bs = BonSortie.objects.select_for_update().get(pk=bon_sortie.pk)
        if not utilisateur.is_superuser and bs.utilisateur_id != utilisateur.id:
            raise PermissionDenied("Seul le créateur du bon de sortie peut le soumettre.")
        if bs.statut != 'brouillon':
            raise ValidationError(f"Ce bon de sortie n'est plus un brouillon (statut : {bs.get_statut_display()}).")
        if not bs.lignes.exists():
            raise ValidationError("Un bon de sortie doit contenir au moins une ligne pour être soumis.")
        bs.statut = 'en_attente_decision_dsid'
        bs.save(update_fields=['statut'])
    bon_sortie.statut = bs.statut
    return bon_sortie


def decider_ligne_dsid(ligne, utilisateur, quantite, motif=''):
    """Le DSID fixe la quantité qu'il autorise sur une ligne (0 = refus)."""
    motif = (motif or '').strip()
    with transaction.atomic():
        bs = BonSortie.objects.select_for_update().get(pk=ligne.bon_sortie_id)
        ligne_db = LigneBSortie.objects.select_for_update().get(pk=ligne.pk)

        if not utilisateur.actif:
            raise PermissionDenied("Compte désactivé.")
        if utilisateur.role not in ROLES_CHOIX_AUTORITE:
            raise PermissionDenied(
                "Seul un compte Agent DSID peut fixer les quantités autorisées."
            )
        if bs.statut != 'en_attente_decision_dsid':
            raise ValidationError(
                "La décision du DSID n'est possible qu'après la soumission du bon "
                "et avant le choix de l'autorité."
            )
        if ligne_db.etat_ligne != 'demandee':
            raise ValidationError("Cette ligne a déjà été décidée par le DSID.")
        if quantite < 0 or quantite > ligne_db.quantite_demandee:
            raise ValidationError(
                f"La quantité autorisée doit être comprise entre 0 et la quantité "
                f"demandée ({ligne_db.quantite_demandee})."
            )
        if quantite != ligne_db.quantite_demandee and not motif:
            raise ValidationError(
                "Un motif est obligatoire quand la quantité autorisée diffère de la "
                "quantité demandée (ou en cas de refus)."
            )

        if quantite > 0:
            type_verrouille = _verrouiller_type(ligne_db.type_article)
            reserve = stock_reserve(type_verrouille)
            disponible = type_verrouille.quantite_stock - reserve
            if quantite > disponible:
                raise ValidationError(
                    f"Décision impossible pour '{type_verrouille}' : quantité {quantite} "
                    f"> stock disponible pour autorisation {disponible} "
                    f"(stock physique {type_verrouille.quantite_stock}, "
                    f"déjà réservé {reserve})."
                )

        Intervient.objects.create(
            ligne_bsortie=ligne_db, utilisateur=utilisateur,
            role_intervention='decision_dsid',
            quantite_decidee=quantite, motif=motif or None,
        )
        ligne_db.quantite_autorisee = quantite
        ligne_db.etat_ligne = 'autorisee' if quantite > 0 else 'refusee'
        ligne_db.save(update_fields=['quantite_autorisee', 'etat_ligne'])
        _recalculer_statut_decision_dsid(bs)
    return ligne_db


def autoriser_ligne(ligne, utilisateur, quantite, motif=''):
    """L'autorité désignée approuve ou refuse la quantité proposée par le DSID."""
    motif = (motif or '').strip()
    with transaction.atomic():
        bs = BonSortie.objects.select_for_update().get(pk=ligne.bon_sortie_id)
        ligne_db = LigneBSortie.objects.select_for_update().get(pk=ligne.pk)

        if not utilisateur.actif:
            raise PermissionDenied("Compte désactivé.")
        if bs.statut != 'en_attente_autorisation' or not bs.autorite_choisie:
            raise ValidationError("La décision est impossible : le DSID doit d'abord choisir l'autorité.")
        if utilisateur.role not in ROLES_AUTORISATION or utilisateur.role != bs.autorite_choisie:
            raise PermissionDenied("Seul le compte de l'autorité choisie par le DSID peut autoriser ou refuser cette demande.")
        if ligne_db.etat_ligne == 'refusee':
            raise ValidationError("Cette ligne a déjà été refusée par le DSID.")
        if ligne_db.etat_ligne != 'autorisee':
            raise ValidationError("Cette ligne a déjà été traitée par l'autorité.")
        if quantite not in (0, ligne_db.quantite_autorisee):
            raise ValidationError(
                "L'autorité valide la quantité proposée par le DSID "
                f"({ligne_db.quantite_autorisee}) ou la refuse (0)."
            )
        if quantite == 0 and not motif:
            raise ValidationError("Un motif est obligatoire pour refuser la quantité proposée par le DSID.")

        Intervient.objects.create(
            ligne_bsortie=ligne_db, utilisateur=utilisateur, role_intervention='autorisation',
            quantite_decidee=quantite, motif=motif or None,
        )
        # La quantité autorisée reste celle fixée par le DSID ; l'autorité ne
        # fait que la valider ou la refuser.
        ligne_db.quantite_validee = quantite
        ligne_db.etat_ligne = 'validee' if quantite > 0 else 'rejetee'
        ligne_db.save(update_fields=['quantite_validee', 'etat_ligne'])
        _recalculer_statut(bs)
    return ligne_db


def valider_ligne(ligne, utilisateur, quantite, motif=''):
    """Ancienne étape DCA désactivée : l'autorité choisie décide désormais directement."""
    raise PermissionDenied("La validation DCA a été retirée du circuit. L'autorité désignée prend la décision finale.")


# ---------------------------------------------------------------------------
# SORTIE PHYSIQUE (CAME)
# ---------------------------------------------------------------------------

def effectuer_sortie(bon_sortie, date_sortie, utilisateur, livraisons=None, nom_agent=''):
    """Enregistre une livraison physique partielle ou complète, avec sélection explicite des articles.

    livraisons = {id_ligne_bsortie: {'quantite_livree': n, 'articles_ids': [..]}}
    Les articles individualisés doivent être explicitement sélectionnés par l'agent CAME.
    """
    _verifier_role(utilisateur, ROLES_SORTIE, "effectuer une sortie physique")
    livraisons = {int(k): v for k, v in (livraisons or {}).items()}

    with transaction.atomic():
        bs = BonSortie.objects.select_for_update().get(pk=bon_sortie.pk)
        if bs.statut not in ('valide', 'partiellement_sorti'):
            raise ValidationError(
                f"La sortie n'est possible que pour un bon validé ou partiellement sorti (statut actuel : {bs.get_statut_display()})."
            )

        lignes = list(bs.lignes.filter(etat_ligne__in=('validee', 'partiellement_sortie')).order_by('id'))
        if not lignes:
            raise ValidationError("Aucune ligne autorisée ne reste à livrer sur ce bon de sortie.")
        inconnues = set(livraisons) - {l.id for l in lignes}
        if inconnues:
            raise ValidationError(f"Ligne(s) inconnue(s) ou non autorisée(s) : {sorted(inconnues)}.")

        plan = []
        for ligne in lignes:
            deja_livre = sum(x.quantite_livree for x in ligne.lignes_sortie.all())
            restant = max(0, (ligne.quantite_validee or 0) - deja_livre)
            donnees = livraisons.get(ligne.id, {})
            quantite = int(donnees.get('quantite_livree', 0))
            articles_ids = [int(x) for x in donnees.get('articles_ids', [])]
            if quantite < 0 or quantite > restant:
                raise ValidationError(
                    f"Quantité invalide pour {ligne.type_article} : {quantite} (maximum restant : {restant})."
                )
            if ligne.type_article.gestion_individuelle:
                if quantite != len(articles_ids):
                    raise ValidationError(
                        f"Pour {ligne.type_article}, sélectionnez exactement {quantite} article(s) physique(s)."
                    )
                if len(set(articles_ids)) != len(articles_ids):
                    raise ValidationError("Un même article ne peut pas être sélectionné plusieurs fois.")
            elif articles_ids:
                raise ValidationError(f"Les articles de type {ligne.type_article} sont suivis par quantité, pas individuellement.")
            plan.append((ligne, quantite, articles_ids))

        total = sum(q for _, q, _ in plan)
        if total <= 0:
            raise ValidationError("Sélectionnez au moins un article ou une quantité réellement remise.")

        besoins = {}
        for ligne, quantite, _ in plan:
            besoins[ligne.type_article_id] = besoins.get(ligne.type_article_id, 0) + quantite
        types = {tid: TypeArticle.objects.select_for_update().get(pk=tid) for tid in sorted(besoins)}

        for tid, besoin in besoins.items():
            if besoin > types[tid].quantite_stock:
                raise ValidationError(f"Sortie impossible pour '{types[tid]}' : quantité totale {besoin} > stock physique {types[tid].quantite_stock}.")

        articles_choisis = {}
        tous_ids = [aid for _, _, ids in plan for aid in ids]
        if len(set(tous_ids)) != len(tous_ids):
            raise ValidationError("Un article physique ne peut apparaître que dans une seule ligne de cette sortie.")
        for ligne, quantite, ids in plan:
            type_verrouille = types[ligne.type_article_id]
            if quantite > type_verrouille.quantite_stock:
                raise ValidationError(
                    f"Sortie impossible pour '{type_verrouille}' : quantité {quantite} > stock physique {type_verrouille.quantite_stock}."
                )
            if type_verrouille.gestion_individuelle and ids:
                disponibles = list(
                    Article.objects.select_for_update().filter(
                        pk__in=ids, type_article=type_verrouille, statut='en_stock'
                    )
                )
                if len(disponibles) != len(ids):
                    raise ValidationError(
                        f"Un ou plusieurs articles sélectionnés pour '{type_verrouille}' ne sont plus disponibles. Actualisez la liste."
                    )
                articles_choisis[ligne.id] = disponibles

        numero = Sortie.objects.filter(bon_sortie=bs).count() + 1
        sortie = Sortie.objects.create(
            bon_sortie=bs, date_sortie=date_sortie, quantite=total,
            ref_sortie=f"SOR-{bs.reference_bs}-{numero:02d}",
        )
        for ligne, quantite, _ in plan:
            if quantite == 0:
                continue
            type_verrouille = types[ligne.type_article_id]
            LigneSortie.objects.create(
                sortie=sortie, ligne_bsortie=ligne,
                type_article=type_verrouille, quantite_livree=quantite,
            )
            type_verrouille.quantite_stock -= quantite
            type_verrouille.save(update_fields=['quantite_stock'])
            if type_verrouille.gestion_individuelle:
                choisis = articles_choisis[ligne.id]
                sortie.articles.add(*choisis)
                for article in choisis:
                    article.statut = 'sorti'
                    article.entite_actuelle = bs.entite
                    article.save(update_fields=['statut', 'entite_actuelle'])
                    Mouvement.objects.create(
                        type_mouvement='sortie', article=article,
                        utilisateur=utilisateur, entite=bs.entite,
                        utilisateur_nom_saisi=nom_agent or utilisateur.get_full_name() or 'Nom non renseigné',
                        utilisateur_role_saisi=utilisateur.get_role_display(),
                        operation_ref=sortie.ref_sortie,
                    )
            else:
                Mouvement.objects.create(
                    type_mouvement='sortie', type_article=type_verrouille,
                    quantite=quantite, utilisateur=utilisateur, entite=bs.entite,
                    utilisateur_nom_saisi=nom_agent or utilisateur.get_full_name() or 'Nom non renseigné',
                    utilisateur_role_saisi=utilisateur.get_role_display(),
                    operation_ref=sortie.ref_sortie,
                )

        toutes_terminees = True
        for ligne in lignes:
            deja_livre = sum(x.quantite_livree for x in ligne.lignes_sortie.all())
            if deja_livre >= (ligne.quantite_validee or 0):
                ligne.etat_ligne = 'sortie'
            else:
                ligne.etat_ligne = 'partiellement_sortie' if deja_livre > 0 else 'validee'
                toutes_terminees = False
            ligne.save(update_fields=['etat_ligne'])
        bs.statut = 'sorti' if toutes_terminees else 'partiellement_sorti'
        bs.save(update_fields=['statut'])
        return sortie


def cloturer_reliquat(bon_sortie, utilisateur, motif):
    """Clôture explicitement les quantités autorisées mais jamais remises."""
    _verifier_role(utilisateur, ROLES_SORTIE, "clôturer le reliquat d'une demande")
    motif = (motif or '').strip()
    if not motif:
        raise ValidationError("Un motif est obligatoire pour clôturer le reliquat non livré.")
    with transaction.atomic():
        bs = BonSortie.objects.select_for_update().get(pk=bon_sortie.pk)
        if bs.statut != 'partiellement_sorti':
            raise ValidationError("Seul un bon partiellement sorti peut être clôturé avec un reliquat.")
        sorties_sans_preuve = [
            sortie.ref_sortie for sortie in bs.sorties.all() if not sortie.document_livraison
        ]
        if sorties_sans_preuve:
            raise ValidationError(
                "Clôture impossible : le justificatif signé doit être déposé pour chaque sortie. "
                f"Sortie(s) sans preuve : {', '.join(sorties_sans_preuve)}."
            )
        bs.statut = 'cloture'
        bs.motif_cloture = motif
        bs.lignes.filter(etat_ligne__in=('validee', 'partiellement_sortie')).update(etat_ligne='cloturee')
        bs.cloture_par = utilisateur
        bs.cloture_le = timezone.now()
        bs.save(update_fields=['statut', 'motif_cloture', 'cloture_par', 'cloture_le'])
    return bs


# ---------------------------------------------------------------------------
# RÉPARATIONS (articles individualisés)
# ---------------------------------------------------------------------------

def _nom_agent(utilisateur, nom_agent=''):
    return nom_agent or utilisateur.get_full_name() or 'Nom non renseigné'


def envoyer_en_reparation(article, utilisateur, motif, prestataire='', nom_agent='', problemes=None):
    """Retire un article du stock disponible et ouvre un dossier de réparation."""
    _verifier_role(utilisateur, ROLES_ENVOI_REPARATION, "envoyer un article en réparation")
    problemes = list(problemes or [])
    motif = (motif or '').strip()
    if not motif and not problemes:
        raise ValidationError("Sélectionnez au moins un problème ou saisissez un motif.")

    with transaction.atomic():
        art = Article.objects.select_for_update(of=('self',)).select_related(
            'type_article', 'entite_actuelle'
        ).get(pk=article.pk)
        if not art.type_article.gestion_individuelle:
            raise ValidationError("Seuls les articles individualisés peuvent être envoyés en réparation.")
        if utilisateur.role == 'agent_came' and art.statut != 'en_stock':
            raise ValidationError(
                "Un agent CAME ne peut envoyer en réparation qu'un article en stock CAME."
            )
        for probleme in problemes:
            if probleme.type_article_id != art.type_article_id:
                raise ValidationError(
                    "Le problème sélectionné ne correspond pas au type de l'article."
                )
            if not probleme.actif:
                raise ValidationError(f"Le problème « {probleme.libelle} » n'est plus actif.")
        if utilisateur.role == 'demandeur' and not utilisateur.is_superuser:
            entites_ids = set(utilisateur.entites.values_list('id', flat=True))
            if art.statut != 'sorti' or art.entite_actuelle_id not in entites_ids:
                raise ValidationError(
                    "Un demandeur ne peut envoyer en réparation qu'un article détenu par son entité."
                )
        if art.statut not in ('en_stock', 'sorti'):
            raise ValidationError(
                f"Cet article ne peut pas être envoyé en réparation (statut : {art.get_statut_display()})."
            )

        entite_origine = None
        type_verrouille = None
        if art.statut == 'sorti':
            if not art.entite_actuelle_id:
                raise ValidationError(
                    "Cet article sorti n'est rattaché à aucune entité : corrigez sa situation avant la réparation."
                )
            entite_origine = art.entite_actuelle
        else:
            type_verrouille = _verrouiller_type(art.type_article)
            if type_verrouille.quantite_stock <= 0:
                raise ValidationError("Stock incohérent : aucun exemplaire disponible pour cet article.")

        base = f"REP-{art.id}-{art.ref_article}"[:135]
        numero = Reparation.objects.filter(article=art).count() + 1
        ref = f"{base}-{numero:02d}"
        while Reparation.objects.filter(ref_reparation=ref).exists():
            numero += 1
            ref = f"{base}-{numero:02d}"

        reparation = Reparation.objects.create(
            ref_reparation=ref,
            article=art,
            entite_origine=entite_origine,
            motif=motif or ' ; '.join(p.libelle for p in problemes),
            prestataire=(prestataire or '').strip() or None,
            envoyee_par=utilisateur,
        )
        if problemes:
            reparation.problemes_signales.set(problemes)

        art.statut = 'en_reparation'
        art.entite_actuelle = None
        art.save(update_fields=['statut', 'entite_actuelle'])

        if type_verrouille is not None:
            type_verrouille.quantite_stock -= 1
            type_verrouille.save(update_fields=['quantite_stock'])

        Mouvement.objects.create(
            type_mouvement='reparation',
            article=art,
            entite=entite_origine,
            utilisateur=utilisateur,
            utilisateur_nom_saisi=_nom_agent(utilisateur, nom_agent),
            utilisateur_role_saisi=utilisateur.get_role_display(),
            operation_ref=ref,
        )
    return reparation


def _historique_probleme(article, probleme, reparation=None):
    qs = Reparation.objects.filter(article=article).filter(
        Q(probleme_constate=probleme) | Q(problemes_signales=probleme)
    )
    if reparation is not None and reparation.pk:
        qs = qs.exclude(pk=reparation.pk)
    return qs.distinct()


def _occurrences_probleme(article, probleme, reparation, fenetre_jours):
    """Occurrences du même problème sur le même article depuis le dernier refus admin."""
    maintenant = timezone.now()
    debut = maintenant - timedelta(days=fenetre_jours)
    historique = _historique_probleme(article, probleme, reparation)
    dernier_refus = historique.filter(
        decision_admin_statut='refusee',
        date_decision_admin__isnull=False,
    ).order_by('-date_decision_admin').values_list(
        'date_decision_admin', flat=True
    ).first()
    occurrences = historique.filter(date_envoi__gte=debut)
    if dernier_refus:
        occurrences = occurrences.filter(date_envoi__gt=dernier_refus)
    return occurrences.count(), dernier_refus


def _niveau_gravite(occurrences, seuil):
    if occurrences <= 0:
        return 'aucun'
    if occurrences >= seuil:
        return 'critique'
    if occurrences >= max(1, seuil - 1):
        return 'vigilance'
    return 'info'


def _decision_pour_solutions(solutions):
    for solution in solutions:
        if solution.type_action == 'remplacement_article':
            return 'remplacer'
        if solution.type_action == 'mise_hors_service':
            return 'hors_service'
    return 'reparer' if solutions else ''


def analyser_reparation(reparation):
    """Moteur de diagnostic : solutions connues, récidive et décision proposée."""
    article = reparation.article
    type_article = article.type_article
    seuil = max(1, int(type_article.seuil_recidive or 3))
    fenetre = max(1, int(type_article.fenetre_recidive_jours or 365))

    if reparation.probleme_constate_id:
        problemes = [reparation.probleme_constate]
    else:
        problemes = list(reparation.problemes_signales.filter(actif=True))

    analyses = []
    explications = []
    for probleme in problemes:
        solutions = list(probleme.solutions.filter(actif=True))
        occurrences, dernier_refus = _occurrences_probleme(
            article, probleme, reparation, fenetre
        )
        niveau = _niveau_gravite(occurrences, seuil)
        decision_probleme = _decision_pour_solutions(solutions)
        if not type_article.gestion_individuelle and decision_probleme == 'hors_service':
            decision_probleme = 'reparer'
        if occurrences:
            explication = (
                f"{occurrences} occurrence(s) de « {probleme.libelle} » sur cet article "
                f"sur les {fenetre} derniers jours (seuil : {seuil})."
            )
        else:
            explication = (
                f"Aucune occurrence antérieure de « {probleme.libelle} » sur cet article."
            )
        if dernier_refus:
            explication += (
                f" Dernier refus administratif le "
                f"{timezone.localtime(dernier_refus):%d/%m/%Y}."
            )
        explications.append(explication)
        analyses.append({
            'probleme': probleme.id,
            'libelle': probleme.libelle,
            'solutions': [
                {
                    'id': solution.id,
                    'libelle': solution.libelle,
                    'type_action': solution.type_action,
                    'type_action_libelle': solution.get_type_action_display(),
                }
                for solution in solutions
            ],
            'occurrences': occurrences,
            'seuil': seuil,
            'fenetre_jours': fenetre,
            'niveau': niveau,
            'decision_proposee': decision_probleme,
        })

    ordre = {'aucun': 0, 'info': 1, 'vigilance': 2, 'critique': 3}
    plus_grave = max(analyses, key=lambda a: ordre[a['niveau']], default=None)
    decision_proposee = plus_grave['decision_proposee'] if plus_grave else ''
    if (
        plus_grave
        and plus_grave['niveau'] == 'critique'
        and type_article.gestion_individuelle
    ):
        decision_proposee = 'hors_service'
    elif plus_grave and plus_grave['niveau'] == 'critique' and not decision_proposee:
        decision_proposee = 'remplacer'

    return {
        'problemes': analyses,
        'connu': bool(analyses) and any(a['solutions'] for a in analyses),
        'probleme_inconnu': bool(analyses) and not any(a['solutions'] for a in analyses),
        'decision_proposee': decision_proposee,
        'niveau': plus_grave['niveau'] if plus_grave else 'aucun',
        'explication': ' '.join(explications) if explications else (
            "Aucun mot-clé signalé : qualifiez le problème pour enrichir le référentiel."
        ),
        'seuil': seuil,
        'fenetre_jours': fenetre,
    }


def diagnostiquer_reparation(
    reparation, utilisateur, confirmation, probleme_constate=None,
    nouveau_probleme='', solution_proposee=None, nouvelle_solution='',
    solution_type_action='conseil', diagnostic_agent='', decision='',
    decision_raisons='', decision_partagee=False,
):
    """Enregistre le diagnostic de l'agent, la solution et la décision éventuelle."""
    _verifier_role_strict(utilisateur, ROLES_MAINTENANCE, "diagnostiquer une réparation")
    confirmation = (confirmation or '').strip()
    if confirmation not in ('confirme', 'infirme'):
        raise ValidationError("Indiquez si le problème signalé est confirmé ou infirmé.")
    nouveau_probleme = (nouveau_probleme or '').strip()
    nouvelle_solution = (nouvelle_solution or '').strip()
    decision = (decision or '').strip()
    if decision and decision not in dict(Reparation.DECISION_CHOICES):
        raise ValidationError("Décision invalide.")
    if decision_partagee and not decision:
        raise ValidationError("Choisissez une décision avant de la partager.")
    if solution_type_action not in dict(SolutionReparation.TYPE_ACTION_CHOICES):
        raise ValidationError("Type de solution invalide.")

    partage_maintenant = False
    with transaction.atomic():
        # Pas de select_related ici : PostgreSQL interdit FOR UPDATE sur le côté
        # possiblement NULL d'une jointure externe (entite_origine facultative).
        rep = Reparation.objects.select_for_update().get(pk=reparation.pk)
        _verifier_dossier_non_bloque_hors_service(rep)
        if rep.etat != 'en_cours':
            raise ValidationError("Le diagnostic n'est possible que sur un dossier en cours.")

        probleme = probleme_constate
        if nouveau_probleme:
            probleme = ProblemeReparation.objects.filter(
                type_article=rep.article.type_article, libelle__iexact=nouveau_probleme,
            ).first()
            if probleme is None:
                probleme = ProblemeReparation.objects.create(
                    type_article=rep.article.type_article, libelle=nouveau_probleme,
                )
        if probleme is None and confirmation == 'confirme':
            probleme = rep.problemes_signales.filter(actif=True).first()
        if probleme is None:
            raise ValidationError("Précisez le problème réellement constaté.")
        if probleme.type_article_id != rep.article.type_article_id:
            raise ValidationError("Le problème constaté ne correspond pas au type de l'article.")

        solution = solution_proposee
        if nouvelle_solution:
            solution = SolutionReparation.objects.filter(
                probleme=probleme, libelle__iexact=nouvelle_solution,
            ).first()
            if solution is None:
                solution = SolutionReparation.objects.create(
                    probleme=probleme, libelle=nouvelle_solution,
                    type_action=solution_type_action,
                )
        if solution is None:
            raise ValidationError("Proposez la solution appliquée ou préconisée.")
        if solution.probleme_id != probleme.id:
            raise ValidationError("La solution choisie ne correspond pas au problème constaté.")

        rep.probleme_constate = probleme
        rep.solution_proposee = solution
        rep.diagnostic_confirme = confirmation
        rep.diagnostic_agent = (diagnostic_agent or '').strip()
        rep.date_diagnostic = timezone.now()
        rep.diagnostic_par = utilisateur
        if decision == 'hors_service':
            analyse_moteur = analyser_reparation(rep)
            if analyse_moteur['decision_proposee'] != 'hors_service':
                raise ValidationError(
                    "Une mise hors service ne peut être proposée que si le moteur décisionnel "
                    "l'a effectivement recommandée."
                )
        champs = [
            'probleme_constate', 'solution_proposee', 'diagnostic_confirme',
            'diagnostic_agent', 'date_diagnostic', 'diagnostic_par',
        ]

        if decision:
            rep.decision = decision
            rep.decision_raisons = (decision_raisons or '').strip()
            rep.decision_partagee = bool(decision_partagee)
            champs += ['decision', 'decision_raisons', 'decision_partagee']
            if decision_partagee:
                rep.date_partage_decision = timezone.now()
                rep.decision_partagee_par = utilisateur
                champs += ['date_partage_decision', 'decision_partagee_par']
                partage_maintenant = True
            else:
                rep.date_partage_decision = None
                rep.decision_partagee_par = None
                champs += ['date_partage_decision', 'decision_partagee_par']

        rep.save(update_fields=champs)

    if partage_maintenant:
        _notifier_decision_reparation(rep)
    return rep


def _valider_proposition_hors_service(reparation):
    if not reparation.decision_partagee or reparation.decision != 'hors_service':
        raise ValidationError(
            "La mise hors service doit avoir été acceptée puis transmise par la maintenance."
        )
    analyse = analyser_reparation(reparation)
    if analyse['decision_proposee'] != 'hors_service':
        raise ValidationError(
            "Cette décision n'est plus conforme à la proposition valide du moteur décisionnel."
        )


def _verifier_dossier_non_bloque_hors_service(reparation):
    if (
        reparation.decision == 'hors_service'
        and reparation.decision_partagee
        and reparation.decision_admin_statut != 'refusee'
    ):
        raise ValidationError(
            "Cette réparation est bloquée en attente de la décision administrative "
            "ou de la confirmation du CAME."
        )


def approuver_mise_hors_service(reparation, utilisateur, motif=''):
    _verifier_administrateur(utilisateur, "approuver une mise hors service")
    motif = (motif or '').strip()

    with transaction.atomic():
        rep = Reparation.objects.select_for_update().select_related(
            'article__type_article',
        ).get(pk=reparation.pk)
        if rep.decision_admin_statut:
            raise ValidationError("La décision administrative a déjà été enregistrée.")
        _valider_proposition_hors_service(rep)

        rep.decision_admin_statut = 'approuvee'
        rep.decision_admin_motif = motif
        rep.destination_refus = ''
        rep.date_decision_admin = timezone.now()
        rep.decision_admin_par = utilisateur
        rep.save(update_fields=[
            'decision_admin_statut', 'decision_admin_motif', 'destination_refus',
            'date_decision_admin', 'decision_admin_par',
        ])
    return rep


def refuser_mise_hors_service(reparation, utilisateur, destination, motif):
    _verifier_administrateur(utilisateur, "refuser une mise hors service")
    destination = (destination or '').strip()
    motif = (motif or '').strip()
    if destination not in ('came', 'entite'):
        raise ValidationError("Choisissez le retour au CAME ou le retour à l'entité.")
    if not motif:
        raise ValidationError("Le motif du refus de la mise hors service est obligatoire.")

    with transaction.atomic():
        rep = Reparation.objects.select_for_update().select_related(
            'article__type_article',
        ).get(pk=reparation.pk)
        if rep.decision_admin_statut:
            raise ValidationError("La décision administrative a déjà été enregistrée.")
        _valider_proposition_hors_service(rep)
        if destination == 'entite' and not rep.entite_origine_id:
            raise ValidationError("Cette réparation ne provient pas d'une entité.")

        rep.decision_admin_statut = 'refusee'
        rep.decision_admin_motif = motif
        rep.destination_refus = destination
        rep.date_decision_admin = timezone.now()
        rep.decision_admin_par = utilisateur
        rep.save(update_fields=[
            'decision_admin_statut', 'decision_admin_motif', 'destination_refus',
            'date_decision_admin', 'decision_admin_par',
        ])
    return rep


def confirmer_mise_hors_service(reparation, utilisateur):
    _verifier_role_strict(utilisateur, {'agent_came'}, "confirmer la mise hors service")

    with transaction.atomic():
        rep = Reparation.objects.select_for_update().select_related(
            'article__type_article',
        ).get(pk=reparation.pk)
        if rep.decision_admin_statut != 'approuvee':
            raise ValidationError(
                "Cette mise hors service n'a pas été approuvée par l'administrateur."
            )
        if rep.date_confirmation_hors_service:
            raise ValidationError("Cette mise hors service a déjà été confirmée.")

        art = Article.objects.select_for_update().select_related(
            'type_article',
        ).get(pk=rep.article_id)
        if art.statut != 'en_reparation':
            raise ValidationError(
                f"L'article n'est plus en réparation (statut : {art.get_statut_display()})."
            )

        art.statut = 'hors_service'
        art.entite_actuelle = None
        art.save(update_fields=['statut', 'entite_actuelle'])

        rep.etat = 'mise_hors_service'
        rep.date_confirmation_hors_service = timezone.now()
        rep.confirmation_hors_service_par = utilisateur
        rep.save(update_fields=[
            'etat', 'date_confirmation_hors_service',
            'confirmation_hors_service_par',
        ])

        Mouvement.objects.create(
            type_mouvement='mise_hors_service',
            article=art,
            entite=rep.entite_origine,
            utilisateur=utilisateur,
            utilisateur_nom_saisi=_nom_agent(utilisateur),
            utilisateur_role_saisi=utilisateur.get_role_display(),
            operation_ref=rep.ref_reparation,
        )
    return rep


def _notifier_decision_reparation(reparation):
    """Communique la décision partagée au demandeur expéditeur et à son entité."""
    destinataires = set()
    if reparation.envoyee_par and (reparation.envoyee_par.email or '').strip():
        destinataires.add(reparation.envoyee_par.email.strip())
    if reparation.entite_origine_id:
        destinataires.update(
            utilisateur.email.strip()
            for utilisateur in Utilisateur.objects.filter(
                role='demandeur', actif=True, entites=reparation.entite_origine,
            )
            if (utilisateur.email or '').strip()
        )
    if not destinataires:
        return

    from .emails import envoyer_email

    libelle_decision = dict(Reparation.DECISION_CHOICES).get(
        reparation.decision, reparation.decision
    )
    try:
        envoyer_email(
            "PAOSITRA SMART ASSET — Décision de maintenance",
            (
                f"Bonjour,\n\n"
                f"La maintenance a pris une décision pour l'article "
                f"{reparation.article.ref_article} "
                f"({reparation.article.type_article.nom_type_article}), "
                f"dossier {reparation.ref_reparation}.\n\n"
                f"Décision : {libelle_decision}.\n"
                + (
                    f"Raisons : {reparation.decision_raisons}\n"
                    if reparation.decision_raisons else ''
                )
                + "\nCette décision est visible dans le suivi des réparations.\n\n"
                "PAOSITRA SMART ASSET"
            ),
            sorted(destinataires),
        )
    except Exception:
        logger.exception(
            "Notification de décision non envoyée pour la réparation %s",
            reparation.ref_reparation,
        )


def terminer_reparation(reparation, utilisateur, commentaire=''):
    """Enregistre la fin de la réparation ; l'article doit ensuite être remis en stock."""
    _verifier_role_strict(utilisateur, ROLES_MAINTENANCE, "clôturer une réparation")

    with transaction.atomic():
        rep = Reparation.objects.select_for_update().select_related('article').get(pk=reparation.pk)
        _verifier_dossier_non_bloque_hors_service(rep)
        if rep.etat != 'en_cours':
            raise ValidationError("Cette réparation n'est plus en cours.")
        rep.etat = 'terminee'
        rep.date_retour = timezone.now()
        rep.terminee_par = utilisateur
        if (commentaire or '').strip():
            rep.commentaire = (rep.commentaire + '\n' + commentaire.strip()).strip()
        rep.save(update_fields=['etat', 'date_retour', 'terminee_par', 'commentaire'])
    return rep


def remettre_en_stock(reparation, utilisateur, motif='', nom_agent=''):
    """Réintègre un article réparé dans le stock disponible du CAME."""
    _verifier_role_strict(utilisateur, ROLES_MAINTENANCE, "remettre un article réparé en stock")
    motif = (motif or '').strip()
    if not motif:
        raise ValidationError("La raison du retour au CAME est obligatoire.")

    with transaction.atomic():
        rep = Reparation.objects.select_for_update().select_related('article__type_article').get(pk=reparation.pk)
        _verifier_dossier_non_bloque_hors_service(rep)
        if rep.decision_admin_statut == 'refusee' and rep.destination_refus != 'came':
            raise ValidationError(
                "La décision administrative impose le retour à l'entité."
            )
        if rep.etat != 'terminee':
            raise ValidationError("La réparation doit d'abord être marquée comme effectuée.")
        art = Article.objects.select_for_update().get(pk=rep.article_id)
        if art.statut != 'en_reparation':
            raise ValidationError(
                f"Cet article n'est pas en réparation (statut : {art.get_statut_display()})."
            )

        type_verrouille = _verrouiller_type(art.type_article)
        type_verrouille.quantite_stock += 1
        type_verrouille.save(update_fields=['quantite_stock'])

        art.statut = 'en_stock'
        art.entite_actuelle = None
        art.save(update_fields=['statut', 'entite_actuelle'])

        rep.etat = 'remise_en_stock'
        rep.date_remise_en_stock = timezone.now()
        rep.remise_par = utilisateur
        rep.motif_retour = motif
        rep.save(update_fields=['etat', 'date_remise_en_stock', 'remise_par', 'motif_retour'])

        Mouvement.objects.create(
            type_mouvement='reintegration',
            article=art,
            utilisateur=utilisateur,
            utilisateur_nom_saisi=_nom_agent(utilisateur, nom_agent),
            utilisateur_role_saisi=utilisateur.get_role_display(),
            operation_ref=rep.ref_reparation,
        )
        generer_justificatif_reparation(rep, utilisateur, 'remise_en_stock', motif)

    if rep.entite_origine_id:
        _notifier_remise_au_came(rep, art)
    return rep


def _notifier_remise_au_came(reparation, article):
    """Prévient les demandeurs de l'entité qu'un article quitte ses avoirs.

    Envoi « au mieux » : un incident SMTP est journalisé mais ne remet jamais
    en cause l'opération de stock déjà validée.
    """
    entite = reparation.entite_origine
    if not entite:
        return
    destinataires = [
        utilisateur.email.strip()
        for utilisateur in Utilisateur.objects.filter(
            role='demandeur', actif=True, entites=entite,
        )
        if (utilisateur.email or '').strip()
    ]
    if not destinataires:
        return

    from .emails import envoyer_email

    try:
        envoyer_email(
            "PAOSITRA SMART ASSET — Matériel remis au CAME",
            (
                f"Bonjour,\n\n"
                f"L'article {article.ref_article} ({article.type_article.nom_type_article}), "
                f"envoyé en réparation ({reparation.ref_reparation}), a été remis au stock "
                f"du CAME le {timezone.localtime(timezone.now()):%d/%m/%Y à %H:%M}.\n"
                f"Il ne fait plus partie des avoirs de l'entité {entite.nom_entite}.\n\n"
                "Vous pouvez suivre ce dossier dans « Mon stock » > Réparations de mes articles.\n\n"
                "PAOSITRA SMART ASSET"
            ),
            destinataires,
        )
    except Exception:
        logger.exception(
            "Notification e-mail non envoyée pour la réparation %s", reparation.ref_reparation,
        )


def restituer_a_entite(reparation, utilisateur, motif='', nom_agent=''):
    """Rend l'article réparé à son entité d'origine, sans passer par le stock CAME."""
    _verifier_role_strict(utilisateur, ROLES_MAINTENANCE, "restituer un article réparé à une entité")
    motif = (motif or '').strip()
    if not motif:
        raise ValidationError("La raison de la restitution à l'entité est obligatoire.")

    with transaction.atomic():
        rep = Reparation.objects.select_for_update(of=('self',)).select_related(
            'article__type_article', 'entite_origine'
        ).get(pk=reparation.pk)
        _verifier_dossier_non_bloque_hors_service(rep)
        if rep.decision_admin_statut == 'refusee' and rep.destination_refus != 'entite':
            raise ValidationError(
                "La décision administrative impose le retour au CAME."
            )
        if rep.etat != 'terminee':
            raise ValidationError("La réparation doit d'abord être marquée comme effectuée.")
        if not rep.entite_origine_id:
            raise ValidationError(
                "Cet article vient du stock du CAME : utilisez la remise en stock."
            )

        art = Article.objects.select_for_update().get(pk=rep.article_id)
        if art.statut != 'en_reparation':
            raise ValidationError(
                f"Cet article n'est pas en réparation (statut : {art.get_statut_display()})."
            )

        art.statut = 'sorti'
        art.entite_actuelle = rep.entite_origine
        art.save(update_fields=['statut', 'entite_actuelle'])

        rep.etat = 'restituee_entite'
        rep.date_restitution = timezone.now()
        rep.restituee_par = utilisateur
        rep.motif_retour = motif
        rep.save(update_fields=['etat', 'date_restitution', 'restituee_par', 'motif_retour'])

        Mouvement.objects.create(
            type_mouvement='restitution',
            article=art,
            entite=rep.entite_origine,
            utilisateur=utilisateur,
            utilisateur_nom_saisi=_nom_agent(utilisateur, nom_agent),
            utilisateur_role_saisi=utilisateur.get_role_display(),
            operation_ref=rep.ref_reparation,
        )
        generer_justificatif_reparation(rep, utilisateur, 'restituee_entite', motif)
    return rep


# ---------------------------------------------------------------------------
# STOCK DÉTENU PAR LES ENTITÉS (demandeur)
# ---------------------------------------------------------------------------

SENS_STOCK_ENTITE = {
    'sortie': 1,
    'retour': -1,
    'reintegration': -1,
    'perte': -1,
    'mise_hors_service': -1,
}


def stock_par_entite(entite_ids):
    """Quantités consommables et articles individualisés actuellement détenus."""
    entite_ids = [int(x) for x in entite_ids]
    if not entite_ids:
        return {
            'consommables': [],
            'consommables_par_entite': [],
            'articles': [],
            'synthese_entites': [],
        }

    entites_map = {
        entite.id: entite
        for entite in Entite.objects.filter(id__in=entite_ids).order_by('nom_entite', 'sigle_entite', 'type_entite')
    }

    totaux = {}
    totaux_par_entite = {}
    mouvements = (
        Mouvement.objects
        .filter(entite_id__in=entite_ids, type_article__isnull=False)
        .select_related('type_article__categorie', 'entite')
        .order_by('id')
    )
    for mouvement in mouvements:
        sens = SENS_STOCK_ENTITE.get(mouvement.type_mouvement)
        if sens is None:
            continue
        entree = totaux.setdefault(
            mouvement.type_article_id,
            {'type_article': mouvement.type_article, 'quantite': 0},
        )
        entree['quantite'] += sens * (mouvement.quantite or 0)

        if mouvement.entite_id:
            cle = (mouvement.entite_id, mouvement.type_article_id)
            entree_entite = totaux_par_entite.setdefault(
                cle,
                {
                    'entite': mouvement.entite,
                    'type_article': mouvement.type_article,
                    'quantite': 0,
                },
            )
            entree_entite['quantite'] += sens * (mouvement.quantite or 0)

    consommables = []
    for entree in sorted(totaux.values(), key=lambda x: x['type_article'].nom_type_article):
        if entree['quantite'] == 0:
            continue
        type_article = entree['type_article']
        consommables.append({
            'type_article': type_article.id,
            'type_article_nom': type_article.nom_type_article,
            'categorie_nom': type_article.categorie.nom_categorie,
            'nature': type_article.nature,
            'date_expiration': type_article.date_expiration,
            'jours_alerte': type_article.jours_alerte,
            'quantite': entree['quantite'],
        })

    consommables_par_entite = []
    conso_count_par_entite = {}
    for entree in sorted(
        totaux_par_entite.values(),
        key=lambda x: (
            x['entite'].nom_entite,
            x['entite'].sigle_entite,
            x['type_article'].nom_type_article,
        ),
    ):
        if entree['quantite'] == 0:
            continue
        entite = entree['entite']
        type_article = entree['type_article']
        conso_count_par_entite[entite.id] = conso_count_par_entite.get(entite.id, 0) + entree['quantite']
        consommables_par_entite.append({
            'entite_id': entite.id,
            'entite_nom': entite.nom_entite,
            'entite_sigle': entite.sigle_entite,
            'entite_type': entite.type_entite,
            'entite_type_libelle': entite.get_type_entite_display(),
            'type_article': type_article.id,
            'type_article_nom': type_article.nom_type_article,
            'categorie_nom': type_article.categorie.nom_categorie,
            'nature': type_article.nature,
            'date_expiration': type_article.date_expiration,
            'jours_alerte': type_article.jours_alerte,
            'quantite': entree['quantite'],
        })

    articles = list(
        Article.objects
        .filter(statut='sorti', entite_actuelle_id__in=entite_ids)
        .select_related('type_article__categorie', 'entite_actuelle')
        .order_by('entite_actuelle__nom_entite', 'entite_actuelle__sigle_entite', 'type_article__nom_type_article', 'ref_article')
    )
    articles_count_par_entite = {}
    articles_detenus = []
    for article in articles:
        entite = article.entite_actuelle
        if entite:
            articles_count_par_entite[entite.id] = articles_count_par_entite.get(entite.id, 0) + 1
        articles_detenus.append({
            'id': article.id,
            'ref_article': article.ref_article,
            'qr_code': article.qr_code,
            'num_serie': article.num_serie,
            'cle_licence': article.cle_licence,
            'type_article': article.type_article_id,
            'type_article_nom': article.type_article.nom_type_article,
            'categorie_nom': article.type_article.categorie.nom_categorie,
            'nature': article.type_article.nature,
            'entite_id': entite.id if entite else None,
            'entite_nom': entite.nom_entite if entite else None,
            'entite_sigle': entite.sigle_entite if entite else None,
            'entite_type': entite.type_entite if entite else None,
            'entite_type_libelle': entite.get_type_entite_display() if entite else None,
            'date_expiration': article.date_expiration_effective,
            'date_expiration_source': (
                'article' if article.date_expiration
                else ('type' if article.type_article.date_expiration else None)
            ),
            'jours_alerte': article.type_article.jours_alerte,
        })

    synthese_entites = []
    for entite in sorted(entites_map.values(), key=lambda e: (e.nom_entite, e.sigle_entite, e.type_entite)):
        nb_articles = articles_count_par_entite.get(entite.id, 0)
        qte_conso = conso_count_par_entite.get(entite.id, 0)
        synthese_entites.append({
            'entite_id': entite.id,
            'nom_entite': entite.nom_entite,
            'sigle_entite': entite.sigle_entite,
            'type_entite': entite.type_entite,
            'type_entite_libelle': entite.get_type_entite_display(),
            'nb_articles': nb_articles,
            'quantite_consommables': qte_conso,
            'total_materiel': nb_articles + qte_conso,
        })

    return {
        'consommables': consommables,
        'consommables_par_entite': consommables_par_entite,
        'articles': articles_detenus,
        'synthese_entites': synthese_entites,
    }
