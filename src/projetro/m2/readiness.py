"""M2 readiness audit + loader from real M1 outputs and contracts.

Strict: every missing file/column/param is a listed blocker. Placeholder or
empty values never become coefficients.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from projetro.common.config import DataConfig
from projetro.m2.inputs import DEFAULTS, M2Inputs

REQUIRED_CONTRACTS = ["producer_registry.csv", "declared_offers.csv", "group_orders.csv"]
OPTIONAL_CONTRACTS = ["m3_reservations.csv"]
REQUIRED_M1 = ["hubs_open.csv", "supply_forecast.csv", "transport_estimates.csv"]
REQUIRED_PARAMS = ["s_max", "max_lead_weeks", "chi_buy", "grade_rank",
                   "unserved_penalty_tnd_per_kg", "mode", "lam_eq", "cost_tol_rel"]


@dataclass
class Readiness:
    ready: bool
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"ready": self.ready, "blockers": self.blockers,
                "warnings": self.warnings, "stats": self.stats}


def _has_cols(p: Path, cols: list[str]) -> list[str]:
    head = pd.read_csv(p, nrows=0)
    return [c for c in cols if c not in head.columns]


def _block_zone(cfg: DataConfig) -> pd.DataFrame | None:
    m1 = Path(cfg.processed_dir) / "m1"
    for name in ("block_context.csv", "block_zone.csv"):
        p = m1 / name
        if p.exists():
            df = pd.read_csv(p)
            if {"block_id", "zone_id"} <= set(df.columns):
                return df[["block_id", "zone_id"]].dropna().drop_duplicates("block_id")
    return None


def audit_m2(cfg: DataConfig, *, run_dir: str | Path | None = None) -> Readiness:
    b: list[str] = []
    w: list[str] = []
    stats: dict = {}
    for name in REQUIRED_CONTRACTS:
        p = Path(cfg.contracts_dir) / name
        if not p.exists():
            b.append(f"contract {p} absent")
        else:
            need = {"producer_registry.csv": ["producer_id", "block_id"],
                    "declared_offers.csv": ["producer_id", "product_id", "week_id",
                                            "offer_kg", "grade", "pool"],
                    "group_orders.csv": ["order_id", "product_id", "zone_id",
                                         "quantity_kg", "deadline_week_id",
                                         "min_grade", "order_price_tnd_per_kg"]}[name]
            miss = _has_cols(p, need)
            if miss:
                b.append(f"{name} missing columns {miss}")
    run = Path(run_dir) if run_dir else Path("data") / "outputs" / "m1"
    for name in REQUIRED_M1:
        p = run / name
        if not p.exists():
            b.append(f"M1 output {p} absent (run M1 first)")
    if not (run / "producer_attachment.csv").exists() and not (run / "block_assignment.csv").exists():
        b.append(f"M1 output {run / 'producer_attachment.csv'} (or block_assignment.csv) absent")

    pp = Path(cfg.processed_dir) / "m2" / "m2_params.json"
    if not pp.exists():
        b.append(f"missing {pp}")
    else:
        params = json.loads(pp.read_text(encoding="utf-8"))
        miss = [k for k in REQUIRED_PARAMS if k not in params]
        if miss:
            b.append(f"m2_params.json missing keys {miss}")
        unknown_mode = params.get("mode") not in (None, "lexicographic", "weighted")
        if unknown_mode:
            b.append("m2_params.mode must be 'lexicographic' or 'weighted'")

    if _block_zone(cfg) is None:
        b.append("missing block->zone mapping (data/processed/m1/block_context.csv "
                 "or block_zone.csv); run bootstrap_public_baseline or supply it")
    stats["contracts_required"] = len(REQUIRED_CONTRACTS)
    return Readiness(ready=not b, blockers=b, warnings=w, stats=stats)


def _first_scenario(df: pd.DataFrame, override: str | None) -> str:
    if override:
        return override
    if "scenario_id" not in df.columns or df.empty:
        return ""
    return str(df["scenario_id"].iloc[0])


def build_m2_inputs(cfg: DataConfig, *, run_dir: str | Path | None = None) -> M2Inputs:
    r = audit_m2(cfg, run_dir=run_dir)
    if not r.ready:
        raise ValueError("M2 not ready:\n  - " + "\n  - ".join(r.blockers))

    run = Path(run_dir) if run_dir else Path("data") / "outputs" / "m1"
    contracts = Path(cfg.contracts_dir)
    params = {**DEFAULTS, **json.loads(
        (Path(cfg.processed_dir) / "m2" / "m2_params.json").read_text(encoding="utf-8"))}
    warnings: list[str] = []

    registry = pd.read_csv(contracts / "producer_registry.csv")
    registry = registry.drop_duplicates("producer_id")
    offers = pd.read_csv(contracts / "declared_offers.csv")
    orders_df = pd.read_csv(contracts / "group_orders.csv")

    hubs = pd.read_csv(run / "hubs_open.csv")
    open_hubs = set(hubs["hub_id"].astype(str))

    # producer -> hub (M1 baseline)
    att_p = run / "producer_attachment.csv"
    ba_p = run / "block_assignment.csv"
    if att_p.exists():
        att = pd.read_csv(att_p)
        scenario = _first_scenario(att, params.get("scenario_id"))
        att = att[att["scenario_id"].astype(str) == scenario]
        prod_hub = dict(zip(att["producer_id"].astype(str), att["hub_id"].astype(str)))
    else:
        ba = pd.read_csv(ba_p)
        scenario = _first_scenario(ba, params.get("scenario_id"))
        ba = ba[ba["scenario_id"].astype(str) == scenario]
        block_hub = dict(zip(ba["block_id"].astype(str), ba["hub_id"].astype(str)))
        prod_hub = {str(p): block_hub.get(str(blk))
                    for p, blk in zip(registry["producer_id"], registry["block_id"])}

    # producer -> zone
    bz = _block_zone(cfg)
    zone_by_block = dict(zip(bz["block_id"].astype(str), bz["zone_id"].astype(str)))
    if "zone_id" in registry.columns:
        prod_zone = dict(zip(registry["producer_id"].astype(str),
                             registry["zone_id"].astype(str)))
    else:
        prod_zone = {str(p): zone_by_block.get(str(blk))
                     for p, blk in zip(registry["producer_id"], registry["block_id"])}

    # offers (shared pool) minus optional M3 reservation
    offers = offers[offers["pool"].astype(str).isin(["M2", "shared"])].copy()
    offers["week_id"] = offers["week_id"].astype(str)
    offer = {(str(r["producer_id"]), str(r["product_id"]), str(r["week_id"])):
             float(r["offer_kg"]) for _, r in offers.iterrows()}
    grades: dict[tuple[str, str], str] = {}
    for _, r in offers.iterrows():
        k = (str(r["producer_id"]), str(r["product_id"]))
        g = str(r["grade"])
        if k in grades and grades[k] != g:
            raise ValueError(f"M2: conflicting grades for {k}: {grades[k]} vs {g}")
        grades[k] = g

    reserve: dict[tuple[str, str, str], float] = {}
    m3p = contracts / "m3_reservations.csv"
    if m3p.exists():
        m3 = pd.read_csv(m3p)
        for _, r in m3.iterrows():
            i, p, t = str(r["producer_id"]), str(r["product_id"]), str(r["week_id"])
            kg = float(r["reserved_kg"])
            offer[(i, p, t)] = max(0.0, offer.get((i, p, t), 0.0) - kg)
            z = prod_zone.get(i)
            reserve[(z, p, t)] = reserve.get((z, p, t), 0.0) + kg

    orders = {}
    for _, r in orders_df.iterrows():
        c = str(r["order_id"])
        orders[c] = {
            "product_id": str(r["product_id"]), "zone_id": str(r["zone_id"]),
            "quantity_kg": float(r["quantity_kg"]),
            "deadline_week_id": str(r["deadline_week_id"]),
            "min_grade": str(r["min_grade"]),
            "order_price_tnd_per_kg": float(r["order_price_tnd_per_kg"]),
            "penalty_tnd_per_kg": float(r.get("penalty_tnd_per_kg",
                                              params["unserved_penalty_tnd_per_kg"])),
        }

    periods = sorted({t for (_i, _p, t) in offer} | {o["deadline_week_id"] for o in orders.values()})

    # quota Q_nat from M1 supply_forecast (baseline scenario), by zone
    sup = pd.read_csv(run / "supply_forecast.csv")
    scenario = _first_scenario(sup, params.get("scenario_id"))
    sup = sup[sup["scenario_id"].astype(str) == scenario]
    missing_blocks = sorted({str(b_) for b_ in sup["block_id"] if str(b_) not in zone_by_block})
    if missing_blocks:
        raise ValueError(f"M2: supply_forecast blocks without zone mapping: {missing_blocks[:8]}")
    sup["zone_id"] = sup["block_id"].astype(str).map(zone_by_block)
    q_m1 = (sup.groupby(["zone_id", "product_id", "m1_period_id"])["supply_kg"]
            .sum().to_dict())

    week_to_period = {str(k): str(v) for k, v in params.get("week_to_period", {}).items()}
    quota: dict[tuple[str, str, str], float] = {}
    for (z, p, src), v in q_m1.items():
        weeks = [wk for wk in periods if week_to_period.get(wk, wk) == str(src)]
        for wk in weeks:
            quota[(str(z), str(p), wk)] = quota.get((str(z), str(p), wk), 0.0) + float(v)
    if offer and not q_m1:
        raise ValueError(f"M2: M1 supply_forecast empty for scenario {scenario!r}")
    if offer and not quota:
        raise ValueError(
            "M2: no M1 quota matched the M2 weeks; provide m2_params.week_to_period "
            "(M2 week_id -> M1 m1_period_id) or align the week vocabulary")
    tr = pd.read_csv(run / "transport_estimates.csv")
    tr = tr[(tr["leg"].astype(str) == "collection")
            & (tr["scenario_id"].astype(str) == scenario)]
    cost_bh = {(str(r["origin_id"]), str(r["destination_id"])): float(r["cost_tnd_per_kg"])
               for _, r in tr.iterrows()}
    block_of = dict(zip(registry["producer_id"].astype(str), registry["block_id"].astype(str)))
    alloc_cost: dict[tuple[str, str, str], float] = {}
    reg_cost = (dict(zip(registry["producer_id"].astype(str),
                         registry["alloc_cost_tnd_per_kg"].astype(float)))
                if "alloc_cost_tnd_per_kg" in registry.columns else {})
    for (i, p, t) in offer:
        h = prod_hub.get(i)
        c = cost_bh.get((block_of.get(i), h), reg_cost.get(i))
        if c is not None:
            alloc_cost[(i, p, t)] = float(c)

    stats = {"offers": len(offer), "orders": len(orders), "periods": len(periods),
             "open_hubs": len(open_hubs), "scenario": scenario}
    return M2Inputs(offers=offer, orders=orders, producer_zone=prod_zone,
                    producer_hub={k: v for k, v in prod_hub.items() if v is not None},
                    grades=grades, alloc_cost=alloc_cost, quota=quota,
                    open_hubs=open_hubs, periods=periods, params=params,
                    reserve_m3=reserve, meta={"kind": "real", "stats": stats,
                                              "warnings": warnings})
