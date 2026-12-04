"""Justificatif PDF généré automatiquement à la clôture d'une réparation."""
import re
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.core.files.base import ContentFile
from django.utils import timezone
from . import etiquettes
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DECISIONS = {
    'remise_en_stock': 'Remise au stock du CAME',
    'restituee_entite': "Restitution directe à l'entité d'origine",
}


def _charger_police():
    for chemin in ('C:/Windows/Fonts/arial.ttf',
                   '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if Path(chemin).is_file():
            try:
                pdfmetrics.registerFont(TTFont('DocumentSans', chemin))
                return 'DocumentSans'
            except Exception:
                continue
    return 'Helvetica'


_POLICE = _charger_police()


def _nom(utilisateur):
    if not utilisateur:
        return 'Non renseigné'
    return utilisateur.get_full_name().strip() or utilisateur.username


def _date(valeur):
    if not valeur:
        return 'Non renseignée'
    return timezone.localtime(valeur).strftime('%d/%m/%Y à %H:%M')


def _nom_fichier(reference):
    base = re.sub(r'[^A-Za-z0-9_-]+', '-', reference).strip('-') or 'reparation'
    return f'justificatif-{base}.pdf'


def generer_justificatif_reparation(reparation, utilisateur, decision, motif_retour):
    """Génère (ou remplace) le justificatif PDF et le rattache au dossier."""
    rep = reparation
    style_normal = ParagraphStyle(
        'NormalDoc', fontName=_POLICE, fontSize=9.5, leading=13,
    )
    style_cellule = ParagraphStyle(
        'CelluleDoc', parent=style_normal, fontSize=9,
    )
    style_titre = ParagraphStyle(
        'TitreDoc', fontName=_POLICE, fontSize=16, leading=20,
        alignment=TA_CENTER, textColor=colors.HexColor('#1e3a8a'),
    )
    style_sous_titre = ParagraphStyle(
        'SousTitreDoc', fontName=_POLICE, fontSize=10, leading=13,
        alignment=TA_CENTER, textColor=colors.HexColor('#475569'),
    )

    decision_libelle = DECISIONS.get(decision, decision)
    entite = rep.entite_origine.nom_entite if rep.entite_origine else 'Stock CAME'
    date_decision = rep.date_restitution if decision == 'restituee_entite' else rep.date_remise_en_stock

    lignes = [
        ('Référence du dossier', rep.ref_reparation),
        ('Article', f'{rep.article.ref_article} - {rep.article.type_article.nom_type_article}'),
        ("Entité d'origine", entite),
        ('Motif initial de la réparation', rep.motif),
        ('Prestataire', rep.prestataire or 'Non renseigné'),
        ('Envoyé en réparation par', f'{_nom(rep.envoyee_par)} le {_date(rep.date_envoi)}'),
        ('Intervention réalisée', (rep.commentaire or '').strip() or 'Aucun commentaire'),
        ('Réparation clôturée par', f'{_nom(rep.terminee_par)} le {_date(rep.date_retour)}'),
        ('Décision', decision_libelle),
        ('Décision prise par', f'{_nom(utilisateur)} le {_date(date_decision)}'),
    ]
    donnees = [
        [Paragraph(f'<b>{escape(libelle)}</b>', style_cellule),
         Paragraph(escape(valeur), style_cellule)]
        for libelle, valeur in lignes
    ]
    tableau = Table(donnees, colWidths=[55 * mm, 115 * mm])
    tableau.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#eef2ff')),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))

    signatures = Table(
        [
            [Paragraph('Le service maintenance', style_cellule),
             Paragraph('Le CAME', style_cellule)],
            [Paragraph('<br/><br/><br/>Nom et signature', style_cellule),
             Paragraph('<br/><br/><br/>Nom et signature', style_cellule)],
        ],
        colWidths=[85 * mm, 85 * mm],
    )
    signatures.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
        ('INNERGRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))

    histoire = [
        etiquettes._entete_export_pdf(
            f'Justificatif de retour — {rep.ref_reparation}',
            timezone.now(),
            largeur=170 * mm,
        ),
        Spacer(1, 6 * mm),
        Paragraph('JUSTIFICATIF DE RETOUR DE MATÉRIEL RÉPARÉ', style_titre),
        Spacer(1, 2 * mm),
        Paragraph(f'Document généré le {_date(timezone.now())}', style_sous_titre),
        Spacer(1, 6 * mm),
        tableau,
        Spacer(1, 6 * mm),
        Paragraph('<b>RAISON DU RETOUR</b>', style_normal),
        Spacer(1, 2 * mm),
        Paragraph(escape((motif_retour or '').strip()), style_normal),
        Spacer(1, 14 * mm),
        signatures,
        Spacer(1, 6 * mm),
        Paragraph(
            "Document généré automatiquement par PAOSITRA SMART ASSET à la clôture "
            "du dossier de réparation.",
            ParagraphStyle('PiedDoc', parent=style_sous_titre, fontSize=8),
        ),
    ]

    tampon = BytesIO()
    document = SimpleDocTemplate(
        tampon, pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=f'Justificatif {rep.ref_reparation}',
    )
    document.build(
        histoire,
        onFirstPage=etiquettes._pied_page_pdf,
        onLaterPages=etiquettes._pied_page_pdf,
    )

    if rep.document_fichier:
        rep.document_fichier.delete(save=False)
    rep.document_fichier.save(
        _nom_fichier(rep.ref_reparation), ContentFile(tampon.getvalue()), save=False,
    )
    rep.document_televerse_par = utilisateur
    rep.document_televerse_le = timezone.now()
    rep.save(update_fields=['document_fichier', 'document_televerse_par', 'document_televerse_le'])
    return rep
