import functools
import secrets
import string
from datetime import timedelta
from django.utils import timezone

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import ProtectedError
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

from . import services
from .emails import envoyer_email
from .models import (
    Article, BonSortie, Categorie, Entite, Entree, Fournisseur, Intervient,
    LigneBSortie, Mouvement, ProblemeReparation, Reparation, SolutionReparation,
    Sortie, TypeArticle, Utilisateur,
)
from .serializers import (
    ArticleSerializer, BonSortieSerializer, CategorieSerializer, DecisionLigneSerializer,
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


def _exiger_roles(request, *roles):
    user = request.user
    if not user.is_authenticated or not getattr(user, 'actif', True):
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied('Compte inactif ou non authentifié.')
    if not (_est_admin(user) or _role(user) in roles):
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied('Votre rôle ne permet pas cette action.')


class ExporterMixin:
    """Exports Excel/PDF basés sur le queryset déjà filtré par les permissions."""
    def _lignes_export(self):
        serializer = self.get_serializer(self.filter_queryset(self.get_queryset()), many=True)
        data = serializer.data
        if not data:
            return ['Aucun résultat'], []
        colonnes = list(data[0].keys())
        def valeur_export(value):
            texte = str(value if value is not None else '')
            # Évite l'injection de formules Excel via les valeurs textuelles.
            if texte.startswith(('=', '+', '-', '@')):
                texte = "'" + texte
            return texte
        lignes = [[valeur_export(item.get(c, '')) for c in colonnes] for item in data]
        return colonnes, lignes

    @action(detail=False, methods=['get'], url_path='export-excel')
    def export_excel(self, request):
        from openpyxl import Workbook
        colonnes, lignes = self._lignes_export()
        wb = Workbook()
        ws = wb.active
        ws.title = 'Export'
        ws.append(colonnes)
        for ligne in lignes:
            ws.append(ligne)
        for col in ws.columns:
            largeur = min(max(max(len(str(c.value or '')) for c in col) + 2, 12), 45)
            ws.column_dimensions[col[0].column_letter].width = largeur
        response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="{self.basename if hasattr(self, "basename") else "export"}.xlsx"'
        wb.save(response)
        return response

    @action(detail=False, methods=['get'], url_path='export-pdf')
    def export_pdf(self, request):
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import landscape, A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.units import mm
        from io import BytesIO
        colonnes, lignes = self._lignes_export()
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), rightMargin=10*mm, leftMargin=10*mm)
        styles = getSampleStyleSheet()
        contenu = [Paragraph('PAOSITRA SMART ASSET — Export', styles['Title']), Spacer(1, 6*mm)]
        def pdf_safe(value):
            return str(value).encode('latin-1', 'replace').decode('latin-1')
        data = [[pdf_safe(c) for c in colonnes]] + [[pdf_safe(v) for v in ligne] for ligne in lignes]
        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#17365D')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),0.35,colors.grey),('FONTSIZE',(0,0),(-1,-1),7),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white, colors.HexColor('#EEF3F8')])]))
        contenu.append(table)
        doc.build(contenu)
        response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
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

    def _controle_ecriture(self):
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            _exiger_roles(self.request, 'admin')

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self._controle_ecriture()

    def get_queryset(self):
        return _filtrer(super().get_queryset(), self.request, ['type_entite'])


class TypeArticleViewSet(ExporterMixin, SuppressionProtegeeMixin, viewsets.ModelViewSet):
    queryset = TypeArticle.objects.all().order_by('nom_type_article')
    serializer_class = TypeArticleSerializer
    permission_classes = [IsAuthenticated]

    def _controle_ecriture(self):
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            _exiger_roles(self.request, 'admin')

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self._controle_ecriture()
        if (
            getattr(self, 'action', None) in ('stock', 'export_excel', 'export_pdf')
            and _role(request.user) == 'demandeur'
            and not _est_admin(request.user)
        ):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied(
                "Le stock général est réservé aux agents habilités. "
                "Consultez « Mon stock » pour vos articles."
            )

    def get_queryset(self):
        return _filtrer(
            super().get_queryset(), self.request,
            ['categorie', 'gestion_individuelle', 'nature'],
        )

    def _lignes_export(self):
        types = self.filter_queryset(self.get_queryset())
        colonnes = ['id', 'nom_type_article', 'categorie', 'marque', 'gestion_individuelle',
                    'stock_physique', 'stock_reserve', 'stock_disponible_pour_autorisation']
        lignes = []
        for t in types:
            reserve = services.stock_reserve(t)
            lignes.append([str(t.id), t.nom_type_article, t.categorie.nom_categorie, t.marque or '',
                           'Oui' if t.gestion_individuelle else 'Non', str(t.quantite_stock), str(reserve),
                           str(t.quantite_stock - reserve)])
        return colonnes, lignes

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


class ArticleViewSet(ExporterMixin, viewsets.ReadOnlyModelViewSet):
    # Lecture seule : un Article naît toujours d'une entrée (services.enregistrer_ligne_entree).
    queryset = Article.objects.select_related(
        'type_article__categorie', 'entite_actuelle'
    ).order_by('id')
    serializer_class = ArticleSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if _role(user) == 'demandeur' and not _est_admin(user):
            ids = list(user.entites.values_list('id', flat=True))
            if len(ids) != 1:
                return qs.none()
            qs = qs.filter(entite_actuelle_id=ids[0])
        return _filtrer(
            qs, self.request,
            ['type_article', 'statut', 'entite_actuelle'],
        )


# ----- Entrées -----

class EntreeViewSet(ExporterMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                    mixins.ListModelMixin, viewsets.GenericViewSet):
    # Pas de suppression : une entrée a modifié le stock (jamais de suppression, correction tracée).
    queryset = Entree.objects.all().order_by('-id')
    serializer_class = EntreeSerializer
    permission_classes = [IsAuthenticated]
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

    def perform_create(self, serializer):
        serializer.save(utilisateur=self.request.user)

    @action(detail=True, methods=['get'], url_path='document')
    def document(self, request, pk=None):
        entree = self.get_object()
        return _reponse_fichier(entree.document_fichier)

    @action(detail=True, methods=['post'], url_path='televerser-document', parser_classes=[MultiPartParser, FormParser])
    def televerser_document(self, request, pk=None):
        _exiger_roles(request, 'agent_came')
        entree = self.get_object()
        fichier = request.FILES.get('document_fichier')
        if not fichier:
            raise DRFValidationError({'document_fichier': 'Choisissez le document de l’entrée.'})
        verifier_document(fichier)
        entree.document_fichier = fichier
        entree.save(update_fields=['document_fichier'])
        return Response(EntreeSerializer(entree, context={'request': request}).data)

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
    queryset = BonSortie.objects.prefetch_related('sorties').all().order_by('-id')
    serializer_class = BonSortieSerializer
    permission_classes = [IsAuthenticated]

    parser_classes = [JSONParser, FormParser, MultiPartParser]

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
        fichier = request.FILES.get('document_fichier')
        if not fichier:
            raise DRFValidationError({'document_fichier': 'Choisissez un fichier.'})
        verifier_document(fichier)
        bs.document_fichier = fichier
        bs.save(update_fields=['document_fichier'])
        return Response(BonSortieSerializer(bs, context={'request': request}).data)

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
    queryset = Intervient.objects.all().order_by('-date_intervention')
    serializer_class = IntervientSerializer
    permission_classes = [IsAuthenticated]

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
    queryset = Sortie.objects.all().order_by('-id')
    serializer_class = SortieSerializer
    permission_classes = [IsAuthenticated]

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
        return Response({'bon_sortie': bon.id, 'reference_bs': bon.reference_bs, 'demandeur': bon.utilisateur.get_full_name(), 'entite': bon.entite.nom_entite, 'lignes': resultat})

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
            Paragraph('<b>PAOSITRA MALAGASY</b>', styles['Title']),
            Paragraph('<b>BON DE SORTIE PHYSIQUE</b>', styles['Heading1']),
            Paragraph(f"Référence : {escape(sortie.ref_sortie)}", styles['Normal']),
            Paragraph(f"Bon de demande : {escape(bs.reference_bs)}", styles['Normal']),
            Paragraph(f"Date de sortie : {sortie.date_sortie:%d/%m/%Y}", styles['Normal']),
            Paragraph(f"Entité bénéficiaire : {escape(bs.entite.nom_entite)}", styles['Normal']),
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
        doc.build(elements)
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

    @action(detail=True, methods=['post'], url_path='televerser-preuve', parser_classes=[MultiPartParser, FormParser])
    def televerser_preuve(self, request, pk=None):
        _exiger_roles(request, 'agent_came')
        sortie = self.get_object()
        fichier = request.FILES.get('document_livraison')
        if not fichier:
            raise DRFValidationError({'document_livraison': 'Choisissez le justificatif de livraison.'})
        verifier_document(fichier)
        sortie.document_livraison = fichier
        sortie.save(update_fields=['document_livraison'])
        return Response(SortieSerializer(sortie, context={'request': request}).data)


class MouvementViewSet(ExporterMixin, viewsets.ReadOnlyModelViewSet):
    # Lecture seule : un Mouvement est toujours la conséquence d'une opération (entrée, sortie...).
    queryset = Mouvement.objects.all().order_by('-date_mouvement', '-id')
    serializer_class = MouvementSerializer
    permission_classes = [IsAuthenticated]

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
        _exiger_roles(request, 'agent_maintenance')
        reparation = self.get_object()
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


class MonStockView(APIView):
    """Stock physique détenu par une entité (consommables livrés + articles confiés)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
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
            {'id': e.id, 'nom_entite': e.nom_entite, 'sigle_entite': e.sigle_entite}
            for e in disponibles
        ]
        return Response(stock)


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