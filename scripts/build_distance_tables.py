"""Build E10 distance tables from the national road graph.

Writes ``block_hub_distances.csv`` and ``zone_hub_distances.csv`` (plus a
summary) into ``data/processed/m1/``. Run after the tiled graph exists and the
candidate hub coordinates are known.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.preprocessing.distance_tables import (  # noqa: E402
    block_points, build_distance_tables, write_distance_tables, zone_points)
from projetro.preprocessing.national_graph import graph_stats, load_national_graph  # noqa: E402


def _load_hubs(cfg: DataConfig, csv: str | None, allow_placeholder: bool) -> pd.DataFrame:
    path = Path(csv) if csv else (Path(cfg.contracts_dir) / "candidate_sites.csv")
    if path.exists():
        df = pd.read_csv(path)
        return df[["hub_id", "lon", "lat"]].drop_duplicates("hub_id").reset_index(drop=True)
    if allow_placeholder:
        jp = Path(cfg.contracts_dir) / "examples" / "candidate_sites.json"
        if jp.exists():
            payload = json.loads(jp.read_text(encoding="utf-8"))
            if payload.get("is_placeholder"):
                print("WARNING: using PLACEHOLDER hub coordinates (smoke test only)",
                      file=sys.stderr)
            rows = pd.DataFrame(payload["rows"])
            return rows[["hub_id", "lon", "lat"]].drop_duplicates("hub_id").reset_index(drop=True)
    raise SystemExit(f"no real hubs: {path} absent. Pass --hubs or --allow-placeholder-hubs.")


def main() -> int:
    cfg = DataConfig.from_env(PROJECT_ROOT)
    ap = argparse.ArgumentParser()
    ap.add_argument("--tiles", default=str(Path(cfg.processed_dir) / "tiles"))
    ap.add_argument("--limit-tiles", type=int, default=0)
    ap.add_argument("--hubs", default=None)
    ap.add_argument("--allow-placeholder-hubs", action="store_true")
    ap.add_argument("--blocks", default=str(Path(cfg.processed_dir) / "grid" / "adaptive_grid.csv"))
    ap.add_argument("--block-context", default=str(Path(cfg.processed_dir) / "m1" / "block_context.csv"))
    ap.add_argument("--limit-blocks", type=int, default=0)
    ap.add_argument("--limit-hubs", type=int, default=0)
    ap.add_argument("--out", default=str(Path(cfg.processed_dir) / "m1"))
    args = ap.parse_args()

    t0 = time.perf_counter()
    G = load_national_graph(args.tiles, limit=args.limit_tiles)
    stats = graph_stats(G)
    print(f"graph: {stats}", file=sys.stderr)

    grid = pd.read_csv(args.blocks)
    ctx = pd.read_csv(args.block_context) if Path(args.block_context).exists() else None
    if ctx is None:
        print("WARNING: block_context.csv absent; zone table not produced", file=sys.stderr)
    blocks = block_points(grid, ctx)
    if args.limit_blocks:
        blocks = blocks.head(args.limit_blocks)
    zones = zone_points(blocks)

    hubs = _load_hubs(cfg, args.hubs, args.allow_placeholder_hubs)
    if args.limit_hubs:
        hubs = hubs.head(args.limit_hubs)

    def _progress(i, n, hub):
        print(f"[{i}/{n}] hub {hub}", file=sys.stderr)

    bdf, zdf = build_distance_tables(G, blocks, hubs, zones, progress=_progress)
    summary = {
        "graph": stats,
        "hubs": int(len(hubs)),
        "blocks": int(len(blocks)),
        "zones": int(len(zones)),
        "block_reachable_pct": float(bdf["road_available"].mean() * 100) if len(bdf) else 0.0,
        "zone_reachable_pct": float(zdf["road_available"].mean() * 100) if len(zdf) else 0.0,
        "seconds": round(time.perf_counter() - t0, 1),
        "direction_rule": "collection uses reversed graph; delivery uses forward graph",
    }
    written = write_distance_tables(args.out, bdf, zdf, summary)
    print(json.dumps({"summary": summary, "written": written}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
