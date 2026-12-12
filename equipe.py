

import json
import os

import pandas as pd
import pandasai as pai
from crewai import LLM, Agent, Crew, Process, Task
from crewai.tools import tool
from litellm import completion

from model import CLE_API, MODELE
from schema import PlanDashboard


def _creer_outils(df: pd.DataFrame) -> list:
    """Crée les 3 outils AUTOUR du df de l'utilisateur."""
    sdf = pai.DataFrame(df)

    @tool("decrire_donnees")
    def decrire_donnees(question: str) -> str:
        """Donne la structure du dataset : dimensions, colonnes, types, valeurs
        manquantes, doublons et statistiques. À utiliser avant toute analyse.
        Le paramètre question peut simplement valoir 'structure'."""
        return "\n".join([
            f"Dimensions : {df.shape[0]} lignes, {df.shape[1]} colonnes",
            f"Colonnes et types : {df.dtypes.astype(str).to_dict()}",
            f"Valeurs manquantes : {df.isna().sum().to_dict()}",
            f"Doublons : {int(df.duplicated().sum())}",
            f"Statistiques :\n{df.describe(include='all').to_string()}",
        ])

    @tool("analyse_donnees")
    def analyse_donnees(question: str) -> str:
        """Pose une question en langage naturel sur le dataset et renvoie la
        réponse calculée par PandasAI. Si la réponse commence par ECHEC,
        reformule la question plus simplement (une seule opération)."""
        os.makedirs("exports/charts/exports/charts", exist_ok=True)
        try:
            return str(sdf.chat(question))
        except Exception as e:
            return f"ECHEC : {type(e).__name__}: {e}"

    @tool("verifier_kpis")
    def verifier_kpis(question: str) -> str:
        """Recalcule avec pandas, sans LLM, les chiffres de référence du dataset :
        total et moyenne de chaque colonne numérique, et total par catégorie
        pour chaque colonne texte. Le paramètre question peut valoir 'kpis'."""
        numeriques = df.select_dtypes("number").columns
        categories = [c for c in df.select_dtypes(exclude="number").columns if df[c].nunique() <= 30]
        controle = {"nombre_lignes": int(len(df))}
        for col in numeriques:
            controle[f"total_{col}"] = round(float(df[col].sum()), 2)
            controle[f"moyenne_{col}"] = round(float(df[col].mean()), 2)
            for cat in categories:
                totaux = df.groupby(cat)[col].sum().sort_values(ascending=False)
                controle[f"{col}_par_{cat}"] = {str(k): round(float(v), 2) for k, v in totaux.items()}
        return json.dumps(controle, ensure_ascii=False)

    return [decrire_donnees, analyse_donnees, verifier_kpis]


def _texte_vers_plan(texte: str, colonnes: list[str]) -> PlanDashboard:
    """Appel séparé, SANS outil : transforme le texte final en JSON validé par Pydantic."""
    schema = json.dumps(PlanDashboard.model_json_schema(), ensure_ascii=False)
    consigne = (
        "Tu convertis un plan de dashboard en JSON. Réponds uniquement avec un objet JSON "
        f"qui respecte ce schéma : {schema}. "
        f"Pour axe_x et axe_y, utilise uniquement ces noms de colonnes exacts : {colonnes}."
    )
    reponse = completion(
        model=MODELE,
        api_key=CLE_API,
        messages=[{"role": "system", "content": consigne}, {"role": "user", "content": texte}],
    )
    contenu = reponse.choices[0].message.content
    # Garde seulement ce qui est entre la première { et la dernière }
    contenu = contenu[contenu.find("{"): contenu.rfind("}") + 1]
    return PlanDashboard.model_validate_json(contenu)


def lancer_analyse(df: pd.DataFrame) -> PlanDashboard:
    """Lance les 3 agents sur df et renvoie le plan du dashboard validé."""
    decrire_donnees, analyse_donnees, verifier_kpis = _creer_outils(df)
    llm = LLM(model=MODELE, api_key=CLE_API)
    explorateur = Agent(
        role="Expert en exploration et qualité des données",
        goal="Comprendre le dataset et préparer l'analyse métier.",
        backstory="Tu fais du data profiling. Tu utilises decrire_donnees avant toute conclusion "
                  "et tu n'inventes jamais de chiffres.",
        tools=[decrire_donnees], llm=llm, max_iter=5, verbose=True,
    )
    analyste = Agent(
        role="Senior Data Analyst et expert en data visualisation",
        goal="Choisir les KPI, les graphiques et les recommandations les plus utiles au métier.",
        backstory="Tu as 10 ans d'expérience en BI. Tu calcules avec analyse_donnees et tu "
                  "n'inventes aucun chiffre. Si l'outil renvoie ECHEC, tu reformules plus simplement.",
        tools=[analyse_donnees], llm=llm, max_iter=10, verbose=True,
    )
    verificateur = Agent(
        role="Auditeur qualité des analyses",
        goal="Garantir l'exactitude de chaque chiffre du dashboard.",
        backstory="Tu ne fais confiance à aucun chiffre sans le recalculer avec verifier_kpis. "
                  "Tu corriges les erreurs et signales ce qui n'est pas vérifiable.",
        tools=[verifier_kpis], llm=llm, max_iter=6, verbose=True,
    )

    colonnes = list(df.columns)
    # Ce que la fonction dessiner() de app.py sait afficher : 1 colonne texte en X, 1 colonne numérique en Y
    REGLE_GRAPHIQUES = (
        "Pour chaque graphique, axe_x est UNE colonne texte et axe_y est UNE colonne numérique, "
        f"choisies exactement parmi {colonnes}. "
        "N'additionne pas et ne combine pas plusieurs colonnes dans un même graphique."
    )
    t_exploration = Task(
        description="Utilise decrire_donnees. Décris chaque colonne, la qualité des données "
                    "et propose 3 questions métier utiles.",
        expected_output="Description des colonnes, diagnostic qualité et 3 questions métier.",
        agent=explorateur,
    )
    t_dashboard = Task(
        description="Conçois un dashboard : 3 à 4 KPI calculés avec analyse_donnees, "
                    "2 graphiques (type barres ou ligne). "
                    f"{REGLE_GRAPHIQUES} "
                    "Ajoute une couleur principale HEX, la disposition, un rapport métier de 5 lignes "
                    "et 3 à 5 recommandations concrètes fondées sur les chiffres.",
        expected_output="KPI avec valeurs, 2 graphiques, couleur HEX, disposition, rapport, recommandations.",
        agent=analyste,
        context=[t_exploration],
    )
    t_verification = Task(
        description="Recalcule les KPI avec verifier_kpis et compare avec l'analyste. "
                    "Corrige les valeurs fausses. "
                    f"Vérifie aussi les graphiques : {REGLE_GRAPHIQUES} "
                    "Produis le plan final complet.",
        expected_output="Tableau des KPI (nom, valeur, statut JUSTE / CORRIGE / NON_VERIFIABLE), "
                        "puis les graphiques, la couleur, la disposition, le rapport et les recommandations.",
        agent=verificateur,
        context=[t_dashboard],
    )

    equipe = Crew(
        agents=[explorateur, analyste, verificateur],
        tasks=[t_exploration, t_dashboard, t_verification],
        process=Process.sequential,
        verbose=True,
    )
    resultat = equipe.kickoff()      # dans un fichier .py : kickoff() normal, sans await
    return _texte_vers_plan(resultat.raw, colonnes)