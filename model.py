# =============================================================
#  model.py – la partie "IA" de l'application
#  1. demander_ia()       : envoie un message à Groq, puis à OpenRouter si Groq refuse
#  2. configurer_modele() : branche demander_ia() à PandasAI
#  3. poser_question()    : pose une question sur un DataFrame
# =============================================================

import os
import re
import time

import litellm
import pandas as pd
import pandasai as pai
from dotenv import load_dotenv
from pandasai_litellm.litellm import LiteLLM

FICHIER_ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
litellm.drop_params = True     # retire les paramètres que le modèle refuse (comme temperature)

ATTENTE_MAX = 45               # secondes : au-delà, on passe au fournisseur suivant
SECOURS_GRATUITS = ["z-ai/glm-5.3:free", "google/gemma-4-31b-it:free"]


class IAIndisponible(Exception):
    """Aucun fournisseur n'a répondu. Le message explique pourquoi, pour chacun."""


def fournisseurs() -> list[dict]:
    """Les fournisseurs dont la clé est dans .env, dans l'ordre d'essai.
    Le fichier est relu à chaque fois : une clé ajoutée marche sans redémarrer."""
    load_dotenv(FICHIER_ENV, override=True)
    liste = []
    if os.getenv("GROQ_API_KEY"):
        modele = os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"
        liste.append({"nom": "Groq", "model": f"groq/{modele}", "api_key": os.getenv("GROQ_API_KEY"),
                      "timeout": 60})
    if os.getenv("OPENROUTER_API_KEY"):
        modele = os.getenv("OPENROUTER_MODEL") or "nvidia/nemotron-3.5-super-vl:free"
        options = {}
        if modele.endswith(":free"):     # secours gratuits aussi, jamais payants
            options = {"extra_body": {"models": [modele, *SECOURS_GRATUITS]}}
        liste.append({"nom": "OpenRouter", "model": f"openrouter/{modele}",
                      "api_key": os.getenv("OPENROUTER_API_KEY"), "timeout": 120, **options})
    return liste


def _attente_demandee(erreur: Exception) -> float | None:
    """« Please try again in 1m5.5s » → 65.5 secondes."""
    trouve = re.search(r"try again in ((?:[\d.]+(?:ms|h|m|s))+)", str(erreur))
    if not trouve:
        return None
    unites = {"h": 3600, "m": 60, "s": 1, "ms": .001}
    return sum(float(n) * unites[u] for n, u in re.findall(r"([\d.]+)(ms|h|m|s)", trouve[1]))


def expliquer_erreur(erreur: Exception) -> str:
    """Traduit une erreur technique en message clair, avec la vraie cause."""
    if isinstance(erreur, IAIndisponible):
        return str(erreur)
    texte = str(erreur).lower()
    code = getattr(erreur, "status_code", None)
    if code == 402 or '"code":402' in texte or "insufficient credits" in texte:
        return "crédits insuffisants, choisis un modèle gratuit dans le fichier .env."
    if "free-models-per-day" in texte:
        return "quota gratuit du jour épuisé, il revient à minuit (heure GMT)."
    if "per day" in texte:
        return "quota gratuit du jour épuisé, réessaie plus tard."
    if code == 413 or "request too large" in texte:
        return "trop de données envoyées d'un coup pour la version gratuite."
    if isinstance(erreur, litellm.RateLimitError) or code == 429:
        return "trop de demandes en peu de temps, réessaie dans une minute."
    if isinstance(erreur, litellm.AuthenticationError) or code == 401:
        return "clé API refusée, vérifie-la dans le fichier .env."
    if isinstance(erreur, litellm.NotFoundError) or code == 404:
        return "modèle introuvable, vérifie son nom dans le fichier .env."
    if isinstance(erreur, (litellm.APIConnectionError, litellm.Timeout)):
        return "connexion impossible, vérifie ta connexion Internet."
    return f"erreur inattendue ({type(erreur).__name__}) : {str(erreur)[:300]}"


def demander_ia(messages: list[dict]) -> str:
    """Envoie les messages au premier fournisseur qui répond."""
    liste = fournisseurs()
    if not liste:
        raise IAIndisponible("Clé API introuvable : ajoute GROQ_API_KEY ou OPENROUTER_API_KEY dans le fichier .env.")
    echecs = []
    for fournisseur in liste:
        options = dict(fournisseur)
        nom = options.pop("nom")
        for essai in range(3):
            try:
                texte = litellm.completion(messages=messages, max_retries=0, **options).choices[0].message.content
                if texte and texte.strip():
                    print(f"[IA] réponse de {nom}")
                    return texte
                echecs.append(f"{nom} : réponse vide.")
                break
            except Exception as e:
                attente = _attente_demandee(e)
                if attente is not None and attente <= ATTENTE_MAX and essai < 2:
                    time.sleep(attente + 1)      # limite par minute : on patiente, puis on réessaie
                    continue
                print(f"[IA] {nom} a refusé : {type(e).__name__}")
                echecs.append(f"{nom} : {expliquer_erreur(e)}")
                break
    raise IAIndisponible("L'IA est indisponible. " + " ".join(echecs))


class IAPandas(LiteLLM):
    """Fait passer PandasAI par demander_ia()."""

    def call(self, instruction, _=None) -> str:
        return demander_ia([{"role": "user", "content": instruction.to_string()}])


def configurer_modele() -> None:
    """Branche l'IA à PandasAI. À appeler une seule fois au démarrage."""
    # Un seul nouvel essai si le code généré est faux, pour économiser le quota
    pai.config.set({"llm": IAPandas(model="groq-puis-openrouter"), "max_retries": 1})


def poser_question(df: pd.DataFrame, question: str) -> dict:
    """Pose une question en langage naturel sur df."""
    # Contournement d'un bug de PandasAI qui double le chemin des graphiques
    os.makedirs("exports/charts/exports/charts", exist_ok=True)
    agent = pai.Agent(df)
    try:
        reponse = agent.chat(question)
    except Exception as e:
        return {"type": "string", "valeur": f"⚠️ {expliquer_erreur(e)}", "code": None}

    if getattr(reponse, "type", None) == "error":
        return {"type": "string", "code": getattr(reponse, "last_code_executed", None),
                "valeur": "⚠️ Le calcul généré par l'IA a échoué : reformule ta question plus simplement."}
    return {
        "type": getattr(reponse, "type", "string"),
        "valeur": getattr(reponse, "value", reponse),
        "code": getattr(reponse, "last_code_executed", None),
    }
