"""Build real block_context.csv from the local OSM PBF.

  python scripts\\build_block_context_osm.py
  python scripts\\build_block_context_osm.py --force

Extracts forest/wood polygons, post offices and waterways once into
data/processed/osm/osm_public_layers.gpkg, then writes
data/processed/m1/block_context.csv with dist_to_forest_km and dist_to_post_km.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.preprocessing.osm_public import build_block_context  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pbf", default=None)
    ap.add_argument("--layers", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--force", action="store_true", help="re-extract the PBF")
    args = ap.parse_args(argv)

    cfg = DataConfig.from_env(project_root=Path(__file__).resolve().parents[1])
    try:
        report = build_block_context(cfg, out_dir=args.out, pbf=args.pbf,
                                     layers_path=args.layers, force=args.force)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(report, indent=2))
    if report["blocks"]["written"] == 0:
        print("ERROR: no blocks matched a zone", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
