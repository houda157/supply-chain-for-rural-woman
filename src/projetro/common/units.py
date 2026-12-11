"""Canonical units and unit conversions.

Single source of truth for every physical unit used across M1-M6.
Never mix percent and gradient, km and m, kg and litres without density.
"""

from __future__ import annotations

MASS_UNIT = "kg"
CURRENCY = "TND"
DISTANCE_UNIT = "km"      # model tables (raw OSM is metres)
TIME_UNIT = "h"           # model tables (M5 may use minutes internally)
SLOPE_UNIT = "percent"
VOLUME_UNIT = "m3"
ROAD_RATE_UNIT = "TND/(kg*km)"


def _require_positive(name: str, value: float) -> float:
    if value is None or value <= 0:
        raise ValueError(f"{name} must be a positive number, got {value!r}")
    return float(value)


def litres_to_kg(litres: float, density_kg_per_l: float) -> float:
    """Convert litres to kg. Density is mandatory — never assume water."""
    d = _require_positive("density_kg_per_l", density_kg_per_l)
    if litres < 0:
        raise ValueError("litres must be >= 0")
    return float(litres) * d


def kg_to_litres(kg: float, density_kg_per_l: float) -> float:
    d = _require_positive("density_kg_per_l", density_kg_per_l)
    if kg < 0:
        raise ValueError("kg must be >= 0")
    return float(kg) / d


def km_to_m(km: float) -> float:
    return float(km) * 1000.0


def m_to_km(m: float) -> float:
    return float(m) / 1000.0


def h_to_min(h: float) -> float:
    return float(h) * 60.0


def min_to_h(minutes: float) -> float:
    return float(minutes) / 60.0


def s_to_h(seconds: float) -> float:
    return float(seconds) / 3600.0


def h_to_s(h: float) -> float:
    return float(h) * 3600.0


def percent_to_gradient(percent: float) -> float:
    """10% grade -> 0.10 dimensionless gradient (NOT 10 degrees)."""
    return float(percent) / 100.0


def gradient_to_percent(gradient: float) -> float:
    return float(gradient) * 100.0


def road_leg_cost_per_kg(rate_tnd_per_kg_km: float, distance_km: float) -> float:
    """c^kg = rho * d  [TND/kg]."""
    if rate_tnd_per_kg_km < 0 or distance_km < 0:
        raise ValueError("rate and distance must be >= 0")
    return float(rate_tnd_per_kg_km) * float(distance_km)


def road_leg_cost_total(rate_tnd_per_kg_km: float, distance_km: float, kg: float) -> float:
    """C = rho * d * Q  [TND]."""
    if kg < 0:
        raise ValueError("kg must be >= 0")
    return road_leg_cost_per_kg(rate_tnd_per_kg_km, distance_km) * float(kg)
