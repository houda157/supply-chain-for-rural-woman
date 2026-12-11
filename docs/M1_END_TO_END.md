# M1 end to end

Two separate layers — do not confuse them:

1. **Data engineering (Python/pandas/GIS)** turns measurements into numbers. This is
   equations E1–E19 and lives in `src/projetro/m1/preprocess.py` +
   `src/projetro/m1/compile_tables.py`.
2. **Optimization (Gurobi)** takes those numbers and picks hubs, assignments and
   flows. This is the MILP in `src/projetro/m1/model.py`.

```
real contracts (CSV)            derived real tables (CSV)
producer_registry               adaptive_grid.csv        (E1 women)
harvest_zone_params             block_context.csv        (forest/post distance, zone)
seasonal_profile                block_hub_distances.csv  (E10 road km + hours)
scenario_probabilities          zone_hub_distances.csv   (E10)
buyer_contract_demand           zone_population.csv      (INS)
penetration_profile
candidate_sites                 compile_params.json      (scalars/specs, [T])
transport_quotes
        │                                │
        └────────── E1–E19 compiler ─────┘   (compile_m1_tables.py)
                          │
                          ▼
        data/processed/m1/  sup, dem, tau_col, tau_del,
                            allowed_b, allowed_k, sites, post, params.json
                          │
                          ▼
             build_from_data → M1Inputs (validated)
                          │
                          ▼
                  Gurobi MILP (C1–C13)  → hubs / assignments / flows / KPIs
```

## Can Gurobi "do the trick" / optimize the data itself?

No. Gurobi is a solver: it needs a fully numeric model (coefficients already
computed). It cannot:

- read a raster, join a registry, compute road distances, or decide units;
- repair missing/placeholder data or invent a coefficient;
- run E1–E19 — those are data-engineering equations, done in Python;
- exceed the restricted license (≈2000 vars/constraints) — the full national M1
  needs the academic license.

So: Python compiles the numbers (E1–E19), Gurobi optimizes once the numbers exist.
`build_from_data` refuses to run if any number is missing — that is intentional.

## What to correct / supply (real data only)

Derived real tables (`data/processed/m1/`):

| file | columns | why |
|---|---|---|
| `block_context.csv` | block_id, zone_id, dist_to_forest_km, dist_to_post_km | E1 forest gate, E15 postal |
| `block_hub_distances.csv` | block_id, hub_id, distance_km, time_h, road_available | E10/E12/E19 |
| `zone_hub_distances.csv` | zone_id, hub_id, distance_km, time_h, road_available | E10/E14/E19 |
| `zone_population.csv` | zone_id, population | E8 |
| `compile_params.json` | see `REQUIRED_PARAMS` in `compile_tables.py` | scalars/specs |

Contract CSVs (`data/contracts/`, real — not the flagged `examples/`):
producer_registry, harvest_zone_params, seasonal_profile, scenario_probabilities,
buyer_contract_demand, penetration_profile, candidate_sites, transport_quotes.

Key `compile_params.json` keys the team must fill `[T]`:
`crf_rate`, `crf_years`, `opex_fix_tnd_per_year` (per build option),
`site_design` (area_m2, inbound_kg_per_period, storage_m3 per option),
`cons_p` (kg/capita/period per product), `zeta_s` (scenario demand factor),
`scenario_supply_factor`, `vol_p`, `delta_p`, `holding_cost_kg`,
`handling_cost`, `unserved_penalty_supply`, `unserved_penalty_demand`,
`budget`, `h_max`, `v_min`, `d_min_km`, plus thresholds for E17.
`[A]` priors `eps0=0.20`, `cap0=440`, `d_forest_max_km=7.5` have defaults.

Key `compile_params.json` keys the team must fill `[T]` (continued):
`post_penalty_tnd_per_kg` (ψ0; optional `post_penalty_per_lead_hour` + per-block
`post_lead_h` for ψ1·lead), `post_products`, `post_weight_kg`.

## Run order

```powershell
# 1. E10 distances from the national graph (per hub; collection uses the
#    reversed graph, delivery the forward graph; distance and time each come
#    from their own shortest-path tree)
python scripts\build_distance_tables.py

# 1b. real forest / post-office distances (OSM PBF; cached)
python scripts\build_block_context_osm.py

# 2. E1–E19 → canonical tables (blocks if gaps, never invents)
python scripts\compile_m1_tables.py

# 3. audit + build + solve + write §3.7 outputs
python scripts\m1_readiness.py
python scripts\run_m1.py --from-data
python scripts\run_m1.py --demo          # solver smoke test, no data needed

# or all at once
python scripts\run_m1_end_to_end.py --from-data --run-dir data\outputs\m1
```

## Public baseline (optional — never official)

`scripts/bootstrap_public_baseline.py` builds only what downloaded public layers
support, with provenance, and **never** fills the rest:

```powershell
python scripts\bootstrap_public_baseline.py --partial-block-context
```

It writes to `data/processed/m1/`:

| file | meaning | source |
|---|---|---|
| `zone_population.csv` | target women 15–64 per ADM2 (E8 `pop_k`) | WorldPop 100 m, aggregated |
| `block_zone.csv` | block → ADM2 zone | GeoBoundaries ADM2 + E1 grid join |
| `zone_ids.csv` | zone_id, name, population | derived |
| `public_baseline_report.json` | totals, coverage, remaining gaps | derived |

Sources: GeoBoundaries ADM2 (CC BY 4.0) and WorldPop 2024 100 m (CC BY 4.0).
Population here is the **female 15–64 target**, not total population.

Coverage on the current pack: 264 delegations, 20,415/23,068 grid cells joined
(392 of the 20,807 populated cells fall outside the generalized ADM2 polygon),
zone population 4,118,420 vs 4,122,582 national (−0.1%, boundary pixels).

### Real forest / post-office distances (OSM)

```powershell
python scripts\build_block_context_osm.py          # cached; add --force to re-extract
```

Reads the local `tunisia-260925.osm.pbf` (GDAL OSM driver, ODbL) and writes
`data/processed/m1/block_context.csv` with `dist_to_forest_km`,
`dist_to_post_km`, plus `dist_to_oued_m` and `inside_forest`:

| layer | features |
|---|---|
| forest/wood polygons | 1,167 |
| post offices (`amenity=post_office`) | 337 |
| waterways | 8,938 |
| protected areas | 5 |

Result on the current grid: 20,415 blocks, 12,841 within 7.5 km of a forest
polygon, 320 inside forest; median distance 4.30 km to forest and 3.91 km to a
post office. Distances use UTM 32N; a missing layer gives `+inf` (ineligible),
never 0. OSM forest coverage is real but **incomplete**; this is a public
baseline (`official: false`), not authoritative DGF data.

Still `[T]`: candidate hub inventory + E17 site attributes, producer registry,
harvest parameters, seasonal/scenario/penetration priors, buyer demand,
transport quotes, cost parameters. These stay listed blockers; no synthetic
value is ever substituted in the real path.

## Public-proxy pilot (official: false) — when the real `[T]` tables are not yet available

`scripts/run_m1_public_proxy.py` builds a **separate** proxy under
`data/public_proxy/` so it can be re-pointed to real sources later:

- candidate hubs: representative points of OSM `landuse=industrial` polygons
  (ODbL) — not the `[T]` inventory
- `[A]` documented cost/season/penetration/site-design priors
- real WorldPop/ADM2 block population and real OSM forest/post distances

```powershell
# pilot solve — works under the restricted academic license
python scripts\run_m1_public_proxy.py --scope pilot

# national canonical tables only — cannot be solved without a full license
python scripts\run_m1_public_proxy.py --scope national --compile-only
```

Pilot result: **OPTIMAL 102,673 TND**, 1 hub open, 100 % supply/demand
coverage. National tables compile; solving them needs the full Gurobi license.
Every output carries `official: false` (`proxy_run.json`, `m1_report.json`,
`meta.kind` in `params.json`), and `proxy_manifest.json` lists every `[A]`
assumption. Replace `data/contracts` with the real tables later and run
`scripts\run_m1_end_to_end.py --from-data`.

## License + real `[T]` tables — the only steps left

```powershell
grbgetkey <YOUR_KEY>                        # once, activates the academic license
$env:PROJETRO_GUROBI_RESTRICTED="0"         # this shell: allow real-size models
python scripts\run_m1_end_to_end.py --from-data --run-dir data\outputs\m1
```

`setx PROJETRO_GUROBI_RESTRICTED 0` makes it persistent. With the real `[T]`
tables (candidate hubs, registry, harvest/season/scenario/penetration, demand,
quotes, costs) plus the full license, the one command compiles, builds, solves
and writes every §3.7 output. The optimizer itself is complete: C1–C13 in
`src/projetro/m1/model.py` (`build_m1_model`:30, `solve_m1`:370), proven by the
demo run OPTIMAL 402.931.

## Honesty rules enforced

- placeholder contract present → compile blocked (never silently used);
- any missing file/column/param key → listed blocker, exit code 2;
- any empty (NaN) cell in a required derived column → listed blocker (e.g. a
  blank `dist_to_forest_km` can never be read as 0 / "eligible");
- objective is recomputed from the solution and must match Gurobi before results
  are accepted.
