import json

import pandas as pd
from crewai import Agent, BaseLLM, Crew, Process, Task

from donnees import colonnes_finances, colonnes_numeriques, est_identifiant, trouver_categorie, trouver_dates
from model import demander_ia
from schema import PlanDashboard


class IAEquipe(BaseLLM):
    """Fait passer les agents par demander_ia() : Groq d'abord, OpenRouter en secours."""

    def call(self, messages, *args, **kwargs) -> str:
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        return demander_ia([{"role": m["role"], "content": m["content"]} for m in messages])


def _decrire(df: pd.DataFrame) -> str:
    """Structure et qualité des données, calculées par pandas."""
    return "\n".join([
        f"Dimensions : {df.shape[0]} lignes, {df.shape[1]} colonnes",
        f"Colonnes et types : {df.dtypes.astype(str).to_dict()}",
        f"Valeurs manquantes : {df.isna().sum().to_dict()}",
        f"Doublons : {int(df.duplicated().sum())}",
    ])


def _chiffres_de_reference(df: pd.DataFrame) -> str:
    """Totaux, moyennes, répartitions et évolution par mois, calculés par pandas (sans IA).
    Volontairement court : les versions gratuites limitent le texte envoyé par minute."""
    date_col, dates = trouver_dates(df)
    numeriques = [c for c in colonnes_numeriques(df) if not est_identifiant(c)][:4]
    categories = [c for c in trouver_categorie(df, date_col) if not est_identifiant(c)][:4]
    chiffres = {"nombre_lignes": int(len(df))}

    def court(serie) -> dict:
        return {str(k)[:60]: round(float(v), 2) for k, v in serie.items()}

    for cat in categories:
        effectifs = df[cat].value_counts()
        chiffres[f"nombre_lignes_par_{cat} ({min(8, len(effectifs))} premiers sur {len(effectifs)})"] = court(effectifs.head(8))
    for col in numeriques:
        chiffres[f"total_{col}"] = round(float(df[col].sum()), 2)
        chiffres[f"moyenne_{col}"] = round(float(df[col].mean()), 2)
        for cat in categories:
            totaux = df.groupby(cat)[col].sum().sort_values(ascending=False)
            chiffres[f"{col}_par_{cat} ({min(8, len(totaux))} premiers sur {len(totaux)})"] = court(totaux.head(8))
        if dates is not None:
            chiffres[f"{col}_par_mois"] = court(df[col].groupby(dates.dt.to_period("M")).sum().tail(12))
    ventes, cout, gain = colonnes_finances(df)
    if ventes and (gain or cout):       # sans ces taux, l'IA confond « petit montant » et « peu rentable »
        benefice = df[gain] if gain else df[ventes] - df[cout]
        if df[ventes].sum() > 0:
            chiffres["taux_de_marge_global_%"] = round(float(benefice.sum() / df[ventes].sum() * 100), 1)
        for cat in categories:
            tetes = df.groupby(cat)[ventes].sum().sort_values(ascending=False).head(8)
            taux = (benefice.groupby(df[cat]).sum()[tetes.index] / tetes[tetes > 0] * 100).dropna().sort_values(ascending=False)
            chiffres[f"taux_de_marge_%_par_{cat} (du plus rentable au moins rentable, parmi les {len(taux)} plus gros montants)"] = {
                str(k)[:60]: round(float(v), 1) for k, v in taux.items()}
    return json.dumps(chiffres, ensure_ascii=False)


def _lire_plan(contenu: str) -> PlanDashboard:
    """Lit le JSON situé entre la première { et la dernière } et le valide."""
    return PlanDashboard.model_validate_json(contenu[contenu.find("{"): contenu.rfind("}") + 1])


def _texte_vers_plan(texte: str, colonnes: list[str]) -> PlanDashboard:
    """Appel séparé, SANS outil : transforme le texte final en JSON validé par Pydantic."""
    schema = json.dumps(PlanDashboard.model_json_schema(), ensure_ascii=False)
    consigne = (
        "Tu convertis un plan de dashboard en JSON. Réponds uniquement avec un objet JSON "
        f"qui respecte ce schéma : {schema}. "
        f"Pour axe_x et axe_y, utilise uniquement ces noms de colonnes exacts : {colonnes}."
    )
    contenu = demander_ia([{"role": "system", "content": consigne}, {"role": "user", "content": texte}])
    return _lire_plan(contenu)


def lancer_analyse(df: pd.DataFrame) -> PlanDashboard:
    """Lance les 3 agents sur df et renvoie le plan du dashboard validé.

    pandas calcule tous les chiffres AVANT, et les agents les reçoivent directement :
    chaque agent ne fait qu'un appel à l'IA, au lieu d'une série de questions."""
    chiffres = _chiffres_de_reference(df)
    colonnes = list(df.columns)
    llm = IAEquipe(model="groq-puis-openrouter")
    explorateur = Agent(
        role="Expert en exploration et qualité des données",
        goal="Comprendre le dataset et préparer l'analyse métier.",
        backstory="Tu fais du data profiling. Tu vas à l'essentiel et n'inventes jamais de chiffres.",
        llm=llm, max_iter=2,
    )
    analyste = Agent(
        role="Senior Data Analyst et expert en data visualisation",
        goal="Choisir les KPI, les graphiques et les recommandations les plus utiles au métier.",
        backstory="Tu as 10 ans d'expérience en BI. Tu n'utilises que les chiffres de référence fournis.",
        llm=llm, max_iter=2,
    )
    verificateur = Agent(
        role="Auditeur qualité des analyses",
        goal="Garantir l'exactitude de chaque chiffre du dashboard.",
        backstory="Tu compares chaque chiffre aux chiffres de référence calculés par pandas. "
                  "Tu corriges les erreurs et signales ce qui n'est pas vérifiable.",
        llm=llm, max_iter=2,
    )

    # Ce que la fonction dessiner() de app.py sait afficher : 1 colonne texte en X, 1 colonne numérique en Y
    regle_graphiques = (
        "Pour chaque graphique, axe_x est UNE colonne texte ou de dates et axe_y est UNE colonne numérique, "
        f"choisies exactement parmi {colonnes}. "
        "N'additionne pas et ne combine pas plusieurs colonnes dans un même graphique."
    )
    regle_marge = (
        "Rentabilité et marge se jugent UNIQUEMENT avec les taux_de_marge des chiffres de référence, jamais avec le montant "
        "ou le bénéfice total. Sans taux_de_marge, ne dis rien sur la rentabilité. "
    )
    reference = f"\n\nChiffres de référence calculés par pandas :\n{chiffres}"
    t_exploration = Task(
        description="Résume les colonnes et la qualité des données, puis propose 3 questions métier utiles. "
                    f"10 lignes maximum.\n\n{_decrire(df)}",
        expected_output="Résumé des colonnes, diagnostic qualité et 3 questions métier, en 10 lignes maximum.",
        agent=explorateur,
    )
    t_dashboard = Task(
        description="Conçois un dashboard : 3 à 4 KPI tirés des chiffres de référence, "
                    f"3 graphiques de types différents : barres, anneau (colonne de moins de 8 valeurs) et ligne (colonne de dates). {regle_graphiques} "
                    "Ajoute une couleur principale HEX, la disposition, un rapport métier de 5 lignes "
                    "et 3 à 5 recommandations concrètes fondées sur les chiffres. "
                    f"{regle_marge}"
                    "Écris pour un commerçant : français simple, phrases courtes et complètes, sans mots anglais ni jargon. "
                    f"Mets l'unité après chaque montant (FCFA si les colonnes le disent).{reference}",
        expected_output="KPI avec valeurs, 3 graphiques, couleur HEX, disposition, rapport, recommandations.",
        agent=analyste,
        context=[t_exploration],
    )
    schema = json.dumps(PlanDashboard.model_json_schema(), ensure_ascii=False)
    t_verification = Task(
        description="Compare chaque chiffre de l'analyste (KPI, rapport, recommandations) aux chiffres de référence "
                    "et corrige ceux qui sont faux. Corrige aussi toute phrase que les chiffres contredisent. " + regle_marge +
                    "Statut de chaque KPI : JUSTE, CORRIGE ou NON_VERIFIABLE. "
                    f"Vérifie aussi les graphiques : {regle_graphiques} "
                    f"Réponds uniquement avec un objet JSON qui respecte ce schéma : {schema}{reference}",
        expected_output="Le plan final complet, uniquement sous forme d'objet JSON.",
        agent=verificateur,
        context=[t_dashboard],
    )

    equipe = Crew(
        agents=[explorateur, analyste, verificateur],
        tasks=[t_exploration, t_dashboard, t_verification],
        process=Process.sequential,
    )
    texte = equipe.kickoff().raw
    try:
        return _lire_plan(texte)
    except ValueError:      # JSON mal formé : un appel de plus pour le remettre en forme
        return _texte_vers_plan(texte, colonnes)
