"""South-east run: the proven NW rich data set transplanted to Sfax/Gabès/Gafsa.
python scenarios/10_sfax.py

The generator for this region reuses build_rich's exact structure (which is
M1-feasible) and rigidly shifts all coordinates south-east; pairwise
distances are preserved, only geography/names change.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd  # noqa: E402

import data_gen  # noqa: E402
from _ui import run_scenario  # noqa: E402

NAMES = {"H01": "Gabès", "H02": "Gafsa", "H03": "Sfax", "H04": "Sidi Bouzid", "H05": "Tunis sud"}


def build_sfax(d: Path) -> None:
    data_gen.build_rich(d)
    pts = pd.read_csv(d / "points.csv")
    pts["lat"] = (pts["lat"].astype(float) - 2.03).round(5)
    pts["lon"] = (pts["lon"].astype(float) + 1.85).round(5)
    # Keep transplanted points on land: cap longitude by latitude band
    # (approx. Sfax/Gabès coastline; demo-grade, documented in DATA_TO_PROVIDE).
    caps = pts["lat"].map(lambda la: 10.85 if la > 34.2 else 10.15)
    pts["lon"] = pts[["lon"]].assign(lon=[min(lo, cap) for lo, cap in zip(pts["lon"], caps)])["lon"]
    from data_regions import ensure_on_land  # DEM land-mask clamp (west until land)
    pts = ensure_on_land(pts)
    pts["nom"] = [NAMES.get(pid, n) for pid, n in zip(pts["point_id"], pts["nom"])]
    pts.to_csv(d / "points.csv", index=False)


sys.exit(run_scenario(
    "10 · Sfax — olive coast, Gabès oasis, Gafsa steppe",
    "The proven north-west structure transplanted to the south-east: olive "
    "oil from the Sfax groves, honey and herbs from the Gabès oasis and "
    "Gafsa steppe, sold in Sfax, Gabès, Gafsa and Tunis. Long southern "
    "hauls make the M4 channel/shuttle choices and M5 tours bite.",
    ["data_gen.build_rich transplanted: all coordinates shifted (-2.03 lat, +1.85 lon), "
     "hub names relabelled Sfax/Gabès/Gafsa/Sidi Bouzid/Tunis sud"],
    over={"horizon_M3_semaines": 2}, weeks=3, build=build_sfax))
