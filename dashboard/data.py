"""Pure data/figure helpers for the dashboard (no Streamlit import)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

TUNISIA_CENTER = {"lat": 34.0, "lon": 9.5}


def _csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def load_m1_run(run_dir: str | Path) -> dict:
    r = Path(run_dir)
    return {
        "dir": str(r),
        "hubs": _csv(r / "hubs_open.csv"),
        "capacities": _csv(r / "hub_capacities.csv"),
        "block_assignment": _csv(r / "block_assignment.csv"),
        "zone_assignment": _csv(r / "zone_assignment.csv"),
        "post_assignment": _csv(r / "post_assignment.csv"),
        "flows": _csv(r / "flows.csv"),
        "costs": _csv(r / "cost_components.csv"),
        "supply": _csv(r / "supply_forecast.csv"),
        "demand": _csv(r / "demand_forecast.csv"),
        "transport": _csv(r / "transport_estimates.csv"),
        "report": _json(r / "m1_report.json"),
    }


def load_m2_run(run_dir: str | Path) -> dict | None:
    r = Path(run_dir)
    if not r.exists():
        return None
    return {
        "dir": str(r),
        "allocations": _csv(r / "allocations.csv"),
        "orders": _csv(r / "order_summary.csv"),
        "fairness": _csv(r / "fairness_rates.csv"),
        "revenue": _csv(r / "producer_revenue.csv"),
        "report": _json(r / "m2_report.json"),
    }


def load_zones(cfg, *, population_path: str | Path | None = None) -> dict | None:
    from projetro.preprocessing.public_baseline import ADM2_FILENAME, load_adm2_zones

    p = Path(cfg.data_root) / ADM2_FILENAME
    if not p.exists():
        return None
    zones = load_adm2_zones(p)
    geojson = json.loads(zones.to_json())
    cent = zones.copy()
    pts = zones.to_crs(3857).geometry.centroid.to_crs(4326)
    cent["lon"] = pts.x
    cent["lat"] = pts.y
    centroids = cent[["zone_id", "zone_name", "lon", "lat"]]

    pop = None
    zp = Path(population_path) if population_path else Path(cfg.processed_dir) / "m1" / "zone_population.csv"
    if zp.exists():
        pop = pd.read_csv(zp)[["zone_id", "population"]]
    return {"geojson": geojson, "centroids": centroids, "population": pop}


def _hub_points(hubs: pd.DataFrame) -> pd.DataFrame:
    if hubs.empty or not {"lon", "lat"} <= set(hubs.columns):
        return pd.DataFrame()
    h = hubs.dropna(subset=["lon", "lat"]).drop_duplicates("hub_id")
    return h


def build_map_figure(m1: dict, zones: dict | None = None) -> go.Figure:
    fig = go.Figure()
    hubs = _hub_points(m1.get("hubs", pd.DataFrame()))
    center = dict(TUNISIA_CENTER)
    if not hubs.empty:
        center = {"lat": float(hubs["lat"].mean()), "lon": float(hubs["lon"].mean())}

    if zones is not None:
        pop = zones.get("population")
        if pop is not None and not pop.empty:
            fig.add_trace(go.Choroplethmap(
                geojson=zones["geojson"], locations=pop["zone_id"],
                z=pop["population"], featureidkey="properties.zone_id",
                colorscale="YlGnBu", marker_opacity=0.55, marker_line_width=0.3,
                name="women 15-64",
                colorbar=dict(title="women<br>15-64")))
        else:
            c = zones.get("centroids")
            if c is not None and not c.empty:
                fig.add_trace(go.Scattermap(
                    lon=c["lon"], lat=c["lat"], mode="markers",
                    marker=dict(size=4, color="#8fbcd4"), name="zones",
                    hovertext=c["zone_name"], hoverinfo="text"))

    if not hubs.empty:
        fig.add_trace(go.Scattermap(
            lon=hubs["lon"], lat=hubs["lat"], mode="markers+text",
            text=hubs["hub_id"], textposition="top center",
            marker=dict(size=14, color="#c0392b"), name="open hubs",
            hovertemplate="%{text}<extra></extra>"))

    fig.update_layout(
        map=dict(style="open-street-map", center=center, zoom=6),
        margin=dict(l=0, r=0, t=30, b=0), height=560,
        title="M1 hubs and target population")
    return fig


def build_flow_figure(m1: dict, zones: dict | None = None) -> go.Figure:
    fig = build_map_figure(m1, zones)
    za = m1.get("zone_assignment", pd.DataFrame())
    hubs = _hub_points(m1.get("hubs", pd.DataFrame()))
    if zones is None or za.empty or hubs.empty:
        return fig
    cent = zones["centroids"].set_index("zone_id")
    hub_xy = hubs.set_index("hub_id")[["lon", "lat"]]
    lons, lats = [], []
    for _, row in za.iterrows():
        if row["hub_id"] not in hub_xy.index or row["zone_id"] not in cent.index:
            continue
        h = hub_xy.loc[row["hub_id"]]
        z = cent.loc[row["zone_id"]]
        lons += [h["lon"], z["lon"], None]
        lats += [h["lat"], z["lat"], None]
    if lons:
        fig.add_trace(go.Scattermap(
            lon=lons, lat=lats, mode="lines",
            line=dict(width=1, color="#e67e22"), name="zone -> hub", opacity=0.5))
    fig.update_layout(title="M1 zone-to-hub assignment")
    return fig


def build_cost_figure(m1: dict) -> go.Figure:
    costs = m1.get("costs", pd.DataFrame())
    fig = go.Figure()
    if costs.empty:
        return fig
    num = costs.select_dtypes("number")
    drop = [c for c in ("scenario_id",) if c in num.columns]
    num = num.drop(columns=drop, errors="ignore")
    if not num.empty:
        fig.add_trace(go.Bar(x=list(num.columns), y=num.sum().values,
                             marker_color="#2c7fb8"))
    fig.update_layout(title="Cost components (sum over scenarios)",
                      yaxis_title="TND", height=360, margin=dict(t=40))
    return fig


def kpis(m1: dict, m2: dict | None = None) -> dict:
    out = {}
    rep = m1.get("report", {})
    for k in ("supply_coverage", "demand_coverage", "post_share",
              "expected_total_tnd", "fix_tnd_per_year"):
        if k in rep:
            out[k] = rep[k]
    if m2 and m2.get("report"):
        r2 = m2["report"]
        for k in ("served_kg", "unserved_kg", "service_rate", "cost_tnd", "method"):
            if k in r2:
                out[f"m2_{k}"] = r2[k]
    return out

