# Switching from the restricted Gurobi license to a full academic license

## What you have today
- `gurobipy` is installed and working, but with a **restricted / non-production**
  license: about **2,000 variables and 2,000 constraints**, non-commercial,
  expiring **2027-11-29**.
- The code enforces this in `src/projetro/common/gurobi_utils.py`:
  - `RESTRICTED_MAX_VARS = 2000`, `RESTRICTED_MAX_CONSTRS = 2000` (lines 21-22)
  - `guard_model_size(...)` raises `LicenseCapacityError` when a model exceeds them
  - the guard is ON by default: `PROJETRO_GUROBI_RESTRICTED` defaults to `"1"`
    (line 35), and is read on every call.
- `solve_and_report(model)` calls the guard before `optimize()` (line 68), so
  real-size M1-M6 models will stop with a clear message until the license changes.

## Steps to enable full-size models
1. **Get an academic named-user license** (free for academia/teaching/research):
   https://www.gurobi.com/academia/academic-program-and-licenses/
2. **Install the license key** on this machine (replace `<KEY>`):
   ```powershell
   grbgetkey <KEY>
   ```
   This writes `gurobi.lic` to the default location
   (`%USERPROFILE%\gurobi.lic`) unless you choose another path.
3. **Point Gurobi at the file** if it is not in the default location:
   ```powershell
   [Environment]::SetEnvironmentVariable('GRB_LICENSE_FILE','C:\path\to\gurobi.lic','User')
   ```
4. **Disable the restricted-size guard** for real runs. Session only:
   ```powershell
   $env:PROJETRO_GUROBI_RESTRICTED = "0"
   ```
   Persistent for your user account:
   ```powershell
   [Environment]::SetEnvironmentVariable('PROJETRO_GUROBI_RESTRICTED','0','User')
   ```
   You can also pass `guard_model_size(..., restricted=False)` explicitly, but the
   env var is the switch used everywhere.
5. **Verify** both the license and the guard:
   ```powershell
   gurobi_cl --license
   python -c "import gurobipy as gp; m=gp.Model(); print('gurobi', gp.gurobi.version(), 'vars', m.NumVars)"
   $env:PROJETRO_GUROBI_RESTRICTED
   ```

## Container / cloud (Web License Service)
If you run in Docker/cloud without a machine-bound file, use WLS instead and set:
```powershell
$env:GRB_WLSACCESSID   = "..."
$env:GRB_WLSSECRET     = "..."
$env:GRB_LICENSEID     = "..."
```

## What to change in the repo
- **Nothing in solver code** — the guard reads `PROJETRO_GUROBI_RESTRICTED` at call
  time. Setting it to `0` is sufficient.
- Optional hardening: raise `RESTRICTED_MAX_VARS`/`RESTRICTED_MAX_CONSTRS` in
  `gurobi_utils.py` if you want a larger *soft* cap for CI without the full license.
- Record the change in `data/registry/source_manifest.csv` / run `inputs_manifest`
  so each run states which license mode produced it.

## Important
- The restricted license is **non-production**; do not use it for decision runs.
- If a model is still rejected after step 4, confirm the env var is actually set in
  the same shell/process (`echo $env:PROJETRO_GUROBI_RESTRICTED`) and that `grbgetkey`
  succeeded for the current user.
