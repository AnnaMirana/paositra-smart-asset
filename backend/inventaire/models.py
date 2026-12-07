from django.core.exceptions import ValidationError
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower, Trim
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType


def normaliser_texte(valeur):
    """Supprime les espaces inutiles en début/fin et normalise les espaces internes."""
    return ' '.join((valeur or '').strip().split())


class Utilisateur(AbstractUser):
    ROLE_CHOICES = [
        ('admin', 'Administrateur'),
        ('agent_dsid', 'Agent DSID'),
        # Conservé pour les anciens comptes/historiques, mais plus utilisé dans le workflow de sortie.
        ('agent_validation', 'Ancien agent de validation (DCA)'),
        ('dg', 'Directeur Général (DG)'),
        ('dga', 'Directeur Général Adjoint (DGA)'),
        ('directeur_dsid', 'Directeur DSID'),
        ('agent_came', 'Agent CAME'),
        ('agent_maintenance', 'Agent de maintenance'),
        ('demandeur', 'Demandeur'),
        ('agent_direction', 'Agent de direction'),
        ('auditeur', 'Auditeur'),
    ]

    role = models.CharField(max_length=30, choices=ROLE_CHOICES)
    actif = models.BooleanField(default=True)
    doit_changer_mot_de_passe = models.BooleanField(default=False)
    mot_de_passe_temporaire_expire_le = models.DateTimeField(null=True, blank=True)
    entites = models.ManyToManyField('Entite', related_name='utilisateurs', blank=True)

    def save(self, *args, **kwargs):
        # is_active est le champ que Django utilise réellement pour bloquer une connexion.
        self.is_active = self.actif
        super().save(*args, **kwargs)

    def __str__(self):
        return self.username


class Categorie(models.Model):
    nom_categorie = models.CharField(max_length=100, unique=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower(Trim('nom_categorie')),
                name='unique_categorie_ci',
            )
        ]

    def clean(self):
        self.nom_categorie = normaliser_texte(self.nom_categorie)
        if not self.nom_categorie:
            raise ValidationError({'nom_categorie': "Le nom de la catégorie est obligatoire."})
        if Categorie.objects.filter(nom_categorie__iexact=self.nom_categorie).exclude(pk=self.pk).exists():
            raise ValidationError({'nom_categorie': "Cette catégorie existe déjà."})

    def save(self, *args, **kwargs):
        self.nom_categorie = normaliser_texte(self.nom_categorie)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nom_categorie


class Fournisseur(models.Model):
    nom_fournisseur = models.CharField(max_length=150)
    informations = models.TextField(blank=True, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower(Trim('nom_fournisseur')),
                name='unique_fournisseur_ci',
            )
        ]

    def clean(self):
        self.nom_fournisseur = normaliser_texte(self.nom_fournisseur)
        if not self.nom_fournisseur:
            raise ValidationError({'nom_fournisseur': "Le nom du fournisseur est obligatoire."})
        if Fournisseur.objects.filter(nom_fournisseur__iexact=self.nom_fournisseur).exclude(pk=self.pk).exists():
            raise ValidationError({'nom_fournisseur': "Ce fournisseur existe déjà."})

    def save(self, *args, **kwargs):
        self.nom_fournisseur = normaliser_texte(self.nom_fournisseur)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nom_fournisseur


class Entite(models.Model):
    """
    Remplace DIRECTION (Mois 2). Référentiel général des structures de
    Paositra : nom_entite (lieu), sigle_entite (service, obligatoire),
    type_entite (direction, agence, dépôt).
    """
    TYPE_ENTITE_CHOICES = [
        ('direction', 'Direction'),
        ('agence', 'Agence'),
        ('depot', 'Dépôt'),
    ]

    nom_entite = models.CharField(max_length=150)
    sigle_entite = models.CharField(max_length=30)
    type_entite = models.CharField(max_length=20, choices=TYPE_ENTITE_CHOICES)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(sigle_entite=''),
                name='entite_sigle_non_vide',
            ),
            models.UniqueConstraint(
                Lower(Trim('nom_entite')),
                Lower(Trim('sigle_entite')),
                'type_entite',
                name='unique_entite_lieu_sigle_type',
            ),
        ]

    def clean(self):
        self.nom_entite = normaliser_texte(self.nom_entite)
        self.sigle_entite = normaliser_texte(self.sigle_entite)
        erreurs = {}
        if not self.nom_entite:
            erreurs['nom_entite'] = "Le nom du lieu est obligatoire."
        if not self.sigle_entite:
            erreurs['sigle_entite'] = "Le sigle du service est obligatoire."
        if erreurs:
            raise ValidationError(erreurs)
        if self.type_entite and Entite.objects.filter(
            nom_entite__iexact=self.nom_entite,
            sigle_entite__iexact=self.sigle_entite,
            type_entite=self.type_entite,
        ).exclude(pk=self.pk).exists():
            raise ValidationError(
                "Une entité avec ce lieu, ce sigle et ce type existe déjà."
            )

    def save(self, *args, **kwargs):
        self.nom_entite = normaliser_texte(self.nom_entite)
        self.sigle_entite = normaliser_texte(self.sigle_entite)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nom_entite} ({self.sigle_entite})" if self.sigle_entite else self.nom_entite


class TypeArticle(models.Model):
    NATURE_CHOICES = [
        ('materiel', 'Matériel'),
        ('logiciel', 'Logiciel'),
        ('licence', 'Licence logicielle'),
        ('abonnement', 'Abonnement'),
        ('service', 'Service numérique'),
    ]

    nom_type_article = models.CharField(max_length=150)
    quantite_stock = models.PositiveIntegerField(default=0)
    gestion_individuelle = models.BooleanField(default=False)
    # Déplacés depuis ARTICLE (Mois 2) : identiques pour tous les exemplaires d'un même modèle.
    marque = models.CharField(max_length=150, blank=True, null=True)
    caracteristique = models.TextField(blank=True, null=True)
    categorie = models.ForeignKey(Categorie, on_delete=models.PROTECT, related_name='types_article')

    # Logiciels, licences, abonnements et services numériques.
    nature = models.CharField(max_length=20, choices=NATURE_CHOICES, default='materiel')
    date_expiration = models.DateField(blank=True, null=True)
    jours_alerte = models.PositiveSmallIntegerField(default=30)

    # Seuils du moteur de récidive, ajustables par type d'article.
    seuil_recidive = models.PositiveSmallIntegerField(default=3)
    fenetre_recidive_jours = models.PositiveIntegerField(default=365)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['nom_type_article', 'categorie'], name='unique_type_par_categorie'),
            models.UniqueConstraint(
                Lower(Trim('nom_type_article')),
                'categorie',
                name='unique_type_par_categorie_ci',
            ),
        ]

    def clean(self):
        self.nom_type_article = normaliser_texte(self.nom_type_article)
        if not self.nom_type_article:
            raise ValidationError({'nom_type_article': "Le nom du type d'article est obligatoire."})
        if self.categorie_id and TypeArticle.objects.filter(
            nom_type_article__iexact=self.nom_type_article,
            categorie_id=self.categorie_id,
        ).exclude(pk=self.pk).exists():
            raise ValidationError({
                'nom_type_article': "Ce type d'article existe déjà dans cette catégorie."
            })

    def save(self, *args, **kwargs):
        self.nom_type_article = normaliser_texte(self.nom_type_article)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nom_type_article


class Entree(models.Model):
    ORIGINE_CHOICES = [
        ('achat', 'Achat'),
        ('don', 'Don'),
    ]
    STATUT_CHOICES = [
        ('en_attente_reception', 'En attente de réception CAME'),
        ('receptionnee', 'Réception confirmée'),
    ]

    date_entree = models.DateField()
    statut = models.CharField(max_length=30, choices=STATUT_CHOICES, default='en_attente_reception')
    reception_confirmee_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, blank=True, null=True,
        related_name='receptions_entrees'
    )
    reception_confirmee_le = models.DateTimeField(blank=True, null=True)
    document = models.CharField(max_length=255, blank=True, null=True)  # ancien champ texte conservé pour l'historique
    document_fichier = models.FileField(upload_to='documents/entrees/%Y/%m/', blank=True, null=True)
    ref_entree = models.CharField(max_length=100, unique=True)
    origine = models.CharField(max_length=20, choices=ORIGINE_CHOICES)

    # Un fournisseur est requis pour un achat, mais pas nécessairement pour un don.
    fournisseur = models.ForeignKey(
        Fournisseur, on_delete=models.PROTECT, related_name='entrees',
        null=True, blank=True
    )
    utilisateur = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, related_name='entrees_enregistrees')

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(origine='don') | models.Q(fournisseur__isnull=False),
                name='entree_achat_exige_fournisseur',
            ),
        ]

    def clean(self):
        if self.origine == 'achat' and not self.fournisseur_id:
            raise ValidationError({
                'fournisseur': "Un fournisseur doit être indiqué pour une entrée provenant d'un achat."
            })

    def __str__(self):
        return f"Entrée {self.ref_entree} du {self.date_entree}"


class LigneEntree(models.Model):
    quantite = models.PositiveIntegerField()
    # Quantité physiquement reçue et confirmée par le CAME (null tant que non confirmée).
    quantite_recue = models.PositiveIntegerField(blank=True, null=True)

    entree = models.ForeignKey(Entree, on_delete=models.CASCADE, related_name='lignes')
    type_article = models.ForeignKey(TypeArticle, on_delete=models.PROTECT, related_name='lignes_entree')

    def __str__(self):
        return f"{self.quantite} x {self.type_article} (Entrée {self.entree.ref_entree})"


class Article(models.Model):
    STATUT_CHOICES = [
        ('en_stock', 'En stock (CAME)'),
        ('sorti', 'Sorti (chez le demandeur)'),
        ('en_reparation', 'En réparation'),
        ('hors_service', 'Hors service'),
    ]

    qr_code = models.CharField(max_length=255, unique=True, blank=True, null=True)
    num_serie = models.CharField(max_length=150, blank=True, null=True)
    ref_article = models.CharField(max_length=150)
    # marque et caracteristique retirés (Mois 2) -> déplacés vers TypeArticle.
    cle_licence = models.CharField(max_length=255, blank=True, null=True)
    # Surcharge facultative d'une licence : vide = date d'expiration du TypeArticle.
    date_expiration = models.DateField(blank=True, null=True)

    # Suivi du détenteur physique : alimente le stock du demandeur et les réparations.
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='en_stock')
    entite_actuelle = models.ForeignKey(
        Entite, on_delete=models.PROTECT, blank=True, null=True,
        related_name='articles_detenus'
    )

    type_article = models.ForeignKey(TypeArticle, on_delete=models.PROTECT, related_name='articles')
    ligne_entree = models.ForeignKey(LigneEntree, on_delete=models.PROTECT, related_name='articles')

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower(Trim('ref_article')),
                name='unique_article_ref_ci',
            ),
            models.UniqueConstraint(
                Lower(Trim('num_serie')),
                condition=models.Q(num_serie__isnull=False) & ~models.Q(num_serie=''),
                name='unique_article_num_serie_ci',
            ),
        ]

    def clean(self):
        self.ref_article = (self.ref_article or '').strip()
        self.num_serie = (self.num_serie or '').strip() or None
        self.qr_code = (self.qr_code or '').strip() or None
        if self.type_article_id and not self.type_article.gestion_individuelle:
            raise ValidationError("Seuls les types en gestion individuelle peuvent avoir des articles.")
        if not self.ref_article:
            raise ValidationError({'ref_article': "La référence unique de l'article est obligatoire."})
        if Article.objects.filter(ref_article__iexact=self.ref_article).exclude(pk=self.pk).exists():
            raise ValidationError({'ref_article': f"La référence '{self.ref_article}' existe déjà."})
        if self.num_serie and Article.objects.filter(num_serie__iexact=self.num_serie).exclude(pk=self.pk).exists():
            raise ValidationError({'num_serie': f"Le numéro de série '{self.num_serie}' existe déjà."})
        if self.qr_code and Article.objects.filter(qr_code__iexact=self.qr_code).exclude(pk=self.pk).exists():
            raise ValidationError({'qr_code': f"Le code QR '{self.qr_code}' existe déjà."})
        if self.qr_code and self.qr_code != self.ref_article:
            raise ValidationError({
                'qr_code': "Le QR code doit être égal à la référence unique de l'article."
            })

    @property
    def date_expiration_effective(self):
        return self.date_expiration or self.type_article.date_expiration

    def __str__(self):
        return self.ref_article


class BonSortie(models.Model):
    STATUT_CHOICES = [
        ('brouillon', 'Brouillon'),
        ('en_attente_decision_dsid', 'En attente de la décision du DSID'),
        ('en_attente_choix_autorite', "En attente du choix de l'autorité par le DSID"),
        ('en_attente_autorisation', "En attente de la décision de l'autorité"),
        # Statut historique conservé pour les anciens bons déjà traités par le DCA.
        ('en_attente_validation', 'Ancienne étape de validation DCA'),
        ('valide', 'Validé'),
        ('refuse', 'Refusé'),
        ('partiellement_sorti', 'Partiellement sorti'),
        ('sorti', 'Sorti'),
        ('cloture', 'Clôturé avec reliquat non livré'),
    ]

    reference_bs = models.CharField(max_length=100, unique=True)
    document = models.CharField(max_length=255, blank=True, null=True)  # ancien champ texte conservé pour l'historique
    document_fichier = models.FileField(upload_to='documents/bons-sortie/%Y/%m/', blank=True, null=True)
    date_bs = models.DateField()
    # Géré automatiquement par le workflow (Mois 2) — jamais modifié à la main.
    # REFUSE seulement si TOUTES les lignes finissent refusées/rejetées.
    statut = models.CharField(max_length=30, choices=STATUT_CHOICES, default='brouillon')

    entite = models.ForeignKey(Entite, on_delete=models.PROTECT, related_name='bons_sortie')
    # Créateur/demandeur (Mois 2, relation qui manquait au Mois 1).
    utilisateur = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, related_name='bons_sortie_crees')

    AUTORITE_CHOICES = [
        ('dg', 'Directeur Général (DG)'),
        ('dga', 'Directeur Général Adjoint (DGA)'),
        ('directeur_dsid', 'Directeur DSID'),
    ]
    # Choix unique du DSID pour l'ensemble du Bon de Sortie.
    autorite_choisie = models.CharField(max_length=30, choices=AUTORITE_CHOICES, blank=True, null=True)
    autorite_choisie_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, blank=True, null=True,
        related_name='choix_autorite_bons_sortie'
    )
    autorite_choisie_le = models.DateTimeField(blank=True, null=True)
    motif_cloture = models.TextField(blank=True, default='')
    cloture_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, blank=True, null=True,
        related_name='bons_sortie_clotures'
    )
    cloture_le = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return self.reference_bs


class LigneBSortie(models.Model):
    ETAT_CHOICES = [
        ('demandee', 'Demandée'),
        ('autorisee', 'Autorisée'),
        ('refusee', 'Refusée'),
        ('validee', 'Validée'),
        ('rejetee', 'Rejetée'),
        ('partiellement_sortie', 'Partiellement sortie'),
        ('cloturee', 'Reliquat clôturé non livré'),
        ('sortie', 'Sortie'),
    ]

    quantite_demandee = models.PositiveIntegerField()
    quantite_autorisee = models.PositiveIntegerField(blank=True, null=True)
    quantite_validee = models.PositiveIntegerField(blank=True, null=True)
    # Géré automatiquement par le workflow (Mois 2) — jamais modifié à la main.
    etat_ligne = models.CharField(max_length=20, choices=ETAT_CHOICES, default='demandee')

    bon_sortie = models.ForeignKey(BonSortie, on_delete=models.CASCADE, related_name='lignes')
    type_article = models.ForeignKey(TypeArticle, on_delete=models.PROTECT, related_name='lignes_bsortie')

    def __str__(self):
        return f"{self.quantite_demandee} x {self.type_article} (BS {self.bon_sortie.reference_bs})"


class Intervient(models.Model):
    """
    Reciblée vers LIGNE_BSORTIE (Mois 2) : les décisions se prennent
    maintenant ligne par ligne, pas au niveau du BonSortie entier.
    """
    ROLE_CHOICES = [
        ('decision_dsid', 'Décision du DSID (quantité proposée)'),
        ('autorisation', "Décision de l'autorité désignée"),
        # Valeur historique conservée pour les interventions antérieures à la nouvelle règle.
        ('validation', 'Ancienne validation DCA'),
    ]

    ligne_bsortie = models.ForeignKey(LigneBSortie, on_delete=models.CASCADE, related_name='interventions')
    utilisateur = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, related_name='interventions')
    role_intervention = models.CharField(max_length=20, choices=ROLE_CHOICES)
    date_intervention = models.DateTimeField(auto_now_add=True)
    # Non nullable, défaut 0 : un refus s'enregistre avec quantite_decidee=0 + motif.
    quantite_decidee = models.PositiveIntegerField(default=0)
    motif = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.utilisateur} — {self.role_intervention} sur {self.ligne_bsortie}"


class LigneSortie(models.Model):
    """
    Simplifiée (Mois 2) : ne porte plus que quantite_livree.
    quantite_demandee/autorisee vivent sur LigneBSortie, reliée directement
    ci-dessous — plus besoin de les dupliquer ici.
    """
    quantite_livree = models.PositiveIntegerField()

    sortie = models.ForeignKey('Sortie', on_delete=models.CASCADE, related_name='lignes')
    # Lien direct ajouté (Mois 2) : une ligne de sortie correspond toujours
    # à une ligne de demande d'origine ; plusieurs livraisons partielles peuvent viser cette ligne.
    ligne_bsortie = models.ForeignKey(LigneBSortie, on_delete=models.PROTECT, related_name='lignes_sortie')
    type_article = models.ForeignKey(TypeArticle, on_delete=models.PROTECT, related_name='lignes_sortie')

    def __str__(self):
        return f"{self.type_article} — livré {self.quantite_livree}"


class Sortie(models.Model):
    date_sortie = models.DateField()
    document_livraison = models.FileField(upload_to='documents/livraisons/%Y/%m/', blank=True, null=True)
    # Maintenu automatiquement = somme des LigneSortie.quantite_livree liées (logique dans services.py).
    quantite = models.PositiveIntegerField()
    ref_sortie = models.CharField(max_length=150, unique=True)

    bon_sortie = models.ForeignKey(BonSortie, on_delete=models.PROTECT, related_name='sorties')
    articles = models.ManyToManyField(Article, related_name='sorties')

    def __str__(self):
        return f"Sortie {self.ref_sortie}"


class Mouvement(models.Model):
    TYPE_MOUVEMENT_CHOICES = [
        ('entree', 'Entrée en stock'),
        ('sortie', 'Sortie'),
        ('retour', 'Retour'),
        ('controle_retour', 'Contrôle de retour'),
        ('reintegration', 'Réintégration en stock'),
        ('reparation', 'Envoi en réparation'),
        ('mise_hors_service', 'Mise hors service'),
        ('perte', 'Perte déclarée'),
        ('restitution', 'Restitution à l’entité'),
        ('correction', 'Correction'),
    ]

    date_mouvement = models.DateTimeField(auto_now_add=True)
    type_mouvement = models.CharField(max_length=30, choices=TYPE_MOUVEMENT_CHOICES)

    article = models.ForeignKey(Article, on_delete=models.PROTECT, related_name='mouvements', null=True, blank=True)
    type_article = models.ForeignKey(TypeArticle, on_delete=models.PROTECT, related_name='mouvements', null=True, blank=True)
    quantite = models.PositiveIntegerField(null=True, blank=True)

    utilisateur = models.ForeignKey(Utilisateur, on_delete=models.PROTECT, related_name='mouvements_enregistres')
    # Identité déclarée à la connexion : snapshot conservé même si le profil du compte change.
    utilisateur_nom_saisi = models.CharField(max_length=150, blank=True, default='')
    utilisateur_role_saisi = models.CharField(max_length=100, blank=True, default='')
    # Plusieurs mouvements physiques peuvent appartenir à une seule opération.
    operation_ref = models.CharField(max_length=150, blank=True, default='', db_index=True)
    entite = models.ForeignKey(Entite, on_delete=models.PROTECT, related_name='mouvements', null=True, blank=True)

    def clean(self):
        if self.article and self.type_article:
            raise ValidationError(
                "Un mouvement ne peut pas concerner à la fois un article individualisé et un type par quantité."
            )
        if not self.article and not self.type_article:
            raise ValidationError(
                "Un mouvement doit concerner soit un article, soit un type_article — jamais aucun des deux."
            )
        if self.type_article and not self.quantite:
            raise ValidationError(
                "La quantité est obligatoire pour un mouvement portant sur un type_article."
            )
        if self.article and self.quantite:
            raise ValidationError(
                "La quantité ne doit pas être renseignée pour un mouvement d'article individualisé (elle vaut 1 implicitement)."
            )

    def __str__(self):
        cible = self.article if self.article else f"{self.quantite} x {self.type_article}"
        return f"{self.type_mouvement} — {cible} ({self.date_mouvement:%Y-%m-%d})"


class ProblemeReparation(models.Model):
    """Mot-clé de panne propre à un type d'article (catalogue du moteur)."""

    type_article = models.ForeignKey(
        TypeArticle, on_delete=models.CASCADE, related_name='problemes_reparation'
    )
    libelle = models.CharField(max_length=150)
    ordre = models.PositiveSmallIntegerField(default=0)
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ['ordre', 'libelle']
        constraints = [
            models.UniqueConstraint(
                fields=['type_article', 'libelle'],
                name='unique_probleme_par_type',
            )
        ]

    def __str__(self):
        return f"{self.libelle} ({self.type_article})"


class SolutionReparation(models.Model):
    """Solution proposée pour un problème de réparation."""

    TYPE_ACTION_CHOICES = [
        ('conseil', 'Conseil / vérification'),
        ('piece', 'Remplacement de pièce'),
        ('remplacement_article', 'Remplacement de l’article'),
        ('mise_hors_service', 'Mise hors service'),
    ]

    probleme = models.ForeignKey(
        ProblemeReparation, on_delete=models.CASCADE, related_name='solutions'
    )
    libelle = models.CharField(max_length=200)
    type_action = models.CharField(
        max_length=30, choices=TYPE_ACTION_CHOICES, default='conseil'
    )
    ordre = models.PositiveSmallIntegerField(default=0)
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ['ordre', 'libelle']

    def __str__(self):
        return f"{self.libelle} ({self.probleme})"


class Reparation(models.Model):
    """Cycle de vie d'un article individualisé envoyé en réparation."""

    ETAT_CHOICES = [
        ('en_cours', 'En cours de réparation'),
        ('terminee', 'Réparation effectuée'),
        ('remise_en_stock', 'Remise en stock'),
        ('restituee_entite', 'Restituée à l’entité'),
        ('mise_hors_service', 'Mis hors service'),
    ]
    DIAGNOSTIC_CHOICES = [
        ('en_attente', 'En attente de diagnostic'),
        ('confirme', 'Problème signalé confirmé'),
        ('infirme', 'Problème signalé infirmé'),
    ]
    DECISION_CHOICES = [
        ('reparer', 'Réparer'),
        ('remplacer', 'Remplacer'),
        ('hors_service', 'Mettre hors service'),
        ('autre', 'Autre décision'),
    ]

    ref_reparation = models.CharField(max_length=150, unique=True)
    article = models.ForeignKey(Article, on_delete=models.PROTECT, related_name='reparations')
    # Entité qui détenait l'article avant l'envoi ; null = article du stock CAME.
    entite_origine = models.ForeignKey(
        Entite, on_delete=models.PROTECT, blank=True, null=True,
        related_name='reparations_origine'
    )
    motif = models.TextField()
    # Mots-clés signalés par l'expéditeur, puis problème réel constaté par la maintenance.
    problemes_signales = models.ManyToManyField(
        ProblemeReparation, blank=True, related_name='reparations_signalees'
    )
    probleme_constate = models.ForeignKey(
        ProblemeReparation, on_delete=models.PROTECT, blank=True, null=True,
        related_name='reparations_constatees'
    )
    solution_proposee = models.ForeignKey(
        SolutionReparation, on_delete=models.PROTECT, blank=True, null=True,
        related_name='reparations_proposees'
    )
    diagnostic_confirme = models.CharField(
        max_length=20, choices=DIAGNOSTIC_CHOICES, default='en_attente'
    )
    diagnostic_agent = models.TextField(blank=True, default='')
    date_diagnostic = models.DateTimeField(blank=True, null=True)
    diagnostic_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, blank=True, null=True,
        related_name='reparations_diagnostiquees'
    )
    decision = models.CharField(max_length=20, choices=DECISION_CHOICES, blank=True, default='')
    decision_raisons = models.TextField(blank=True, default='')
    decision_partagee = models.BooleanField(default=False)
    date_partage_decision = models.DateTimeField(blank=True, null=True)
    decision_partagee_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, blank=True, null=True,
        related_name='reparations_decisions_partagees'
    )
    DECISION_ADMIN_CHOICES = [
        ('approuvee', 'Mise hors service approuvée'),
        ('refusee', 'Mise hors service refusée'),
    ]
    DESTINATION_REFUS_CHOICES = [
        ('came', 'Retour au CAME'),
        ('entite', 'Retour à l’entité'),
    ]
    decision_admin_statut = models.CharField(
        max_length=20, choices=DECISION_ADMIN_CHOICES, blank=True, default=''
    )
    decision_admin_motif = models.TextField(blank=True, default='')
    destination_refus = models.CharField(
        max_length=20, choices=DESTINATION_REFUS_CHOICES, blank=True, default=''
    )
    date_decision_admin = models.DateTimeField(blank=True, null=True)
    decision_admin_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, blank=True, null=True,
        related_name='reparations_decisions_admin'
    )
    date_confirmation_hors_service = models.DateTimeField(blank=True, null=True)
    confirmation_hors_service_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, blank=True, null=True,
        related_name='reparations_confirmations_hors_service'
    )
    prestataire = models.CharField(max_length=150, blank=True, null=True)
    commentaire = models.TextField(blank=True, default='')
    # Raison du choix final : remise au stock CAME ou restitution à l'entité.
    motif_retour = models.TextField(blank=True, default='')
    etat = models.CharField(max_length=20, choices=ETAT_CHOICES, default='en_cours')

    date_envoi = models.DateTimeField(auto_now_add=True)
    envoyee_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, related_name='reparations_envoyees'
    )
    date_retour = models.DateTimeField(blank=True, null=True)
    terminee_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, blank=True, null=True,
        related_name='reparations_terminees'
    )
    date_remise_en_stock = models.DateTimeField(blank=True, null=True)
    remise_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, blank=True, null=True,
        related_name='reparations_remises'
    )
    date_restitution = models.DateTimeField(blank=True, null=True)
    restituee_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, blank=True, null=True,
        related_name='reparations_restituees'
    )
    # Justificatif de sortie du matériel (remise au CAME ou restitution à l'entité).
    document_fichier = models.FileField(upload_to='documents/reparations/%Y/%m/', blank=True, null=True)
    document_televerse_par = models.ForeignKey(
        Utilisateur, on_delete=models.PROTECT, blank=True, null=True,
        related_name='reparations_documents'
    )
    document_televerse_le = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-date_envoi', '-id']

    def __str__(self):
        return f"{self.ref_reparation} — {self.article}"


class HistoriqueJustificatif(models.Model):
    content_type = models.ForeignKey(ContentType, on_delete=models.PROTECT)
    object_id = models.PositiveIntegerField()
    cible = GenericForeignKey('content_type', 'object_id')
    ancien_fichier = models.FileField(upload_to='historique/justificatifs/anciens/%Y/%m/')
    nouveau_fichier = models.FileField(upload_to='historique/justificatifs/nouveaux/%Y/%m/')
    remplace_par = models.ForeignKey(
        Utilisateur,
        on_delete=models.PROTECT,
        related_name='justificatifs_remplaces',
    )
    date_remplacement = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date_remplacement', '-id']
