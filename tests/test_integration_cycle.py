"""M1 -> M6 chained on one consistent data set: contracts (columns) and cross-module sums."""
import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_demo_cycle.py"


@pytest.mark.parametrize("extra", [[], ["distance_max_rattachement_km=14", "n_max_hubs=3"]],
                         ids=["one_hub", "three_hubs"])
def test_cycle_is_coherent(tmp_path, monkeypatch, extra):
    spec = importlib.util.spec_from_file_location("run_demo_cycle", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    argv = ["run_demo_cycle", "--data-dir", str(tmp_path / "d"), "--weeks", "3"]
    monkeypatch.setattr(sys, "argv", argv + (["--set"] + extra if extra else []))
    assert mod.main() == 0


def test_scenario_data_set_with_r3_loop(tmp_path):
    """The rich scenario data (17 producers, 5 hubs, 5 products) through M1 -> M6 with the M4<->M5 loop."""
    sys.path[:0] = [str(SCRIPT.parent), str(SCRIPT.parents[1] / "scenarios")]
    import data_gen
    import run_demo_cycle as cyc
    problems = cyc.run_cycle(tmp_path / "d", 2, {"horizon_M3_semaines": 2}, build=data_gen.build_rich)
    assert problems == []
