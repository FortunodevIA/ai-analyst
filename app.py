# =============================================================
#  FORTUNO – Interface (Streamlit)
#  Quatre pages : Accueil, Mes données, Analyse IA, Rapports
#  L'apparence et les animations sont dans style.css et .streamlit/config.toml
#  Lancement :  streamlit run app.py
# =============================================================

import base64
import importlib
import re
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from html import escape
from urllib.parse import quote
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from donnees import (charger_fichier, charger_table, colonnes_finances, colonnes_numeriques, convertir_dates, donnees_exemple, en_ligne,
                     est_montant, lister_tables, trouver_categorie, trouver_dates)

DOSSIER = Path(__file__).parent
NUIT, TEXTE = "#0B1F47", "#37415A"
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]
MOIS_COURTS = ["Janv.", "Févr.", "Mars", "Avr.", "Mai", "Juin", "Juil.", "Août", "Sept.", "Oct.", "Nov.", "Déc."]
JOURS = ["Lun.", "Mar.", "Mer.", "Jeu.", "Ven.", "Sam.", "Dim."]
PAGES = {"Accueil": "home", "Mes données": "database",
         "Analyse IA": "auto_awesome", "Rapports": "bar_chart"}
# Les cartes de chaque page (voir feuille_de_style)
CARTES = [("etapes", "photo", "total", "lignes", "moyenne", "classement", "semaine", "part_"),
          ("fichier", "base", "table", "etat", "volume"),
          ("vide", "apercu"),
          ("vide", "attente", "rapport", "recos", "graphique_", "finances", "chaleur")]
# Couleurs des parts : distinctes aussi pour les daltoniens (contrôlées), toujours dans cet ordre
SERIES = ["#1F4FA3", "#C2851C", "#0B8062", "#C2472C", "#7E4AA8"]
SANS_BARRE = {"displayModeBar": False}
LIMITES = {"questions": 10, "rapports": 2}       # par visite, quand l'app est en ligne : l'IA gratuite est partagée

st.set_page_config(page_title="FORTUNO", page_icon=str(DOSSIER / "images/logo.png"), layout="wide")


@st.cache_data
def image(nom: str) -> str:
    return f"data:image/{'png' if nom.endswith('png') else 'jpeg'};base64," + base64.b64encode((DOSSIER / "images" / nom).read_bytes()).decode()


@st.cache_data
def feuille_de_style(modifie: float) -> str:
    """style.css + les animations d'arrivée. Chaque page a son propre nom d'animation :
    le navigateur la rejoue quand on change de page, mais pas quand on change un filtre."""
    regles = []
    for i in range(len(PAGES)):
        page = f".st-key-page_{i}"
        regles.append(
            f"@keyframes carte{i} {{ from {{ transform: translateY(12px); }} }}"
            f"@keyframes mot{i} {{ from {{ transform: translateY(7px); }} }}"
            f"@keyframes barre{i} {{ from {{ transform: scaleX(0); }} }}"
            f"@keyframes trace{i} {{ from {{ clip-path: inset(0 100% 0 0); }} to {{ clip-path: inset(0 0 0 0); }} }}"
            f"{page} :is([class*='st-key-carte_'], .indicateurs div) {{ animation: carte{i} .38s var(--doux) backwards; }}"
            f"{page} .titre span {{ animation: mot{i} .35s var(--doux) backwards; }}"
            f"{page} .titre p {{ animation: mot{i} .35s .1s var(--doux) backwards; }}"
            f"{page} .top i {{ animation: barre{i} .5s .15s var(--doux) backwards; }}"
            f"{page} [data-testid='stPlotlyChart'] {{ animation: trace{i} .55s .1s var(--doux) backwards; }}")
    # Au changement de page, les cartes de l'ancienne page disparaissent tout de suite
    for i, cartes in enumerate(CARTES):
        garder = ", ".join(f"[class*='st-key-carte_{c}']" for c in cartes)
        regles.append(f".st-key-page_{i} [class*='st-key-carte_']:not({garder}) {{ display: none; }}")
        # l'anneau, les mini-courbes et les barres se dessinent
        regles.append(f"@keyframes tour{i} {{ from {{ --tour: 0%; }} }}"
                      f".st-key-page_{i} .anneau .part {{ animation: tour{i} .7s .1s var(--doux) backwards; }}"
                      f".st-key-page_{i} .etincelle {{ animation: trace{i} .7s .1s var(--doux) backwards; }}")
    retards = {"lignes": .03, "moyenne": .06, "classement": .09, "semaine": .12, "photo": .15, "recos": .05}
    regles += [f"[class*='st-key-page_'] .st-key-carte_{nom} {{ animation-delay: {s}s; }}" for nom, s in retards.items()]
    regles += [f"[class*='st-key-page_'] .indicateurs div:nth-child({n}) {{ animation-delay: {n * .03:.2f}s; }}" for n in range(1, 7)]
    regles += [f".titre span:nth-of-type({n}) {{ animation-delay: {n * .025:.3f}s !important; }}" for n in range(1, 12)]
    css = (DOSSIER / "style.css").read_text(encoding="utf-8")
    return css.replace("/* ANIMATIONS_PAR_PAGE */", "\n".join(regles))


st.html(f"<style>{feuille_de_style((DOSSIER / 'style.css').stat().st_mtime)}</style>")
if en_ligne():      # l'hébergeur ajoute « Fork » en haut et deux boutons en bas à droite : on leur laisse la place
    st.html("""<style>[data-testid="stToolbar"] { display: none; }
        @media (max-width: 900px) {
            .st-key-nav { bottom: 58px; }
            .st-key-saisie { bottom: 132px; }
            [data-testid="stMainBlockContainer"] { padding-bottom: 142px; }
        }</style>""")

etat = st.session_state
TELEPHONE = "Mobi" in (st.context.headers.get("User-Agent") or "")      # graphiques plus compacts
etat.setdefault("messages", [])
etat.setdefault("page", "Accueil")
if etat.page not in PAGES:      # page renommée pendant qu'un onglet était ouvert
    etat.page = "Accueil"


# -------------------------------------------------------------
# Petites fonctions
# -------------------------------------------------------------
def aller(page: str) -> None:
    etat.page = page


@st.cache_resource
def atelier() -> ThreadPoolExecutor:
    """L'IA travaille à part : changer de page ne coupe plus une réponse en cours."""
    return ThreadPoolExecutor(max_workers=4)


@st.cache_resource
def prechauffer() -> Future:
    """Charge les outils d'IA (une quinzaine de secondes) dès l'ouverture,
    pendant que l'utilisateur choisit son fichier."""
    return atelier().submit(lambda: [importlib.import_module(m) for m in ("model", "equipe")] and None)


def travail_question(df: pd.DataFrame, question: str) -> dict:
    import model
    return model.poser_question(df, question)


def travail_rapport(df: pd.DataFrame):
    """Renvoie (plan, None), ou (None, message d'erreur)."""
    import equipe
    import model
    try:
        return equipe.lancer_analyse(df), None
    except Exception as e:
        return None, f"L'analyse a échoué : {model.expliquer_erreur(e)}"


ACCENTS = {"categorie": "catégorie", "cout": "coût", "benefice": "bénéfice", "quantite": "quantité", "unite": "unité",
           "reference": "référence", "region": "région", "periode": "période", "depense": "dépense", "depenses": "dépenses"}


def joli(colonne: str) -> str:
    """montant_total_fcfa → Montant total"""
    mots = [m for m in re.sub(r"[(]\s*(fcfa|cfa|xof)\s*[)]", " ", colonne.replace("_", " "), flags=re.I).split() if m.lower() not in ("fcfa", "cfa", "xof")]
    texte = " ".join(ACCENTS.get(m.lower(), m) for m in mots) or colonne
    return texte[0].upper() + texte[1:]


def nom_mois(periode) -> str:
    return f"{MOIS[periode.month - 1]} {periode.year}"


def titre(texte: str, sous_titre: str) -> None:
    """Titre dont les mots apparaissent l'un après l'autre. *mot* = en doré."""
    mots = "".join(f"<span>{'<em>' + m.strip('*') + '</em>' if '*' in m else m}</span> " for m in texte.split())
    st.html(f'<div class="titre"><h1>{mots}</h1><p>{sous_titre}</p></div>')


def nombre(valeur, decimales: int = 0) -> str:
    """1234567.8 → 1 234 568 (format français, espaces insécables)."""
    return f"{valeur:,.{decimales}f}".replace(",", "\u00a0").replace(".", ",")


def court(valeur) -> str:
    """Version courte pour les grands totaux : 59 213 081 → 59,2 M."""
    for seuil, lettre in ((1e9, "Md"), (1e6, "M")):
        if abs(valeur) >= seuil:
            return f"{nombre(valeur / seuil, 1)}\u00a0{lettre}"
    return nombre(valeur)


def utiliser(df: pd.DataFrame, nom: str, ignorees: int = 0) -> None:
    """Nouvelles données : on repart d'une discussion et d'un rapport vides."""
    etat.df, etat.nom_source, etat.lignes_ignorees = df, nom, ignorees
    etat.messages = []
    for cle in ("plan", "montant", "categorie", "question_en_cours", "rapport_en_cours"):
        etat.pop(cle, None)
    if etat.page == "Mes données":
        etat.page = "Accueil"
    st.rerun()


def permis(quoi: str) -> bool:
    """En ligne, chaque visiteur a un nombre limité de demandes à l'IA."""
    if not en_ligne():
        return True
    faits = etat.setdefault("demandes", {}).get(quoi, 0)
    if faits >= LIMITES[quoi]:
        return False
    etat.demandes[quoi] = faits + 1
    return True


def confidentialite() -> None:
    if en_ligne():
        st.html('<p class="note">Votre fichier n\'est pas enregistré. Si vous utilisez l\'IA, des extraits et des totaux sont envoyés '
                "à Groq ou à OpenRouter : ne chargez rien de confidentiel.</p>")


def chargeur(cle: str) -> None:
    fichier = st.file_uploader("Fichier CSV ou Excel", type=["csv", "xlsx", "xls"], key=cle,
                               label_visibility="collapsed")
    if fichier is not None and etat.get("fichier_id") != fichier.file_id:
        try:
            df, ignorees = charger_fichier(fichier)
        except Exception as e:
            st.error(f"Impossible de lire ce fichier : {e}")
            return
        etat.fichier_id = fichier.file_id
        utiliser(df, fichier.name, ignorees)


def choisir(label: str, options: list[str], cle: str) -> str | None:
    """Liste déroulante dont le choix survit au changement de page."""
    if not options:
        return None
    index = options.index(etat[cle]) if etat.get(cle) in options else 0
    etat[cle] = st.selectbox(label, options, index=index, format_func=joli)
    return etat[cle]


def habiller(fig: go.Figure, hauteur: int) -> go.Figure:
    fig.update_layout(
        height=hauteur, margin=dict(l=0, r=8, t=12, b=0), showlegend=False, separators=", ",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Instrument Sans, sans-serif", size=13, color=TEXTE),
        xaxis=dict(showgrid=False, title=None, automargin=True, fixedrange=True),
        yaxis=dict(gridcolor="rgba(11,31,71,.16)", griddash="dot", zeroline=False, rangemode="tozero", title=None,
                   automargin=True, fixedrange=True, nticks=5),
        hoverlabel=dict(bgcolor=NUIT, bordercolor=NUIT, font=dict(color="#FFFFFF", size=13)),
    )
    return fig


def courbe(x, y, unite: str) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=x, y=y, mode="lines+markers", line=dict(color=NUIT, width=3, shape="spline", smoothing=.5), marker=dict(color=NUIT, size=7),
        fill="tozeroy", fillgradient=dict(type="horizontal", colorscale=[[0, "rgba(11,36,84,.20)"],
                                                                        [1, "rgba(217,160,58,.50)"]]),
        hovertemplate=f"%{{x}}<br><b>%{{y:,.0f}} {unite}</b><extra></extra>"))
    if len(x):      # le dernier point est mis en avant, comme sur la maquette
        fig.add_scatter(x=[x[-1]], y=[y[-1]], mode="markers", hoverinfo="skip",
                        marker=dict(color=NUIT, size=11, line=dict(color="#E7B95C", width=4)))
    return fig


def dessin_svg(contenu: str, vue: str, classe: str, texte: str = "", options: str = "") -> str:
    """Streamlit retire les balises <svg> : le dessin passe donc par une image."""
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vue}" {options}>{contenu}</svg>'
    return f'<img class="{classe}" alt="{texte}" title="{texte}" src="data:image/svg+xml,{quote(svg)}">'


def etincelle(valeurs: list, clair: bool = False) -> str:
    """Mini-courbe sans axes, sous un chiffre."""
    v = [float(x) for x in valeurs if pd.notna(x)]
    if len(v) < 3:
        return ""
    bas, haut = min(v), max(v)
    pts = [(i * 100 / (len(v) - 1), 25 - (x - bas) / ((haut - bas) or 1) * 21) for i, x in enumerate(v)]
    ligne = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    trait, fond = ("#F0C264", "rgba(240,194,100,.22)") if clair else (NUIT, "rgba(217,152,43,.28)")
    return dessin_svg(
            f'<polygon points="0,28 {ligne} 100,28" fill="{fond}"/>'
            f'<polyline points="{ligne}" fill="none" stroke="{trait}" stroke-width="2" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>',
            "0 0 100 28", "etincelle", options='preserveAspectRatio="none"')


def anneau(parts: list[tuple], centre: str, sous_centre: str) -> str:
    """Anneau de répartition. parts = (nom, valeur, couleur)."""
    total = sum(v for _, v, _ in parts) or 1
    cercles, legende, resume, debut = "", "", [], 0.0
    for nom, v, couleur in parts:
        p = v / total * 100
        trait = max(p - (.8 if len(parts) > 1 else 0), .4)       # petit espace entre deux parts
        info = f"{escape(str(nom))} : {nombre(v)} ({nombre(p, 1)} %)"
        resume.append(info)
        cercles += (f'<circle cx="50" cy="50" r="42" fill="none" stroke-width="15" pathLength="100" stroke="{couleur}" '
                    f'stroke-dasharray="{trait:.2f} {100 - trait:.2f}" stroke-dashoffset="{-debut:.2f}"/>')
        legende += (f'<li title="{info}"><i style="background:{couleur}"></i><span>{escape(str(nom))}</span>'
                    f"<b>{nombre(p)} %</b></li>")
        debut += p
    return (f'<div class="anneau"><div class="rond">'
            + dessin_svg(f'<g transform="rotate(-90 50 50)">{cercles}</g>', "0 0 100 100", "part", "&#10;".join(resume)) +
            f"<p><b>{centre}</b><small>{escape(sous_centre)}</small></p></div><ul>{legende}</ul></div>")


def parts_de(df: pd.DataFrame, colonne: str, montant: str, tout: pd.DataFrame) -> list[tuple]:
    """Les 4 plus grandes catégories + « Autres ». La couleur suit la catégorie, même si on change de mois."""
    ordre = tout.groupby(colonne)[montant].sum().sort_values(ascending=False).index
    tetes = list(ordre[:5] if len(ordre) <= 5 else ordre[:4])
    sommes = df.groupby(colonne)[montant].sum()
    parts = [(n, float(sommes.get(n, 0)), SERIES[i]) for i, n in enumerate(tetes)]
    reste = float(sommes.sum()) - sum(v for _, v, _ in parts)
    if len(ordre) > 5:
        parts.append(("Autres", reste, "#7D8496"))
    return [p for p in parts if p[1] > 0]


def petites_categories(df: pd.DataFrame, sauf: tuple = ()) -> list[str]:
    """Colonnes de 2 à 12 valeurs, idéales pour un anneau."""
    mots = ("categorie", "catégorie", "paiement", "statut", "ville", "type")
    choix = [c for c in trouver_categorie(df) if c not in sauf and df[c].nunique() <= 12]
    return sorted(choix, key=lambda c: next((i for i, m in enumerate(mots) if m in c.lower()), len(mots)))


def classement_html(serie: pd.Series, n: int = 5) -> str:
    haut = serie.head(n)
    maxi = max(haut.max(), 1)
    return '<div class="top">' + "".join(
        f'<div title="{nombre(v)}"><span>{escape(str(nom))}</span><span>{court(v)}</span></div>'
        f'<p><i style="width:{max(v, 0) / maxi * 100:.0f}%"></i></p>' for nom, v in haut.items()) + "</div>"


def chaleur(df: pd.DataFrame, dates: pd.Series, montant: str, unite: str) -> go.Figure:
    """Mois × jour de la semaine : plus c'est foncé, plus on a vendu."""
    grille = (df[montant].groupby([dates.dt.to_period("M"), dates.dt.dayofweek]).sum().unstack(fill_value=0)
              .reindex(columns=range(7), fill_value=0).tail(12))
    une_annee = len({p.year for p in grille.index}) == 1
    noms = [MOIS_COURTS[p.month - 1] + ("" if une_annee else f" {p.year % 100}") for p in grille.index]
    fig = go.Figure(go.Heatmap(
        z=grille.T.values[::-1], x=noms, y=JOURS[::-1], xgap=4, ygap=4, showscale=not TELEPHONE,
        colorscale=[[0, "#EADFCB"], [.5, "#7C93BD"], [1, "#0B2454"]],
        colorbar=dict(thickness=10, outlinewidth=0, tickformat="~s", len=.9),
        hovertemplate=f"%{{y}} %{{x}}<br><b>%{{z:,.0f}} {unite}</b><extra></extra>"))
    fig = habiller(fig, 250 if TELEPHONE else 290)
    fig.update_yaxes(showgrid=False, nticks=7)
    return fig


def finances(df: pd.DataFrame, dates: pd.Series) -> tuple[go.Figure, str] | None:
    """Ventes, coûts et bénéfice mois par mois, sur un seul axe."""
    ventes, cout, gain = colonnes_finances(df)
    choix = [(c, SERIES[k]) for c, k in ((ventes, 0), (cout, 3), (gain, 2)) if c]
    if len(choix) < 2:
        return None
    mois = dates.dt.to_period("M")
    fig, legende = go.Figure(), ""
    for col, couleur in choix:
        serie = df.groupby(mois)[col].sum()
        fig.add_scatter(x=[f"{MOIS_COURTS[p.month - 1]} {p.year % 100}" for p in serie.index], y=serie.tolist(),
                        mode="lines+markers", name=joli(col), line=dict(color=couleur, width=2.5, shape="spline", smoothing=.5),
                        marker=dict(size=7), hovertemplate=f"{joli(col)} : <b>%{{y:,.0f}}</b><extra></extra>")
        legende += f'<li><i style="background:{couleur}"></i>{escape(joli(col))}</li>'
    fig = habiller(fig, 230 if TELEPHONE else 290)
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(nticks=6 if TELEPHONE else 12)
    return fig, f'<ul class="legende">{legende}</ul>'


def barres(x, y, unite: str) -> go.Figure:
    return go.Figure(go.Bar(x=x, y=y, marker=dict(color=NUIT, cornerradius=6), width=.6,
                            hovertemplate=f"%{{x}}<br><b>%{{y:,.0f}} {unite}</b><extra></extra>"))


# -------------------------------------------------------------
# Barre du haut : marque, menu en pilule, fichier chargé
# -------------------------------------------------------------
MENU_IMMEDIAT = """<script>
(() => {
  document.querySelectorAll('.st-key-nav').forEach(n => { n.style.removeProperty('--actif'); delete n.dataset.vers; });
  if (window.fortunoMenu) return;
  window.fortunoMenu = true;
  document.addEventListener('click', e => {
    const choix = e.target.closest('[class*="st-key-nav_"]'), menu = e.target.closest('.st-key-nav');
    if (!choix || !menu) return;
    const i = choix.className.match(/st-key-nav_(\\d)/)[1];
    menu.style.setProperty('--actif', i);
    menu.dataset.vers = i;
  }, true);
})();
</script>"""


def barre_du_haut() -> None:
    actif = list(PAGES).index(etat.page)      # la pastille et la couleur du texte changent ensemble
    st.html(f"<style>.st-key-nav {{ --actif: {actif}; }} .st-key-nav .st-key-nav_{actif} button {{ color: var(--nuit) !important; }}</style>")
    etat.tour = etat.get("tour", 0) + 1      # texte différent à chaque passage, pour que le script se relance
    st.html(f"{MENU_IMMEDIAT}<i hidden>{etat.tour}</i>", unsafe_allow_javascript=True)
    # une page s'ouvre toujours par le haut
    st.html(f"<script>document.querySelector('[data-testid=\"stMain\"]')?.scrollTo(0, 0)</script><i hidden>{etat.page}</i>",
            unsafe_allow_javascript=True)
    a, b, c = st.container(key="barre").columns([1, 2.5, 1], vertical_alignment="center")
    with a:
        st.html(f'<div class="marque"><img src="{image("logo.png")}" alt=""><b>FORTUNO</b></div>')
    with b, st.container(key="nav", horizontal=True, gap=None):
        for i, (page, icone) in enumerate(PAGES.items()):
            st.button(page, key=f"nav_{i}", icon=f":material/{icone}:", width="stretch", on_click=aller, args=(page,),
                      type="primary" if etat.page == page else "secondary")
    if "df" in etat:
        with c, st.container(key="fichier"):
            st.button(etat.nom_source, icon=":material/folder_open:", on_click=aller, args=("Mes données",),
                      help=f"{nombre(len(etat.df))} lignes. Cliquez pour changer de fichier.")


# Fait monter les chiffres de 0 à leur valeur. Le vrai chiffre est déjà dans la page :
# si le script ne tourne pas, rien n'est faux ni manquant.
COMPTEUR = """<script>
(() => {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.querySelectorAll('[data-n]').forEach(el => {
    if (el.dataset.fait === el.dataset.n) return;
    el.dataset.fait = el.dataset.n;
    const fin = el.textContent, but = parseFloat(el.dataset.n), dec = +el.dataset.d, t0 = performance.now(), duree = 650;
    const f = new Intl.NumberFormat('fr-FR', {minimumFractionDigits: dec, maximumFractionDigits: dec});
    const pas = t => {
      if (!el.isConnected || el.dataset.fait !== String(el.dataset.n)) return;
      const p = Math.min((t - t0) / duree, 1);
      el.textContent = p < 1 ? f.format(but * (1 - Math.pow(1 - p, 4))) : fin;
      if (p < 1) requestAnimationFrame(pas);
    };
    requestAnimationFrame(pas);
  });
})();
</script>"""


def anime(valeur, exact: bool = False) -> str:
    """Un nombre court (59,2 M), ou exact au franc près, prêt à être animé."""
    if pd.isna(valeur):
        return "—"
    texte = nombre(valeur) if exact else court(valeur)
    chiffres, _, lettre = texte.partition("\u00a0M") if "\u00a0M" in texte else (texte, "", "")
    suffixe = texte[len(chiffres):]
    brut = chiffres.replace("\u00a0", "").replace(",", ".")
    return f'<span data-n="{brut}" data-d="{1 if "," in chiffres else 0}">{chiffres}</span>{suffixe}'


# -------------------------------------------------------------
# Page 1 : Accueil
# -------------------------------------------------------------
SLOGAN = "Vos ventes parlent, FORTUNO *les* *écoute.*"


def page_bienvenue() -> None:
    titre(SLOGAN, "Importez votre fichier et transformez vos données de vente en décisions claires.")
    gauche, droite = st.columns([1.5, 1], gap="small")
    with gauche, st.container(key="carte_etapes", height="stretch"):
        st.html('<div class="etapes"><div class="section" style="display:block">Trois étapes, et vous y voyez clair</div>'
                "<div><b>1</b><strong>Chargez vos ventes</strong><span>Un fichier CSV ou Excel suffit.</span></div>"
                "<div><b>2</b><strong>Regardez vos chiffres</strong><span>Totaux, évolution et meilleurs produits.</span></div>"
                "<div><b>3</b><strong>Interrogez l'IA</strong><span>Posez une question, ou demandez un rapport complet.</span></div></div>")
        a, b = st.container(key="actions").columns(2)
        with a:
            chargeur("fichier_accueil")
        with b:
            if st.button("Voir un exemple", key="exemple", icon=":material/visibility:"):
                utiliser(donnees_exemple(), "Exemple (ventes fictives)")
        confidentialite()
    with droite, st.container(key="carte_photo", height="stretch"):
        st.html('<p class="nom">Pensé pour votre commerce<small>Vos chiffres, expliqués simplement.</small></p>')


def page_sans_donnees() -> None:
    """Analyse IA ou Rapports ouverts avant d'avoir chargé un fichier."""
    ia_page = etat.page == "Analyse IA"
    titre(etat.page, "Il ne manque que vos ventes.")
    with st.container(key="carte_vide"):
        st.html('<div class="vide">' + dessin_svg(
                    '<g fill="#0B1F47"><rect x="0" y="40" width="16" height="24" rx="5"/><rect x="26" y="26" width="16" height="38" rx="5"/>'
                    '<rect x="52" y="33" width="16" height="31" rx="5"/></g><rect fill="#D9982B" x="78" y="10" width="16" height="54" rx="5"/>',
                    "0 0 94 64", "illustration") +
                f'<div class="section">{"Posez vos questions à l’IA" if ia_page else "Obtenez votre rapport complet"}</div>'
                "<p>Chargez un fichier CSV ou Excel pour commencer. Vous resterez sur cette page.</p></div>")
        a, b = st.container(key="actions").columns(2)
        with a:
            chargeur("fichier_vide")
        with b:
            if st.button("Voir un exemple", key="exemple", icon=":material/visibility:"):
                utiliser(donnees_exemple(), "Exemple (ventes fictives)")
        confidentialite()


@st.fragment      # changer un filtre ne recalcule que cette page
def page_ensemble(df: pd.DataFrame) -> None:
    titre(SLOGAN, f"Voici ce que racontent vos {nombre(len(df))} lignes de données.")
    date_col, dates = trouver_dates(df)
    periodes = dates.dt.to_period("M") if date_col else None

    a, b, c = st.container(key="filtres").columns(3)
    with a:
        montant = choisir("Montant à suivre", colonnes_numeriques(df), "montant")
    with b:
        categorie = choisir("Classer par", trouver_categorie(df, date_col), "categorie")
    mois = None
    if date_col:
        with c:
            mois = st.selectbox("Période", [None, *sorted(periodes.dropna().unique(), reverse=True)],
                                format_func=lambda m: ("Tout" if TELEPHONE else "Toute la période") if m is None else nom_mois(m))
    if montant is None:
        st.info("Ce fichier n'a aucune colonne de nombres : ajoute une colonne montant pour voir tes chiffres.")
        return

    unite = "FCFA" if est_montant(montant) else ""
    suffixe = f", en {unite}" if unite else ""
    choix = df if mois is None else df[periodes == mois]
    classement = choix.groupby(categorie)[montant].sum().sort_values(ascending=False) if categorie else None

    # Évolution réelle : le mois choisi (ou le dernier) comparé au mois précédent
    def puce(calcul) -> str:
        if not date_col or periodes.dropna().empty:
            return ""
        ref = mois if mois is not None else periodes.max()
        avant, apres = df[periodes == ref - 1], df[periodes == ref]
        if avant.empty or not calcul(avant) > 0:
            return ""
        ecart = (calcul(apres) / calcul(avant) - 1) * 100
        return (f'<span class="comparaison"><b class="puce {"plus" if ecart >= 0 else "moins"}">'
                f'{"+" if ecart >= 0 else "−"}{nombre(abs(ecart), 1)}\u00a0%</b>'
                f"{MOIS_COURTS[ref.month - 1].lower()} / {MOIS_COURTS[(ref - 1).month - 1].lower()}</span>")

    def kpi(nom: str, valeur, calcul, unite: str = "", grande: bool = False, mini: str = "") -> None:
        st.html(f'<p class="nom">{escape(nom)}</p><strong class="valeur{" grande" if grande else ""}" '
                f'title="{"" if pd.isna(valeur) else nombre(valeur)}">{anime(valeur, exact=grande)} <small>{unite}</small></strong>{puce(calcul)}{mini}')

    groupes = None
    if date_col:
        groupes = choix.groupby(periodes if mois is None and periodes.nunique() > 2 else dates[choix.index].dt.normalize())[montant]

    gauche, droite = st.columns([1.7, 1], gap="small")
    with gauche, st.container(key="carte_total", height="stretch"):
        prix_seul = any(m in montant.lower() for m in ("prix", "price"))      # chaque ligne est une vente à ce prix
        kpi("Total des ventes" if prix_seul else joli(montant) if "total" in montant.lower() else f"Total {joli(montant).lower()}", choix[montant].sum(), lambda d: d[montant].sum(), unite, grande=True)
        if date_col:
            if mois is None and periodes.nunique() > 1:
                serie = choix.groupby(periodes)[montant].sum()
                une_annee = len({p.year for p in serie.index}) == 1
                x = [MOIS_COURTS[p.month - 1] if une_annee else nom_mois(p) for p in serie.index]
            else:
                serie = choix.groupby(dates[choix.index].dt.normalize())[montant].sum()
                x = [f"{j.day} {(MOIS_COURTS if TELEPHONE else MOIS)[j.month - 1].lower()}" for j in serie.index]
            fig = habiller(courbe(x, serie.tolist(), unite), 200 if TELEPHONE else 310)
            fig.update_xaxes(nticks=4 if TELEPHONE else 7, tickangle=0)
            st.plotly_chart(fig, width="stretch", config=SANS_BARRE)
        elif classement is not None:
            haut = classement.head(8)
            st.plotly_chart(habiller(barres([str(i) for i in haut.index], haut.tolist(), unite), 200 if TELEPHONE else 310),
                            width="stretch", config=SANS_BARRE)
        else:
            st.caption("Ajoute une colonne de dates pour voir l'évolution de tes ventes.")
    with droite:
        x1, x2 = st.container(key="duo").columns(2, gap="small")
        with x1, st.container(key="carte_lignes", height="stretch"):
            kpi("Lignes de vente" if unite else "Lignes", len(choix), len, mini=etincelle(groupes.size().tolist(), clair=True) if groupes is not None else "")
        with x2, st.container(key="carte_moyenne", height="stretch"):
            kpi("Moyenne par ligne", choix[montant].mean(), lambda d: d[montant].mean(),
                mini=etincelle(groupes.mean().tolist()) if groupes is not None else "")
        if classement is not None and len(classement):
            with st.container(key="carte_classement"):
                st.html(f'<p class="nom">Classement<small>Par {escape(joli(categorie).lower())}{suffixe}</small></p>'
                        + classement_html(classement))

    anneaux = [c for c in petites_categories(df, sauf=(categorie, date_col))][:2] if choix[montant].min() >= 0 else []
    if anneaux:
        for i, (zone, col) in enumerate(zip(st.columns(len(anneaux), gap="small"), anneaux)):
            with zone, st.container(key=f"carte_part_{i}", height="stretch"):
                parts = parts_de(choix, col, montant, df)
                st.html(f'<p class="nom">Répartition<small>Par {escape(joli(col).lower())}{suffixe}</small></p>'
                        + anneau(parts, court(sum(v for _, v, _ in parts)), "au total"))

    bas_gauche, bas_droite = st.columns([1.7, 1], gap="small") if date_col else (None, st.container())
    if date_col:
        with bas_gauche, st.container(key="carte_semaine", height="stretch"):
            par_jour = choix.groupby(dates[choix.index].dt.dayofweek)[montant].sum().reindex(range(7), fill_value=0)
            st.html(f'<p class="nom">Vos jours de vente<small>Total par jour de la semaine{suffixe}</small></p>')
            fig = habiller(barres(JOURS, par_jour.tolist(), unite), 180 if TELEPHONE else 230)
            fig.update_traces(marker_color=["#D9982B" if v == par_jour.max() else NUIT for v in par_jour])
            st.plotly_chart(fig, width="stretch", config=SANS_BARRE)
    with bas_droite, st.container(key="carte_photo", height="stretch"):
        st.html('<p class="nom">Une question sur vos ventes ?<small>Demandez à l\'IA, comme à un collègue.</small></p>')
        if st.button("Poser une question", key="vers_ia", icon=":material/auto_awesome:"):
            aller("Analyse IA")
            st.rerun()
    if date_col:
        illisibles = int((dates.isna() & df[date_col].notna()).sum())
        if illisibles:
            st.warning(f"{illisibles} date(s) illisible(s) dans « {date_col} » : ces lignes manquent dans l'évolution.")
    st.html(f"{COMPTEUR}<i hidden>{montant} {mois}</i>", unsafe_allow_javascript=True)


# -------------------------------------------------------------
# Page 2 : Mes données
# -------------------------------------------------------------
def carte_base(zone) -> None:
    with zone, st.container(key="carte_base", height="stretch"):
        st.html('<p class="nom">Une base de données<small>Par exemple SQLite, si vous en avez une</small></p>')
        url = st.text_input("Adresse de la base", placeholder="sqlite:////home/moi/ma_base.db")
        if url:
            try:
                table = st.selectbox("Table", lister_tables(url))
                charge = charger_table(url, table) if table and st.button("Charger la table", type="primary") else None
            except Exception as e:
                st.error(f"Connexion impossible : {e}")
            else:
                if charge is not None:
                    utiliser(charge, table)


def page_donnees() -> None:
    public = en_ligne()
    titre("Mes données", "Chargez un fichier CSV ou Excel" + ("." if public else ", ou connectez une base de données."))
    gauche, droite = (st.container(), None) if public else st.columns([1, 1.7], gap="small")
    with gauche, st.container(key="carte_fichier", height="stretch"):
        st.html('<p class="nom">Un fichier<small>CSV ou Excel</small></p>')
        chargeur("fichier_donnees")
        confidentialite()
    if not public:       # en ligne, cette adresse donnerait accès au réseau et aux fichiers du serveur
        carte_base(droite)
    if "df" in etat:
        df = etat.df
        date_col, dates = trouver_dates(df)
        plein = float(df.notna().to_numpy().mean() * 100) if df.size else 0
        gauche, droite = st.columns([1, 1.7], gap="small") if date_col else (st.container(), None)
        with gauche, st.container(key="carte_etat", height="stretch"):
            manques = df.isna().sum()
            manques = manques[manques > 0].sort_values(ascending=False)
            detail = ("Aucune case vide." if manques.empty else
                      "Cases vides : " + ", ".join(f"{joli(c)} ({n})" for c, n in manques.head(3).items()) + ".")
            parts = [("Remplies", plein, SERIES[2])] + ([("Vides", 100 - plein, "#7D8496")] if plein < 100 else [])
            st.html('<p class="nom">État du fichier</p>' + anneau(parts, f"{nombre(int(plein * 10) / 10, 0 if plein == 100 else 1)} %", "rempli")
                    + f'<p class="note">{escape(detail)} Lignes en double : {int(df.duplicated().sum())}.</p>')
        if date_col:
            with droite, st.container(key="carte_volume", height="stretch"):
                par_mois = dates.dropna().dt.to_period("M").value_counts().sort_index().tail(24)
                st.html('<p class="nom">Lignes par mois<small>Pour repérer un mois oublié</small></p>')
                fig = habiller(barres([f"{MOIS_COURTS[p.month - 1]} {p.year % 100}" for p in par_mois.index], par_mois.tolist(), "lignes"),
                               190 if TELEPHONE else 230)
                fig.update_xaxes(nticks=6 if TELEPHONE else 12)
                st.plotly_chart(fig, width="stretch", config=SANS_BARRE)
        with st.container(key="carte_table"):
            st.html(f'<div class="section">{escape(etat.nom_source).replace("_", "_<wbr>")}</div>')
            st.caption(f"{nombre(len(df))} lignes, {len(df.columns)} colonnes. Aperçu des 100 premières.")
            if etat.get("lignes_ignorees"):
                st.warning(f"{etat.lignes_ignorees} ligne(s) mal formée(s) du CSV ignorée(s) : les totaux ne les comptent pas.")
            st.dataframe(df.head(100), width="stretch", hide_index=True)


# -------------------------------------------------------------
# Page 3 : Analyse IA (discussion)
# -------------------------------------------------------------
def graphique_de_reponse(tableau: pd.DataFrame) -> str:
    """Un tableau « nom → nombre » devient un classement en barres. Sinon : chaîne vide."""
    textes = [c for c in tableau.columns if not pd.api.types.is_numeric_dtype(tableau[c])]
    nombres = [c for c in tableau.columns if pd.api.types.is_numeric_dtype(tableau[c])]
    if len(textes) != 1 or not nombres or not 2 <= len(tableau) <= 60 or tableau[textes[0]].duplicated().any():
        return ""
    serie = tableau.set_index(textes[0])[nombres[0]].dropna()
    if serie.empty or serie.min() < 0:
        return ""
    temps = convertir_dates(pd.Series(serie.index)).notna().all()      # une suite de dates garde son ordre
    serie = serie.sort_index() if temps else serie.sort_values(ascending=False)
    n = 24 if temps else 10
    reste = f'<p class="note">Les {n} premiers sur {len(serie)}.</p>' if len(serie) > n else ""
    nom = re.sub(r"[_ ]par[_ ].*", "", str(nombres[0])) or str(nombres[0])      # « montant_par_produit » → « Montant »
    return f'<p class="nom">{escape(joli(nom))}<small>Par {escape(joli(str(textes[0])).lower())}</small></p>{classement_html(serie, n)}{reste}'


def tableau_de_reponse(tableau: pd.DataFrame) -> None:
    """Noms de colonnes lisibles, et chiffres dans une colonne étroite pour rester visibles sur téléphone."""
    serre = TELEPHONE and len(tableau.columns) == 2
    reglages = {c: st.column_config.NumberColumn(joli(str(c)), width=90 if serre else 105, format="localized")
                if pd.api.types.is_numeric_dtype(tableau[c]) and not pd.api.types.is_bool_dtype(tableau[c])
                else st.column_config.Column(joli(str(c)), width=140 if serre else None) for c in tableau.columns}
    st.dataframe(tableau, width="stretch", hide_index=True, column_config=reglages)


def unite_de_reponse(code: str | None) -> str:
    """« FCFA » si le calcul ne fait qu'agréger des montants. Dans le doute (nombre de ventes, taux…) : rien."""
    code = (code or "").lower()
    if re.search(r"count|len\(|quantit|nombre|nunique|corr|taux|pourcent|[/%]", code):
        return ""
    colonnes = re.findall(r"\b(?:sum|avg|min|max)\(\s*[\"'`]?(\w+)", code)
    colonnes += re.findall(r"\[[\"'](\w+)[\"']\]\.(?:sum|mean|median|min|max)\(", code)
    return "\u00a0FCFA" if colonnes and all(est_montant(c) for c in colonnes) else ""


def afficher_reponse(reponse: dict) -> None:
    valeur = reponse.get("valeur")
    if isinstance(valeur, pd.DataFrame):
        dessin = graphique_de_reponse(valeur)
        if dessin:
            st.html(dessin)
            with st.expander("Voir le tableau"):
                tableau_de_reponse(valeur)
        else:
            tableau_de_reponse(valeur)
    elif reponse.get("type") == "chart":
        st.image(valeur)
    else:
        if reponse.get("type") == "number" and pd.notna(valeur):
            valeur = f"**{nombre(valeur, 0 if float(valeur).is_integer() else 2)}{unite_de_reponse(reponse.get('code'))}**"
        st.markdown(str(valeur))


def montrer_question() -> None:
    """Amène la dernière question en haut de l'écran, avec sa réponse juste dessous."""
    st.html(f"""<script>setTimeout(() => [...document.querySelectorAll('[data-testid="stChatMessage"]:has([data-testid="stMarkdown"])')]
      .filter((m, i) => i % 2 === 0).pop()?.scrollIntoView({{behavior: 'smooth', block: 'start'}}), 60)</script>
      <i hidden>{len(etat.messages)}</i>""", unsafe_allow_javascript=True)


def page_discussion(df: pd.DataFrame, question: str | None) -> None:
    titre("Analyse IA", "Posez une question sur vos ventes, comme à un collègue. Vous pouvez changer de page pendant que l'IA cherche.")
    avatars = {"user": ":material/person:", "assistant": ":material/auto_awesome:"}
    if question and "question_en_cours" not in etat:
        etat.messages.append({"role": "user", "contenu": question})
        if permis("questions"):
            etat.question_en_cours = atelier().submit(travail_question, df, question)
        else:
            etat.messages.append({"role": "assistant", "contenu": {"type": "string", "code": None, "valeur":
                f"Vous avez posé vos {LIMITES['questions']} questions d'essai. L'IA gratuite est partagée entre tous les visiteurs : revenez plus tard."}})
    zone = st.empty()
    if etat.messages:
        zone.empty()
    else:
        montant, categorie = next(iter(colonnes_numeriques(df)), None), next(iter(trouver_categorie(df)), None)
        idees = ["Combien y a-t-il de lignes ?"]
        if montant:
            nom = joli(montant).lower()
            idees = [f"Quel est le {nom} de toutes les ventes ?"]
            if categorie:
                idees += [f"Quel {joli(categorie).lower()} a le plus grand {nom} ?", f"Donne le {nom} par {joli(categorie).lower()}"]
        with zone.container():
            for i, idee in enumerate(idees):
                st.button(idee, key=f"idee_{i}", on_click=lambda q: etat.update(question_choisie=q), args=(idee,))
            if montant and categorie:
                with st.container(key="carte_apercu"):
                    unite = ", en FCFA" if est_montant(montant) else ""
                    st.html(f'<p class="nom">En attendant votre question<small>{escape(joli(montant))} par '
                            f'{escape(joli(categorie).lower())}{unite}</small></p>'
                            + classement_html(df.groupby(categorie)[montant].sum().sort_values(ascending=False)))
    for message in etat.messages:
        with st.chat_message(message["role"], avatar=avatars[message["role"]]):
            if message["role"] == "user":
                st.markdown(message["contenu"])
            else:
                afficher_reponse(message["contenu"])
    if etat.get("messages_vus", 0) != len(etat.messages):
        montrer_question()
    etat.messages_vus = len(etat.messages)
    if "question_en_cours" in etat:
        with st.chat_message("assistant", avatar=avatars["assistant"]):
            with st.spinner("L'IA cherche la réponse…"):
                try:
                    reponse = etat.question_en_cours.result()
                except Exception as e:
                    reponse = {"type": "string", "valeur": f"⚠️ Erreur inattendue : {e}", "code": None}
            afficher_reponse(reponse)
        etat.messages.append({"role": "assistant", "contenu": reponse})
        etat.messages_vus = len(etat.messages)
        del etat["question_en_cours"]
        montrer_question()
    if etat.messages and st.button("Effacer la discussion", icon=":material/delete:"):
        etat.messages = []
        st.rerun()


# -------------------------------------------------------------
# Page 4 : Rapports (les trois agents)
# -------------------------------------------------------------
def badge(statut: str) -> str:
    """Badge coloré selon le statut donné par le vérificateur."""
    s = statut.upper()
    classe, texte = (("badge-juste", "Juste") if "JUSTE" in s else ("badge-corrige", "Corrigé") if "CORRIG" in s
                     else ("badge-autre", "Non vérifiable"))
    return f'<span class="badge {classe}">{texte}</span>'


def badge_global(kpis) -> str:
    if not kpis:
        return '<span class="badge badge-autre">Aucun KPI vérifié</span>'
    verifies = sum("JUSTE" in k.statut.upper() or "CORRIG" in k.statut.upper() for k in kpis)
    classe = "badge-juste" if verifies == len(kpis) else "badge-corrige"
    return f'<span class="badge {classe}">{verifies}/{len(kpis)} KPI vérifiés par l\'agent auditeur</span>'


def dessiner(graphique, df: pd.DataFrame):
    """Graphique du rapport : somme de axe_y par axe_x."""
    x, y = graphique.axe_x, graphique.axe_y
    if x not in df.columns or y not in df.columns or x == y or not pd.api.types.is_numeric_dtype(df[y]):
        return None
    unite = "FCFA" if est_montant(y) else ""
    date_col, dates = trouver_dates(df)
    # un anneau avec trop de parts devient illisible : au-delà de 7, on passe aux barres
    if (any(m in graphique.type.lower() for m in ("anneau", "donut", "camembert", "pie", "secteur"))
            and x != date_col and df[y].min() >= 0 and df[x].nunique() <= 7):
        parts = parts_de(df, x, y, df)
        return anneau(parts, court(sum(v for _, v, _ in parts)), unite or "au total")
    if x == date_col:       # une date se lit dans l'ordre du temps, par mois
        serie = df.groupby(dates.dt.to_period("M"))[y].sum()
        fig = habiller(courbe([f"{MOIS_COURTS[p.month - 1]} {p.year % 100}" for p in serie.index], serie.tolist(), unite),
                       230 if TELEPHONE else 290)
        fig.update_xaxes(nticks=5 if TELEPHONE else 12)
        return fig
    serie = df.groupby(x)[y].sum().sort_values(ascending=False).head(12)
    if serie.min() >= 0:       # barres couchées : les noms restent lisibles, même sur téléphone
        return classement_html(serie, 8)
    return habiller(barres([str(i) for i in serie.index], serie.tolist(), unite), 320)


def page_rapports(df: pd.DataFrame) -> None:
    titre("Rapports", "Trois agents IA étudient vos données, rédigent un rapport et comparent les chiffres aux "
                       "totaux calculés. Vous pouvez changer de page pendant l'analyse.")
    haut = st.container()
    graphiques_calcules(df)      # affichés avant : ils restent visibles pendant que les agents travaillent
    with haut:
        rapport_ia(df)


def graphiques_calcules(df: pd.DataFrame) -> None:
    """Graphiques faits par pandas, sans IA."""
    date_col, dates = trouver_dates(df)
    montant = next(iter(colonnes_numeriques(df)), None)
    if not date_col or not montant:
        return
    unite = "FCFA" if est_montant(montant) else ""
    resultat = finances(df, dates)
    zones = st.columns(2, gap="small") if resultat else [st.container()]
    if resultat:
        with zones[0], st.container(key="carte_finances", height="stretch"):
            st.html(f'<p class="nom">Vos finances, mois par mois<small>En FCFA</small></p>{resultat[1]}')
            st.plotly_chart(resultat[0], width="stretch", config=SANS_BARRE)
    with zones[-1], st.container(key="carte_chaleur", height="stretch"):
        st.html(f'<p class="nom">Quand vendez-vous le plus ?<small>{escape(joli(montant))} : plus c\'est foncé, plus c\'est élevé</small></p>')
        st.plotly_chart(chaleur(df, dates, montant, unite), width="stretch", config=SANS_BARRE)


def rapport_ia(df: pd.DataFrame) -> None:
    if "rapport_en_cours" not in etat:
        if st.button("Refaire l'analyse" if etat.get("plan") else "Lancer l'analyse complète", type="primary",
                     key="lancer", icon=":material/auto_awesome:"):
            if permis("rapports"):
                etat.rapport_en_cours = atelier().submit(travail_rapport, df)
            else:
                etat.erreur_rapport = (f"Vous avez lancé vos {LIMITES['rapports']} analyses d'essai. "
                                       "L'IA gratuite est partagée entre tous les visiteurs : revenez plus tard.")
            st.rerun()
    else:
        with st.container(key="carte_attente"), st.spinner("Les agents étudient vos données… Comptez environ une minute."):
            plan, erreur = etat.rapport_en_cours.result()
        del etat["rapport_en_cours"]
        if plan is not None:
            etat.plan, etat.plan_date = plan, datetime.now()
            etat.pop("erreur_rapport", None)
        else:
            etat.erreur_rapport = erreur
        st.rerun()
    if etat.get("erreur_rapport"):
        st.error(etat.pop("erreur_rapport"))
    plan = etat.get("plan")
    if plan is None:
        return
    quand = f" · {etat.plan_date:%d/%m/%Y à %H:%M}" if "plan_date" in etat else ""
    st.html(f'<div class="source">{escape(etat.nom_source)} · {nombre(len(df))} lignes{quand} &nbsp; {badge_global(plan.kpis)}</div>')
    if plan.kpis:
        st.html('<div class="indicateurs">' + "".join(
            f"<div><p>{escape(k.nom)}</p><strong>{escape(k.valeur)}</strong>{badge(k.statut)}</div>" for k in plan.kpis) + "</div>")
    if plan.rapport or plan.recommandations:
        gauche, droite = st.columns([3, 2], gap="small")
        with gauche, st.container(key="carte_rapport", height="stretch"):
            st.html('<div class="section">Ce que disent vos données</div>'
                    f'<p class="texte">{escape(plan.rapport).replace(chr(10), "<br>")}</p>')
        if plan.recommandations:
            with droite, st.container(key="carte_recos", height="stretch"):
                st.html('<div class="section">Recommandations</div><ol class="recos">'
                        + "".join(f"<li>{escape(r)}</li>" for r in plan.recommandations) + "</ol>")
    if plan.graphiques:
        colonnes = st.columns(2, gap="small") if len(plan.graphiques) > 1 else []
        for i, graphique in enumerate(plan.graphiques):
            seul = i == len(plan.graphiques) - 1 and i % 2 == 0       # le dernier prend toute la largeur
            if i and i % 2 == 0 and not seul:
                colonnes = st.columns(2, gap="small")
            with st.container() if seul else colonnes[i % 2], st.container(key=f"carte_graphique_{i}", height="content" if seul else "stretch"):
                st.html(f'<p class="nom">{escape(re.sub(r" *[(]top *[0-9]+[)]", "", graphique.titre, flags=re.I))}</p>')
                fig = dessiner(graphique, df)
                if fig is None:
                    st.caption("Graphique impossible : colonnes introuvables.")
                elif isinstance(fig, str):
                    st.html(fig)
                else:
                    st.plotly_chart(fig, width="stretch", config=SANS_BARRE, key=f"graphique_{i}")


# -------------------------------------------------------------
# Affichage de la page choisie
# -------------------------------------------------------------
barre_du_haut()
prechauffer()
question = None
if etat.page == "Analyse IA" and "df" in etat:      # zone fixée en bas par style.css
    with st.container(key="saisie"):
        question = st.chat_input("Ex. : quel est le produit le plus vendu ?") or etat.pop("question_choisie", None)
with st.container(key=f"page_{list(PAGES).index(etat.page)}"):
    if etat.page == "Mes données":
        page_donnees()
    elif "df" not in etat:
        # un vrai if : Streamlit affiche le résultat (« None ») d'une expression seule sur sa ligne
        if etat.page == "Accueil":
            page_bienvenue()
        else:
            page_sans_donnees()
    elif etat.page == "Analyse IA":
        page_discussion(etat.df, question)
    elif etat.page == "Rapports":
        page_rapports(etat.df)
    else:
        page_ensemble(etat.df)
