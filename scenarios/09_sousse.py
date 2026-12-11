"""Sahel coast run: Sousse/Monastir/Mahdia hubs, Kairouan+Zaghouan supply.
python scenarios/09_sousse.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _ui import run_scenario  # noqa: E402
from data_regions import build_sousse  # noqa: E402

sys.exit(run_scenario(
    "09 · Sousse — Sahel olive coast, Tunis market",
    "Olive oil and rosemary from the Sousse hinterland and Kairouan steppe, "
    "honey and oregano from the Mahdia coast and Zaghouan hills, sold in "
    "Sousse, Monastir, Mahdia and Tunis. Watch M1 pick hubs on the coast, "
    "then each week flow M2 → M3 → M4 → M5 → M6.",
    ["data_regions.build_sousse: 17 producers, 5 candidate hubs, 4 client zones (seed 23)"],
    over={"horizon_M3_semaines": 2}, weeks=3, build=build_sousse))
