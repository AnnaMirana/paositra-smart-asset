import functools
import secrets
import string
import os
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from datetime import timedelta
from django.utils import timezone

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import ProtectedError, Q
from django.http import HttpResponse, FileResponse, Http404
import mimetypes
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from rest_framework.parsers import JSONParser, FormParser, MultiPartParser
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.db import transaction

from . import etiquettes, services
from .emails import envoyer_email
from .models import (
    Article, BonSortie, Categorie, Entite, Entree, Fournisseur, Intervient,
    LigneBSortie, Mouvement, ProblemeReparation, Reparation, SolutionReparation,
    HistoriqueJustificatif,
    Sortie, TypeArticle, Utilisateur,
)
from .serializers import (
    ArticleSerializer, BonSortieSerializer, CategorieSerializer, DecisionLigneSerializer,
    DecisionAdministrativeHorsServiceSerializer, RefusHorsServiceSerializer,
    DiagnosticReparationInputSerializer,
    EntiteSerializer, EntreeSerializer, EnvoyerReparationInputSerializer,
    FournisseurSerializer, ImportEntreeCSVInputSerializer, IntervientSerializer,
    LigneBSortieInputSerializer, LigneBSortieSerializer, LigneEntreeInputSerializer,
    MouvementSerializer, ProblemeReparationSerializer, ReceptionEntreeInputSerializer,
    ReparationSerializer, RetourReparationInputSerializer, SolutionReparationSerializer,
    SortieInputSerializer, SortieSerializer, TerminerReparationInputSerializer,
    TypeArticleSerializer,
    UtilisateurProfileSerializer, verifier_document, UtilisateurCreationSerializer,
)

from rest_framework import serializers

    
def gerer_erreurs_metier(vue):
    """Traduit les erreurs levées par services.py en réponses HTTP lisibles (400 / 403)."""
    @functools.wraps(vue)
    def enveloppe(*args, **kwargs):
        try:
            return vue(*args, **kwargs)
        except DjangoValidationError as e:
            return Response({'erreur': ' '.join(e.messages)}, status=status.HTTP_400_BAD_REQUEST)
        except DjangoPermissionDenied as e:
            return Response({'erreur': str(e) or 'Action non autorisée.'}, status=status.HTTP_403_FORBIDDEN)
    return enveloppe


def _filtrer(queryset, request, champs):
    """Filtres simples, avec conversion explicite des paramètres booléens."""
    champs_booleens = {'gestion_individuelle'}
    for champ in champs:
        valeur = request.query_params.get(champ)
        if valeur is None or valeur == '':
            continue
        if champ in champs_booleens:
            normalisee = valeur.strip().lower()
            if normalisee in {'true', '1', 'oui'}:
                valeur = True
            elif normalisee in {'false', '0', 'non'}:
                valeur = False
            else:
                raise DRFValidationError({champ: 'Valeur booléenne invalide. Utilise true ou false.'})
        queryset = queryset.filter(**{champ: valeur})
    return queryset


def _role(user):
    return getattr(user, 'role', '')


def _est_admin(user):
    return bool(user and user.is_authenticated and (user.is_superuser or _role(user) == 'admin'))


def _reponse_fichier(fichier):
    if not fichier:
        raise Http404('Document non disponible.')
    try:
        fichier.open('rb')
    except (FileNotFoundError, OSError):
        raise Http404('Fichier introuvable sur le stockage.')
    nom = fichier.name.rsplit('/', 1)[-1]
    content_type = mimetypes.guess_type(nom)[0] or 'application/octet-stream'
    return FileResponse(fichier, as_attachment=False, filename=nom, content_type=content_type)


def _remplacer_justificatif(instance, champ, fichier, utilisateur, autoriser_csv=False):
    from .serializers import verifier_document
    verifier_document(fichier, autoriser_csv=autoriser_csv)
    ancien = getattr(instance, champ)
    if not ancien:
        raise DRFValidationError({champ: 'Aucun justificatif existant à remplacer.'})

    ancien.open('rb')
    contenu_ancien = ancien.read()
    ancien.close()
    nom_ancien = os.path.basename(ancien.name)
    ancien_archive = default_storage.save(
        f'historique/justificatifs/anciens/{timezone.now():%Y/%m}/{secrets.token_hex(8)}-{nom_ancien}',
        ContentFile(contenu_ancien),
    )

    nouveau_archive = default_storage.save(
        f'historique/justificatifs/nouveaux/{timezone.now():%Y/%m}/{secrets.token_hex(8)}-{os.path.basename(fichier.name)}',
        fichier,
    )
    HistoriqueJustificatif.objects.create(
        cible=instance,
        ancien_fichier=ancien_archive,
        nouveau_fichier=nouveau_archive,
        remplace_par=utilisateur,
    )
    setattr(instance, champ, fichier)
    instance.save(update_fields=[champ])
    return instance


def _exiger_roles(request, *roles):
    user = request.user
    if not user.is_authenticated or not getattr(user, 'actif', True):
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied('Compte inactif ou non authentifié.')
    if not (_est_admin(user) or _role(user) in roles):
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied('Votre rôle ne permet pas cette action.')


def _exiger_roles_strict(request, *roles):
    """Exige exactement l'un des rôles demandés, sans exemption administrateur."""
    user = request.user
    if not user.is_authenticated or not getattr(user, 'actif', True):
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied('Compte inactif ou non authentifié.')
    if _role(user) not in roles:
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied('Votre rôle ne permet pas cette action.')


def _nom_utilisateur_export(utilisateur):
    if not utilisateur:
        return ''
    return utilisateur.get_full_name().strip() or utilisateur.username


def _stock_reserve_export(type_article):
    if not hasattr(type_article, '_stock_reserve_export'):
        type_article._stock_reserve_export = services.stock_reserve(type_article)
    return type_article._stock_reserve_export


class ExporterMixin:
    """Exports Excel/PDF basés sur le queryset déjà filtré par les permissions."""
    export_columns = ()
    export_title = 'Export de données'
    noms_filtres_export = {
        'article': 'Article',
        'bon_sortie': 'Bon de sortie',
        'categorie': 'Catégorie',
        'entite': 'Entité',
        'etat_ligne': 'État',
        'gestion_individuelle': 'Suivi individualisé',
        'ligne_entree': 'Entrée',
        'ligne_bsortie': 'Ligne du bon',
        'nature': 'Nature',
        'probleme': 'Problème',
        'search': 'Recherche',
        'statut': 'Statut',
        'type_article': 'Type d’article',
        'type_mouvement': 'Type de mouvement',
    }

    def _filtres_export(self):
        filtres = {}
        resolutions = {
            'categorie': (Categorie, 'nom_categorie'),
            'entite': (Entite, None),
            'probleme': (ProblemeReparation, 'libelle'),
            'type_article': (TypeArticle, 'nom_type_article'),
        }
        for cle, valeur in self.request.query_params.items():
            if cle not in self.noms_filtres_export or not valeur:
                continue
            modele = resolutions.get(cle)
            if modele:
                classe, champ = modele
                try:
                    recherche = classe.objects.filter(pk=valeur)
                    affichage = (
                        str(recherche.first()) if champ is None
                        else recherche.values_list(champ, flat=True).first()
                    )
                    if affichage:
                        valeur = affichage
                except (TypeError, ValueError):
                    pass
            filtres[self.noms_filtres_export[cle]] = valeur
        return filtres

    def _lignes_export(self):
        if not self.export_columns:
            raise NotImplementedError(
                f'{self.__class__.__name__} doit définir ses colonnes métier exportables.'
            )
        queryset = self.filter_queryset(self.get_queryset())
        colonnes = [nom for nom, _ in self.export_columns]
        lignes = []
        for obj in queryset:
            ligne = []
            for _, extracteur in self.export_columns:
                ligne.append(
                    getattr(self, extracteur)(obj)
                    if isinstance(extracteur, str)
                    else extracteur(obj)
                )
            lignes.append(ligne)
        if not lignes:
            lignes = [['Aucun enregistrement'] + [''] * (len(colonnes) - 1)]
        return colonnes, lignes

    @action(detail=False, methods=['get'], url_path='export-excel')
    def export_excel(self, request):
        colonnes, lignes = self._lignes_export()
        contenu = etiquettes.generer_excel_export_liste(
            self.export_title, colonnes, lignes, self._filtres_export(),
        )
        response = HttpResponse(
            contenu,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response['Content-Disposition'] = f'attachment; filename="{self.basename if hasattr(self, "basename") else "export"}.xlsx"'
        return response

    @action(detail=False, methods=['get'], url_path='export-pdf')
    def export_pdf(self, request):
        colonnes, lignes = self._lignes_export()
        pdf = etiquettes.generer_pdf_export_liste(
            self.export_title, colonnes, lignes, self._filtres_export(),
        )
        response = HttpResponse(pdf, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{self.basename if hasattr(self, "basename") else "export"}.pdf"'
        return response


class SuppressionProtegeeMixin:
    """Une donnée déjà utilisée ne se supprime pas : réponse claire au lieu d'une erreur 500."""
    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {'erreur': "Suppression impossible : cet élément est utilisé par d'autres données (historique conservé)."},
                status=status.HTTP_409_CONFLICT,
            )


# ----- Référentiels -----

class CategorieViewSet(ExporterMixin, SuppressionProtegeeMixin, viewsets.ModelViewSet):
    queryset = Categorie.objects.all().order_by('nom_categorie')
    serializer_class = CategorieSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Catégories'
    export_columns = (
        ('Catégorie', lambda obj: obj.nom_categorie),
    )

    def _controle_ecriture(self):
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            _exiger_roles(self.request, 'admin')

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self._controle_ecriture()


class FournisseurViewSet(ExporterMixin, SuppressionProtegeeMixin, viewsets.ModelViewSet):
    queryset = Fournisseur.objects.all().order_by('nom_fournisseur')
    serializer_class = FournisseurSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Fournisseurs'
    export_columns = (
        ('Fournisseur', lambda obj: obj.nom_fournisseur),
        ('Informations', lambda obj: obj.informations or ''),
    )

    def _controle_ecriture(self):
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            _exiger_roles(self.request, 'admin')

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self._controle_ecriture()


class EntiteViewSet(ExporterMixin, SuppressionProtegeeMixin, viewsets.ModelViewSet):
    queryset = Entite.objects.all().order_by('nom_entite')
    serializer_class = EntiteSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Entités'
    export_columns = (
        ('Lieu', lambda obj: obj.nom_entite),
        ('Service', lambda obj: obj.sigle_entite),
        ('Type', lambda obj: obj.get_type_entite_display()),
    )

    def _controle_ecriture(self):
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            _exiger_roles(self.request, 'admin')

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self._controle_ecriture()

    def get_queryset(self):
        return _filtrer(super().get_queryset(), self.request, ['type_entite'])


class TypeArticleViewSet(ExporterMixin, SuppressionProtegeeMixin, viewsets.ModelViewSet):
    queryset = TypeArticle.objects.select_related('categorie').all().order_by('nom_type_article')
    serializer_class = TypeArticleSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Types d’articles et stock'
    export_columns = (
        ('Type d’article', lambda obj: obj.nom_type_article),
        ('Catégorie', lambda obj: obj.categorie.nom_categorie),
        ('Marque', lambda obj: obj.marque or ''),
        ('Nature', lambda obj: obj.get_nature_display()),
        ('Suivi individualisé', lambda obj: 'Oui' if obj.gestion_individuelle else 'Non'),
        ('Stock physique', lambda obj: obj.quantite_stock),
        ('Stock réservé', _stock_reserve_export),
        ('Stock disponible', lambda obj: obj.quantite_stock - _stock_reserve_export(obj)),
        ('Expiration', lambda obj: obj.date_expiration),
    )

    def _controle_ecriture(self):
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            _exiger_roles(self.request, 'admin')

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self._controle_ecriture()
        if (
            getattr(self, 'action', None) in ('stock', 'references_came', 'export_excel', 'export_pdf')
            and _role(request.user) == 'demandeur'
            and not _est_admin(request.user)
        ):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied(
                "Le stock général est réservé aux agents habilités. "
                "Consultez « Mon stock » pour vos articles."
            )

    def get_queryset(self):
        queryset = _filtrer(
            super().get_queryset(), self.request,
            ['categorie', 'gestion_individuelle', 'nature'],
        )
        recherche = (self.request.query_params.get('search') or '').strip()
        if recherche:
            queryset = queryset.filter(
                Q(nom_type_article__icontains=recherche)
                | Q(marque__icontains=recherche)
            )
        return queryset

    @action(detail=True, methods=['get'])
    def stock(self, request, pk=None):
        type_article = self.get_object()
        reserve = services.stock_reserve(type_article)
        return Response({
            'type_article': type_article.nom_type_article,
            'gestion_individuelle': type_article.gestion_individuelle,
            'quantite_stock': services.stock_disponible(type_article),
            'quantite_reservee': reserve,
            'stock_disponible_pour_autorisation': type_article.quantite_stock - reserve,
        })

    @action(detail=True, methods=['get'], url_path='references-came')
    def references_came(self, request, pk=None):
        """Liste simple des références actuellement présentes au stock CAME."""
        type_article = self.get_object()
        if not type_article.gestion_individuelle:
            return Response({
                'type_article': type_article.nom_type_article,
                'gestion_individuelle': False,
                'references': [],
            })
        references = list(
            Article.objects
            .filter(
                type_article=type_article,
                statut='en_stock',
                entite_actuelle__isnull=True,
            )
            .order_by('ref_article', 'id')
            .values('id', 'ref_article', 'qr_code')
        )
        return Response({
            'type_article': type_article.nom_type_article,
            'gestion_individuelle': True,
            'count': len(references),
            'references': references,
        })


class ArticleViewSet(ExporterMixin, viewsets.ReadOnlyModelViewSet):
    # Lecture seule : un Article naît toujours d'une entrée (services.enregistrer_ligne_entree).
    queryset = Article.objects.select_related(
        'type_article__categorie', 'entite_actuelle'
    ).order_by('id')
    serializer_class = ArticleSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Articles'
    export_columns = (
        ('Référence', lambda obj: obj.ref_article),
        ('N° de série', lambda obj: obj.num_serie or ''),
        ('Type d’article', lambda obj: obj.type_article.nom_type_article),
        ('Catégorie', lambda obj: obj.type_article.categorie.nom_categorie),
        ('Statut', lambda obj: obj.get_statut_display()),
        ('Lieu détenteur', lambda obj: obj.entite_actuelle.nom_entite if obj.entite_actuelle else 'CAME'),
        ('Service détenteur', lambda obj: obj.entite_actuelle.sigle_entite if obj.entite_actuelle else ''),
        ('Expiration', lambda obj: obj.date_expiration_effective),
    )

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if _role(user) == 'demandeur' and not _est_admin(user):
            ids = list(user.entites.values_list('id', flat=True))
            if len(ids) != 1:
                return qs.none()
            qs = qs.filter(entite_actuelle_id=ids[0])
        qs = _filtrer(
            qs, self.request,
            ['type_article', 'statut', 'entite_actuelle', 'ligne_entree'],
        )
        recherche = (self.request.query_params.get('search') or '').strip()
        if recherche:
            qs = qs.filter(
                Q(ref_article__icontains=recherche)
                | Q(num_serie__icontains=recherche)
                | Q(cle_licence__icontains=recherche)
                | Q(qr_code__icontains=recherche)
                | Q(entite_actuelle__nom_entite__icontains=recherche)
            )
        return qs

    @action(detail=True, methods=['get'], url_path='qr-svg')
    def qr_svg(self, request, pk=None):
        article = self.get_object()
        valeur = (article.ref_article or '').strip()
        if not valeur:
            raise Http404('Code QR indisponible pour cet article.')
        svg = etiquettes.generer_qr_svg(valeur)
        return HttpResponse(svg, content_type='image/svg+xml')

    @action(detail=False, methods=['get'], url_path='etiquettes-qr')
    def etiquettes_qr(self, request):
        qs = self.get_queryset().filter(type_article__gestion_individuelle=True)
        ids_brut = (request.query_params.get('ids') or '').strip()
        if ids_brut:
            try:
                ids = [int(x) for x in ids_brut.split(',') if x.strip()]
            except ValueError:
                raise DRFValidationError({'ids': 'Liste d’identifiants invalide.'})
            qs = qs.filter(pk__in=ids)
        entree_id = request.query_params.get('entree')
        if entree_id:
            qs = qs.filter(ligne_entree__entree_id=entree_id)
        articles = list(qs.order_by('type_article__nom_type_article', 'ref_article', 'id'))
        if not articles:
            return Response(
                {'erreur': "Aucun article individualisé trouvé pour l'impression des étiquettes."},
                status=status.HTTP_404_NOT_FOUND,
            )
        pdf = etiquettes.generer_pdf_etiquettes_qr(articles)
        response = HttpResponse(pdf, content_type='application/pdf')
        response['Content-Disposition'] = 'inline; filename="etiquettes-qr.pdf"'
        return response

    @action(detail=False, methods=['get'], url_path='scanner')
    def scanner(self, request):
        code = (request.query_params.get('code') or '').strip()
        if not code:
            raise DRFValidationError({'code': 'Saisissez ou scannez un code QR.'})
        article = (
            Article.objects
            .select_related('type_article__categorie', 'entite_actuelle')
            .filter(qr_code__iexact=code)
            .first()
        )
        if article is None:
            article = (
                Article.objects
                .select_related('type_article__categorie', 'entite_actuelle')
                .filter(ref_article__iexact=code)
                .first()
            )
        if article is None:
            return Response(
                {'erreur': f"Aucun article trouvé pour le code « {code} »."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if not self.get_queryset().filter(pk=article.pk).exists():
            return Response(
                {'erreur': "Vous n'êtes pas autorisé à consulter la fiche de cet article."},
                status=status.HTTP_403_FORBIDDEN,
            )
        mouvements_qs = Mouvement.objects.filter(article=article).order_by('-date_mouvement', '-id')
        user = request.user
        if _role(user) == 'demandeur' and not _est_admin(user):
            entite_ids = list(user.entites.values_list('id', flat=True))
            mouvements_qs = mouvements_qs.filter(entite_id__in=entite_ids)
        return Response({
            'article': ArticleSerializer(article, context={'request': request}).data,
            'mouvements': MouvementSerializer(mouvements_qs, many=True, context={'request': request}).data,
        })

    @action(detail=False, methods=['post'], url_path='generer-qr-manquants')
    def generer_qr_manquants(self, request):
        _exiger_roles(request, 'admin')
        verifier = request.query_params.get('verifier') in ('1', 'true', 'oui') or bool(
            request.data.get('dry_run')
        )
        rapport = services.generer_qr_retroactifs(dry_run=verifier)
        return Response(rapport)


# ----- Entrées -----

class EntreeViewSet(ExporterMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                    mixins.ListModelMixin, viewsets.GenericViewSet):
    # Pas de suppression : une entrée a modifié le stock (jamais de suppression, correction tracée).
    queryset = Entree.objects.select_related(
        'fournisseur', 'utilisateur', 'reception_confirmee_par',
    ).prefetch_related('lignes__type_article', 'lignes__articles').order_by('-id')
    serializer_class = EntreeSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Entrées en stock'
    export_columns = (
        ('Référence', lambda obj: obj.ref_entree),
        ('Date d’arrivée', lambda obj: obj.date_entree),
        ('Origine', lambda obj: obj.get_origine_display()),
        ('Fournisseur', lambda obj: obj.fournisseur.nom_fournisseur if obj.fournisseur else '—'),
        ('Statut', lambda obj: obj.get_statut_display()),
        ('Enregistrée par', lambda obj: _nom_utilisateur_export(obj.utilisateur)),
        ('Réception confirmée par', lambda obj: _nom_utilisateur_export(obj.reception_confirmee_par)),
        ('Type d’article', None),
        ('Quantité attendue', None),
        ('Quantité reçue', None),
        ('Référence reçue / suivi', None),
    )
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            _exiger_roles(request, 'agent_dsid', 'agent_came')

    def get_queryset(self):
        qs = super().get_queryset()
        if _role(self.request.user) == 'demandeur' and not _est_admin(self.request.user):
            return qs.none()
        return qs

    def _lignes_export(self):
        colonnes = [nom for nom, _ in self.export_columns]
        lignes = []
        queryset = self.filter_queryset(self.get_queryset())
        for entree in queryset:
            base = [
                entree.ref_entree,
                entree.date_entree,
                entree.get_origine_display(),
                entree.fournisseur.nom_fournisseur if entree.fournisseur else '—',
                entree.get_statut_display(),
                _nom_utilisateur_export(entree.utilisateur),
                _nom_utilisateur_export(entree.reception_confirmee_par),
            ]
            lignes_entree = list(entree.lignes.all())
            if not lignes_entree:
                lignes.append(base + ['', '', '', ''])
                continue
            for ligne in lignes_entree:
                articles = list(ligne.articles.all().order_by('ref_article'))
                references = [article.ref_article for article in articles]
                if not references:
                    references = [
                        'Suivi par quantité' if not ligne.type_article.gestion_individuelle
                        else 'Aucune référence reçue',
                    ]
                for reference in references:
                    lignes.append(base + [
                        ligne.type_article.nom_type_article,
                        ligne.quantite,
                        ligne.quantite_recue,
                        reference,
                    ])
        if not lignes:
            lignes = [['Aucun enregistrement'] + [''] * (len(colonnes) - 1)]
        return colonnes, lignes

    def perform_create(self, serializer):
        serializer.save(utilisateur=self.request.user)

    @action(detail=True, methods=['get'], url_path='document')
    def document(self, request, pk=None):
        entree = self.get_object()
        return _reponse_fichier(entree.document_fichier)

    @action(detail=True, methods=['post'], url_path='televerser-document', parser_classes=[MultiPartParser, FormParser])
    def televerser_document(self, request, pk=None):
        _exiger_roles(request, 'agent_dsid', 'agent_came')
        entree = self.get_object()
        if entree.document_fichier:
            raise DRFValidationError({
                'document_fichier': "Un document justificatif est déjà enregistré pour cette entrée et ne peut pas être remplacé."
            })
        fichier = request.FILES.get('document_fichier')
        if not fichier:
            raise DRFValidationError({'document_fichier': 'Choisissez le document de l’entrée.'})
        verifier_document(fichier, autoriser_csv=True)
        entree.document_fichier = fichier
        entree.save(update_fields=['document_fichier'])
        return Response(EntreeSerializer(entree, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='remplacer-document', parser_classes=[MultiPartParser, FormParser])
    def remplacer_document(self, request, pk=None):
        _exiger_roles(request, 'agent_came')
        entree = self.get_object()
        fichier = request.FILES.get('document_fichier')
        if not fichier:
            raise DRFValidationError({'document_fichier': 'Choisissez le nouveau justificatif.'})
        entree = _remplacer_justificatif(
            entree, 'document_fichier', fichier, request.user, autoriser_csv=True,
        )
        return Response(EntreeSerializer(entree, context={'request': request}).data)

    @action(detail=True, methods=['get'], url_path='imprimer-pdf')
    def imprimer_pdf(self, request, pk=None):
        entree = self.get_object()
        pdf = etiquettes.generer_pdf_entree(entree)
        response = HttpResponse(pdf, content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="entree-{entree.id}.pdf"'
        return response

    @action(detail=True, methods=['get'], url_path='imprimer-excel')
    def imprimer_excel(self, request, pk=None):
        entree = self.get_object()
        contenu = etiquettes.generer_excel_entree(entree)
        response = HttpResponse(
            contenu,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response['Content-Disposition'] = f'attachment; filename="entree-{entree.id}.xlsx"'
        return response

    @action(detail=True, methods=['post'], serializer_class=LigneEntreeInputSerializer)
    @gerer_erreurs_metier
    def ajouter_ligne(self, request, pk=None):
        entree = self.get_object()
        donnees = self.get_serializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        type_article = donnees.validated_data['type_article']
        quantite = donnees.validated_data['quantite']

        ligne = services.ajouter_ligne_entree_en_attente(
            entree=entree,
            type_article=type_article,
            quantite=quantite,
        )
        return Response({
            'ligne_id': ligne.id,
            'type_article': type_article.nom_type_article,
            'quantite': quantite,
            'gestion_individuelle': type_article.gestion_individuelle,
            'statut_entree': entree.statut,
            'message': "Ligne enregistrée. Le stock sera crédité après confirmation de réception par le CAME.",
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], serializer_class=ReceptionEntreeInputSerializer)
    @gerer_erreurs_metier
    def confirmer_reception(self, request, pk=None):
        entree = self.get_object()
        donnees = self.get_serializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        receptions = {
            item['ligne']: {
                'quantite_recue': item['quantite_recue'],
                'articles': item.get('articles', []),
            }
            for item in donnees.validated_data['receptions']
        }
        entree = services.confirmer_reception_entree(entree, request.user, receptions)
        return Response(EntreeSerializer(entree, context={'request': request}).data)

    @action(detail=False, methods=['post'], url_path='importer-csv',
            parser_classes=[MultiPartParser, FormParser])
    @gerer_erreurs_metier
    def importer_csv(self, request):
        _exiger_roles(request, 'agent_dsid', 'agent_came')
        fichier = request.FILES.get('fichier')
        if not fichier:
            raise DRFValidationError({'fichier': 'Choisissez le fichier CSV à importer.'})
        if not fichier.name.lower().endswith('.csv'):
            raise DRFValidationError({'fichier': 'Le fichier doit être un CSV.'})
        donnees = ImportEntreeCSVInputSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        verifier = request.query_params.get('verifier') in ('1', 'true', 'oui')

        entree, rapport = services.importer_reception_csv(
            fichier=fichier,
            utilisateur=request.user,
            ref_entree=donnees.validated_data['ref_entree'],
            date_entree=donnees.validated_data['date_entree'],
            origine=donnees.validated_data['origine'],
            fournisseur=donnees.validated_data.get('fournisseur'),
            verifier_seulement=verifier,
        )
        if entree is None:
            corps = {'rapport': rapport}
            if not rapport['valide']:
                corps['erreur'] = (
                    f"Le fichier contient {len(rapport['erreurs'])} erreur(s) : "
                    "corrigez-le puis recommencez."
                )
                return Response(corps, status=status.HTTP_400_BAD_REQUEST)
            return Response(corps)

        return Response({
            'entree': EntreeSerializer(entree, context={'request': request}).data,
            'rapport': rapport,
        }, status=status.HTTP_201_CREATED)


# ----- Bons de sortie (workflow) -----

class BonSortieViewSet(ExporterMixin, SuppressionProtegeeMixin, viewsets.ModelViewSet):
    queryset = BonSortie.objects.select_related(
        'entite', 'utilisateur', 'autorite_choisie_par',
    ).prefetch_related(
        'sorties', 'lignes__type_article', 'lignes__lignes_sortie',
    ).all().order_by('-id')
    serializer_class = BonSortieSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Bons de sortie'
    export_columns = (
        ('Référence', lambda obj: obj.reference_bs),
        ('Date', lambda obj: obj.date_bs),
        ('Lieu', lambda obj: obj.entite.nom_entite),
        ('Service', lambda obj: obj.entite.sigle_entite),
        ('Type d’entité', lambda obj: obj.entite.get_type_entite_display()),
        ('Demandeur', lambda obj: _nom_utilisateur_export(obj.utilisateur)),
        ('Statut', lambda obj: obj.get_statut_display()),
        ('Autorité désignée', lambda obj: obj.get_autorite_choisie_display() if obj.autorite_choisie else '—'),
        ('Type d’article', None),
        ('Quantité demandée', None),
        ('Quantité proposée DSID', None),
        ('Quantité validée', None),
        ('Quantité livrée', None),
        ('État de la ligne', None),
    )

    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def _lignes_export(self):
        colonnes = [nom for nom, _ in self.export_columns]
        lignes = []
        queryset = self.filter_queryset(self.get_queryset())
        for bon in queryset:
            base = [
                bon.reference_bs,
                bon.date_bs,
                bon.entite.nom_entite,
                bon.entite.sigle_entite,
                bon.entite.get_type_entite_display(),
                _nom_utilisateur_export(bon.utilisateur),
                bon.get_statut_display(),
                bon.get_autorite_choisie_display() if bon.autorite_choisie else '—',
            ]
            lignes_bon = list(bon.lignes.all().order_by('id'))
            if not lignes_bon:
                lignes.append(base + ['', '', '', '', '', ''])
                continue
            for ligne in lignes_bon:
                quantite_livree = sum(
                    sortie.quantite_livree
                    for sortie in ligne.lignes_sortie.all()
                )
                lignes.append(base + [
                    ligne.type_article.nom_type_article,
                    ligne.quantite_demandee,
                    ligne.quantite_autorisee,
                    ligne.quantite_validee,
                    quantite_livree,
                    ligne.get_etat_ligne_display(),
                ])
        if not lignes:
            lignes = [['Aucun enregistrement'] + [''] * (len(colonnes) - 1)]
        return colonnes, lignes

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        role = _role(user)
        if role == 'agent_validation' and not _est_admin(user):
            return qs.none()
        if role == 'demandeur' and not _est_admin(user):
            entite_ids = list(user.entites.values_list('id', flat=True))
            if len(entite_ids) != 1:
                return qs.none()
            qs = qs.filter(entite_id=entite_ids[0], utilisateur=user)
        elif role == 'agent_came' and not _est_admin(user):
            qs = qs.filter(statut__in=['valide', 'partiellement_sorti', 'sorti', 'cloture'])
        elif role in ('dg', 'dga', 'directeur_dsid') and not _est_admin(user):
            qs = qs.filter(autorite_choisie=role)
        qs = _filtrer(qs, self.request, ['statut', 'entite'])
        return qs

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            if getattr(self, 'action', None) == 'choisir_autorite':
                _exiger_roles(request, 'agent_dsid')
            else:
                _exiger_roles(request, 'demandeur', 'agent_direction')

    def perform_create(self, serializer):
        user = self.request.user
        if _role(user) == 'demandeur' and not _est_admin(user):
            ids = list(user.entites.values_list('id', flat=True))
            if len(ids) != 1:
                raise DRFValidationError({'entite': 'Le compte demandeur doit être associé à exactement une entité par l’administrateur.'})
            serializer.save(utilisateur=user, entite_id=ids[0])
        else:
            serializer.save(utilisateur=user)

    def perform_update(self, serializer):
        if not _est_admin(self.request.user) and serializer.instance.utilisateur_id != self.request.user.id:
            raise DRFValidationError('Vous ne pouvez modifier que vos propres bons.')
        if serializer.instance.statut != 'brouillon':
            raise DRFValidationError("Un bon de sortie soumis ne peut plus être modifié.")
        if _role(self.request.user) == 'demandeur' and not _est_admin(self.request.user):
            ids = list(self.request.user.entites.values_list('id', flat=True))
            if len(ids) != 1:
                raise DRFValidationError({'entite': 'Compte demandeur sans entité unique.'})
            serializer.save(entite_id=ids[0])
        else:
            serializer.save()

    def perform_destroy(self, instance):
        if instance.statut != 'brouillon':
            raise DRFValidationError("Seul un brouillon peut être supprimé.")
        instance.delete()

    @action(detail=True, methods=['post'], serializer_class=LigneBSortieInputSerializer)
    def ajouter_ligne(self, request, pk=None):
        bon_sortie = self.get_object()
        if bon_sortie.statut != 'brouillon':
            return Response(
                {'erreur': "On ne peut ajouter une ligne qu'à un brouillon."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        donnees = self.get_serializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        ligne = LigneBSortie.objects.create(
            bon_sortie=bon_sortie,
            type_article=donnees.validated_data['type_article'],
            quantite_demandee=donnees.validated_data['quantite_demandee'],
        )
        return Response(LigneBSortieSerializer(ligne).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'], url_path='document')
    def document(self, request, pk=None):
        bs = self.get_object()
        return _reponse_fichier(bs.document_fichier)

    @action(detail=True, methods=['post'], url_path='televerser-document', parser_classes=[MultiPartParser, FormParser])
    def televerser_document(self, request, pk=None):
        bs = self.get_object()
        if not _est_admin(request.user) and (bs.utilisateur_id != request.user.id or _role(request.user) not in ('demandeur', 'agent_direction')):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Seul le demandeur créateur peut déposer le justificatif du bon.')
        if bs.document_fichier:
            raise DRFValidationError({
                'document_fichier': "Un justificatif est déjà enregistré pour ce bon de sortie et ne peut pas être remplacé."
            })
        fichier = request.FILES.get('document_fichier')
        if not fichier:
            raise DRFValidationError({'document_fichier': 'Choisissez un fichier.'})
        verifier_document(fichier)
        bs.document_fichier = fichier
        bs.save(update_fields=['document_fichier'])
        return Response(BonSortieSerializer(bs, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='remplacer-document', parser_classes=[MultiPartParser, FormParser])
    def remplacer_document(self, request, pk=None):
        bs = self.get_object()
        if not _est_admin(request.user) and (
            bs.utilisateur_id != request.user.id
            or _role(request.user) not in ('demandeur', 'agent_direction')
        ):
            raise PermissionDenied('Seul le demandeur créateur ou un administrateur peut remplacer le justificatif.')
        fichier = request.FILES.get('document_fichier')
        if not fichier:
            raise DRFValidationError({'document_fichier': 'Choisissez le nouveau justificatif.'})
        bs = _remplacer_justificatif(bs, 'document_fichier', fichier, request.user)
        return Response(BonSortieSerializer(bs, context={'request': request}).data)

    @action(detail=True, methods=['get'], url_path='imprimer-pdf')
    def imprimer_pdf(self, request, pk=None):
        bs = self.get_object()
        pdf = etiquettes.generer_pdf_bon_sortie(bs)
        response = HttpResponse(pdf, content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="bon-sortie-{bs.id}.pdf"'
        return response

    @action(detail=True, methods=['get'], url_path='imprimer-excel')
    def imprimer_excel(self, request, pk=None):
        bs = self.get_object()
        contenu = etiquettes.generer_excel_bon_sortie(bs)
        response = HttpResponse(
            contenu,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response['Content-Disposition'] = f'attachment; filename="bon-sortie-{bs.id}.xlsx"'
        return response

    @action(detail=True, methods=['post'], serializer_class=BonSortieSerializer)
    @gerer_erreurs_metier
    def soumettre(self, request, pk=None):
        """BROUILLON -> EN_ATTENTE_CHOIX_AUTORITE."""
        bon_sortie = services.soumettre_bon_sortie(self.get_object(), request.user)
        return Response(BonSortieSerializer(bon_sortie).data)

    @action(detail=True, methods=['post'], serializer_class=serializers.Serializer)
    @gerer_erreurs_metier
    def choisir_autorite(self, request, pk=None):
        """Le DSID désigne une autorité unique pour tout le Bon de Sortie."""
        autorite = request.data.get('autorite')
        bon_sortie = services.choisir_autorite(self.get_object(), request.user, autorite)
        return Response(BonSortieSerializer(bon_sortie).data)


class LigneBSortieViewSet(ExporterMixin, viewsets.ReadOnlyModelViewSet):
    """
    Lignes de demande. Filtres : ?bon_sortie=, ?etat_ligne=, ?type_article=.
    L'autorité choisie par le DSID traite les lignes une par une.
    """
    queryset = LigneBSortie.objects.select_related('bon_sortie', 'type_article').order_by('id')
    serializer_class = LigneBSortieSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Lignes des bons de sortie'
    export_columns = (
        ('Bon de sortie', lambda obj: obj.bon_sortie.reference_bs),
        ('Type d’article', lambda obj: obj.type_article.nom_type_article),
        ('Quantité demandée', lambda obj: obj.quantite_demandee),
        ('Quantité proposée DSID', lambda obj: obj.quantite_autorisee),
        ('Quantité validée', lambda obj: obj.quantite_validee),
        ('Quantité livrée', lambda obj: sum(l.quantite_livree for l in obj.lignes_sortie.all())),
        ('État', lambda obj: obj.get_etat_ligne_display()),
    )

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if _role(user) == 'agent_validation' and not _est_admin(user):
            return qs.none()
        if _role(user) == 'demandeur' and not _est_admin(user):
            ids = list(user.entites.values_list('id', flat=True))
            if len(ids) != 1:
                return qs.none()
            qs = qs.filter(bon_sortie__entite_id=ids[0], bon_sortie__utilisateur=user)
        elif _role(user) == 'agent_came' and not _est_admin(user):
            qs = qs.filter(bon_sortie__statut__in=['valide', 'partiellement_sorti', 'sorti', 'cloture'])
        elif _role(user) in ('dg', 'dga', 'directeur_dsid') and not _est_admin(user):
            qs = qs.filter(bon_sortie__autorite_choisie=_role(user))
        return _filtrer(qs, self.request, ['bon_sortie', 'etat_ligne', 'type_article'])

    @action(detail=True, methods=['post'], serializer_class=DecisionLigneSerializer)
    @gerer_erreurs_metier
    def decider(self, request, pk=None):
        """DSID : fixe la quantité autorisée par ligne (0 = refus, motif obligatoire)."""
        ligne = self.get_object()
        decision = self.get_serializer(data=request.data)
        decision.is_valid(raise_exception=True)
        ligne = services.decider_ligne_dsid(
            ligne, request.user, decision.validated_data['quantite'], decision.validated_data.get('motif', ''),
        )
        return Response(LigneBSortieSerializer(ligne).data)

    @action(detail=True, methods=['post'], serializer_class=DecisionLigneSerializer)
    @gerer_erreurs_metier
    def autoriser(self, request, pk=None):
        """Autorité désignée : valide (quantité proposée) ou refuse (0 + motif) la ligne."""
        ligne = self.get_object()
        decision = self.get_serializer(data=request.data)
        decision.is_valid(raise_exception=True)
        ligne = services.autoriser_ligne(
            ligne, request.user, decision.validated_data['quantite'], decision.validated_data.get('motif', ''),
        )
        return Response(LigneBSortieSerializer(ligne).data)




class IntervientViewSet(ExporterMixin, viewsets.ReadOnlyModelViewSet):
    """Historique des décisions de l’autorité (et anciennes validations conservées), en lecture seule."""
    queryset = Intervient.objects.select_related(
        'ligne_bsortie__bon_sortie', 'ligne_bsortie__type_article', 'utilisateur',
    ).all().order_by('-date_intervention')
    serializer_class = IntervientSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Décisions des bons de sortie'
    export_columns = (
        ('Bon de sortie', lambda obj: obj.ligne_bsortie.bon_sortie.reference_bs),
        ('Type d’article', lambda obj: obj.ligne_bsortie.type_article.nom_type_article),
        ('Étape', lambda obj: obj.get_role_intervention_display()),
        ('Intervenant', lambda obj: _nom_utilisateur_export(obj.utilisateur)),
        ('Quantité décidée', lambda obj: obj.quantite_decidee),
        ('Motif', lambda obj: obj.motif or ''),
        ('Date de décision', lambda obj: obj.date_intervention),
    )

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if _role(user) == 'agent_validation' and not _est_admin(user):
            return qs.none()
        if _role(user) == 'demandeur' and not _est_admin(user):
            ids = list(user.entites.values_list('id', flat=True))
            if len(ids) != 1:
                return qs.none()
            # L'entité demandeuse voit les décisions et refus de SES bons uniquement.
            qs = qs.filter(ligne_bsortie__bon_sortie__entite_id=ids[0])
        elif _role(user) in ('dg', 'dga', 'directeur_dsid') and not _est_admin(user):
            qs = qs.filter(ligne_bsortie__bon_sortie__autorite_choisie=_role(user))
        return _filtrer(qs, self.request, ['ligne_bsortie', 'ligne_bsortie__bon_sortie', 'role_intervention'])


# ----- Sorties -----

class SortieViewSet(ExporterMixin, viewsets.ReadOnlyModelViewSet):
    # Lecture seule : une Sortie ne se crée que par /sorties/effectuer/ (BS validé uniquement).
    queryset = Sortie.objects.select_related(
        'bon_sortie__entite',
    ).prefetch_related('articles', 'lignes__type_article').all().order_by('-id')
    serializer_class = SortieSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Sorties physiques'
    export_columns = (
        ('Référence de sortie', lambda obj: obj.ref_sortie),
        ('Date', lambda obj: obj.date_sortie),
        ('Bon de sortie', lambda obj: obj.bon_sortie.reference_bs),
        ('Lieu', lambda obj: obj.bon_sortie.entite.nom_entite),
        ('Service', lambda obj: obj.bon_sortie.entite.sigle_entite),
        ('Quantité remise', lambda obj: obj.quantite),
        ('Articles remis', lambda obj: ', '.join(
            obj.articles.all().order_by('ref_article').values_list('ref_article', flat=True)
        )),
        ('Détail par type', lambda obj: ', '.join(
            f'{ligne.type_article.nom_type_article} ({ligne.quantite_livree})'
            for ligne in obj.lignes.all()
        )),
    )

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if _role(user) == 'demandeur' and not _est_admin(user):
            ids = list(user.entites.values_list('id', flat=True))
            if len(ids) != 1:
                return qs.none()
            qs = qs.filter(bon_sortie__entite_id=ids[0])
        return qs

    @action(detail=False, methods=['get'], url_path='options')
    def options_sortie(self, request):
        """Articles et quantités encore livrables pour un bon validé."""
        _exiger_roles(request, 'agent_came')
        bon_id = request.query_params.get('bon_sortie')
        if not bon_id:
            raise DRFValidationError({'bon_sortie': 'Indiquez le bon de sortie.'})
        try:
            bon = BonSortie.objects.get(pk=bon_id)
        except BonSortie.DoesNotExist:
            raise Http404('Bon de sortie introuvable.')
        if bon.statut not in ('valide', 'partiellement_sorti'):
            raise DRFValidationError({'bon_sortie': 'Ce bon ne peut pas encore être livré.'})

        resultat = []
        for ligne in bon.lignes.filter(etat_ligne__in=('validee', 'partiellement_sortie')).select_related('type_article'):
            deja = sum(x.quantite_livree for x in ligne.lignes_sortie.all())
            restant = max(0, (ligne.quantite_validee or 0) - deja)
            t = ligne.type_article
            articles = []
            if t.gestion_individuelle:
                articles = list(Article.objects.filter(type_article=t, statut='en_stock').order_by('ref_article').values('id', 'ref_article', 'num_serie', 'qr_code'))
            resultat.append({
                'ligne_bsortie': ligne.id,
                'type_article': t.id,
                'type_article_nom': t.nom_type_article,
                'gestion_individuelle': t.gestion_individuelle,
                'quantite_autorisee': ligne.quantite_validee or 0,
                'quantite_deja_livree': deja,
                'quantite_restante': restant,
                'stock_physique': t.quantite_stock,
                'articles_disponibles': articles,
            })
        return Response({'bon_sortie': bon.id, 'reference_bs': bon.reference_bs, 'demandeur': bon.utilisateur.get_full_name(), 'entite': str(bon.entite), 'lignes': resultat})

    @action(detail=False, methods=['post'], serializer_class=SortieInputSerializer, parser_classes=[JSONParser, FormParser, MultiPartParser])
    @gerer_erreurs_metier
    def effectuer(self, request):
        """CAME : enregistre les articles réellement remis, sans sélection automatique."""
        donnees = self.get_serializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        bon_sortie = donnees.validated_data['bon_sortie']
        lignes_livraison = donnees.validated_data.get('livraisons', [])
        ids_lignes = [ligne['ligne_bsortie'] for ligne in lignes_livraison]
        if len(ids_lignes) != len(set(ids_lignes)):
            raise DRFValidationError({'livraisons': 'Une ligne du bon ne peut apparaître qu’une seule fois.'})
        livraisons = {
            ligne['ligne_bsortie']: {
                'quantite_livree': ligne['quantite_livree'],
                'articles_ids': ligne.get('articles_ids', []),
            }
            for ligne in lignes_livraison
        }
        sortie = services.effectuer_sortie(
            bon_sortie, donnees.validated_data['date_sortie'], request.user, livraisons,
        )
        return Response(SortieSerializer(sortie, context={'request': request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'], url_path='bon-physique')
    def bon_physique(self, request, pk=None):
        """Génère le PDF imprimable à signer par le CAME et le réceptionnaire."""
        sortie = self.get_object()
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=18*mm, leftMargin=18*mm, topMargin=16*mm, bottomMargin=16*mm)
        styles = getSampleStyleSheet()
        mouvement_came = Mouvement.objects.filter(operation_ref=sortie.ref_sortie).first()
        nom_came = (mouvement_came.utilisateur_nom_saisi if mouvement_came else '') or 'Agent CAME'
        nom_receptionnaire = sortie.bon_sortie.utilisateur.get_full_name() or sortie.bon_sortie.utilisateur.username
        bs = sortie.bon_sortie
        autorite = bs.get_autorite_choisie_display() if bs.autorite_choisie else 'Non désignée'
        designation = ''
        if bs.autorite_choisie_par:
            designation = (
                f"Désignée par : {escape(bs.autorite_choisie_par.get_full_name() or bs.autorite_choisie_par.username)}"
            )
            if bs.autorite_choisie_le:
                designation += f" le {timezone.localtime(bs.autorite_choisie_le):%d/%m/%Y %H:%M}"
        decision = (
            Intervient.objects
            .filter(ligne_bsortie__bon_sortie=bs, role_intervention='autorisation')
            .select_related('utilisateur')
            .order_by('-date_intervention')
            .first()
        )
        decision_texte = ''
        if decision:
            decision_texte = (
                f"Décision enregistrée par : {escape(decision.utilisateur.get_full_name() or decision.utilisateur.username)}"
                f" ({escape(decision.utilisateur.get_role_display())})"
                f" le {timezone.localtime(decision.date_intervention):%d/%m/%Y %H:%M}"
            )
        elements = [
                etiquettes._entete_export_pdf(
                    f'Bon de sortie physique — {sortie.ref_sortie}',
                    timezone.now(),
                    largeur=doc.width,
                ),
                Spacer(1, 5*mm),
            Paragraph('<b>BON DE SORTIE PHYSIQUE</b>', styles['Heading1']),
            Paragraph(f"Référence : {escape(sortie.ref_sortie)}", styles['Normal']),
            Paragraph(f"Bon de demande : {escape(bs.reference_bs)}", styles['Normal']),
            Paragraph(f"Date de sortie : {sortie.date_sortie:%d/%m/%Y}", styles['Normal']),
            Paragraph(f"Entité bénéficiaire : {escape(str(bs.entite))}", styles['Normal']),
            Paragraph(f"Demandeur : {escape(nom_receptionnaire)}", styles['Normal']),
            Paragraph(f"Autorité désignée : {escape(autorite)}", styles['Normal']),
        ]
        if designation:
            elements.append(Paragraph(designation, styles['Normal']))
        if decision_texte:
            elements.append(Paragraph(decision_texte, styles['Normal']))
        elements.append(Spacer(1, 8*mm))
        rows = [['Désignation', 'Référence(s) physique(s)', 'Quantité remise']]
        for ligne in sortie.lignes.select_related('type_article'):
            refs = list(sortie.articles.filter(type_article=ligne.type_article).values_list('ref_article', flat=True))
            rows.append([escape(ligne.type_article.nom_type_article), escape(', '.join(refs)) if refs else 'Suivi par quantité', str(ligne.quantite_livree)])
        table = Table(rows, colWidths=[62*mm, 78*mm, 30*mm], repeatRows=1)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#e2e8f0')),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#64748b')),
            ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('PADDING', (0,0), (-1,-1), 7),
        ]))
        elements += [table, Spacer(1, 18*mm), Paragraph('<b>Signatures de remise et de réception</b>', styles['Heading2']), Spacer(1, 8*mm)]
        signatures = Table([
            ['Agent CAME (remise)', 'Demandeur / représentant (réception)'],
            [f'Nom : {escape(nom_came)}', f'Nom : {escape(nom_receptionnaire)} / représentant : __________________'],
            ['Date : __________________________', 'Date : __________________________'],
            ['Signature :', 'Signature :'],
            ['', ''],
        ], colWidths=[85*mm, 85*mm], rowHeights=[None, None, None, None, 38*mm])
        signatures.setStyle(TableStyle([('GRID',(0,0),(-1,-1),0.5,colors.HexColor('#94a3b8')),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#f1f5f9')),('PADDING',(0,0),(-1,-1),7),('VALIGN',(0,0),(-1,-1),'TOP')]))
        elements.append(signatures)
        doc.build(
            elements,
            onFirstPage=etiquettes._pied_page_pdf,
            onLaterPages=etiquettes._pied_page_pdf,
        )
        buffer.seek(0)
        response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="bon-physique-{sortie.id}.pdf"'
        return response

    @action(detail=False, methods=['post'], url_path='cloturer-reliquat')
    @gerer_erreurs_metier
    def cloturer_reliquat(self, request):
        bon_id = request.data.get('bon_sortie')
        motif = request.data.get('motif', '')
        try:
            bon = BonSortie.objects.get(pk=bon_id)
        except (BonSortie.DoesNotExist, TypeError, ValueError):
            raise DRFValidationError({'bon_sortie': 'Bon de sortie invalide.'})
        bon = services.cloturer_reliquat(bon, request.user, motif)
        return Response(BonSortieSerializer(bon).data)

    @action(detail=True, methods=['get'], url_path='preuve')
    def preuve(self, request, pk=None):
        sortie = self.get_object()
        return _reponse_fichier(sortie.document_livraison)

    @action(detail=True, methods=['get'], url_path='document')
    def document(self, request, pk=None):
        sortie = self.get_object()
        return _reponse_fichier(sortie.document_livraison)

    @action(detail=True, methods=['post'], url_path='televerser-preuve', parser_classes=[MultiPartParser, FormParser])
    def televerser_preuve(self, request, pk=None):
        _exiger_roles(request, 'agent_came')
        sortie = self.get_object()
        if sortie.document_livraison:
            raise DRFValidationError({
                'document_livraison': "Une preuve signée est déjà enregistrée pour cette sortie et ne peut pas être remplacée."
            })
        fichier = request.FILES.get('document_livraison')
        if not fichier:
            raise DRFValidationError({'document_livraison': 'Choisissez le justificatif de livraison.'})
        verifier_document(fichier)
        sortie.document_livraison = fichier
        sortie.save(update_fields=['document_livraison'])
        return Response(SortieSerializer(sortie, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='remplacer-preuve', parser_classes=[MultiPartParser, FormParser])
    def remplacer_preuve(self, request, pk=None):
        _exiger_roles(request, 'agent_came')
        sortie = self.get_object()
        fichier = request.FILES.get('document_livraison')
        if not fichier:
            raise DRFValidationError({'document_livraison': 'Choisissez la nouvelle preuve.'})
        sortie = _remplacer_justificatif(
            sortie, 'document_livraison', fichier, request.user,
        )
        return Response(SortieSerializer(sortie, context={'request': request}).data)


class MouvementViewSet(ExporterMixin, viewsets.ReadOnlyModelViewSet):
    # Lecture seule : un Mouvement est toujours la conséquence d'une opération (entrée, sortie...).
    queryset = Mouvement.objects.select_related(
        'article__type_article__categorie', 'type_article__categorie', 'entite', 'utilisateur',
    ).all().order_by('-date_mouvement', '-id')
    serializer_class = MouvementSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Mouvements de stock'
    export_columns = (
        ('Date et heure', lambda obj: obj.date_mouvement),
        ('Mouvement', lambda obj: obj.get_type_mouvement_display()),
        ('Article / type', lambda obj: (
            obj.article.ref_article if obj.article
            else obj.type_article.nom_type_article if obj.type_article else '—'
        )),
        ('Catégorie', lambda obj: (
            obj.article.type_article.categorie.nom_categorie if obj.article
            else obj.type_article.categorie.nom_categorie if obj.type_article else '—'
        )),
        ('Quantité', lambda obj: 1 if obj.article else obj.quantite),
        ('Lieu', lambda obj: obj.entite.nom_entite if obj.entite else 'CAME'),
        ('Service', lambda obj: obj.entite.sigle_entite if obj.entite else ''),
        ('Enregistré par', lambda obj: obj.utilisateur_nom_saisi or _nom_utilisateur_export(obj.utilisateur)),
        ('Référence opération', lambda obj: obj.operation_ref or ''),
    )

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if _role(user) == 'demandeur' and not _est_admin(user):
            ids = list(user.entites.values_list('id', flat=True))
            if len(ids) != 1:
                return qs.none()
            qs = qs.filter(entite_id=ids[0])
        return _filtrer(qs, self.request, ['type_mouvement', 'article', 'type_article', 'entite'])



class ProblemeReparationViewSet(ExporterMixin, SuppressionProtegeeMixin, viewsets.ModelViewSet):
    """Catalogue des pannes connues : lecture pour tous, écriture maintenance/admin."""
    queryset = ProblemeReparation.objects.select_related('type_article').prefetch_related(
        'solutions'
    ).order_by('type_article_id', 'ordre', 'libelle')
    serializer_class = ProblemeReparationSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Catalogue des problèmes de réparation'
    export_columns = (
        ('Type d’article', lambda obj: obj.type_article.nom_type_article),
        ('Problème', lambda obj: obj.libelle),
        ('Ordre', lambda obj: obj.ordre),
        ('Actif', lambda obj: 'Oui' if obj.actif else 'Non'),
        ('Solutions associées', lambda obj: ', '.join(
            solution.libelle for solution in obj.solutions.all().order_by('ordre', 'libelle')
        )),
    )

    def _controle_ecriture(self):
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            _exiger_roles(self.request, 'admin', 'agent_maintenance')

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self._controle_ecriture()

    def get_queryset(self):
        return _filtrer(super().get_queryset(), self.request, ['type_article'])


class SolutionReparationViewSet(ExporterMixin, SuppressionProtegeeMixin, viewsets.ModelViewSet):
    """Solutions associées aux pannes : même règle d'écriture que le catalogue."""
    queryset = SolutionReparation.objects.select_related('probleme').order_by(
        'probleme_id', 'ordre', 'libelle'
    )
    serializer_class = SolutionReparationSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Solutions de réparation'
    export_columns = (
        ('Type d’article', lambda obj: obj.probleme.type_article.nom_type_article),
        ('Problème', lambda obj: obj.probleme.libelle),
        ('Solution', lambda obj: obj.libelle),
        ('Type d’action', lambda obj: obj.get_type_action_display()),
        ('Ordre', lambda obj: obj.ordre),
        ('Actif', lambda obj: 'Oui' if obj.actif else 'Non'),
    )

    def _controle_ecriture(self):
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            _exiger_roles(self.request, 'admin', 'agent_maintenance')

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self._controle_ecriture()

    def get_queryset(self):
        return _filtrer(super().get_queryset(), self.request, ['probleme'])


class ReparationViewSet(ExporterMixin, viewsets.ReadOnlyModelViewSet):
    # Le dossier est créé par « envoyer » : la maintenance ne fait qu'en suivre le cycle.
    queryset = Reparation.objects.select_related(
        'article__type_article', 'entite_origine', 'envoyee_par',
        'terminee_par', 'remise_par', 'restituee_par',
        'probleme_constate', 'solution_proposee', 'diagnostic_par',
        'decision_partagee_par',
    ).prefetch_related('problemes_signales').order_by('-date_envoi', '-id')
    serializer_class = ReparationSerializer
    permission_classes = [IsAuthenticated]
    export_title = 'Dossiers de réparation'
    export_columns = (
        ('Référence réparation', lambda obj: obj.ref_reparation),
        ('Référence article', lambda obj: obj.article.ref_article),
        ('Type d’article', lambda obj: obj.article.type_article.nom_type_article),
        ('Lieu d’origine', lambda obj: obj.entite_origine.nom_entite if obj.entite_origine else 'CAME'),
        ('Service d’origine', lambda obj: obj.entite_origine.sigle_entite if obj.entite_origine else ''),
        ('Motif', lambda obj: obj.motif),
        ('Problèmes signalés', lambda obj: ', '.join(
            probleme.libelle for probleme in obj.problemes_signales.all()
        )),
        ('Problème constaté', lambda obj: obj.probleme_constate.libelle if obj.probleme_constate else ''),
        ('Solution proposée', lambda obj: obj.solution_proposee.libelle if obj.solution_proposee else ''),
        ('Diagnostic', lambda obj: obj.get_diagnostic_confirme_display()),
        ('Diagnostic de maintenance', lambda obj: obj.diagnostic_agent or ''),
        ('Décision', '_decision_export'),
        ('Raisons de la décision', '_raisons_decision_export'),
        ('Décision partagée', lambda obj: 'Oui' if obj.decision_partagee else 'Non'),
        ('Prestataire', lambda obj: obj.prestataire or ''),
        ('État', lambda obj: obj.get_etat_display()),
        ('Envoyée le', lambda obj: obj.date_envoi),
        ('Retour le', lambda obj: obj.date_retour),
        ('Commentaire', lambda obj: obj.commentaire or ''),
        ('Motif du retour', lambda obj: obj.motif_retour or ''),
    )

    def _decision_export(self, reparation):
        if not reparation.decision_partagee and _role(self.request.user) != 'agent_maintenance':
            return ''
        return reparation.get_decision_display() if reparation.decision else ''

    def _raisons_decision_export(self, reparation):
        if not reparation.decision_partagee and _role(self.request.user) != 'agent_maintenance':
            return ''
        return reparation.decision_raisons or ''

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if _role(user) == 'demandeur' and not _est_admin(user):
            # Le demandeur envoie en réparation et suit les dossiers de son entité.
            ids = list(user.entites.values_list('id', flat=True))
            if not ids:
                return qs.none()
            return qs.filter(entite_origine_id__in=ids)
        return qs

    @action(detail=False, methods=['post'], serializer_class=EnvoyerReparationInputSerializer)
    @gerer_erreurs_metier
    def envoyer(self, request):
        donnees = self.get_serializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        reparation = services.envoyer_en_reparation(
            article=donnees.validated_data['article'],
            utilisateur=request.user,
            motif=donnees.validated_data.get('motif') or '',
            prestataire=donnees.validated_data.get('prestataire') or '',
            problemes=donnees.validated_data.get('problemes') or [],
        )
        return Response(
            ReparationSerializer(reparation, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=['get'])
    def analyse(self, request, pk=None):
        """Analyse du moteur : solutions connues, récidive et décision proposée."""
        _exiger_roles_strict(request, 'agent_maintenance')
        return Response(services.analyser_reparation(self.get_object()))

    @action(detail=True, methods=['post'], serializer_class=DiagnosticReparationInputSerializer)
    @gerer_erreurs_metier
    def diagnostiquer(self, request, pk=None):
        reparation = self.get_object()
        donnees = self.get_serializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        valeurs = donnees.validated_data
        reparation = services.diagnostiquer_reparation(
            reparation,
            request.user,
            confirmation=valeurs['confirmation'],
            probleme_constate=valeurs.get('probleme_constate'),
            nouveau_probleme=valeurs.get('nouveau_probleme') or '',
            solution_proposee=valeurs.get('solution_proposee'),
            nouvelle_solution=valeurs.get('nouvelle_solution') or '',
            solution_type_action=valeurs.get('solution_type_action') or 'conseil',
            diagnostic_agent=valeurs.get('diagnostic_agent') or '',
            decision=valeurs.get('decision') or '',
            decision_raisons=valeurs.get('decision_raisons') or '',
            decision_partagee=valeurs.get('decision_partagee') or False,
        )
        return Response(
            ReparationSerializer(reparation, context=self.get_serializer_context()).data
        )

    @action(detail=True, methods=['post'], url_path='approuver-hors-service',
            serializer_class=DecisionAdministrativeHorsServiceSerializer)
    @gerer_erreurs_metier
    def approuver_hors_service(self, request, pk=None):
        donnees = self.get_serializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        reparation = services.approuver_mise_hors_service(
            self.get_object(), request.user,
            motif=donnees.validated_data.get('motif') or '',
        )
        return Response(
            ReparationSerializer(reparation, context=self.get_serializer_context()).data
        )

    @action(detail=True, methods=['post'], url_path='refuser-hors-service',
            serializer_class=RefusHorsServiceSerializer)
    @gerer_erreurs_metier
    def refuser_hors_service(self, request, pk=None):
        donnees = self.get_serializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        reparation = services.refuser_mise_hors_service(
            self.get_object(), request.user,
            destination=donnees.validated_data['destination'],
            motif=donnees.validated_data['motif'],
        )
        return Response(
            ReparationSerializer(reparation, context=self.get_serializer_context()).data
        )

    @action(detail=True, methods=['post'], url_path='confirmer-hors-service')
    @gerer_erreurs_metier
    def confirmer_hors_service(self, request, pk=None):
        reparation = services.confirmer_mise_hors_service(
            self.get_object(), request.user,
        )
        return Response(
            ReparationSerializer(reparation, context=self.get_serializer_context()).data
        )

    @action(detail=True, methods=['post'], serializer_class=TerminerReparationInputSerializer)
    @gerer_erreurs_metier
    def terminer(self, request, pk=None):
        reparation = self.get_object()
        donnees = self.get_serializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        reparation = services.terminer_reparation(
            reparation,
            request.user,
            commentaire=donnees.validated_data.get('commentaire') or '',
        )
        return Response(
            ReparationSerializer(reparation, context=self.get_serializer_context()).data
        )

    @action(detail=True, methods=['post'], url_path='remettre-en-stock',
            serializer_class=RetourReparationInputSerializer)
    @gerer_erreurs_metier
    def remettre_en_stock(self, request, pk=None):
        donnees = self.get_serializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        reparation = services.remettre_en_stock(
            self.get_object(), request.user, motif=donnees.validated_data['motif'],
        )
        return Response(ReparationSerializer(reparation).data)

    @action(detail=True, methods=['post'], url_path='restituer-entite',
            serializer_class=RetourReparationInputSerializer)
    @gerer_erreurs_metier
    def restituer_entite(self, request, pk=None):
        donnees = self.get_serializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        reparation = services.restituer_a_entite(
            self.get_object(), request.user, motif=donnees.validated_data['motif'],
        )
        return Response(
            ReparationSerializer(reparation, context=self.get_serializer_context()).data
        )

    @action(detail=True, methods=['get'], url_path='document')
    def document(self, request, pk=None):
        """Justificatif de sortie du matériel (remise au CAME ou restitution à l'entité)."""
        reparation = self.get_object()
        return _reponse_fichier(reparation.document_fichier)

    @action(detail=True, methods=['post'], url_path='televerser-document', parser_classes=[MultiPartParser, FormParser])
    def televerser_document(self, request, pk=None):
        _exiger_roles_strict(request, 'agent_maintenance')
        reparation = self.get_object()
        if reparation.document_fichier:
            raise DRFValidationError({
                'document_fichier': "Un justificatif est déjà enregistré pour cette réparation et ne peut pas être remplacé."
            })
        fichier = request.FILES.get('document_fichier')
        if not fichier:
            raise DRFValidationError({'document_fichier': 'Choisissez le justificatif de sortie.'})
        verifier_document(fichier)
        reparation.document_fichier = fichier
        reparation.document_televerse_par = request.user
        reparation.document_televerse_le = timezone.now()
        reparation.save(update_fields=[
            'document_fichier', 'document_televerse_par', 'document_televerse_le',
        ])
        return Response(ReparationSerializer(reparation, context={'request': request}).data)

    @action(detail=True, methods=['post'], url_path='remplacer-document', parser_classes=[MultiPartParser, FormParser])
    def remplacer_document(self, request, pk=None):
        _exiger_roles_strict(request, 'agent_maintenance')
        reparation = self.get_object()
        fichier = request.FILES.get('document_fichier')
        if not fichier:
            raise DRFValidationError({'document_fichier': 'Choisissez le nouveau justificatif.'})
        reparation = _remplacer_justificatif(
            reparation, 'document_fichier', fichier, request.user,
        )
        reparation.document_televerse_par = request.user
        reparation.document_televerse_le = timezone.now()
        reparation.save(update_fields=['document_televerse_par', 'document_televerse_le'])
        return Response(ReparationSerializer(reparation, context={'request': request}).data)


class MonStockView(APIView):
    """Stock physique détenu par une entité (consommables livrés + articles confiés)."""

    permission_classes = [IsAuthenticated]
    export_format = None

    def get(self, request):
        stock = self._stock(request)
        if self.export_format:
            return self._exporter(request, stock)
        return Response(stock)

    def _stock(self, request):
        user = request.user
        entites = Entite.objects.order_by('nom_entite')
        est_demandeur = _role(user) == 'demandeur' and not _est_admin(user)

        if est_demandeur:
            # Un demandeur ne voit que le stock de son entité, quel que soit le paramètre.
            disponibles = user.entites.order_by('nom_entite')
            entite_ids = list(disponibles.values_list('id', flat=True))
        else:
            disponibles = entites
            entite_ids = list(user.entites.values_list('id', flat=True))
            if not entite_ids:
                entite_ids = list(disponibles.values_list('id', flat=True))
            param = request.query_params.get('entite')
            if param:
                try:
                    entite_ids = [int(param)]
                except (TypeError, ValueError):
                    raise DRFValidationError({'entite': 'Identifiant d’entité invalide.'})

        stock = services.stock_par_entite(entite_ids)
        stock['entites'] = [
            {
                'id': e.id,
                'nom_entite': e.nom_entite,
                'sigle_entite': e.sigle_entite,
                'type_entite': e.type_entite,
                'type_entite_libelle': e.get_type_entite_display(),
                'libelle_complet': str(e),
            }
            for e in disponibles
        ]
        return stock

    def _exporter(self, request, stock):
        colonnes = [
            'Lieu', 'Service', 'Type d’entité', 'Type de ligne', 'Catégorie',
            'Type d’article', 'Nature', 'Référence article', 'N° de série',
            'Quantité', 'Expiration', 'Articles', 'Consommables', 'Total matériel',
        ]
        lignes = []
        for entite in stock['synthese_entites']:
            lignes.append([
                entite['nom_entite'], entite['sigle_entite'],
                entite['type_entite_libelle'], 'Synthèse', '', '', '', '', '',
                '', '', entite['nb_articles'], entite['quantite_consommables'],
                entite['total_materiel'],
            ])
        nature_labels = dict(TypeArticle.NATURE_CHOICES)
        for item in stock.get('consommables_par_entite', []):
            lignes.append([
                item['entite_nom'], item['entite_sigle'], item['entite_type_libelle'],
                'Consommable', item['categorie_nom'], item['type_article_nom'],
                nature_labels.get(item['nature'], item['nature']), '', '',
                item['quantite'], item['date_expiration'], '', '', '',
            ])
        for article in stock.get('articles', []):
            lignes.append([
                article['entite_nom'] or '', article['entite_sigle'] or '',
                article['entite_type_libelle'] or '', 'Article individualisé',
                article['categorie_nom'], article['type_article_nom'],
                nature_labels.get(article['nature'], article['nature']),
                article['ref_article'], article['num_serie'] or '',
                1, article['date_expiration'], '', '', '',
            ])

        filtres = {}
        entite_param = request.query_params.get('entite')
        if entite_param and _role(request.user) != 'demandeur':
            entite = next(
                (e for e in stock['synthese_entites'] if str(e['entite_id']) == entite_param),
                None,
            )
            if entite:
                filtres['Entité'] = (
                    f"{entite['nom_entite']} ({entite['sigle_entite']})"
                )
        if self.export_format == 'pdf':
            contenu = etiquettes.generer_pdf_export_liste(
                'Stock des entités', colonnes, lignes, filtres,
            )
            response = HttpResponse(contenu, content_type='application/pdf')
            response['Content-Disposition'] = 'attachment; filename="stock-entites.pdf"'
            return response
        contenu = etiquettes.generer_excel_export_liste(
            'Stock des entités', colonnes, lignes, filtres,
        )
        response = HttpResponse(
            contenu,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response['Content-Disposition'] = 'attachment; filename="stock-entites.xlsx"'
        return response


class MonStockPdfExportView(MonStockView):
    export_format = 'pdf'


class MonStockExcelExportView(MonStockView):
    export_format = 'excel'


class UtilisateurViewSet(
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet
):
    queryset = Utilisateur.objects.all().prefetch_related('entites')
    serializer_class = UtilisateurProfileSerializer
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        _exiger_roles(request, 'admin')

    def get_serializer_class(self):
        if self.action == 'create':
            return UtilisateurCreationSerializer

        return UtilisateurProfileSerializer

    @action(detail=True, methods=['post'], url_path='renvoyer-mot-de-passe')
    def renvoyer_mot_de_passe(self, request, pk=None):
        utilisateur = self.get_object()
        if not (utilisateur.email or '').strip():
            return Response(
                {'erreur': "Ce compte n'a pas d'adresse e-mail. Renseignez-la avant de renvoyer un mot de passe."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        alphabet = string.ascii_letters + string.digits + "!@#$%_-"
        temporaire = ''.join(secrets.choice(alphabet) for _ in range(20))
        try:
            envoyer_email(
                "Nouveau mot de passe temporaire PAOSITRA SMART ASSET",
                f"Bonjour {utilisateur.get_full_name() or 'Utilisateur'},\n\n"
                f"Nom de connexion : {utilisateur.get_full_name()}\n"
                f"Nouveau mot de passe temporaire : {temporaire}\n"
                "Il expire dans 24 heures et devra être remplacé à la prochaine connexion.",
                [utilisateur.email],
            )
        except Exception:
            return Response(
                {'erreur': "Impossible d'envoyer l'e-mail. Le compte n'a pas été modifié."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        utilisateur.set_password(temporaire)
        utilisateur.doit_changer_mot_de_passe = True
        utilisateur.mot_de_passe_temporaire_expire_le = timezone.now() + timedelta(hours=24)
        utilisateur.save()
        return Response({'message': "Nouveau mot de passe temporaire envoyé par e-mail."})

    @transaction.atomic
    def perform_create(self, serializer):
        serializer.save()