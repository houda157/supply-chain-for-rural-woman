"""Launch the Streamlit UI (thin wrapper).

Default is the team's multipage interface (`app/serveur.py`, MapLibre map;
install deps first: ``python -m pip install -r requirements.txt``):

  python scripts/run_dashboard.py

Canonical single-page dashboard (Plotly map over canonical M1 outputs):

  python scripts/run_dashboard.py --canonical
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def app_path(canonical: bool = False) -> Path:
    """Entrypoint chosen by the launcher (pure helper for tests)."""
    return ROOT / "dashboard" / "app.py" if canonical else ROOT / "app" / "serveur.py"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--canonical", action="store_true",
                    help="launch the canonical dashboard (dashboard/app.py) "
                         "instead of the multipage UI (app/serveur.py)")
    args = ap.parse_args(argv)
    app = app_path(args.canonical)
    return subprocess.call([sys.executable, "-m", "streamlit", "run", str(app)])


if __name__ == "__main__":
    raise SystemExit(main())
