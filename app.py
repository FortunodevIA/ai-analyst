# =============================================================
#  AI Data Analyst – Interface principale (Streamlit + HTML/CSS)
#  1. L'utilisateur charge ses données (fichier ou base de données)
#  2. Il pose ses questions à PandasAI dans un chat
#  Lancement :  streamlit run app.py
# =============================================================

from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from donnees import charger_fichier, charger_table, lister_tables
from equipe import lancer_analyse
from model import configurer_modele, poser_question


# -------------------------------------------------------------
# 1. Configuration de la page (doit être le premier appel st.*)
# -------------------------------------------------------------
st.set_page_config(page_title="AI Data Analyst", page_icon="📊", layout="wide")

# Palette "licorne" (toutes les couleurs sont ici, contrastes vérifiés)
DEGRADE    = "linear-gradient(120deg, #4F46E5 0%, #7C3AED 40%, #C026D3 70%, #DB2777 100%)"
PRINCIPAL  = "#6D28D9"   # violet profond : titres de section
ENCRE      = "#0F172A"   # texte principal
SECONDAIRE = "#475569"   # texte secondaire
GRIS       = "#64748B"   # petites étiquettes
FOND       = "#FAF9FF"   # blanc légèrement lavande
BORDURE    = "#EDE9FE"   # bordures lavande très douces


# -------------------------------------------------------------
# 2. Le modèle : configuré une seule fois par session
# -------------------------------------------------------------
if "modele_pret" not in st.session_state:
    configurer_modele()
    st.session_state.modele_pret = True

if "messages" not in st.session_state:
    st.session_state.messages = []      # l'historique du chat


# -------------------------------------------------------------
# 3. Le style CSS : look "startup licorne"
#    Dégradé signature indigo → violet → magenta → rose (animé),
#    halos colorés, verre dépoli. Contrastes vérifiés (WCAG AA).
# -------------------------------------------------------------
st.markdown(f"""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    /* ---------- Base ---------- */
    html, body, .stApp, [class*="css"] {{ font-family: 'Plus Jakarta Sans', sans-serif; }}
    .stApp {{
        background:
            radial-gradient(600px 400px at 92% 4%,  rgba(219,39,119,0.14), transparent 60%),
            radial-gradient(700px 450px at 60% -8%, rgba(124,58,237,0.14), transparent 60%),
            radial-gradient(600px 400px at 0% 100%, rgba(245,158,11,0.10), transparent 60%),
            radial-gradient(700px 500px at 100% 100%, rgba(79,70,229,0.10), transparent 60%),
            {FOND};
        color: {ENCRE};
    }}
    .stApp p, .stApp li, .stApp label {{ font-size: 1rem; line-height: 1.65; }}
    #MainMenu, footer {{ visibility: hidden; }}
    header[data-testid="stHeader"] {{ background: transparent; }}
    .block-container {{ padding-top: 2.5rem; max-width: 1080px; }}

    /* Texte en dégradé (réutilisable) */
    .degrade-texte {{
        background: {DEGRADE}; -webkit-background-clip: text; background-clip: text;
        color: transparent;
    }}

    /* ---------- Barre latérale (verre dépoli) ---------- */
    section[data-testid="stSidebar"] {{
        background: rgba(255,255,255,0.72);
        backdrop-filter: blur(14px);
        border-right: 1px solid {BORDURE};
    }}
    section[data-testid="stSidebar"] h2 {{
        font-weight: 800; font-size: 1.45rem; letter-spacing: -0.02em;
        background: {DEGRADE}; -webkit-background-clip: text; background-clip: text; color: transparent;
    }}

    /* ---------- Bandeau : dégradé animé ---------- */
    @keyframes vague {{
        0%   {{ background-position: 0% 50%; }}
        50%  {{ background-position: 100% 50%; }}
        100% {{ background-position: 0% 50%; }}
    }}
    .hero {{
        position: relative; overflow: hidden;
        padding: 52px 52px 48px; border-radius: 28px; margin-bottom: 30px;
        background: linear-gradient(120deg, #4F46E5, #7C3AED, #C026D3, #DB2777, #7C3AED, #4F46E5);
        background-size: 300% 300%;
        animation: vague 14s ease infinite;
        box-shadow: 0 30px 60px -25px rgba(124,58,237,0.65), 0 18px 36px -18px rgba(219,39,119,0.45);
    }}
    .hero::before {{                       /* halo orange décoratif */
        content: ""; position: absolute; right: -60px; bottom: -120px;
        width: 340px; height: 340px; border-radius: 50%;
        background: radial-gradient(circle, rgba(251,191,36,0.45), transparent 65%);
    }}
    .hero::after {{                        /* reflet lumineux */
        content: ""; position: absolute; left: -80px; top: -120px;
        width: 360px; height: 360px; border-radius: 50%;
        background: radial-gradient(circle, rgba(255,255,255,0.22), transparent 65%);
    }}
    .hero > * {{ position: relative; z-index: 1; }}
    .hero .eyebrow {{
        display: inline-flex; align-items: center; gap: 8px;
        padding: 7px 16px; border-radius: 999px;
        background: rgba(255,255,255,0.18); border: 1px solid rgba(255,255,255,0.35);
        color: #FFFFFF; font-size: .75rem; font-weight: 700; letter-spacing: .14em; text-transform: uppercase;
    }}
    .hero h1 {{
        font-weight: 800; font-size: 3.2rem; line-height: 1.05; letter-spacing: -0.035em;
        margin: 20px 0 14px; color: #FFFFFF;
    }}
    .hero h1 em {{
        font-style: normal;
        background: linear-gradient(90deg, #FEF3C7, #FDE68A, #FBCFE8);
        -webkit-background-clip: text; background-clip: text; color: transparent;
    }}
    .hero p {{ color: #FFFFFF; opacity: .95; font-size: 1.1rem; margin: 0; max-width: 600px; }}

    /* ---------- Cartes d'information ---------- */
    .info-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 18px; }}
    .info-card {{
        position: relative; background: #FFFFFF;
        border: 1px solid {BORDURE}; border-radius: 20px; padding: 22px 24px;
        box-shadow: 0 10px 30px -18px rgba(79,70,229,0.35);
        transition: transform .25s ease, box-shadow .25s ease;
        overflow: hidden;
    }}
    .info-card::before {{                  /* fine bande dégradée en haut */
        content: ""; position: absolute; left: 0; right: 0; top: 0; height: 4px; background: {DEGRADE};
    }}
    .info-card:hover {{ transform: translateY(-4px);
        box-shadow: 0 22px 40px -18px rgba(192,38,211,0.45); }}
    .info-nom {{ color: {GRIS}; font-size: .78rem; font-weight: 700;
                 letter-spacing: .12em; text-transform: uppercase; }}
    .info-valeur {{
        font-weight: 800; font-size: 2.1rem; letter-spacing: -0.03em; margin-top: 6px;
        background: {DEGRADE}; -webkit-background-clip: text; background-clip: text; color: transparent;
        overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    }}

    /* ---------- Accueil ---------- */
    .accueil {{
        position: relative; background: #FFFFFF; border-radius: 28px;
        padding: 58px 40px; text-align: center;
        box-shadow: 0 20px 50px -25px rgba(124,58,237,0.35);
    }}
    .accueil::before {{                    /* contour dégradé */
        content: ""; position: absolute; inset: 0; border-radius: 28px; padding: 2px;
        background: {DEGRADE};
        -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
        -webkit-mask-composite: xor; mask-composite: exclude;
    }}
    .accueil h2 {{ font-weight: 800; font-size: 2.1rem; letter-spacing: -0.03em; color: {ENCRE}; margin-bottom: 10px; }}
    .accueil p {{ color: {SECONDAIRE}; font-size: 1.05rem; }}

    /* ---------- Titres de section ---------- */
    .section-titre {{
        display: flex; align-items: center; gap: 14px;
        font-size: .82rem; font-weight: 800; letter-spacing: .16em; text-transform: uppercase;
        color: {PRINCIPAL}; margin: 30px 0 14px;
    }}
    .section-titre::after {{ content: ""; flex: 1; height: 2px; border-radius: 2px;
        background: linear-gradient(90deg, rgba(124,58,237,0.45), rgba(219,39,119,0.0)); }}

    /* ---------- Chat ---------- */
    div[data-testid="stChatMessage"] {{
        background: #FFFFFF; border: 1px solid {BORDURE};
        border-radius: 20px; padding: 16px 20px; margin-bottom: 12px;
        box-shadow: 0 8px 24px -16px rgba(79,70,229,0.30);
    }}
    div[data-testid="stChatMessage"] p {{ color: {ENCRE}; }}
    div[data-testid="stChatMessageAvatarCustom"] {{ background: {DEGRADE} !important; border: none; }}
    div[data-testid="stChatMessageAvatarCustom"] [data-testid="stIconMaterial"] {{ color: #FFFFFF; }}
    div[data-testid="stChatInput"] > div {{
        border: 2px solid transparent !important; border-radius: 18px !important;
        background: linear-gradient(#FFFFFF, #FFFFFF) padding-box, {DEGRADE} border-box !important;
        box-shadow: 0 12px 30px -18px rgba(124,58,237,0.55);
    }}

    /* ---------- Boutons ---------- */
    .stButton > button {{
        background: {DEGRADE}; color: #FFFFFF; border: none;
        border-radius: 14px; font-weight: 700; padding: .6rem 1rem;
        box-shadow: 0 10px 22px -12px rgba(192,38,211,0.7);
        transition: transform .15s ease, box-shadow .2s ease, filter .2s ease;
    }}
    .stButton > button:hover {{ color: #FFFFFF; filter: brightness(1.08);
        transform: translateY(-1px); box-shadow: 0 14px 28px -12px rgba(192,38,211,0.8); }}
    .stButton > button:active {{ transform: scale(.98); }}

    /* ---------- Expander ---------- */
    div[data-testid="stExpander"] {{
        background: #FFFFFF; border: 1px solid {BORDURE}; border-radius: 16px;
    }}
    /* ---------- Onglets ---------- */
    div[data-baseweb="tab-list"] {{ gap: 8px; border-bottom: 1px solid {BORDURE}; }}
    button[data-baseweb="tab"] {{ font-weight: 700; font-size: 1rem; padding: 10px 18px; }}
    button[data-baseweb="tab"][aria-selected="true"] {{ color: {PRINCIPAL}; }}
    div[data-baseweb="tab-highlight"] {{ background: {DEGRADE}; height: 3px; }}

    /* ---------- Analyse : statut des KPI ---------- */
    .badge {{ display: inline-block; margin-top: 10px; padding: 4px 12px; border-radius: 999px;
              font-size: .75rem; font-weight: 700; letter-spacing: .04em; }}
    .badge-juste   {{ background: #DCFCE7; color: #166534; }}
    .badge-corrige {{ background: #FEF3C7; color: #92400E; }}
    .badge-autre   {{ background: #F1F5F9; color: #334155; }}
    .kpi-valeur {{ font-weight: 800; font-size: 1.7rem; letter-spacing: -0.02em; margin-top: 6px;
        color: {ENCRE}; line-height: 1.2; }}

    /* ---------- Recommandations ---------- */
    .reco {{ display: flex; gap: 16px; align-items: flex-start;
        background: #FFFFFF; border: 1px solid {BORDURE}; border-radius: 18px;
        padding: 18px 22px; margin-bottom: 12px;
        box-shadow: 0 8px 24px -16px rgba(79,70,229,0.30); }}
    .reco-num {{ flex: 0 0 36px; height: 36px; border-radius: 12px; background: {DEGRADE};
        color: #FFFFFF; font-weight: 800; display: flex; align-items: center; justify-content: center; }}
    .reco-texte {{ color: {ENCRE}; font-size: 1rem; line-height: 1.6; padding-top: 5px; }}

    /* ---------- En-tête du rapport ---------- */
    .rapport-entete {{ display: flex; justify-content: space-between; align-items: center; gap: 20px;
        background: #FFFFFF; border: 1px solid {BORDURE}; border-radius: 20px;
        padding: 22px 28px; margin: 18px 0 6px;
        box-shadow: 0 8px 24px -16px rgba(79,70,229,0.30); }}
    .rapport-titre {{ font-weight: 800; font-size: 1.5rem; letter-spacing: -0.02em; color: {ENCRE}; }}
    .rapport-meta {{ color: {SECONDAIRE}; font-size: .92rem; margin-top: 4px; line-height: 1.6; }}
    .rapport-meta .badge {{ margin-top: 6px; }}

    /* Cartes des graphiques */
    div[data-testid="stVerticalBlockBorderWrapper"] {{
        background: #FFFFFF; border: 1px solid {BORDURE} !important; border-radius: 20px !important;
        box-shadow: 0 8px 24px -16px rgba(79,70,229,0.30);
    }}

    /* ---------- Rapport ---------- */
    .rapport {{ position: relative; background: #FFFFFF; border-radius: 20px; padding: 26px 30px;
        border: 1px solid {BORDURE}; color: {ENCRE}; font-size: 1.05rem; line-height: 1.75;
        box-shadow: 0 8px 24px -16px rgba(79,70,229,0.30); }}
    .rapport::before {{ content: ""; position: absolute; left: 0; top: 18px; bottom: 18px;
        width: 4px; border-radius: 4px; background: {DEGRADE}; }}
</style>
""", unsafe_allow_html=True)


# -------------------------------------------------------------
# 4. Barre latérale : choix de la source de données
# -------------------------------------------------------------
with st.sidebar:
    st.markdown("## Mes données")
    source = st.radio("Source", ["Fichier (CSV / Excel)", "Base de données"])

    if source == "Fichier (CSV / Excel)":
        fichier = st.file_uploader("Dépose ton fichier", type=["csv", "xlsx", "xls"])
        if fichier is not None and st.session_state.get("nom_source") != fichier.name:
            try:
                st.session_state.df = charger_fichier(fichier)
                st.session_state.nom_source = fichier.name
                st.session_state.messages = []      # nouvelles données → nouveau chat
                st.session_state.pop("plan", None)  # et nouvelle analyse
            except Exception as e:
                st.error(f"Impossible de lire le fichier : {e}")

    else:
        url = st.text_input("Adresse de la base", placeholder="sqlite:///C:/chemin/ma_base.db")
        if url:
            try:
                tables = lister_tables(url)
                table = st.selectbox("Table", tables)
                if st.button("Charger la table", width="stretch"):
                    st.session_state.df = charger_table(url, table)
                    st.session_state.nom_source = table
                    st.session_state.messages = []
                    st.session_state.pop("plan", None)
            except Exception as e:
                st.error(f"Connexion impossible : {e}")

    if "df" in st.session_state:
        st.caption(f"● {st.session_state.nom_source} chargé")
        if st.button("Effacer la conversation", width="stretch"):
            st.session_state.messages = []
            st.rerun()


# -------------------------------------------------------------
# 5. Bandeau du haut
# -------------------------------------------------------------
st.markdown("""
<div class="hero">
    <div class="eyebrow">✦ AI Data Analyst · Multi-agents</div>
    <h1>Parle à tes <em>données</em>.</h1>
    <p>Charge un fichier ou une base, pose tes questions en langage naturel
    et laisse l'IA faire l'analyse.</p>
</div>
""", unsafe_allow_html=True)


# -------------------------------------------------------------
# 6. Écran d'accueil tant qu'aucune donnée n'est chargée
# -------------------------------------------------------------
if "df" not in st.session_state:
    st.markdown("""
    <div class="accueil">
        <h2>Bienvenue.</h2>
        <p>Commence par charger un fichier CSV / Excel ou une table de ta base de données
        dans la barre latérale à gauche.</p>
    </div>
    """, unsafe_allow_html=True)
    st.stop()

df = st.session_state.df


# -------------------------------------------------------------
# 7. Résumé et aperçu des données
# -------------------------------------------------------------
st.markdown(f"""
<div class="info-grid">
    <div class="info-card"><div class="info-nom">Source</div>
        <div class="info-valeur">{st.session_state.nom_source}</div></div>
    <div class="info-card"><div class="info-nom">Lignes</div>
        <div class="info-valeur">{df.shape[0]:,}</div></div>
    <div class="info-card"><div class="info-nom">Colonnes</div>
        <div class="info-valeur">{df.shape[1]}</div></div>
</div>
""".replace(",", " "), unsafe_allow_html=True)

with st.expander("Aperçu des données"):
    st.dataframe(df.head(20), width="stretch")


# -------------------------------------------------------------
# 8. Deux onglets : la discussion et l'analyse complète
# -------------------------------------------------------------
onglet_chat, onglet_analyse = st.tabs(["💬  Discussion", "📊  Analyse & dashboard"])

def afficher_reponse(reponse: dict) -> None:
    """Affiche la réponse de PandasAI selon son type."""
    type_reponse = reponse.get("type")
    valeur = reponse.get("valeur")

    if type_reponse == "dataframe" or isinstance(valeur, pd.DataFrame):
        st.dataframe(valeur, width="stretch")
    elif type_reponse == "chart":
        st.image(valeur)
    else:
        st.markdown(str(valeur))

    if reponse.get("code"):
        with st.expander("Voir le code généré"):
            st.code(reponse["code"], language="python")



with onglet_chat:
    # Réaffiche tout l'historique à chaque rechargement de la page
    AVATARS = {"user": ":material/person:", "assistant": ":material/auto_awesome:"}

    for message in st.session_state.messages:
        with st.chat_message(message["role"], avatar=AVATARS[message["role"]]):
            if message["role"] == "user":
                st.markdown(message["contenu"])
            else:
                afficher_reponse(message["contenu"])

    # Nouvelle question
    question = st.chat_input("Ex : Quel est le produit le plus vendu ?")
    if question:
        st.session_state.messages.append({"role": "user", "contenu": question})
        with st.chat_message("user", avatar=AVATARS["user"]):
            st.markdown(question)

        with st.chat_message("assistant", avatar=AVATARS["assistant"]):
            with st.spinner("L'IA analyse tes données..."):
                try:
                    reponse = poser_question(df, question)
                except Exception as e:
                    reponse = {"type": "string", "valeur": f"⚠️ Erreur : {e}", "code": None}
            afficher_reponse(reponse)

        st.session_state.messages.append({"role": "assistant", "contenu": reponse})        


# -------------------------------------------------------------
# 9. Onglet analyse : agents → KPI, graphiques, rapport, recommandations
# -------------------------------------------------------------
PALETTE = ["#4F46E5", "#7C3AED", "#C026D3", "#DB2777", "#6366F1", "#A855F7"]


def badge(statut: str) -> str:
    """Badge coloré selon le statut donné par le vérificateur."""
    s = statut.upper()
    classe = "badge-juste" if "JUSTE" in s else "badge-corrige" if "CORRIG" in s else "badge-autre"
    return f'<span class="badge {classe}">{statut}</span>'


def dessiner(graphique, df: pd.DataFrame):
    """Graphique interactif Plotly (somme de axe_y par axe_x), style dashboard pro."""
    x, y = graphique.axe_x, graphique.axe_y
    if x not in df.columns or y not in df.columns or not pd.api.types.is_numeric_dtype(df[y]):
        return None
    donnees = df.groupby(x, as_index=False)[y].sum().sort_values(y, ascending=False).head(15)
    total = donnees[y].sum()
    donnees["part"] = (donnees[y] / total * 100).round(1) if total else 0

    if "ligne" in graphique.type.lower() or "line" in graphique.type.lower():
        fig = px.line(donnees, x=x, y=y, markers=True, custom_data=["part"])
        fig.update_traces(line=dict(width=3, color=PALETTE[1]), marker=dict(size=9))
    else:
        fig = px.bar(donnees, x=x, y=y, color=x, color_discrete_sequence=PALETTE,
                     text_auto=",.0f", custom_data=["part"])
        fig.update_traces(textposition="outside", cliponaxis=False,
                          marker_line_width=0, width=0.6)

    fig.update_traces(hovertemplate=f"<b>%{{x}}</b><br>{y} : %{{y:,.0f}}<br>Part : %{{customdata[0]}} %<extra></extra>")
    fig.update_layout(
        title=dict(text=f"<b>{graphique.titre}</b>", x=0, font=dict(size=16, color=ENCRE)),
        template="plotly_white", showlegend=False, height=380,
        margin=dict(l=10, r=10, t=60, b=10),
        font=dict(family="Plus Jakarta Sans, sans-serif", size=13, color=SECONDAIRE),
        xaxis=dict(title=None, showgrid=False),
        yaxis=dict(title=y, gridcolor="#EEF0F6", zeroline=False, tickformat=",.0f"),
        separators=", ",
        hoverlabel=dict(bgcolor="#FFFFFF", font_size=13, bordercolor=BORDURE),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


with onglet_analyse:
    st.markdown(
        '<p style="color:#475569">Trois agents IA explorent tes données, construisent le dashboard '
        "et vérifient chaque chiffre avant de te le présenter.</p>",
        unsafe_allow_html=True,
    )

    if st.button("✦  Lancer l'analyse complète", width="stretch"):
        with st.spinner("Les agents analysent tes données… (quelques minutes)"):
            try:
                st.session_state.plan = lancer_analyse(df)
            except Exception as e:
                st.error(f"L'analyse a échoué : {e}")

    plan = st.session_state.get("plan")
    if plan is not None:
        # --- En-tête du rapport ---
        st.markdown(f"""
        <div class="rapport-entete">
            <div>
                <div class="rapport-titre">Rapport d'analyse</div>
                <div class="rapport-meta">Source : <b>{st.session_state.nom_source}</b> ·
                    {df.shape[0]:,} lignes · {df.shape[1]} colonnes</div>
            </div>
            <div class="rapport-meta" style="text-align:right">
                Généré le {datetime.now():%d/%m/%Y à %H:%M}<br>
                <span class="badge badge-juste">✓ Vérifié par l'agent auditeur</span>
            </div>
        </div>
        """.replace(",", " ").replace("Source : ", "Source : "), unsafe_allow_html=True)

        # --- KPI ---
        st.markdown('<div class="section-titre">Indicateurs clés</div>', unsafe_allow_html=True)
        cartes = "".join(
            f'<div class="info-card"><div class="info-nom">{k.nom}</div>'
            f'<div class="kpi-valeur">{k.valeur}</div>{badge(k.statut)}</div>'
            for k in plan.kpis
        )
        st.markdown(
            f'<div class="info-grid" style="grid-template-columns:repeat(auto-fit,minmax(200px,1fr))">{cartes}</div>',
            unsafe_allow_html=True,
        )

        # --- Graphiques ---
        st.markdown('<div class="section-titre">Analyses</div>', unsafe_allow_html=True)
        colonnes_graph = st.columns(2, gap="medium")
        for i, graphique in enumerate(plan.graphiques):
            with colonnes_graph[i % 2]:
                with st.container(border=True):
                    fig = dessiner(graphique, df)
                    if fig is None:
                        st.caption(f"Graphique « {graphique.titre} » impossible : colonnes introuvables.")
                    else:
                        st.plotly_chart(fig, width="stretch", config={"displaylogo": False})

        # --- Rapport (2/3) + recommandations (1/3) ---
        gauche, droite = st.columns([3, 2], gap="large")
        with gauche:
            st.markdown('<div class="section-titre">Ce que disent tes données</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="rapport">{plan.rapport.replace(chr(10), "<br>")}</div>',
                        unsafe_allow_html=True)
        with droite:
            if plan.recommandations:
                st.markdown('<div class="section-titre">Recommandations</div>', unsafe_allow_html=True)
                st.markdown(
                    "".join(
                        f'<div class="reco"><div class="reco-num">{n}</div><div class="reco-texte">{r}</div></div>'
                        for n, r in enumerate(plan.recommandations, start=1)
                    ),
                    unsafe_allow_html=True,
                )