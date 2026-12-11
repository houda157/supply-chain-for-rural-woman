"""Run the labelled public proxy for M1 (official: false).

Builds proxy candidate hubs from OSM industrial land + [A] priors, compiles the
canonical tables into ``data/public_proxy``, then solves. The real path is
untouched; re-point to [T] contracts and run ``run_m1_end_to_end.py`` later.

    python scripts/run_m1_public_proxy.py --scope pilot
    python scripts/run_m1_public_proxy.py --scope national --compile-only
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import pandas as pd  # noqa: E402

from projetro.common.config import DataConfig  # noqa: E402
from projetro.common.gurobi_utils import LicenseCapacityError  # noqa: E402
from projetro.common.io import MissingDataError  # noqa: E402
from projetro.m1.build_from_data import build_from_data  # noqa: E402
from projetro.m1.compile_tables import CompileBlocked, compile_m1_tables  # noqa: E402
from projetro.m1.pipeline import run_m1  # noqa: E402
from projetro.m1.public_proxy import build_public_proxy  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", default="pilot", choices=["pilot", "national"])
    ap.add_argument("--out-root", default=None)
    ap.add_argument("--run-dir", default=str(PROJECT_ROOT / "data" / "outputs" / "m1_public_proxy"))
    ap.add_argument("--max-blocks", type=int, default=60)
    ap.add_argument("--max-sites", type=int, default=5)
    ap.add_argument("--scenarios", type=int, default=1)
    ap.add_argument("--periods", type=int, default=1)
    ap.add_argument("--label", default="public_proxy",
                    help="kind label written into outputs (e.g. 'demo')")
    ap.add_argument("--compile-only", action="store_true")
    ap.add_argument("--variant", default="expected", choices=["expected", "worst", "cvar"])
    ap.add_argument("--mip-gap", type=float, default=None)
    ap.add_argument("--time-limit", type=float, default=None)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    cfg = DataConfig.from_env(PROJECT_ROOT)
    try:
        manifest = build_public_proxy(
            cfg, out_root=args.out_root, scope=args.scope,
            max_blocks=args.max_blocks, max_sites=args.max_sites,
            scenarios=args.scenarios, periods=args.periods)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"proxy_error": str(exc)}, indent=2), file=sys.stderr)
        return 2
    print(json.dumps({"proxy": manifest["stats"], "official": False}, indent=2))

    m1 = Path(manifest["files"]["m1"])
    contracts = Path(manifest["files"]["contracts"])
    try:
        res = compile_m1_tables(
            cfg, out_dir=m1, m1_root=m1, contracts_dir=contracts,
            label=args.label,
            meta_extra={"scope": args.scope, "label": args.label,
                        "assumptions": manifest["assumptions"],
                        "sources": manifest["sources"]})
    except CompileBlocked as exc:
        print(json.dumps({"compile_blockers": exc.blockers}, indent=2), file=sys.stderr)
        return 2
    print(json.dumps({"compiled": res.stats, "warnings": res.warnings}, indent=2))
    if args.compile_only:
        return 0

    try:
        inp = build_from_data(cfg, m1_root=m1, contracts_dir=contracts)
    except MissingDataError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    reg_path = contracts / "producer_registry.csv"
    registry = pd.read_csv(reg_path) if reg_path.exists() else None
    try:
        report = run_m1(inp, variant=args.variant, run_dir=args.run_dir,
                        producer_registry=registry, quiet=args.quiet,
                        mip_gap=args.mip_gap, time_limit_s=args.time_limit)
    except LicenseCapacityError as exc:
        print(json.dumps({"license_capacity": str(exc),
                          "hint": "use --compile-only or a smaller pilot"}, indent=2),
              file=sys.stderr)
        return 3

    public = {k: report.get(k) for k in
              ("status_name", "obj", "bound", "mip_gap", "runtime_s")}
    public.update({"official": False, "kind": args.label, "scope": args.scope,
                   "proxy_manifest": str(Path(manifest["files"]["m1"]).parents[1] /
                                         "proxy_manifest.json"),
                   "written": report.get("written", {})})
    Path(args.run_dir).mkdir(parents=True, exist_ok=True)
    (Path(args.run_dir) / "proxy_run.json").write_text(
        json.dumps(public, indent=2, default=str), encoding="utf-8")
    report_path = Path(args.run_dir) / "m1_report.json"
    if report_path.exists():
        body = json.loads(report_path.read_text(encoding="utf-8"))
        body.update({"official": False, "kind": "public_proxy", "scope": args.scope,
                     "warning": "Public proxy only; not for operational decisions.",
                     "assumptions": manifest["assumptions"]})
        report_path.write_text(json.dumps(body, indent=2, ensure_ascii=False),
                               encoding="utf-8")
    print(json.dumps(public, indent=2, default=str))
    return 0 if report.get("status_name") == "OPTIMAL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
