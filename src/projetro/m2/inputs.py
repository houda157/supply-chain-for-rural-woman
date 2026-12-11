"""M2 input contract: validated tables for the grouped-order allocation LP (§4).

Solver-agnostic container, built either from the demo fixture or from real files
(see :mod:`projetro.m2.readiness`). Nothing here invents values: missing grades,
costs or periods raise :class:`ValidationError`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from projetro.common.validation import ValidationError

GRADE_RANK_DEFAULT = {"A": 3, "B": 2, "C": 1}


@dataclass
class M2Inputs:
    offers: dict[tuple[str, str, str], float]
    orders: dict[str, dict]
    producer_zone: dict[str, str]
    producer_hub: dict[str, str]
    grades: dict[tuple[str, str], str]
    alloc_cost: dict[tuple[str, str, str], float]
    quota: dict[tuple[str, str, str], float]
    open_hubs: set[str]
    periods: list[str]
    params: dict = field(default_factory=dict)
    reserve_m3: dict[tuple[str, str, str], float] = field(default_factory=dict)
    meta: dict = field(default_factory=dict)

    # --- derived sets ------------------------------------------------------
    def producers(self) -> list[str]:
        return sorted({i for (i, _p, _t) in self.offers})

    def products(self) -> list[str]:
        return sorted({p for (_i, p, _t) in self.offers}
                      | {o["product_id"] for o in self.orders.values()})

    def _params(self) -> dict:
        return {**DEFAULTS, **self.params}

    def period_pos(self) -> dict[str, int]:
        return {t: k for k, t in enumerate(self.periods)}

    def grade_rank(self) -> dict[str, int]:
        return dict(self._params()["grade_rank"])

    # --- validation --------------------------------------------------------
    def validate(self) -> None:
        prm = self._params()
        if not self.orders:
            raise ValidationError("M2: no grouped orders")
        if not self.offers:
            raise ValidationError("M2: no declared offers")
        s_max = float(prm["s_max"])
        if not 0.0 < s_max <= 1.0:
            raise ValidationError(f"M2: s_max must be in (0,1], got {s_max}")
        alpha_max = float(prm.get("alpha_max", 1.0))
        if not 0.0 < alpha_max <= 1.0:
            raise ValidationError(f"M2: alpha_max must be in (0,1], got {alpha_max}")
        rank = {str(k): int(v) for k, v in prm["grade_rank"].items()}

        periods = set(self.periods)
        if len(periods) != len(self.periods):
            raise ValidationError("M2: duplicate period ids")
        pos = self.period_pos()

        for c, o in self.orders.items():
            if float(o["quantity_kg"]) <= 0:
                raise ValidationError(f"M2: order {c} quantity_kg must be > 0")
            if o["deadline_week_id"] not in pos:
                raise ValidationError(f"M2: order {c} deadline {o['deadline_week_id']} not in periods")
            if str(o["min_grade"]) not in rank:
                raise ValidationError(f"M2: order {c} min_grade {o['min_grade']} not in grade_rank")

        for (i, p, t), q in self.offers.items():
            if t not in pos:
                raise ValidationError(f"M2: offer period {t} (producer {i}) not in periods")
            if float(q) < 0:
                raise ValidationError(f"M2: negative offer {i}/{p}/{t}")
            if float(q) > 0 and (i, p) not in self.grades:
                raise ValidationError(f"M2: missing grade for producer {i} product {p}")
            if float(q) > 0 and str(self.grades[(i, p)]) not in rank:
                raise ValidationError(f"M2: unknown grade {self.grades[(i, p)]} for {i}/{p}")

        for key, res in self.reserve_m3.items():
            if float(res) < 0:
                raise ValidationError(f"M2: negative M3 reserve at {key}")
            cap = float(self.quota.get(key, 0.0))
            if float(res) > cap + 1e-9:
                raise ValidationError(
                    f"M2: M3 reserve {res} exceeds sustainable quota {cap} at {key}")


DEFAULTS = {
    "s_max": 0.40,
    "alpha_max": 1.0,
    "max_lead_weeks": 8,
    "chi_buy": False,
    "grade_rank": GRADE_RANK_DEFAULT,
    "unserved_penalty_tnd_per_kg": 5.0,
    "mode": "lexicographic",
    "lam_eq": 1.0,
    "cost_tol_rel": 1e-6,
}


def eligible_allocations(inp: M2Inputs) -> list[tuple[str, str, str]]:
    """(producer, order, week) triples satisfying M2 eligibility E_{i,c,t}."""
    prm = inp._params()
    rank = inp.grade_rank()
    pos = inp.period_pos()
    max_lead = int(prm["max_lead_weeks"])
    out: list[tuple[str, str, str]] = []
    for (i, p, t), q in inp.offers.items():
        if float(q) <= 0:
            continue
        hub = inp.producer_hub.get(i)
        if inp.open_hubs and hub not in inp.open_hubs:
            continue
        g = inp.grades.get((i, p))
        if g is None:
            continue
        gr = rank.get(str(g), -1)
        for c, o in inp.orders.items():
            if o["product_id"] != p:
                continue
            if gr < rank.get(str(o["min_grade"]), 10 ** 9):
                continue
            dl = o["deadline_week_id"]
            if pos[t] > pos[dl]:
                continue
            if pos[dl] - pos[t] > max_lead:
                continue
            out.append((i, c, t))
    return out


def fairness_offers(inp: M2Inputs, elig: list[tuple[str, str, str]]):
    """Return (E_p producers per product, O_eligible[i,p], weeks per product)."""
    pos = inp.period_pos()
    max_lead = int(inp._params()["max_lead_weeks"])
    products = {o["product_id"] for o in inp.orders.values()}
    weeks_p: dict[str, set[str]] = {p: set() for p in products}
    for p in products:
        for c, o in inp.orders.items():
            if o["product_id"] != p:
                continue
            dl = pos[o["deadline_week_id"]]
            for t in inp.periods:
                if pos[t] <= dl and dl - pos[t] <= max_lead:
                    weeks_p[p].add(t)
    e_p: dict[str, set[str]] = {p: set() for p in products}
    for (i, c, _t) in elig:
        e_p[inp.orders[c]["product_id"]].add(i)
    o_elig: dict[tuple[str, str], float] = {}
    for p in products:
        for i in e_p[p]:
            o_elig[(i, p)] = sum(float(inp.offers.get((i, p, t), 0.0))
                                 for t in weeks_p[p])
    return e_p, o_elig, weeks_p
