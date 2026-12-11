"""Final unified demo: package M2 (via bridge) chained into vault M3-M6 + feedback."""
import importlib.util
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_final_demo.py"


def test_final_demo_coherent(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("run_final_demo", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(sys, "argv", [
        "run_final_demo", "--data-dir", str(tmp_path / "d"),
        "--weeks", "2", "--scale", "1", "--feedback-passes", "1"])
    assert mod.main() == 0
    manifest = tmp_path / "d" / "final_demo_manifest.json"
    assert manifest.exists()
    assert (tmp_path / "d" / "couts_corriges.csv").exists()
    assert (tmp_path / "d" / "interdits_flotte.csv").exists()
