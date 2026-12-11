"""M1 input contract: validated parameter tables consumed by the MILP.

Build these from the canonical preprocessing outputs (E1-E19). The dataclass is
solver-agnostic so it can be persisted and re-used by M2-M6.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from projetro.common.validation import ValidationError, check_probabilities
from projetro.common.schemas import CONTRACT_HEADERS
from projetro.common.io import MissingDataError
from projetro.common.config import DataConfig
from pathlib import Path
import json


@dataclass
class M1Inputs:
    blocks: list[str]
    products: list[str]
    periods: list[str]
    scenarios: list[str]
    zones: list[str]
    sites: list[tuple[str, str]]
    sup: dict[tuple[str, str, str, str], float]
    S_tot: dict[tuple[str, str], float]
    dem: dict[tuple[str, str, str, str], float]
    tau_col: dict[tuple[str, str, str], float]
    tau_del: dict[tuple[str, str, str], float]
    allowed_hubs_b: dict[tuple[str, str], list[str]]
    allowed_hubs_k: dict[tuple[str, str], list[str]]
    post_eligible: dict[tuple[str, str], bool]
    post_cost: dict[tuple[str, str], float]
    f: dict[tuple[str, str], float]
    Q_in: dict[tuple[str, str], float]
    G: dict[tuple[str, str], float]
    vol_p: dict[str, float]
    capex: dict[tuple[str, str], float]
    hub_available: dict[tuple[str, str], bool]
    c_hand: float
    psi_sup: float
    phi_p: dict[str, float]
    eta_p: dict[str, float]
    delta_p: dict[str, float]
    prob: dict[str, float]
    budget: float
    h_max: int
    v_min: float
    d_min_km: float
    site_xy: dict[str, tuple[float, float]]
    allow_new_build: bool = True
    meta: dict = field(default_factory=dict)

    # --- helpers -----------------------------------------------------------
    def hubs(self) -> list[str]:
        return sorted({h for h, _m in self.sites})

    def options(self, hub: str) -> list[str]:
        return [m for h, m in self.sites if h == hub]

    def baseline_scenario(self) -> str:
        # M1 convention (C9): the first scenario in the list is the baseline.
        return self.scenarios[0]

    def estimate_model_size(self) -> tuple[int, int]:
        n_hubs = len(self.hubs())
        n_y = len(self.sites)
        n_x = sum(len(v) for v in self.allowed_hubs_b.values())
        n_z = sum(len(v) for v in self.allowed_hubs_k.values())
        n_post = len(self.post_eligible)
        n_cont = 3 * len(self.scenarios) * n_hubs * len(self.products) * len(self.periods)
        n_vars = n_y + n_x + n_z + n_post + 2 * len(self.scenarios) * len(self.blocks) + n_cont
        n_constrs = n_vars  # order-of-magnitude; solver reports exact
        return n_vars, n_constrs

    def validate(self) -> None:
        check_probabilities(self.prob.values())
        if set(self.prob) != set(self.scenarios):
            raise ValidationError("prob must cover exactly the scenarios")
        for p in self.products:
            if self.vol_p.get(p, 0.0) <= 0:
                raise ValidationError(f"vol_p[{p}] must be > 0")
            if p not in self.phi_p or p not in self.eta_p or p not in self.delta_p:
                raise ValidationError(f"missing cost/decay parameter for product {p}")
            if not (0.0 <= self.delta_p[p] < 1.0):
                raise ValidationError(f"delta_p[{p}] must lie in [0,1)")
        for key, v in self.sup.items():
            if v < -1e-9:
                raise ValidationError(f"negative supply at {key}")
        for key, v in self.dem.items():
            if v < -1e-9:
                raise ValidationError(f"negative demand at {key}")
        for key, v in self.tau_col.items():
            if v < -1e-9:
                raise ValidationError(f"negative collection cost at {key}")
        if self.budget < 0:
            raise ValidationError("budget must be >= 0")
        if self.h_max < 1:
            raise ValidationError("h_max must be >= 1")
        if self.c_hand < 0 or self.psi_sup < 0:
            raise ValidationError("handling / unserved penalties must be >= 0")


def _keyed(df: pd.DataFrame, key_cols: list[str], value_col: str) -> dict:
    return {tuple(row[c] for c in key_cols): float(row[value_col])
            for _, row in df.iterrows()}


def build_inputs_from_frames(
    *, sup_df: pd.DataFrame, dem_df: pd.DataFrame,
    tau_col_df: pd.DataFrame, tau_del_df: pd.DataFrame,
    allowed_b_df: pd.DataFrame, allowed_k_df: pd.DataFrame,
    sites_df: pd.DataFrame, post_df: pd.DataFrame | None,
    params: dict,
) -> M1Inputs:
    """Assemble M1Inputs from canonical preprocessing tables (see §3.7)."""
    blocks = sorted(sup_df["block_id"].unique())
    products = sorted(sup_df["product_id"].unique())
    periods = sorted(sup_df["m1_period_id"].unique())
    scenarios = sorted(sup_df["scenario_id"].unique())
    zones = sorted(dem_df["zone_id"].unique())
    sites = list(dict.fromkeys(zip(sites_df["hub_id"], sites_df["build_option"])))

    sup = _keyed(sup_df, ["scenario_id", "block_id", "product_id", "m1_period_id"], "supply_kg")
    S_tot: dict[tuple[str, str], float] = {}
    for (s, b, _p, _t), v in sup.items():
        S_tot[(s, b)] = S_tot.get((s, b), 0.0) + v
    dem = _keyed(dem_df, ["scenario_id", "zone_id", "product_id", "m1_period_id"], "demand_kg")
    tau_col = _keyed(tau_col_df, ["scenario_id", "block_id", "hub_id"], "cost_tnd_per_kg")
    tau_del = _keyed(tau_del_df, ["scenario_id", "hub_id", "zone_id"], "cost_tnd_per_kg")

    allowed_b: dict[tuple[str, str], list[str]] = {}
    for _, r in allowed_b_df.iterrows():
        allowed_b.setdefault((r["scenario_id"], r["block_id"]), []).append(r["hub_id"])
    allowed_k: dict[tuple[str, str], list[str]] = {}
    for _, r in allowed_k_df.iterrows():
        allowed_k.setdefault((r["scenario_id"], r["zone_id"]), []).append(r["hub_id"])

    post_eligible: dict[tuple[str, str], bool] = {}
    post_cost: dict[tuple[str, str], float] = {}
    if post_df is not None and len(post_df):
        for _, r in post_df.iterrows():
            post_eligible[(r["scenario_id"], r["block_id"])] = True
            post_cost[(r["scenario_id"], r["block_id"])] = float(r["post_cost_tnd_per_kg"])

    f = _keyed(sites_df, ["hub_id", "build_option"], "fixed_tnd_per_year")
    Q_in = _keyed(sites_df, ["hub_id", "build_option"], "inbound_capacity_kg_per_period")
    G = _keyed(sites_df, ["hub_id", "build_option"], "storage_capacity_m3")
    capex = _keyed(sites_df, ["hub_id", "build_option"], "capex_tnd")
    site_xy = {r["hub_id"]: (float(r["lon"]), float(r["lat"])) for _, r in sites_df.iterrows()}

    return M1Inputs(
        blocks=blocks, products=products, periods=periods, scenarios=scenarios,
        zones=zones, sites=sites, sup=sup, S_tot=S_tot, dem=dem,
        tau_col=tau_col, tau_del=tau_del, allowed_hubs_b=allowed_b, allowed_hubs_k=allowed_k,
        post_eligible=post_eligible, post_cost=post_cost, f=f, Q_in=Q_in, G=G,
        vol_p=params["vol_p"], capex=capex, hub_available=params["hub_available"],
        c_hand=params["c_hand"], psi_sup=params["psi_sup"], phi_p=params["phi_p"],
        eta_p=params["eta_p"], delta_p=params["delta_p"], prob=params["prob"],
        budget=params["budget"], h_max=params["h_max"], v_min=params["v_min"],
        d_min_km=params.get("d_min_km", 0.0), site_xy=site_xy,
        allow_new_build=params.get("allow_new_build", True),
        meta=params.get("meta", {}),
    )


def load_contract_table(cfg: DataConfig, filename: str, *, allow_placeholder: bool = False,
                        examples_dir: Path | None = None) -> pd.DataFrame:
    """Read a real contract CSV; optionally fall back to flagged placeholder JSON."""
    real = Path(cfg.contracts_dir) / filename
    if real.exists():
        return pd.read_csv(real)
    if allow_placeholder:
        stem = Path(filename).stem
        examples_dir = examples_dir or (Path(cfg.contracts_dir) / "examples")
        jp = Path(examples_dir) / f"{stem}.json"
        if jp.exists():
            payload = json.loads(jp.read_text(encoding="utf-8"))
            if not payload.get("is_placeholder"):
                raise MissingDataError(f"{jp} is not flagged as placeholder")
            return pd.DataFrame(payload.get("rows", []))
    expected = CONTRACT_HEADERS.get(filename)
    raise MissingDataError(
        f"Missing contract file: {real}  (expected columns: {list(expected) if expected else 'n/a'})")
