# M2 end to end — grouped-order allocation

M2 is a **pure LP** (maths §4): allocate declared producer offers to grouped
buyer orders, week by week, under grade/deadline eligibility, shared offer caps,
a per-order producer share cap, the M1 sustainable quota (shared ledger with M3),
and a max-min fairness rate per product.

## Formulation implemented

- Variables: `g[i,c,t] ≥ 0` (kg), `u[c] ≥ 0` (unserved), `alpha[p] ∈ [0,1]`.
- **M2-1** order balance: `Σ g + u_c = Q_c`.
- **M2-2** shared offer cap: `Σ_{c:p(c)=p} g ≤ O^M2[i,p,t]`.
- **M2-3** max producer share: `Σ_t g ≤ s_max · Q_c` (default `s_max=0.40`;
  `<3` eligible producers ⇒ unserved is expected, not a bug).
- **M2-4** sustainable quota: `Σ_{i:z(i)=z} Σ_{c:p(c)=p} g + Reserve^M3 ≤ Q^nat`.
- **M2-5** max-min fairness: `Σ g ≥ alpha[p] · O_eligible[i,p]` per producer.
- **M2-6** eligibility: variables are created only for eligible triples
  (grade, positive offer in season, before deadline within lead time, and the
  producer's M1 hub is open).

Objective: `Σ (c_alloc + chi_buy·P) g + Σ pen_c u_c`.

**Default method is lexicographic** (transparent, no fake TND-per-fairness unit):
stage 1 minimises cost; stage 2 maximises `Σ alpha[p]` inside the cost-optimal
face (`cost ≤ cost*·(1+1e-6)`). The weighted variant (`lam_eq`) is available with
`--mode weighted`.

Eligibility filter (`eligible_allocations`) and fairness denominators
(`fairness_offers`) live in `src/projetro/m2/inputs.py`.

## Inputs

Contracts (`data/contracts/`, real — not `examples/`):
`producer_registry.csv`, `declared_offers.csv`, `group_orders.csv`, optional
`m3_reservations.csv`.

M1 outputs from the chosen run dir: `hubs_open.csv`, `producer_attachment.csv`
(or `block_assignment.csv`), `supply_forecast.csv` (baseline scenario → `Q_nat`),
`transport_estimates.csv` (collection leg → `c_alloc`).

Derived: `data/processed/m1/block_context.csv` or `block_zone.csv` for
`block → zone`.

Params: `data/processed/m2/m2_params.json` with
`s_max`, `max_lead_weeks`, `chi_buy`, `grade_rank`,
`unserved_penalty_tnd_per_kg`, `mode`, `lam_eq`, `cost_tol_rel`; optional
`scenario_id` and `week_to_period` (`{M2 week_id: M1 m1_period_id}`).

> **Two time axes.** M2 uses ISO weeks (`YYYY-Www`). If the M1 run used a
> different `m1_period_id` vocabulary, provide `week_to_period`; otherwise the
> loader blocks (it never silently maps to zero quota).

Cost rule: `c_alloc` comes from **one** source — the M1 collection cost
`tau_col` (block→hub) or a registry `alloc_cost_tnd_per_kg`. It never adds
`kappa·distance` on top.

## Outputs (maths §4.5)

`scratch/m2/` (default `data/outputs/m2/`):

| file | content |
|---|---|
| `allocations.csv` | producer, order, product, week, kg, collection/procurement cost, revenue |
| `order_summary.csv` | served/unserved kg and penalty per order |
| `fairness_rates.csv` | `alpha_eq` per product |
| `producer_revenue.csv` | producer revenue KPI |
| `to_m4.csv` | producer, order, destination zone, product, kg, week, deadline |
| `m2_report.json` | status, method, cost, stage objectives, math check, warnings |

The reported objective is recomputed from the output rows and must match Gurobi
(LP tolerance 1e-5).

## Run

```powershell
# demo (no data, restricted license OK)
python scripts\run_m2.py --demo --run-dir data\outputs\m2_demo

# audit real readiness (exit 2 with the blocker list)
python scripts\m2_readiness.py --m1-run-dir data\outputs\m1

# real run
python scripts\run_m2.py --from-data --m1-run-dir data\outputs\m1 --run-dir data\outputs\m2

# weighted fairness variant
python scripts\run_m2.py --from-data --mode weighted
```

Demo result: OPTIMAL, cost **240 TND**, both orders fully served (150 + 100 kg),
`alpha(FIG)=0.45`, `alpha(OLIVE)=0.40`.

## Blockers (never silently used)

Missing contract/column, missing M1 output, missing param key, missing
`alloc_cost` for an eligible offer, unknown grade, negative offer, or an M3
reserve larger than the quota → listed blocker / raised error. Empty cells are
never read as zero.

## M2/M3 shared pool

`declared_offers.pool` selects the pool. Only `M2`/`shared` offers enter M2.
`m3_reservations.csv` debits `O^M2` and feeds `Reserve^M3` in M2-4, so one kg is
never claimed twice.

## Bridge to the vault stack + team-module audit

A second, vault-flavoured M2 (`m2_affectation.py`, weekly integer `semaine`,
`parametres.csv`, weighted fairness) drives the M1→M6 demo cycle. The two
stacks are bridged explicitly — no guessed weeks, clients or delays — by
`src/projetro/common/bridge.py` (`WeekMap`, param mapping with
`s_max=0.40`/`alpha_max=1.0` canonical defaults, offers/orders/allocations
converters; hub-stock rows are flagged, never relabelled as producer offers).
Never mix the canonical pre-debit ledger with the vault sequential ledger in
one run. Full per-file Gurobi/maths audit and the M2 side-by-side:
`docs/TEAM_MODULES_AUDIT.md`.
