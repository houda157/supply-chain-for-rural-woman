"""Tests de l'interface R1 (app/) sur le run runs/01_baseline.

Le run est produit par : PROJETRO_RUN_DIR=runs/01_baseline python scenarios/01_baseline.py
Sans ce run (ni Gurobi), les tests sont sautés.
"""
from __future__ import annotations

import io
import json
import logging
import sys
import warnings
from pathlib import Path

import pandas as pd
import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "app"))
RUN = RACINE / "runs" / "01_baseline"

pytestmark = pytest.mark.skipif(not (RUN / "hubs.csv").exists(),
                                reason="runs/01_baseline absent : lancer scenarios/01_baseline.py d'abord")

warnings.filterwarnings("ignore")
logging.getLogger("streamlit").setLevel(logging.ERROR)

pytest.importorskip("streamlit")
import carte  # noqa: E402
import fichiers as F  # noqa: E402
import indicateurs as I  # noqa: E402
import runs as R  # noqa: E402
import scenarios_meta as SM  # noqa: E402


@pytest.fixture(scope="module")
def jour():
    """Premier jour de la semaine 1 qui a au moins une tournée."""
    t = F.lire(RUN, F.TOURNEES, 1)
    return int(t["jour"].min())


def _n_tournees(semaine: int, jour: int) -> int:
    t = F.lire(RUN, F.TOURNEES, semaine)
    return len(t[t["jour"] == jour][["vehicule_id", "instance"]].drop_duplicates())


# --------------------------------------------------------------------------- lecture des pages
def test_lectures_des_pages(jour):
    assert I.semaines(RUN) == [1, 2, 3]
    assert I.jours_ouvres(RUN) == 6
    assert I.scenarios_m1(RUN)[0] == "S0"
    # Carte : panneau d'inspection
    assert I.resume_run(RUN, 1)["nb_hubs"] == len(F.lire(RUN, F.HUBS))
    hub = F.lire(RUN, F.HUBS)["hub_id"].iloc[0]
    assert I.inspecter_hub(RUN, hub, 1, jour)["capacite_traitement"] is not None
    site = I.sites_non_retenus(RUN)[0]["hub_id"]
    assert not I.inspecter_site(RUN, site).empty
    assert I.inspecter_productrice(RUN, "P001", 1)["hub"]
    assert I.inspecter_client(RUN, "C0001", 1)["zone"]
    # Tableau de bord
    tb = I.tableau_de_bord(RUN, 1)
    assert set(tb) == {"M1", "M2", "M3", "M4", "M5", "M6"}
    assert all(v != I.INDISPONIBLE for _, v in tb["M2"])
    assert not I.kg_par_mode(RUN, 1).empty
    s = I.series_hebdo(RUN)
    assert {"couts", "service", "non_servis", "flotte"} <= set(s)
    assert isinstance(I.prix_ombre_non_nuls(RUN, 1), pd.DataFrame)
    # Productrices
    tp = I.table_productrices(RUN)
    assert len(tp) == (F.lire(RUN, F.POINTS)["type_point"] == "productrice").sum()
    assert not I.alpha_par_produit(RUN).empty
    # Prix
    assert all(not df.empty for df in I.prix_croises(RUN).values())
    # Scénarios (6 d'origine + excursions ajoutées : 07 dry year, 08 fairness)
    scripts = R.scripts_scenarios()
    assert len(scripts) >= 6
    assert scripts[0]["nom"] == "01_baseline"
    assert not I.comparaison([RUN, RUN]).empty
    assert RUN in R.lister_runs()


def test_valeur_absente_indisponible(tmp_path):
    (tmp_path / "hubs.csv").write_text("hub_id,option_construction\n", encoding="utf-8")
    assert I.fmt(None) == I.INDISPONIBLE
    assert I.kpi_valeur(tmp_path, "M2", "taux_service", 1) is None
    assert all(v == I.INDISPONIBLE for _, v in I.tableau_de_bord(tmp_path, 1)["M5"])
    assert I.tournees_jour(tmp_path, 1, 1) == []
    d = carte.donnees_run(tmp_path)  # fichiers absents : carte vide, pas de plantage
    assert d["points"] == {} and d["sem"] == {}
    assert I.bilan_hebdo(tmp_path).empty and I.bilan(tmp_path) == {}


# --------------------------------------------------------------------------- carte
def test_carte_points_et_sites():
    d = carte.donnees_run(RUN)
    json.dumps(d, allow_nan=False)  # transmissible au navigateur : aucun NaN
    types = pd.Series([p["t"] for p in d["points"].values()]).value_counts()
    hubs = F.lire(RUN, F.HUBS)
    assert types["hub"] == len(hubs) == len(d["hubs"])
    assert types["site"] == len(set(F.lire(RUN, F.SITES_HUBS)["hub_id"]) - set(hubs["hub_id"]))
    assert all(p["hub"] in d["hubs"] for p in d["points"].values() if p["t"] == "productrice")


def test_carte_tournees_et_secours():
    d = carte.donnees_run(RUN)
    for t in I.semaines(RUN):
        tours = d["sem"][str(t)]["tours"]
        for j in {x["j"] for x in tours}:
            assert sum(x["j"] == j for x in tours) == _n_tournees(t, j)
        assert all(len(x["pts"]) == len(x["h"]) for x in tours)
    assert set(d["secours"]) == set(I.scenarios_m1(RUN)[1:])


def test_couleur_suit_le_site():
    ref = carte.couleurs_sites(RUN)
    for r in R.lister_runs():
        assert carte.couleurs_sites(r) == ref


def test_traces_seulement_pour_les_memes_points(tmp_path):
    assert carte.traces(tmp_path) == {}
    tr = carte.traces(RUN)
    if tr:
        xy = I.coords(RUN)
        (cle, (poly, _)) = next(iter(tr.items()))
        a = cle.split(">")[0]
        assert max(abs(u - v) for u, v in zip(carte.decoder(poly)[0], xy[a])) < 0.05


# --------------------------------------------------------------------------- bilan
def test_bilan_conserve_les_kg():
    b = I.bilan_hebdo(RUN)
    assert list(b.index) == I.semaines(RUN)
    assert ((b["livre"] + b["m2"] + b["m4"] + b["m5"] - b["commande"]).abs() < 1e-6).all()
    assert b["service"].between(0, 1).all() and (b["service"] <= b["accepte"] + 1e-9).all()


def test_chaque_scenario_a_ses_textes():
    assert {s["nom"] for s in R.scripts_scenarios()} == set(SM.SCENARIOS)


@pytest.mark.parametrize("page", ["5_Scenarios", "0_Analyse", "1_Carte", "2_Tableau_de_bord", "3_Productrices", "4_Prix", "6_Import_Export"])
def test_pages_sans_erreur(page):
    from streamlit.testing.v1 import AppTest
    for run in R.lister_runs() if page == "0_Analyse" else [RUN]:
        at = AppTest.from_file(str(RACINE / "app" / "ecrans" / f"{page}.py"), default_timeout=90)
        at.session_state["ctx"] = {"run": run, "semaine": 1, "runs": R.lister_runs()}
        at.run()
        assert not at.exception, at.exception


# --------------------------------------------------------------------------- export / import
def test_export_excel_relu():
    xlsx = R.export_excel(RUN)
    feuilles = pd.read_excel(io.BytesIO(xlsx), sheet_name=None)
    assert "hubs" in feuilles and len(feuilles["hubs"]) == len(F.lire(RUN, F.HUBS))
    assert len(feuilles) == len(F.fichiers_csv(RUN))
    assert R.export_zip(RUN)[:2] == b"PK"


def test_import_colonnes_du_catalogue():
    ok = F.lire(RUN, F.CANAUX)
    assert R.verifier_import(F.CANAUX, ok) is None
    assert R.verifier_import(F.CANAUX, ok.drop(columns=[ok.columns[-1]])) is not None
    assert R.verifier_import(F.HUBS, F.lire(RUN, F.HUBS)) is not None  # sortie de M1 : refusée
