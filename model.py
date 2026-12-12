# =============================================================
#  model.py – la partie "IA" de l'application
#  1. configurer_modele() : branche le LLM à PandasAI
#  2. poser_question()    : pose une question sur un DataFrame
# =============================================================

import os

import pandas as pd
import pandasai as pai
from dotenv import load_dotenv
from pandasai_litellm.litellm import LiteLLM
import litellm


load_dotenv(override=True)   # lit les clés dans le fichier .env

# Le modèle utilisé : une seule ligne à changer pour changer de fournisseur
MODELE = "anthropic/claude-haiku-5-5"
CLE_API = os.getenv("ANTHROPIC_API_KEY")
litellm.drop_params = True     # retire les paramètres que le modèle refuse (comme temperature)
def configurer_modele() -> None:
    """Branche le LLM à PandasAI. À appeler une seule fois au démarrage."""
    if not CLE_API:
        raise ValueError("Clé API introuvable : ajoute OPENROUTER_API_KEY dans le fichier .env")
    llm = LiteLLM(model=MODELE, api_key=CLE_API)
    pai.config.set({"llm": llm})


def poser_question(df: pd.DataFrame, question: str) -> dict:
    """Pose une question en langage naturel sur df.

    Renvoie un dictionnaire :
      - type   : "string", "number", "dataframe" ou "chart"
      - valeur : la réponse (texte, nombre, tableau ou chemin de l'image)
      - code   : le code Python généré par PandasAI
    """
    # Contournement d'un bug de PandasAI qui double le chemin des graphiques
    os.makedirs("exports/charts/exports/charts", exist_ok=True)

    reponse = pai.DataFrame(df).chat(question)

    return {
        "type": getattr(reponse, "type", "string"),
        "valeur": getattr(reponse, "value", reponse),
        "code": getattr(reponse, "last_code_executed", None),
    }