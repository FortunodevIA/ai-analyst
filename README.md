# AI Analyst – Analyste de données IA

Discutez avec vos données en langage naturel et obtenez un tableau de bord vérifié, construit par une équipe de 3 agents IA.

![Démo](demo.gif)

> Déposez un fichier CSV / Excel ou connectez une base de données, posez vos questions comme à un collègue, puis lancez l'analyse complète : les agents explorent les données, conçoivent le tableau de bord et **revérifient chaque chiffre** avant de vous le présenter.

---

## Fonctionnalités

- **Chargement des données** : fichier CSV ou Excel, ou table d'une base de données (SQLite, PostgreSQL… via SQLAlchemy).
- **Chat avec les données** : questions en langage naturel, réponses en texte, tableau ou graphique. L'IA n'écrit qu'une requête SQL de lecture, exécutée dans une base DuckDB isolée.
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
     DataFrame ───────────────► Chat (questions en langage naturel → SQL)
        │
        ▼
┌───────────────────────── Équipe CrewAI ─────────────────────────┐
│ 1. Explorateur   → structure et qualité des données             │
│ 2. Analyste      → KPI, graphiques, rapport, recommandations    │
│ 3. Vérificateur  → compare chaque KPI aux chiffres de pandas    │
└──────────────────────────────────────────────────────────────────┘
        │  JSON
        ▼
Validation Pydantic (PlanDashboard)
        │
        ▼
Tableau de bord Streamlit : KPI · graphiques · rapport · recommandations
```

**Principe de conception** : les agents réfléchissent, le code calcule et vérifie.

| Agent | Rôle | Données reçues |
|---|---|---|
| Explorateur | Décrit les colonnes, la qualité des données, propose des questions métier | description calculée par pandas |
| Analyste | Choisit les KPI, les graphiques et les recommandations | chiffres de référence (pandas) |
| Vérificateur | Compare les KPI aux chiffres de référence et corrige les erreurs | chiffres de référence (pandas) |

---

## Technologies

Python 3.11 · Streamlit · DuckDB · CrewAI · LiteLLM · Pydantic · Plotly · pandas · SQLAlchemy · uv

---

## Installation

Prérequis : [uv](https://docs.astral.sh/uv/) et une clé API d'un fournisseur de LLM (le projet utilise Groq, puis OpenRouter en secours).

```bash
git clone https://github.com/TON_PSEUDO/ai-analyst.git
cd ai-analyst
uv sync
```

Créez un fichier `.env` à la racine du projet, avec une clé ou les deux :

```
GROQ_API_KEY=votre_cle_groq
OPENROUTER_API_KEY=votre_cle_openrouter
```

L'application essaie Groq en premier (rapide), puis OpenRouter si Groq refuse.

> Le fichier `.env` est ignoré par Git : votre clé n'est jamais publiée.

---

## Lancement

```bash
uv run streamlit run app.py
```

L'application s'ouvre dans le navigateur à l'adresse `http://localhost:8501`.

1. Chargez un fichier ou une table dans la barre latérale.
2. Page **Analyse IA** : posez vos questions.
3. Page **Rapports** : cliquez sur **Lancer l'analyse complète** (environ une minute).

---

## Structure du projet

```
ai-analyst/
├── app.py              # Interface Streamlit : les quatre pages
├── style.css           # Apparence et animations
├── images/             # Logo
├── static/             # Polices et photos
├── test_app.py         # Tests sans appel à l'IA
├── equipe.py           # Équipe CrewAI : outils, 3 agents, tâches, conversion JSON
├── model.py            # Appels à l'IA : Groq, puis OpenRouter
├── questions.py        # Question → requête SQL, exécutée dans une base isolée
├── donnees.py          # Chargement des fichiers et des tables SQL
├── schema.py           # Modèles Pydantic (contrat entre les agents et l'interface)
├── .streamlit/
│   └── config.toml     # Thème de l'interface
├── pyproject.toml      # Dépendances (uv)
└── uv.lock
```

---

## Changer de modèle

Dans `.env`, ajoutez une de ces lignes :

```
GROQ_MODEL=openai/gpt-oss-120b
OPENROUTER_MODEL=nvidia/nemotron-3.5-super-vl:free
```

Les versions gratuites sont limitées en nombre de requêtes par jour et, pour Groq, en quantité de texte par minute.

---

## Mise en ligne (gratuite)

1. Sur [share.streamlit.io](https://share.streamlit.io), connectez-vous avec GitHub, puis **Create app** : dépôt `ai-analyst`, branche `main`, fichier `app.py`.
2. Dans **Advanced settings**, choisissez Python 3.11 et collez vos clés dans **Secrets** :

```toml
GROQ_API_KEY = "votre-cle"
OPENROUTER_API_KEY = "votre-cle"
```

Sans fichier `.env`, l'application passe seule en mode public. N'écrivez jamais une clé dans le dépôt.

---

## Limites

- Les graphiques utilisent une colonne catégorielle et une colonne numérique (somme par catégorie).
- Une analyse complète prend environ une minute et consomme des crédits API.
- En ligne, la connexion à une base de données est désactivée, et chaque visite est limitée à 10 questions et 2 rapports.

---

## Auteurs

### Fortuno – auteur de cette version

Étudiant ivoirien en informatique à Abidjan 🇨🇮 et développeur autodidacte, passionné d'intelligence artificielle.

- 🎓 **L2 Intelligence Artificielle et Robotique** à l'UVCI
- 🎓 **L2 MIAGE** à l'UPB
- 💻 Python, Django, Node.js
- 🚀 Créateur d'**EduQuiz**, une application qui génère des QCM à partir de documents PDF grâce à l'IA

**Dans ce projet :** nouvelle interface pour PC et téléphone, graphiques sur toutes les pages, IA gratuite (Groq, puis OpenRouter en secours).

[GitHub](https://github.com/FortunodevIA) · [LinkedIn](https://www.linkedin.com/in/fortuno-dev-ia-0a419a246)

### Projet d'origine

Cette version est basée sur [ai-analyst](https://github.com/ahmadoumoukhtark-cpu/ai-analyst), créé par **Ahmadou Moukhtar Kane**, étudiant en Mastère professionnel Ingénierie IA, Université Centrale de Tunis.
