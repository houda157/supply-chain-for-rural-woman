"""Default UI is the team's multipage app (app/serveur.py); canonical dashboard behind a flag."""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_dashboard.py"


def _load():
    spec = importlib.util.spec_from_file_location("run_dashboard", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_default_ui_is_multipage_app():
    mod = _load()
    default = mod.app_path()
    assert default.name == "serveur.py" and default.parent.name == "app"
    assert default.exists()


def test_canonical_ui_still_available():
    mod = _load()
    canon = mod.app_path(canonical=True)
    assert canon.name == "app.py" and canon.parent.name == "dashboard"
    assert canon.exists()
