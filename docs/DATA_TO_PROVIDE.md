# Data still to provide — and what is already real

Two stacks share one demo today (see `docs/TEAM_MODULES_AUDIT.md`):

- **Vault operational data** (`data/synthetic_tunisia_2026/`, 20 CSVs): the
  final demo and all 8 scenarios run on it. **All values are synthetic `[A]`.**
  Replace the whole folder with real files of the same names/columns
  (catalogue: `docs/vault/00 - Récapitulatif/Catalogue des fichiers.md`) and
  run `scripts/run_final_demo.py --input-dir data/synthetic_tunisia_2026 --scale 1`.
- **Canonical contracts** (`data/contracts/`): only templates/examples exist.
  The real canonical run (`run_phase1.py --from-data`) needs the CSVs below.
- **Parameters**: `config/parameters.json` — every value is currently `[A]`
  demo (mirroring the r1 rich demo). Replace values with sourced `[T]`/`[K]`
  numbers as they arrive; the runner regenerates `parametres.csv` from it.

## 1. Synthetic folder → real replacement (file by file)

| File | Synthetic today | Real source / owner |
|---|---|---|
| `points.csv` | 17 producers/5 hubs/16 clients, NW Tunisia coords | Producer census + hub sites + client registry (R2) |
| `produits.csv` | PR01 fresh thyme, PR02–PR05 honey/oils/herbs | Real product catalogue (shelf life, loss, catalogue price) |
| `grades.csv` | Demo grades 1–3 | Producer quality certification |
| `offres.csv` | Seasonal demo declarations | Real weekly producer declarations |
| `quotas.csv` | F01/PR01 only, demo kg | DGF/CRDA sustainable quotas by harvest zone |
| `demande_base.csv` | Demo kg by zone/week | Demand forecast (M6/M1 calibration) |
| `commandes_groupees.csv` | 1 demo grouped contract | Real buyer contracts |
| `sites_hubs.csv` | 4 demo sites × options | **Final candidate inventory [T]** (verified buildings/land) |
| `flotte.csv` | 3 demo vehicles | Real fleet registry by hub |
| `matrices.csv` | Haversine ×1.3 fixture distances | **Directed road-graph shortest paths** (distance *and* time, per vehicle class) — our `preprocessing` graph exists; vault export missing (see R2 below) |
| `matrices_scenarios_M1.csv` | Demo closure scenario | Road closures by scenario (R2) |
| `scenarios_M1/offre/hubs.csv` | 2 demo scenarios | Agreed scenario set + probabilities |
| `canaux.csv` | POSTE/TRANSP/LOUAGE demo tariffs | Real channel tariffs/capacities/delays (La Poste + carriers) |
| `niveaux_prix/reponse_frais/reponse_remise/calendrier.csv` | Demo price levels & responses | M6 commercial tables `[T]` (maths §8/§11) |
| `parametres.csv` | Generated from `config/parameters.json` | Same file, real values (see §3) |

## 2. Canonical contracts still to supply (`data/contracts/`)

`producer_registry.csv`, `harvest_zone_params.csv`, `seasonal_profile.csv`,
`scenario_probabilities.csv`, `buyer_contract_demand.csv`,
`penetration_profile.csv`, `candidate_sites.csv`, `transport_quotes.csv`
(M1), `declared_offers.csv`, `group_orders.csv` (M2, bridge converts them to
vault), `vehicle_fleet.csv` (M5), `commercial_pricing.csv`, `expiry_inputs.csv`
(M6), plus real `compile_params.json` (M1 scalars) and
`data/processed/m2/m2_params.json` (M2 scalars). Headers are frozen in
`src/projetro/common/schemas.py` / `docs/DATA_SOURCES_AND_FORMATS.md` §4.
Already real: `postal_tariff.json` (La Poste 2025 values).

## 3. Parameters to replace (`config/parameters.json`)

All 60 vault values + 8 canonical M2 values are `[A]` demo numbers. Priority
order for real replacements: penalties (`penalite_*`), costs
(`cout_km_reference_dt`, `cout_manutention_hub_dt_kg`, `prix_gasoil_dt_l`,
`salaire_chauffeur_dt_h`), M1 thresholds (slope/flood/road distances, budget,
contraction rates), M6 commercial caps (`frais_max_dt`,
`taux_commission_max`, fixed platform cost), solver limits (`time_limit_s`,
`mip_gap` — already sane).

## 4. Heavy GIS layers (regenerable, not in git)

Road-graph tiles + slope rasters (~1.7 GB, several files over GitHub’s 100 MB
limit) and `osm_public_layers.gpkg` (178 MB) stay local. Rebuild with
`scripts/setup_and_check.ps1 -DownloadHeavy` (downloads the OSM PBF) plus
`build_block_context_osm.py`, `build_road_graph_grid.py`,
`build_national_slope.py`. Already real and pushed: adaptive grid, M1
block/zone tables, WorldPop female 15–64 raster.

## 5. Missing in R2 (weekly data layer — currently stand-ins)

Implemented today (inside `scripts/run_demo_cycle.py`, reused by the final
demo): week‑1 initialisation, weekly cost/order generation from fixture
matrices — adequate for demos only. Missing for real data:

1. **Road export:** `reseau.graphml` + `chemins.json` in vault format from the
   directed national graph (distance-optimal *and* time-optimal paths stored
   separately, maths §7.1–7.2); M5 currently runs `sans_filtre=True` and never
   loads a graph.
2. **Real matrices:** shortest-path km/minutes/climb/accessible per vehicle
   class from the graph (today: fixture haversine ×1.3, one vehicle type).
3. **Real costs:** per-vehicle-type operating cost (fuel × slope/load terms +
   driver + fixed), not the single `cout_km_reference_dt / charge_moyenne`.
4. **Real order intake:** actual `commandes.csv` from buyers/platform and
   grouped contracts as data, not simulated splits of `demande_attendue`.
5. **Registry upkeep:** producers/clients/fleet/channels as maintained data
   (today: generated fixture tables).

## 6. Missing in R3 (orchestration/feedback — currently lite)

Implemented today: weekly loop with catalogue + conservation checks, shared
`r3_loop` (multi-pass, bans accumulate, corrected costs, keep-cheapest),
stock correction 4c in the final demo only. Missing:

1. **`recalage_M1.csv` writer:** M1 already *reads* it (`vault_io.py:200,412`)
   and maths §7.9 defines `r_h = actual/estimated` collection cost with a 15%
   recalibration band — nobody computes/writes it yet.
2. **4c inside the vault cycle:** `run_cycle` has no stock correction step
   (only `run_final_demo.py` applies it after its feedback passes).
3. **Scenario archiving/reporting:** copy `data/` to `scenarios/<name>/`
   (Conventions §5) and the run report/dashboard feeds are manual.
4. **Full convergence loop in the final demo:** capped at `--feedback-passes`
   (default 1 re-run → `iterations_max_boucle=2`); the vault loop itself
   supports `iterations_max_boucle=3` from `parametres.csv`.

## 7. UI decision

Team UI (`app/serveur.py`, MapLibre map + 7 pages) is now the **default**
launcher (`scripts/run_dashboard.py`); our canonical dashboard
(`dashboard/app.py`, Plotly) remains behind `--canonical`. Both read the same
underlying runs/tables — pick one long-term to avoid maintaining two.
