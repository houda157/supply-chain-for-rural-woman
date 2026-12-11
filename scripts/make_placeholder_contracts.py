"""Emit PLACEHOLDER team-data JSON from the contract template.

Every emitted file sets is_placeholder=true and carries a warning. These files
exist only to unblock end-to-end plumbing and shape validation. Loaders MUST
refuse them unless explicitly run with allow_placeholder=True.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = PROJECT_ROOT / "data" / "contracts" / "data_contracts_template.json"
OUT = PROJECT_ROOT / "data" / "contracts" / "examples"

WARNING = ("PLACEHOLDER — NOT REAL DATA. Shapes only. Replace with real [T] values "
           "and set is_placeholder=false before any model run.")


def _rows(ds: dict) -> list[dict]:
    return [{f["name"]: f.get("example_value") for f in ds.get("fields", [])}]


def main() -> int:
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    written = []
    bundle = {}

    for name, ds in template["datasets"].items():
        if "parameters" in ds:
            payload = {
                "_WARNING": WARNING, "dataset": name, "is_placeholder": True,
                "provenance_tag": ds.get("provenance_tag"),
                "parameters": ds["parameters"],
            }
        else:
            payload = {
                "_WARNING": WARNING, "dataset": name, "is_placeholder": True,
                "provenance_tag": ds.get("provenance_tag"),
                "fields": [f["name"] for f in ds.get("fields", [])],
                "rows": _rows(ds),
            }
        if ds.get("placeholder"):
            (OUT / f"{name}.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
            bundle[name] = payload
            written.append(name)
        else:
            payload["is_placeholder"] = False
            real_dir = PROJECT_ROOT / "data" / "contracts"
            (real_dir / f"{name}.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
            written.append(f"{name} (real [K])")

    (OUT / "_all_placeholders.json").write_text(json.dumps({
        "_WARNING": WARNING,
        "is_placeholder": True,
        "note": "Loaders refuse this bundle unless allow_placeholder=True.",
        "datasets": bundle,
    }, indent=2), encoding="utf-8")

    print(f"[placeholders] wrote {len(written)} file(s) to {OUT}")
    for w in written:
        print(f"  - {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
