"""End-to-end demo on REAL road data: rich vault data + exported road layer.

Builds the rich NW demo set, replaces its haversine fixture matrices with
real directed-graph matrices (snapped pairs; fixture rows kept as fallback
for unsnapped points), installs `reseau.graphml` + `chemins.json` (UI
road-following itineraries), then runs M1 -> weekly M2(root) -> M3 -> M4 ->
M5 (**graph filter ON**) -> shared r3_loop -> M6 with catalogue/coherence
checks. Run-dir layout matches the R1 UI (`runs/<name>`), so the map in
`app/main.py` (and `dashboard/app.py`) draws actual road paths.

    python scripts/run_road_demo.py --data-dir runs/road_demo_rich --weeks 3
"""
from __future__ import annotations

import argparse
import importlib.util
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "tests"),
                str(ROOT / "module6_tarification"), str(ROOT / "scenarios")]


def _load_cycle():
    spec = importlib.util.spec_from_file_location(
        "run_demo_cycle", ROOT / "scripts" / "run_demo_cycle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


EXTRA_HUBS = {  # fixed first placements (NW towns inside pilot_nw bbox)
    "H06": ("Tabarka", 36.954, 8.758, 10),
    "H07": ("Fernana", 36.651, 8.648, 180),
    "H08": ("Bousalem", 36.614, 8.977, 120),
}


def _extra_placements(n_extra: int, seed: int, existing_coords: dict) -> list[tuple]:
    """Fixed towns first, then seeded random placements (min separation, on land)."""
    import random as _random

    from data_regions import clamp_on_land

    placements = [(hid, nom, la, lo) for hid, (nom, la, lo, _a) in EXTRA_HUBS.items()]
    rng = _random.Random(seed)
    taken = list(existing_coords.values())
    hub_nums = [int(i[1:]) for i in existing_coords if len(i) > 1 and i[0] == "H" and i[1:].isdigit()]
    hub_nums += [int(p[0][1:]) for p in placements]
    next_num = (max(hub_nums) + 1) if hub_nums else 6
    attempts = 0
    while len(placements) < n_extra and attempts < 300:
        attempts += 1
        lat, lon = clamp_on_land(rng.uniform(36.25, 36.95), rng.uniform(8.45, 9.15))
        if any(abs(lat - a) < 0.03 and abs(lon - b) < 0.03 for a, b in taken):
            continue
        hid = f"H{next_num:02d}"
        next_num += 1
        placements.append((hid, f"Candidate {hid}", round(lat, 5), round(lon, 5)))
        taken.append((lat, lon))
    return placements[:n_extra]


def add_extra_candidate_sites(d: Path, n_extra: int = 3, seed: int = 7) -> None:
    """Append candidate-only hubs (points + sites + haversine matrix rows).

    Placements: the fixed NW towns first, then seeded random placements inside
    the pilot bbox (on land, min separation). Existing producers/clients keep
    their fixture matrix rows; pairs involving a new hub get haversine rows
    (climb 0: no elevation data). M1 remains free to not open them — they exist
    so the map shows every candidate the optimiser could have chosen.
    """
    import data_gen

    if n_extra <= 0:
        return
    pts = pd.read_csv(d / "points.csv")
    have = set(pts["point_id"].astype(str))
    existing_coords = {str(r.point_id): (float(r.lat), float(r.lon))
                       for r in pts.itertuples(index=False)}
    placements = _extra_placements(n_extra, seed, existing_coords)
    placed_ids = {p[0] for p in placements}
    new_rows = [[hid, "hub", "", nom, la, lo, "", "", 480, 1080, 0, "1;2;3;4;5;6"]
                for hid, nom, la, lo in placements if hid not in have]
    if new_rows:
        pts = pd.concat([pts, pd.DataFrame(new_rows, columns=pts.columns)], ignore_index=True)
        pts.to_csv(d / "points.csv", index=False)

    sites = pd.read_csv(d / "sites_hubs.csv")
    have_hubs = set(sites["hub_id"].astype(str))
    srows = []
    for hid, *_rest in placements:
        if hid in have_hubs:
            continue
        for opt, capex, opex, stock, trait in (("retrofit", 35000, 3000, 3500, 400),
                                               ("neuf_petit", 85000, 4500, 5000, 650)):
            srows.append([hid, opt, round(capex * 0.35), round(opex * 0.35), stock, trait,
                          1, 1, 1, 20, 8.0, 0, 800, 0, 0, 200, 1])
    if srows:
        pd.concat([sites, pd.DataFrame(srows, columns=sites.columns)],
                  ignore_index=True).to_csv(d / "sites_hubs.csv", index=False)

    mat = pd.read_csv(d / "matrices.csv")
    have_pairs = {(str(a), str(b), str(c)) for a, b, c in
                  zip(mat["from_id"], mat["to_id"], mat["type_vehicule"])}
    coords = {str(r.point_id): (float(r.lat), float(r.lon)) for r in pts.itertuples(index=False)}
    mrows = []
    for hid, _nom, _la, _lo in placements:
        for other, cb in coords.items():
            if other == hid:
                continue
            if other in placed_ids and hid > other:
                continue  # both directions already added from the smaller hub id
            for a, b in ((hid, other), (other, hid)):
                km = data_gen._km(coords[a], coords[b])
                for vt, speed in (("camionnette", 55 if km > 25 else 40), ("4x4", 32)):
                    if (a, b, vt) not in have_pairs:
                        mrows.append([a, b, vt, round(km, 3), round(km / speed * 60, 1), 0.0, 0.0, 1])
    if mrows:
        pd.concat([mat, pd.DataFrame(mrows, columns=mat.columns)],
                  ignore_index=True).to_csv(d / "matrices.csv", index=False)


def install_real_roads(d: Path, graph: str | Path, rcyc) -> dict:
    """Export the road layer for d/points.csv and merge matrices into d."""
    from projetro.preprocessing.vault_road_export import export_road_layer

    tmp = d / "_road_export"
    report = export_road_layer(d / "points.csv", graph, tmp)
    fixture = rcyc.read(d, "matrices.csv")
    real = pd.read_csv(tmp / "matrices.csv")
    key = ["from_id", "to_id", "type_vehicule"]
    real_idx = real.set_index(key)
    merged = fixture.copy()
    for col in ("km", "minutes", "montee_m", "descente_m", "accessible"):
        merged[col] = merged[col].astype(str)
    replaced = 0
    for idx, r in merged.iterrows():
        k = (str(r["from_id"]), str(r["to_id"]), str(r["type_vehicule"]))
        if k in real_idx.index:
            src = real_idx.loc[k]
            for col in ("km", "minutes", "montee_m", "descente_m", "accessible"):
                merged.loc[idx, col] = str(src[col])
            replaced += 1
    merged.to_csv(d / "matrices.csv", index=False)
    for name in ("reseau.graphml", "chemins.json"):
        shutil.copy2(tmp / name, d / name)
    report["matrix_rows_replaced_by_road_graph"] = replaced
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--graph", default=str(ROOT / "data" / "processed" / "tiles" / "pilot_nw.graphml"))
    ap.add_argument("--weeks", type=int, default=3)
    ap.add_argument("--max-snap-m", type=float, default=5000.0)
    ap.add_argument("--extra-hubs", type=int, default=3,
                    help="candidate-only hubs to add (fixed towns first, then seeded "
                         "random placements); 0 disables")
    ap.add_argument("--seed", type=int, default=7, help="seed for random placements")
    ap.add_argument("--open-hubs", type=int, default=None,
                    help="override parametres n_max_hubs (max opened hubs in M1)")
    a = ap.parse_args(argv)

    d = Path(a.data_dir)
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)

    rcyc = _load_cycle()
    import data_gen
    from projetro.m1.vault_io import run_M1
    from m2_affectation import run_M2
    from m3_stock_tampon import run_M3
    from m4_flux_canaux import run_M4
    from m5.run_M5 import run_M5
    from src.m6_tarification import run_M6

    data_gen.build_rich(d)
    if a.extra_hubs > 0:
        add_extra_candidate_sites(d, n_extra=a.extra_hubs, seed=a.seed)
    if a.open_hubs is not None:
        par = rcyc.read(d, "parametres.csv")
        par.loc[par["cle"] == "n_max_hubs", "valeur"] = str(a.open_hubs)
        par.to_csv(d / "parametres.csv", index=False)
    road_report = install_real_roads(d, a.graph, rcyc)
    print(f"road layer: snapped {len(road_report['snapped'])}/{road_report['points']} points, "
          f"unsnapped={road_report['unsnapped']}, "
          f"matrices replaced={road_report['matrix_rows_replaced_by_road_graph']}, "
          f"reseau {road_report['reseau_nodes']} nodes / {road_report['reseau_edges']} edges")

    cat, problems = rcyc.catalogue_columns(), []
    rep = run_M1(str(d))
    print("M1", rep["status_name"],
          [(h["hub_id"], h["build_option"]) for h in rep["solution"]["hubs_open"]])
    rcyc.check_files(d, ["hubs.csv", "affectation_productrices.csv",
                         "affectation_zones.csv"], cat, "M1 out", problems)
    rcyc.r2_init_week1(d)

    steps = [
        ("M2", lambda t: run_M2(t, d),
         ["commandes.csv", "offres.csv", "grades.csv", "quotas.csv", "stock_hubs.csv",
          "couts_collecte.csv", "couts_livraison.csv", "couts_navette.csv", "hubs.csv"],
         ["affectations_M2.csv", "offre_restante.csv", "quota_restant.csv",
          "non_servis_M2.csv", "kpi_M2.csv"]),
        ("M3", lambda t: run_M3(t, d),
         ["offre_restante.csv", "quota_restant.csv", "affectations_M2.csv",
          "stock_hubs.csv", "demande_attendue.csv", "couts_collecte.csv"],
         ["transferts_M3.csv", "stock_hubs.csv", "stock_peremption.csv", "kpi_M3.csv"]),
        ("M4", lambda t: run_M4(t, d),
         ["affectations_M2.csv", "transferts_M3.csv", "commandes.csv", "canaux.csv",
          "flotte.csv", "matrices.csv", "couts_navette.csv"],
         ["points_M4.csv", "troncons_M4.csv", "canaux_externes.csv", "non_servis_M4.csv",
          "prix_ombre.csv", "kpi_M4.csv"]),
        # graph filter ON: reseau.graphml (real roads) drives M5 candidate links
        ("M5", lambda t: run_M5(t, str(d), sans_filtre=False),
         ["points_M4.csv", "points.csv", "flotte.csv", "matrices.csv"],
         ["tournees.csv", "non_servis_M5.csv", "cout_reel_points.csv", "kpi_M5.csv"]),
    ]
    crashed = False
    for t in range(1, a.weeks + 1):
        rcyc.r2_week(d, t)
        for name, fn, ins, outs in steps:
            rcyc.check_files(d, ins, cat, f"week {t} {name} in", problems)
            try:
                fn(t)
            except Exception as e:
                problems.append(f"week {t} {name} CRASH: {type(e).__name__}: {e}")
                crashed = True
                break
            rcyc.check_files(d, outs, cat, f"week {t} {name} out", problems)
            print(f"week {t} {name} ok")
        if crashed:
            break
        try:
            rcyc.r3_loop(d, t, lambda tt: run_M4(tt, d),
                         lambda tt: run_M5(tt, str(d), sans_filtre=False))
        except Exception as e:
            problems.append(f"week {t} R3 loop CRASH: {type(e).__name__}: {e}")
            break
        print(f"week {t} feedback M4/M5 ok")
        rcyc.check_files(d, ["commandes.csv", "canaux_externes.csv",
                             "cout_reel_points.csv", "stock_hubs.csv",
                             "stock_peremption.csv", "niveaux_prix.csv",
                             "reponse_frais.csv", "reponse_remise.csv",
                             "calendrier.csv"], cat, f"week {t} M6 in", problems)
        try:
            run_M6(t, d)
        except Exception as e:
            problems.append(f"week {t} M6 CRASH: {type(e).__name__}: {e}")
            break
        print(f"week {t} M6 ok")
        rcyc.coherence(d, t, problems)

    print("road report:", {k: road_report[k] for k in
                           ("reachable", "unsnapped", "reseau_nodes", "reseau_edges")})
    print("\nPROBLEMS:" if problems else "\nno contract problem")
    print("\n".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
