# Projet RO — Data Sources & File Format Specification (v1.0)

**Purpose:** single authoritative reference for every *real* input the six-module chain consumes, where it comes from, and the **exact file format** to supply when a dataset is not yet available.
**Companion to:** `Projet_RO_Reference_Mathematique_Consolidee_v1.1.md` (the maths/interface reference).
**Status date:** 10 December 2026.

---

## 0. Non-negotiable data policy

1. **Real data only. No synthetic / fabricated values anywhere in the pipeline.**
2. Every dataset in this document carries a provenance tag:

| Tag | Meaning |
|---|---|
| `[V]` | Verified / official measured value (with source + date) |
| `[K]` | Known public/open dataset (real, attributable) |
| `[A]` | Documented assumption that already exists in the source reference (never invented here) |
| `[T]` | To be collected / supplied by the team — build is blocked until present |

3. **Fail-loud loaders:** if a required real file is missing, the loader raises and names the exact expected path + schema. It must never substitute a generated value.
4. Only assumption priors explicitly written in the maths reference (e.g. `cap0≈440 kg/season [A]`, `ε0∈[0.10,0.30] [A]`) may be used, and only as tagged, overridable config — never as new invented data.
5. Large real binaries (OSM/DEM/raster) live outside git; the repo stores paths + hashes in `data/registry/source_manifest.csv`.

---

## 1. Data already on this machine (real, verified)

Root (canonical): `C:\Users\HP\orange final\Smart-Capex-Web-AI\data\SmartCapex_COMPLETE_DATA_PACK\03_Matrices_et_Donnees_Spatiales\`

| File | Size | What it is | Provenance | Used by |
|---|---:|---|---|---|
| `tunisia-260925.osm.pbf` | 80.3 MB | OpenStreetMap extract, Tunisia, snapshot 2025-09-25 | `[K]` ODbL | M1/M4/M5 road graph |
| `tunisia_adm2_geoboundaries.geojson` | 5.75 MB | Admin level-2 boundaries | `[K]` CC BY 4.0 | M1 zoning |
| `tun_pop_2024_CN_100m_R2025A_v1.tif` | 23.1 MB | WorldPop **total** population 2024, 100 m, constrained | `[K]` CC BY 4.0 | M1 (total-pop cross-check) |
| `copernicus_glo30_N30..N37_E007..E011.tif` | ~1.5 GB (40 tiles) | Copernicus GLO-30 DEM, 30 m | `[K]` Copernicus | M1 E17 slope, E11 climb |
| `site_master_matrix.csv` | 0.34 MB | 2,593 Orange Tunisie radio sites (lat/lon, gouvernorat, délégation) | `[K]` Orange | **Not** forest demand; usable only as a settlement/geocoding cross-check |

**Important:** the local WorldPop file is *total population only*. Equation E1 needs **female 15–64**, so download the age-sex files in §2.1 and sum them.

The canonical copy is the `orange final` path above (`DEFAULT_DATA_ROOT` in
`src/projetro/common/config.py` points to it). The former duplicate under
`C:\Users\HP\Downloads\data` was removed to free disk space after an MD5 check
confirmed it was identical.

---

## 2. Real data available online (download these)

### 2.1 WorldPop female 15–64 (M1 anti E1)
Base: `https://data.worldpop.org/GIS/AgeSex_structures/Global_2015_2030/R2024B/2024/TUN/v1/100m/constrained/`
(mirror: `https://data.worldpop-public-data.soton.ac.uk/GIS/AgeSex_structures/Global_2015_2030/R2025A/2024/TUN/v1/100m/constrained/`)

Download and sum these 100 m GeoTIFFs:
`tun_f_15`, `tun_f_20`, `tun_f_25`, `tun_f_30`, `tun_f_35`, `tun_f_40`, `tun_f_45`, `tun_f_50`, `tun_f_55`, `tun_f_60`
(each `..._2024_CN_100m_R2025A_v1.tif`, ~23 MB). Licence CC BY 4.0.

→ Save to `data/raw/worldpop/tun_f_*_2024_CN_100m_R2025A_v1.tif`. E1 = sum of the ten bands per 100 m cell.

### 2.2 DGF forest statistics (M1 E4–E6, E16)
Official CKAN portal: `https://catalog.agridata.tn/dataset/?organization=dgf` — real XLSX datasets, including:
- *Répartition des superficies des terrains forestiers par gouvernorat (ha)*
- *Incendies des forêts* (fires count + burned ha by governorate)
- *Liste des pépinières forestières*, wood export values, etc.

National inventory (species area, yield, pastoral/olive): **FAO IFPON 2025**, `https://openknowledge.fao.org/items/07d057f4-de9c-4fdc-b77d-8ec4442b7f08` + DGF geoportal. Species standing volume is published in the FRA 2020 report (Pinus halepensis, Quercus suber, etc.).

→ Save downloads to `data/raw/dgf/`. Zone-level sustainable yield and legal-access/rotation remain `[T]` (§4.2) because the open portal publishes governorate aggregates, not the per-harvest-zone values the model needs.

### 2.3 La Poste Tunisienne tariff (M1 E15, M4)
Official: `http://www.poste.tn/nos_tarifs.php?code=3` — real values as of 2025:

| Domestic parcel (Colis Postal) | Tariff |
|---|---|
| Fixed tax per parcel ≤ 2 kg | **4.300 DT** |
| Per additional 1 kg or fraction | **0.300 DT** |

Domestic letters (weight bands): ≤20 g 0.750 · >20–100 g 1.200 · >100–250 g 1.500 · >250–500 g 2.000 · >500 g–1 kg 2.500 · >1–2 kg 3.500 DT. International parcel/EMS tariffs are tabulated by weight band/zone on the same page.

→ Encode in `data/contracts/postal_tariff.csv` (§4.9) using these official numbers. Do **not** fold into the road `TND/(kg·km)` rule.

### 2.4 INS RGPH 2024 + admin boundaries (M1 calibration)
- INS: `https://ins.tn/enquetes/recensement-general-de-la-population-et-de-lhabitat-2024` (population by sector, age & sex; governorate workbooks).
- Map Tunisia (ODbL): `https://github.com/Alaa-Taieb/map-tunisia` — 24 governorates, 279 delegations, 2,083 imadas, with **2024 census population** and INS codes (GeoJSON/CSV).
- Harmonised census packages: `https://github.com/MedDhia/rgph2024tn`, `https://github.com/MedDhia/tncensus` (CC BY 4.0).

→ Save to `data/raw/ins/` and `data/raw/admin/`. Used to validate WorldPop totals and to build demand zones (delegations).

---

## 3. Directory layout and how loaders find data

```
project_ro/
  data/
    raw/
      osm/            tunisia-260925.osm.pbf
      dem/            copernicus_glo30_*.tif
      worldpop/       tun_f_15..60_*.tif, tun_pop_total_*.tif
      dgf/            DGF/IFPON xlsx
      ins/            RGPH 2024 workbooks
      admin/          geojson boundaries
    contracts/        <- team-supplied datasets (schemas in §4)
    processed/        <- generated parquet (graph, path cache, grids)
    scenarios/        <- scenario closure files + probabilities
    registry/         source_manifest.csv, parameters.csv (provenance)
  runs/<run_id>/      solver logs, solutions, kpis, inputs_manifest.json
```

- A config/env variable `PROJETRO_DATA_ROOT` points at the real-data location. If a raw binary is not under `data/raw/`, the loader reads it from that root (so a 1.5 GB DEM need not be committed).
- **Do not commit** `.pbf`, `.tif`, or xlsx binaries to git; commit only `data/registry/*` and `data/contracts/*` templates.

---

## 4. Datasets to provide later — exact schemas

Every file below is tabular CSV (UTF-8, comma, header, ISO units). Where a column is a key it is marked **K**. "Provenance" is the tag the team must attach. Template headers are provided so the team can fill rows and drop the file into `data/contracts/`.

### 4.1 `producer_registry.csv` — M1/M2, `[T]`
| Column | Type | Unit | Notes |
|---|---|---|---|
| producer_id (K) | string | – | stable ID |
| block_id (K) | string | – | 100 m → 1 km cell |
| governorate | string | – | |
| delegation | string | – | |
| imada_sector | string | – | |
| lat / lon | float | deg WGS84 | |
| harvest_zone_id (K) | string | – | links §4.2 |
| is_active | bool | – | registered active picker |
| registered_year | int | – | |
| notes | string | – | source/date |

### 4.2 `harvest_zone_params.csv` — M1 E4–E6, E16, `[T]`
| Column | Type | Unit | Notes |
|---|---|---|---|
| harvest_zone_id (K) | string | – | |
| product_id (K) | string | – | |
| m1_period_id (K) | string | – | month/week |
| species_area_ha | float | ha | DGF/IFPON |
| sustainable_yield_kg_per_ha | float | kg/ha | **DGF-validated**, not inferred |
| accessible_share | float | share [0,1] | legal access; protected = 0 |
| rotation_share | float | share [0,1] | yearly |
| protected_flag | bool | – | |
| climate_factor_<scenario> | float | – | ε per scenario |
| burn_share_<scenario> | float | share [0,1] | from DGF fire data, per scenario |
| source / date | string | – | provenance |

### 4.3 `candidate_sites.csv` — M1 E17–E18, `[T]`
| Column | Type | Unit | Notes |
|---|---|---|---|
| hub_id (K) | string | – | |
| lat / lon | float | deg | |
| build_option (K) | string | – | retrofit / new_small / new_large |
| existing_building_area_m2 | float | m² | retrofit requires verified usable building |
| land_cost_tnd | float | TND | |
| building_unit_cost_tnd_per_m2 | float | TND/m² | |
| water_availability | bool | – | must be 0-risk |
| dist_to_oued_m | float | m | vs flood buffer |
| slope_pct_p90 | float | percent | 90th pct DEM slope in block |
| land_cover_class | string | – | |
| protected_flag | bool | – | |
| dist_to_road_m | float | m | |
| access_work_cost_tnd | float | TND | E18 |
| electricity_connection_cost_tnd | float | TND | E18 |
| source / date | string | – | |

### 4.4 `declared_offers.csv` — M2/M3 shared pool, `[T]`
| Column | Type | Unit | Notes |
|---|---|---|---|
| producer_id (K) | string | – | |
| product_id (K) | string | – | fresh vs dried distinct |
| week_id (K) | string | `YYYY-Www` | or season label |
| offer_kg | float | kg | declared available |
| grade | string | – | |
| pool | string | – | `M2` / `M3` / `shared` — decides the single-claim rule |
| source / date | string | – | |

### 4.5 `group_orders.csv` — M2, `[T]`
| Column | Type | Unit | Notes |
|---|---|---|---|
| order_id (K) | string | – | |
| product_id (K) | string | – | |
| zone_id (K) | string | – | destination |
| quantity_kg | float | kg | |
| deadline_week_id | string | `YYYY-Www` | |
| min_grade | string | – | |
| order_price_tnd_per_kg | float | TND/kg | only a cost if buyer bears it |
| source / date | string | – | |

### 4.6 `buyer_contract_demand.csv` — M1 E8 / M6, `[T]`
| Column | Type | Unit | Notes |
|---|---|---|---|
| zone_id (K) | string | – | |
| product_id (K) | string | – | |
| m1_period_id (K) | string | – | |
| contract_demand_kg | float | kg | `demB`, exclude from population component |
| source / date | string | – | |

### 4.7 `transport_quotes.csv` — M1 E11–E14 / M4, `[T]`
| Column | Type | Unit | Notes |
|---|---|---|---|
| origin_id (K) | string | – | block/hub/zone |
| destination_id (K) | string | – | |
| mode (K) | string | – | truck / van / external |
| road_cost_rate_tnd_per_kg_km | float | TND/(kg·km) | **ordered pair**, may be asymmetric |
| fixed_trip_cost_tnd | float | TND/trip | kept separate from per-kg |
| source / date | string | – | real quote, not invented |

### 4.8 `vehicle_fleet.csv` — M5, `[T]`
| Column | Type | Unit | Notes |
|---|---|---|---|
| vehicle_id (K) | string | – | |
| hub_id (K) | string | – | |
| vehicle_class | string | – | |
| payload_kg | float | kg | Q_v |
| shift_start / shift_end | time | HH:MM | |
| fixed_cost_tnd_per_day | float | TND/day | F_v |
| fuel_rate_l_per_km | float | L/km | κ0 |
| load_factor | float | share [0,1] | |
| source / date | string | – | |

### 4.9 `postal_tariff.csv` — M1 E15 / M4, `[K]` (from §2.3)
| Column | Type | Unit | Notes |
|---|---|---|---|
| service (K) | string | – | `colis_domestic`, `ems_international`, ... |
| origin_zone (K) | string | – | |
| destination_zone (K) | string | – | |
| weight_band_min_kg (K) | float | kg | |
| weight_band_max_kg | float | kg | |
| fixed_tariff_tnd | float | TND | 4.300 for ≤2 kg domestic |
| per_extra_kg_tnd | float | TND/kg | 0.300 domestic |
| max_weight_kg | float | kg | 30 kg |
| source_url / date | string | – | poste.tn |

### 4.10 `cost_parameters.yaml` — M1/M5/M6, `[T]/[A]`
Scalar block with a provenance tag on each entry (example keys only; values must be real or reference-tagged):
```yaml
fuel_price_tnd_per_l:   {value: null, tag: "[T]", source: ""}
driver_wage_tnd_per_h:  {value: null, tag: "[T]", source: ""}
crf_rate:               {value: null, tag: "[T]", source: ""}
crf_years:              {value: null, tag: "[T]", source: ""}
handling_cost_kg_tnd:   {value: null, tag: "[T]", source: ""}   # c_hand / omega
unserved_penalty_supply:{value: null, tag: "[T]", source: ""}   # psi_sup
unserved_penalty_demand:{value: null, tag: "[T]", source: ""}   # phi_p
cap0_kg_season:         {value: 440,  tag: "[A]", source: "reference prior"}
epsilon0:               {value: 0.20, tag: "[A]", source: "reference prior"}
```

### 4.11 `scenario_probabilities.csv` — M1 E16, `[T]`
`scenario_id (K) | description | closure_severity | hub_availability_json | prob_s`
Constraint enforced at load: `Σ prob_s = 1`, `prob_s ∈ [0,1]`.

### 4.12 `seasonal_profile.csv` — M1 E7, `[T]`
`product_id (K) | m1_period_id (K) | season_weight`. Enforcement: `Σ_t = 1` per product.

### 4.13 `penetration_profile.csv` — M1 E9, `[T]`
`zone_id (K) | year | pen_max | p_d | q_d | gamma | current_pen`. Cross-check `pen≤pen_max≤1`.

### 4.14 `commercial_pricing.csv` — M6 (source-exact), `[T]`
`zone_id (K) | product_id (K) | week_id (K) | option_o | delay_days | fee_tnd | commission_level | discount_level | demand_kg | capacity_kg | c_log_tnd | kg_per_order_p | price_tnd_per_kg`
Plus `commercial_levels.csv`: `commission_level | discount_level | fee_max | delta_f_max | commission_max | discount_max_week`.

> M6 pricing levels/equations are **retained exactly** from `Module6_Tarification.pdf`; this file only populates them with real/team data.

### 4.15 `expiry_inputs.csv` — M6, `[T]`
`product_id (K) | week_id (K) | near_expiry_kg_E | expiry_penalty_psi`. Populated from M3 lot expiry once M3 is specified.

---

## 5. Validation rules enforced at load (subset of maths §9.3)

- Required keys non-null: `product_id`, `period_id` (`week_id`/`m1_period_id`), `hub_id`, `scenario_id`.
- `Σ prob_s = 1`; `prob_s ∈ [0,1]`.
- `Σ_t season_weight = 1` per product; `Σ_t sd = 1` per zone.
- Offers/allocations: `alloc ≤ offer`; `M2 + M3 ≤ shared pool/quota`; `alloc ≤ M1 forecast`.
- Stock ≥ 0; M4 stock-sourced flow ≤ M3 availability.
- Flows ≤ channel/hub capacity; M5 load ∈ `[0,Q_v]`.
- M5 arcs must exist in the scenario graph and allow the vehicle class.
- Units present and explicit (kg, TND, km, h, m³); currencies single (TND).
- Recompute every objective from returned variables and compare to solver value.

---

## 6. Provenance register

`data/registry/parameters.csv` columns:
`parameter | value | unit | tag | source | date | used_by_module`
Every scalar consumed by any model must appear here. `[T]` rows block the relevant run; `[A]` rows must match a value in the maths reference.

---

## 7. What is real now vs. what the team must supply

**Real and available immediately:** OSM roads, admin boundaries, DEM, WorldPop (total + fetchable female 15–64), DGF aggregates/fires, La Poste tariffs, INS RGPH 2024.

**Must be supplied by the team (schemas above):** producer registry (GDA/CRDA), zone-level yield/rotation/legal access (DGF/REF), verified candidate sites + retrofit buildings, declared offers, grouped orders, buyer contract demand, transport/fleet/land quotes, scenario probabilities, seasonal & penetration profiles, M6 pricing/expiry inputs, and cost parameters.

These are `[T]` by construction; nothing here will be invented to unblock a run.
