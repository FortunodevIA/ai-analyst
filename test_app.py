"""Tests sans appel à l'IA.  Lancement :  uv run --with pytest pytest test_app.py"""
import json
import io
import os
import re
from concurrent.futures import Future
from types import SimpleNamespace

os.environ.setdefault("OPENROUTER_API_KEY", "cle-de-test")

import litellm
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import equipe
import model
from donnees import charger_fichier, colonnes_numeriques, convertir_dates
from schema import KPI, Graphique, PlanDashboard


def ouvrir(df, plan=None, page="Accueil"):
    at = AppTest.from_file("app.py", default_timeout=60)
    at.session_state["df"] = df
    at.session_state["nom_source"] = "test.csv"
    at.session_state["page"] = page
    if plan:
        at.session_state["plan"] = plan
    at.run()
    assert not at.exception, at.exception
    return at, " ".join(h.proto.body for h in at.get("html") if "<style>" not in h.proto.body)


def test_sans_colonne_numerique():
    ouvrir(pd.DataFrame({"ville": ["A", "B"]}))


def test_sans_colonne_date():
    ouvrir(pd.DataFrame({"ville": ["A", "B"], "montant": [1, 2]}))


def test_entetes_numeriques_excel():
    f = io.BytesIO()
    pd.DataFrame({2025: [1, 2], 2026: [3, 4]}).to_excel(f, index=False)
    f.seek(0)
    f.name = "x.xlsx"
    df, _ = charger_fichier(f)
    assert list(df.columns) == ["2025", "2026"]
    ouvrir(df)


def test_dates():
    def iso(valeurs):
        return [None if pd.isna(d) else f"{d:%Y-%m-%d}" for d in convertir_dates(pd.Series(valeurs))]
    assert iso(["03/04/2026", "15/04/2026"]) == ["2026-04-03", "2026-04-15"]
    assert iso(["04/03/2026", "04/25/2026"]) == ["2026-04-03", "2026-04-25"]
    assert iso(["2026-01-05", "2026-01-05 10:30:00"]) == ["2026-01-05", "2026-01-05"]
    assert iso(["n'importe quoi", None]) == [None, None]


def test_mois_evolution_et_donnees_intactes():
    df = pd.DataFrame({"id": [1001, 1002, 1003], "date": ["05/01/2026", "05/04/2026", "06/05/2026"],
                       "montant": [10, 100, 150]})
    at, texte = ouvrir(df)
    assert list(df.columns) == ["id", "date", "montant"] and df["date"][0] == "05/01/2026"
    mois = next(s for s in at.selectbox if s.label == "Période")
    assert mois.options == ["Toute la période", "mai 2026", "avril 2026", "janvier 2026"]
    assert "Total montant" in texte and "+50,0\u00a0%" in texte
    mois.select_index(3).run()      # janvier : une seule vente de 10, aucun mois précédent
    texte = " ".join(h.proto.body for h in at.get("html") if "<style>" not in h.proto.body)
    assert 'data-n="10"' in texte and "puce" not in texte


def test_kpis_affiches_et_html_neutralise():
    plan = PlanDashboard(kpis=[KPI(nom="Ventes", valeur="42", statut="JUSTE"), KPI(nom="Marge", valeur="?")],
                         rapport="<script>x</script>", recommandations=["<img src=x>"])
    _, texte = ouvrir(pd.DataFrame({"montant": [1, 2]}), plan, "Rapports")
    assert "Marge" in texte and "1/2 KPI vérifiés" in texte
    assert "&lt;script&gt;x" in texte and "<script>x" not in texte and "<img src=x>" not in texte


def test_lignes_csv_ignorees_comptees():
    f = io.BytesIO(b"a;b\n1;2\n3;4;5\n6;7\n")
    f.name = "x.csv"
    df, ignorees = charger_fichier(f)
    assert len(df) == 2 and ignorees == 1


INFOS = dict(llm_provider="x", model="m")


def simuler(monkeypatch, groq=None, openrouter=None):
    """Remplace les deux fournisseurs. Chacun suit sa liste d'erreurs, puis répond."""
    monkeypatch.setattr(model, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setenv("OPENROUTER_API_KEY", "o")
    suites, appels, pauses = {"groq": list(groq or []), "openrouter": list(openrouter or [])}, [], []
    monkeypatch.setattr(model.time, "sleep", pauses.append)

    def completion(model, **k):
        nom = model.split("/")[0]
        appels.append(nom)
        if suites[nom]:
            raise suites[nom].pop(0)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=f"ok {nom}"))])
    monkeypatch.setattr(model.litellm, "completion", completion)
    return appels, pauses


def limite(texte):
    return litellm.RateLimitError(texte, **INFOS)


def test_groq_en_premier(monkeypatch):
    appels, _ = simuler(monkeypatch)
    assert model.demander_ia([]) == "ok groq" and appels == ["groq"]


def test_groq_patiente_si_limite_par_minute(monkeypatch):
    appels, pauses = simuler(monkeypatch, groq=[limite("Please try again in 5.505s. Need more")])
    assert model.demander_ia([]) == "ok groq" and appels == ["groq", "groq"] and pauses == [6.505]


def test_secours_openrouter(monkeypatch):
    for erreur in (limite("tokens per day. Please try again in 1h7m12.5s."), limite("Request too large"),
                   litellm.APIConnectionError("ssl", **INFOS), litellm.AuthenticationError("cle", **INFOS)):
        appels, pauses = simuler(monkeypatch, groq=[erreur])
        assert model.demander_ia([]) == "ok openrouter" and appels == ["groq", "openrouter"] and not pauses


def test_message_si_tout_echoue(monkeypatch):
    simuler(monkeypatch, groq=[litellm.AuthenticationError("cle", **INFOS)], openrouter=[limite("free-models-per-day")])
    with pytest.raises(model.IAIndisponible) as e:
        model.demander_ia([])
    assert "Groq : clé API refusée" in str(e.value) and "OpenRouter : quota gratuit du jour épuisé" in str(e.value)


def test_question_passe_par_le_relais(monkeypatch):
    """Le vrai PandasAI exécute le code renvoyé par la fausse IA."""
    recus = []

    def fausse_ia(messages):
        recus.append(messages)
        table = re.search(r'table_name="([^"]+)"', messages[0]["content"])[1]
        return (f"```python\ndf = execute_sql_query('SELECT SUM(montant) AS t FROM {table}')\n"
                "result = {'type': 'number', 'value': int(df.iloc[0, 0])}\n```")
    monkeypatch.setattr(model, "demander_ia", fausse_ia)
    model.configurer_modele()
    reponse = model.poser_question(pd.DataFrame({"montant": [100, 80, 50]}), "Total ?")
    assert reponse["valeur"] == 230 and len(recus) == 1


def test_texte_envoye_reste_court():
    n = 3000
    df = pd.DataFrame({"id_vente": range(n), "date": ["05/01/2026"] * n,
                       **{f"cat{c}": [f"Client numéro {i % 300} de la ville" for i in range(n)] for c in range(6)},
                       **{f"montant{c}": range(n) for c in range(8)}})
    texte = equipe._chiffres_de_reference(df)
    assert "id_vente" not in texte and len(texte) < 9000


def test_analyse_en_trois_appels(monkeypatch):
    recus = []

    def fausse_ia(messages):
        recus.append(str(messages))
        if len(recus) < 3:
            return "Final Answer: Total 350"
        return '{"kpis": [{"nom": "Total", "valeur": "350", "statut": "JUSTE"}], "rapport": "ok"}'

    monkeypatch.setattr(equipe, "demander_ia", fausse_ia)
    df = pd.DataFrame({"date": ["05/01/2026", "14/02/2026"], "ville": ["Divo", "Bouaké"], "montant": [150, 200]})
    plan = equipe.lancer_analyse(df)
    assert plan.kpis[0].valeur == "350" and len(recus) == 3
    # L'analyste et le vérificateur reçoivent bien les chiffres calculés par pandas
    assert all("total_montant" in r and "2026-02" in r for r in recus[1:])


def test_accueil_exemple_et_navigation():
    at = AppTest.from_file("app.py", default_timeout=60).run()
    assert not at.exception
    at.button(key="exemple").click().run()
    assert not at.exception and len(at.session_state["df"]) > 100
    for i in range(4):
        at.button(key=f"nav_{i}").click().run()
        assert not at.exception, at.exception


def test_choix_du_montant():
    df = pd.DataFrame({"id_vente": [1], "quantite": [2], "prix_achat_unitaire_fcfa": [900], "remise_fcfa": [0],
                       "montant_total_fcfa": [1800], "cout_total_fcfa": [900], "benefice_brut_fcfa": [900]})
    colonnes = colonnes_numeriques(df)
    assert colonnes[0] == "montant_total_fcfa" and "prix_achat_unitaire_fcfa" not in colonnes and "id_vente" not in colonnes


def test_boutons_ia(monkeypatch):
    """Les deux boutons appellent bien l'IA (remplacée ici) et affichent le résultat."""
    monkeypatch.setattr(model, "poser_question", lambda df, q: {"type": "number", "valeur": 1234, "code": None})
    monkeypatch.setattr(equipe, "lancer_analyse", lambda df: PlanDashboard(rapport="Rapport de test"))
    at, _ = ouvrir(pd.DataFrame({"ville": ["A", "B", "A"], "montant": [1, 2, 3]}), page="Analyse IA")
    at.button(key="idee_0").click().run()
    assert not at.exception and any("1\u00a0234" in m.value for m in at.markdown)
    at.button(key="nav_3").click().run()
    at.button(key="lancer").click().run()
    assert not at.exception and any("Rapport de test" in h.proto.body for h in at.get("html"))


def test_reponse_sans_code_et_avec_unite(monkeypatch):
    """Le commerçant voit « 1 424 250 FCFA », jamais le code Python de l'IA."""
    total = "sql = \"\"\"SELECT SUM(montant_total_fcfa) AS total_ventes FROM t\"\"\"\nresult = {'type': 'number'}"
    monkeypatch.setattr(model, "poser_question", lambda df, q: {"type": "number", "valeur": 1424250, "code": total})
    at, _ = ouvrir(pd.DataFrame({"ville": ["A", "B", "A"], "montant": [1, 2, 3]}), page="Analyse IA")
    at.button(key="idee_0").click().run()
    assert not at.exception and any("1\u00a0424\u00a0250\u00a0FCFA" in m.value for m in at.markdown)
    assert not at.code and not any("calcul" in e.label for e in at.expander)
    # L'unité n'apparaît que si le calcul porte vraiment sur des montants
    codes = {11: "df['montant_total_fcfa'].mean()", 12: None, 13: "SELECT COUNT(*) FROM t WHERE montant_fcfa > 5",
             14: "SELECT SUM(quantite) FROM t", 15: "SELECT SUM(benefice_fcfa) / SUM(montant_fcfa) FROM t",
             16: "SELECT MAX(age) FROM t"}
    at.session_state["messages"] = [{"role": "assistant", "contenu": {"type": "number", "valeur": v, "code": c}}
                                    for v, c in codes.items()]
    at.run()
    assert not at.exception
    assert [m.value for m in at.markdown if m.value.startswith("**")] == ["**11\u00a0FCFA**"] + [f"**{v}**" for v in range(12, 17)]


def test_echec_du_rapport_affiche(monkeypatch):
    def echec(df):
        raise model.IAIndisponible("quota épuisé")
    monkeypatch.setattr(equipe, "lancer_analyse", echec)
    at, _ = ouvrir(pd.DataFrame({"montant": [1, 2]}), page="Rapports")
    at.button(key="lancer").click().run()
    assert any("quota épuisé" in e.value for e in at.error)
    assert at.button(key="lancer")


def test_reponse_gardee_si_on_change_de_page():
    """La réponse arrive pendant que l'utilisateur est sur une autre page : elle ne se perd plus."""
    at, _ = ouvrir(pd.DataFrame({"ville": ["A", "B", "A"], "montant": [1, 2, 3]}), page="Rapports")
    reponse = Future()
    at.session_state["messages"] = [{"role": "user", "contenu": "Total ?"}]
    at.session_state["question_en_cours"] = reponse
    at.button(key="nav_1").click().run()
    reponse.set_result({"type": "number", "valeur": 5678, "code": None})
    at.button(key="nav_2").click().run()
    assert not at.exception and any("5\u00a0678" in m.value for m in at.markdown)
    assert len(at.session_state["messages"]) == 2 and "question_en_cours" not in at.session_state


def test_ancien_nom_de_page_tolere():
    at, _ = ouvrir(pd.DataFrame({"montant": [1, 2]}), page="Vue d'ensemble")
    assert at.session_state["page"] == "Accueil"


def test_tableau_de_l_ia_devient_un_graphique(monkeypatch):
    tableau = pd.DataFrame({"produit": ["<b>Riz</b>", "Huile"], "montant_total": [100, 300]})
    monkeypatch.setattr(model, "poser_question", lambda df, q: {"type": "dataframe", "valeur": tableau, "code": None})
    at, _ = ouvrir(pd.DataFrame({"ville": ["A", "B", "A"], "montant": [1, 2, 3]}), page="Analyse IA")
    at.button(key="idee_0").click().run()
    texte = " ".join(h.proto.body for h in at.get("html"))
    assert not at.exception and "Montant total<small>Par produit" in texte
    assert texte.index("Huile") < texte.index("&lt;b&gt;Riz") and "<b>Riz" not in texte


def test_graphiques_sur_un_fichier_complet():
    n = 60
    df = pd.DataFrame({"date_vente": pd.date_range("2026-01-01", periods=n, freq="5D").strftime("%Y-%m-%d"),
                       "produit": [f"P{i % 9}" for i in range(n)], "categorie": ["A", "B", "C"] * (n // 3),
                       "ville": [f"V{i % 7}" for i in range(n)], "montant_total_fcfa": [1000] * n,
                       "cout_total_fcfa": [600] * n, "benefice_brut_fcfa": [400] * n})
    plan = PlanDashboard(rapport="r", graphiques=[Graphique(titre="Anneau", type="anneau", axe_x="categorie", axe_y="montant_total_fcfa")])
    _, accueil = ouvrir(df)
    assert accueil.count('class="anneau"') == 2 and "Autres" in accueil and "33 %" in accueil and "etincelle" in accueil
    at, rapports = ouvrir(df, plan, "Rapports")
    assert "Vos finances" in rapports and "Quand vendez-vous" in rapports and 'class="anneau"' in rapports
    _, donnees = ouvrir(df, page="Mes données")
    assert "100 %" in donnees and "Aucune case vide" in donnees


def test_page_sans_donnees():
    at = AppTest.from_file("app.py", default_timeout=60)
    at.session_state["page"] = "Rapports"
    at.run()
    assert not at.exception and not at.info
    assert not [m for m in at.markdown if "None" in m.value]      # Streamlit affichait un « None » parasite
    at.button(key="exemple").click().run()
    assert not at.exception and at.session_state["page"] == "Rapports" and at.button(key="lancer")


def test_style_sans_chevron():
    """Un seul « < » dans style.css et Streamlit jette toute la feuille de style."""
    from pathlib import Path
    assert "<" not in Path("style.css").read_text()


def test_taux_de_marge_donnes_aux_agents():
    """Boissons vend peu mais gagne plus : l'IA doit recevoir le taux, pas seulement le montant."""
    df = pd.DataFrame({"categorie": ["Alimentation", "Boissons"] * 4, "montant_total_fcfa": [1000, 100] * 4,
                       "cout_total_fcfa": [800, 60] * 4, "benefice_brut_fcfa": [200, 40] * 4})
    for tableau in (df, df.drop(columns="benefice_brut_fcfa")):      # bénéfice donné, ou calculé avec le coût
        chiffres = json.loads(equipe._chiffres_de_reference(tableau))
        taux = next(v for k, v in chiffres.items() if k.startswith("taux_de_marge_%_par_categorie"))
        assert taux == {"Boissons": 40.0, "Alimentation": 20.0} and list(taux) == ["Boissons", "Alimentation"]
        assert chiffres["taux_de_marge_global_%"] == 21.8
    assert "taux_de_marge" not in equipe._chiffres_de_reference(df[["categorie", "montant_total_fcfa"]])
