# Projet RO — Consolidated Mathematical & Coding Reference

**Version:** 1.1 · **Date:** 10 December 2026  
**Purpose:** single normalized reference for implementation of M1, M2, M3 interfaces, M4, M5 and M6, updated with the project owner’s planning-horizon, transport-cost and pricing clarifications.  
**Project scope:** collection, quality-control and storage hubs for Tunisian forest products collected by women. Olive and transformation at hubs are excluded.

---

## 0. How to use this document

This reference consolidates the supplied project files and makes their mathematical and data interfaces consistent. It is intended to be the common specification used by every coding contributor.

### 0.1 Source hierarchy

| Source | Role in this reference | Authority |
|---|---|---|
| `Projet RO — M1 Hub Location Modeling, Equations, Data Sources and MILP Gurobi So.md`, v2.0 final, 10 Dec 2026 | Current M1 equations, MILP, data pipeline, solver implementation, outputs and M1 interfaces | **Authoritative for M1** |
| `Projet RO — M1 Hub Location Modeling, Equations, Data Sources and MILP Gurobi So (1).pdf`, v1.0, 6 Dec 2026 | Earlier M1 version; useful to understand history and visual tables | Historical only; superseded by M1 v2.0 |
| `Contexte et périmètre.pdf` | Initial project context, candidate data sources and first modelling ideas | Context only; do not use its initial mathematical formulation when it conflicts with M1 v2.0 |
| `M2_commandes_groupees.md` | Grouped-order allocation and producer-equity model | Source for M2, normalized below |
| `M4-Flux-et-canaux.md` | Weekly transport-channel and flow model | Source for M4, normalized below |
| `Couche graphe de M5 — réseau routier et filtre.md` | Road graph, candidate-arc filter, VRP role and implementation sketch | Source for M5, with mathematical corrections below |
| `Module6_Tarification.pdf` | Delivery fee, commission, discounts, demand, served volume and platform margin | **Authoritative for M6; pricing formulation retained as supplied** |

**M3 specification was not supplied.** M3 appears in the other files as the buffer-stock / inventory module, but no complete M3 mathematical model was provided. This document therefore defines M3's minimum data contract and a clearly marked provisional stock-conservation equation; it does not pretend that the final M3 optimization has been validated.

### 0.2 Status labels

- **[SRC]** Directly supported by a supplied module document.
- **[NORM]** A correction or normalization required to remove a contradiction, dimensional error, or unsafe mathematical claim.
- **[PROP]** A proposed implementation convention where the files do not give a complete rule.
- **[TEAM]** A decision or parameter that the team must still confirm or measure.

Do not silently convert [PROP] or [TEAM] values into facts.

### 0.3 Main modelling classes

| Module | Core problem | Mathematical class | Solver / tool |
|---|---|---|---|
| M1 | Scenario-based capacitated hub location, build option, assignment and inventory | MILP | Gurobi (`gurobipy`) |
| M2 | Allocate grouped orders across eligible producers, continuous quantities and max-min fairness | LP in the base version | HiGHS / Gurobi |
| M3 | Buffer stock / lot sizing; full formulation not supplied | **Not yet confirmed** | To be specified |
| M4 | Allocate continuous shipment quantities over pre-generated feasible routes/channels | LP in the base version | HiGHS / PuLP / Gurobi |
| M5 | Vehicle routing with time windows, capacities and binary route choices | MILP / VRPTW | Gurobi |
| M6 | Select price/fee/commission/discount combinations and served volumes | MILP (called PLM in the source) | Gurobi / other MILP solver |

M2 and M4 are pure LPs only under the stated assumptions: quantities may be split, route options are pre-generated, and there are no fixed-charge or all-or-nothing choices. Adding binary selection decisions changes the class to MILP.

---

## 1. Project boundary and end-to-end architecture

The network opens and operates collection / quality-control / storage hubs. Product supply originates from producer blocks and harvest zones. Market demand exists in delivery zones (cities, souks, laboratories and other buyers). The project does not model olive production or processing/transformation at hubs.

### 1.1 Recommended orchestration

```text
Raw geographic, producer, product, buyer and commercial data
                         │
                         ▼
             Shared preprocessing / data layer
     grids · supply forecast · demand forecast · road graph
             scenarios · route costs · site candidates
                         │
                         ▼
                    M1 — Hub location
       open hubs · build option · block assignments · capacities
                         │
              ┌──────────┼─────────────┐
              ▼          ▼             ▼
          M2 grouped   M3 inventory   M6 pricing & demand
           orders       / buffer       scenarios
              └──────────┼─────────────┘
                         ▼
                    M4 — Weekly flow allocation
       select feasible end-to-end channels and allocate kg flows
                         │
                         ▼
                    M5 — Weekly vehicle routing
       build daily collection / delivery / shuttle tours for own fleet
                         │
                         ▼
               Actual route, cost and service KPIs
                         │
              ┌──────────┴──────────┐
              ▼                     ▼
        Recalibrate M4          Recalibrate M1
        actual M5 route cost    strategic M1 collection estimate
```

**[NORM]** The labels “R2” in the M5 note are not defined by the supplied module files. In code, treat road data as a shared preprocessing service / data contract. Do not hard-code an assumed R2 module dependency until the team documents its owner and scope.

### 1.2 Responsibility boundaries

| Responsibility | Owning module | Other modules must not duplicate it |
|---|---|---|
| Decide which hubs exist and which producers/zones attach to them | M1 | M2–M6 consume the resulting assignments |
| Allocate large laboratory/market orders among producers | M2 | M4 transports the resulting allocations; it does not reallocate the producer shares |
| Plan buffer stock and inventory lots | M3 | M4 consumes stock availability; M6 consumes near-expiry information |
| Decide channel and end-to-end shipment flow for each order | M4 | M5 routes only the own-fleet tasks generated by M4 |
| Sequence vehicles, stops, schedules and actual road paths | M5 | M4 uses cost/capacity estimates and then receives actual results |
| Set fees, commission, discounts and forecast the demand response | M6 | M4 executes the physical flow subject to available capacity |
| Produce cross-module KPIs and scenario reporting | Reporting layer / R3 in the M1 file | Modules export inputs and outputs; they should not maintain separate incompatible KPI definitions |

---

## 2. Global conventions and canonical notation

### 2.1 Units and planning horizons

| Quantity | Canonical unit | Rule |
|---|---|---|
| Product quantity / inventory / vehicle load | kg | Use a separate SKU for materially different product forms (fresh vs dried). Convert litres to kg only with a validated density parameter. |
| Money | TND (DT) | Store the currency explicitly in data metadata; do not mix TND with EUR or other currencies. |
| Distance | km in model tables; metres in raw OSM edge data | Convert once during preprocessing. |
| Road / travel duration | hours in M1 and planning tables; minutes or seconds may be used internally by M5 | Store the unit in field names or metadata and convert at interfaces. |
| Slope | percent in site feasibility; dimensionless gradient in fuel equations | Never mix percent and degrees. A 10% grade is not 10 degrees. |
| Product price | TND/kg | Product unit price. |
| Delivery fee | TND/order | Retain the M6 fee definition. Convert to TND/kg only in the M6 revenue expression using the source's average order size parameter. |
| Road-transport rate | TND/(kg·km) | Apply to road-based modes that use distance-proportional per-kg costing. The directional rate may differ for `i→j` and `j→i`. |
| La Poste tariff | tariff by parcel weight / service / origin-destination zone | Keep as a separate external-carrier tariff. Do not force it into the road `TND/(kg·km)` formula. |
| Commission / discount | dimensionless share | Store 0.05, not 5, for 5%. |
| Inventory holding cost | TND/(kg·period) | The period is the relevant M3 operating week for weekly stock decisions. |

**[SRC + project clarification] Different planning horizons are intentional; do not force a single time index across the whole project.**

- **M1 is the forward-looking strategic optimization.** It is solved ahead of operations for the selected planning year `y*`, deciding hub locations / options and producing strategic supply, demand, capacity and seasonal profiles. Its internal time index may follow M1 v2's choice of 12 months or 52 weeks.
- **M2, M3, M4, M5 and M6 are the operational / tactical chain and use weekly planning periods.** M2 allocates eligible grouped orders by week; M3 manages stock by week; M4 allocates weekly flows; M5 builds vehicle collection / delivery tours for the relevant week (with daily shifts and time windows inside that week); M6 keeps its supplied pricing model but interprets its period index as a week for the operating cycle.
- At the M1-to-operations boundary, disaggregate / map M1 seasonal forecasts and capacities to `week_id`. If M1 is monthly, use an explicit product-specific month-to-week allocation profile whose weekly weights sum to the monthly total. Do not equate an M1 planning period with an operational week merely because both are called `t`.

Use separate identifiers `m1_period_id` and `week_id` in data files. M1's strategic decisions remain fixed during a weekly operating run unless the team deliberately re-solves M1.

### 2.2 Canonical sets and indices

| Symbol | Code name | Meaning |
|---|---|---|
| \(B\), \(b\) | `blocks`, `block_id` | Producer cells / spatial clusters; initially 100 m, possibly aggregated |
| \(I\), \(i\) | `producers`, `producer_id` | Registered producers |
| \(H\), \(h\) | `hubs`, `hub_id` | Candidate / selected collection hubs |
| \(M_h\), \(m\) | `build_options` | Retrofit, new-small, new-large, subject to the build switch |
| \(K\), \(k\) | `demand_zones`, `zone_id` | Cities, markets, laboratories and other delivery zones |
| \(P\), \(p\) | `products`, `product_id` | Product SKUs; fresh and dried forms should be distinct where logistics differ |
| \(T^{M1}\), \(t^{M1}\) | `m1_periods`, `m1_period_id` | M1 strategic forecast / inventory periods (12 months or 52 weeks, as selected in M1 v2) |
| \(W\), \(w\) | `weeks`, `week_id` | Weekly operating periods used by M2–M6 |
| \(S\), \(s\) | `scenarios`, `scenario_id` | Baseline, road closure, drought, fire, hub outage, etc. |
| \(Z^H\), \(z\) | `harvest_zones` | Forest / maquis harvest zones |
| \(C\), \(c\) | `group_orders`, `order_id` | M2 grouped orders |
| \(R_k\), \(r\) | `feasible_routes` | M4 pre-generated end-to-end options for order \(k\) |
| \(V\), \(v\) | `vehicles` | Individual vehicles or vehicle-class instances in M5 |
| \(N\), \(n\) | `road_nodes` | Nodes of the directed OSM road graph |
| \(E\), \(e\) | `road_edges` | Directed road segments |

### 2.3 Symbol hygiene

Several source files reuse the same symbol for unrelated concepts. Use these normalized names in code:

| Avoid ambiguous source symbol | Canonical symbol / code name | Meaning |
|---|---|---|
| M1 scenario `π_s` | `prob_s` | Scenario probability |
| M2 penalty `π` | `unserved_penalty_c` | Penalty for an unserved grouped order |
| M6 product price `π(p)` | `price_p` | Producer's unit price in TND/kg |
| M1 `omega` and M6 `ω(p)` | `handling_cost_kg` and `kg_per_order_p` | Hub handling cost vs mean kg/order |
| M2 `q` and M1 `q` | `alloc_kg[i,c,t]` and `ship_kg[s,h,p,t]` | Producer allocation vs hub dispatch |
| M6 `q` commission | `commission_rate` | Commission fraction |
| M6 `r` discount | `discount_rate` | Discount fraction |
| M5 `q(i)` | `stop_demand_kg[i]` | Quantity attached to a routing stop |
| M1 / M6 zone `z` | `zone_id = k` | Delivery zone; use `z` only for harvest zone |
| M2 fairness `α` | `alpha_equity[p]` | Max-min producer-offer utilisation, product-specific in the normalized version |
| M1 hub availability `alpha[s,h]` | `hub_available[s,h]` | Scenario availability; do not confuse with equity |

### 2.4 Shared parameter dictionary

The code should use one authoritative copy of each physical parameter. Examples:

- `producer_block[i]`, `assigned_hub[i]`, `harvest_zone[i]` from the M1 baseline assignment.
- `m1_supply_kg[s,b,p,t_m1]`, `m1_demand_kg[s,k,p,t_m1]`, `m1_harvest_quota_kg[s,z,p,t_m1]` from M1 preprocessing / forecast; then the mapped `weekly_supply_kg` / `weekly_demand_kg` / `weekly_quota_kg` for M2–M6.
- `hub_inbound_capacity_kg[h,t_m1]`, `hub_storage_capacity_m3[h]` from the selected M1 build option, plus weekly operational capacities `hub_processing_capacity_kg[h,week_id]` calibrated for M3/M4.
- `road_graph_version`, `closure_scenario_id`, `edge_length_km`, `edge_travel_time_h`, `edge_ascent_m`, `vehicle_allowed`, and separate cached distance-/time-/cost-path IDs from shared road preprocessing.
- `estimated_collection_cost_tnd_per_kg` and `estimated_delivery_cost_tnd_per_kg` from M1; actual own-fleet tour costs from M5.
- `road_cost_rate_tnd_per_kg_km[origin,destination,mode]` for road-based channels using distance-proportional per-kg costs; this is an ordered-pair parameter and may be asymmetric.
- `postal_tariff_tnd[service,origin_zone,destination_zone,weight_band]` for La Poste / EMS; keep it separate from road-km costs.

### 2.5 Transport-cost convention

For road-based transport where the project's tariff is a per-kilometre, per-kilogram rate:
\[
\rho_{ijm}=\text{road\_cost\_rate}_{ijm}
\quad[\mathrm{TND/(kg\cdot km)}],
\]
\[
c^{kg}_{ijm}=\rho_{ijm}\,d_{ij}\quad[\mathrm{TND/kg}],
\qquad
C_{ijm}(Q)=\rho_{ijm}\,d_{ij}\,Q\quad[\mathrm{TND}].
\]
The ordered pair matters: `rho[i,j]` and `rho[j,i]` may differ if direction, vehicle access, road profile or operating conditions differ. Apply the coefficient to the relevant road-based/direct/own-fleet option only where this costing rule is specified. For La Poste, use its separate tariff table (weight band, service and zones), not `rho × distance × kg`.

For M5's own-fleet route realization, use actual route-level fixed, fuel, driver and maintenance costs. Do not add both the same route's rate-based M4 estimate and its full realized M5 cost as separate expenses; use M5 to replace / recalibrate the estimate.

---

## 3. M1 — Hub location, supply/demand forecasts and scenario MILP

**Authority:** M1 v2.0 final Markdown. The earlier M1 PDF and `Contexte et périmètre.pdf` are not allowed to override it.

### 3.1 Spatial and operational scope

- Supply is represented by 100 m producer blocks, coarsened to 500 m–1 km in very sparse rural areas when needed.
- Demand is represented by demand zones, not by 100 m cells.
- No individual producer coordinates are required in the M1 population proxy; field registries can replace modelled counts when available.
- Hubs are chosen once for the planning year. Assignments and stock decisions may adapt by scenario.
- Base infrastructure case: retrofit of an existing building. New construction is enabled only through an explicit `allow_new_build` parameter.
- La Poste is a fallback for eligible dried/packed products, not fresh plants. Its eligibility must be checked at the office level for the express service.

### 3.2 Preprocessing equations E1–E19

All these calculations run before the M1 optimizer. Their outputs are parameter tables, not decision variables.

#### E1 — Eligible women and potential pickers

\[
W_b=\sum_{a\in\{15\text{--}19,20\text{--}24,\ldots,60\text{--}64\}}F_{b,a}
\]
\[
\varepsilon_b=\varepsilon_0\,\mathbf 1[d_b^{forest}\le D^{forest}],\qquad
M_b^{pot}=\varepsilon_b W_b.
\]
Use a GDA/CRDA registered count when available; WorldPop is a population proxy, not a census of active pickers. Source priors \(\varepsilon_0\in[0.10,0.30]\) and \(D^{forest}\in[5,10]\) km are assumptions [A], not measured parameters.

#### E2 — Capacity of an active picker

\[
c_i=\rho_i H_i D_i\quad[\mathrm{kg/season}],
\]
\[
\widehat c_{i,y}=\lambda_c c_{i,y}+(1-\lambda_c)\widehat c_{i,y-1},
\qquad
cap_b=\begin{cases}
\frac{1}{N_b}\sum_{i\in b}\widehat c_i,&\text{history exists},\\
cap_0,&\text{otherwise.}
\end{cases}
\]
The source uses an order-of-magnitude prior \(cap_0\approx10\) kg/day × 44 days ≈ 440 kg/season [A]. The 44 days and daily productivity must be calibrated by the pilot.

#### E3 — Recruitment growth (Bass-type diffusion with a ceiling)

\[
A_b=T_b^{walk}+\min_{h\in H}T_{bh},\qquad p_b=p_0e^{-\beta A_b},
\]
\[
w_{bb'}=\frac{e^{-d_{bb'}/\ell}}{\sum_{b''\ne b}e^{-d_{bb''}/\ell}},
\qquad
\bar n_{b,y}=\sum_{b'\ne b}w_{bb'}\frac{N_{b',y}}{M_{b'}^{pot}},
\]
\[
N_{b,y+1}=N_{b,y}+(p_b+q_B\bar n_{b,y})(M_b^{pot}-N_{b,y}),
\qquad p_0+q_B\le1.
\]
`q_B` is the Bass imitation coefficient; do not name it simply `q` in code. The source values are starting priors only. `N[b,0]` is the registered active count.

#### E4–E6 — Forecast supply, sustainable ceiling and cap

\[
\widehat S_{b,p,y}=N_{b,y}\,cap_b\,mix_{b,p},\qquad \sum_p mix_{b,p}=1,
\]
\[
Q_{z,p}^{nat,s}=acc_z\,rot_z\,Area_{z,p}\,yld_p\,\epsilon^s_{z,p}(1-burn^s_z),
\]
\[
S^s_{b,p}=\widehat S_{b,p,y^*}
\min\!\left(1,\frac{Q_{z(b),p}^{nat,s}}
{\sum_{b'\in z(b)}\widehat S_{b',p,y^*}}\right).
\]
`acc[z]` is the legally accessible share; `rot[z]` is the yearly rotation share; `Area[z,p]` is the species area; `yld[p]` is sustainable yield per hectare; `epsilon` is the scenario climate factor; `burn` is the burned share. Protected zones have `acc=0`. The M1 v2 file adopts rotation and protected-area exclusion, but sustainable yield and current zone-level data remain [T]. Avoid division by zero when the forecast denominator is zero.

#### E7 — Seasonal supply

\[
sea_{p,t}\ge0,\qquad \sum_t sea_{p,t}=1,
\]
\[
sup^s_{b,p,t}=sea_{p,t}S^s_{b,p},\qquad
S^{tot,s}_b=\sum_{p,t}sup^s_{b,p,t}.
\]
`sup` is kg per period; `Stot` is annual kg across products. Product calendars must be field-checked.

#### E8–E9 — Demand and propagation of penetration

\[
dem^s_{k,p,t}=\zeta_s\,pop_k\,pen_k\,cons_p\,sd_{k,t}+dem^B_{k,p,t},
\qquad sd_{k,t}\ge0,\quad\sum_t sd_{k,t}=1,
\]
\[
pop_k=dens_k\,area_k,\qquad pen_k=U_k/pop_k,
\]
\[
pen_{k,y+1}=pen_{k,y}+
\left(p_d+q_d\sum_{k'\ne k}g_{kk'}pen_{k',y}\right)
(pen_k^{max}-pen_{k,y}),
\]
\[
g_{kk'}=\frac{pop_{k'}dist_{kk'}^{-\gamma}}
{\sum_{k''\ne k}pop_{k''}dist_{kk''}^{-\gamma}}.
\]
`demB` is contracted buyer demand (kg/period). Ensure it is not also included in the population-based component. Ramadan, Eid and tourism can shape `sd`, but their weights are [T].

#### E10 — Directed road paths, distance, time and climb

For each scenario and ordered pair, preserve the relevant path alternatives rather than assuming that one route is simultaneously shortest in distance and fastest in time. In particular:
\[
P^{dist,s}_{ij}=\arg\min_{P\in\mathcal P^s_{ij}}\sum_{e\in P}\ell_e,
\qquad
P^{time,s}_{ij}=\arg\min_{P\in\mathcal P^s_{ij}}\sum_{e\in P}\frac{\ell_e}{u_e},
\]
\[
L^{dist,s}_{ij}=\sum_{e\in P^{dist,s}_{ij}}\ell_e,
\qquad
T^{time,s}_{ij}=\sum_{e\in P^{time,s}_{ij}}\frac{\ell_e}{u_e}.
\]
The road-graph speed is \(u_e=u^{cls}_{class(e)}\,\xi_{surface(e)}\). Also retain climb, vehicle admissibility and path-edge IDs for each stored path. A third path, `P_cost`, may be computed by minimizing the road operating-cost criterion when the per-km fuel, gradient, surface and driver-time terms justify it.

**[NORM] Path-purpose rule:** use `P_dist` for distance-based savings / distance reporting; use `P_time` for fastest-time estimates and lower-bound time-window screening; use a cost-selected path for cost estimates when available. Never report the distance of one path and the time of another as though they describe one physical trip. For an actual selected M1/M5 route, compute distance, time, climb and cost on the same selected physical path. If M1 uses fastest time as a feasibility lower bound and shortest distance as a cost proxy, label them as separate strategic bounds / proxies, not as one executable route.

`vehicle_allowed` is path-specific: a path is feasible for a vehicle class only if every edge on that path permits that class.

#### E11–E12 — Vehicle fuel rate and collection cost per kg

\[
\kappa_v(g)=\kappa^0_v(1+\theta_v\max(g,0))\quad[\mathrm{L/km}],
\]
\[
c^{seg}_{v,e}=\ell_e\left(\kappa_v(g_e)pfuel_v+\mu_{v,surface(e)}\right)\quad[\mathrm{TND}],
\]
\[
K^{trip}_{v,bh}=\frac{F^{day}_v}{n^{trip}_v}
+\sum_{e\in P_{b\to h}}c^{seg}_{v,e}
+\sum_{e\in P_{h\to b}}c^{seg}_{v,e}
+w^{drv}(T_{b\to h}+T_{h\to b}),
\]
\[
\tau^s_{bh}=\min_{v\in\mathcal V^s_{bh}}
\frac{K^{trip}_{v,bh}}{Q_vlf_v}.
\]
**[NORM]** The v1 PDF's `2 ×` outbound-path expression assumes the return route is identical. Since the M5 graph is directed and roads may be one-way, compute outbound and return paths separately. `Fday`, `ntrip`, `wdrv`, payload, load factor and vehicle rates are calibration inputs. M1's consolidated cost per kg is a strategic estimate, not the final route cost.

#### E13 — Walking access to a road

\[
v^{walk}(S)=6e^{-3.5|S+0.05|}\quad[\mathrm{km/h}],
\qquad
T_b^{walk}=\min_{path\ to\ road}\sum_{c}\frac{\ell_c}{v^{walk}(S_c)}.
\]
The optional `Twalk_max` is a field/operational threshold [A].

#### E14 — Hub-to-demand-zone delivery cost

Use the same round-trip cost logic as E12, with a directed hub-to-zone path and a separately computed zone-to-hub return path:
\[
\tau^{del,s}_{hk}=\min_v
\frac{K^{trip}_{v,hk}}{Q_vlf^{del}_v}.
\]
Do not use the collection-side cost as a substitute if delivery vehicles, load factors or route restrictions differ.

#### E15 — La Poste eligibility and tariff

\[
B^{post}=\{b:\text{all relevant products are post-eligible and }d_b^{post}\le d_{max}^{post}\},
\]
\[
p_b^{post}=\frac{tariff(\bar w,zone)}{\bar w},
\qquad
\psi_b^{post}=\psi_0+\psi_1lead_b.
\]
Only offices offering the relevant express service qualify. Fresh plants are excluded. The domestic tariff and detailed domestic parcel conditions remain [T].

#### E16 — Road closure probability and scenarios

\[
\operatorname{logit}(p^w_e)=\beta_0+\beta_1g_e+\beta_2alt_e+
\beta_3unpaved_e+\beta_4nearoued_e+\beta_5slide_e,
\]
\[
p^{w,s}_e=\min(1,sev_s p^w_e).
\]
A road arc is available only if a permitted path remains in scenario `s` and satisfies the applicable time limit. `hub_available[s,h]` captures hub outages. Scenario probabilities must satisfy:
\[
prob_s\ge0,\qquad \sum_s prob_s=1.
\]
The M1 v2 file recommends 3–6 reduced scenarios after generating and clustering a wider set. Scenario probabilities are inputs, not decision variables.

#### E17 — Candidate-site feasibility

A candidate site must satisfy the selected hard filters:
\[
g_h\le g_{max},\quad water_h=0,\quad d_h^{oued}\ge d_{flood},
\]
\[
LC_h\notin X^{class},\quad protected_h=0,\quad d_h^{road}\le d_{road,max}.
\]
Use the 90th percentile of DEM-cell slope inside the candidate block. The slope threshold is in **percent**. **[NORM]** A retrofit option additionally requires a verified usable existing building of adequate area. A greenfield site is available only when `allow_new_build=true` and the land-cover / authorization rules allow it.

#### E18 — Site capital cost and annualization

For new construction:
\[
Capex_{h,m}=A_m\left(land_h+bld_m(1+a_g g_h+a_a alt_h/1000)\right)
+c^{acc}d_h^{road}+c^{el}d_h^{el}.
\]
For retrofit:
\[
Capex_{h,R}=A_R bld_R\quad\text{(source simplification; verify whether access/electricity work is needed)},
\]
\[
CRF(r,n)=\frac{r(1+r)^n}{(1+r)^n-1},\qquad
f_{h,m}=Capex_{h,m}CRF(r,n)+Opex_m^{fix}.
\]
Use `CRF=1/n` in the zero-interest limit. `Capex` is TND investment; `f` is annualized TND/year.

#### E19 — Sparse assignment arcs and spatial aggregation

For each scenario and producer block:
\[
H_b^s=\{h:\ hubAvailable_{s,h}=1,\ roadArcAvailable_{s,b,h}=1,
L^s_{bh}\le L_{max},\ (T^s_{bh}\le T_{max}^{fresh}\text{ if fresh})\}.
\]
Keep the `Knn` cheapest feasible assignment arcs by `tau`, including the cheapest feasible arc. If none exist, the block can only use eligible La Poste or remain unserved. For large data, cluster blocks within 500 m–1 km, then refine at 100 m after choosing hub locations.

### 3.3 M1 decision variables

| Variable | Domain | Meaning |
|---|---|---|
| \(y_{hm}\) | binary | Open candidate site `h` with build option `m` |
| \(Y_h=\sum_m y_{hm}\) | expression | Hub `h` is open |
| \(x^s_{bh}\) | binary | Producer block `b` is assigned to hub `h` in scenario `s` |
| \(x^{post,s}_b\) | binary | Block `b` uses La Poste in scenario `s` |
| \(u^s_b\) | binary | Block `b` is unserved in scenario `s` |
| \(z^s_{kh}\) | binary | Delivery zone `k` is assigned to hub `h` in scenario `s` |
| \(\bar z^s_k\) | binary | Demand zone `k` is unserved in scenario `s` |
| \(I^s_{hpt}\) | nonnegative continuous | End-of-period stock of product `p` at hub `h` |
| \(q^s_{hpt}\) | nonnegative continuous | Product dispatched from hub `h` to demand zones |
| \(v^s_{hpt}\) | nonnegative continuous | Unmet demand attributed to hub `h` |

### 3.4 M1 objective

\[
\min\quad Fix+\sum_s prob_sR_s,
\qquad Fix=\sum_{h,m}f_{hm}y_{hm}.
\]

For each scenario:
\[
\begin{aligned}
R_s={}&\underbrace{\sum_{b,h\in H_b^s}(\tau^s_{bh}+c^{hand})S^{tot,s}_b x^s_{bh}}_{C_{col}+C_{hand}}\\
&+\underbrace{\sum_{b\in B^{post}}(p_b^{post}+\psi_b^{post})S^{tot,s}_b x_b^{post,s}}_{C_{post}}\\
&+\underbrace{\sum_b\psi^{sup}S^{tot,s}_b u_b^s}_{C_{unserved\ supply}}\\
&+\underbrace{\sum_{k,h\in H_k^s,p,t}\tau^{del,s}_{hk}dem^s_{kpt}z^s_{kh}}_{C_{del}}\\
&+\underbrace{\sum_{h,p,t}\eta_pI^s_{hpt}}_{C_{holding}}\\
&+\underbrace{\sum_{h,p,t}\phi_pv^s_{hpt}+\sum_{k,p,t}\phi_pdem^s_{kpt}\bar z^s_k}_{C_{unmet\ demand}}.
\end{aligned}
\]

`c_hand` is the common spelling for the M1 handling cost per kg (`omega` in the source). `C_del` deliberately charges the full demand assigned to a hub and is therefore conservative; M4/M5 later compute more detailed delivery costs. The integrated reporting layer must not add this strategic estimate to the full actual M4/M5 cost as though both were separate realized expenses.

### 3.5 M1 constraints C1–C13

\[
\tag{C1}\sum_{h\in H_b^s}x^s_{bh}+x_b^{post,s}+u_b^s=1
\qquad\forall s,b.
\]
Each block is assigned to exactly one hub, La Poste, or unserved. This is the source base case; product-specific splitting for mixed fresh/dried blocks is an extension.

\[
\tag{C2}x^s_{bh}\le hubAvailable_{s,h}Y_h
\qquad\forall s,b,h\in H_b^s.
\]
Strong linking of assignments to an open and available hub.

\[
\tag{C3}Y_h=\sum_{m\in M_h}y_{hm}\le1\qquad\forall h.
\]
At most one build option per site.

\[
\tag{C4}\sum_{b\in inc^s_h}\left(\sum_p sup^s_{bpt}\right)x^s_{bh}
\le\sum_mQ^{in}_{hm}y_{hm}\qquad\forall s,h,t.
\]
Inbound throughput, per period.

\[
\tag{C5a}\sum_{h\in H_k^s}z^s_{kh}+\bar z^s_k=1\qquad\forall s,k,
\]
\[
\tag{C5b}z^s_{kh}\le hubAvailable_{s,h}Y_h\qquad\forall s,k,h\in H_k^s.
\]
Each demand zone is assigned to one reachable open hub or marked unserved.

\[
\tag{C6}I^s_{hpt}=(1-\delta_p)I^s_{hp,t-1}
+\sum_{b\in inc^s_h}sup^s_{bpt}x^s_{bh}-q^s_{hpt}
\qquad\forall s,h,p,t,
\]
where `t-1` is cyclic (the period before the first period is the last period).

\[
\tag{C7}q^s_{hpt}+v^s_{hpt}
=\sum_{k\in zinc^s_h}dem^s_{kpt}z^s_{kh}
\qquad\forall s,h,p,t.
\]

\[
\tag{C8}\sum_p vol_p I^s_{hpt}\le\sum_mG_{hm}y_{hm}
\qquad\forall s,h,t.
\]
Storage capacity is measured in m³, hence `vol_p` in m³/kg.

\[
\tag{C9}\sum_{b\in inc^0_h}S^{tot,0}_bx^0_{bh}\ge V^{min}Y_h
\qquad\forall h.
\]
Minimum annual supply volume for an open hub, checked in the baseline scenario.

\[
\tag{C10}\sum_{h,m}Capex_{hm}y_{hm}\le Budget,
\qquad
\tag{C11}\sum_hY_h\le H^{max}.
\]

\[
\tag{C12}Y_h+Y_{h'}\le1
\quad\forall(h,h'):\ dist(h,h')<d^{min}.
\]
Optional spacing constraint.

\[
\tag{C13}y,x,x^{post},u,z,\bar z\in\{0,1\},\qquad I,q,v\ge0.
\]

### 3.6 M1 variants and reporting

- Default: expected scenario cost as above.
- Worst case: add \(\eta^w\), minimize `Fix + eta_w`, and require \(\eta^w\ge R_s\) for all scenarios.
- CVaR: use the Rockafellar–Uryasev linearization documented in M1 v2; confirm confidence level `a` and risk weight `lambda_risk` separately from M2 fairness.
- Coverage alternative: report `SupCov` and `DemCov`; use epsilon-constraints to study cost vs coverage rather than adding unscaled kilograms and dinars.
- Always report objective value, best bound, MIP gap, solve time, coverage, unserved supply and unserved demand.

\[
SupCov=\sum_sprob_s\frac{\sum_bS^{tot,s}_b(1-u^s_b)}{\sum_bS^{tot,s}_b},
\qquad
DemCov=\sum_sprob_s\frac{\sum_{h,p,t}q^s_{hpt}}{\sum_{k,p,t}dem^s_{kpt}}.
\]

Other M1 KPIs from v2 include La Poste share, weighted average collection distance, weighted P90 travel time, inbound and storage utilization, cost per kg delivered, scenario regret, severe-winter resilience and accessibility inequality (Gini of travel times weighted by potential pickers).

For risk-aware optimization, the M1 source also gives the CVaR form:
\[
CVaR_a(R)=\xi+\frac{1}{1-a}\sum_sprob_s w_s,\qquad
w_s\ge R_s-\xi,\quad w_s\ge0,
\]
and the blended objective `Fix + (1-lambda_risk)*expected_cost + lambda_risk*CVaR`. For an epsilon-constraint study, minimize expected cost subject to `SupCov >= theta_sup` and `DemCov >= theta_dem`.

M1 cross-checks from the source are a p-median model and a capacitated maximal-covering model. They are simplified baselines, not replacements for the full scenario MILP:
\[
\text{p-median: }\min\sum_{b,h}S_b\tau_{bh}x_{bh},\quad
\sum_hx_{bh}=1,\quad x_{bh}\le Y_h,\quad\sum_hY_h=p,
\]
\[
\text{capacitated covering: }\max\sum_bS_b\chi_b,\quad
\chi_b\le\sum_{h:T_{bh}\le T^{cov}}x_{bh},\quad
\sum_hx_{bh}\le1,\quad x_{bh}\le Y_h,\quad
\sum_bS_bx_{bh}\le C_hY_h,\quad\sum_hY_h\le p.
\]

### 3.7 M1 outputs (canonical interface)

| Output | Key | Consumers |
|---|---|---|
| Selected hub and option | `hub_id, build_option, open=1` | M2, M3, M4, M5, M6/reporting |
| Baseline producer attachment | `producer_id -> hub_id` (producer inherits block assignment) | M2, M3, M4 |
| Scenario backup attachment | `scenario_id, block_id -> hub_id` | M4 / scenario reporting |
| Demand-zone attachment | `zone_id -> hub_id` | M4, M6 |
| La Poste-eligible blocks / assignments | `block_id, post_eligible, post_assigned` | M4 |
| Chosen hub capacities | `hub_id, inbound_kg_per_period, storage_m3` | M3, M4 |
| Strategic supply forecast | `scenario_id, block_id, product_id, m1_period_id, supply_kg` plus mapped `week_id, weekly_supply_kg` | M2, M3 |
| Strategic demand forecast | `scenario_id, zone_id, product_id, m1_period_id, demand_kg` plus mapped `week_id, weekly_demand_kg` | M6, M4 |
| Strategic sustainable quota | `scenario_id, harvest_zone_id, product_id, m1_period_id, quota_kg` plus mapped `week_id, weekly_quota_kg` | M2, M3 |
| Strategic transport estimates | `scenario_id, origin_id, destination_id, road_cost_rate_tnd_per_kg_km, cost_tnd_per_kg, distance_path_km, time_path_h, path_ids` | M2, M4; calibrated against M5 |
| Annualized investment and cost components | `run_id, fix_tnd_per_year, component_costs` | Reporting |

---

## 4. M2 — Allocation of grouped orders among producers

**Source model:** LP, continuous allocations only. No binary producer-selection variable in the base model.

### 4.1 Sets and inputs

- `I`: producers; `C`: grouped orders; `P`: products; `T`: weeks; `Z^H`: harvest zones.
- `p(c)`: product requested by grouped order `c`.
- `Q_c`: order quantity (kg); `d_c`: deadline; `g_c`: minimum grade.
- `O_{i,p,t}`: declared producer offer (kg) for product `p` in week `t`; zero outside season.
- `g_{i,p}`: producer grade; `z(i)`: harvest zone; `h(i)`: hub inherited from M1.
- `Q^{nat}_{z,p,t}`: sustainable quota from M1.
- `s_max`: maximum fraction of one group order allocated to any one producer.
- `c^{alloc}_{i,p,t}`: collection-cost proxy per kg from M1 (or a calibrated allocation cost); use one cost source, not both `kappa*distance` and M1 `tau`.
- `P_{i,p,t}`: producer price in TND/kg if it is a real procurement cost in this decision.
- `pen_c`: penalty for unserved group-order kg.

Eligibility is built before optimization:
\[
E_{i,c,t}=1
\]
only if the grade is sufficient, offer is positive, period is before the deadline, freshness/collection lead time is feasible and the producer is allowed by the M1 hub assignment.

### 4.2 Variables

\[
g_{i,c,t}\ge0\quad[\mathrm{kg}]
\]
quantity allocated from producer `i` to grouped order `c` in period `t`;
\[
u_c\ge0\quad[\mathrm{kg}]
\]
unserved part of order `c`;
\[
\alpha^{eq}_p\in[0,1]
\]
minimum utilisation rate of eligible producer offers for product `p`.

**[NORM]** The source uses a single `alpha` but its fairness constraint contains an unindexed product offer. Use `alpha_equity[p]` to prevent the denominator from being ambiguous when a producer offers multiple products. If the team chooses one global fairness rate instead, the denominator must explicitly aggregate product-specific eligible offers using a documented weighting rule.

### 4.3 Objective

\[
\min\quad
\sum_{i,c,t}\left(c^{alloc}_{i,p(c),t}+\chi_{buy}P_{i,p(c),t}\right)g_{i,c,t}
+\sum_c pen_cu_c
-\lambda_{eq}\sum_p\alpha^{eq}_p.
\]

`chi_buy` is 1 only if producer purchase price is actually a cost borne by the allocating entity. If the buyer fixes the order price and `P_i` is used only to compute producer revenue, set `chi_buy=0` and keep price outside this objective.

**[NORM]** `lambda_eq` must have units TND per unit of fairness ratio if this weighted sum is used. A more transparent implementation is lexicographic optimization: minimize sourcing/unserved cost first, then maximize `alpha_equity` within a stated cost tolerance.

### 4.4 Constraints

**Order balance**
\[
\tag{M2-1}\sum_{i,t:E_{i,c,t}=1}g_{i,c,t}+u_c=Q_c
\qquad\forall c.
\]

**Shared offer capacity**
\[
\tag{M2-2}\sum_{c:p(c)=p}g_{i,c,t}\le O^{M2}_{i,p,t}
\qquad\forall i,p,t.
\]
`O^M2` is the offer available to M2 after applying the agreed M2/M3 allocation rule. If M2 and M3 use one declared offer pool, this is not simply the full `O`; it must be debited by any M3 reservation.

**Maximum producer share in an order**
\[
\tag{M2-3}\sum_tg_{i,c,t}\le s_{max}Q_c
\qquad\forall i,c.
\]
If `s_max=0.40`, at least three eligible producers are needed to serve an order fully. The unserved variable keeps the model feasible when this is impossible.

**Sustainable quota — shared ledger**
\[
\tag{M2-4}\sum_{i:z(i)=z}\sum_{c:p(c)=p}g_{i,c,t}
+Reserve^{M3}_{z,p,t}
\le Q^{nat}_{z,p,t}
\qquad\forall z,p,t.
\]
`Reserve_M3` is the amount of the same harvest quota already committed to M3 deposits / inventory. If M2 and M3 have separate physically declared supply pools, replace this shared constraint with separate verified pool limits. The source marks the allocation rule as unresolved.

**Max-min utilisation fairness**
\[
\tag{M2-5}\sum_{c:p(c)=p}\sum_tg_{i,c,t}
\ge\alpha^{eq}_p O^{eligible}_{i,p}
\qquad\forall i\in E_p,p,
\]
where `O_eligible` is the producer's offer over weeks that are eligible for at least one grouped order of product `p`. Do not use the producer's entire annual offer if some of it cannot be sold through M2.

**Deadline / eligibility**
\[
\tag{M2-6}g_{i,c,t}=0\quad\text{whenever }E_{i,c,t}=0.
\]

**Domains**
\[
g_{i,c,t}\ge0,\quad u_c\ge0,\quad0\le\alpha^{eq}_p\le1.
\]

### 4.5 M2 preprocessing and outputs

- Filter by product, quality grade, declared availability, freshness lead time, harvest zone quota and order deadline.
- The M2 base model remains an LP. If the team adds a binary `y_{i,c}` meaning producer `i` is selected, minimum allocation or maximum producer count, M2 becomes MILP.
- Producer revenue KPI: `producer_revenue_i = sum_{c,t} P_{i,p(c),t} * g_{i,c,t}`.
- Send M4: producer, grouped order, destination buyer, product, kg, week and deadline.
- Send reporting: unserved kg per order, fairness rates, procurement/collection proxy cost and producer revenue.
- The source's revenue-minimum option is not in the base model. Treat it as a KPI or add an explicitly soft constraint with a shortfall variable if the team approves.

---

## 5. M3 — Buffer stock and inventory interface (incomplete source)

No standalone M3 file was included. The following is the **minimum interface contract**, not a replacement for a missing M3 specification.

### 5.1 Required inputs

- M1: hub locations/options, storage capacity, seasonal supply, initial stock profile, product-specific volume and loss parameters.
- M2: grouped-order commitments and any supply already reserved for grouped orders.
- Producers / M4: deposits arriving at each hub by product and week; outbound demand/dispatch requirements.
- M6: near-expiry batches, expiry periods and demand forecast.

### 5.2 Minimum stock-conservation invariant [PROP]

For each hub, product and week:
\[
I^{end}_{h,p,t}=(1-\delta_p)I^{open}_{h,p,t}
+Receipt_{h,p,t}-Dispatch_{h,p,t}-Expiry_{h,p,t},
\]
\[
I^{end}_{h,p,t}\ge0,
\qquad
\sum_p vol_pI^{end}_{h,p,t}\le G_h.
\]
`I_open` is the previous period's closing inventory (cyclic only for the M1 annual planning model if that is the chosen boundary convention). M3 must define lot-level expiry / FEFO treatment before M6's near-expiry variable can be coded definitively.

### 5.3 M3 outputs

`stock_available[h,p,t]`, `stock_received[h,p,t]`, `stock_reserved[h,p,t]`, `stock_dispatchable[h,p,t]`, `stock_end[h,p,t]`, `near_expiry_kg[h,p,t]`, `expiry_kg[h,p,t]` and their lot IDs / expiry dates.

**[TEAM]** The team must provide the full M3 optimization objective, reorder/lot-sizing decisions, initial-stock assumptions, expiry rules and whether M2/M3 share the same producer offer and sustainable quota. Do not code a complete M3 solver from this interface alone.

---

## 6. M4 — Weekly flow allocation over channels

**Source model:** pure LP with continuous kg flows and unserved quantity. A feasible route is an end-to-end path for one order, with no more than three transport legs in the source's implementation convention.

### 6.1 Route candidates and parameters

For each order `k`, construct a feasible set `R_k`. A route `r` is a complete path from the order's source to destination, for example:

1. producer → client by direct handover;
2. producer → client by Rapid-Poste / EMS;
3. producer → hub → client by own fleet and external carrier;
4. producer → hub → inter-hub shuttle → client hub → client;
5. producer → hub for M3 deposit;
6. hub stock → client.

Each route must store its ordered legs, transport mode, hub(s) used, total time, product eligibility, per-channel capacity consumption and marginal cost per kg. Remove routes that violate time windows or mode/product rules before solving.

### 6.2 Variables

\[
x_{k,r}\ge0\quad[\mathrm{kg}],\qquad u_k\ge0\quad[\mathrm{kg}].
\]
`x[k,r]` is the quantity of order `k` assigned to complete route `r`; `u[k]` is unserved quantity.

### 6.3 Objective

\[
\min\quad \sum_k\sum_{r\in R_k}c_{k,r}x_{k,r}
+\sum_k pen_k^{M4}u_k.
\]
`c[k,r]` must be in TND/kg and include all legs, handling and relevant external-carrier costs. For a road leg, calculate `road_leg_cost_tnd_per_kg = road_cost_rate_tnd_per_kg_km[i,j,mode] * road_distance_km[i,j]`; multiply by `x[k,r]` kg in the objective. Keep La Poste’s published / collected parcel tariff as a separate channel cost. A fixed per-trip charge must be allocated consistently as an average marginal cost or moved to a fixed-charge MILP; do not mix TND/trip with TND/kg.

### 6.4 Constraints

**Order balance**
\[
\tag{M4-1}\sum_{r\in R_k}x_{k,r}+u_k=Q_k\qquad\forall k.
\]

**External channel capacities**
\[
\tag{M4-2}\sum_{k,r}a_{k,r,m,t}x_{k,r}\le Cap^{channel}_{m,t}
\qquad\forall m,t.
\]
`a` is the quantity of channel capacity consumed by one kg on route `r` (usually 0/1 for a channel used once; larger if a route uses it more than once).

**Hub processing / handling capacity**
\[
\tag{M4-3}\sum_{k,r}a^{hub}_{k,r,h,t}x_{k,r}
\le Cap^{process}_{h,t}\qquad\forall h,t.
\]
The source deliberately assigns hub processing-capacity enforcement to M4, not M2.

**Stock available from M3**
\[
\tag{M4-4}\sum_{k,r\in R^{stock}_{h,p,t}}x_{k,r}
\le StockAvailable_{h,p,t}\qquad\forall h,p,t.
\]
Use only routes that actually draw from stock in this constraint; producer-direct flows must not be incorrectly charged against hub stock.

**Coarse own-fleet capacity (optional)**
\[
\tag{M4-5}\sum_{k,r\in R^{own}_{h,t}}a^{fleet}_{k,r}x_{k,r}
\le FleetCapacity^{approx}_{h,t}.
\]
This is only a weekly aggregate screening constraint. M5 remains authoritative for feasible vehicle tours, daily capacity and time windows. Avoid enforcing the same capacity twice with incompatible units.

**Domains**
\[
x_{k,r}\ge0,\qquad u_k\ge0.
\]

### 6.5 What makes M4 a pure LP — and when it stops being one

M4 is an LP because each order quantity is divisible, candidate end-to-end routes are generated before solving, and costs/capacities are linear per kg. The LP may split one order over multiple routes. If the team requires one indivisible channel per order, minimum shipment sizes, a fixed vehicle activation cost, or a binary “use carrier” decision, add binary variables and reclassify M4 as MILP.

### 6.6 M4 inputs and outputs

Inputs: M1 hub / zone assignments and capacities, M2 grouped-order allocations, M3 stock and deposits, M6 expected demand / commercial options, shared route times / channel prices / channel capacities.

Outputs to M5: exact pickup and delivery tasks for own-fleet trucks, hub shuttle tasks, stop coordinates / road-node IDs, kg, service duration, time window, vehicle restrictions and route type. Outputs to reporting: external-channel kg and cost, unserved kg, service rate, capacity use and dual prices (shadow prices) of capacity constraints.

---

## 7. M5 — Road graph, sparse stop graph and vehicle routing

The M5 source describes three layers: (1) the directed road graph and pairwise path alternatives, (2) a candidate-arc filter between stops, and (3) a Gurobi VRP that chooses vehicles, stop order and schedules for the weekly operating plan. The source currently gives a filtering implementation sketch but not a complete VRP MILP. The VRPTW below is the normalized coding formulation.

### 7.1 Road graph contract

`G_route=(N,E)` is a **directed** road graph. Every directed edge should contain at least:

```text
length_m, travel_time_s, ascent_m, descent_m,
surface, road_class, open_by_scenario, allowed_vehicle_classes
```

Stops are snapped to a nearby road node using a documented maximum snap distance. A stop that cannot be snapped to a valid road node is flagged for manual correction or another first/last-mile method.

### 7.2 Pairwise path attributes: distance and time are separate

For each ordered pair of stops `i,j`, scenario `s` and compatible vehicle class `v`, compute and cache separate path alternatives when they differ:

```text
path_distance_optimal_edge_ids[i,j,s,v]
path_time_optimal_edge_ids[i,j,s,v]
path_cost_optimal_edge_ids[i,j,s,v]       # optional if cost profile is available

shortest_distance_km[i,j,s,v]
fastest_travel_time_min[i,j,s,v]
distance_path_ascent_m[i,j,s,v]
time_path_ascent_m[i,j,s,v]
road_cost_rate_tnd_per_kg_km[i,j,s,v]
```

The distance-optimal path and time-optimal path are allowed to differ. This is expected on a real road graph: a longer road can be faster, and a shorter rural track can be slower or unavailable to a vehicle class.

**Path-use rules:**

- Use the distance-optimal path for distance-based Clarke–Wright savings and distance summaries.
- Use the time-optimal path for fastest-time estimates and as a lower bound for time-window screening.
- If a cost-optimal path is computed, use it for the route-cost alternative.
- When Gurobi selects an actual route arc for execution, the path chosen for that arc must be a single physical path. Compute that selected path's distance, travel time, climb, allowed vehicle class and cost together for reporting and feasibility. Do not combine `shortest_distance_km` from one path with `fastest_travel_time_min` from another to claim one actual trip has both attributes.

A robust implementation can retain a small nondominated set of candidate paths (distance, time, cost) per ordered pair and let the route/path choice select one. At minimum, cache separate named path records and select a physically consistent path before execution.

**Directed roads:** OSM one-way rules can make `i→j` differ from `j→i`. Keep ordered pairs and compute both directions independently. Never symmetrize distances, times or costs unless the road profile has established symmetry.

### 7.3 Directed Clarke–Wright savings

For a depot/hub `0`, use directed shortest-distance values by default for the savings heuristic. Joining route `0→i→0` and route `0→j→0` into `0→i→j→0` gives:
\[
S^{dist}_{ij}=d^{dist}_{i0}+d^{dist}_{0j}-d^{dist}_{ij}.
\]
For symmetric distances, `d[i,0]=d[0,i]`, and this reduces to the familiar source expression:
\[
S^{dist}_{ij}=d^{dist}_{0i}+d^{dist}_{0j}-d^{dist}_{ij}.
\]
The directed form is the correct default on one-way road graphs. If the heuristic is intentionally cost-based instead, substitute directed path costs from one consistent cost definition. Do not mix a distance value with a time or monetary-cost value.

On a bidirectional tree, the distance saving equals twice the shared path length from the depot to the branching point. On a graph with cycles, the saving formula remains calculable from shortest-path distances, but the interpretation as “twice the common road” is only approximate.

### 7.4 Candidate-arc filtering

For each ordered stop pair `i→j`, retain an arc only if:

1. a road path exists in the scenario and is usable by the vehicle class;
2. the earliest possible service at `i` cannot already make `j`'s latest service time impossible;
3. any *provably valid* load bound is satisfied;
4. the arc is retained by the savings / sparse-neighbour heuristic or is required for connectivity.

A valid time-window deletion test is:
\[
ea_i+s_i+t_{ij}>lb_j\quad\Longrightarrow\quad i\to j\text{ is infeasible},
\]
where `ea_i` is the earliest feasible service-start time, `s_i` is service duration and `lb_j` is the latest permitted service-start time. This test is valid only when `t_ij` is a lower bound on travel time and `ea_i` is a valid earliest time.

**Critical correction 3 — do not use `q_i+q_j>Q` as a general safe deletion rule.** That condition is not generally valid for delivery stops, mixed pickup/delivery tasks, or routes with an unload/reload. It may be used only under a proven route-type-specific bound. In the general model, enforce cumulative load along the selected route instead.

The savings threshold and `k_min=4–6` neighbours per stop are heuristics, not exact reductions. Keep depot connections and maintain sufficient incoming/outgoing connectivity. If the filtered model is infeasible or leaves tasks unserved, expand the candidate graph or solve without the heuristic filter. Compare objective, runtime, gap and service with an unfiltered baseline on small instances.

### 7.5 Bridge-based natural zones

For grouping rural stops, compute bridges on an undirected projection of the road graph, then contract the 2-edge-connected components into a bridge tree rooted at the hub. A group “behind a bridge” is the set of downstream components separated by that bridge.

**[NORM]** Simply removing all bridges and returning the resulting connected components does not, by itself, identify every downstream set behind each bridge. Use the rooted bridge tree. Treat the grouping as an optional heuristic, not as a routing decision.

### 7.6 Canonical VRPTW variables

For one depot/hub and one route type (collection or delivery):

- `N`: required stops;
- `V`: individual available vehicles, each with vehicle class, payload `Q_v`, shift window and fixed cost;
- `A_v`: feasible directed arcs, including depot-to-stop and stop-to-depot arcs;
- `x[i,j,v] ∈ {0,1}`: vehicle `v` directly traverses arc `i→j`;
- `a[i,v] ∈ {0,1}`: vehicle `v` serves stop `i`;
- `z[v] ∈ {0,1}`: vehicle `v` is activated;
- `u[i] ∈ {0,1}`: stop `i` is not served;
- `T[i,v] ≥ 0`: service-start time;
- `L[i,v] ≥ 0`: load after service at stop `i`.

A stop has fixed demand `d_i` kg, service duration `s_i`, time window `[ea_i,lb_i]`, and a task type (pickup or delivery). If a quantity is larger than any vehicle can carry, split it into explicitly identified load tasks before optimization or use a split-delivery extension.

### 7.7 Canonical VRPTW constraints

**Every task is served once or explicitly unserved**
\[
\tag{M5-1}\sum_{v\in V}a_{iv}+u_i=1\qquad\forall i\in N.
\]

**Each served stop has one incoming and one outgoing arc for the assigned vehicle**
\[
\tag{M5-2}\sum_{j:(i,j)\in A_v}x_{ijv}=a_{iv},
\qquad
\sum_{j:(j,i)\in A_v}x_{jiv}=a_{iv}
\quad\forall i\in N,v\in V.
\]

**Vehicle starts and returns to its assigned hub**
\[
\tag{M5-3}\sum_{j\in N}x_{0jv}=z_v,
\qquad
\sum_{i\in N}x_{i0v}=z_v
\quad\forall v\in V.
\]

**Fleet availability**
\[
\tag{M5-4}\sum_{v\in V_h}z_v\le N_h^{available}.
\]
If `V` indexes individual vehicles, availability can instead be enforced by defining only the vehicles that actually exist.

**Time windows and propagation**
\[
\tag{M5-5}ea_i a_{iv}\le T_{iv}\le lb_i a_{iv},
\]
\[
T_{jv}\ge T_{iv}+s_i+t_{ijv}-M(1-x_{ijv})
\quad\forall(i,j)\in A_v,\ i,j\in N.
\]
Add depot departure / return shift constraints using the vehicle's shift start and end. Use a valid tight `M`, not an arbitrary huge constant.

**Cumulative vehicle load**

Define signed load change:
\[
\Delta_i=\begin{cases}+d_i,&i\text{ is a collection/pickup},\\-d_i,&i\text{ is a delivery/drop-off}.\end{cases}
\]
For an arc `i→j`:
\[
\tag{M5-6}-M(1-x_{ijv})\le L_{jv}-L_{iv}-\Delta_j
\le M(1-x_{ijv}).
\]
For the first arc from the depot, let `B_v` be the initial load and enforce the same propagation on the depot arc:
\[
-M(1-x_{0jv})\le L_{jv}-B_v-\Delta_j\le M(1-x_{0jv})\qquad\forall j,v.
\]
For collection tours, `B_v=0`. On delivery tours, initialize the depot load to the sum of delivery quantities assigned to that vehicle:
\[
B_v=\sum_{i\in N^{delivery}}d_i a_{iv},\qquad 0\le B_v\le Q_vz_v.
\]
Capacity and nonnegative load:
\[
\tag{M5-7}0\le L_{iv}\le Q_v a_{iv}\qquad\forall i,v.
\]
For collection tours the load increases at each producer stop; for delivery tours it decreases at each client. If one tour mixes pickups and deliveries with precedence / parcel identity, add a pickup-and-delivery pairing model; the separate collection and delivery tour model is the default suggested by the M4 hand-off.

**Subtour elimination**

Use MTZ order variables or a single-commodity flow formulation. Positive travel-time propagation can also eliminate disconnected cycles when enforced on every selected arc, but an explicit subtour mechanism is recommended for a robust implementation.

### 7.8 VRPTW objective

\[
\min\quad
\sum_{v\in V}\sum_{(i,j)\in A_v}c^{empty}_{ijv}x_{ijv}
+\sum_vF_vz_v+\sum_i pen_i^{route}u_i
+\sum_{v}\sum_{(i,j)\in A_v}\gamma_{ijv}W_{ijv}.
\]
The last term is optional: it represents load-dependent fuel / slope cost. It must not be coded as the product `L[i,v] * x[i,j,v]`, which is bilinear. Introduce continuous `W[i,j,v]` and enforce `0 <= W[i,j,v] <= Q_v*x[i,j,v]`, `W[i,j,v] <= L[i,v]` and `W[i,j,v] >= L[i,v] - Q_v*(1-x[i,j,v])`; then `gamma*W` is linear. These are the standard bounded-product linearization constraints. If cost is already fully embedded in `c_ijv`, omit this term to avoid double-counting.

### 7.9 M5 outputs and feedback

For each route: hub, vehicle, ordered stop IDs, ordered road edge IDs, departure/arrival, distance, duration, climb, carried load profile, fuel estimate, actual route cost and served/unserved quantities.

- M4 receives actual own-fleet route cost and any infeasibility / capacity shortfall; it updates the cost of own-fleet options and re-solves.
- M1 receives per-hub actual collection cost per kg. The M1 v2 calibration rule is:
\[
r_h=\frac{actual\ cost\ per\ kg}{estimated\ cost\ per\ kg}.
\]
If `|r_h−1|` exceeds the source's approximate 15% tolerance [A], multiply that hub's relevant M1 estimated collection costs by `r_h` and re-solve M1.

---

## 8. M6 — Pricing, demand response, served quantity and platform margin

**Source:** `Module6_Tarification.pdf`. **The M6 pricing formulation is retained as supplied by the project owner.** This reference does not redesign its pricing levels, six results, objective expressions, or linking constraints. The only implementation convention added here is that M6's period index `t` is interpreted as a weekly operating period, as requested for the downstream operating chain.

### 8.1 Common notation from the source

| Symbol | Meaning |
|---|---|
| `z ∈ Z` | Delivery zones; `Z_lab` are laboratory-contract zones; `h(z)` is the assigned hub from M1 |
| `p ∈ P`, `k(p)` | Products and product category |
| `t ∈ W` | Weekly operating periods |
| `o` | Delivery option: delay `δ(z,o)` and fee `f(z,o)` |
| `q` | Commission level, e.g. 5%, 8%, 12% |
| `r` | Discount level, e.g. 0%, 10%, 20%, 30% |
| `s=(o,q,r)` | Joint commercial combination |
| `π(p)` | Price fixed by the producer, TND/kg |
| `ω(p)` | Average order size in kg, used to convert per-order fees / costs to per-kg terms |
| `d(z,p,t,s)` | Demand forecast under commercial combination `s`, kg |
| `Cap(z,o,t)` | Delivery capacity compatible with option `o`, kg per week |
| `S(h,p,t)` | Stock availability at hub `h` for product `p` in week `t` |
| `Bpromo` | Promotion budget |
| `E(p,t)` | Stock close to expiry |
| `ψ(p)` | Expiry penalty coefficient |

### 8.2 Shared decision variables

\[
y(z,p,t,s)\in\{0,1\},\qquad v(z,p,t,s)\ge0.
\]
`y=1` if commercial combination `s` is selected for zone `z`, product `p` and week `t`; `v` is the served volume in kg under that combination.

Additional variables from the source:
\[
x(z,o)\in\{0,1\},\quad
w(k,q)\in\{0,1\},\quad
u(p,t,r)\in\{0,1\},\quad e(p,t)\ge0.
\]
`x` selects delivery fee/delay, `w` selects commission level by product category, `u` selects discount, and `e` is the near-expiry quantity not sold.

### 8.3 Result 1 — Optimal delivery fees and proposed delay

Decision variable and outputs:
\[
F(z)=\sum_o f(z,o)x(z,o),\qquad
\Delta(z)=\sum_o\delta(z,o)x(z,o).
\]
Objective component — maximize delivery margin:
\[
\max\quad
\sum_{z,p,t,s}\frac{f(z,o)-c_{log}(z)}{\omega(p)}v(z,p,t,s).
\]
Constraints:
\[
\tag{M6-1.1}\sum_o x(z,o)=1\qquad\forall z,
\]
\[
\tag{M6-1.2}f(z,o)x(z,o)\le F_{max}\qquad\forall z,o,
\]
\[
\tag{M6-1.3}F(z)-F(z')\le\Delta F\qquad\forall z,z',
\]
\[
\tag{M6-1.4}\sum_{q,r}y(z,p,t,(o,q,r))=x(z,o)\qquad\forall z,p,t,o,
\]
\[
\tag{M6-1.5}y(z,p,t,s)=0\quad\text{if }\delta(z,o)>\delta_{max}(p),
\]
\[
\tag{M6-1.6}\sum_{p,q,r}v(z,p,t,(o,q,r))\le Cap(z,o,t)x(z,o)\qquad\forall z,o,t.
\]

### 8.4 Result 2 — Optimal commission

Decision variable: `w(k,q)=1` if commission level `q` is selected for product category `k`.

Objective component — maximize commission receipts:
\[
\max\quad\sum_{z,p,t,s}q\,\pi(p)\,v(z,p,t,s).
\]
Constraints:
\[
\tag{M6-2.1}\sum_qw(k,q)=1\qquad\forall k,
\]
\[
\tag{M6-2.2}q\,w(k,q)\le q_{max}\qquad\forall k,q,
\]
\[
\tag{M6-2.3}\sum_{o,r}y(z,p,t,(o,q,r))=w(k(p),q)\qquad\forall z,p,t,q,
\]
\[
\tag{M6-2.4}\text{the delivery-capacity constraint (M6-1.6) also applies.}
\]
The source states that the final price (`producer price + delivery fee + commission − discount`) is already incorporated into the demand table `d(z,p,t,s)`.

### 8.5 Result 3 — Optimal discount

Decision variables: `u(p,t,r)=1` if discount level `r` is applied to product `p` in week `t`; `e(p,t)≥0` is the quantity near expiry that remains unsold.

Objective component — minimize promotion cost and expired quantity, written in the source as:
\[
\min\quad
-\sum_{z,p,t,s}r\,\pi(p)\,v(z,p,t,s)
-\sum_{p,t}\psi(p)e(p,t).
\]
Constraints:
\[
\tag{M6-3.1}\sum_ru(p,t,r)=1\qquad\forall p,t,
\]
\[
\tag{M6-3.2}\sum_{o,q}y(z,p,t,(o,q,r))=u(p,t,r)
\qquad\forall z\notin Z_{lab},p,t,r,
\]
\[
\tag{M6-3.3}y(z,p,t,(o,q,r))=0
\quad\text{if }z\in Z_{lab}\text{ and }r>0,
\]
\[
\tag{M6-3.4}\sum_{z,p,t,s}r\,\pi(p)\,v(z,p,t,s)\le B_{promo},
\]
\[
\tag{M6-3.5}\sum_zV(z,p,t)+e(p,t)\ge E(p,t)\qquad\forall p,t,
\]
\[
\tag{M6-3.6}r\,u(p,t,r)\le r_{max}(t)\qquad\forall p,t,r.
\]
The laboratory rule is no promotion on laboratory-contract zones. The discount calendar is represented by `r_max(t)`.

### 8.6 Result 4 — Expected demand

\[
D(z,p,t)=\sum_sd(z,p,t,s)y(z,p,t,s).
\]
There is no separate objective term for Result 4. `D(z,p,t)` is transmitted to M3 and M4.

### 8.7 Result 5 — Served volume

\[
V(z,p,t)=\sum_sv(z,p,t,s).
\]
Constraints:
\[
\tag{M6-5.1}v(z,p,t,s)\le d(z,p,t,s)y(z,p,t,s),
\]
\[
\tag{M6-5.2}\sum_{p,q,r}v(z,p,t,(o,q,r))\le Cap(z,o,t)x(z,o),
\]
\[
\tag{M6-5.3}\sum_{z:h(z)=h}V(z,p,t)\le S(h,p,t)\qquad\forall h,p,t,
\]
\[
\tag{M6-5.4}v(z,p,t,s)\ge0.
\]

### 8.8 Result 6 — Platform receipts, costs and margin

The source defines the following weekly accounting variables:
\[
RecFrais(t)=\sum_{z,p,s}\frac{f(z,o)}{\omega(p)}v(z,p,t,s),
\]
\[
RecCom(t)=\sum_{z,p,s}q\,\pi(p)\,v(z,p,t,s),
\]
\[
CoutPromo(t)=\sum_{z,p,s}r\,\pi(p)\,v(z,p,t,s),
\]
\[
CoutLog(t)=\sum_{z,p,s}\frac{c_{log}(z)}{\omega(p)}v(z,p,t,s),
\]
\[
Marge(t)=RecFrais(t)+RecCom(t)-CoutPromo(t)-CoutLog(t).
\]
Constraints:
\[
\tag{M6-6.1}RecFrais(t)+RecCom(t)\ge CoutLog(t)+CoutPromo(t)\qquad\forall t,
\]
\[
\tag{M6-6.2}\text{the promotion budget constraint (M6-3.4) applies.}
\]

**Global M6 objective — retained as written in the supplied source:**
\[
\max Z=
\sum_{z,p,t,s}\pi(p)v(z,p,t,s)
+\lambda\sum_tMarge(t)
-\sum_{p,t}\psi(p)e(p,t).
\]

The source specifies that Results 1–6 are solved together in one PLM; the linking constraints (1.4), (2.3) and (3.2) connect delivery option, commission and discount selections, while (5.1) links served volumes to demand. This reference deliberately preserves that pricing model and does not replace it with a different commercial objective.

### 8.9 M6 outputs and downstream use

- Selected delivery option, delivery fee and proposed delay by zone.
- Selected commission by product category.
- Selected discount by product and week.
- Expected demand `D(z,p,t)` and served volume `V(z,p,t)`.
- Promotion cost, delivery-fee receipts, commission receipts, logistics cost and `Marge(t)`.
- Near-expiry unsold quantity `e(p,t)`.

M6's expected demand feeds M3/M4. M3 supplies the stock-at-risk input `E(p,t)`. M4/M5 provide operational capacity / realized logistics data for the next weekly planning cycle. Pricing equations and levels above remain the source formulation.

---

## 9. Unified module hand-off contracts

All operational modules M2–M6 must share the same keys, product IDs, `week_id` values and quantity units. M1 retains its own `m1_period_id`; only its forecast / capacity outputs are mapped to weekly operating tables. Never join on display names.

### 9.1 Minimum common metadata

```json
{
  "run_id": "string",
  "model_version": "string",
  "data_version": "string-or-hash",
  "created_at": "ISO-8601 timestamp",
  "currency": "TND",
  "mass_unit": "kg",
  "operating_period_unit": "week",
  "m1_planning_period_unit": "month_or_week_as_configured",
  "week_id": "YYYY-Www",
  "m1_period_id": "optional-strategic-period-key",
  "scenario_id": "baseline-or-scenario-key"
}
```

### 9.2 Canonical exchange tables

| Table | Primary key | Required fields | Producer → consumer |
|---|---|---|---|
| `hubs.parquet` | `hub_id` | coordinates/road node, build option, open flag, inbound capacity, storage capacity, processing capacity | M1 → M2/M3/M4/M5/M6 |
| `producer_assignment.parquet` | `producer_id, scenario_id` | `block_id, hub_id, harvest_zone_id, post_eligible, assigned_channel` | M1 → M2/M3/M4 |
| `supply_forecast_m1.parquet` | `scenario_id, block_id, product_id, m1_period_id` | `supply_kg, natural_quota_kg, quality/grade if known` | M1 strategic output |
| `supply_forecast_weekly.parquet` | `scenario_id, block_id, product_id, week_id` | `weekly_supply_kg, weekly_quota_kg` | M1 mapping → M2/M3 |
| `demand_forecast_weekly.parquet` | `scenario_id, zone_id, product_id, week_id` | `demand_kg, contract_demand_kg, price_scenario_id` | M1 strategic forecast mapped to weekly operations / M6 → M4 |
| `group_order_allocations.parquet` | `order_id, producer_id, week_id` | `product_id, destination_zone_id, allocation_kg, deadline, hub_id` | M2 → M4 |
| `inventory_state_weekly.parquet` | `hub_id, product_id, week_id` | opening, received, reserved, available, dispatched, closing, near-expiry, expiry kg | M3 → M4/M6 |
| `commercial_options_weekly.parquet` | `zone_id, product_id, week_id` | selected fee, delay, commission, discount, expected demand kg | M6 → M4 |
| `weekly_flows.parquet` | `order_id, week_id, route_option_id` | selected flow kg, route legs, channel usage, estimated TND/kg, deadline | M4 → M5/reporting |
| `routing_tasks.parquet` | `task_id` | hub/depot, stop/road node, task type, quantity kg, service time, time window, vehicle restrictions | M4 → M5 |
| `vehicle_routes.parquet` | `run_id, route_id` | vehicle, ordered stops, ordered road edges, time, km, climb, load profile, actual cost | M5 → M4/M1/reporting |

### 9.3 Data integrity checks at every hand-off

- Reject missing `product_id`, `period_id`, `hub_id` or `scenario_id` where required.
- Check kg, TND/kg, TND/order, hours, km and m³ units explicitly.
- `sum(prob_s)=1`; all probabilities in `[0,1]`.
- `sum(sea[p,t])=1` and `sum(sd[k,t])=1`.
- Supply allocations cannot exceed declared offer, sustainable quota or the M1 forecast.
- The sum of M2 + M3 reservations cannot exceed a shared offer/quota pool.
- Stock cannot be negative; stock-sourced M4 flows cannot exceed M3 availability.
- M4 flows cannot exceed route/channel/hub capacities.
- M5 vehicle load stays in `[0,Q_v]`; every served stop is visited exactly once in the base indivisible-task model.
- Every M5 selected arc must exist in the correct scenario graph and be valid for its vehicle class.
- Recompute every objective from returned decision variables and compare against the solver objective within tolerance.

---

## 10. Inconsistencies found and normalized

| # | Conflict / issue in supplied files | Normalized resolution |
|---|---|---|
| 1 | M1 v1 PDF (6 Dec) and `Contexte et périmètre.pdf` contain earlier / alternative M1 framing; M1 v2 is explicitly final (10 Dec) and reconciles the second study | M1 v2.0 is authoritative. Older material is historical/context only. |
| 2 | The second study treats producer supply as demand and combines kg, km and TND with unclear weights | Keep M1's `supply` and `market demand` as separate variables; M1 objective costs are in TND. |
| 3 | M1 uses `2 ×` a producer-hub path for round-trip costs, but M5 uses a directed graph | Compute producer→hub and hub→producer paths separately. |
| 4 | M5 distance-optimal and time-optimal paths can differ | Store separate named path records and use each for its correct purpose; every executed route must have one physically consistent selected path. |
| 5 | M5 savings formula is symmetric, but the road graph is directed | Use directed distance savings `S_ij^dist = d_i0^dist + d_0j^dist - d_ij^dist`; use a directed cost-based variant only if all terms share one cost definition. |
| 6 | M5 removes links when `q_i+q_j>Q` and calls this a no-loss test | Remove this as a general rule. Enforce cumulative vehicle load in the VRP; use only proven route-type-specific reductions. |
| 7 | M5 describes Gurobi VRP but supplies no complete mathematical VRP | Add the explicitly normalized VRPTW formulation in Section 7; validate stop/task semantics with the team. |
| 8 | M5's bridge removal code returns components but does not build the rooted downstream groups described in prose | Contract bridge-connected components into a hub-rooted bridge tree; downstream sets are optional heuristics. |
| 9 | M2's equity variable is unindexed although the denominator uses a product offer; one producer may offer several products | Use `alpha_equity[p]` and product-specific eligible offers, or explicitly define a single weighted global equity denominator. |
| 10 | M2's weighted objective subtracts a dimensionless equity ratio from a monetary cost without defining the weight's units | `lambda_eq` must be TND per unit of equity; lexicographic optimization is clearer. |
| 11 | M2 and M3 may consume the same producer offer and harvest quota | Maintain one shared supply/quota ledger or explicitly separate producer-declared pools. Never let each module consume the full offer independently. |
| 12 | M2 source contains both M1-derived collection cost and producer price, but the price's role depends on whether the buyer fixes the price | Include purchase price only if it is genuinely a sourcing cost. Otherwise retain it as a revenue KPI. Use one M1/M4 cost proxy, not duplicate distance-cost formulations. |
| 13 | M4 is described as pure LP but route-selection language may imply one indivisible route per order | Base LP permits split flows. Add a binary and reclassify as MILP if one route per order is mandatory. |
| 14 | M4 lists weekly aggregate truck capacity while M5 computes actual tours | M4 may use a coarse capacity screen; M5 is authoritative for vehicle-level route capacity and time feasibility. Prevent double-counting. |
| 15 | M6 pricing equations and combined objective | Retain the M6 formulation exactly as supplied in `Module6_Tarification.pdf`, per project-owner instruction; implement Results 1–6 and their stated links without redesigning the pricing objective. |
| 16 | M6 `π(p)` product price conflicts with scenario probabilities and M2 penalties; `ω(p)` conflicts with M1 handling cost | Use `price_p`, `prob_s`, `unserved_penalty`, `kg_per_order_p` and `handling_cost_kg`. |
| 19 | M6 uses M4/M5 capacities and costs but also needs to generate demand for M4 | Use an iterative plan: M6 estimates demand using M1/M4 capacity estimates; M4/M5 realize the flow and return actual costs/volume for recalibration. |
| 20 | `R2` is referenced in M5 as the road-graph source but no R2 module definition was supplied | Road graph is a shared data/preprocessing contract until the R2 owner and schema are documented. |

---

## 11. Decisions still requiring the team

These are not mathematically resolvable from the files alone.

### M1 / shared data

- Study area and final candidate-site inventory.
- Product list (2–4 products in M1 v2) and which SKUs are fresh, dried or packed.
- Confirm M1 strategic planning period (12 months or 52 weeks) and the rule that maps its forecasts to the weekly operating calendar; do not force M1 and M2–M6 to share one time index.
- Planning year `y*`, scenario count and scenario probabilities.
- `Lmax`, `Tmax_fresh`, `Twalk_max`, `Knn`, `gmax`, flood buffer, budget, `Hmax`, `Vmin`, `dmin`.
- Whether new build is enabled; which retrofit buildings are verified usable.
- Sustainable yield by species/harvest zone and current legal-access shares from DGF/REF.
- Road-edge coverage and rural track correction plan; event log for closures.

### M2 / M3

- Is the grouped-order buyer price fixed or derived from the selected producer offers?
- Is fairness per product (`alpha_equity[p]`) or global? Does it apply to all M2-eligible producers or only those assigned positive quantity?
- Is the maximum producer share fixed at 40%? Is it a hard limit or a soft limit?
- Does M2 or M3 get first claim on a producer's declared offer? Or do producers declare separate M2 and M3 quantities?
- How is the sustainable quota shared between M2 and M3? Does it apply only to raw plants or also to finished products?
- Full M3 stock model: initial inventory, replenishment, lot expiry, FEFO, holding cost, safety stock, target service and capacity.

### M4 / M5

- May M4 split an order among several route options, or must it choose exactly one?
- Which channels are available in each region, and what are their current tariffs, lead times, capacities and item restrictions?
- Is M4's own-fleet capacity only a coarse weekly cap, or should it use a formal M5 feedback/cut loop?
- Number and class of available vehicles by hub, working shifts, rental rules and route types.
- Are collections and deliveries solved as separate tours (recommended base case), or are mixed pickup-and-delivery routes required?
- Are partial stop deliveries / collections permitted? If yes, define how M5 tasks can be split and how M4 volumes are reconciled.
- Exact service times, time windows and route failure penalties.
- Owner/version of the shared directed road graph and scenario closure files.

### M6

- Preserve the supplied M6 pricing levels, decision variables, Result 1–6 equations and global objective without redesign.
- Populate / validate average order size `ω(p)`, fee fairness threshold `ΔF`, maximum fee `Fmax`, commission cap `qmax`, discount calendar `rmax(t)`, promotion budget `Bpromo`, demand-response table `d(z,p,t,s)`, and expiry inputs `E(p,t)`, `ψ(p)`.
- Confirm the weekly data hand-off by which M6 pricing / demand outputs feed M3/M4 and M4/M5 realized service / cost data feed the next weekly run.

---

## 12. Coding architecture and implementation order

### 12.1 Suggested repository layout

```text
project_ro/
  data/
    raw/
    processed/
    scenarios/
    contracts/
  src/
    common/
      schemas.py
      units.py
      validation.py
      ids.py
      versioning.py
    preprocessing/
      grid.py
      supply_forecast.py
      demand_forecast.py
      road_graph.py
      road_scenarios.py
      transport_costs.py
    m1/
      parameters.py
      model.py
      solve.py
      report.py
    m2/
      eligibility.py
      model.py
      solve.py
      report.py
    m3/
      inventory.py       # pending full M3 specification
    m4/
      route_options.py
      model.py
      solve.py
      tasks.py
    m5/
      path_cache.py
      graph_filter.py
      vrptw_model.py
      route_report.py
    m6/
      demand_response.py
      model.py
      solve.py
      margin_report.py
  tests/
    test_units.py
    test_contracts.py
    test_m1_tiny.py
    test_m2_tiny.py
    test_m4_tiny.py
    test_m5_tiny.py
    test_m6_tiny.py
  runs/
    <run_id>/
      inputs_manifest.json
      solver_logs/
      solutions/
      kpis/
```

### 12.2 Recommended build order

1. **Freeze shared IDs, units and horizon mapping.** M1 is solved ahead for the strategic planning year; M2–M6 operate weekly. Define the M1-period-to-week mapping before implementation.
2. **Build road and GIS preprocessing.** Validate snap distances, directed edges, closures, road surface, separate distance-optimal / time-optimal paths and selected executable paths.
3. **Implement M1 parameter generation E1–E19.** Test each equation independently before the MILP.
4. **Implement M1 baselines** (p-median and capacitated maximal-covering) as cross-checks; then add M1 constraints in order: assignment/capacity, storage, scenarios, La Poste and site-cost options.
5. **Implement M2 LP** with a tiny manually checkable instance; validate offer conservation, quota conservation, fairness feasibility and unserved quantities.
6. **Freeze M3 specification** before coding inventory optimization. Until then only implement validated schemas and stock-conservation checks.
7. **Implement M6 exactly from `Module6_Tarification.pdf`.** Preserve its delivery-fee, commission, discount, demand, served-volume and global objective equations; use weekly `t` for the operating cycle.
8. **Implement M4 LP** over pre-generated complete route options. Check channel capacities and stock provenance. Confirm whether route splitting is allowed.
9. **Implement M5 path cache and graph filter**, compare filtered and unfiltered graphs, then implement VRPTW. Validate the load profile stop by stop.
10. **Close the feedback loop:** M5 actual costs → M4 route costs/capacity → M6 contribution margin; M5 collection cost/kg → M1 recalibration.
11. **Run out-of-sample scenarios and sensitivity sweeps.** Store inputs, solver logs, objective, bound, gap and all KPIs per run.

### 12.3 Minimum solver checks

- Gurobi: check `Status`, `SolCount`, `ObjVal`, `ObjBound`, `MIPGap`, runtime. If infeasible, run `computeIIS()` and inspect the IIS.
- LP models: check primal feasibility, dual values and objective recomputation; use shadow prices only for the capacity constraints represented in the LP.
- For every module, create a tiny case with a solution that can be calculated by hand.
- Recompute every objective independently from the returned decision variables.
- Validate that every returned route and stock movement can be replayed from raw task / inventory records.
- Never interpret an unserved quantity as zero merely because no route / eligible producer variable was created; explicit unserved variables or diagnostic flags must capture it.

---

## 13. Source-derived data caveats

The M1 v2 file labels evidence and parameters with `[V]`, `[K]`, `[A]` and `[T]`. Preserve this status in the data registry. Important examples:

- WorldPop female 15–64 population is a modelled proxy; validate its totals against INS and producer registries.
- No public fine-grained harvest history was identified in the source; synthetic data must be clearly marked and replaced by pilot / GDA / CRDA observations.
- Sustainable yields by species and zone are not yet available in the supplied reference; do not convert species area into supply without a validated yield.
- OSM rural tracks and road-surface tags can be incomplete; field GPS routes are required for calibration.
- DGF/REF legal access and yearly harvest rotation can bind supply more tightly than biomass.
- Transporter quotes, land/building quotes and domestic La Poste tariffs are collection tasks, not established constants.
- The source's fuel-price values and historic network figures are time-sensitive parameters; keep them as versioned inputs rather than hard-coded constants.

The M1 v2 document's parameter register and source appendix should remain attached to the M1 data package. This consolidated file is the common mathematical / interface reference, not a replacement for evidence provenance.

---

## 14. Final implementation rules

1. **One product ID means one logistical product form.** Split fresh and dried forms if shelf life, eligibility or transport mode differs.
2. **M2–M6 use the same operational `week_id`; M1 keeps its separate strategic planning-period ID.** Map M1 forecasts to the weekly operating chain explicitly.
3. **One physical quantity is consumed once.** Shared producer offers, harvest quotas, inventory and channel capacity need central ledgers.
4. **Every cost has a unit and an owner.** M1 costs are strategic estimates; M5 costs are route-realized costs; do not add both as independent realized expenses.
5. **Distance-optimal and time-optimal paths may differ.** Store both explicitly. Every actually selected / executed route path must carry its own consistent distance, time, climb, vehicle admissibility and cost attributes.
6. **Heuristics are not exact constraints.** M5 savings sparsification and bridge grouping must be tested against an unfiltered model.
7. **Every unserved amount is explicit.** Use `u_c`, `u_k`, `u_i` or `m_{kpt}` as appropriate and report it.
8. **Do not invent the missing M3 optimization.** Agree on the M3 objective and lot/expiry rules before claiming the complete six-module chain is finalized.
9. **Keep each source module objective intact unless the project owner approves a change.** In particular, M6 pricing is retained exactly as supplied; module objective values are not blindly summed across modules.
10. **Keep parameter provenance.** Every scalar must be tagged as verified, method-level, assumed or to-be-collected, with source and date.

**End of consolidated reference.**
