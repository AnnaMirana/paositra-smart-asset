from pathlib import Path
import json
import logging

logger = logging.getLogger(__name__)

from rest_framework import serializers

from .emails import envoyer_email
from .models import (
    Article,
    BonSortie,
    Categorie,
    Entite,
    Entree,
    Fournisseur,
    Intervient,
    LigneBSortie,
    LigneEntree,
    Mouvement,
    ProblemeReparation,
    Reparation,
    SolutionReparation,
    Sortie,
    TypeArticle,
    Utilisateur,
    normaliser_texte,
)


# ---------------------------------------------------------------------------
# Validation des fichiers transmis
# ---------------------------------------------------------------------------

def verifier_document(fichier, autoriser_csv=False):
    """Valide le format réel du fichier ainsi que sa taille."""
    if not fichier:
        raise serializers.ValidationError("Le fichier justificatif est obligatoire.")

    extensions_autorisees = {'.pdf', '.png', '.jpg', '.jpeg'}
    extension = Path(fichier.name).suffix.lower()

    if autoriser_csv and extension == '.csv':
        if fichier.size <= 0:
            raise serializers.ValidationError("Le fichier CSV est vide.")
        return

    if extension not in extensions_autorisees:
        raise serializers.ValidationError(
            "Format non autorisé. Utilisez un fichier PDF, PNG ou JPG."
        )

    taille_max = 10 * 1024 * 1024
    if fichier.size <= 0:
        raise serializers.ValidationError("Le fichier justificatif est vide.")
    if fichier.size > taille_max:
        raise serializers.ValidationError(
            "Le fichier dépasse la taille maximale autorisée de 10 Mo."
        )

    fichier.seek(0)
    signature = fichier.read(12)
    fichier.seek(0)
    valide = (
        extension == '.pdf' and signature.startswith(b'%PDF')
        or extension == '.png' and signature.startswith(b'\x89PNG\r\n\x1a\n')
        or extension in ('.jpg', '.jpeg') and signature.startswith(b'\xff\xd8\xff')
    )
    if not valide:
        raise serializers.ValidationError(
            "Le contenu du fichier ne correspond pas à son format annoncé."
        )


# ---------------------------------------------------------------------------
# Référentiels
# ---------------------------------------------------------------------------

class CategorieSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categorie
        fields = ['id', 'nom_categorie']

    def validate_nom_categorie(self, value):
        nom = normaliser_texte(value)
        if not nom:
            raise serializers.ValidationError("Le nom de la catégorie est obligatoire.")
        qs = Categorie.objects.filter(nom_categorie__iexact=nom)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Une catégorie avec ce nom existe déjà.")
        return nom


class FournisseurSerializer(serializers.ModelSerializer):
    class Meta:
        model = Fournisseur
        fields = ['id', 'nom_fournisseur', 'informations']

    def validate_nom_fournisseur(self, value):
        nom = normaliser_texte(value)
        if not nom:
            raise serializers.ValidationError("Le nom du fournisseur est obligatoire.")
        qs = Fournisseur.objects.filter(nom_fournisseur__iexact=nom)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Un fournisseur avec ce nom existe déjà.")
        return nom


class EntiteSerializer(serializers.ModelSerializer):
    sigle_entite = serializers.CharField(max_length=30, required=True, allow_blank=False)
    type_entite_libelle = serializers.CharField(source='get_type_entite_display', read_only=True)
    libelle_complet = serializers.SerializerMethodField()

    class Meta:
        model = Entite
        fields = [
            'id', 'nom_entite', 'sigle_entite', 'type_entite',
            'type_entite_libelle', 'libelle_complet',
        ]

    def get_libelle_complet(self, obj):
        return f"{obj.nom_entite} ({obj.sigle_entite})" if obj.sigle_entite else obj.nom_entite

    def validate_nom_entite(self, value):
        nom = normaliser_texte(value)
        if not nom:
            raise serializers.ValidationError("Le nom du lieu est obligatoire.")
        return nom

    def validate_sigle_entite(self, value):
        sigle = normaliser_texte(value)
        if not sigle:
            raise serializers.ValidationError("Le sigle du service est obligatoire.")
        return sigle

    def validate(self, attrs):
        nom = attrs.get('nom_entite', getattr(self.instance, 'nom_entite', ''))
        sigle = attrs.get('sigle_entite', getattr(self.instance, 'sigle_entite', ''))
        type_entite = attrs.get('type_entite', getattr(self.instance, 'type_entite', ''))
        nom = normaliser_texte(nom)
        sigle = normaliser_texte(sigle)
        if not sigle:
            raise serializers.ValidationError({
                'sigle_entite': "Le sigle du service est obligatoire."
            })
        qs = Entite.objects.filter(
            nom_entite__iexact=nom,
            sigle_entite__iexact=sigle,
            type_entite=type_entite,
        )
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                "Une entité avec ce lieu, ce sigle et ce type existe déjà."
            )
        attrs['nom_entite'] = nom
        attrs['sigle_entite'] = sigle
        return attrs


class TypeArticleSerializer(serializers.ModelSerializer):
    categorie_nom = serializers.CharField(
        source='categorie.nom_categorie', read_only=True
    )
    nature_libelle = serializers.CharField(
        source='get_nature_display', read_only=True
    )
    stock_physique = serializers.IntegerField(
        source='quantite_stock', read_only=True
    )
    stock_reserve = serializers.SerializerMethodField()
    stock_disponible_pour_autorisation = serializers.SerializerMethodField()
    jours_restants = serializers.SerializerMethodField()
    etat_expiration = serializers.SerializerMethodField()

    class Meta:
        model = TypeArticle
        fields = [
            'id', 'nom_type_article', 'categorie', 'categorie_nom',
            'marque', 'caracteristique', 'gestion_individuelle',
            'nature', 'nature_libelle', 'date_expiration', 'jours_alerte',
            'jours_restants', 'etat_expiration',
            'seuil_recidive', 'fenetre_recidive_jours',
            'quantite_stock', 'stock_physique', 'stock_reserve',
            'stock_disponible_pour_autorisation',
        ]
        read_only_fields = [
            'quantite_stock', 'stock_physique', 'stock_reserve',
            'stock_disponible_pour_autorisation', 'jours_restants', 'etat_expiration',
        ]

    def validate_nom_type_article(self, value):
        nom = normaliser_texte(value)
        if not nom:
            raise serializers.ValidationError("Le nom du type d'article est obligatoire.")
        return nom

    def validate(self, attrs):
        nom = normaliser_texte(
            attrs.get('nom_type_article', getattr(self.instance, 'nom_type_article', ''))
        )
        categorie = attrs.get('categorie', getattr(self.instance, 'categorie', None))
        if nom and categorie is not None:
            qs = TypeArticle.objects.filter(
                nom_type_article__iexact=nom,
                categorie=categorie,
            )
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    "Ce type d'article existe déjà dans cette catégorie."
                )
        if 'nom_type_article' in attrs:
            attrs['nom_type_article'] = nom
        return attrs

    def to_representation(self, instance):
        donnees = super().to_representation(instance)
        request = self.context.get('request')
        utilisateur = getattr(request, 'user', None)
        est_demandeur = (
            utilisateur
            and getattr(utilisateur, 'role', None) == 'demandeur'
            and not utilisateur.is_superuser
        )
        if est_demandeur:
            for champ in (
                'quantite_stock', 'stock_physique', 'stock_reserve',
                'stock_disponible_pour_autorisation',
            ):
                donnees.pop(champ, None)
        return donnees

    def get_stock_reserve(self, obj):
        from . import services
        return services.stock_reserve(obj)

    def get_stock_disponible_pour_autorisation(self, obj):
        from . import services
        return services.stock_disponible_pour_autorisation(obj)

    def get_jours_restants(self, obj):
        if not obj.date_expiration:
            return None
        from django.utils import timezone
        return (obj.date_expiration - timezone.localdate()).days

    def get_etat_expiration(self, obj):
        if not obj.date_expiration:
            return None
        from django.utils import timezone
        jours = (obj.date_expiration - timezone.localdate()).days
        if jours < 0:
            return 'expire'
        if jours <= obj.jours_alerte:
            return 'bientot'
        return 'ok'


class ArticleSerializer(serializers.ModelSerializer):
    type_article_nom = serializers.CharField(
        source='type_article.nom_type_article', read_only=True
    )
    categorie_nom = serializers.CharField(
        source='type_article.categorie.nom_categorie', read_only=True
    )
    statut_libelle = serializers.CharField(
        source='get_statut_display', read_only=True
    )
    entite_actuelle_nom = serializers.CharField(
        source='entite_actuelle.nom_entite', read_only=True, allow_null=True
    )
    entite_actuelle_sigle = serializers.CharField(
        source='entite_actuelle.sigle_entite', read_only=True, allow_null=True
    )
    entite_actuelle_libelle = serializers.SerializerMethodField()
    gestion_individuelle = serializers.BooleanField(
        source='type_article.gestion_individuelle', read_only=True
    )
    date_expiration_effective = serializers.SerializerMethodField()
    date_expiration_source = serializers.SerializerMethodField()
    jours_alerte = serializers.IntegerField(
        source='type_article.jours_alerte', read_only=True
    )
    jours_restants = serializers.SerializerMethodField()
    etat_expiration = serializers.SerializerMethodField()

    class Meta:
        model = Article
        fields = [
            'id', 'ref_article', 'qr_code', 'num_serie', 'cle_licence',
            'date_expiration', 'date_expiration_effective', 'date_expiration_source',
            'jours_alerte', 'jours_restants', 'etat_expiration',
            'statut', 'statut_libelle', 'entite_actuelle', 'entite_actuelle_nom',
            'entite_actuelle_sigle', 'entite_actuelle_libelle',
            'type_article', 'type_article_nom', 'categorie_nom',
            'gestion_individuelle', 'ligne_entree',
        ]

    def get_entite_actuelle_libelle(self, obj):
        if not obj.entite_actuelle:
            return None
        return str(obj.entite_actuelle)

    def get_date_expiration_effective(self, obj):
        date_expiration = obj.date_expiration_effective
        return date_expiration.isoformat() if date_expiration else None

    def get_date_expiration_source(self, obj):
        if obj.date_expiration:
            return 'article'
        if obj.type_article.date_expiration:
            return 'type'
        return None

    def get_jours_restants(self, obj):
        date_expiration = obj.date_expiration_effective
        if not date_expiration:
            return None
        from django.utils import timezone
        return (date_expiration - timezone.localdate()).days

    def get_etat_expiration(self, obj):
        jours = self.get_jours_restants(obj)
        if jours is None:
            return None
        if jours < 0:
            return 'expire'
        if jours <= obj.type_article.jours_alerte:
            return 'bientot'
        return 'ok'


# ---------------------------------------------------------------------------
# Entrées en stock
# ---------------------------------------------------------------------------

class LigneEntreeSerializer(serializers.ModelSerializer):
    type_article_nom = serializers.CharField(
        source='type_article.nom_type_article', read_only=True
    )
    gestion_individuelle = serializers.BooleanField(
        source='type_article.gestion_individuelle', read_only=True
    )

    class Meta:
        model = LigneEntree
        fields = [
            'id', 'quantite', 'quantite_recue', 'type_article',
            'type_article_nom', 'gestion_individuelle',
        ]


class LigneEntreeInputSerializer(serializers.Serializer):
    type_article = serializers.PrimaryKeyRelatedField(
        queryset=TypeArticle.objects.all()
    )
    quantite = serializers.IntegerField(min_value=1)


class ReceptionArticleInputSerializer(serializers.Serializer):
    ref_article = serializers.CharField(
        max_length=150, required=True, allow_blank=False
    )
    qr_code = serializers.CharField(
        max_length=255, required=False, allow_blank=True
    )
    num_serie = serializers.CharField(
        max_length=150, required=False, allow_blank=True
    )

    def validate(self, attrs):
        reference = (attrs.get('ref_article') or '').strip()
        if not reference:
            raise serializers.ValidationError({
                'ref_article': "La référence unique de l'article est obligatoire."
            })
        attrs['ref_article'] = reference
        attrs['qr_code'] = reference
        return attrs


class ReceptionLigneInputSerializer(serializers.Serializer):
    ligne = serializers.IntegerField(min_value=1)
    quantite_recue = serializers.IntegerField(min_value=0)
    articles = ReceptionArticleInputSerializer(many=True, required=False, default=list)


class ReceptionEntreeInputSerializer(serializers.Serializer):
    receptions = ReceptionLigneInputSerializer(many=True)

    def validate(self, attrs):
        ids = [item['ligne'] for item in attrs['receptions']]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError(
                "Chaque ligne de l'entrée ne doit apparaître qu'une seule fois."
            )
        return attrs


class EntreeSerializer(serializers.ModelSerializer):
    lignes = LigneEntreeSerializer(many=True, read_only=True)
    fournisseur_nom = serializers.CharField(
        source='fournisseur.nom_fournisseur', read_only=True
    )
    utilisateur_nom = serializers.SerializerMethodField()
    statut_libelle = serializers.CharField(
        source='get_statut_display', read_only=True
    )
    reception_confirmee_par_nom = serializers.SerializerMethodField()
    document_fichier_url = serializers.SerializerMethodField()
    reception_partielle = serializers.SerializerMethodField()
    document_est_csv = serializers.SerializerMethodField()

    def get_document_est_csv(self, obj):
        return bool(obj.document_fichier and obj.document_fichier.name.lower().endswith('.csv'))

    def get_utilisateur_nom(self, obj):
        return obj.utilisateur.get_full_name().strip() or obj.utilisateur.username

    def get_reception_confirmee_par_nom(self, obj):
        if not obj.reception_confirmee_par:
            return None
        return (
            obj.reception_confirmee_par.get_full_name().strip()
            or obj.reception_confirmee_par.username
        )

    def get_document_fichier_url(self, obj):
        if not obj.document_fichier:
            return None
        url = f'/api/entrees/{obj.pk}/document/'
        return url

    def get_reception_partielle(self, obj):
        if obj.statut != 'receptionnee':
            return False
        return any(
            (ligne.quantite_recue or 0) < ligne.quantite
            for ligne in obj.lignes.all()
        )

    class Meta:
        model = Entree
        fields = [
            'id', 'date_entree', 'ref_entree', 'origine', 'statut', 'statut_libelle',
            'reception_confirmee_par', 'reception_confirmee_par_nom',
            'reception_confirmee_le', 'reception_partielle',
            'fournisseur', 'fournisseur_nom', 'document',
            'document_fichier_url', 'document_est_csv', 'utilisateur', 'utilisateur_nom', 'lignes',
        ]
        read_only_fields = [
            'id', 'utilisateur', 'lignes', 'statut', 'reception_confirmee_par',
            'reception_confirmee_le',
        ]

    def validate(self, attrs):
        origine = attrs.get('origine', getattr(self.instance, 'origine', None))
        fournisseur = attrs.get(
            'fournisseur',
            getattr(self.instance, 'fournisseur', None)
        )
        if origine == 'achat' and fournisseur is None:
            raise serializers.ValidationError({
                'fournisseur': "Un fournisseur est obligatoire pour un achat."
            })
        return attrs


class ImportEntreeCSVInputSerializer(serializers.Serializer):
    ref_entree = serializers.CharField(max_length=100)
    date_entree = serializers.DateField()
    origine = serializers.ChoiceField(choices=Entree.ORIGINE_CHOICES)
    fournisseur = serializers.PrimaryKeyRelatedField(
        queryset=Fournisseur.objects.all(), required=False, allow_null=True
    )

    def validate_ref_entree(self, valeur):
        valeur = valeur.strip()
        if Entree.objects.filter(ref_entree=valeur).exists():
            raise serializers.ValidationError("Cette référence d'entrée existe déjà.")
        return valeur

    def validate(self, attrs):
        if attrs['origine'] == 'achat' and not attrs.get('fournisseur'):
            raise serializers.ValidationError({
                'fournisseur': "Un fournisseur est obligatoire pour un achat."
            })
        return attrs


# ---------------------------------------------------------------------------
# Bons de sortie et décisions ligne par ligne
# ---------------------------------------------------------------------------

class LigneBSortieSerializer(serializers.ModelSerializer):
    type_article_nom = serializers.CharField(
        source='type_article.nom_type_article', read_only=True
    )
    etat_ligne_libelle = serializers.CharField(
        source='get_etat_ligne_display', read_only=True
    )

    class Meta:
        model = LigneBSortie
        fields = [
            'id', 'bon_sortie', 'type_article', 'type_article_nom',
            'quantite_demandee', 'quantite_autorisee',
            'quantite_validee', 'etat_ligne', 'etat_ligne_libelle',
        ]
        read_only_fields = [
            'bon_sortie', 'quantite_autorisee', 'quantite_validee',
            'etat_ligne',
        ]


class LigneBSortieInputSerializer(serializers.Serializer):
    type_article = serializers.PrimaryKeyRelatedField(
        queryset=TypeArticle.objects.all()
    )
    quantite_demandee = serializers.IntegerField(min_value=1)


class DecisionLigneSerializer(serializers.Serializer):
    quantite = serializers.IntegerField(min_value=0)
    motif = serializers.CharField(
        required=False, allow_blank=True, allow_null=True
    )


class BonSortieSerializer(serializers.ModelSerializer):
    lignes = LigneBSortieSerializer(many=True, read_only=True)
    entite_nom = serializers.CharField(
        source='entite.nom_entite', read_only=True
    )
    entite_sigle = serializers.CharField(
        source='entite.sigle_entite', read_only=True
    )
    entite_libelle = serializers.SerializerMethodField()
    utilisateur_nom = serializers.SerializerMethodField()
    statut_libelle = serializers.CharField(
        source='get_statut_display', read_only=True
    )
    autorite_choisie_libelle = serializers.CharField(
        source='get_autorite_choisie_display', read_only=True, allow_null=True
    )
    autorite_choisie_par_nom = serializers.SerializerMethodField()
    cloture_par_nom = serializers.SerializerMethodField()
    preuves_manquantes = serializers.SerializerMethodField()
    document_fichier_url = serializers.SerializerMethodField()

    def get_entite_libelle(self, obj):
        return str(obj.entite) if obj.entite else None

    def get_autorite_choisie_par_nom(self, obj):
        if not obj.autorite_choisie_par:
            return None
        return obj.autorite_choisie_par.get_full_name().strip() or obj.autorite_choisie_par.username

    def get_utilisateur_nom(self, obj):
        return obj.utilisateur.get_full_name().strip() or obj.utilisateur.username

    def get_cloture_par_nom(self, obj):
        if not obj.cloture_par:
            return None
        return obj.cloture_par.get_full_name().strip() or obj.cloture_par.username

    def get_preuves_manquantes(self, obj):
        return [
            sortie.ref_sortie for sortie in obj.sorties.all()
            if not sortie.document_livraison
        ]

    def get_document_fichier_url(self, obj):
        if not obj.document_fichier:
            return None
        url = f'/api/bons-sortie/{obj.pk}/document/'
        return url

    class Meta:
        model = BonSortie
        fields = [
            'id', 'reference_bs', 'date_bs', 'statut', 'statut_libelle',
            'document', 'document_fichier_url',
            'entite', 'entite_nom', 'entite_sigle', 'entite_libelle',
            'utilisateur', 'utilisateur_nom', 'lignes',
            'autorite_choisie', 'autorite_choisie_libelle',
            'autorite_choisie_par', 'autorite_choisie_par_nom', 'autorite_choisie_le',
            'motif_cloture', 'cloture_par', 'cloture_par_nom', 'cloture_le',
            'preuves_manquantes',
        ]
        read_only_fields = [
            'id', 'statut', 'utilisateur', 'lignes', 'autorite_choisie',
            'autorite_choisie_par', 'autorite_choisie_le',
            'motif_cloture', 'cloture_par', 'cloture_par_nom', 'cloture_le',
        ]


class IntervientSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.SerializerMethodField()
    role_intervention_libelle = serializers.CharField(
        source='get_role_intervention_display', read_only=True
    )
    bon_sortie = serializers.IntegerField(
        source='ligne_bsortie.bon_sortie_id', read_only=True
    )
    bon_reference = serializers.CharField(
        source='ligne_bsortie.bon_sortie.reference_bs', read_only=True
    )
    article_nom = serializers.CharField(
        source='ligne_bsortie.type_article.nom_type_article', read_only=True
    )
    quantite_demandee = serializers.IntegerField(
        source='ligne_bsortie.quantite_demandee', read_only=True
    )

    class Meta:
        model = Intervient
        fields = [
            'id', 'ligne_bsortie', 'bon_sortie', 'bon_reference', 'article_nom',
            'quantite_demandee', 'utilisateur', 'utilisateur_nom',
            'role_intervention', 'role_intervention_libelle',
            'date_intervention', 'quantite_decidee', 'motif',
        ]
        read_only_fields = fields

    def get_utilisateur_nom(self, obj):
        return obj.utilisateur.get_full_name().strip() or obj.utilisateur.username


# ---------------------------------------------------------------------------
# Sorties physiques et mouvements
# ---------------------------------------------------------------------------

class LivraisonLigneInputSerializer(serializers.Serializer):
    ligne_bsortie = serializers.IntegerField(min_value=1)
    quantite_livree = serializers.IntegerField(min_value=0)
    articles_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, default=list)


class SortieInputSerializer(serializers.Serializer):
    bon_sortie = serializers.PrimaryKeyRelatedField(
        queryset=BonSortie.objects.all()
    )
    date_sortie = serializers.DateField()
    livraisons = LivraisonLigneInputSerializer(many=True, required=False)

    def to_internal_value(self, data):
        # En multipart/form-data, la liste des livraisons arrive souvent
        # sous forme de chaîne JSON. Il faut convertir QueryDict en dict
        # classique avant d'y placer la liste Python décodée.
        if hasattr(data, 'getlist'):
            data = {key: data.get(key) for key in data.keys()}
        elif hasattr(data, 'copy'):
            data = data.copy()

        livraisons = data.get('livraisons') if hasattr(data, 'get') else None
        if isinstance(livraisons, str):
            try:
                data['livraisons'] = json.loads(livraisons)
            except json.JSONDecodeError:
                raise serializers.ValidationError({
                    'livraisons': 'Le format des livraisons doit être une liste JSON valide.'
                })
        return super().to_internal_value(data)

class SortieSerializer(serializers.ModelSerializer):
    bon_sortie_reference = serializers.CharField(
        source='bon_sortie.reference_bs', read_only=True
    )
    lignes = serializers.SerializerMethodField()
    articles_refs = serializers.SerializerMethodField()
    document_livraison_present = serializers.SerializerMethodField()
    document_livraison_url = serializers.SerializerMethodField()

    def get_document_livraison_url(self, obj):
        if not obj.document_livraison:
            return None
        url = f'/api/sorties/{obj.pk}/document/'
        return url

    class Meta:
        model = Sortie
        fields = [
            'id', 'date_sortie', 'ref_sortie', 'quantite',
            'bon_sortie', 'bon_sortie_reference',
            'document_livraison_url', 'document_livraison_present', 'lignes', 'articles', 'articles_refs',
        ]
        read_only_fields = fields

    def get_lignes(self, obj):
        return [
            {
                'id': ligne.id,
                'ligne_bsortie': ligne.ligne_bsortie_id,
                'type_article': ligne.type_article_id,
                'type_article_nom': ligne.type_article.nom_type_article,
                'quantite_livree': ligne.quantite_livree,
            }
            for ligne in obj.lignes.select_related('type_article')
        ]

    def get_articles_refs(self, obj):
        return list(obj.articles.values_list('ref_article', flat=True))

    def get_document_livraison_present(self, obj):
        return bool(obj.document_livraison)


class MouvementSerializer(serializers.ModelSerializer):
    article_ref = serializers.CharField(
        source='article.ref_article',
        read_only=True,
        allow_null=True
    )
    type_article_nom = serializers.CharField(
        source='type_article.nom_type_article',
        read_only=True,
        allow_null=True
    )
    utilisateur_nom = serializers.SerializerMethodField()
    sortie_id = serializers.SerializerMethodField()
    sortie_ref = serializers.SerializerMethodField()
    preuve_disponible = serializers.SerializerMethodField()
    cible = serializers.SerializerMethodField()

    def get_cible(self, obj):
        if obj.article_id:
            return obj.article.ref_article
        if obj.type_article_id:
            return obj.type_article.nom_type_article
        return None

    def _sortie_associee(self, obj):
        if not obj.operation_ref:
            return None
        return Sortie.objects.filter(ref_sortie=obj.operation_ref).only('id', 'ref_sortie', 'document_livraison').first()

    def get_sortie_id(self, obj):
        sortie = self._sortie_associee(obj)
        return sortie.id if sortie else None

    def get_sortie_ref(self, obj):
        sortie = self._sortie_associee(obj)
        return sortie.ref_sortie if sortie else None

    def get_preuve_disponible(self, obj):
        sortie = self._sortie_associee(obj)
        return bool(sortie and sortie.document_livraison)

    def get_utilisateur_nom(self, obj):
        nom_snapshot = (obj.utilisateur_nom_saisi or '').strip()
        if nom_snapshot and nom_snapshot != 'Nom non renseigné':
            return nom_snapshot
        if obj.utilisateur:
            return obj.utilisateur.get_full_name().strip() or obj.utilisateur.username
        return nom_snapshot or 'Nom non renseigné'
    entite_nom = serializers.CharField(
        source='entite.nom_entite',
        read_only=True,
        allow_null=True
    )
    entite_sigle = serializers.CharField(
        source='entite.sigle_entite',
        read_only=True,
        allow_null=True
    )
    entite_libelle = serializers.SerializerMethodField()
    type_mouvement_libelle = serializers.CharField(
        source='get_type_mouvement_display', read_only=True
    )

    def get_entite_libelle(self, obj):
        return str(obj.entite) if obj.entite else None

    class Meta:
        model = Mouvement
        fields = [
            'id', 'date_mouvement', 'type_mouvement', 'type_mouvement_libelle',
            'article', 'article_ref', 'type_article', 'type_article_nom', 'cible',
            'quantite', 'utilisateur', 'utilisateur_nom_saisi',
            'utilisateur_nom', 'utilisateur_role_saisi', 'operation_ref', 'entite',
            'entite_nom', 'entite_sigle', 'entite_libelle',
            'sortie_id', 'sortie_ref', 'preuve_disponible',
        ]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Réparations
# ---------------------------------------------------------------------------

class ProblemeLegerSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProblemeReparation
        fields = ['id', 'libelle']


class SolutionReparationSerializer(serializers.ModelSerializer):
    type_action_libelle = serializers.CharField(
        source='get_type_action_display', read_only=True
    )
    probleme_libelle = serializers.CharField(
        source='probleme.libelle', read_only=True
    )

    class Meta:
        model = SolutionReparation
        fields = [
            'id', 'probleme', 'probleme_libelle', 'libelle',
            'type_action', 'type_action_libelle', 'ordre', 'actif',
        ]


class ProblemeReparationSerializer(serializers.ModelSerializer):
    type_article_nom = serializers.CharField(
        source='type_article.nom_type_article', read_only=True
    )
    solutions = SolutionReparationSerializer(many=True, read_only=True)

    class Meta:
        model = ProblemeReparation
        fields = [
            'id', 'type_article', 'type_article_nom', 'libelle',
            'ordre', 'actif', 'solutions',
        ]


class ReparationSerializer(serializers.ModelSerializer):
    article_ref = serializers.CharField(source='article.ref_article', read_only=True)
    type_article_nom = serializers.CharField(
        source='article.type_article.nom_type_article', read_only=True
    )
    etat_libelle = serializers.CharField(source='get_etat_display', read_only=True)
    envoyee_par_nom = serializers.SerializerMethodField()
    terminee_par_nom = serializers.SerializerMethodField()
    remise_par_nom = serializers.SerializerMethodField()
    entite_origine_nom = serializers.CharField(
        source='entite_origine.nom_entite', read_only=True, allow_null=True
    )
    entite_origine_sigle = serializers.CharField(
        source='entite_origine.sigle_entite', read_only=True, allow_null=True
    )
    entite_origine_libelle = serializers.SerializerMethodField()
    restituee_par_nom = serializers.SerializerMethodField()
    document_fichier_url = serializers.SerializerMethodField()
    document_televerse_par_nom = serializers.SerializerMethodField()
    document_present = serializers.SerializerMethodField()
    problemes_signales = ProblemeLegerSerializer(many=True, read_only=True)
    probleme_constate_libelle = serializers.CharField(
        source='probleme_constate.libelle', read_only=True, allow_null=True
    )
    solution_proposee_libelle = serializers.CharField(
        source='solution_proposee.libelle', read_only=True, allow_null=True
    )
    diagnostic_libelle = serializers.CharField(
        source='get_diagnostic_confirme_display', read_only=True
    )
    decision_libelle = serializers.CharField(
        source='get_decision_display', read_only=True
    )
    decision_partagee_par_nom = serializers.SerializerMethodField()
    decision_admin_par_nom = serializers.SerializerMethodField()
    confirmation_hors_service_par_nom = serializers.SerializerMethodField()
    analyse = serializers.SerializerMethodField()

    def _nom(self, utilisateur):
        if not utilisateur:
            return None
        return utilisateur.get_full_name().strip() or utilisateur.username

    def get_document_fichier_url(self, obj):
        if not obj.document_fichier:
            return None
        url = f'/api/reparations/{obj.pk}/document/'
        return url

    def get_document_present(self, obj):
        return bool(obj.document_fichier)

    def get_document_televerse_par_nom(self, obj):
        return self._nom(obj.document_televerse_par)

    def get_envoyee_par_nom(self, obj):
        return self._nom(obj.envoyee_par)

    def get_terminee_par_nom(self, obj):
        return self._nom(obj.terminee_par)

    def get_remise_par_nom(self, obj):
        return self._nom(obj.remise_par)

    def get_restituee_par_nom(self, obj):
        return self._nom(obj.restituee_par)

    def get_decision_partagee_par_nom(self, obj):
        return self._nom(obj.decision_partagee_par)

    def get_decision_admin_par_nom(self, obj):
        return self._nom(obj.decision_admin_par)

    def get_confirmation_hors_service_par_nom(self, obj):
        return self._nom(obj.confirmation_hors_service_par)

    def get_entite_origine_libelle(self, obj):
        return str(obj.entite_origine) if obj.entite_origine else None

    def _peut_voir_decision(self):
        request = self.context.get('request')
        utilisateur = getattr(request, 'user', None)
        if not utilisateur or not utilisateur.is_authenticated:
            return False
        return getattr(utilisateur, 'role', '') == 'agent_maintenance'

    def get_analyse(self, obj):
        request = self.context.get('request')
        utilisateur = getattr(request, 'user', None)
        if not utilisateur or not utilisateur.is_authenticated:
            return None
        if getattr(utilisateur, 'role', '') not in (
            'agent_maintenance', 'admin', 'agent_came',
        ):
            return None
        from . import services
        return services.analyser_reparation(obj)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Décision non partagée : visible uniquement par la maintenance.
        if not instance.decision_partagee and not self._peut_voir_decision():
            for champ in (
                'decision', 'decision_libelle', 'decision_raisons',
                'date_partage_decision', 'decision_partagee_par',
                'decision_partagee_par_nom',
            ):
                data[champ] = None
        return data

    class Meta:
        model = Reparation
        fields = [
            'id', 'ref_reparation', 'article', 'article_ref', 'type_article_nom',
            'entite_origine', 'entite_origine_nom', 'entite_origine_sigle', 'entite_origine_libelle',
            'motif', 'prestataire', 'commentaire', 'etat', 'etat_libelle',
            'motif_retour',
            'problemes_signales', 'probleme_constate', 'probleme_constate_libelle',
            'solution_proposee', 'solution_proposee_libelle',
            'diagnostic_confirme', 'diagnostic_libelle', 'diagnostic_agent',
            'date_diagnostic', 'diagnostic_par',
            'decision', 'decision_libelle', 'decision_raisons', 'decision_partagee',
            'date_partage_decision', 'decision_partagee_par', 'decision_partagee_par_nom',
            'decision_admin_statut', 'decision_admin_motif', 'destination_refus',
            'date_decision_admin', 'decision_admin_par', 'decision_admin_par_nom',
            'date_confirmation_hors_service', 'confirmation_hors_service_par',
            'confirmation_hors_service_par_nom',
            'analyse',
            'date_envoi', 'envoyee_par', 'envoyee_par_nom',
            'date_retour', 'terminee_par', 'terminee_par_nom',
            'date_remise_en_stock', 'remise_par', 'remise_par_nom',
            'date_restitution', 'restituee_par', 'restituee_par_nom',
            'document_fichier_url', 'document_present',
            'document_televerse_par', 'document_televerse_par_nom', 'document_televerse_le',
        ]
        read_only_fields = fields


class EnvoyerReparationInputSerializer(serializers.Serializer):
    article = serializers.PrimaryKeyRelatedField(queryset=Article.objects.all())
    motif = serializers.CharField(required=False, allow_blank=True, default='')
    prestataire = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    problemes = serializers.PrimaryKeyRelatedField(
        many=True, required=False, queryset=ProblemeReparation.objects.all()
    )


class DiagnosticReparationInputSerializer(serializers.Serializer):
    confirmation = serializers.ChoiceField(choices=['confirme', 'infirme'])
    probleme_constate = serializers.PrimaryKeyRelatedField(
        queryset=ProblemeReparation.objects.all(), required=False, allow_null=True
    )
    nouveau_probleme = serializers.CharField(required=False, allow_blank=True, default='')
    solution_proposee = serializers.PrimaryKeyRelatedField(
        queryset=SolutionReparation.objects.all(), required=False, allow_null=True
    )
    nouvelle_solution = serializers.CharField(required=False, allow_blank=True, default='')
    solution_type_action = serializers.ChoiceField(
        choices=[c[0] for c in SolutionReparation.TYPE_ACTION_CHOICES],
        required=False, default='conseil',
    )
    diagnostic_agent = serializers.CharField(required=False, allow_blank=True, default='')
    decision = serializers.ChoiceField(
        choices=[c[0] for c in Reparation.DECISION_CHOICES] + [''], required=False, default=''
    )
    decision_raisons = serializers.CharField(required=False, allow_blank=True, default='')
    decision_partagee = serializers.BooleanField(required=False, default=False)


class TerminerReparationInputSerializer(serializers.Serializer):
    commentaire = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class RetourReparationInputSerializer(serializers.Serializer):
    motif = serializers.CharField()


class DecisionAdministrativeHorsServiceSerializer(serializers.Serializer):
    motif = serializers.CharField(required=False, allow_blank=True, default='')


class RefusHorsServiceSerializer(serializers.Serializer):
    destination = serializers.ChoiceField(
        choices=['came', 'entite'],
    )
    motif = serializers.CharField()


# ---------------------------------------------------------------------------
# Comptes utilisateurs
# ---------------------------------------------------------------------------

class UtilisateurProfileSerializer(serializers.ModelSerializer):
    entites = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Entite.objects.all(), required=False
    )
    email = serializers.EmailField(required=False)

    class Meta:
        model = Utilisateur
        fields = [
            'id', 'email', 'first_name', 'last_name',
            'role', 'actif', 'entites',
        ]
        read_only_fields = ['id']

    def validate_email(self, value):
        value = (value or '').strip().lower()
        if not value:
            raise serializers.ValidationError("L'adresse e-mail est obligatoire.")
        comptes = Utilisateur.objects.filter(email__iexact=value)
        if self.instance:
            comptes = comptes.exclude(pk=self.instance.pk)
        if comptes.exists():
            raise serializers.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return value

    def validate(self, attrs):
        email = attrs.get('email', getattr(self.instance, 'email', ''))
        if not (email or '').strip():
            raise serializers.ValidationError({
                'email': "L'adresse e-mail est obligatoire."
            })

        role = attrs.get('role', getattr(self.instance, 'role', None))
        entites = attrs.get('entites')
        if entites is None:
            entites = list(self.instance.entites.all()) if self.instance else []

        if role == 'demandeur' and len(entites) != 1:
            raise serializers.ValidationError({
                'entites': "Un compte Demandeur doit être associé à exactement une entité."
            })
        if role != 'demandeur' and entites:
            raise serializers.ValidationError({
                'entites': "Seuls les comptes Demandeur peuvent être associés à une entité."
            })
        return attrs


class UtilisateurCreationSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)
    first_name = serializers.CharField(required=True, allow_blank=False)
    last_name = serializers.CharField(required=True, allow_blank=False)
    entites = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Entite.objects.all(), required=False
    )

    class Meta:
        model = Utilisateur
        fields = [
            'id', 'email', 'first_name', 'last_name',
            'role', 'actif', 'entites',
        ]
        read_only_fields = ['id', 'actif']

    def validate_email(self, value):
        value = value.strip().lower()
        if Utilisateur.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "Cette adresse e-mail est déjà utilisée."
            )
        return value

    def validate(self, attrs):
        role = attrs.get('role')
        entites = attrs.get('entites', [])
        if role == 'demandeur' and len(entites) != 1:
            raise serializers.ValidationError({
                'entites': "Un compte Demandeur doit être associé à exactement une entité."
            })
        if role != 'demandeur' and entites:
            raise serializers.ValidationError({
                'entites': "Seuls les comptes Demandeur peuvent être associés à une entité."
            })
        return attrs

    def create(self, validated_data):
        import secrets
        import string
        from datetime import timedelta

        from django.db import transaction
        from django.utils import timezone
        from django.utils.text import slugify

        entites = validated_data.pop('entites', [])
        first_name = validated_data['first_name'].strip()
        last_name = validated_data['last_name'].strip()
        email = validated_data['email']
        role_libelle = dict(Utilisateur.ROLE_CHOICES).get(
            validated_data.get('role'), validated_data.get('role')
        )
        entites_libelle = ', '.join(e.nom_entite for e in entites) or 'Aucune'

        base = slugify(f'{first_name}.{last_name}') or email.split('@')[0]
        base = base[:140]
        username = base
        suffix = 1
        while Utilisateur.objects.filter(username=username).exists():
            suffix += 1
            suffix_text = str(suffix)
            username = f'{base[:150-len(suffix_text)]}{suffix_text}'

        alphabet = string.ascii_letters + string.digits + '!@#$%_-'
        temporary_password = ''.join(
            secrets.choice(alphabet) for _ in range(20)
        )

        with transaction.atomic():
            utilisateur = Utilisateur(**validated_data)
            utilisateur.username = username
            utilisateur.actif = True
            utilisateur.is_active = True
            utilisateur.doit_changer_mot_de_passe = True
            utilisateur.mot_de_passe_temporaire_expire_le = (
                timezone.now() + timedelta(hours=24)
            )
            utilisateur.set_password(temporary_password)
            utilisateur.save()
            utilisateur.entites.set(entites)

            sujet = 'Votre compte PAOSITRA SMART ASSET'
            message = (
                f'Bonjour {first_name} {last_name},\n\n'
                'Votre compte PAOSITRA SMART ASSET a été créé.\n\n'
                'Informations du compte :\n'
                f'Nom de connexion : {first_name} {last_name}\n'
                f'Rôle : {role_libelle}\n'
                f'Entité : {entites_libelle}\n'
                f'Mot de passe temporaire : {temporary_password}\n\n'
                'Ce mot de passe expire dans 24 heures. '
                'Lors de votre première connexion, vous devrez choisir un nouveau mot de passe.\n\n'
                'Ne partagez pas ces informations.\n'
            )

        try:
            envoyer_email(sujet, message, [email])

        except Exception:
            logger.exception(
                "Échec de l'envoi du mot de passe temporaire à %s",
                email
            )

            utilisateur.delete()

            raise serializers.ValidationError({
                'email': "Le compte n'a pas été créé car l'envoi du mot de passe temporaire a échoué."
            })

        return utilisateur