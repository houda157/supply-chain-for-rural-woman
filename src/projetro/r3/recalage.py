"""R3 pieces that were missing: M1 recalibration writer + scenario archiving.

`recalage_M1.csv` is read by the vault M1 adapter (`vault_io.py`) but nobody
wrote it. Maths §7.9 defines the rule: per hub,
``r_h = actual collection cost per kg / estimated cost per kg`` from M5 real
costs; when ``|r_h - 1|`` exceeds ``tolerance_recalage_M1`` (~15%), M1
recalibration multiplies that hub's estimated collection costs by ``r_h``.
This module computes exactly that from a vault data directory.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd


def _num(s) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def compute_recalage(data_dir: str | Path) -> tuple[pd.DataFrame, dict]:
    """Return (recalage rows hub_id/facteur, report) from a vault data dir."""
    d = Path(data_dir)
    tol = 0.15
    par_path = d / "parametres.csv"
    if par_path.exists():
        par = pd.read_csv(par_path)
        hit = par[par["cle"].astype(str) == "tolerance_recalage_M1"]
        if len(hit):
            tol = float(hit["valeur"].iloc[0])

    couts = pd.read_csv(d / "couts_collecte.csv")  # semaine, productrice_id, hub_id, cout_dt_kg
    reel = pd.read_csv(d / "cout_reel_points.csv")  # M5 actuals, week rows
    reel = reel[reel["type_arret"].astype(str) == "collecte"].copy()
    reel["quantite_kg"] = _num(reel["quantite_kg"])
    reel["cout_detour_dt"] = _num(reel["cout_detour_dt"])

    # Estimated cost/kg per hub: kg-weighted by declared offers when available.
    est = couts.copy()
    est["cout_dt_kg"] = _num(est["cout_dt_kg"])
    off_path = d / "offres.csv"
    if off_path.exists():
        off = pd.read_csv(off_path)
        w = (off.groupby("productrice_id")["kg_declares"]
             .apply(lambda s: _num(s).sum()).to_dict())
        est["w"] = est["productrice_id"].astype(str).map(w).fillna(0.0)
    else:
        est["w"] = 1.0
    est_by_hub = (est.groupby("hub_id")
                  .apply(lambda g: float((g["cout_dt_kg"] * g["w"]).sum() / g["w"].sum())
                         if float(g["w"].sum()) > 0 else float(g["cout_dt_kg"].mean()),
                         include_groups=False).to_dict())

    rows, evaluated = [], {}
    for hub, g in reel.groupby("hub_id"):
        kg = float(g["quantite_kg"].sum())
        if kg <= 0 or str(hub) not in est_by_hub or est_by_hub[str(hub)] <= 0:
            continue
        actual = float(g["cout_detour_dt"].sum()) / kg
        r = actual / float(est_by_hub[str(hub)])
        evaluated[str(hub)] = round(r, 4)
        if abs(r - 1.0) > tol:
            rows.append({"hub_id": str(hub), "facteur": round(r, 4)})
    report = {"tolerance": tol, "hubs_evaluated": evaluated,
              "recalibrated": [r["hub_id"] for r in rows]}
    return pd.DataFrame(rows, columns=["hub_id", "facteur"]), report


def write_recalage(data_dir: str | Path) -> dict:
    """Compute and write ``recalage_M1.csv`` (header always written)."""
    d = Path(data_dir)
    rows, report = compute_recalage(d)
    rows.to_csv(d / "recalage_M1.csv", index=False)
    return report


def archive_scenario(data_dir: str | Path, archive_root: str | Path,
                     name: str) -> Path:
    """Copy a finished scenario data dir to ``archive_root/<name>`` (Conventions §5)."""
    if not name or any(c in name for c in "/\\"):
        raise ValueError(f"archive_scenario: invalid scenario name {name!r}")
    src, dst = Path(data_dir), Path(archive_root) / name
    if dst.exists():
        raise FileExistsError(f"archive_scenario: {dst} already exists")
    dst.mkdir(parents=True)
    for p in sorted(src.iterdir()):
        if p.is_file() and p.suffix.lower() in {".csv", ".json"}:
            shutil.copy2(p, dst / p.name)
    return dst
