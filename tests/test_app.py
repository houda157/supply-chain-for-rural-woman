"""Tests de l'interface R1 (app/) sur le run runs/01_baseline.

Le run est produit par : PROJETRO_RUN_DIR=runs/01_baseline python scenarios/01_baseline.py
Sans ce run (ni Gurobi), les tests sont sautés.
"""
from __future__ import annotations

import io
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

folium = pytest.importorskip("folium")
import carte  # noqa: E402
import fichiers as F  # noqa: E402
import indicateurs as I  # noqa: E402
import runs as R  # noqa: E402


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
    m = carte.construire(tmp_path, 1, 1)  # fichiers absents : carte vide, pas de plantage
    assert all(fg.nb_objets == 0 for fg in m.couches.values())


# --------------------------------------------------------------------------- carte
def test_carte_couches_et_comptes(jour):
    m = carte.construire(RUN, semaine=1, jour=jour)
    assert isinstance(m, folium.Map)
    assert set(m.couches) == set(carte.COUCHES)
    fgs = [c for c in m._children.values() if isinstance(c, folium.FeatureGroup)]
    assert {fg.layer_name for fg in fgs} == set(carte.COUCHES)
    assert any(isinstance(c, folium.LayerControl) for c in m._children.values())

    hubs = F.lire(RUN, F.HUBS)
    fg = m.couches["Hubs ouverts"]
    assert fg.nb_objets == len(hubs)
    etiquettes = [c for c in fg._children.values() if type(c) is folium.Marker]  # étiquettes DivIcon
    assert len(etiquettes) == len(hubs)

    sites = F.lire(RUN, F.SITES_HUBS)
    n_non_retenus = len(set(sites["hub_id"]) - set(hubs["hub_id"]))
    fg = m.couches["Sites candidats non retenus"]
    assert fg.nb_objets == n_non_retenus
    assert len([c for c in fg._children.values() if isinstance(c, folium.CircleMarker)]) == n_non_retenus

    fg = m.couches["Tournées du jour"]
    n = _n_tournees(1, jour)
    assert n > 0
    assert fg.nb_objets == n
    assert len([c for c in fg._children.values() if isinstance(c, folium.PolyLine)]) == n

    m.get_root().render()  # HTML complet sans erreur


def test_scenario_secours_et_clic(jour):
    sc = [s for s in I.scenarios_m1(RUN) if s != "S0"]
    if sc:
        m = carte.construire(RUN, 1, jour, sc[0])
        assert m.couches["Scénario de secours M1"].nb_objets > 0
        assert m.couches["Scénario de secours M1"].show
    hub = F.lire(RUN, F.HUBS)["hub_id"].iloc[0]
    assert carte.identifier(RUN, {"last_object_clicked_tooltip": f"{hub} · x"}) == ("hub", hub)
    assert carte.identifier(RUN, {"last_object_clicked_tooltip": "P001 · x"}) == ("productrice", "P001")
    assert carte.identifier(RUN, {"last_object_clicked_tooltip": "Tournée V02 · collecte"}) is None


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
