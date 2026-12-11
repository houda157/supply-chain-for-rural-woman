#Requires -Version 5.1
<#
.SYNOPSIS
  One-command data download + coherence check for the Projet RO repo.

.DESCRIPTION
  1. git pull the current branch from origin.
  2. Verify all tracked data is present (synthetic demo inputs, processed
     grid/M1 tables, WorldPop raster, config/parameters.json).
  3. Report heavy regenerable layers that are NOT in git (osm_public_layers.gpkg,
     road-graph tiles): with -DownloadHeavy, download the OSM Tunisia PBF and
     rebuild the OSM public layers. Tile/slope regeneration commands are printed.
  4. Fast checks: parameters/bridge/M2 tests; with -FullDemo also the unified
     final demo (2 weeks) in a temp folder.

.EXAMPLE
  powershell -File scripts\setup_and_check.ps1
.EXAMPLE
  powershell -File scripts\setup_and_check.ps1 -DownloadHeavy -FullDemo
#>
param(
    [switch]$DownloadHeavy,
    [switch]$InstallDeps,
    [switch]$FullDemo,
    [int]$Weeks = 2,
    [string]$Branch = "test-v0-satrting-from-md-file"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$script:failures = 0

function Ok($msg)   { Write-Host "PASS  $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "WARN  $msg" -ForegroundColor Yellow }
function Fail($msg) { Write-Host "FAIL  $msg" -ForegroundColor Red; $script:failures++ }
function Check($label, [scriptblock]$body) {
    try { & $body; Ok $label } catch { Fail "$label : $_" }
}
function CheckCmd($label, [string[]]$cmd) {
    & $cmd[0] @($cmd[1..($cmd.Count-1)])
    if ($LASTEXITCODE -ne 0) { throw "exit code $LASTEXITCODE" }
    Ok $label
}

Write-Host "== 1. Pull latest ==" -ForegroundColor Cyan
Check "git pull origin $Branch" { git pull origin $Branch; if ($LASTEXITCODE -ne 0) { throw "git pull failed" } }

Write-Host "`n== 2. Tracked data present ==" -ForegroundColor Cyan
$required = @(
    "config\parameters.json",
    "data\processed\grid\adaptive_grid.csv",
    "data\processed\m1\block_context.csv",
    "data\processed\m1\zone_population.csv",
    "data\processed\worldpop_female_15_64_100m.tif"
)
foreach ($p in $required) {
    if (Test-Path -LiteralPath $p) { Ok $p } else { Fail "missing $p" }
}
$synth = @(Get-ChildItem -LiteralPath "data\synthetic_tunisia_2026" -Filter *.csv -ErrorAction SilentlyContinue)
if ($synth.Count -ge 20) { Ok "synthetic inputs ($($synth.Count) csv)" }
else { Fail "synthetic inputs incomplete ($($synth.Count) csv, expected >= 20); re-pull the branch" }

Write-Host "`n== 3. Heavy layers (not in git; regenerable) ==" -ForegroundColor Cyan
$gpkg = "data\processed\osm\osm_public_layers.gpkg"
$dataRoot = $env:PROJETRO_DATA_ROOT
if (-not $dataRoot) {
    $dataRoot = "C:\Users\HP\orange final\Smart-Capex-Web-AI\data\SmartCapex_COMPLETE_DATA_PACK\03_Matrices_et_Donnees_Spatiales"
}
$pbf = Join-Path $dataRoot "tunisia-260925.osm.pbf"
if (-not (Test-Path -LiteralPath $pbf)) {
    Warn "OSM PBF not found at $pbf"
    if ($DownloadHeavy) {
        New-Item -ItemType Directory -Force -Path $dataRoot | Out-Null
        Write-Host "Downloading Tunisia OSM PBF (~84 MB) ..."
        Invoke-WebRequest -Uri "https://download.geofabrik.de/africa/tunisia-latest.osm.pbf" -OutFile $pbf
        Ok "PBF downloaded"
    } else {
        Write-Host "  download it with: powershell -File scripts\setup_and_check.ps1 -DownloadHeavy"
        Write-Host "  or manually from https://download.geofabrik.de/africa/tunisia-latest.osm.pbf"
    }
} else { Ok "OSM PBF present" }
if (Test-Path -LiteralPath $gpkg) {
    Ok "$gpkg present"
} elseif ($DownloadHeavy -and (Test-Path -LiteralPath $pbf)) {
    Check "rebuild OSM public layers" { python scripts\build_block_context_osm.py --force
        if ($LASTEXITCODE -ne 0) { throw "build_block_context_osm failed" } }
} else {
    Warn "$gpkg missing; rebuild after PBF download: python scripts\build_block_context_osm.py --force"
}
$tiles = @(Get-ChildItem -LiteralPath "data\processed\tiles" -Filter *.graphml -ErrorAction SilentlyContinue)
if ($tiles.Count -gt 0) { Ok "road-graph tiles present ($($tiles.Count) files)" }
else {
    Warn "road-graph/slope tiles missing (regenerable, several GB, not on GitHub):"
    Write-Host "  python scripts\build_road_graph_grid.py"
    Write-Host "  python scripts\build_national_slope.py"
}

Write-Host "`n== 4. Fast checks ==" -ForegroundColor Cyan
if ($InstallDeps) {
    Check "pip install -r requirements.txt (UI deps incl. folium)" {
        python -m pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
    }
}
$env:PYTHONIOENCODING = "utf-8"
Check "parameters + bridge + M2 tests" {
    python -m pytest tests/test_parameters_json.py tests/test_bridge.py tests/test_m2_model.py tests/test_m2_readiness.py -q --disable-warnings
    if ($LASTEXITCODE -ne 0) { throw "pytest failed" }
}
if ($FullDemo) {
    $tmpDemo = Join-Path $env:TEMP "projetro_final_check"
    Check "final demo ($Weeks weeks, synthetic folder)" {
        python scripts\run_final_demo.py --data-dir $tmpDemo --input-dir data\synthetic_tunisia_2026 --weeks $Weeks --scale 1
        if ($LASTEXITCODE -ne 0) { throw "final demo failed" }
    }
} else {
    Write-Host "Skipping full demo (add -FullDemo to run it)."
}

Write-Host "`n== Summary ==" -ForegroundColor Cyan
if ($script:failures -gt 0) { Write-Host "$script:failures FAILURE(S)" -ForegroundColor Red; exit 1 }
Write-Host "All checks passed." -ForegroundColor Green
exit 0
