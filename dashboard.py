# =============================================================
#  AI Data Analyst – Dashboard (frontend Streamlit + HTML/CSS)
#  Lit plan.json (produit par l'équipe d'agents CrewAI),
#  le valide avec Pydantic puis affiche KPI, graphiques et rapport.
#  Lancement :  streamlit run dashboard.py
# =============================================================

import re

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
import streamlit as st

from schema import PlanDashboard


# -------------------------------------------------------------
# 1. Configuration de la page (doit être le premier appel st.*)
# -------------------------------------------------------------
st.set_page_config(page_title="AI Data Analyst", page_icon="📊", layout="wide")


# -------------------------------------------------------------
# 2. Les données (les mêmes que dans le notebook)
# -------------------------------------------------------------
df = pd.DataFrame({
    "ville": ["Dakar", "Abidjan", "Lomé", "Dakar", "Abidjan", "Lomé"],
    "produit": ["Riz", "Riz", "Huile", "Huile", "Sucre", "Riz"],
    "ventes": [100, 200, 150, 80, 120, 90],
})


# -------------------------------------------------------------
# 3. Lecture et validation du plan des agents
# -------------------------------------------------------------
with open("plan.json", encoding="utf-8") as f:
    plan = PlanDashboard.model_validate_json(f.read())

# Couleur choisie par l'agent (si ce n'est pas un code HEX valide, on garde un bleu)
couleur = plan.couleur_principale.strip()
if not re.fullmatch(r"#[0-9A-Fa-f]{6}", couleur):
    couleur = "#1F4E79"


# -------------------------------------------------------------
# 4. Le style CSS (toute l'apparence moderne est ici)
# -------------------------------------------------------------
st.markdown(f"""
<style>
    /* Police et fond général */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&display=swap');
    html, body, [class*="css"] {{ font-family: 'Inter', sans-serif; }}
    .stApp {{ background: #F4F6FA; }}

    /* Cache le menu et le pied de page Streamlit */
    #MainMenu, footer, header {{ visibility: hidden; }}
    .block-container {{ padding-top: 2rem; max-width: 1200px; }}

    /* Bandeau du haut */
    .hero {{
        background: linear-gradient(135deg, {couleur} 0%, #0B1F33 100%);
        color: white;
        padding: 28px 32px;
        border-radius: 18px;
        margin-bottom: 24px;
        box-shadow: 0 10px 30px rgba(0,0,0,0.12);
    }}
    .hero h1 {{ margin: 0; font-size: 2rem; font-weight: 800; color: white; }}
    .hero p  {{ margin: 6px 0 0; opacity: 0.85; }}

    /* Cartes KPI */
    .kpi-grid {{
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
        gap: 16px;
        margin-bottom: 24px;
    }}
    .kpi-card {{
        background: white;
        border-radius: 16px;
        padding: 20px;
        border-left: 6px solid {couleur};
        box-shadow: 0 4px 14px rgba(0,0,0,0.06);
        transition: transform .15s ease;
    }}
    .kpi-card:hover {{ transform: translateY(-3px); }}
    .kpi-nom    {{ color: #6B7280; font-size: .85rem; font-weight: 600; text-transform: uppercase; }}
    .kpi-valeur {{ color: #111827; font-size: 1.6rem; font-weight: 800; margin: 8px 0; }}

    /* Badges de statut */
    .badge {{ display: inline-block; padding: 3px 10px; border-radius: 999px;
              font-size: .75rem; font-weight: 600; }}
    .badge-juste  {{ background: #DCFCE7; color: #166534; }}
    .badge-corrige {{ background: #FEF3C7; color: #92400E; }}
    .badge-autre  {{ background: #E5E7EB; color: #374151; }}

    /* Titres de section */
    .section-titre {{ font-size: 1.15rem; font-weight: 800; color: #111827;
                      margin: 8px 0 12px; }}

    /* Carte du rapport */
    .rapport {{
        background: white;
        border-radius: 16px;
        padding: 24px;
        box-shadow: 0 4px 14px rgba(0,0,0,0.06);
        line-height: 1.7;
        color: #1F2937;
    }}
</style>
""", unsafe_allow_html=True)


# -------------------------------------------------------------
# 5. Bandeau du haut (HTML)
# -------------------------------------------------------------
st.markdown("""
<div class="hero">
    <h1>📊 AI Data Analyst</h1>
    <p>Dashboard conçu et vérifié par une équipe d'agents IA (CrewAI)</p>
</div>
""", unsafe_allow_html=True)


# -------------------------------------------------------------
# 6. Les KPI (cartes HTML)
# -------------------------------------------------------------
def badge(statut: str) -> str:
    """Choisit la couleur du badge selon le statut donné par le vérificateur."""
    s = statut.upper()
    if "JUSTE" in s:
        classe = "badge-juste"
    elif "CORRIG" in s:
        classe = "badge-corrige"
    else:
        classe = "badge-autre"
    return f'<span class="badge {classe}">{statut}</span>'


cartes = "".join(
    f"""
    <div class="kpi-card">
        <div class="kpi-nom">{kpi.nom}</div>
        <div class="kpi-valeur">{kpi.valeur}</div>
        {badge(kpi.statut)}
    </div>
    """
    for kpi in plan.kpis
)
st.markdown(f'<div class="kpi-grid">{cartes}</div>', unsafe_allow_html=True)


# -------------------------------------------------------------
# 7. Les graphiques (Seaborn)
# -------------------------------------------------------------
def trouver_colonne(texte: str, defaut: str) -> str:
    """L'agent écrit les axes en français ('Ville', 'Somme des ventes'...).
    On cherche quelle colonne du DataFrame est citée dans ce texte."""
    for col in df.columns:
        if col.lower() in texte.lower():
            return col
    return defaut


def dessiner(graphique) -> plt.Figure:
    """Dessine un graphique du plan avec Seaborn."""
    x = trouver_colonne(graphique.axe_x, "ville")
    if x == "ventes":           # l'axe X doit être une catégorie
        x = "ville"
    donnees = df.groupby(x, as_index=False)["ventes"].sum().sort_values("ventes", ascending=False)

    fig, ax = plt.subplots(figsize=(6, 4))
    if "ligne" in graphique.type.lower() or "line" in graphique.type.lower():
        sns.lineplot(data=donnees, x=x, y="ventes", marker="o", color=couleur, linewidth=3, ax=ax)
    else:
        sns.barplot(data=donnees, x=x, y="ventes", color=couleur, ax=ax)
        ax.bar_label(ax.containers[0], padding=3, fontweight="bold")

    ax.set_title(graphique.titre, fontsize=13, fontweight="bold", loc="left")
    ax.set_xlabel(graphique.axe_x)
    ax.set_ylabel(graphique.axe_y)
    sns.despine(ax=ax)
    fig.tight_layout()
    return fig


st.markdown('<div class="section-titre">Analyses</div>', unsafe_allow_html=True)

colonnes = st.columns(2)
for i, graphique in enumerate(plan.graphiques):
    with colonnes[i % 2]:
        with st.container(border=True):
            st.pyplot(dessiner(graphique))


# -------------------------------------------------------------
# 8. Le rapport (HTML)
# -------------------------------------------------------------
st.markdown('<div class="section-titre">Rapport de l\'analyste</div>', unsafe_allow_html=True)
rapport_html = plan.rapport.replace("\n", "<br>")
st.markdown(f'<div class="rapport">{rapport_html}</div>', unsafe_allow_html=True)