#!/usr/bin/env python
"""Construit le guide PDF complet a partir des fichiers Markdown de parts/.

Pipeline :
  1. HTML (sommaire sans numeros de page) -> PDF provisoire
  2. lecture des marqueurs de chapitre dans le PDF -> numeros de page reels
  3. HTML final avec numeros de page -> PDF
  4. ajout du pied de page (titre + numero) et ecriture du PDF final

Usage : backend/venv/Scripts/python.exe docs/guide_src/build_guide.py
"""
import html as html_mod
import io
import re
import subprocess
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent
PARTS = ROOT / "parts"
DOCS = ROOT.parent
EDGE = Path(r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
HTML_PATH = ROOT / "guide.html"
PDF_PASS1 = ROOT / "guide_pass1.pdf"
PDF_PASS2 = ROOT / "guide_pass2.pdf"
PDF_FINAL = DOCS / "GUIDE_COMPLET_PAOSITRA_SMART_ASSET.pdf"

CALLOUTS = {
    "analogie": ("analogie", "Analogie du quotidien"),
    "def": ("def", "Definition"),
    "attention": ("attention", "Attention"),
    "astuce": ("astuce", "Astuce"),
    "piege": ("piege", "Piege a eviter"),
    "note": ("note", "A noter"),
}

CHAPTER_TITLES = []
HEADINGS = []  # (level, marker, number_label, title)


# --------------------------------------------------------------------------
# Markdown -> HTML
# --------------------------------------------------------------------------
def esc(texte):
    return html_mod.escape(texte, quote=False)


def inline(texte):
    """Met en forme **gras**, `code` et [lien](url) sur du texte deja echappe."""
    jetons = []

    def garder_code(m):
        jetons.append(f"<code>{m.group(1)}</code>")
        return f"\x00{len(jetons) - 1}\x00"

    texte = re.sub(r"`([^`]+)`", garder_code, texte)
    texte = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", texte)
    texte = re.sub(
        r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
        r'<a href="\2">\1</a>',
        texte,
    )
    for i, jeton in enumerate(jetons):
        texte = texte.replace(f"\x00{i}\x00", jeton)
    return texte


def est_separateur_tableau(ligne):
    return bool(re.fullmatch(r"\s*\|?[\s:|-]+\|[\s:|-]*\|?\s*", ligne)) and "-" in ligne


def cellules(ligne):
    ligne = ligne.strip()
    if ligne.startswith("|"):
        ligne = ligne[1:]
    if ligne.endswith("|"):
        ligne = ligne[:-1]
    return [c.strip() for c in ligne.split("|")]


def rendre_tableau(lignes, i):
    entetes = cellules(lignes[i])
    j = i + 2
    corps = []
    while j < len(lignes) and lignes[j].strip().startswith("|"):
        corps.append(cellules(lignes[j]))
        j += 1
    out = ["<table>", "<thead><tr>"]
    for c in entetes:
        out.append(f"<th>{inline(esc(c))}</th>")
    out.append("</tr></thead><tbody>")
    for ligne in corps:
        out.append("<tr>")
        for c in ligne:
            out.append(f"<td>{inline(esc(c))}</td>")
        out.append("</tr>")
    out.append("</tbody></table>")
    return "\n".join(out), j


def rendre_listes(lignes, i, sortie):
    ul = re.compile(r"^(\s*)[-*]\s+(.*)$")
    ol = re.compile(r"^(\s*)\d+[.)]\s+(.*)$")
    items = []
    while i < len(lignes):
        m = ul.match(lignes[i]) or ol.match(lignes[i])
        if not m:
            break
        items.append((len(m.group(1)), bool(ul.match(lignes[i])), m.group(2)))
        i += 1
    pile = []
    for retrait, est_puces, texte in items:
        niveau = retrait // 2
        balise = "ul" if est_puces else "ol"
        while len(pile) > niveau + 1:
            sortie.append(f"</li></{pile.pop()}>")
        if len(pile) == niveau + 1:
            sortie.append("</li>")
            if pile[-1] != balise:
                sortie.append(f"</{pile.pop()}>")
                sortie.append(f"<{balise}>")
                pile.append(balise)
        else:
            while len(pile) < niveau + 1:
                sortie.append(f"<{balise}>")
                pile.append(balise)
        sortie.append(f"<li>{inline(esc(texte))}")
    while pile:
        sortie.append(f"</li></{pile.pop()}>")
    return i


def rendre_blocs(lignes, chapitre=None):
    sortie = []
    i = 0
    numero = 1
    while i < len(lignes):
        ligne = lignes[i]
        depouillee = ligne.strip()

        if not depouillee:
            i += 1
            continue

        if depouillee == "[PAGEBREAK]":
            sortie.append('<div class="page-break"></div>')
            i += 1
            continue

        if depouillee.startswith("::: "):
            entete = depouillee[4:].strip()
            morceaux = entete.split(" ", 1)
            genre = morceaux[0]
            titre = morceaux[1] if len(morceaux) > 1 else ""
            contenu = []
            i += 1
            while i < len(lignes) and lignes[i].strip() != ":::":
                contenu.append(lignes[i])
                i += 1
            i += 1
            if genre == "raw":
                sortie.append("\n".join(contenu))
            else:
                classe, titre_defaut = CALLOUTS.get(genre, ("note", ""))
                libelle = titre or titre_defaut
                interieur = rendre_blocs(contenu)
                sortie.append(
                    f'<div class="{classe}"><span class="encadre-titre">{inline(esc(libelle))}</span>\n'
                    f"{interieur}\n</div>"
                )
            continue

        if depouillee.startswith("```"):
            i += 1
            code = []
            while i < len(lignes) and not lignes[i].strip().startswith("```"):
                code.append(lignes[i])
                i += 1
            i += 1
            sortie.append(f"<pre><code>{html_mod.escape(chr(10).join(code))}</code></pre>")
            continue

        if depouillee.startswith("|") and i + 1 < len(lignes) and est_separateur_tableau(lignes[i + 1]):
            tableau, i = rendre_tableau(lignes, i)
            sortie.append(tableau)
            continue

        m = re.match(r"^(#{1,4})\s+(.*)$", depouillee)
        if m:
            niveau = len(m.group(1))
            texte = m.group(2).strip()
            if niveau == 1:
                numero = len(CHAPTER_TITLES) + 1
                marqueur = f"CH{numero:02d}"
                CHAPTER_TITLES.append((numero, texte))
                HEADINGS.append((1, marqueur, f"{numero}.", texte))
                sortie.append(
                    f'<h1 id="ch{numero}"><span class="chapitre-num">Chapitre {numero}</span>'
                    f'<span class="marqueur">[[{marqueur}]]</span>{inline(esc(texte))}</h1>'
                )
            elif niveau == 2:
                sec = sum(1 for h in HEADINGS if h[0] == 2 and h[1].startswith(f"S{numero:02d}")) + 1
                marqueur = f"S{numero:02d}{sec:02d}"
                HEADINGS.append((2, marqueur, f"{numero}.{sec}.", texte))
                sortie.append(
                    f'<h2 id="s{numero}-{sec}"><span class="marqueur">[[{marqueur}]]</span>'
                    f"{inline(esc(texte))}</h2>"
                )
            elif niveau == 3:
                sortie.append(f"<h3>{inline(esc(texte))}</h3>")
            else:
                sortie.append(f"<h4>{inline(esc(texte))}</h4>")
            i += 1
            continue

        if re.match(r"^\s*([-*]|\d+[.)])\s+", ligne):
            bloc = []
            i = rendre_listes(lignes, i, bloc)
            sortie.append("\n".join(bloc))
            continue

        # paragraphe : on regroupe les lignes consecutives
        bloc = [depouillee]
        i += 1
        while i < len(lignes):
            suivante = lignes[i].strip()
            if (
                not suivante
                or suivante.startswith(("```", "::: ", "|"))
                or suivante == "[PAGEBREAK]"
                or re.match(r"^#{1,4}\s+", suivante)
                or re.match(r"^\s*([-*]|\d+[.)])\s+", lignes[i])
            ):
                break
            bloc.append(suivante)
            i += 1
        sortie.append(f"<p>{inline(esc(' '.join(bloc)))}</p>")

    return "\n".join(sortie)


# --------------------------------------------------------------------------
# Sommaire et page de couverture
# --------------------------------------------------------------------------
def construire_sommaire(pages=None):
    pages = pages or {}
    lignes = ['<div class="toc-page">', "<h1>Sommaire</h1>"]
    lignes.append('<p class="small">Chaque ligne indique le numero de page PDF. '
                  'Les liens sont egalement cliquables dans le PDF.</p>')
    lignes.append('<div id="toc"><ul>')
    numero_chapitre = 0
    for niveau, marqueur, etiquette, titre in HEADINGS:
        titre_propre = re.sub(r"[`*]", "", titre)
        if niveau == 1:
            numero_chapitre += 1
            page = pages.get(marqueur, "")
            lignes.append(
                f'<li class="toc-l1"><a href="#ch{numero_chapitre}">'
                f'<span class="toc-label">{numero_chapitre}. {esc(titre_propre)}</span>'
                f'<span class="toc-dots"></span><span class="toc-page">{page}</span></a></li>'
            )
        else:
            page = pages.get(marqueur, "")
            lignes.append(
                f'<li class="toc-l2"><a href="#s{numero_chapitre}-{int(etiquette.split(".")[1])}">'
                f'<span class="toc-label">{esc(etiquette)} {esc(titre_propre)}</span>'
                f'<span class="toc-dots"></span><span class="toc-page">{page}</span></a></li>'
            )
    lignes.append("</ul></div></div>")
    return "\n".join(lignes)


COUVERTURE = """
<div class="cover">
  <div class="cover-band">
    <div class="kicker">Paositra Malagasy &middot; Direction des Syst&egrave;mes d'Information et du Digital</div>
    <h1>PAOSITRA SMART ASSET</h1>
    <p class="subtitle">Guide complet du projet<br>
    Comprendre, pr&eacute;senter, d&eacute;fendre et faire &eacute;voluer<br>
    un syst&egrave;me de gestion et de tra&ccedil;abilit&eacute; des stocks</p>
  </div>

  <div class="cover-body">
    <p class="lead"><strong>Bienvenue.</strong> Ce guide a &eacute;t&eacute; &eacute;crit pour vous, m&ecirc;me si vous n'avez
    jamais programm&eacute;. Il part de z&eacute;ro : il explique les mots, montre le code r&eacute;el du projet,
    et vous accompagne jusqu'&agrave; l'oral de soutenance. Vous n'avez pas besoin de tout m&eacute;moriser :
    vous avez besoin de comprendre la logique, puis de savoir retrouver l'information.</p>

    <div class="cover-grid">
      <div class="cover-card"><strong>Partie 1 &middot; Comprendre</strong>
      Le m&eacute;tier, les technologies (avec de vrais mini-cours), l'architecture et la structure des fichiers.</div>
      <div class="cover-card"><strong>Partie 2 &middot; Lire le code</strong>
      Chaque fichier important est expliqu&eacute; bloc par bloc, avec le pourquoi et le r&ocirc;le.</div>
      <div class="cover-card"><strong>Partie 3 &middot; Agir</strong>
      Installer, parcourir un cas concret, ajouter des fonctionnalit&eacute;s, d&eacute;boguer, r&eacute;pondre &agrave; l'oral.</div>
    </div>
  </div>

  <div class="cover-footer">
    Projet de stage &mdash; document p&eacute;dagogique &middot; Version 1.0 &middot; Novembre 2026<br>
    Frontend React &middot; Backend Django + Django REST Framework &middot; Base PostgreSQL
  </div>
</div>
"""


# --------------------------------------------------------------------------
# Assemblage
# --------------------------------------------------------------------------
def lire_parts():
    fichiers = sorted(PARTS.glob("*.md"))
    return [(f, f.read_text(encoding="utf-8").splitlines()) for f in fichiers]


def construire_html(pages=None):
    CHAPTER_TITLES.clear()
    HEADINGS.clear()
    parts = lire_parts()
    corps = []
    for _, lignes in parts:
        corps.append('<section class="partie">')
        corps.append(rendre_blocs(lignes))
        corps.append("</section>")

    css = (ROOT / "style.css").read_text(encoding="utf-8")
    sommaire = construire_sommaire(pages)
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>Guide complet - PAOSITRA SMART ASSET</title>
<style>
{css}
</style>
</head>
<body>
{COUVERTURE}
{sommaire}
{''.join(corps)}
</body>
</html>
"""


def convertir_pdf(chemin_html, chemin_pdf):
    if chemin_pdf.exists():
        chemin_pdf.unlink()
    subprocess.run(
        [
            str(EDGE),
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={chemin_pdf}",
            chemin_html.as_uri(),
        ],
        check=True,
        capture_output=True,
    )
    if not chemin_pdf.exists():
        raise SystemExit("La conversion PDF a echoue.")


def lire_pages_marqueurs(chemin_pdf):
    pages = {}
    lecteur = PdfReader(str(chemin_pdf))
    for index, page in enumerate(lecteur.pages):
        texte = re.sub(r"\s+", "", page.extract_text() or "")
        for marqueur in re.findall(r"\[\[([A-Z0-9]+)\]\]", texte):
            pages.setdefault(marqueur, index + 1)
    return pages


def numeroter(source, destination):
    ecrivain = PdfWriter(clone_from=str(source))
    largeur, hauteur = A4
    for index, page in enumerate(ecrivain.pages):
        if index > 0:
            tampon = io.BytesIO()
            dessin = canvas.Canvas(tampon, pagesize=A4)
            dessin.setFillColorRGB(0.36, 0.42, 0.50)
            dessin.setFont("Helvetica", 7.2)
            dessin.drawString(42, 21, "PAOSITRA SMART ASSET  -  Guide complet du projet")
            dessin.setFont("Helvetica-Bold", 7.6)
            dessin.drawRightString(largeur - 42, 21, str(index + 1))
            dessin.setStrokeColorRGB(0.86, 0.89, 0.93)
            dessin.setLineWidth(0.4)
            dessin.line(42, 29, largeur - 42, 29)
            dessin.save()
            tampon.seek(0)
            page.merge_page(PdfReader(tampon).pages[0])
    with open(destination, "wb") as fichier:
        ecrivain.write(fichier)


def main():
    print("1/4  Construction du HTML provisoire...")
    HTML_PATH.write_text(construire_html(), encoding="utf-8")
    convertir_pdf(HTML_PATH, PDF_PASS1)

    print("2/4  Lecture des numeros de page...")
    pages = lire_pages_marqueurs(PDF_PASS1)
    manquants = [m for _, m, _, _ in HEADINGS if m not in pages]
    if manquants:
        print("     Marqueurs introuvables (normal si mise en page dense) :", ", ".join(manquants[:10]))

    print("3/4  Construction du HTML final et conversion...")
    HTML_PATH.write_text(construire_html(pages), encoding="utf-8")
    convertir_pdf(HTML_PATH, PDF_PASS2)

    print("4/4  Numerotation et ecriture du PDF final...")
    numeroter(PDF_PASS2, PDF_FINAL)
    print(f"     Termine : {PDF_FINAL}")


if __name__ == "__main__":
    main()
