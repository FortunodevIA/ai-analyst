import random
import re
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, inspect

MOTS_DATE = ("date", "jour")
MOTS_MONTANT = ("chiffre", "montant", "total", "vente", "revenu", "recette", "prix", "amount", "sales", "revenue", "fcfa",
                "benefice", "bénéfice", "marge", "cout", "coût")
MOTS_IDENTIFIANT = {"id", "code", "ref", "reference", "référence", "num", "numero", "numéro", "tel", "telephone",
                    "téléphone", "index"}


def en_ligne() -> bool:
    """Vrai sur un serveur public : le fichier .env n'existe que sur l'ordinateur du développeur.
    L'app y est plus stricte (pas de base de données, nombre de questions limité)."""
    return not (Path(__file__).parent / ".env").exists()


def _colonnes_en_texte(df: pd.DataFrame) -> pd.DataFrame:
    """Un en-tête Excel peut être un nombre (2025) : on veut toujours du texte."""
    df.columns = [str(c) for c in df.columns]
    return df


def charger_fichier(fichier) -> tuple[pd.DataFrame, int]:
    """Renvoie les données et le nombre de lignes CSV illisibles, donc ignorées."""
    nom = fichier.name.lower()
    if nom.endswith(".csv"):
        ignorees = []
        df = pd.read_csv(fichier, sep=None, encoding="utf-8-sig", engine="python",
                         on_bad_lines=lambda ligne: ignorees.append(ligne))   # None → ligne ignorée
        return _colonnes_en_texte(df), len(ignorees)
    if nom.endswith((".xlsx", ".xls")):
        return _colonnes_en_texte(pd.read_excel(fichier)), 0
    raise ValueError("Format non supporté : utilise un fichier CSV ou Excel.")


def lister_tables(url: str) -> list[str]:
    moteur = create_engine(url)
    return inspect(moteur).get_table_names()


def charger_table(url: str, table: str) -> pd.DataFrame:
    moteur = create_engine(url)
    return _colonnes_en_texte(pd.read_sql_table(table, moteur))


def convertir_dates(serie: pd.Series) -> pd.Series:
    """Convertit en dates. 03/04/2026 se lit jour/mois (format français), sauf si la
    colonne prouve le contraire (ex. 04/25/2026). Une valeur illisible devient NaT."""
    if pd.api.types.is_datetime64_any_dtype(serie):
        dates = serie
    elif pd.api.types.is_numeric_dtype(serie):
        return pd.Series(pd.NaT, index=serie.index, dtype="datetime64[ns]")
    else:
        texte = serie.astype("string").str.strip()
        parties = texte.str.extract(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-]\d{2,4}").astype("float")
        mois_en_premier = bool((parties[1] > 12).any() and not (parties[0] > 12).any())
        iso = texte.str.match(r"^\d{4}-").fillna(False).astype(bool)
        dates = pd.to_datetime(texte.where(iso), errors="coerce", format="mixed", utc=True)
        autres = pd.to_datetime(texte.where(~iso), errors="coerce", format="mixed",
                                dayfirst=not mois_en_premier, utc=True)
        dates = dates.fillna(autres)
    if dates.dt.tz is not None:
        dates = dates.dt.tz_localize(None)
    return dates


def trouver_dates(df: pd.DataFrame) -> tuple[str, pd.Series] | tuple[None, None]:
    """Première colonne de dates exploitable, avec ses valeurs converties (df reste intact)."""
    for col in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[col]) or any(m in col.lower() for m in MOTS_DATE):
            dates = convertir_dates(df[col])
            if dates.notna().sum() * 2 >= max(df[col].notna().sum(), 1):
                return col, dates
    return None, None


def est_montant(colonne: str) -> bool:
    return any(m in colonne.lower() for m in MOTS_MONTANT)


def est_identifiant(colonne: str) -> bool:
    return bool(MOTS_IDENTIFIANT & set(re.split(r"[\W_]+", colonne.lower())))


def colonnes_numeriques(df: pd.DataFrame) -> list[str]:
    """Colonnes que l'on peut additionner, la plus probable pour le chiffre d'affaires en premier.
    Un prix unitaire ne s'additionne pas : il est écarté dès qu'il existe une autre colonne."""
    def rang(col: str) -> int:
        nom = col.lower()
        if est_identifiant(col):
            return 4
        if any(m in nom for m in ("cout", "coût", "achat", "remise", "depense", "dépense", "taxe")):
            return 2
        if any(m in nom for m in ("benefice", "bénéfice", "marge")):
            return 1
        return 0 if est_montant(col) else 3

    def unitaire(col: str) -> bool:
        return "unit" in col.lower() or "prix" in col.lower() or "price" in col.lower()

    toutes = sorted(df.select_dtypes("number").columns, key=rang)
    additionnables = [c for c in toutes if not unitaire(c) and not est_identifiant(c)]
    return additionnables or toutes


def donnees_exemple() -> pd.DataFrame:
    """Ventes FICTIVES d'une boutique, pour découvrir l'application sans fichier."""
    hasard = random.Random(3)
    prix = {"Pagne wax premium": 12000, "Robe Ankara": 18000, "Ensemble boutique": 25000,
            "Sac en raphia": 7500, "Foulard": 3500}
    lignes = []
    for jour in pd.date_range("2026-01-01", "2026-06-30"):
        for _ in range(hasard.randint(2, 5) + jour.month // 2):
            produit = hasard.choices(list(prix), weights=[35, 22, 14, 17, 12])[0]
            quantite = hasard.randint(1, 3)
            lignes.append({"date": jour.strftime("%d/%m/%Y"), "produit": produit,
                           "ville": hasard.choice(["Divo", "Abidjan", "Bouaké"]),
                           "quantite": quantite, "montant": quantite * prix[produit]})
    return pd.DataFrame(lignes)


def trouver_categorie(df: pd.DataFrame, sauf: str | None = None) -> list[str]:
    """Colonnes utilisables pour un classement, les produits en premier."""
    choix = [c for c in df.select_dtypes(exclude=["number", "datetime"]).columns
             if c != sauf and 2 <= df[c].nunique() <= max(50, len(df) // 3) and df[c].nunique() < max(len(df), 3)]
    mots = ("produit", "article", "categorie", "catégorie", "product")
    return sorted(choix, key=lambda c: not any(m in c.lower() for m in mots))


def colonnes_finances(df: pd.DataFrame) -> tuple[str | None, str | None, str | None]:
    """Colonnes (ventes, coût, bénéfice), ou None pour celles qui manquent."""
    colonnes = colonnes_numeriques(df)

    def trouver(*mots):
        return next((c for c in colonnes if any(m in c.lower() for m in mots) and "taux" not in c.lower() and "%" not in c), None)
    cout, gain = trouver("cout", "coût", "depense", "dépense"), trouver("benefice", "bénéfice", "marge")
    ventes = colonnes[0] if colonnes and est_montant(colonnes[0]) and colonnes[0] not in (cout, gain) else None
    return ventes, cout, gain
