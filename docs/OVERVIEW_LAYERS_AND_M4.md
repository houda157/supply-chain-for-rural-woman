# Project overview: layers, and M4 in depth

Source of truth for the specification: the vault notes *Architecture et cycle*, *Catalogue des fichiers*, *Conventions* and *M4 - Flux et canaux*. This document explains the layers and documents the M4 implementation (`m4_flux_canaux.py`, tests in `test_m4.py`).

## 1. The layers

A rural-women marketplace (oils, honey, fresh/dried aromatic plants). Producers declare supply, customers order, the platform decides where each kg comes from, how it moves, and at what price. Everything is CSV-in / CSV-out in `data/` (the *data contract*), every optimisation model is Python + Gurobi, and each module exposes `run_Mx(semaine, data_dir)`.

| Layer | Question | Class | Runs | Code in repo |
|---|---|---|---|---|
| **R2** data/road layer | Weekly estimated costs, simulated orders, distance matrices | – | weekly, before M2 | (not yet merged) |
| **M1** hub location | Which hubs to open; which hub serves each producer and customer zone | MILP, scenarios | once | `src/projetro/m1` |
| **M2** order allocation | Which producer or hub stock supplies each ordered kg | LP | weekly | `m2_affectation.py` |
| **M3** buffer stock | What to deposit at hubs now to sell later; stock to keep | MILP, rolling horizon | weekly | `m3_stock_tampon.py` |
| **M4** flows and channels | Which path and transport mode carries each flow | LP (path multiflow) | weekly | `m4_flux_canaux.py` |
| **M5** routing | Which vehicle, which day, in which order, at what time | MIP / VRPTW | weekly | `src/m5` |
| **M6** pricing | Delivery fee, commission, discounts for next week | MIP + MILP | weekly | `module6_tarification` |
| **R3** integration | M4 ↔ M5 feedback loop, stock correction, KPIs, report | – | weekly | (not yet merged) |
| **R1** interface | Dashboard, import/scenarios | – | – | `dashboard/` |

Weekly cycle: `R2 → M2 → M3 → M4 → M5 → (R3 loop back to M4) → M6 → week t+1`.
Two coupling styles are used: *outputs → inputs* (M2/M3 → M4 → M5 → M6) and a *shared base* (M2 writes remaining supply/quota, M3 reads them and writes next week's stock, which M2 then reads, so a kg is never counted twice).

Key organisational rules that shape M4 (from *Conventions* §4): everything goes through a hub; each producer and each customer zone has exactly one hub; our trucks only work for their own hub (cross-hub delivery = shuttle or external channel); fresh plants are never stored and never sent by a channel with `frais_autorise = 0`; hub **processing capacity is checked only in M4**, storage only in M3; no hard-coded numbers (everything from CSV / `parametres.csv`).

## 2. M4 in depth

### 2.1 Role
After M2 (sales) and M3 (deposits) have fixed *what* moves and from *which source*, M4 decides *how*. It changes neither quantities nor sources. It does not choose exact days or stop order (M5). Output: the stops entrusted to the own fleet (with day windows) for M5, the external-channel shipments (for M6), what could not be moved, and shadow prices.

### 2.2 Flows and paths

A **flow** `k` (quantity `Q_k`) is one input row:

| Flow | Origin → destination | First leg |
|---|---|---|
| Sale from producer *i* (M2) | producer → customer | pickup *i → h_i* by hub's fleet |
| Sale from stock (M2) | hub → customer | none |
| Deposit (M3) | producer → hub | pickup; flow ends at the hub |

`h_s` is the source hub, `h_z` the hub of the customer's zone. A **path** `r ∈ R(k)` has ≤ 3 legs (pickup included):

| Case | Paths after the source hub |
|---|---|
| `h_s = h_z` | (1) fleet delivery; (2) external channel to the customer |
| `h_s ≠ h_z` | (3) fleet shuttle + fleet delivery; (4) *louage* (`entre_hubs=1`) + fleet delivery; (5) external channel `h_s →` customer; (6) fleet shuttle + external channel `h_z →` customer |
| Deposit | single path: the pickup |

*Why enumerate paths instead of arc flows?* Capacities, delays, forbidden legs and day windows are properties of a whole path; with at most 3 legs the path set is tiny, so the model stays a small LP and every constraint stays linear and easy to audit.

### 2.3 Cost of a path `c_{k,r}` (DT/kg)

Sum of its legs, with `μ = cout_manutention_hub_dt_kg`:

- pickup: `c_col(i) + μ` (hub handling); a stock flow does not pay it (already at the hub);
- `+ μ` at `h_z` after a shuttle or louage;
- shuttle `c_nav(h_s,h_z)`; fleet delivery `c_liv(h_z, zone)`;
- external channel `e` over distance `d` (road km, `camionnette` row of `matrices.csv`): `fixe_e · n_e / Q_k + dt_kg_km_e · d`, `n_e = ⌈Q_k / poids_max_e⌉` (1 if no limit).

R3's `couts_corriges.csv` replaces the pickup cost of a producer or the delivery cost of a (hub, zone) when present.
*Why:* the fixed cost per shipment is spread per kg so the LP stays linear; this is exact if a flow is not split over several paths (documented limit). Costs are *read*, never recomputed (single source of cost, Convention 8), and corrected costs close the M4 ↔ M5 loop.

### 2.4 Delay of a path and admissibility (preprocessing)

`δ = [collected]·delai_hub + Σ delai_jours(shuttles, channels) + [shuttle or louage]·delai_hub`, fleet delivery = 0.
A path is **removed** from `R(k)` if:

1. `δ > delai_max_jours` of the order (reason `delai`);
2. a channel has `frais_autorise = 0` and the product is fresh;
3. R3 forbade it: `(commande_id, produit_id)` is in `interdits_flotte.csv` (type `livraison`/`navette`) and the path uses the own fleet after the source hub;
4. no route for the own fleet (`accessible = 0` for both vehicle types, or 4x4-only access and the hub has no available 4x4; a missing matrix row counts as no route). Channels always use the `camionnette` row;
5. no valid day-window split exists (§2.7).

*Why filter beforehand instead of adding constraints:* it keeps the LP free of binaries and gives an exact reason (`delai`, `aucun_chemin`) when nothing is left. A pickup with a forbidden `collecte` row drops only that flow (`collecte_impossible`); other flows of the same order are untouched.

### 2.5 Model

Variables: `x_{k,r} ≥ 0` kg of flow `k` on path `r`; `u_k ≥ 0` kg not transported.

$$\min \sum_k \sum_{r\in R(k)} c_{k,r}\,x_{k,r} + \pi \sum_k u_k,\qquad \pi = \texttt{penalite\_non\_servi\_dt\_kg}$$

| Constraint | Formula | Why |
|---|---|---|
| Flow completeness | `Σ_r x_{k,r} + u_k = Q_k` ∀k | conservation: every kg is carried or declared lost; `u_k` makes the LP always feasible, so a capacity shortage shows up as a priced, reported loss instead of an infeasible model |
| Channel capacity | `Σ_k Σ_{r∋e} x_{k,r} ≤ K_e` ∀e | weekly capacity of POSTE / TRANSP / LOUAGE (counts both customer and inter-hub use) |
| Fleet capacity | `Σ_{r uses fleet of h} n_{r,h}·x_{k,r} ≤ K^fl_h`, `K^fl_h = jours_ouvres · Σ capacite_kg` of available non-rental vehicles | a vehicle makes at most one tour a day; `n_{r,h}` = number of the path's legs run by hub *h*'s fleet (pickup + delivery by the same hub = 2, they are two different tours). Rental vehicles are excluded: a costly emergency only M5 may use |
| Processing capacity | `Σ kg collected at h + Σ kg arriving at h by shuttle/louage ≤ K^tr_h` | hub sorting/QC/packing limit, checked only here (Convention 10). Stock flows already at the hub add nothing |

It is a pure **LP** (continuous variables, linear constraints): fast, no gap, and it yields duals.

### 2.6 Shadow prices
Dual of each capacity constraint, written to `prix_ombre.csv` as `valeur_dt_kg = −Pi` (Gurobi minimises, so a `≤` constraint has `Pi ≤ 0`): the DT saved by one more kg of channel / fleet / processing capacity. Dual simplex is forced (`Method=1`) to get a clean final basis. Where the LP is degenerate the dual is one valid value among several. The test `test_cheapest_path_then_capacity_switch_and_shadow_price` checks that +1 kg of POSTE capacity lowers the cost by exactly the shadow price (1.52 − 1.31 = 0.21).

### 2.7 Day windows for M5 (post-processing)
For a sale, `j0 = jour_commande`, `j_lim = j0 + delai_max_jours`. Each path element `n` has earliest day `e_n = j0 + Σ delays before n` and latest day `l_n = j_lim − (delay_n + Σ delays after n)`. The path margin is `S = l_1 − e_1 = j_lim − j0 − δ` (identical for all elements). With `m` fleet legs, cut points `0 = s_0 ≤ … ≤ s_m = S` split the margin and fleet leg `q` gets `[e_n + s_{q−1}, e_n + s_q]`. First try `s_q = ⌊qS/m⌋`; if some leg's window holds no `jours_disponibles` day of its point, enumerate all other cuts (S ≤ 6, ≤ 3 legs → at most a few dozen) and keep the first valid; if none, the path is removed (`delai`). A deposit gets `[1, jours_ouvres]`. Bounds are clamped to `[1, jours_ouvres]`. An empty `jours_disponibles` means no restriction.
*Why:* windows of successive legs are disjoint and separated by the inter-leg delay, so M5 needs **no precedence constraints** (pickup → shuttle → delivery is guaranteed). The price is a little lost freedom for M5, documented as a limit.
This is done *before* the LP so the LP only sees paths that can actually be scheduled.

### 2.8 Stops, grouping, outputs
Every fleet leg becomes a stop: pickup (`point`=producer, `hub`=*h_i*), delivery (`point`=customer, `hub`=*h_z*), shuttle (`point`=arrival hub, `hub`=departure hub). Greedy grouping per `(point, type, hub, product)`: sort by `jour_max` then `jour_min`, extend the current group while the window intersection stays non-empty, else open a new group. Each group is a `points_M4.csv` line (window = intersection, quantity = sum, `ligne_id = L0001…`), detailed in `troncons_M4.csv` (sum per line equals the line quantity). Channel legs go to `canaux_externes.csv` with their DT cost; unserved kg to `non_servis_M4.csv` (`capacite`, `delai`, `aucun_chemin`, `collecte_impossible`); `kpi_M4.csv` holds total estimated cost (excluding the penalty, which R3 adds), kg per mode, utilisation of fleet/processing/channels, unserved kg. `kg_par_mode` counts kg per leg: `flotte` = pickup + delivery legs, `navette` = shuttle legs, channel ids = kg shipped.
Weekly files follow the cumulative rule: week-`t` rows are deleted then rewritten, so reruns (R3 loop) never duplicate.

### 2.9 Assumptions and limits
- Weekly, kg-based: fleet capacity is a bound (kg/day × days); hours and stop order are verified by M5, and the M4 ↔ M5 loop corrects gaps.
- Fleet costs are per-kg estimates replaced by M5's real costs in the loop.
- Fixed channel cost spread per kg: exact only if the flow is not split between paths.
- Window sharing slightly reduces M5's freedom.
- The pip Gurobi licence is limited to 2000 variables/constraints; real data needs an academic licence.
- Input checks: missing parameters, products, commands, collection or delivery costs raise a clear error (no invented data). A missing shuttle pair means no shuttle path.

### 2.10 Tests (`test_m4.py`, `python -m pytest test_m4.py`)
Conservation, capacities (channel, fleet counted twice for pickup+delivery, processing), window ordering and deadline, hand-checked choice and capacity switch, shadow price, fresh plants never by POSTE, R3 loop (forbidden delivery → channel or unserved), `collecte_impossible`, `delai`, greedy grouping and idempotent rewrite, corrected costs.
