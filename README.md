# Projet RO — Supply-chain optimization for rural women (M1–M6)

Collection / quality-control / storage hubs for Tunisian forest products
collected by rural women. Olive-oil and hub transformation are **out of scope**.

**Thesis:** *Projet_RO_Reference_Mathematique_Consolidee_v1.1.md* (repo root) is
the single mathematical reference; [docs/M1_END_TO_END.md](docs/M1_END_TO_END.md)
and [docs/M2_END_TO_END.md](docs/M2_END_TO_END.md) describe the two canonical
pipelines, [docs/TEAM_MODULES_AUDIT.md](docs/TEAM_MODULES_AUDIT.md) audits every
team module against it, and [docs/DATA_TO_PROVIDE.md](docs/DATA_TO_PROVIDE.md)
lists exactly which real data is still to supply.

## Quickstart

```powershell
git clone https://github.com/houda157/supply-chain-for-rural-woman.git
cd supply-chain-for-rural-woman
pip install -r requirements.txt        # gurobipy, pandas, streamlit (+folium), rich, networkx, pytest
powershell -File scripts\setup_and_check.ps1            # pull + verify data + fast tests
powershell -File scripts\setup_and_check.ps1 -DownloadHeavy   # + OSM PBF / heavy layers if missing
```

Then pick your entry point:

```powershell
# Unified final demo (canonical M2 bridged into the vault M1->M6 cycle)
python scripts\run_final_demo.py --data-dir runs\final_demo --weeks 3

# Road-following demo on the real directed road graph (M5 filter on)
python scripts\run_road_demo.py --data-dir runs\road_demo_rich --weeks 3

# Scenario excursions (terminal viewer, ~15 s each): baseline, one-hub,
# postal squeeze, processing bottleneck, fleet breakdown, demand surge,
# dry year, fairness weighting, Sousse (Sahel), Sfax (south-east)
python scenarios\01_baseline.py        # … through 10_sfax.py

# UIs
python scripts\run_dashboard.py            # R1 multipage app (Folium/MapLibre map)
streamlit run app\main.py                  # same, directly
python scripts\run_dashboard.py --canonical  # canonical single-page dashboard (Plotly)

# Full test suite
python -m pytest -q
```

## Architecture

All optimization is **Gurobi** (`gurobipy`); GIS/graph work uses
`networkx`/`rasterio`/`geopandas`. Two cooperating stacks share one demo
pipeline, connected by an explicit bridge (`src/projetro/common/bridge.py`):

| Module | Role | Model | Code |
|---|---|---|---|
| R2 | weekly costs, orders, road layer | — (data) | `scripts/run_demo_cycle.py` stand-ins; real export in `src/projetro/preprocessing/vault_road_export.py` |
| M1 | hub location + strategic forecasts | MILP (§3) | `src/projetro/m1/` (canonical + `vault_io.py` adapter) |
| M2 | order allocation | **LP** (§4) | canonical `src/projetro/m2/` (final demo) · vault `m2_affectation.py` (scenarios) |
| M3 | buffer stock (dépôt-vente) | MILP (§5 interface) | `m3_stock_tampon.py` |
| M4 | weekly flows over channels | **LP** (§6) | `m4_flux_canaux.py` |
| M5 | vehicle routing (VRPTW) | MILP (§7) | `src/m5/` |
| M6 | pricing / margin | MILP (§8, source-exact) | `module6_tarification/` |
| R3 | M4↔M5 feedback loop + M1 recalibration | — | `r3_loop` in `run_demo_cycle.py`; `src/projetro/r3/recalage.py` |

The canonical weekly chain is
`run_phase1.py` (E1–E19 compile → readiness → M1 solve → M2); the vault cycle
(`run_demo_cycle.py`, used by all scenarios) is the working end-to-end proof
on demo data. `run_final_demo.py` runs the canonical M2 inside the vault
cycle via the bridge.

## Data: real, synthetic, missing

- **Real (in repo):** OSM-derived block context (forest/post distances,
  20,415 blocks), WorldPop female 15–64 zone population, adaptive grid,
  La Poste tariff JSON, DEM slope products (heavy rasters regenerable).
- **Synthetic (labelled `[A]`, replaceable):** `data/synthetic_tunisia_2026/`
  (20 vault-format inputs) and every value in `config/parameters.json` —
  the single explained parameter file. Swap the folder + values for real
  data and re-run with `--input-dir … --scale 1`; no code change needed.
- **Still to provide (`[T]`):** producer census/offers, DGF quotas & yields,
  verified candidate-hub inventory, transport quotes & fleet, buyer
  contracts and M6 commercial tables — itemised in
  [docs/DATA_TO_PROVIDE.md](docs/DATA_TO_PROVIDE.md).

## Policies (enforced by loaders/tests)

1. **Gurobi-first** for every LP/MILP; graph/GIS tools only for paths.
2. **Real path fails loud:** missing/placeholder/empty inputs are listed
   blockers, never silently filled. Demo values are always labelled
   `[A]` / `official: false` and live outside the real contracts.
3. **Provenance tags** on every scalar: `[V]` verified, `[K]` known public,
   `[A]` assumed/demo, `[T]` to be collected.
4. **One quantity consumed once; one cost, one owner** (shared offer/quota
   ledgers; M5 realized costs recalibrate M1/M4, never double-counted).
5. **Two time axes:** M1 `m1_period_id` (strategic) vs M2–M6 `week_id`;
   mapping is explicit (`bridge.WeekMap`), never guessed.

## Gurobi license

The installed license is *restricted, non-production, expires 2027-11-29*
(≈2,000 vars/constraints) — all demos are sized to fit it. National/real-scale
solves need the free academic license: `grbgetkey <KEY>`, then
`setx PROJETRO_GUROBI_RESTRICTED 0`. Oversized models fail loudly with
`LicenseCapacityError`, never silently wrong. See
[docs/GUROBI_LICENSE.md](docs/GUROBI_LICENSE.md).

## Documentation

- Maths reference: `Projet_RO_Reference_Mathematique_Consolidee_v1.1.md`
- End-to-end: [M1](docs/M1_END_TO_END.md) · [M2](docs/M2_END_TO_END.md)
- Team modules audit (Gurobi + maths per file): [docs/TEAM_MODULES_AUDIT.md](docs/TEAM_MODULES_AUDIT.md)
- Data to provide / R2–R3 gaps: [docs/DATA_TO_PROVIDE.md](docs/DATA_TO_PROVIDE.md)
- Formats & sources: [docs/DATA_SOURCES_AND_FORMATS.md](docs/DATA_SOURCES_AND_FORMATS.md)
- Vault data contract: `docs/vault/00 - Récapitulatif/Catalogue des fichiers.md`
