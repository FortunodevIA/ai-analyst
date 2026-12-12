# AI Analyst – Analyste de données IA

Discutez avec vos données en langage naturel et obtenez un tableau de bord vérifié, construit par une équipe de 3 agents IA.

![Démo](demo.gif)

> Déposez un fichier CSV / Excel ou connectez une base de données, posez vos questions comme à un collègue, puis lancez l'analyse complète : les agents explorent les données, conçoivent le tableau de bord et **revérifient chaque chiffre** avant de vous le présenter.

---

## Fonctionnalités

- **Chargement des données** : fichier CSV ou Excel, ou table d'une base de données (SQLite, PostgreSQL… via SQLAlchemy).
- **Chat avec les données** : questions en langage naturel, réponses en texte, tableau ou graphique (PandasAI), avec le code Python généré consultable.
- **Analyse complète par 3 agents IA** (CrewAI) :
  - indicateurs clés (KPI) avec un statut de vérification : **JUSTE**, **CORRIGÉ** ou **NON VÉRIFIABLE** ;
  - graphiques interactifs (Plotly) ;
  - rapport métier et recommandations concrètes.
- **Fiabilité** : les chiffres sont recalculés avec pandas, sans LLM, et le résultat est validé par Pydantic avant d'être affiché.
- **Indépendant du fournisseur de LLM** : grâce à LiteLLM, changer de modèle ne demande qu'une ligne.

---

## Architecture

```
Données (CSV / Excel / SQL)
        │
        ▼
     DataFrame ───────────────► Chat PandasAI (questions en langage naturel)
        │
        ▼
┌───────────────────────── Équipe CrewAI ─────────────────────────┐
│ 1. Explorateur   → structure et qualité des données             │
│ 2. Analyste      → KPI, graphiques, rapport, recommandations    │
│ 3. Vérificateur  → recalcule chaque KPI avec pandas (sans LLM)  │
└──────────────────────────────────────────────────────────────────┘
        │  texte final
        ▼
Conversion en JSON (appel LLM séparé, sans outil)
        │
        ▼
Validation Pydantic (PlanDashboard)
        │
        ▼
Tableau de bord Streamlit : KPI · graphiques · rapport · recommandations
```

**Principe de conception** : les agents réfléchissent, le code calcule et vérifie.

| Agent | Rôle | Outil |
|---|---|---|
| Explorateur | Décrit les colonnes, la qualité des données, propose des questions métier | `decrire_donnees` |
| Analyste | Choisit les KPI, les graphiques et les recommandations | `analyse_donnees` (PandasAI) |
| Vérificateur | Recalcule les KPI et corrige les erreurs | `verifier_kpis` (pandas, déterministe) |

---

## Technologies

Python 3.11 · Streamlit · PandasAI · CrewAI · LiteLLM · Pydantic · Plotly · pandas · SQLAlchemy · uv

---

## Installation

Prérequis : [uv](https://docs.astral.sh/uv/) et une clé API d'un fournisseur de LLM (le projet utilise Claude Haiku d'Anthropic par défaut).

```bash
git clone https://github.com/TON_PSEUDO/ai-analyst.git
cd ai-analyst
uv sync
```

Créez un fichier `.env` à la racine du projet :

```
ANTHROPIC_API_KEY=votre_cle_api
```

> Le fichier `.env` est ignoré par Git : votre clé n'est jamais publiée.

---

## Lancement

```bash
uv run streamlit run app.py
```

L'application s'ouvre dans le navigateur à l'adresse `http://localhost:8501`.

1. Chargez un fichier ou une table dans la barre latérale.
2. Onglet **Discussion** : posez vos questions.
3. Onglet **Analyse & dashboard** : cliquez sur **Lancer l'analyse complète** (environ 2 minutes).

---

## Structure du projet

```
ai-analyst/
├── app.py              # Interface Streamlit : chargement, chat, tableau de bord
├── equipe.py           # Équipe CrewAI : outils, 3 agents, tâches, conversion JSON
├── model.py            # Configuration du LLM et questions à PandasAI
├── donnees.py          # Chargement des fichiers et des tables SQL
├── schema.py           # Modèles Pydantic (contrat entre les agents et l'interface)
├── .streamlit/
│   └── config.toml     # Thème de l'interface
├── pyproject.toml      # Dépendances (uv)
└── uv.lock
```

---

## Changer de modèle

Dans `model.py`, modifiez deux lignes :

```python
MODELE = "anthropic/claude-haiku-5-5"
CLE_API = os.getenv("ANTHROPIC_API_KEY")
```

Exemples d'autres valeurs possibles : `groq/openai/gpt-oss-120b` avec `GROQ_API_KEY`, ou un modèle OpenRouter avec `OPENROUTER_API_KEY`.

---

## Limites

- Les graphiques utilisent une colonne catégorielle et une colonne numérique (somme par catégorie).
- Une analyse complète prend quelques minutes et consomme des crédits API.
- L'application déployée en ligne ne peut pas lire une base SQLite située sur l'ordinateur de l'utilisateur : utilisez un fichier ou une base accessible sur Internet.

---

## Auteur

**Ahmadou Moukhtar Kane** – étudiant en Mastère professionnel Ingénierie IA, Université Centrale de Tunis.
