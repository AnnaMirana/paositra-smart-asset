"""Génération des codes QR (SVG), planches d'étiquettes PDF et fiches imprimables (Entrée / Bon de Sortie)."""

from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.graphics import renderSVG
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _charger_police():
    for chemin in ('C:/Windows/Fonts/arial.ttf',
                   '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if Path(chemin).is_file():
            try:
                pdfmetrics.registerFont(TTFont('PaositraSans', chemin))
                return 'PaositraSans'
            except Exception:
                continue
    return 'Helvetica'


_POLICE = _charger_police()


def _nom_utilisateur(utilisateur):
    if not utilisateur:
        return '—'
    return utilisateur.get_full_name().strip() or utilisateur.username


def _fmt_date(valeur):
    if not valeur:
        return '—'
    return valeur.strftime('%d/%m/%Y')


def _fmt_datetime(valeur):
    if not valeur:
        return '—'
    return timezone.localtime(valeur).strftime('%d/%m/%Y %H:%M')


def _excel_safe(valeur):
    texte = str(valeur if valeur is not None else '')
    if texte.lstrip(' \t\r\n').startswith(('=', '+', '-', '@')):
        return "'" + texte
    return texte


def _valeur_excel(valeur):
    if isinstance(valeur, datetime):
        if timezone.is_aware(valeur):
            valeur = timezone.localtime(valeur)
        return valeur.replace(tzinfo=None)
    if isinstance(valeur, str):
        return _excel_safe(valeur)
    return valeur


def _valeur_affichable(valeur):
    if valeur is None or valeur == '':
        return '—'
    if isinstance(valeur, datetime):
        return timezone.localtime(valeur).strftime('%d/%m/%Y %H:%M')
    if isinstance(valeur, date):
        return valeur.strftime('%d/%m/%Y')
    if isinstance(valeur, bool):
        return 'Oui' if valeur else 'Non'
    if isinstance(valeur, (dict, list, tuple, set)):
        raise TypeError('Les exports doivent aplatir les relations avant le rendu.')
    return str(valeur)


def _filtres_lisibles(filtres):
    return ' — '.join(
        f'{cle} : {_valeur_affichable(valeur)}'
        for cle, valeur in (filtres or {}).items()
        if valeur not in (None, '')
    )


def _pied_page_pdf(canvas, document):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor('#cbd5e1'))
    canvas.setLineWidth(0.5)
    canvas.line(12 * mm, 12 * mm, document.pagesize[0] - 12 * mm, 12 * mm)
    canvas.setFont(_POLICE, 7)
    canvas.setFillColor(colors.HexColor('#64748b'))
    canvas.drawString(12 * mm, 7 * mm, 'PAOSITRA SMART ASSET')
    canvas.drawRightString(
        document.pagesize[0] - 12 * mm,
        7 * mm,
        f'Page {document.page}',
    )
    canvas.restoreState()


def _entete_export_pdf(titre, genere_le, filtres='', largeur=None):
    st = _styles()
    logo_path = Path(__file__).resolve().parents[2] / 'frontend' / 'public' / 'logo_paositra.png'
    details_filtres = (
        f'<br/><font size="8" color="#64748b">{escape(filtres)}</font>'
        if filtres else ''
    )
    marque = Paragraph(
        '<b>PAOSITRA SMART ASSET</b><br/><font size="9" color="#475569">'
        f'{escape(titre)}</font><br/><font size="8" color="#64748b">'
        f'Généré le {_fmt_datetime(genere_le)}</font>{details_filtres}',
        ParagraphStyle(
            'ExportBrand',
            parent=st['normal'],
            fontName=_POLICE,
            fontSize=15,
            leading=20,
            textColor=colors.HexColor('#0b2a6b'),
        ),
    )
    logo = Image(str(logo_path), width=27 * mm, height=28 * mm)
    largeur_table = (largeur - 12) if largeur else 150 * mm
    tableau = Table(
        [[logo, marque]],
        colWidths=[33 * mm, largeur_table - 33 * mm],
    )
    tableau.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LINEBELOW', (0, 0), (-1, -1), 1, colors.HexColor('#e11d48')),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    return tableau


def generer_pdf_export_liste(titre, colonnes, lignes, filtres=None):
    """Rendu PDF métier partagé par les exports de listes."""
    tampon = BytesIO()
    cree_le = timezone.now()
    page = landscape(A4) if len(colonnes) >= 5 else A4
    marge = 12 * mm
    doc = SimpleDocTemplate(
        tampon,
        pagesize=page,
        leftMargin=marge,
        rightMargin=marge,
        topMargin=13 * mm,
        bottomMargin=18 * mm,
        title=f'PAOSITRA SMART ASSET — {titre}',
        author='PAOSITRA SMART ASSET',
    )
    st = _styles()
    largeur_table = doc.width - 12
    contexte = _filtres_lisibles(filtres)
    story = [
        _entete_export_pdf(titre, cree_le, contexte, doc.width),
        Spacer(1, 5 * mm),
    ]

    en_tete = ParagraphStyle(
        'ExportHeaderCell',
        parent=st['cellule'],
        fontName=_POLICE,
        fontSize=7.5,
        leading=9,
        textColor=colors.white,
    )
    cellule = ParagraphStyle(
        'ExportBodyCell',
        parent=st['cellule'],
        fontSize=7.2 if len(colonnes) >= 6 else 8,
        leading=9.5 if len(colonnes) >= 6 else 11,
    )
    donnees = [[
        Paragraph(escape(str(colonne)), en_tete)
        for colonne in colonnes
    ]]
    for ligne in lignes:
        donnees.append([
            Paragraph(
                escape(_valeur_affichable(valeur)).replace('\n', '<br/>'),
                cellule,
            )
            for valeur in ligne
        ])

    max_chars = []
    for index, colonne in enumerate(colonnes):
        longest = max(
            [len(str(colonne))]
            + [min(len(_valeur_affichable(row[index])), 36) for row in lignes]
        )
        max_chars.append(max(7, min(longest, 34)))
    somme = sum(max_chars) or 1
    widths = [largeur_table * poids / somme for poids in max_chars]
    tableau = Table(
        donnees,
        colWidths=widths,
        repeatRows=1,
        splitByRow=1,
        splitInRow=1,
        hAlign='LEFT',
    )
    tableau.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0b2a6b')),
        ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [
            colors.white,
            colors.HexColor('#f1f5f9'),
        ]),
    ]))
    story.append(tableau)
    doc.build(story, onFirstPage=_pied_page_pdf, onLaterPages=_pied_page_pdf)
    return tampon.getvalue()


def _configurer_feuille_excel(ws, header_row, titre):
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = f'A{header_row + 1}'
    ws.auto_filter.ref = (
        f'A{header_row}:{get_column_letter(ws.max_column)}{ws.max_row}'
    )
    for cell in ws[header_row]:
        cell.fill = PatternFill(
            start_color='0B2A6B',
            end_color='0B2A6B',
            fill_type='solid',
        )
        cell.font = Font(bold=True, color='FFFFFF')
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    for row in ws.iter_rows():
        for cell in row:
            if cell.row != header_row:
                cell.alignment = Alignment(vertical='top', wrap_text=True)
            if isinstance(cell.value, datetime):
                cell.number_format = 'dd/mm/yyyy hh:mm'
            elif isinstance(cell.value, date):
                cell.number_format = 'dd/mm/yyyy'
            elif isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool):
                cell.number_format = '#,##0.##'
    for index in range(1, ws.max_column + 1):
        values = [
            len(str(ws.cell(row=row, column=index).value or ''))
            for row in range(1, min(ws.max_row, 250) + 1)
        ]
        width = min(max(max(values + [12]) + 2, 12), 42)
        ws.column_dimensions[get_column_letter(index)].width = width
    ws.row_dimensions[header_row].height = 30
    ws.print_title_rows = f'{header_row}:{header_row}'
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.oddFooter.center.text = f'PAOSITRA SMART ASSET — {titre} — Page &P'


def generer_excel_export_liste(titre, colonnes, lignes, filtres=None):
    """Fichier Excel métier partagé avec tableau filtrable et valeurs typées."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Données'
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(1, len(colonnes)))
    ws.cell(row=1, column=1, value=f'PAOSITRA SMART ASSET — {titre}')
    ws.cell(row=1, column=1).font = Font(bold=True, size=15, color='0B2A6B')
    ws.cell(row=2, column=1, value=f'Généré le {_fmt_datetime(timezone.now())}')
    contexte = _filtres_lisibles(filtres)
    if contexte:
        ws.cell(row=3, column=1, value=f'Filtres appliqués : {contexte}')
    header_row = 5
    for index, colonne in enumerate(colonnes, start=1):
        ws.cell(row=header_row, column=index, value=colonne)
    for ligne in lignes:
        ws.append([_valeur_excel(valeur) for valeur in ligne])
    _configurer_feuille_excel(ws, header_row, titre)
    tampon = BytesIO()
    wb.save(tampon)
    return tampon.getvalue()


def _styles():
    normal = ParagraphStyle('PNormal', fontName=_POLICE, fontSize=9.5, leading=13)
    petit = ParagraphStyle('PPetit', parent=normal, fontSize=8, leading=10.5, textColor=colors.HexColor('#475569'))
    cellule = ParagraphStyle('PCellule', parent=normal, fontSize=8.5, leading=11.5)
    titre = ParagraphStyle(
        'PTitre', fontName=_POLICE, fontSize=15, leading=19,
        alignment=TA_CENTER, textColor=colors.HexColor('#0b2a6b'),
    )
    sous_titre = ParagraphStyle(
        'PSousTitre', fontName=_POLICE, fontSize=9.5, leading=12.5,
        alignment=TA_CENTER, textColor=colors.HexColor('#475569'),
    )
    etiquette_ref = ParagraphStyle(
        'EtiquetteRef', fontName=_POLICE, fontSize=8.5, leading=10,
        alignment=TA_CENTER, textColor=colors.HexColor('#0f172a'),
    )
    etiquette_type = ParagraphStyle(
        'EtiquetteType', fontName=_POLICE, fontSize=7, leading=8.5,
        alignment=TA_CENTER, textColor=colors.HexColor('#475569'),
    )
    return {
        'normal': normal,
        'petit': petit,
        'cellule': cellule,
        'titre': titre,
        'sous_titre': sous_titre,
        'etiquette_ref': etiquette_ref,
        'etiquette_type': etiquette_type,
    }


def _qr_drawing(valeur, taille_mm=24):
    taille = taille_mm * mm
    widget = QrCodeWidget(str(valeur))
    bounds = widget.getBounds()
    largeur = max(1.0, bounds[2] - bounds[0])
    hauteur = max(1.0, bounds[3] - bounds[1])
    dessin = Drawing(
        taille,
        taille,
        transform=[taille / largeur, 0, 0, taille / hauteur, -bounds[0] * (taille / largeur), -bounds[1] * (taille / hauteur)],
    )
    dessin.add(widget)
    return dessin


def generer_qr_svg(valeur):
    """Retourne une image SVG vectorielle du code QR contenant la référence."""
    dessin = _qr_drawing(valeur, taille_mm=45)
    svg = renderSVG.drawToString(dessin)
    return svg.encode('utf-8') if isinstance(svg, str) else svg


def generer_pdf_etiquettes_qr(articles):
    """Génère une planche PDF A4 prête à imprimer et découper (3 colonnes par page)."""
    st = _styles()
    tampon = BytesIO()
    doc = SimpleDocTemplate(
        tampon,
        pagesize=A4,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title='Étiquettes QR — PAOSITRA SMART ASSET',
    )

    histoire = [
        _entete_export_pdf(
            'Étiquettes QR des articles',
            timezone.now(),
            largeur=doc.width,
        ),
        Paragraph(
            f"{len(articles)} étiquette(s)",
            st['sous_titre'],
        ),
        Spacer(1, 5 * mm),
    ]

    colonnes = 3
    cellules = []
    for article in articles:
        valeur_qr = (article.ref_article or '').strip()
        nom_type = article.type_article.nom_type_article
        if len(nom_type) > 34:
            nom_type = nom_type[:31] + '…'
        bloc = Table(
            [
                [_qr_drawing(valeur_qr, taille_mm=23)],
                [Paragraph(f"<b>{escape(article.ref_article)}</b>", st['etiquette_ref'])],
                [Paragraph(escape(nom_type), st['etiquette_type'])],
            ],
            colWidths=[58 * mm],
        )
        bloc.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ]))
        cellules.append(bloc)

    lignes = []
    for i in range(0, len(cellules), colonnes):
        tranche = cellules[i:i + colonnes]
        while len(tranche) < colonnes:
            tranche.append('')
        lignes.append(tranche)

    if lignes:
        grille = Table(lignes, colWidths=[61 * mm] * colonnes, repeatRows=0)
        grille.setStyle(TableStyle([
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ]))
        histoire.append(grille)

    doc.build(histoire, onFirstPage=_pied_page_pdf, onLaterPages=_pied_page_pdf)
    return tampon.getvalue()


def _entete_info_table(lignes_info, st):
    donnees = [
        [
            Paragraph(f"<b>{escape(cle)}</b>", st['cellule']),
            Paragraph(escape(str(val)), st['cellule']),
        ]
        for cle, val in lignes_info
    ]
    tableau = Table(donnees, colWidths=[52 * mm, 122 * mm])
    tableau.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f1f5f9')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    return tableau


def generer_pdf_entree(entree):
    """Fiche administrative imprimable d'une Entrée en stock."""
    st = _styles()
    tampon = BytesIO()
    doc = SimpleDocTemplate(
        tampon,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=f"Entrée {entree.ref_entree}",
    )

    fournisseur_txt = '—'
    if entree.fournisseur:
        fournisseur_txt = entree.fournisseur.nom_fournisseur
        if entree.fournisseur.informations:
            fournisseur_txt += f" ({entree.fournisseur.informations})"

    infos = [
        ('Référence de l’entrée', entree.ref_entree),
        ('Date d’arrivée', _fmt_date(entree.date_entree)),
        ('Origine', entree.get_origine_display()),
        ('Fournisseur', fournisseur_txt),
        ('Statut', entree.get_statut_display()),
        ('Enregistrée par', _nom_utilisateur(entree.utilisateur)),
    ]
    if entree.statut == 'receptionnee':
        infos.append((
            'Réception confirmée par',
            f"{_nom_utilisateur(entree.reception_confirmee_par)} le {_fmt_datetime(entree.reception_confirmee_le)}",
        ))
    if entree.document_fichier:
        infos.append(('Justificatif joint', entree.document_fichier.name.rsplit('/', 1)[-1]))
    elif entree.document:
        infos.append(('Document (archive)', entree.document))

    histoire = [
        _entete_export_pdf(
            f"Entrée en stock — {entree.ref_entree}",
            timezone.now(),
            largeur=doc.width,
        ),
        Spacer(1, 5 * mm),
        _entete_info_table(infos, st),
        Spacer(1, 6 * mm),
        Paragraph('<b>Détail des articles de l’entrée</b>', st['normal']),
        Spacer(1, 2 * mm),
    ]

    lignes_entree = list(
        entree.lignes.select_related('type_article__categorie').prefetch_related('articles').order_by('id')
    )
    rows = [[
        Paragraph('<b>Type d’article</b>', st['cellule']),
        Paragraph('<b>Suivi</b>', st['cellule']),
        Paragraph('<b>Qté attendue</b>', st['cellule']),
        Paragraph('<b>Qté reçue</b>', st['cellule']),
        Paragraph('<b>Références reçues</b>', st['cellule']),
    ]]
    for ligne in lignes_entree:
        refs = [a.ref_article for a in ligne.articles.all().order_by('id')]
        refs_txt = ', '.join(refs) if refs else ('—' if ligne.type_article.gestion_individuelle else 'Suivi par quantité')
        rows.append([
            Paragraph(escape(f"{ligne.type_article.nom_type_article} ({ligne.type_article.categorie.nom_categorie})"), st['cellule']),
            Paragraph('Individuel' if ligne.type_article.gestion_individuelle else 'Quantité', st['cellule']),
            Paragraph(str(ligne.quantite), st['cellule']),
            Paragraph(str(ligne.quantite_recue) if ligne.quantite_recue is not None else 'En attente', st['cellule']),
            Paragraph(escape(refs_txt), st['cellule']),
        ])

    tableau_lignes = Table(rows, colWidths=[48 * mm, 22 * mm, 22 * mm, 22 * mm, 60 * mm], repeatRows=1)
    tableau_lignes.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0b2a6b')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#64748b')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('PADDING', (0, 0), (-1, -1), 5),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
    ]))
    # Paragraph headers need white text explicitly when BACKGROUND is dark.
    rows[0] = [
        Paragraph('<font color="white"><b>Type d’article</b></font>', st['cellule']),
        Paragraph('<font color="white"><b>Suivi</b></font>', st['cellule']),
        Paragraph('<font color="white"><b>Qté attendue</b></font>', st['cellule']),
        Paragraph('<font color="white"><b>Qté reçue</b></font>', st['cellule']),
        Paragraph('<font color="white"><b>Références reçues</b></font>', st['cellule']),
    ]
    tableau_lignes = Table(rows, colWidths=[48 * mm, 22 * mm, 22 * mm, 22 * mm, 60 * mm], repeatRows=1)
    tableau_lignes.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0b2a6b')),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#64748b')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('PADDING', (0, 0), (-1, -1), 5),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
    ]))
    histoire.extend([tableau_lignes, Spacer(1, 10 * mm)])

    signatures = Table([
        [Paragraph('<b>Enregistrement / Émetteur</b>', st['cellule']),
         Paragraph('<b>Contrôle et réception CAME</b>', st['cellule'])],
        [Paragraph(f"Nom : {escape(_nom_utilisateur(entree.utilisateur))}", st['cellule']),
         Paragraph(f"Nom : {escape(_nom_utilisateur(entree.reception_confirmee_par))}", st['cellule'])],
        [Paragraph('Date et signature :<br/><br/><br/>', st['cellule']),
         Paragraph('Date et signature :<br/><br/><br/>', st['cellule'])],
    ], colWidths=[87 * mm, 87 * mm])
    signatures.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#94a3b8')),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f1f5f9')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    histoire.extend([
        signatures,
        Spacer(1, 5 * mm),
        Paragraph(f"Document édité le {_fmt_datetime(timezone.now())} — PAOSITRA SMART ASSET", st['petit']),
    ])

    doc.build(histoire, onFirstPage=_pied_page_pdf, onLaterPages=_pied_page_pdf)
    return tampon.getvalue()


def generer_excel_entree(entree):
    """Export Excel structuré d'une Entrée en stock."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Fiche Entrée'

    gras = Font(bold=True)
    titre_font = Font(bold=True, size=13, color='0B2A6B')

    ws.append([f'PAOSITRA SMART ASSET — FICHE D’ENTRÉE EN STOCK — {entree.ref_entree}'])
    ws['A1'].font = titre_font
    ws.append([f'Généré le {_fmt_datetime(timezone.now())}'])

    metadonnees = [
        ('Référence entrée', entree.ref_entree),
        ('Date d’arrivée', entree.date_entree),
        ('Origine', entree.get_origine_display()),
        ('Fournisseur', entree.fournisseur.nom_fournisseur if entree.fournisseur else '—'),
        ('Statut', entree.get_statut_display()),
        ('Enregistrée par', _nom_utilisateur(entree.utilisateur)),
        ('Réception confirmée par', _nom_utilisateur(entree.reception_confirmee_par) if entree.reception_confirmee_par else '—'),
        ('Date de confirmation', _valeur_excel(entree.reception_confirmee_le) if entree.reception_confirmee_le else '—'),
    ]
    for cle, val in metadonnees:
        ws.append([cle, _valeur_excel(val)])
        ws.cell(row=ws.max_row, column=1).font = gras

    ws.append([])
    colonnes = ['Type d’article', 'Catégorie', 'Suivi', 'Quantité attendue', 'Quantité reçue', 'Références reçues']
    ws.append(colonnes)
    header_row = ws.max_row

    for ligne in entree.lignes.select_related('type_article__categorie').prefetch_related('articles').order_by('id'):
        refs = ', '.join(a.ref_article for a in ligne.articles.all().order_by('id'))
        ws.append([
            _excel_safe(ligne.type_article.nom_type_article),
            _excel_safe(ligne.type_article.categorie.nom_categorie),
            'Individuel' if ligne.type_article.gestion_individuelle else 'Quantité',
            ligne.quantite,
            ligne.quantite_recue if ligne.quantite_recue is not None else 'En attente',
            _excel_safe(refs or ('—' if ligne.type_article.gestion_individuelle else 'Suivi par quantité')),
        ])

    _configurer_feuille_excel(ws, header_row, f"Entrée {entree.ref_entree}")

    tampon = BytesIO()
    wb.save(tampon)
    return tampon.getvalue()


def generer_pdf_bon_sortie(bs):
    """Modèle d'impression administratif d'un Bon de Sortie complet."""
    st = _styles()
    tampon = BytesIO()
    doc = SimpleDocTemplate(
        tampon,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=f"Bon de Sortie {bs.reference_bs}",
    )

    entite_txt = f"{bs.entite.nom_entite} ({bs.entite.sigle_entite}) — {bs.entite.get_type_entite_display()}"
    infos = [
        ('Référence du bon', bs.reference_bs),
        ('Date du bon', _fmt_date(bs.date_bs)),
        ('Entité bénéficiaire', entite_txt),
        ('Demandeur', _nom_utilisateur(bs.utilisateur)),
        ('Statut', bs.get_statut_display()),
    ]
    if bs.autorite_choisie:
        aut_txt = bs.get_autorite_choisie_display()
        if bs.autorite_choisie_par:
            aut_txt += f" (désignée par {_nom_utilisateur(bs.autorite_choisie_par)} le {_fmt_datetime(bs.autorite_choisie_le)})"
        infos.append(('Autorité désignée', aut_txt))
    if bs.statut == 'cloture':
        infos.append(('Clôture du reliquat', f"Par {_nom_utilisateur(bs.cloture_par)} le {_fmt_datetime(bs.cloture_le)} — {bs.motif_cloture}"))
    if bs.document_fichier:
        infos.append(('Justificatif joint', bs.document_fichier.name.rsplit('/', 1)[-1]))
    elif bs.document:
        infos.append(('Document (archive)', bs.document))

    histoire = [
        _entete_export_pdf(
            f"Bon de sortie — {bs.reference_bs}",
            timezone.now(),
            largeur=doc.width,
        ),
        Spacer(1, 5 * mm),
        _entete_info_table(infos, st),
        Spacer(1, 6 * mm),
        Paragraph('<b>Lignes demandées, autorisées et livrées</b>', st['normal']),
        Spacer(1, 2 * mm),
    ]

    lignes = list(bs.lignes.select_related('type_article').prefetch_related('lignes_sortie', 'interventions__utilisateur').order_by('id'))
    rows = [[
        Paragraph('<font color="white"><b>Article</b></font>', st['cellule']),
        Paragraph('<font color="white"><b>Demandée</b></font>', st['cellule']),
        Paragraph('<font color="white"><b>DSID</b></font>', st['cellule']),
        Paragraph('<font color="white"><b>Autorité</b></font>', st['cellule']),
        Paragraph('<font color="white"><b>Livrée</b></font>', st['cellule']),
        Paragraph('<font color="white"><b>État</b></font>', st['cellule']),
    ]]
    interventions_rows = []
    for ligne in lignes:
        qte_livree = sum(ls.quantite_livree for ls in ligne.lignes_sortie.all())
        rows.append([
            Paragraph(escape(ligne.type_article.nom_type_article), st['cellule']),
            Paragraph(str(ligne.quantite_demandee), st['cellule']),
            Paragraph(str(ligne.quantite_autorisee) if ligne.quantite_autorisee is not None else '—', st['cellule']),
            Paragraph(str(ligne.quantite_validee) if ligne.quantite_validee is not None else '—', st['cellule']),
            Paragraph(str(qte_livree), st['cellule']),
            Paragraph(escape(ligne.get_etat_ligne_display()), st['cellule']),
        ])
        for iv in ligne.interventions.all().order_by('date_intervention'):
            interventions_rows.append([
                Paragraph(escape(ligne.type_article.nom_type_article), st['cellule']),
                Paragraph(escape(iv.get_role_intervention_display()), st['cellule']),
                Paragraph(escape(_nom_utilisateur(iv.utilisateur)), st['cellule']),
                Paragraph(str(iv.quantite_decidee), st['cellule']),
                Paragraph(escape(iv.motif or '—'), st['cellule']),
                Paragraph(_fmt_datetime(iv.date_intervention), st['cellule']),
            ])

    table_lignes = Table(rows, colWidths=[56 * mm, 20 * mm, 20 * mm, 20 * mm, 20 * mm, 42 * mm], repeatRows=1)
    table_lignes.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0b2a6b')),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#64748b')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('PADDING', (0, 0), (-1, -1), 5),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
    ]))
    histoire.extend([table_lignes, Spacer(1, 5 * mm)])

    if interventions_rows:
        histoire.append(Paragraph('<b>Décisions enregistrées</b>', st['normal']))
        histoire.append(Spacer(1, 2 * mm))
        iv_table = Table(
            [[
                Paragraph('<font color="white"><b>Article</b></font>', st['cellule']),
                Paragraph('<font color="white"><b>Étape</b></font>', st['cellule']),
                Paragraph('<font color="white"><b>Intervenant</b></font>', st['cellule']),
                Paragraph('<font color="white"><b>Qté</b></font>', st['cellule']),
                Paragraph('<font color="white"><b>Motif</b></font>', st['cellule']),
                Paragraph('<font color="white"><b>Date</b></font>', st['cellule']),
            ]] + interventions_rows,
            colWidths=[34 * mm, 32 * mm, 32 * mm, 14 * mm, 40 * mm, 26 * mm],
            repeatRows=1,
        )
        iv_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a8a')),
            ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#94a3b8')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('PADDING', (0, 0), (-1, -1), 4),
        ]))
        histoire.extend([iv_table, Spacer(1, 5 * mm)])

    sorties = list(bs.sorties.prefetch_related('articles', 'lignes__type_article').order_by('id'))
    if sorties:
        histoire.append(Paragraph('<b>Sorties physiques effectuées</b>', st['normal']))
        histoire.append(Spacer(1, 2 * mm))
        sorties_rows = [[
            Paragraph('<font color="white"><b>Réf. sortie</b></font>', st['cellule']),
            Paragraph('<font color="white"><b>Date</b></font>', st['cellule']),
            Paragraph('<font color="white"><b>Qté</b></font>', st['cellule']),
            Paragraph('<font color="white"><b>Articles / Détail</b></font>', st['cellule']),
        ]]
        for s in sorties:
            refs = [a.ref_article for a in s.articles.all().order_by('ref_article')]
            detail_txt = ', '.join(refs) if refs else ', '.join(
                f"{l.type_article.nom_type_article} ({l.quantite_livree})" for l in s.lignes.all()
            )
            sorties_rows.append([
                Paragraph(escape(s.ref_sortie), st['cellule']),
                Paragraph(_fmt_date(s.date_sortie), st['cellule']),
                Paragraph(str(s.quantite), st['cellule']),
                Paragraph(escape(detail_txt or '—'), st['cellule']),
            ])
        s_table = Table(sorties_rows, colWidths=[38 * mm, 24 * mm, 18 * mm, 98 * mm], repeatRows=1)
        s_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#334155')),
            ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#94a3b8')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('PADDING', (0, 0), (-1, -1), 4),
        ]))
        histoire.extend([s_table, Spacer(1, 6 * mm)])

    lib_autorite = bs.get_autorite_choisie_display() if bs.autorite_choisie else 'Autorité désignée'
    signatures = Table([
        [
            Paragraph('<b>Demandeur</b>', st['cellule']),
            Paragraph('<b>Agent DSID</b>', st['cellule']),
            Paragraph(f'<b>{escape(lib_autorite)}</b>', st['cellule']),
            Paragraph('<b>Agent CAME</b>', st['cellule']),
        ],
        [
            Paragraph(f"{escape(_nom_utilisateur(bs.utilisateur))}<br/><br/><br/>Signature :", st['cellule']),
            Paragraph(f"{escape(_nom_utilisateur(bs.autorite_choisie_par))}<br/><br/><br/>Signature :", st['cellule']),
            Paragraph('Visa :<br/><br/><br/>', st['cellule']),
            Paragraph('Remise :<br/><br/><br/>', st['cellule']),
        ],
    ], colWidths=[44.5 * mm] * 4)
    signatures.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.45, colors.HexColor('#94a3b8')),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f1f5f9')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    histoire.extend([
        signatures,
        Spacer(1, 4 * mm),
        Paragraph(f"Document édité le {_fmt_datetime(timezone.now())} — PAOSITRA SMART ASSET", st['petit']),
    ])

    doc.build(histoire, onFirstPage=_pied_page_pdf, onLaterPages=_pied_page_pdf)
    return tampon.getvalue()


def generer_excel_bon_sortie(bs):
    """Export Excel structuré d'un Bon de Sortie complet."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Bon de Sortie'

    gras = Font(bold=True)
    titre_font = Font(bold=True, size=13, color='0B2A6B')

    ws.append([f'PAOSITRA SMART ASSET — BON DE SORTIE — {bs.reference_bs}'])
    ws['A1'].font = titre_font
    ws.append([f'Généré le {_fmt_datetime(timezone.now())}'])

    infos = [
        ('Référence bon', bs.reference_bs),
        ('Date', bs.date_bs),
        ('Entité (Lieu)', bs.entite.nom_entite),
        ('Service (Sigle)', bs.entite.sigle_entite),
        ('Type d’entité', bs.entite.get_type_entite_display()),
        ('Demandeur', _nom_utilisateur(bs.utilisateur)),
        ('Statut', bs.get_statut_display()),
        ('Autorité désignée', bs.get_autorite_choisie_display() if bs.autorite_choisie else '—'),
    ]
    for cle, val in infos:
        ws.append([cle, _valeur_excel(val)])
        ws.cell(row=ws.max_row, column=1).font = gras

    ws.append([])
    colonnes = ['Type d’article', 'Qté demandée', 'Qté proposée DSID', 'Qté validée autorité', 'Qté livrée', 'État']
    ws.append(colonnes)
    header_row = ws.max_row

    for ligne in bs.lignes.select_related('type_article').prefetch_related('lignes_sortie').order_by('id'):
        qte_livree = sum(ls.quantite_livree for ls in ligne.lignes_sortie.all())
        ws.append([
            _excel_safe(ligne.type_article.nom_type_article),
            ligne.quantite_demandee,
            ligne.quantite_autorisee if ligne.quantite_autorisee is not None else '—',
            ligne.quantite_validee if ligne.quantite_validee is not None else '—',
            qte_livree,
            _excel_safe(ligne.get_etat_ligne_display()),
        ])

    _configurer_feuille_excel(ws, header_row, f"Bon de sortie {bs.reference_bs}")

    tampon = BytesIO()
    wb.save(tampon)
    return tampon.getvalue()
