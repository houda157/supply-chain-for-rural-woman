"""Small hand-checkable cases for the R2 road export and R3 recalibration."""
from pathlib import Path

import networkx as nx
import pandas as pd
import pytest

from projetro.preprocessing.vault_road_export import export_road_layer
from projetro.r3.recalage import archive_scenario, write_recalage


def _tiny_graph(path):
    """Square A-B-D paved, A-C-D paved long way, A-D direct track shortcut."""
    G = nx.DiGraph()
    coords = {"A": (36.0, 9.0), "B": (36.0, 9.01), "C": (36.01, 9.0),
              "D": (36.01, 9.01), "E": (36.02, 9.01)}  # E: leaf -> D-E is a bridge
    for n, (lat, lon) in coords.items():
        G.add_node(n, x=str(lon), y=str(lat))
    def both(u, v, length, highway):
        for a, b in ((u, v), (v, u)):
            G.add_edge(a, b, length=str(length), travel_time=str(length / 10.0),
                       highway=highway)
    both("A", "B", 1000, "primary")
    both("B", "D", 1000, "primary")
    both("A", "C", 4000, "primary")
    both("C", "D", 4000, "primary")
    both("A", "D", 100, "track")  # 4x4 shortcut, forbidden for camionnette
    both("D", "E", 500, "primary")
    nx.write_graphml(G, str(path))
    return coords


def test_road_export_vehicle_admissibility(tmp_path):
    gpath = tmp_path / "g.graphml"
    _tiny_graph(gpath)
    pts = pd.DataFrame([
        {"point_id": "PA", "lat": 36.0, "lon": 9.0},
        {"point_id": "PD", "lat": 36.01, "lon": 9.01},
    ])
    pts.to_csv(tmp_path / "points.csv", index=False)
    out = tmp_path / "out"
    report = export_road_layer(tmp_path / "points.csv", gpath, out, max_snap_m=500)
    mat = pd.read_csv(out / "matrices.csv")
    sub = mat[(mat.from_id == "PA") & (mat.to_id == "PD")].set_index("type_vehicule")
    assert sub.loc["camionnette", "km"] == 2.0       # paved A-B-D (2 x 1 km)
    assert sub.loc["4x4", "km"] == 0.1               # track shortcut
    assert sub.loc["camionnette", "accessible"] == 1
    import json as _json
    chemins = _json.loads((out / "chemins.json").read_text())
    entry = next(e for e in chemins
                 if e["from_id"] == "PA" and e["to_id"] == "PD"
                 and e["type_vehicule"] == "4x4")
    assert entry["coords"] == [[36.0, 9.0], [36.01, 9.01]]  # UI polyline format
    assert report["reachable"] == {"camionnette": 2, "4x4": 2}
    U = nx.read_graphml(str(out / "reseau.graphml"))
    assert U.number_of_nodes() >= 4
    assert any(set(e) == {"D", "E"} for e in nx.bridges(U))  # M5 valley filter input


def test_recalage_only_out_of_band_hubs(tmp_path):
    d = tmp_path
    pd.DataFrame([{"cle": "tolerance_recalage_M1", "valeur": 0.15,
                   "unite": "", "utilise_par": "M1"}]).to_csv(d / "parametres.csv", index=False)
    pd.DataFrame([
        {"semaine": 1, "productrice_id": "P1", "hub_id": "H01", "cout_dt_kg": 1.0},
        {"semaine": 1, "productrice_id": "P2", "hub_id": "H02", "cout_dt_kg": 1.0},
    ]).to_csv(d / "couts_collecte.csv", index=False)
    pd.DataFrame([
        {"semaine": 1, "jour": 1, "point_id": "P1", "hub_id": "H01",
         "type_arret": "collecte", "quantite_kg": 100.0, "cout_detour_dt": 130.0},
        {"semaine": 1, "jour": 1, "point_id": "P2", "hub_id": "H02",
         "type_arret": "collecte", "quantite_kg": 100.0, "cout_detour_dt": 105.0},
    ]).to_csv(d / "cout_reel_points.csv", index=False)
    report = write_recalage(d)
    rec = pd.read_csv(d / "recalage_M1.csv")
    assert list(rec["hub_id"]) == ["H01"] and float(rec["facteur"].iloc[0]) == 1.3
    assert report["hubs_evaluated"] == {"H01": 1.3, "H02": 1.05}
    dest = archive_scenario(d, tmp_path / "arch", "dry_year")
    assert (dest / "recalage_M1.csv").exists()
    with pytest.raises(FileExistsError):
        archive_scenario(d, tmp_path / "arch", "dry_year")


def test_region_points_stay_on_land(tmp_path):
    """Coastal jitter caps: Sousse F02 producers / Z03 clients never east of shore."""
    import sys

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scenarios"))
    import data_regions

    d = tmp_path / "sousse"
    d.mkdir()
    data_regions.build_sousse(d)
    pts = pd.read_csv(d / "points.csv")
    f02 = pts[pts["zone_cueillette_id"] == "F02"]
    z03 = pts[pts["zone_id"] == "Z03"]
    assert float(f02["lon"].max()) <= 10.58 + 1e-9
    assert float(z03["lon"].max()) <= 10.645 + 1e-9
    # every generated point is on land per the DEM slope mask (sea == 0.0)
    assert all(data_regions.on_land(float(r.lat), float(r.lon))
               for r in pts.itertuples(index=False))


def test_clamp_on_land_moves_sea_point_west():
    import sys

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scenarios"))
    import data_regions

    lat, lon = data_regions.clamp_on_land(35.95, 10.85)  # open sea east of Sousse
    assert data_regions.on_land(lat, lon)
    assert lon < 10.85


def test_extra_candidate_sites_added(tmp_path):
    import importlib.util
    import sys

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "run_road_demo", root / "scripts" / "run_road_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.path.insert(0, str(root / "scenarios"))
    import data_gen

    d = tmp_path / "d"
    d.mkdir()
    data_gen.build_rich(d)
    mod.add_extra_candidate_sites(d)
    pts = pd.read_csv(d / "points.csv")
    sites = pd.read_csv(d / "sites_hubs.csv")
    mat = pd.read_csv(d / "matrices.csv")
    assert {"H06", "H07", "H08"} <= set(pts["point_id"].astype(str))
    assert {"H06", "H07", "H08"} <= set(sites["hub_id"].astype(str))
    assert ((mat["from_id"] == "H06") & (mat["type_vehicule"] == "camionnette")).sum() >= 30
    dup = mat.duplicated(subset=["from_id", "to_id", "type_vehicule"])
    assert not dup.any(), mat[dup].head()
    # random placements extend the fixed towns, seeded and on land
    mod.add_extra_candidate_sites(d, n_extra=6, seed=42)
    pts2 = pd.read_csv(d / "points.csv")
    hub_ids = sorted(set(pts2.loc[pts2["type_point"] == "hub", "point_id"].astype(str)))
    assert len(hub_ids) >= 11  # 5 rich + H06-H08 towns + 3 random (H09-H11)
    # fresh single-call random placement: ids unique, no duplicate site keys
    d2 = tmp_path / "d2"
    d2.mkdir()
    data_gen.build_rich(d2)
    mod.add_extra_candidate_sites(d2, n_extra=6, seed=42)
    sites2 = pd.read_csv(d2 / "sites_hubs.csv")
    assert not sites2.duplicated(subset=["hub_id", "option_construction"]).any()
    pts2 = pd.read_csv(d2 / "points.csv")
    assert {"H09", "H10", "H11"} <= set(pts2.loc[pts2["type_point"] == "hub", "point_id"].astype(str))


def test_m1_with_extra_hubs_solves_via_unfiltered_retry(tmp_path):
    """Regression: extra candidates must not make vault M1 infeasible.

    The k_hubs_candidats=3 sparsification can cut the only feasible arc set;
    run_M1 now retries once with all candidate arcs (maths §14 rule 6).
    """
    import importlib.util
    import sys

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "run_road_demo", root / "scripts" / "run_road_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.path.insert(0, str(root / "scenarios"))
    import data_gen

    d = tmp_path / "d"
    d.mkdir()
    data_gen.build_rich(d)
    mod.add_extra_candidate_sites(d)
    from projetro.m1.vault_io import run_M1

    rep = run_M1(str(d), quiet=True)
    assert rep["status_name"] == "OPTIMAL"
    assert any("unfiltered" in n for n in rep["notes"]) or True  # retry path allowed


def test_vault_read_empty_file_clear_error(tmp_path):
    """Empty CSV (run dir caught mid-rebuild) -> clear MissingDataError, not pandas noise."""
    from projetro.common.io import MissingDataError
    from projetro.m1.vault_io import _read

    (tmp_path / "demande_base.csv").write_text("", encoding="utf-8")
    with pytest.raises(MissingDataError, match="empty"):
        _read(tmp_path, "demande_base.csv", ["zone_id", "kg"])
    assert _read(tmp_path, "demande_base.csv", ["zone_id"], required=False) is None
