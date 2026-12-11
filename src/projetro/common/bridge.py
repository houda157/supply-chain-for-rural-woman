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


# --- vault -> canonical M2 inputs (final-demo direction) ----------------------
# Inverse of GRADE_RANK_DEFAULT in projetro.m2.inputs ({"A":3,"B":2,"C":1}).
GRADE_LABEL_BY_RANK = {3: "A", 2: "B", 1: "C"}


def _grade_label(v, label_by_rank: Mapping[int, str]) -> str:
    try:
        r = int(float(str(v)))
    except (TypeError, ValueError):
        return str(v)  # already a label; package validation will check the rank
    if r not in label_by_rank:
        raise ValueError(f"bridge: numeric grade {v!r} has no label in grade map")
    return str(label_by_rank[r])


def vault_offres_to_canonical(
    offres: pd.DataFrame, grades: pd.DataFrame, week_map: WeekMap, *,
    label_by_rank: Mapping[int, str] | None = None,
) -> tuple[dict, dict]:
    """Vault ``offres.csv`` + ``grades.csv`` -> canonical (offers, grades) dicts."""
    rank = label_by_rank or GRADE_LABEL_BY_RANK
    need_o = {"productrice_id", "produit_id", "semaine", "kg_declares"}
    need_g = {"productrice_id", "produit_id", "grade"}
    if need_o - set(offres.columns) or need_g - set(grades.columns):
        raise ValueError("bridge: offres/grades missing required vault columns")
    offers = {(str(r.productrice_id), str(r.produit_id),
               week_map.to_week(int(float(r.semaine)))): float(r.kg_declares)
              for r in offres.itertuples(index=False)}
    grades_d = {(str(r.productrice_id), str(r.produit_id)): _grade_label(r.grade, rank)
                for r in grades.itertuples(index=False)}
    return offers, grades_d


def vault_commandes_to_canonical(
    commandes: pd.DataFrame, week_map: WeekMap, *,
    price_by_product: Mapping | None = None,
) -> dict:
    """Vault ``commandes.csv`` -> canonical orders dict (grouped + individual).

    Individual orders get ``apply_share_cap=False`` (maths M2‑3 caps grouped
    orders); grouped orders keep the cap. Deadline week is the order week
    itself (vault orders are placed and due within their week).
    """
    need = {"commande_id", "type_commande", "zone_id", "produit_id",
            "quantite_kg", "semaine", "grade_min"}
    missing = need - set(commandes.columns)
    if missing:
        raise ValueError(f"bridge: commandes missing columns {sorted(missing)}")
    orders = {}
    for r in commandes.itertuples(index=False):
        d = r._asdict()
        week = week_map.to_week(int(float(d["semaine"])))
        orders[str(d["commande_id"])] = {
            "product_id": str(d["produit_id"]),
            "zone_id": str(d["zone_id"]),
            "quantity_kg": float(d["quantite_kg"]),
            "deadline_week_id": week,
            "min_grade": _grade_label(d["grade_min"], GRADE_LABEL_BY_RANK),
            "order_price_tnd_per_kg": float(
                (price_by_product or {}).get(str(d["produit_id"]), 0.0)),
            "apply_share_cap": str(d.get("type_commande", "groupee")) == "groupee",
        }
    return orders


def vault_quotas_to_canonical(
    quotas: pd.DataFrame, week_map: WeekMap, *,
    offers: Mapping, producer_zone: Mapping,
) -> dict:
    """Vault ``quotas.csv`` -> canonical quota dict.

    Vault quotas cover harvest categories (frais/seche) only; finished
    products are quota-exempt there (Conventions §4.12). For exempt
    (zone, product, week) combos the cap is set to the summed declared offer
    of producers in that harvest zone — mathematically non-binding (the
    per-producer offer caps already bind tighter), never invented supply.
    """
    need = {"zone_cueillette_id", "produit_id", "semaine", "quota_kg"}
    missing = need - set(quotas.columns)
    if missing:
        raise ValueError(f"bridge: quotas missing columns {sorted(missing)}")
    quota = {(str(r.zone_cueillette_id), str(r.produit_id),
              week_map.to_week(int(float(r.semaine)))): float(r.quota_kg)
             for r in quotas.itertuples(index=False)}
    for (i, p, t), q in offers.items():
        z = str(producer_zone.get(i, "?"))
        quota.setdefault((z, str(p), str(t)), 0.0)
        if (z, str(p), str(t)) not in {
                (str(r.zone_cueillette_id), str(r.produit_id),
                 week_map.to_week(int(float(r.semaine))))
                for r in quotas.itertuples(index=False)}:
            quota[(z, str(p), str(t))] = quota[(z, str(p), str(t))] + float(q)
    return quota


def vault_couts_to_alloc_cost(
    couts_collecte: pd.DataFrame, week_map: WeekMap,
    offer_keys: Iterable[tuple[str, str, str]],
) -> dict:
    """Vault ``couts_collecte.csv`` -> canonical ``alloc_cost`` dict.

    Collection cost is per producer-week in the vault files and applies to
    every product that producer offers that week (single cost source).
    Missing weeks stay missing — package validation then blocks loudly.
    """
    need = {"semaine", "productrice_id", "cout_dt_kg"}
    missing = need - set(couts_collecte.columns)
    if missing:
        raise ValueError(f"bridge: couts_collecte missing columns {sorted(missing)}")
    by_pw = {(str(r.productrice_id), week_map.to_week(int(float(r.semaine)))): float(r.cout_dt_kg)
             for r in couts_collecte.itertuples(index=False)}
    return {(i, p, t): by_pw[(i, t)] for (i, p, t) in offer_keys if (i, t) in by_pw}


def canonical_solution_to_vault_files(
    solution: Mapping, inp, week_map: WeekMap, *,
    producer_zone: Mapping,
) -> dict[str, pd.DataFrame]:
    """Package M2 solution + inputs -> the five vault ``*_M2`` output tables.

    ``offre_restante``/``quota_restant`` are the sequential ledger M3 reads;
    ``non_servis_M2.raison`` is derived from actual eligibility (any eligible
    triple for the order ⇒ ``offre_insuffisante``, else
    ``aucune_source_eligible``), never invented.
    """
    from projetro.m2.inputs import eligible_allocations  # local: avoid cycle

    elig_orders = {c for (_i, c, _t) in eligible_allocations(inp)}
    affectations = canonical_allocations_to_vault(
        solution["allocations"], week_map, inp.producer_hub)

    alloc_by_offer: dict[tuple[str, str, str], float] = {}
    alloc_by_quota: dict[tuple[str, str, str], float] = {}
    for a in solution["allocations"]:
        k = (str(a["producer_id"]), str(a["product_id"]), str(a["week_id"]))
        alloc_by_offer[k] = alloc_by_offer.get(k, 0.0) + float(a["allocated_kg"])
        qk = (str(producer_zone.get(a["producer_id"], "?")),
              str(a["product_id"]), str(a["week_id"]))
        alloc_by_quota[qk] = alloc_by_quota.get(qk, 0.0) + float(a["allocated_kg"])

    offre_rows = [{
        "semaine": week_map.to_semaine(t), "productrice_id": i,
        "produit_id": p, "kg_restant": max(0.0, float(q) - alloc_by_offer.get((i, p, t), 0.0)),
    } for (i, p, t), q in sorted(inp.offers.items())]

    quota_rows = []
    for (z, p, t), cap in sorted(inp.quota.items()):
        rest = float(cap) - alloc_by_quota.get((z, p, t), 0.0) \
            - float(inp.reserve_m3.get((z, p, t), 0.0))
        quota_rows.append({
            "semaine": week_map.to_semaine(t), "zone_cueillette_id": z,
            "produit_id": p, "quota_restant_kg": max(0.0, rest)})

    ns_rows = []
    for o in solution["order_summary"]:
        if float(o["unserved_kg"]) <= 1e-9:
            continue
        ns_rows.append({
            "semaine": week_map.to_semaine(str(inp.orders[o["order_id"]]["deadline_week_id"])),
            "commande_id": str(o["order_id"]),
            "kg_non_servis": float(o["unserved_kg"]),
            "raison": ("offre_insuffisante" if o["order_id"] in elig_orders
                       else "aucune_source_eligible")})

    kpis = solution.get("kpis", {})
    math = solution.get("_math", {}) if isinstance(solution, Mapping) else {}
    # Vault KPIs are per-semaine; the final demo solves one week at a time.
    # Multi-period solutions attribute their totals to the first period.
    t0 = str(inp.periods[0])
    kpi_rows = [
        {"semaine": week_map.to_semaine(t0), "indicateur": "cout_total_dt",
         "element_id": "", "valeur": float(math.get("total_cost_tnd", 0.0)), "unite": "DT"},
        {"semaine": week_map.to_semaine(t0), "indicateur": "kg_servi",
         "element_id": "", "valeur": float(kpis.get("served_kg", 0.0)), "unite": "kg"},
        {"semaine": week_map.to_semaine(t0), "indicateur": "kg_non_servi",
         "element_id": "", "valeur": float(kpis.get("unserved_kg", 0.0)), "unite": "kg"},
    ]
    for f in solution.get("fairness_rates", []):
        kpi_rows.append({
            "semaine": week_map.to_semaine(t0), "indicateur": "alpha_eq",
            "element_id": str(f["product_id"]),
            "valeur": float(f["alpha_eq"]), "unite": ""})
    return {
        "affectations_M2.csv": affectations,
        "offre_restante.csv": pd.DataFrame(offre_rows),
        "quota_restant.csv": pd.DataFrame(quota_rows),
        "non_servis_M2.csv": pd.DataFrame(
            ns_rows, columns=["semaine", "commande_id", "kg_non_servis", "raison"]),
        "kpi_M2.csv": pd.DataFrame(
            kpi_rows, columns=["semaine", "indicateur", "element_id", "valeur", "unite"]),
    }
