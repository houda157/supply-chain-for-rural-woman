# Team modules audit — Gurobi use + maths alignment, and the M2 comparison

Reference: `Projet_RO_Reference_Mathematique_Consolidee_v1.1.md` (the maths doc
all work is based on). “Maths §” below points to that file.

## Per-file audit (team files merged from `origin/adam-base` at `fe783c8`)

| File | Solver | Maths | Verdict |
|---|---|---|---|
| `src/projetro/m1/vault_io.py` | Gurobi via package `build_m1_model` (`vault_io.py:43,541`) — M1 MILP | §3 M1 | **Aligned.** Adapter only: reads vault CSVs → `M1Inputs` → package solver → vault outputs. |
| `src/projetro/m1/model.py` | Gurobi MILP (`build_m1_model:30`, C1–C13 `:69-140`) | §3 | Aligned (canonical). |
| `src/projetro/m2/model.py` | Gurobi **LP**, lexicographic or weighted (`model.py:209-269`) | §4 | Aligned (see comparison below). |
| `m2_affectation.py` (root) | Gurobi **LP**, weighted fairness (`obj=-lam`, `m2_affectation.py:331`) | §4 | Equations largely aligned; scope extended (see below). |
| `m3_stock_tampon.py` | Gurobi **MILP** (binary `y`, `m3_stock_tampon.py:369`) | §5 interface only (lines 703–733) | **Beyond the doc:** maths §5 is only a minimum interface and §11 leaves the full M3 model `[TEAM]`. Outputs (`transferts_M3`, `stock_hubs` by age) don’t literally match §5.3 names. |
| `m4_flux_canaux.py` | Gurobi **pure LP** (continuous `x[k,r]`, `m4_flux_canaux.py:374-399`) | §6 (lines 736–817) | Aligned: path candidates, M4‑1…M4‑5 intent, duals in `prix_ombre`, tasks `points_M4` → M5. |
| `src/m5/etape1_jours.py` | Gurobi **MILP** (binary day assignment, `:89-98`) | §7 step 1 | Aligned with normalized §7. |
| `src/m5/etape2_vrptw.py` | Gurobi **MILP** (binary arcs, integer times, `:54-68`) | §7 VRPTW (822+) | Aligned with normalized §7. |
| `src/m5/balayage.py`, `filtre_graphe.py` | no solver (heuristic/graph filter) | §7 preprocessing | OK as heuristics; `filtre_graphe` must respect §10 #6 (no `q_i+q_j>Q` link removal as a general rule — enforced in VRPTW load constraints instead). |
| `src/m5/simulateur.py`, `post_traitement.py`, `io_m5.py` | no solver (simulation/IO/KPI) | §7.9 outputs | IO/post-processing only. |
| `module6_tarification/src/m6_tarification.py` | Gurobi **MILP** (binary price levels, `:128,158`), margin maximization | §8, retained exactly per §10 #15 | Aligned by construction (maths forbids redesign). |
| `scripts/run_demo_cycle.py` | orchestrator, no solver of its own | §9 hand-offs (vault-flavoured) | Validates catalogue columns + cross-module conservation weekly; see bridge note. |

All solver modules use `gurobipy` directly (no other solver): M1/M3/M5/M6 = MILP,
M2/M4 = LP. Under the restricted academic license (~2,000 vars/constraints)
only the small demo instances solve; national M1 needs the full license.

## M2 comparison: package vs root vault (against maths §4, lines 590–701)

| Aspect | Canonical package `src/projetro/m2/` | Root `m2_affectation.py` | Maths §4 |
|---|---|---|---|
| Orders | grouped only (`group_orders.csv`) | grouped **+ individual** aggregated into (zone, product) units, split post-hoc | grouped only (§4.1) |
| Sources | producers only | producers **+ hub stock by age class** | producers only |
| Objective | lexicographic default; weighted optional (`model.py:209-269`) | weighted only: cost `− lambda_equite·alpha` (`:331`) | weighted formula (§4.3) with NORM preferring lexicographic (line 641) |
| Fairness | `alpha[p] ∈ [0,1]`, denominator = eligible offers (`inputs.py:136`) | `alpha[p] ≤ alpha_max` (demo 0.5), denominator = weekly offer (optional reachable cap, `:336-338`) | `alpha_equity[p] ∈ [0,1]`, eligible-offer denominator (M2‑5) |
| Share cap | `Σ_t g ≤ s_max·Q_c`, `s_max=0.40` (`inputs.py:94`) | per-week variable bound for grouped producer sources (`:299`); demo `s_max=0.6` | M2‑3 sum over `t`; example `0.40` |
| Quota | `Σ + Reserve^M3 ≤ Qnat` pre-debited (`model.py:75-87`) | `Σ ≤ quota` (fresh/dry only, `:319-327`); M3 debited **after** via `offre_restante/quota_restant` | M2‑4 shared ledger (line 665-672) |
| Eligibility | exact eligible set (`inputs.py:105`) | exact per-hub conditions **plus** hub pre-selection heuristic (`:214-242`: zone hub first, neighbours while offer < `rho·D`) | `E[i,c,t]` pre-filter only (line 607-611) |
| Cost | single source enforced (`alloc_cost` required, `model.py:40-45`) | estimated `collecte+manutention+livraison(+navette)`, stock minus expiry bonus (`:252-271`) | one cost source only (§4.1, §10 #12) |
| Params | `m2_params.json` (`s_max, lam_eq, mode…`) | `parametres.csv` (`s_max, lambda_equite_dt, alpha_max…`) | units must be stated (§9.3) |
| Outputs | `allocations.csv`, `to_m4.csv` (§4.5) | `affectations_M2/offre_restante/quota_restant/non_servis_M2/kpi_M2.csv` | §4.5: allocations to M4 + unserved/fairness/revenue KPIs |

### Fixes applied via the bridge (`src/projetro/common/bridge.py`)

1. **Caps aligned to maths:** canonical→vault conversion sets `alpha_max=1.0`
   (maths domain, §4 line 689) and `s_max` from canonical params (default
   `0.40`), not the demo-cycle’s `0.6/0.5` stand-ins.
2. **Objective honesty:** lexicographic canonical params convert to
   `lambda_equite_dt=0` **with a warning** — there is no exact single-solve
   vault equivalent; weighted converts `lam_eq` 1:1 (TND per fairness unit).
3. **No guessing:** week mapping is explicit (`WeekMap`); vault grouped orders
   require explicit `client_id`/delay per order; stock-sourced vault
   allocations are skipped with a warning on the way back (canonical §4
   sources are producers only).
4. **Shared ledger kept on one side per run:** canonical M2 pre-debits the M3
   reserve; vault M2→M3 debits sequentially via `offre_restante/quota_restant`.
   Never mix the two in one run — that is the double-claim maths §10 #11 warns about.

### Remaining team decisions (maths §11, lines 1306–1313)

- One fairness mode (lexicographic vs weighted) and one `s_max` (hard/soft).
- M2 vs M3 first-claim rule on offers/quota; full M3 model (the root MILP is a
  proposal, not yet the §5 contract).
- Whether individual orders and hub-stock sales belong in M2 at all, or in
  M4/M6 as the maths layering implies.

## Canonical ↔ vault bridge

`src/projetro/common/bridge.py` (+ `tests/test_bridge.py`):

- `WeekMap`: strict ISO `YYYY-Www` ↔ integer `semaine` (explicit dict only).
- `canonical_params_to_vault_rows` / `vault_params_to_canonical`: param mapping
  above, with warnings for mode/cap divergences.
- `canonical_offers_to_vault`, `canonical_orders_to_vault`:
  `declared_offers/group_orders` → `offres/commandes_groupees` (pool-filtered).
- `canonical_allocations_to_vault`, `vault_affectations_to_canonical`:
  allocation rows both ways (stock rows flagged, not relabelled).

The vault demo cycle (`scripts/run_demo_cycle.py`) remains the working
end-to-end M1→M6 proof on vault data; the canonical pipeline
(`scripts/run_phase1.py --from-data`) remains the maths-§9 path. The bridge is
the only sanctioned translation between them.

## Final unified demo (`scripts/run_final_demo.py`)

Approved decisions D1–D5 applied: vault files are the operational contract,
canonical names are the reporting layer; the **package M2 is the sole
allocator** in the final demo (lexicographic, `s_max=0.40`, `alpha<=1`),
bridged weekly into vault files (`affectations_M2`, `offre_restante`,
`quota_restant`, `non_servis_M2`, `kpi_M2`); root weighted M2 is legacy.
Package M2 now exempts individual orders from the M2‑3 share cap
(`apply_share_cap`, grouped only per maths §4). One M4↔M5 feedback pass per
week (`couts_corriges` from M5 real costs, `interdits_flotte` from unserved
lines), then stock correction 4c, then M6. Verified: `--weeks 4 --scale 4`
passes with no contract problem; 118 tests green. Physical module moves into
`src/projetro/m3-m6` were **not** done — locations kept, imports unified
through the runner/bridge instead (lower risk, same behaviour).

**Update (feedback-loop unification):** the final demo now uses the shared
`rcyc.r3_loop` from `run_demo_cycle.py` (multi-pass: fleet bans accumulate
from M5-unserved lines, corrected costs from M5 reals, cheapest pass kept;
`--feedback-passes N` maps to `iterations_max_boucle=N+1`), followed by our
stock correction 4c (absent from their loop). The earlier bespoke one-pass
`build_feedback` was deleted — one implementation only.
`config/parameters.json` vault values were corrected to the r1 rich-demo
parametres (27 keys changed: e.g. `s_max` 0.4→0.6, `alpha_max` 1.0→0.5,
`horizon_M3_semaines` 4→2, penalty 10→15); `canonical_m2` keeps the approved
structural decisions (`s_max=0.40`, `alpha_max=1.0`, lexicographic) and
overrides the mirrored keys when `parametres.csv` is generated.

**Superseded (team decision):** canonical_m2 now mirrors theirs for now —
weighted mode, `s_max=0.6`, `alpha_max=0.5`, `lam_eq=0.5`, penalty 15. The
package model now honours `alpha_max` (previously hardcoded `ub=1.0`); package
code DEFAULTS keep the maths values (0.40/lexicographic) for the real path.
