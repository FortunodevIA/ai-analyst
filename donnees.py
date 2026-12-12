import pandas as pd
from sqlalchemy import create_engine, inspect


def charger_fichier(fichier) -> pd.DataFrame:
    nom = fichier.name.lower()
    if nom.endswith(".csv"):
        return pd.read_csv(fichier)
    if nom.endswith((".xlsx", ".xls")):
        return pd.read_excel(fichier)
    raise ValueError("Format non supporté : utilise un fichier CSV ou Excel.")

def lister_tables(url: str) -> list[str]:
    moteur = create_engine(url)
    return inspect(moteur).get_table_names()
def charger_table(url: str, table: str) -> pd.DataFrame:
    moteur = create_engine(url)
    return pd.read_sql_table(table, moteur)