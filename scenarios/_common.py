"""Shared entry for the scenario scripts: rich demo data + the terminal viewer."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _ui  # noqa: E402
import data_gen  # noqa: E402


def go(title, story, changes, *, over=None, mutate=None, weeks=3, detail_week=1):
    over = {"horizon_M3_semaines": 2, **(over or {})}  # pip Gurobi licence: 2000 vars max
    sys.exit(_ui.run_scenario(title, story, changes, over=over, mutate=mutate, weeks=weeks,
                              detail_week=detail_week, build=data_gen.build_rich))
