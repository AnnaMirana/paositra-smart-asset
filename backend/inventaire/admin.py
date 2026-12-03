from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm
from django.core.exceptions import PermissionDenied

from . import services
from .models import (
    Article, BonSortie, Categorie, Entite, Entree, Fournisseur, Intervient,
    LigneBSortie, LigneEntree, LigneSortie, Mouvement, ProblemeReparation,
    Reparation, SolutionReparation, Sortie, TypeArticle, Utilisateur,
)


class LectureSeuleAdmin(admin.ModelAdmin):
    """
    Historique : ces données sont créées uniquement par la logique métier
    (services.py), jamais à la main — sinon on contournerait les règles de stock
    et de workflow.
    """
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class UtilisateurAdminForm(UserChangeForm):
    """Fiche admin : mêmes règles que l'API (e-mail obligatoire, entité cohérente)."""

    email = forms.EmailField(required=True, label="Adresse e-mail")
    password = None  # retiré : le mot de passe se gère uniquement via l'application

    class Meta(UserChangeForm.Meta):
        model = Utilisateur
        fields = '__all__'

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        comptes = Utilisateur.objects.filter(email__iexact=email)
        if self.instance.pk:
            comptes = comptes.exclude(pk=self.instance.pk)
        if comptes.exists():
            raise forms.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return email

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get('role')
        entites = cleaned.get('entites')
        if entites is None:
            entites = self.instance.entites.all() if self.instance.pk else []
        nombre_entites = len(entites)

        if role == 'demandeur' and nombre_entites != 1:
            self.add_error(
                'entites',
                "Un compte Demandeur doit être associé à exactement une entité.",
            )
        if role != 'demandeur' and nombre_entites:
            self.add_error(
                'entites',
                "Seuls les comptes Demandeur peuvent être associés à une entité.",
            )
        return cleaned


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    """Consultation et correction des comptes ; la création et les mots de passe
    restent gérés par l'application (écran Utilisateurs) pour une règle unique."""

    form = UtilisateurAdminForm
    list_display = ('username', 'email', 'role', 'actif', 'doit_changer_mot_de_passe', 'is_staff')
    fieldsets = (
        (None, {'fields': ('username',)}),
        ('Informations personnelles', {'fields': ('first_name', 'last_name', 'email')}),
        ('Permissions', {'fields': ('is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Paositra', {'fields': (
            'role', 'actif', 'entites',
            'doit_changer_mot_de_passe', 'mot_de_passe_temporaire_expire_le',
        )}),
    )
    readonly_fields = ('doit_changer_mot_de_passe', 'mot_de_passe_temporaire_expire_le')

    def has_add_permission(self, request):
        # Création via l'API uniquement : elle génère et envoie le mot de passe temporaire.
        return False

    def user_change_password(self, request, id, form_url=''):
        # Ferme aussi l'accès direct à l'URL /password/ de l'admin.
        raise PermissionDenied(
            "Le mot de passe se change depuis l'application, via le renvoi d'un mot de passe temporaire."
        )


@admin.register(Categorie)
class CategorieAdmin(admin.ModelAdmin):
    list_display = ('id', 'nom_categorie')
    search_fields = ('nom_categorie',)


@admin.register(Fournisseur)
class FournisseurAdmin(admin.ModelAdmin):
    list_display = ('id', 'nom_fournisseur')
    search_fields = ('nom_fournisseur',)


@admin.register(Entite)
class EntiteAdmin(admin.ModelAdmin):
    list_display = ('id', 'nom_entite', 'sigle_entite', 'type_entite')
    list_filter = ('type_entite',)
    search_fields = ('nom_entite', 'sigle_entite')


@admin.register(TypeArticle)
class TypeArticleAdmin(admin.ModelAdmin):
    list_display = ('id', 'nom_type_article', 'marque', 'categorie', 'gestion_individuelle', 'quantite_stock')
    list_filter = ('gestion_individuelle', 'categorie')
    search_fields = ('nom_type_article', 'marque')
    # Le stock n'est jamais saisi à la main : il est maintenu par services.py.
    readonly_fields = ('quantite_stock',)


class LigneEntreeInline(admin.TabularInline):
    model = LigneEntree
    extra = 1

    # Une ligne enregistrée a déjà créé stock/articles/mouvements : on ne la
    # modifie ni ne la supprime ici (jamais de suppression, correction tracée).
    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Entree)
class EntreeAdmin(admin.ModelAdmin):
    list_display = ('id', 'ref_entree', 'date_entree', 'origine', 'statut', 'fournisseur', 'utilisateur')
    list_filter = ('origine', 'statut')
    readonly_fields = (
        'utilisateur', 'statut', 'reception_confirmee_par', 'reception_confirmee_le',
    )
    inlines = [LigneEntreeInline]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.utilisateur = request.user  # compte connecté = auteur de l'opération
        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        """
        Une nouvelle LigneEntree est théorique : le stock n'est crédité qu'à la
        confirmation de réception par le CAME, comme dans l'application.
        """
        if formset.model != LigneEntree:
            return super().save_formset(request, form, formset, change)
        for obj in formset.save(commit=False):
            if obj.pk is None:
                services.ajouter_ligne_entree_en_attente(
                    entree=obj.entree, type_article=obj.type_article,
                    quantite=obj.quantite,
                )
        formset.save_m2m()


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ('id', 'ref_article', 'type_article', 'num_serie', 'cle_licence', 'date_expiration', 'qr_code')
    list_filter = ('type_article',)
    search_fields = ('ref_article', 'num_serie', 'cle_licence', 'qr_code')
    # Les articles sont créés par l'entrée ; ici on complète ref / n° de série / clé / QR
    # et, pour une licence, sa date d'expiration propre (vide = celle du type).
    readonly_fields = ('type_article', 'ligne_entree')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class LigneBSortieInline(admin.TabularInline):
    model = LigneBSortie
    extra = 1
    fields = ('type_article', 'quantite_demandee', 'quantite_autorisee', 'quantite_validee', 'etat_ligne')
    readonly_fields = ('quantite_autorisee', 'quantite_validee', 'etat_ligne')  # gérés par le workflow

    def _brouillon(self, obj):
        return obj is None or obj.statut == 'brouillon'

    def has_add_permission(self, request, obj=None):
        return self._brouillon(obj)

    def has_change_permission(self, request, obj=None):
        return self._brouillon(obj)

    def has_delete_permission(self, request, obj=None):
        return self._brouillon(obj)


@admin.register(BonSortie)
class BonSortieAdmin(admin.ModelAdmin):
    list_display = ('id', 'reference_bs', 'entite', 'statut', 'date_bs', 'utilisateur')
    list_filter = ('statut', 'entite')
    search_fields = ('reference_bs',)
    inlines = [LigneBSortieInline]

    def get_readonly_fields(self, request, obj=None):
        champs = [
            'statut', 'utilisateur', 'autorite_choisie',
            'autorite_choisie_par', 'autorite_choisie_le',
        ]  # workflow et traçabilité gérés par les services, jamais saisis manuellement
        if obj is not None and obj.statut != 'brouillon':
            champs += ['reference_bs', 'document', 'date_bs', 'entite']
        return champs

    def has_delete_permission(self, request, obj=None):
        return obj is None or obj.statut == 'brouillon'

    def save_model(self, request, obj, form, change):
        if not change:
            obj.utilisateur = request.user
        super().save_model(request, obj, form, change)


@admin.register(LigneBSortie)
class LigneBSortieAdmin(LectureSeuleAdmin):
    list_display = ('id', 'bon_sortie', 'type_article', 'quantite_demandee', 'quantite_autorisee',
                    'quantite_validee', 'etat_ligne')
    list_filter = ('etat_ligne',)


@admin.register(Intervient)
class IntervientAdmin(LectureSeuleAdmin):
    list_display = ('id', 'ligne_bsortie', 'role_intervention', 'utilisateur', 'quantite_decidee',
                    'date_intervention', 'motif')
    list_filter = ('role_intervention',)


@admin.register(Sortie)
class SortieAdmin(LectureSeuleAdmin):
    list_display = ('id', 'ref_sortie', 'bon_sortie', 'date_sortie', 'quantite')


@admin.register(LigneSortie)
class LigneSortieAdmin(LectureSeuleAdmin):
    list_display = ('id', 'sortie', 'ligne_bsortie', 'type_article', 'quantite_livree')


@admin.register(Mouvement)
class MouvementAdmin(LectureSeuleAdmin):
    list_display = ('id', 'type_mouvement', 'article', 'type_article', 'quantite', 'utilisateur',
                    'entite', 'date_mouvement')
    list_filter = ('type_mouvement', 'entite')


class SolutionReparationInline(admin.TabularInline):
    model = SolutionReparation
    extra = 1
    fields = ('libelle', 'type_action', 'ordre', 'actif')


@admin.register(ProblemeReparation)
class ProblemeReparationAdmin(admin.ModelAdmin):
    list_display = ('id', 'libelle', 'type_article', 'actif', 'ordre')
    list_filter = ('actif', 'type_article')
    search_fields = ('libelle', 'type_article__nom_type_article')
    inlines = [SolutionReparationInline]


@admin.register(SolutionReparation)
class SolutionReparationAdmin(admin.ModelAdmin):
    list_display = ('id', 'libelle', 'probleme', 'type_action', 'actif', 'ordre')
    list_filter = ('actif', 'type_action')
    search_fields = ('libelle', 'probleme__libelle')


@admin.register(Reparation)
class ReparationAdmin(LectureSeuleAdmin):
    list_display = ('id', 'ref_reparation', 'article', 'entite_origine', 'etat', 'date_envoi',
                    'date_retour', 'date_remise_en_stock', 'date_restitution',
                    'diagnostic_confirme', 'decision', 'decision_partagee')
    list_filter = ('etat', 'entite_origine', 'diagnostic_confirme', 'decision', 'decision_partagee')
