# Projet RO — Supply-chain optimization for rural women (M1–M6)

Collection / quality-control / storage hubs for Tunisian forest products collected by women.
Olive and hub transformation are **out of scope**.

- **Maths & interfaces:** [`Projet_RO_Reference_Mathematique_Consolidee_v1.1.md`](Projet_RO_Reference_Mathematique_Consolidee_v1.1.md)
- **M1 end to end:** [`docs/M1_END_TO_END.md`](docs/M1_END_TO_END.md)
- **M2 end to end:** [`docs/M2_END_TO_END.md`](docs/M2_END_TO_END.md)
- **Data sources & file formats:** [`docs/DATA_SOURCES_AND_FORMATS.md`](docs/DATA_SOURCES_AND_FORMATS.md)
- **Source manifest:** [`data/registry/source_manifest.csv`](data/registry/source_manifest.csv)

## Non-negotiable policies

1. **Gurobi-first.** Every LP/MILP (M1–M6) uses `gurobipy`. Graph shortest-path/GIS use native tools (`networkx`, `osmnx`, `rasterio`), not Gurobi.
2. **Real data only.** No synthetic values. Loaders fail loud when a required real file is missing.
3. **Provenance tags** on every scalar: `[V]` verified, `[K]` known public, `[A]` documented assumption, `[T]` to be collected.
4. **One quantity consumed once; one cost, one owner.** M1 costs are strategic estimates; M5 costs are realized and recalibrate — never added as separate expenses.
5. **Two time axes.** M1 uses `m1_period_id` (strategic). M2–M6 use ISO `week_id` (`YYYY-Www`). Never equate them.

## Environment

- Python 3.13, `gurobipy 13`, `pandas 3`, `pyarrow`, `networkx`, `pydantic`, `pyyaml`, `pytest`.
- **Gurobi license:** installed license is *restricted, non-production, expires 2027-11-29* (≈2000 vars/constrs). Tiny tests run now; real M1/M5 need an academic/full license. Set `PROJETRO_GUROBI_RESTRICTED=0` once the full license is installed.
- GIS extras (optional): `pip install -e ".[geo]"` → `osmnx`, `geopandas`, `rasterio`, `pyproj`.

## Install & test

```powershell
pip install -e ".[dev]"
pytest
```

## M2 + dashboard quickstart

```powershell
# 1. run the allocation demo (restricted license is enough)
python scripts\run_m2.py --demo --run-dir data\outputs\m2_demo

# 2. if M1 demo outputs exist, point the dashboard at them
python scripts\run_m1.py --demo --run-dir data\outputs\m1_demo
python scripts\run_dashboard.py        # opens Streamlit in the browser
```

The dashboard shows M1 hubs/capacities/costs, M2 allocations/orders/fairness,
and a Tunisia map (ADM2 polygons shaded by WorldPop female 15–64, open hubs).
Map tiles use OpenStreetMap; tables work offline.

## Repository layout

```
src/projetro/
  common/        units, ids, schemas, validation, io, versioning, gurobi_utils, config
  preprocessing/ road graph, path cache, scenarios, transport costs, grid   (Phase 1)
  m1/            hub location MILP (Gurobi)                                 (Phase 2)
  m2/            grouped-order allocation LP (Gurobi)                       (Phase 3)
  m3/            inventory schema + conservation only (solver blocked)      (Phase 4)
  m4/            weekly flow LP (Gurobi, duals)                             (Phase 6)
  m5/            filter + VRPTW MILP (Gurobi)                               (Phase 7)
  m6/            pricing PLM (Gurobi, source-exact)                         (Phase 5)
tests/           test_units, test_contracts, test_gurobi_smoke
data/
  raw/           real binaries (OSM/DEM/WorldPop/DGF/INS) — not committed
  contracts/     team-supplied CSVs (schemas in docs) — fail-loud if absent
  processed/     generated parquet
  scenarios/     closure files + probabilities
  registry/      source_manifest.csv, parameters.csv
runs/<run_id>/   solver_logs/, solutions/, kpis/, inputs_manifest.json
```

## Real data already available on this machine

Root: `C:\Users\HP\Downloads\data\SmartCapex_COMPLETE_DATA_PACK\03_Matrices_et_Donnees_Spatiales\`
(override with env var `PROJETRO_DATA_ROOT`).

- `tunisia-260925.osm.pbf` — OSM Tunisia, 2025-09-25 (roads → M1/M4/M5)
- `tunisia_adm2_geoboundaries.geojson` — admin boundaries
- `tun_pop_2024_CN_100m_R2025A_v1.tif` — WorldPop total population 100 m
- `copernicus_glo30_N30..N37_E007..E011.tif` — Copernicus GLO-30 DEM (slope → M1 E17)

Fetchable real data (see `docs/DATA_SOURCES_AND_FORMATS.md` §2): WorldPop female 15–64 age-sex TIFs (M1 E1), DGF/FAO-IFPON forest stats, La Poste domestic tariff (real 2025 values), INS RGPH 2024, Map Tunisia admin+census.

## Gurobi helper usage

```python
from projetro.common import gurobi_utils as g

m = g.gp.Model()
g.configure_model(m, name="m1_hub_location", mip_gap=0.01, time_limit_s=600,
                  log_path="runs/<run_id>/solver_logs/m1.log")
report = g.solve_and_report(m)      # size-guarded; status/obj/bound/gap
if report["status_name"] == "INFEASIBLE":
    g.dump_iis(m, "runs/<run_id>/solutions/m1_iis.ilp")
```

## Build order (from maths §12.2)

`Phase 0 scaffold (done) → 1 road/GIS + real data ingestion → 2 M1 (done) → 3 M2 (done) → 4 M3 schema → 5 M6 → 6 M4 → 7 M5 → 8 feedback loop → 9 QA`.

**M3 is blocked** on the team's objective/lot/expiry spec (maths §5, §11); **M3 status (updated):** the team's rolling-horizon MILP (`m3_stock_tampon.py`) is implemented and merged (decision D3 in `docs/TEAM_MODULES_AUDIT.md`); the maths §5 interface remains the contract it must satisfy.

## Download data & check (one command)

```powershell
git clone https://github.com/houda157/supply-chain-for-rural-woman.git
cd supply-chain-for-rural-woman
powershell -File scripts\setup_and_check.ps1                 # pull + verify tracked data + fast tests
powershell -File scripts\setup_and_check.ps1 -DownloadHeavy  # + OSM PBF download/rebuild if missing
powershell -File scripts\setup_and_check.ps1 -FullDemo       # + unified final demo (2 weeks)
```

Tracked in git: synthetic demo inputs (`data/synthetic_tunisia_2026/`), demo outputs, processed grid/M1 tables and the WorldPop raster. Not in git (regenerable, several files exceed GitHub's 100 MB limit): road-graph tiles, slope rasters, OSM GPKG — the script prints the exact rebuild commands. Parameters live in one explained file: `config/parameters.json` (edit a `value`, re-run).

Scenario excursions (vault stack, terminal viewer): `python scenarios\01_baseline.py` … `08_fairness_weight.py` (~15 s each); Streamlit UI (map + scenarios): `python scripts\run_dashboard.py` launches the team's R1 multipage UI (`app/main.py`, Folium map) by default; add `--canonical` for our single-page dashboard (`dashboard/app.py`, Plotly). The r1 UI needs the Folium deps — install once with `python -m pip install -r requirements.txt` (or `setup_and_check.ps1 -InstallDeps`), then generate its run data with `scenarios\01_baseline.py` so `tests/test_app.py` executes instead of skipping. Data still to provide (real `[T]` replacements + R2/R3 gaps): `docs/DATA_TO_PROVIDE.md`.
