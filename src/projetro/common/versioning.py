"""Run identity, file hashing and inputs manifests (maths reference §9.1, §12)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from projetro.common.ids import make_run_id


def sha256_file(path: str | Path, *, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def new_run_dir(runs_root: str | Path, *, run_id: str | None = None) -> Path:
    root = Path(runs_root)
    run_id = run_id or make_run_id()
    run_dir = root / run_id
    for sub in ("solver_logs", "solutions", "kpis"):
        (run_dir / sub).mkdir(parents=True, exist_ok=True)
    return run_dir


def write_json(path: str | Path, payload) -> None:
    Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def write_inputs_manifest(
    run_dir: str | Path,
    *,
    model_version: str,
    data_version: str,
    files: dict[str, str | Path],
    config: dict | None = None,
) -> Path:
    """Record every input file with its hash + canonical metadata."""
    entries = {}
    for name, p in files.items():
        path = Path(p)
        entries[name] = {
            "path": str(path),
            "sha256": sha256_file(path) if path.exists() else None,
            "exists": path.exists(),
        }
    manifest = {
        "run_id": Path(run_dir).name,
        "model_version": model_version,
        "data_version": data_version,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "currency": "TND",
        "mass_unit": "kg",
        "operating_period_unit": "week",
        "m1_planning_period_unit": "month_or_week_as_configured",
        "config": config or {},
        "inputs": entries,
    }
    out = Path(run_dir) / "inputs_manifest.json"
    write_json(out, manifest)
    return out
