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

## Run order

```powershell
python scripts\compile_m1_tables.py     # E1–E19 → canonical tables (blocks if gaps)
python scripts\m1_readiness.py          # audit; writes m1_input_readiness.json
python scripts\run_m1.py --from-data    # builds M1Inputs and solves
python scripts\run_m1.py --demo         # solver smoke test, no real data needed
```

## Honesty rules enforced

- placeholder contract present → compile blocked (never silently used);
- any missing file/column/param key → listed blocker, exit code 2;
- objective is recomputed from the solution and must match Gurobi before results
  are accepted.
