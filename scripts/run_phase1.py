"""Unified Phase-1 workflow: E1-E19 compile -> readiness -> build -> M1 solve -> (opt) M2.

Stages (run any subset with --stage):
  hubs      build public-proxy candidate hubs + [A] contracts from OSM industrial land
  compile   compile canonical M1 tables (E1-E19) into data/processed/m1 or a proxy root
  readiness audit canonical M1 inputs (blockers/warnings)
  build     load and validate M1Inputs
  solve     solve M1 and write canonical §3.7 outputs
  m2        run M2 grouped-order allocation from M1 outputs
  all       hubs -> compile -> readiness -> build -> solve -> m2

Modes:
  --label demo        synthetic fixture (restricted license OK)
  --label public_proxy OSM industrial hubs + [A] priors, official: false
  --from-data         real [T] contracts in data/contracts (full license for national)

Everything demo/proxy is labelled official: false and can be re-pointed to real
[T] tables later without touching this script.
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
from projetro.common.io import MissingDataError  # noqa: E402
from projetro.m1.build_from_data import (
    audit, build_from_data, load_params, write_readiness,  # noqa: E402
)
from projetro.m1.compile_tables import CompileBlocked, compile_m1_tables  # noqa: E402
from projetro.m1.demo import make_demo_inputs  # noqa: E402
from projetro.m1.pipeline import run_m1  # noqa: E402
from projetro.m2.demo import make_demo_inputs as make_m2_demo_inputs  # noqa: E402
from projetro.m2.pipeline import run_m2  # noqa: E402
from projetro.m2.readiness import build_m2_inputs  # noqa: E402
from projetro.m1.public_proxy import build_public_proxy  # noqa: E402


def _summary(report: dict) -> dict:
    return {k: report.get(k) for k in
            ("status_name", "obj", "bound", "mip_gap", "runtime_s")}


def stage_hubs(cfg, *, out_root, scope, max_blocks, max_sites,
               scenarios, periods, label):
    manifest = build_public_proxy(
        cfg, out_root=out_root, scope=scope, max_blocks=max_blocks,
        max_sites=max_sites, scenarios=scenarios, periods=periods)
    manifest["label"] = label
    (Path(out_root) / "workflow_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def stage_compile(cfg, *, m1_root, contracts_dir, label, meta_extra):
    try:
        res = compile_m1_tables(
            cfg, out_dir=m1_root, m1_root=m1_root, contracts_dir=contracts_dir,
            label=label, meta_extra=meta_extra)
    except CompileBlocked as exc:
        print(json.dumps({"compile_blockers": exc.blockers}, indent=2),
              file=sys.stderr)
        return None, 2
    print(json.dumps({"compiled": res.stats, "warnings": res.warnings,
                      "kind": res.meta.get("kind")}, indent=2))
    return res, 0


def stage_readiness(cfg, *, m1_root, contracts_dir):
    r = audit(cfg, m1_root=m1_root, contracts_dir=contracts_dir)
    path = Path(m1_root) / "m1_input_readiness.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(r.to_dict(), indent=2), encoding="utf-8")
    print(json.dumps(r.to_dict(), indent=2))
    return r


def stage_build(cfg, *, m1_root, contracts_dir):
    try:
        inp = build_from_data(cfg, m1_root=m1_root, contracts_dir=contracts_dir)
    except MissingDataError as exc:
        print(str(exc), file=sys.stderr)
        return None, None, 2
    reg_path = Path(contracts_dir) / "producer_registry.csv"
    registry = pd.read_csv(reg_path) if reg_path.exists() else None
    return inp, registry, 0


def stage_solve(inp, *, registry, run_dir, variant, mip_gap, time_limit, threads,
                quiet):
    report = run_m1(inp, variant=variant, run_dir=run_dir,
                    producer_registry=registry, quiet=quiet,
                    mip_gap=mip_gap, time_limit_s=time_limit, threads=threads)
    print(json.dumps(_summary(report), indent=2, default=str))
    return report


def stage_m2(cfg, *, m1_run_dir, run_dir, mode):
    try:
        inp = build_m2_inputs(cfg, run_dir=m1_run_dir)
    except ValueError as exc:
        print("M2 blocked (needs real [T] contracts / m2 params):", file=sys.stderr)
        print(str(exc), file=sys.stderr)
        return None, 2
    report = run_m2(inp, run_dir=run_dir, mode=mode)
    print(json.dumps({
        "status": report.get("status_name"),
        "method": report.get("method"),
        "cost_tnd": report.get("cost_tnd"),
        "kpis": (report.get("solution") or {}).get("kpis"),
        "written": report.get("written"),
    }, indent=2, default=str))
    return report, 0 if report.get("solution") is not None else 3


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage", nargs="+", default=["all"],
                    choices=["hubs", "compile", "readiness", "build", "solve",
                             "m2", "all"])
    ap.add_argument("--label", default="public_proxy",
                    choices=["demo", "public_proxy"])
    ap.add_argument("--from-data", action="store_true",
                    help="use real [T] contracts in data/contracts")
    ap.add_argument("--out-root", default="data/phase1_work")
    ap.add_argument("--m1-run-dir", default=None)
    ap.add_argument("--m2-run-dir", default=None)
    ap.add_argument("--scope", default="pilot", choices=["pilot", "national"])
    ap.add_argument("--max-blocks", type=int, default=200)
    ap.add_argument("--max-sites", type=int, default=10)
    ap.add_argument("--scenarios", type=int, default=3)
    ap.add_argument("--periods", type=int, default=12)
    ap.add_argument("--variant", default="expected",
                    choices=["expected", "worst", "cvar"])
    ap.add_argument("--mip-gap", type=float, default=None)
    ap.add_argument("--time-limit", type=float, default=None)
    ap.add_argument("--threads", type=int, default=None)
    ap.add_argument("--m2-mode", choices=["lexicographic", "weighted"],
                    default="lexicographic")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    stages = args.stage
    if "all" in stages:
        stages = ["hubs", "compile", "readiness", "build", "solve", "m2"]

    cfg = DataConfig.from_env(PROJECT_ROOT)
    out_root = Path(args.out_root)
    m1_root = out_root / "m1"
    contracts = out_root / "contracts"
    m1_run_dir = Path(args.m1_run_dir or out_root / "m1_run")
    m2_run_dir = Path(args.m2_run_dir or out_root / "m2_run")

    if args.from_data:
        real_m1 = Path(cfg.processed_dir) / "m1"
        real_contracts = Path(cfg.contracts_dir)
        m1_run_dir = Path(args.m1_run_dir or PROJECT_ROOT / "data" / "outputs" / "m1")
        m2_run_dir = Path(args.m2_run_dir or PROJECT_ROOT / "data" / "outputs" / "m2")

        if "compile" in stages:
            _, compile_rc = stage_compile(
                cfg, m1_root=real_m1, contracts_dir=real_contracts,
                label="real_compiled",
                meta_extra={"source": "real_[T]_contracts"})
            if compile_rc != 0:
                return 2
        if "readiness" in stages:
            r = stage_readiness(cfg, m1_root=real_m1, contracts_dir=real_contracts)
            if not r.ready:
                return 2
        if "build" in stages:
            inp, registry, rc = stage_build(cfg, m1_root=real_m1,
                                            contracts_dir=real_contracts)
            if rc != 0:
                return rc
        if "solve" in stages:
            stage_solve(inp, registry=registry, run_dir=m1_run_dir,
                        variant=args.variant, mip_gap=args.mip_gap,
                        time_limit=args.time_limit, threads=args.threads,
                        quiet=args.quiet)
        if "m2" in stages:
            _, rc = stage_m2(cfg, m1_run_dir=real_m1, run_dir=m2_run_dir,
                             mode=args.m2_mode)
            return rc
        return 0

    # demo / public_proxy path
    manifest = None
    if "hubs" in stages:
        manifest = stage_hubs(cfg, out_root=out_root, scope=args.scope,
                              max_blocks=args.max_blocks, max_sites=args.max_sites,
                              scenarios=args.scenarios, periods=args.periods,
                              label=args.label)
        print(json.dumps({"hub_manifest": manifest["stats"], "label": args.label,
                          "official": False}, indent=2))

    if manifest is None:
        manifest = {"files": {"m1": str(m1_root), "contracts": str(contracts)},
                    "stats": {}, "assumptions": [], "sources": {}}
    else:
        m1_root = Path(manifest["files"]["m1"])
        contracts = Path(manifest["files"]["contracts"])

    if "compile" in stages:
        _, compile_rc = stage_compile(cfg, m1_root=m1_root,
                                      contracts_dir=contracts, label=args.label,
                                      meta_extra={"scope": args.scope,
                                                  "assumptions":
                                                      manifest.get("assumptions", []),
                                                  "sources": manifest.get("sources", {})})
        if compile_rc != 0:
            return 2
    if "readiness" in stages:
        r = stage_readiness(cfg, m1_root=m1_root, contracts_dir=contracts)
        if not r.ready:
            return 2
    if "build" in stages:
        inp, registry, rc = stage_build(cfg, m1_root=m1_root,
                                        contracts_dir=contracts)
        if rc != 0:
            return rc
    if "solve" in stages:
        stage_solve(inp, registry=registry, run_dir=m1_run_dir,
                    variant=args.variant, mip_gap=args.mip_gap,
                    time_limit=args.time_limit, threads=args.threads,
                    quiet=args.quiet)
    if "m2" in stages:
        _, m2_rc = stage_m2(cfg, m1_run_dir=m1_run_dir, run_dir=m2_run_dir,
                            mode=args.m2_mode)
        if m2_rc != 0:
            print("M1 solved; M2 deferred until real [T] contracts are provided.",
                  file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
