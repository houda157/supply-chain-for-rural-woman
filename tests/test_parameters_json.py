"""config/parameters.json is the single explained parameter source; synthetic
folder is a drop-in replaceable input (final demo runs from it unchanged)."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARAMS = ROOT / "config" / "parameters.json"
SCRIPT = ROOT / "scripts" / "run_final_demo.py"
SYNTHETIC = ROOT / "data" / "synthetic_tunisia_2026"


def test_parameters_json_complete_and_explained():
    cfg = json.loads(PARAMS.read_text(encoding="utf-8"))
    assert "how_to_change" in cfg["meta"] and "missing_for_real_use" in cfg["meta"]
    assert cfg["canonical_m2"]["s_max"]["value"] == 0.4
    assert cfg["canonical_m2"]["mode"]["value"] == "lexicographic"
    vault = cfg["vault_shared"]
    assert len(vault) >= 60
    for cle, entry in vault.items():
        assert set(entry) >= {"value", "unit", "owner", "source", "description"}, cle
        assert entry["description"].strip(), cle
    assert vault["s_max"]["value"] == 0.4 and vault["alpha_max"]["value"] == 1.0


def test_final_demo_runs_from_synthetic_folder(tmp_path, monkeypatch):
    assert (SYNTHETIC / "README.md").exists()
    assert (SYNTHETIC / "parametres.csv").exists()
    spec = importlib.util.spec_from_file_location("run_final_demo", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(sys, "argv", [
        "run_final_demo", "--data-dir", str(tmp_path / "d"),
        "--input-dir", str(SYNTHETIC),
        "--weeks", "2", "--scale", "1", "--feedback-passes", "1"])
    assert mod.main() == 0
