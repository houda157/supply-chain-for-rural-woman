"""Bridge between the canonical stack and the vault/demo stack.

Two internally-consistent ecosystems exist in this repo:

* **Canonical** (maths reference §4/§9): English contracts in ``data/contracts``,
  ``m2_params.json``, ISO ``week_id`` (``YYYY-Www``), package M2 in
  ``src/projetro/m2`` (lexicographic default, ``s_max=0.40``).
* **Vault demo** (team integration): French files in a data directory,
  ``parametres.csv`` (``cle``/``valeur``), integer ``semaine``, root-level
  ``m2_affectation.py`` (weighted fairness), chained by
  ``scripts/run_demo_cycle.py`` against the vault catalogue.

This module converts between them **without guessing**: every unmapped week,
client or delay raises instead of being invented. Producer/order/product IDs
are assumed to be the same strings in both stacks (maths §9: never join on
display names); the bridge renames columns and translates keys/units only.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

import pandas as pd

ISO_WEEK_RE = re.compile(r"^\d{4}-W\d{2}$")

# File-name mapping for the M2 hand-off (verified against run_demo_cycle.py).
CANONICAL_TO_VAULT_FILES = {
    "declared_offers.csv": "offres.csv",
    "group_orders.csv": "commandes_groupees.csv",
}
VAULT_TO_CANONICAL_FILES = {v: k for k, v in CANONICAL_TO_VAULT_FILES.items()}

# Canonical defaults mirrored from src/projetro/m2/inputs.py DEFAULTS.
DEFAULT_S_MAX = 0.40
DEFAULT_PENALTY = 5.0
DEFAULT_LAM_EQ = 1.0


class WeekMap:
    """Explicit ISO ``week_id`` <-> integer ``semaine`` mapping (no guessing)."""

    def __init__(self, mapping: Mapping[str, int]):
        inv: dict[int, str] = {}
        for week, sem in dict(mapping).items():
            if not ISO_WEEK_RE.match(str(week)):
                raise ValueError(f"bridge: week_id must match YYYY-Www, got {week!r}")
            sem_i = int(sem)
            if sem_i < 1:
                raise ValueError(f"bridge: semaine must be >= 1, got {sem_i}")
            if sem_i in inv:
                raise ValueError(
                    f"bridge: semaine {sem_i} mapped twice ({inv[sem_i]!r}, {week!r})")
            inv[sem_i] = str(week)
        self._fwd = {str(k): int(v) for k, v in mapping.items()}
        self._inv = inv

    @classmethod
    def from_ordered(cls, weeks: Iterable[str], start: int = 1) -> "WeekMap":
        """Map an explicitly ordered week list to consecutive semaines."""
        return cls({w: start + i for i, w in enumerate(weeks)})

    def to_semaine(self, week_id: str) -> int:
        try:
            return self._fwd[str(week_id)]
        except KeyError:
            raise KeyError(
                f"bridge: no semaine mapping for week_id {week_id!r}; "
                "supply an explicit WeekMap (never guessed)") from None

    def to_week(self, semaine: int) -> str:
        try:
            return self._inv[int(semaine)]
        except KeyError:
            raise KeyError(
                f"bridge: no week_id mapping for semaine {semaine!r}") from None


def _row(cle: str, valeur) -> dict:
    return {"cle": cle, "valeur": valeur, "unite": "", "utilise_par": "bridge"}


def canonical_params_to_vault_rows(
    params: Mapping, *, extras: Mapping | None = None
) -> tuple[list[dict], list[str]]:
    """Canonical ``m2_params`` dict -> vault ``parametres.csv`` rows.

    Maths §4 fixes the fairness domain ``0 <= alpha <= 1`` and the package
    default ``s_max=0.40``; the vault demo's ``s_max=0.6`` / ``alpha_max=0.5``
    (``run_demo_cycle.EXTRA_PARAMS``) are demo choices, not canonical defaults,
    so they are not reproduced here. Lexicographic canonical mode has no exact
    single-solve vault equivalent: it converts to ``lambda_equite_dt=0``
    (cost-only weighted solve) with a warning.
    """
    warnings: list[str] = []
    s_max = float(params.get("s_max", DEFAULT_S_MAX))
    if not 0.0 < s_max <= 1.0:
        raise ValueError(f"bridge: s_max must lie in (0,1], got {s_max}")
    penalty = float(params.get("unserved_penalty_tnd_per_kg", DEFAULT_PENALTY))
    mode = str(params.get("mode", "lexicographic")).strip().lower()
    lam_eq = float(params.get("lam_eq", DEFAULT_LAM_EQ))
    if mode == "weighted":
        lam_vault = lam_eq
    else:
        lam_vault = 0.0
        warnings.append(
            "canonical mode='lexicographic' has no exact vault equivalent; "
            "vault receives lambda_equite_dt=0 (cost-only weighted solve)")
    alpha_max = float(params.get("alpha_max", 1.0))
    if not 0.0 < alpha_max <= 1.0:
        raise ValueError(f"bridge: alpha_max must lie in (0,1], got {alpha_max}")

    rows = [
        _row("s_max", s_max),
        _row("penalite_non_servi_dt_kg", penalty),
        _row("lambda_equite_dt", lam_vault),
        _row("alpha_max", alpha_max),
    ]
    for k, v in (extras or {}).items():
        rows.append(_row(str(k), v))
    return rows, warnings


def _vault_param_dict(rows_or_mapping) -> dict[str, float]:
    if isinstance(rows_or_mapping, Mapping):
        items = [(str(k), float(v)) for k, v in rows_or_mapping.items()]
    else:
        items = []
        for r in rows_or_mapping:
            if isinstance(r, Mapping):
                items.append((str(r["cle"]), float(r["valeur"])))
            else:  # (cle, valeur, ...) sequence
                items.append((str(r[0]), float(r[1])))
    return dict(items)


def vault_params_to_canonical(rows_or_mapping) -> tuple[dict, list[str]]:
    """Vault ``parametres`` rows/mapping -> canonical ``m2_params`` dict."""
    warnings: list[str] = []
    p = _vault_param_dict(rows_or_mapping)
    if "s_max" not in p:
        warnings.append("vault parametres has no s_max; canonical default 0.40 applied")
    lam = float(p.get("lambda_equite_dt", 0.0))
    mode = "weighted" if lam > 0 else "lexicographic"
    alpha_max = float(p.get("alpha_max", 1.0))
    if alpha_max != 1.0:
        warnings.append(
            f"vault alpha_max={alpha_max} restricts the maths fairness domain [0,1]")
    params = {
        "s_max": float(p.get("s_max", DEFAULT_S_MAX)),
        "unserved_penalty_tnd_per_kg": float(
            p.get("penalite_non_servi_dt_kg", DEFAULT_PENALTY)),
        "lam_eq": lam,
        "mode": mode,
        "alpha_max": alpha_max,
    }
    return params, warnings


def canonical_offers_to_vault(offers: pd.DataFrame, week_map: WeekMap) -> pd.DataFrame:
    """Canonical ``declared_offers`` -> vault ``offres.csv`` rows.

    Only the shared pool (``M2``/``shared``) crosses, mirroring the canonical
    loader; the M3 reserve debit stays on the canonical side.
    """
    need = {"producer_id", "product_id", "week_id", "offer_kg", "pool"}
    missing = need - set(offers.columns)
    if missing:
        raise ValueError(f"bridge: declared_offers missing columns {sorted(missing)}")
    df = offers[offers["pool"].astype(str).isin(["M2", "shared"])].copy()
    return pd.DataFrame({
        "productrice_id": df["producer_id"].astype(str),
        "produit_id": df["product_id"].astype(str),
        "semaine": [week_map.to_semaine(w) for w in df["week_id"]],
        "kg_declares": df["offer_kg"].astype(float),
    })


def canonical_orders_to_vault(
    orders: pd.DataFrame, week_map: WeekMap, *,
    client_by_order: Mapping, delay_by_order: Mapping,
    grade_rank: Mapping | None = None,
) -> pd.DataFrame:
    """Canonical ``group_orders`` -> vault ``commandes_groupees.csv`` rows.

    The canonical contract carries a destination zone, not a client or a
    day-delay; both must be supplied explicitly — never invented here.
    Canonical grades are labels (``"A"``/``"B"``/…, see package
    ``GRADE_RANK_DEFAULT``); vault ``grade_min`` is numeric, so a label needs
    an explicit ``grade_rank`` mapping. Numeric grades pass through.
    """
    need = {"order_id", "product_id", "quantity_kg", "deadline_week_id", "min_grade"}
    missing = need - set(orders.columns)
    if missing:
        raise ValueError(f"bridge: group_orders missing columns {sorted(missing)}")
    no_client = sorted(set(orders["order_id"].astype(str)) - set(client_by_order))
    no_delay = sorted(set(orders["order_id"].astype(str)) - set(delay_by_order))
    if no_client or no_delay:
        raise ValueError(
            "bridge: vault grouped orders need explicit client/delay per order; "
            f"missing client for {no_client[:5]}, delay for {no_delay[:5]}")

    def _grade_min(v) -> int:
        try:
            return int(float(str(v)))
        except (TypeError, ValueError):
            if grade_rank is not None and str(v) in grade_rank:
                return int(grade_rank[str(v)])
            raise ValueError(
                f"bridge: grade_min {v!r} is not numeric and no grade_rank "
                "mapping was supplied") from None

    return pd.DataFrame({
        "commande_id": orders["order_id"].astype(str),
        "client_id": [str(client_by_order[o]) for o in orders["order_id"]],
        "produit_id": orders["product_id"].astype(str),
        "quantite_kg": orders["quantity_kg"].astype(float),
        "semaine": [week_map.to_semaine(w) for w in orders["deadline_week_id"]],
        "delai_max_jours": [int(delay_by_order[o]) for o in orders["order_id"]],
        "grade_min": [_grade_min(v) for v in orders["min_grade"]],
    })


def canonical_allocations_to_vault(
    allocations: Iterable[Mapping], week_map: WeekMap,
    producer_hub: Mapping,
) -> pd.DataFrame:
    """Package M2 allocation rows -> vault ``affectations_M2.csv`` rows."""
    rows = []
    for a in allocations:
        pid = str(a["producer_id"])
        if pid not in producer_hub:
            raise KeyError(f"bridge: no hub mapping for producer {pid!r}")
        rows.append({
            "semaine": week_map.to_semaine(str(a["week_id"])),
            "commande_id": str(a["order_id"]),
            "source_type": "productrice",
            "source_id": pid,
            "hub_source_id": str(producer_hub[pid]),
            "produit_id": str(a["product_id"]),
            "classe_age": None,
            "quantite_kg": float(a["allocated_kg"]),
        })
    cols = ["semaine", "commande_id", "source_type", "source_id",
            "hub_source_id", "produit_id", "classe_age", "quantite_kg"]
    return pd.DataFrame(rows, columns=cols)


def vault_affectations_to_canonical(
    df: pd.DataFrame, week_map: WeekMap,
) -> tuple[list[dict], list[str]]:
    """Vault ``affectations_M2`` -> canonical allocation rows.

    Hub-stock sources (``source_type == "stock"``) have no canonical M2
    equivalent (maths §4 sources are producers only) and are skipped with a
    warning rather than silently relabelled.
    """
    need = {"commande_id", "source_type", "source_id", "produit_id",
            "quantite_kg", "semaine"}
    missing = need - set(df.columns)
    if missing:
        raise ValueError(f"bridge: affectations_M2 missing columns {sorted(missing)}")
    rows: list[dict] = []
    skipped_stock = 0
    for r in df.itertuples(index=False):
        d = r._asdict()
        if str(d["source_type"]) != "productrice":
            skipped_stock += 1
            continue
        rows.append({
            "producer_id": str(d["source_id"]),
            "order_id": str(d["commande_id"]),
            "product_id": str(d["produit_id"]),
            "week_id": week_map.to_week(int(float(d["semaine"]))),
            "allocated_kg": float(d["quantite_kg"]),
        })
    warnings: list[str] = []
    if skipped_stock:
        warnings.append(
            f"bridge: skipped {skipped_stock} hub-stock allocation(s); "
            "canonical M2 sources are producers only (maths §4)")
    return rows, warnings
