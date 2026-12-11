"""Real-data M1 input builder + readiness auditor.

Principle: no invented numbers. M1 consumes the canonical preprocessing tables of
maths reference §3.7 (E1-E19 outputs). This module:

* audits whether those tables (and the upstream [T] contracts) are present and real;
* returns an actionable blocker list instead of guessing;
* loads and validates :class:`M1Inputs` as soon as the tables exist.

Canonical tables live in ``<project>/data/processed/m1/``:
  sup.csv, dem.csv, tau_col.csv, tau_del.csv, allowed_b.csv, allowed_k.csv,
  sites.csv, post.csv (optional), params.json

Upstream status is read from ``data/contracts/data_contracts_template.json`` and
``data/contracts/examples/*.json`` (which are flagged ``is_placeholder``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

from projetro.common.config import DataConfig
from projetro.common.io import MissingDataError
from projetro.m1.inputs import M1Inputs, build_inputs_from_frames

CANONICAL: dict[str, dict] = {
    "sup": {"file": "sup.csv",
            "columns": ["scenario_id", "block_id", "product_id", "m1_period_id", "supply_kg"]},
    "dem": {"file": "dem.csv",
            "columns": ["scenario_id", "zone_id", "product_id", "m1_period_id", "demand_kg"]},
    "tau_col": {"file": "tau_col.csv",
                "columns": ["scenario_id", "block_id", "hub_id", "cost_tnd_per_kg"]},
    "tau_del": {"file": "tau_del.csv",
                "columns": ["scenario_id", "hub_id", "zone_id", "cost_tnd_per_kg"]},
    "allowed_b": {"file": "allowed_b.csv",
                  "columns": ["scenario_id", "block_id", "hub_id"]},
    "allowed_k": {"file": "allowed_k.csv",
                  "columns": ["scenario_id", "zone_id", "hub_id"]},
    "sites": {"file": "sites.csv",
              "columns": ["hub_id", "build_option", "fixed_tnd_per_year",
                          "inbound_capacity_kg_per_period", "storage_capacity_m3",
                          "capex_tnd", "lon", "lat"]},
    "post": {"file": "post.csv", "optional": True,
             "columns": ["scenario_id", "block_id", "post_cost_tnd_per_kg"]},
}
PARAM_FILE = "params.json"
PARAM_KEYS = ["vol_p", "hub_available", "c_hand", "psi_sup", "phi_p", "eta_p",
              "delta_p", "prob", "budget", "h_max", "v_min"]
EXPECTED_NATIONAL_FEMALE = 4_122_582.0


@dataclass
class Readiness:
    ready: bool
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    upstream: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"ready": self.ready, "generated": date.today().isoformat(),
                "blockers": self.blockers, "warnings": self.warnings,
                "stats": self.stats, "upstream_contracts": self.upstream}


def m1_dir(cfg: DataConfig) -> Path:
    return Path(cfg.processed_dir) / "m1"


def _grid_stats(cfg: DataConfig, blockers: list[str], stats: dict) -> None:
    grid = Path(cfg.processed_dir) / "grid" / "adaptive_grid.csv"
    if not grid.exists():
        blockers.append(f"missing E1 grid: {grid}")
        return
    df = pd.read_csv(grid, usecols=["block_id", "female_15_64"])
    female = float(df["female_15_64"].sum())
    stats.update(n_blocks=int(len(df)),
                 n_blocks_nonempty=int((df["female_15_64"] > 0).sum()),
                 national_female=female)
    if abs(female - EXPECTED_NATIONAL_FEMALE) > 1.0:
        blockers.append(
            f"E1 grid female total {female:.1f} != expected {EXPECTED_NATIONAL_FEMALE:.1f}")


def upstream_status(cfg: DataConfig,
                    contracts_dir: str | Path | None = None) -> dict:
    contracts = Path(contracts_dir) if contracts_dir else Path(cfg.contracts_dir)
    tmpl_p = contracts / "data_contracts_template.json"
    if not tmpl_p.exists():
        return {}
    tmpl = json.loads(tmpl_p.read_text(encoding="utf-8"))
    out = {}
    for name, ds in tmpl.get("datasets", {}).items():
        if not ds.get("required"):
            continue
        real = contracts / f"{name}.csv"
        ex = contracts / "examples" / f"{name}.json"
        if real.exists():
            out[name] = "real_csv"
        elif ex.exists():
            try:
                flagged = bool(json.loads(ex.read_text(encoding="utf-8")).get("is_placeholder"))
            except Exception:
                flagged = True
            out[name] = "placeholder" if flagged else "real_json"
        else:
            out[name] = "missing"
    return out


def audit(cfg: DataConfig, *, m1_root: str | Path | None = None,
          contracts_dir: str | Path | None = None) -> Readiness:
    blockers: list[str] = []
    warnings: list[str] = []
    stats: dict = {}
    _grid_stats(cfg, blockers, stats)

    root = Path(m1_root) if m1_root else m1_dir(cfg)
    for key, spec in CANONICAL.items():
        p = root / spec["file"]
        if not p.exists():
            if not spec.get("optional"):
                blockers.append(f"missing canonical table: {p}")
            continue
        header = list(pd.read_csv(p, nrows=0).columns)
        missing = [c for c in spec["columns"] if c not in header]
        if missing:
            blockers.append(f"{p.name} missing columns {missing}")

    params_p = root / PARAM_FILE
    if not params_p.exists():
        blockers.append(f"missing parameter file: {params_p}")
    else:
        try:
            params = json.loads(params_p.read_text(encoding="utf-8"))
            missing = [k for k in PARAM_KEYS if k not in params]
            if missing:
                blockers.append(f"params.json missing keys {missing}")
        except Exception as exc:  # noqa: BLE001
            blockers.append(f"params.json unreadable: {exc}")

    upstream = upstream_status(cfg, contracts_dir)
    for name, status in upstream.items():
        if status != "real_csv":
            warnings.append(f"upstream {name}: {status} (blocks a real build unless its "
                            f"canonical table is already present)")

    return Readiness(ready=not blockers, blockers=blockers, warnings=warnings,
                     stats=stats, upstream=upstream)


def write_readiness(cfg: DataConfig, path: str | Path | None = None) -> Readiness:
    r = audit(cfg)
    if path is None:
        path = Path(cfg.processed_dir) / "m1" / "m1_input_readiness.json"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(r.to_dict(), indent=2), encoding="utf-8")
    return r


def _normalize_hub_available(raw) -> dict[tuple[str, str], bool]:
    if isinstance(raw, dict):
        out = {}
        for k, v in raw.items():
            if isinstance(k, (list, tuple)) and len(k) == 2:
                out[(str(k[0]), str(k[1]))] = bool(v)
            elif "|" in str(k):
                a, b = str(k).split("|", 1)
                out[(a, b)] = bool(v)
            else:
                raise ValueError("hub_available dict keys must be 'scenario|hub'")
        return out
    if isinstance(raw, list):
        return {(str(r["scenario_id"]), str(r["hub_id"])): bool(r.get("available", True))
                for r in raw}
    raise ValueError("hub_available must be a dict or list")


def load_params(cfg: DataConfig, *, m1_root: str | Path | None = None) -> dict:
    root = Path(m1_root) if m1_root else m1_dir(cfg)
    p = root / PARAM_FILE
    params = json.loads(p.read_text(encoding="utf-8"))
    params["hub_available"] = _normalize_hub_available(params["hub_available"])
    params.setdefault("d_min_km", 0.0)
    params.setdefault("allow_new_build", True)
    params.setdefault("meta", {})
    return params


def build_from_data(cfg: DataConfig, *, m1_root: str | Path | None = None,
                    contracts_dir: str | Path | None = None) -> M1Inputs:
    r = audit(cfg, m1_root=m1_root, contracts_dir=contracts_dir)
    if not r.ready:
        raise MissingDataError(
            "M1 inputs not ready; no numbers invented. Blockers:\n  - "
            + "\n  - ".join(r.blockers))
    root = Path(m1_root) if m1_root else m1_dir(cfg)
    frames = {k: pd.read_csv(root / spec["file"]) for k, spec in CANONICAL.items()
              if spec["file"] and (root / spec["file"]).exists()}
    inp = build_inputs_from_frames(
        sup_df=frames["sup"], dem_df=frames["dem"],
        tau_col_df=frames["tau_col"], tau_del_df=frames["tau_del"],
        allowed_b_df=frames["allowed_b"], allowed_k_df=frames["allowed_k"],
        sites_df=frames["sites"], post_df=frames.get("post"),
        params=load_params(cfg, m1_root=m1_root),
    )
    inp.validate()
    inp.meta.setdefault("kind", "real_from_data")
    inp.meta.setdefault("readiness", r.stats)
    return inp
