"""M1 preprocessing equations E1-E19 (maths reference §3.2).

All functions are pure: they turn measured/team inputs into parameter tables that
the MILP consumes. Anything depending on [T] team data requires that data to be
passed in explicitly; nothing is fabricated here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from projetro.common.units import percent_to_gradient


# --- E1: eligible women / potential pickers ---------------------------------
def e1_eligible_women(female_15_64: dict[str, float], d_forest_km: dict[str, float], *,
                      eps0: float = 0.20, d_forest_max_km: float = 7.5) -> dict[str, dict]:
    """W_b from WorldPop; eps_b=eps0 if within D_forest, else 0; M_pot=eps_b*W_b."""
    if not 0.10 <= eps0 <= 0.30:
        raise ValueError("eps0 prior must lie in [0.10, 0.30] [A]")
    out = {}
    for b, w in female_15_64.items():
        d = d_forest_km.get(b, float("inf"))
        eps = eps0 if d <= d_forest_max_km else 0.0
        out[b] = {"W_b": float(w), "eps_b": eps, "M_pot": eps * float(w)}
    return out


# --- E2: capacity of an active picker ---------------------------------------
def e2_picker_capacity(rho_kg_per_day: float, days: float, *, cap0: float = 440.0) -> float:
    return float(rho_kg_per_day) * float(days)


def e2_block_cap(producer_caps: list[float], *, cap0: float = 440.0,
                 lam_c: float = 0.5, previous_hat: float | None = None) -> float:
    """Block capacity: mean of smoothed producer capacities, else cap0 prior."""
    if not producer_caps:
        return float(cap0)
    if previous_hat is None:
        return sum(producer_caps) / len(producer_caps)
    smoothed = [lam_c * c + (1.0 - lam_c) * previous_hat for c in producer_caps]
    return sum(smoothed) / len(smoothed)


# --- E3: Bass-type recruitment growth ---------------------------------------
def e3_recruitment(N0: float, M_pot: float, p_b: float, q_B: float,
                   nbar_by_year: dict[int, float], years: int) -> dict[int, float]:
    """N_{y+1}=N_y+(p_b+q_B*nbar_y)(M_pot-N_y). N0 is registered active count."""
    if p_b + q_B > 1.0 + 1e-12:
        raise ValueError("Bass condition p0+q_B<=1 violated")
    N = {0: float(N0)}
    for y in range(years):
        nbar = nbar_by_year.get(y, 0.0)
        N[y + 1] = N[y] + (p_b + q_B * nbar) * (M_pot - N[y])
    return N


def e3_access_term(T_walk_h: float, min_hub_time_h: float) -> float:
    return float(T_walk_h) + float(min_hub_time_h)


def e3_recruitment_prob(p0: float, beta: float, A_b: float) -> float:
    return p0 * math.exp(-beta * A_b)


def e3_neighbor_weights(distances: dict[str, float], ell: float) -> dict[str, float]:
    w = {b: math.exp(-d / ell) for b, d in distances.items() if d > 0}
    s = sum(w.values())
    return {b: v / s for b, v in w.items()} if s > 0 else {}


# --- E4-E6: forecast supply, natural ceiling, scenario supply ----------------
def e4_forecast_supply(N_y: float, cap_b: float, mix_bp: dict[str, float]) -> dict[str, float]:
    total = sum(mix_bp.values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError("mixes must sum to 1 per block")
    return {p: float(N_y) * float(cap_b) * mix for p, mix in mix_bp.items()}


def e5_natural_quota(acc_z: float, rot_z: float, area_zp: float, yld_p: float,
                     eps_szp: float, burn_sz: float) -> float:
    return (float(acc_z) * float(rot_z) * float(area_zp) * float(yld_p)
            * float(eps_szp) * (1.0 - float(burn_sz)))


def e6_scenario_supply(S_hat_bp: dict[str, float], Q_nat_zp: dict[str, float],
                       blocks_in_zone: list[str]) -> dict[str, float]:
    out = {}
    for p, s_hat_total in _sum_by_product(S_hat_bp, blocks_in_zone).items():
        q = Q_nat_zp.get(p, 0.0)
        scale = 1.0 if s_hat_total <= 0 else min(1.0, q / s_hat_total)
        for b in blocks_in_zone:
            out[b + "|" + p] = S_hat_bp.get(b + "|" + p, 0.0) * scale
    return out


def _sum_by_product(S_hat_bp: dict[str, float], blocks: list[str]) -> dict[str, float]:
    agg: dict[str, float] = {}
    for key, val in S_hat_bp.items():
        b, p = key.split("|", 1)
        if b in blocks:
            agg[p] = agg.get(p, 0.0) + val
    return agg


# --- E7: seasonal supply -----------------------------------------------------
def e7_seasonal_supply(S_bp: dict[str, float], sea_pt: dict[tuple[str, str], float],
                       periods: list[str]) -> dict[tuple[str, str, str], float]:
    for p in {k[0] for k in sea_pt}:
        s = sum(sea_pt.get((p, t), 0.0) for t in periods)
        if abs(s - 1.0) > 1e-6:
            raise ValueError(f"season weights for {p} sum to {s}, must be 1")
    out = {}
    for key, S in S_bp.items():
        b, p = key.split("|", 1)
        for t in periods:
            out[(b, p, t)] = sea_pt.get((p, t), 0.0) * S
    return out


def e7_block_total(sup_bpt: dict[tuple[str, str, str], float]) -> dict[str, float]:
    out: dict[str, float] = {}
    for (b, p, t), v in sup_bpt.items():
        out[b] = out.get(b, 0.0) + v
    return out


# --- E8-E9: demand and penetration propagation ------------------------------
def e8_demand(zeta_s: float, pop_k: float, pen_k: float, cons_p: float,
              sd_kt: dict[str, float], demB_kpt: float, *, t: str) -> float:
    """SD_{k,t}: period shares for product p (sum to 1). Base demand + committed."""
    if abs(sum(sd_kt.values()) - 1.0) > 1e-6:
        raise ValueError("sd_k,t must sum to 1 per product")
    base = zeta_s * pop_k * pen_k * cons_p * sd_kt.get(t, 0.0)
    return base + float(demB_kpt)


def e9_penetration(pen_y: float, pen_max: float, p_d: float, q_d: float,
                   neighbor_pen: dict[str, float], g_kk: dict[str, float]) -> float:
    contagion = sum(g_kk.get(k2, 0.0) * pen for k2, pen in neighbor_pen.items())
    return pen_y + (p_d + q_d * contagion) * (pen_max - pen_y)


# --- E10: directed path attributes ------------------------------------------
def e10_path_attributes(G, orig, dest):
    """Delegates to the path cache; distance and time are computed separately."""
    from projetro.preprocessing.path_cache import route_alternatives
    return route_alternatives(G, orig, dest)


# --- E11-E12: fuel rate and collection cost per kg ---------------------------
def e11_fuel_rate(kappa0: float, theta: float, grade: float) -> float:
    return float(kappa0) * (1.0 + float(theta) * max(float(grade), 0.0))


def e12_segment_cost(length_km: float, kappa_l_per_km: float, price_tnd_per_l: float,
                     surface_cost_tnd_per_km: float) -> float:
    return float(length_km) * (kappa_l_per_km * price_tnd_per_l + surface_cost_tnd_per_km)


def e12_collection_cost_per_kg(fday_tnd: float, n_trips: float, segment_cost_out: float,
                               segment_cost_back: float, wage_tnd_per_h: float,
                               T_out_h: float, T_back_h: float, payload_kg: float,
                               load_factor: float) -> float:
    if n_trips <= 0:
        raise ValueError("n_trips must be > 0")
    if payload_kg <= 0 or not (0 < load_factor <= 1):
        raise ValueError("payload must be > 0 and 0 < load_factor <= 1")
    trip = (fday_tnd / n_trips + segment_cost_out + segment_cost_back
            + wage_tnd_per_h * (T_out_h + T_back_h))
    return trip / (payload_kg * load_factor)


# --- E13: walking access to a road ------------------------------------------
def e13_walk_speed(slope_percent: float) -> float:
    g = percent_to_gradient(slope_percent)
    return 6.0 * math.exp(-3.5 * abs(g + 0.05))


def e13_walk_time_h(lengths_km: list[float], slopes_percent: list[float]) -> float:
    if len(lengths_km) != len(slopes_percent):
        raise ValueError("length and slope lists must align")
    return sum(l / e13_walk_speed(s) for l, s in zip(lengths_km, slopes_percent))


# --- E14: hub-to-zone delivery cost -----------------------------------------
def e14_delivery_cost_per_kg(fday_tnd: float, n_trips: float, segment_cost_out: float,
                             segment_cost_back: float, wage_tnd_per_h: float,
                             T_out_h: float, T_back_h: float, payload_kg: float,
                             load_factor_del: float) -> float:
    return e12_collection_cost_per_kg(fday_tnd, n_trips, segment_cost_out, segment_cost_back,
                                      wage_tnd_per_h, T_out_h, T_back_h, payload_kg,
                                      load_factor_del)


# --- E15: La Poste eligibility and tariff -----------------------------------
def e15_tariff(weight_kg: float, *, fixed_tariff_tnd: float = 4.300,
               per_extra_kg_tnd: float = 0.300, base_kg: float = 2.0,
               max_weight_kg: float = 30.0) -> float:
    if weight_kg <= 0:
        raise ValueError("weight must be > 0")
    if weight_kg > max_weight_kg:
        raise ValueError("exceeds La Poste max weight")
    extra = max(0.0, math.ceil(weight_kg - base_kg))
    return fixed_tariff_tnd + per_extra_kg_tnd * extra


def e15_cost_per_kg(weight_kg: float, **kwargs) -> float:
    return e15_tariff(weight_kg, **kwargs) / weight_kg


def e15_eligible(d_post_km: float, products_post_eligible: bool, *,
                 d_max_post_km: float = 30.0) -> bool:
    return bool(products_post_eligible) and d_post_km <= d_max_post_km


# --- E16: closure probability and scenarios ---------------------------------
def e16_closure_probability(beta0: float, coeffs: dict[str, float], features: dict[str, float],
                            severity: float) -> float:
    z = beta0 + sum(coeffs.get(f, 0.0) * val for f, val in features.items())
    p = 1.0 / (1.0 + math.exp(-z))
    return min(1.0, severity * p)


# --- E17: candidate-site feasibility ----------------------------------------
def e17_feasible(*, g_h: float, g_max: float, water_ok: bool, d_oued_m: float,
                 d_flood_m: float, land_cover: str, forbidden_classes: set[str],
                 protected: bool, d_road_m: float, d_road_max_m: float,
                 build_option: str, existing_building_area_m2: float,
                 min_retrofit_area_m2: float, allow_new_build: bool) -> bool:
    if g_h > g_max and g_h > 0:
        return False
    if not water_ok:
        return False
    if d_oued_m < d_flood_m:
        return False
    if land_cover in forbidden_classes:
        return False
    if protected:
        return False
    if d_road_m > d_road_max_m:
        return False
    if build_option.startswith("retrofit") and existing_building_area_m2 < min_retrofit_area_m2:
        return False
    if build_option.startswith("new") and not allow_new_build:
        return False
    return True


# --- E18: site capex and annualization --------------------------------------
def e18_crf(rate: float, years: int) -> float:
    if years <= 0:
        raise ValueError("years must be > 0")
    if rate == 0:
        return 1.0 / years
    f = (1.0 + rate) ** years
    return rate * f / (f - 1.0)


def e18_capex_new(area_m2: float, land_tnd: float, bld_tnd_per_m2: float,
                  a_g: float, g_h: float, a_a: float, alt_h_m: float,
                  c_acc: float, d_road_m: float, c_el: float, d_el_m: float) -> float:
    return (area_m2 * (land_tnd + bld_tnd_per_m2 * (1.0 + a_g * g_h + a_a * alt_h_m / 1000.0))
            + c_acc * d_road_m + c_el * d_el_m)


def e18_capex_retrofit(area_m2: float, bld_tnd_per_m2: float) -> float:
    return area_m2 * bld_tnd_per_m2


def e18_annualized(capex_tnd: float, crf: float, opex_fix_tnd_per_year: float) -> float:
    return capex_tnd * crf + opex_fix_tnd_per_year


# --- E19: sparse assignment arcs -------------------------------------------
def e19_feasible_arcs(tau: dict[tuple[str, str], float], length_km: dict[tuple[str, str], float],
                      time_h: dict[tuple[str, str], float], *, L_max_km: float,
                      T_max_fresh_h: float | None, fresh: bool,
                      hub_available: dict[str, bool], road_available: dict[tuple[str, str], bool],
                      knn: int = 5) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    blocks = {b for (b, _h) in tau}
    for b in blocks:
        cands = []
        for (b2, h), t in tau.items():
            if b2 != b:
                continue
            if not hub_available.get(h, False) or not road_available.get((b, h), False):
                continue
            if length_km.get((b, h), float("inf")) > L_max_km:
                continue
            if fresh and T_max_fresh_h is not None and time_h.get((b, h), float("inf")) > T_max_fresh_h:
                continue
            cands.append((t, h))
        cands.sort()
        out[b] = [h for _t, h in cands[:knn]]
    return out
