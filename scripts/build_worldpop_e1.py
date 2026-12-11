"""Phase 1 runner: aggregate real WorldPop female 15-64 (M1 E1)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.preprocessing.worldpop import write_female_15_64  # noqa: E402


def main() -> int:
    raw = PROJECT_ROOT / "data" / "raw" / "worldpop"
    out = PROJECT_ROOT / "data" / "processed" / "worldpop_female_15_64_100m.tif"
    info = write_female_15_64(raw, out)
    (PROJECT_ROOT / "data" / "processed" / "worldpop_e1_summary.json").write_text(
        json.dumps(info, indent=2), encoding="utf-8")
    print(f"[worldpop] bands={info['n_bands']} shape={info['shape']}")
    print(f"[worldpop] national female 15-64 = {info['total_female_15_64']:,.0f}")
    print(f"[worldpop] wrote {info['path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
