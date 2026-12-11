# Scenarios

Run any of them from the repo root and watch M1 → M6 solve in the terminal
(`pip install gurobipy pandas rich`; ~15 s each):

| Script | Story | What to look at |
|---|---|---|
| `python scenarios/01_baseline.py` | normal operations, 3 weeks | M1 hub choice, M2 sources, M4 modes, M5 tours, M6 prices |
| `python scenarios/02_one_hub_only.py` | budget for 2 hubs instead of 3 | longer collection/delivery, more channel use |
| `python scenarios/03_postal_squeeze.py` | very cheap post, 40 kg/week | M4 saturates POSTE; **shadow price** of postal capacity |
| `python scenarios/04_hub_processing_bottleneck.py` | hubs process 60 % of nominal | only M4 checks processing: shadow price + unserved |
| `python scenarios/05_fleet_breakdown.py` | busiest hub has no vehicle in week 1 | unserved in week 1, recovery in week 2 |
| `python scenarios/06_demand_surge.py` | demand × 1.8 in weeks 2–3 | M2 shortfall, M6 price reaction |
| `python scenarios/07_dry_year.py` | supply + quotas × 0.6 in weeks 2–3 | M2 shortfall, fairness under scarcity, M3 deposits shrink |
| `python scenarios/08_fairness_weight.py` | strong equity weight, `s_max=0.4` | cost vs fairness trade-off against scenario 01 |
| `python scenarios/09_sousse.py` | Sahel coast (Sousse/Kairouan/Zaghouan) | coastal hubs, Tunis far market |
| `python scenarios/10_sfax.py` | south-east transplant (Sfax/Gabès/Gafsa) | long southern hauls, shuttle/channel choices |

Each panel shows `IN` files, `OUT` files and what the optimiser decided. Between M3 and M6 you also
see the **M4 ↔ M5 loop**: M5 reports stops it cannot serve, the loop forbids the own fleet there,
corrects costs and reruns M4 → M5, and keeps the cheapest pass.

## The data

`data_gen.py` builds a seeded, realistic demo set in the exact vault CSV format: 17 producers in four
harvest zones of north-west Tunisia (some on 4x4-only tracks), 5 candidate hubs (Jendouba, Le Kef, Beja,
Ain Draham, Tunis side), 16 clients in 4 zones (Tunis is far away), 5 products (fresh thyme, dried
rosemary / oregano, honey, olive oil), 6 weeks of seasonal and Ramadan-like demand, grouped contracts,
supply that is sometimes short, and a post / carrier / louage channel mix.
It is **demo data**: plausible, not official statistics.

R2 (weekly costs, order simulation) and R3 (M4 ↔ M5 loop) are not in the repo yet, so
`scripts/run_demo_cycle.py` plays their minimal role. M3 uses a 2-week horizon so that every model
stays under the 2000-variable limit of the pip Gurobi licence.
`python scripts/run_demo_cycle.py --data-dir /tmp/x` runs the same chain without the pretty output.
