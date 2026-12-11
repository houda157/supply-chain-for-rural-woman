# Synthetic demo data — replaceable by real data

This folder holds the **synthetic** vault-format input data for the final
integrated demo (`scripts/run_final_demo.py`). It was generated from the
hand-written test fixture (`tests/test_m1_vault.py` + `run_demo_cycle.build_fixed`),
extended to 4 weeks, with `parametres.csv` values taken from
`config/parameters.json` (the single explained parameter file).

**It is not real Tunisian data.** Producer offers, quotas, demand, sites,
fleet, channels and prices are invented demo numbers (tagged `[A]` in
`config/parameters.json`).

## Swapping in real data

Replace the CSVs in this folder with real vault-format files (same filenames
and columns as in `docs/vault/00 - Récapitulatif/Catalogue des fichiers.md`),
then run:

```powershell
python scripts\run_final_demo.py --data-dir data\demo_final `
    --input-dir data\synthetic_tunisia_2026 --weeks 4 --scale 1
```

Use `--scale 1` for real data (scaling exists only to enlarge the synthetic
demo). Required inputs: `points, produits, grades, offres, quotas,
demande_base, commandes_groupees, sites_hubs, flotte, matrices,
matrices_scenarios_M1, scenarios_*, parametres, canaux, niveaux_prix,
reponse_frais, reponse_remise, calendrier`.

Real values must also replace the `[A]` values in `config/parameters.json`
(see its `missing_for_real_use` list). Generation of this folder (refresh):
`python scripts/run_final_demo.py` without `--input-dir` rebuilds an
equivalent fixture in its `--data-dir` from scratch.
