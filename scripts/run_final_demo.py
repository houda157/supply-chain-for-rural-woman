"""Final unified demo: canonical package M2 bridged into the vault M1->M6 cycle.

One coherent pipeline on the vault file contract (the only working M1->M6
chain), with the maths-exact package M2 as the single allocator:

    fixture -> vault M1 (package solver core) -> weekly R2 stand-in
    -> package M2 (canonical, lexicographic, s_max=0.40) --bridge--> vault files
    -> M3 -> M4 -> M5 -> [feedback: couts_corriges + interdits_flotte -> M4 -> M5]
    -> stock correction 4c -> M6 -> next week

Every module input/output CSV is validated against the vault catalogue and
cross-module conservation is checked weekly (reusing run_demo_cycle.py).
Sizing (--weeks / --scale) keeps every Gurobi model far below the restricted
academic license cap (~2,000 vars/constraints); the fixture data set is fixed,
so size grows through weeks and kg volumes (individual orders), not new stops.

    python scripts/run_final_demo.py --data-dir data/demo_final --weeks 3
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "tests"),
                str(ROOT / "module6_tarification")]


def _load_cycle():
    spec = importlib.util.spec_from_file_location(
        "run_demo_cycle", ROOT / "scripts" / "run_demo_cycle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------- #
# fixture scaling / parameter unification
# --------------------------------------------------------------------------- #
def scale_and_extend(d: Path, weeks: int, scale: float) -> None:
    """Scale kg quantities and extend weekly files beyond the fixture horizon."""
    for name, col in (("offres.csv", "kg_declares"),
                      ("demande_base.csv", "kg"),
                      ("quotas.csv", "quota_kg")):
        df = pd.read_csv(d / name)
        df[col] = (df[col].astype(float) * float(scale)).round(4)
        maxw = int(df["semaine"].max())
        if weeks > maxw:
            tail = df[df["semaine"] == maxw]
            extra = pd.concat(
                [tail.assign(semaine=t) for t in range(maxw + 1, weeks + 1)],
                ignore_index=True)
            df = pd.concat([df, extra], ignore_index=True)
        df.to_csv(d / name, index=False)


def unify_parametres(d: Path, rcyc) -> dict:
    """One parameter source: canonical package-M2 defaults win via the bridge."""
    from projetro.common.bridge import (
        canonical_params_to_vault_rows, vault_params_to_canonical)

    par = rcyc.read(d, "parametres.csv")
    have = {r.cle: float(r.valeur) for r in par.itertuples()}
    canon, _warns = vault_params_to_canonical(
        {k: have[k] for k in ("s_max", "penalite_non_servi_dt_kg",
                              "lambda_equite_dt", "alpha_max") if k in have})
    rows, _ = canonical_params_to_vault_rows({
        "s_max": 0.40, "mode": "lexicographic",
        "unserved_penalty_tnd_per_kg": canon["unserved_penalty_tnd_per_kg"]})
    by_cle = {r["cle"]: r for r in par.to_dict("records")}
    for r in rows:
        by_cle[r["cle"]] = {"cle": r["cle"], "valeur": r["valeur"],
                            "unite": "", "utilise_par": "bridge"}
    cols = list(par.columns)
    pd.DataFrame(list(by_cle.values()), columns=cols).to_csv(
        d / "parametres.csv", index=False)
    return {r["cle"]: float(r["valeur"]) for r in by_cle.values()}


CANONICAL_PARAMS: dict = {}


def apply_parameters_file(d: Path, params_path: Path, rcyc) -> dict:
    """config/parameters.json is the single parameter source for the demo.

    ``vault_shared`` values overwrite/add parametres.csv rows; the
    ``canonical_m2`` section then wins for s_max / penalty / fairness keys
    (mirrored back into parametres.csv) and is returned for package M2.
    """
    cfg = json.loads(Path(params_path).read_text(encoding="utf-8"))
    par = rcyc.read(d, "parametres.csv")
    cols = list(par.columns)
    by_cle = {str(r["cle"]): {str(k): r[k] for k in cols}
              for r in par.to_dict("records")}

    def _set(cle, value, who):
        if cle in by_cle:
            by_cle[cle]["valeur"] = value
        else:
            row = {"cle": cle, "valeur": value, "unite": "", "utilise_par": who}
            by_cle[cle] = {c: row.get(c, "") for c in cols}

    for cle, entry in (cfg.get("vault_shared") or {}).items():
        _set(str(cle), entry["value"], "parameters.json")
    canon = {}
    for cle, entry in (cfg.get("canonical_m2") or {}).items():
        canon[str(cle)] = entry["value"]
    if canon:
        _set("s_max", float(canon.get("s_max", 0.40)), "parameters.json")
        _set("penalite_non_servi_dt_kg",
             float(canon.get("unserved_penalty_tnd_per_kg", 5.0)), "parameters.json")
        _set("alpha_max", float(canon.get("alpha_max", 1.0)), "parameters.json")
        lam = float(canon.get("lam_eq", 1.0)) \
            if str(canon.get("mode", "lexicographic")) == "weighted" else 0.0
        _set("lambda_equite_dt", lam, "parameters.json")
    pd.DataFrame(list(by_cle.values()), columns=cols).to_csv(
        d / "parametres.csv", index=False)
    CANONICAL_PARAMS.clear()
    CANONICAL_PARAMS.update(canon)
    return canon


# --------------------------------------------------------------------------- #
# package M2 (canonical) -> vault files, one week at a time
# --------------------------------------------------------------------------- #
def run_package_m2_week(d: Path, t: int, week_map, rcyc) -> dict:
    from projetro.common.bridge import (
        canonical_solution_to_vault_files, vault_commandes_to_canonical,
        vault_couts_to_alloc_cost, vault_offres_to_canonical,
        vault_quotas_to_canonical)
    from projetro.m2.inputs import M2Inputs
    from projetro.m2.model import solve_m2

    def wk(name):
        df = rcyc.read(d, name)
        return df[df["semaine"].astype(int) == t] if "semaine" in df.columns else df

    offres_t = wk("offres.csv")
    offers, grades = vault_offres_to_canonical(offres_t, rcyc.read(d, "grades.csv"), week_map)
    points = rcyc.read(d, "points.csv").set_index("point_id")
    producer_zone = {str(p): str(points.loc[p, "zone_cueillette_id"])
                     for p in points.index if points.loc[p, "type_point"] == "productrice"}
    producer_hub = {str(r.productrice_id): str(r.hub_id)
                    for r in rcyc.read(d, "affectation_productrices.csv").itertuples()}
    produits = rcyc.read(d, "produits.csv").set_index("produit_id")
    price_by_product = {str(k): float(v) for k, v in
                        produits["prix_catalogue_dt_kg"].items()} \
        if "prix_catalogue_dt_kg" in produits.columns else {}
    orders = vault_commandes_to_canonical(
        wk("commandes.csv"), week_map, price_by_product=price_by_product)
    quota = vault_quotas_to_canonical(
        wk("quotas.csv"), week_map, offers=offers, producer_zone=producer_zone)
    alloc_cost = vault_couts_to_alloc_cost(wk("couts_collecte.csv"), week_map, offers.keys())
    par = {r.cle: float(r.valeur) for r in rcyc.read(d, "parametres.csv").itertuples()}
    iso = week_map.to_week(t)
    canon = globals().get("CANONICAL_PARAMS", {})
    inp = M2Inputs(
        offers=offers, orders=orders, producer_zone=producer_zone,
        producer_hub=producer_hub, grades=grades, alloc_cost=alloc_cost,
        quota=quota,
        open_hubs=set(rcyc.read(d, "hubs.csv")["hub_id"].astype(str)),
        periods=[iso],
        params={"s_max": float(canon.get("s_max", par.get("s_max", 0.40))),
                "mode": str(canon.get("mode", "lexicographic")),
                "unserved_penalty_tnd_per_kg": par.get("penalite_non_servi_dt_kg", 5.0)},
        meta={"kind": "final_demo", "week": t})
    report = solve_m2(inp, mode=str(canon.get("mode", "lexicographic")))
    if report.get("solution") is None:
        raise RuntimeError(f"final demo M2 week {t}: no solution ({report.get('status_name')})")
    files = canonical_solution_to_vault_files(
        {**report["solution"], "_math": report["math_check"]}, inp, week_map,
        producer_zone=producer_zone)
    for name, df in files.items():
        rcyc._upsert(d, name, df, t)
    return report


# --------------------------------------------------------------------------- #
# R3-lite: M4<->M5 feedback (one pass) + stock correction 4c
# --------------------------------------------------------------------------- #
def build_feedback(d: Path, t: int, rcyc) -> None:
    """Write couts_corriges.csv + interdits_flotte.csv from M5 week-t results."""
    crp = rcyc.read(d, "cout_reel_points.csv")
    crp = crp[crp["semaine"].astype(int) == t].copy()
    crp["quantite_kg"] = crp["quantite_kg"].astype(float)
    crp["cout_detour_dt"] = crp["cout_detour_dt"].astype(float)
    rows = []
    for (hub, producer), g in crp[crp["type_arret"] == "collecte"].groupby(
            ["hub_id", "point_id"]):
        kg = g["quantite_kg"].sum()
        if kg > 0:
            rows.append([t, "collecte", hub, producer,
                         round(float(g["cout_detour_dt"].sum()) / kg, 4)])
    for (hub, zone), g in crp[crp["type_arret"] == "livraison"].groupby(
            ["hub_id", "zone_id"]):
        kg = g["quantite_kg"].sum()
        if kg > 0:
            rows.append([t, "livraison", hub, zone,
                         round(float(g["cout_detour_dt"].sum()) / kg, 4)])
    cols = ["semaine", "type_cout", "hub_id", "element_id", "cout_dt_kg"]
    path = d / "couts_corriges.csv"
    old = rcyc.read(d, "couts_corriges.csv") if path.exists() else pd.DataFrame(columns=cols)
    if len(old):
        old = old[old["semaine"].astype(int) != t]
    pd.concat([old, pd.DataFrame(rows, columns=cols)]).to_csv(path, index=False)

    ns5 = rcyc.read(d, "non_servis_M5.csv")
    ns5 = ns5[ns5["semaine"].astype(int) == t]
    pts = rcyc.read(d, "points_M4.csv")
    pts = pts[pts["semaine"].astype(int) == t].set_index("ligne_id")
    irows = []
    for r in ns5.itertuples(index=False):
        line = pts.loc[r.ligne_id]
        for cid in str(line["commande_ids"]).split(";"):
            if cid:
                irows.append([t, cid, r.type_arret, r.point_id, r.produit_id])
    icols = ["semaine", "commande_id", "type_arret", "point_id", "produit_id"]
    ipath = d / "interdits_flotte.csv"
    iold = rcyc.read(d, "interdits_flotte.csv") if ipath.exists() else pd.DataFrame(columns=icols)
    if len(iold):
        iold = iold[iold["semaine"].astype(int) != t]
    pd.concat([iold, pd.DataFrame(irows, columns=icols)]).to_csv(ipath, index=False)


def stock_correction_4c(d: Path, t: int, rcyc) -> None:
    """Adjust week t+1 stock for transports M4 finally did not perform.

    Deposits not collected are removed from next-week age-class 1; hub-stock
    sales not delivered are restored to their age class. `stock_peremption`
    is left as M3 wrote it (documented approximation for the demo).
    """
    path = d / "stock_hubs.csv"
    if not path.exists():
        return
    stock = pd.read_csv(path)
    stock["kg"] = stock["kg"].astype(float)
    nxt = stock["semaine"].astype(int) == t + 1
    if not nxt.any():
        return
    adj: dict[tuple, float] = {}
    ns4 = rcyc.read(d, "non_servis_M4.csv")
    ns4 = ns4[ns4["semaine"].astype(int) == t] if "semaine" in ns4.columns else ns4
    # non_servis_M4 has no hub_id column: deposits map via transferts_M3 /
    # producer assignment, stock rows carry the hub in source_id.
    prod_hub = {}
    tr_path = d / "transferts_M3.csv"
    if tr_path.exists():
        tr = rcyc.read(d, "transferts_M3.csv")
        tr = tr[tr["semaine"].astype(int) == t] if "semaine" in tr.columns else tr
        prod_hub = {(str(r.productrice_id), str(r.produit_id)): str(r.hub_id)
                    for r in tr.itertuples(index=False)}
    aff_path = d / "affectation_productrices.csv"
    if aff_path.exists():
        for r in rcyc.read(d, "affectation_productrices.csv").itertuples(index=False):
            prod_hub.setdefault((str(r.productrice_id), "*"), str(r.hub_id))
    for r in ns4.itertuples(index=False):
        dd = r._asdict()
        kg = float(dd["kg_non_servis"])
        cid = str(dd["commande_id"])
        if cid.startswith("DEPOT-"):
            parts = cid.split("-")
            prod = parts[1] if len(parts) > 1 else ""
            hub = prod_hub.get((prod, str(dd["produit_id"])),
                               prod_hub.get((prod, "*")))
            if hub is None:
                continue
            key = (str(hub), str(dd["produit_id"]), 1)
            adj[key] = adj.get(key, 0.0) - kg
        elif str(dd.get("source_type", "")) == "stock":
            age = dd.get("classe_age")
            key = (str(dd["source_id"]), str(dd["produit_id"]),
                   int(float(age)) if str(age) not in ("", "None", "nan") else 1)
            adj[key] = adj.get(key, 0.0) + kg
    if not adj:
        return
    for idx, r in stock[nxt].iterrows():
        key = (str(r["hub_id"]), str(r["produit_id"]), int(r["classe_age"]))
        if key in adj:
            stock.loc[idx, "kg"] = max(0.0, float(r["kg"]) + adj[key])
    stock.to_csv(path, index=False)


# --------------------------------------------------------------------------- #
# chain
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    from projetro.common.bridge import WeekMap

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--weeks", type=int, default=3)
    ap.add_argument("--scale", type=float, default=2.0,
                    help="multiply fixture kg volumes (offers/demand/quotas)")
    ap.add_argument("--feedback-passes", type=int, default=1,
                    help="M4<->M5 feedback re-runs per week (0 = demo-cycle behaviour)")
    ap.add_argument("--parameters", default=str(ROOT / "config" / "parameters.json"),
                    help="single explained JSON parameter file (config/parameters.json)")
    ap.add_argument("--input-dir", default=None,
                    help="existing vault-format data folder to use instead of the "
                         "built-in synthetic fixture (real data drop-in; use --scale 1)")
    a = ap.parse_args(argv)
    d = Path(a.data_dir)
    if d.exists():
        import shutil
        shutil.rmtree(d)
    d.mkdir(parents=True)

    rcyc = _load_cycle()
    cat, problems = rcyc.catalogue_columns(), []

    from projetro.m1.vault_io import run_M1
    from m3_stock_tampon import run_M3
    from m4_flux_canaux import run_M4
    from m5.run_M5 import run_M5
    from src.m6_tarification import run_M6

    if a.input_dir:
        import shutil as _shutil
        src = Path(a.input_dir)
        if not src.exists():
            print(f"--input-dir not found: {src}", file=sys.stderr)
            return 2
        _shutil.copytree(src, d, dirs_exist_ok=True)
        print(f"final demo: using provided data folder {src} "
              f"(scale={a.scale}; use --scale 1 for real data)")
    else:
        rcyc.build_fixed(d)
    scale_and_extend(d, a.weeks, a.scale)
    params_path = Path(a.parameters) if a.parameters else None
    if params_path is not None and params_path.exists():
        canon = apply_parameters_file(d, params_path, rcyc)
        params_snapshot = {k: (float(v) if isinstance(v, (int, float)) else v)
                           for k, v in canon.items()}
        params_snapshot["s_max"] = float(canon.get("s_max", 0.40))
    else:
        params_snapshot = unify_parametres(d, rcyc)
    week_map = WeekMap.from_ordered([f"2026-W{t:02d}" for t in range(1, a.weeks + 1)])

    rep = run_M1(str(d))
    print("M1", rep["status_name"],
          [(h["hub_id"], h["build_option"]) for h in rep["solution"]["hubs_open"]])
    rcyc.check_files(d, ["hubs.csv", "affectation_productrices.csv",
                         "affectation_zones.csv"], cat, "M1 out", problems)
    rcyc.r2_init_week1(d)

    m2_ins = ["commandes.csv", "offres.csv", "grades.csv", "quotas.csv",
              "stock_hubs.csv", "couts_collecte.csv", "couts_livraison.csv",
              "couts_navette.csv", "hubs.csv"]
    m2_outs = ["affectations_M2.csv", "offre_restante.csv", "quota_restant.csv",
               "non_servis_M2.csv", "kpi_M2.csv"]
    for t in range(1, a.weeks + 1):
        rcyc.r2_week(d, t)
        steps = [
            ("M2", lambda: run_package_m2_week(d, t, week_map, rcyc), m2_ins, m2_outs),
            ("M3", lambda: run_M3(t, d),
             ["offre_restante.csv", "quota_restant.csv", "affectations_M2.csv",
              "stock_hubs.csv", "demande_attendue.csv", "couts_collecte.csv"],
             ["transferts_M3.csv", "stock_hubs.csv", "stock_peremption.csv", "kpi_M3.csv"]),
            ("M4", lambda: run_M4(t, d),
             ["affectations_M2.csv", "transferts_M3.csv", "commandes.csv", "canaux.csv",
              "flotte.csv", "matrices.csv", "couts_navette.csv"],
             ["points_M4.csv", "troncons_M4.csv", "canaux_externes.csv",
              "non_servis_M4.csv", "prix_ombre.csv", "kpi_M4.csv"]),
            ("M5", lambda: run_M5(t, str(d), sans_filtre=True),
             ["points_M4.csv", "points.csv", "flotte.csv", "matrices.csv"],
             ["tournees.csv", "non_servis_M5.csv", "cout_reel_points.csv", "kpi_M5.csv"]),
        ]
        crashed = False
        for name, fn, ins, outs in steps:
            rcyc.check_files(d, ins, cat, f"week {t} {name} in", problems)
            try:
                fn()
            except Exception as e:  # stop: later modules depend on this one
                problems.append(f"week {t} {name} CRASH: {type(e).__name__}: {e}")
                crashed = True
                break
            rcyc.check_files(d, outs, cat, f"week {t} {name} out", problems)
            print(f"week {t} {name} ok")
        if crashed:
            break
        for _ in range(max(0, a.feedback_passes)):
            build_feedback(d, t, rcyc)
            run_M4(t, d)
            run_M5(t, str(d), sans_filtre=True)
            print(f"week {t} feedback M4/M5 ok")
        if a.feedback_passes > 0:
            stock_correction_4c(d, t, rcyc)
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
        rcyc.check_files(d, ["prix_semaine.csv", "demande_attendue.csv", "kpi_M6.csv"],
                         cat, f"week {t} M6 out", problems)
        print(f"week {t} M6 ok")
        rcyc.coherence(d, t, problems)

    manifest = {
        "kind": "final_demo", "official": False,
        "weeks": a.weeks, "scale": a.scale, "feedback_passes": a.feedback_passes,
        "m2": "canonical package (lexicographic, s_max=0.40) via bridge",
        "params": params_snapshot,
        "problems": problems,
    }
    try:
        manifest["git_commit"] = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
            text=True, timeout=10).stdout.strip()
    except Exception:
        pass
    (d / "final_demo_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nPROBLEMS:" if problems else "\nno contract problem")
    print("\n".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
