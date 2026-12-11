"""Memory-bounded OSM PBF bbox extraction.

Streams the whole PBF once and writes a small tile PBF containing only:
  - nodes inside the bbox, and
  - highway ways whose node references are all inside the bbox.

This avoids osmnx loading the entire national road network into RAM at once.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import osmium


@dataclass(frozen=True)
class BBox:
    left: float
    bottom: float
    right: float
    top: float

    def contains(self, lon: float, lat: float) -> bool:
        return self.left <= lon <= self.right and self.bottom <= lat <= self.top


def extract_bbox_pbf(
    src: str | Path,
    dst: str | Path,
    bbox: BBox,
    *,
    highway_only: bool = True,
) -> dict:
    """Write a bbox subset of ``src`` to ``dst`` (PBF). Returns counts."""
    src, dst = Path(src), Path(dst)
    if not src.exists():
        raise FileNotFoundError(f"Missing real OSM PBF: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()

    node_ids: set[int] = set()
    counts = {"nodes": 0, "ways": 0}

    writer = osmium.SimpleWriter(str(dst), overwrite=True)

    class Handler(osmium.SimpleHandler):
        def node(self, n):  # noqa: N802
            loc = n.location
            if loc.valid() and bbox.contains(loc.lon, loc.lat):
                writer.add_node(n)
                node_ids.add(n.id)
                counts["nodes"] += 1

        def way(self, w):  # noqa: N802
            if highway_only and w.tags.get("highway") is None:
                return
            refs = [node.ref for node in w.nodes]
            if len(refs) < 2:
                return
            if all(r in node_ids for r in refs):
                writer.add_way(w)
                counts["ways"] += 1

    try:
        Handler().apply_file(str(src), locations=False)
    finally:
        writer.close()

    counts["pbf_bytes"] = dst.stat().st_size
    counts["bbox"] = (bbox.left, bbox.bottom, bbox.right, bbox.top)
    return counts
