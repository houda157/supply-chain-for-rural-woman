"""Streamlit dashboard for M1/M2 outputs.

Run from the repo root:
  streamlit run dashboard/app.py

Map tiles use OpenStreetMap (needs internet); the tables work offline.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import streamlit as st  # noqa: E402

from dashboard.data import (  # noqa: E402
    build_cost_figure, build_flow_figure, build_map_figure, kpis,
    load_m1_run, load_m2_run, load_zones,
)
from projetro.common.config import DataConfig  # noqa: E402
from projetro.m1.build_from_data import audit as audit_m1  # noqa: E402

st.set_page_config(page_title="Projet RO - M1/M2", layout="wide")
st.title("Projet RO - hubs, allocation and map")

cfg = DataConfig.from_env(project_root=ROOT)
with st.sidebar:
    st.header("Runs")
    m1_dir = st.text_input("M1 run dir", "data/outputs/m1_demo")
    m2_dir = st.text_input("M2 run dir", "data/outputs/m2_demo")
    with st.expander("M1 data readiness"):
        try:
            r = audit_m1(cfg)
            st.write("READY" if r.ready else f"{len(r.blockers)} blockers")
            for b in r.blockers[:12]:
                st.caption(f"- {b}")
        except Exception as exc:  # pragma: no cover - UI guard
            st.caption(f"audit failed: {exc}")

m1 = load_m1_run(m1_dir)
m2 = load_m2_run(m2_dir)
zones = load_zones(cfg)

k = kpis(m1, m2)
cols = st.columns(4)
labels = [
    ("supply_coverage", "Supply coverage"),
    ("demand_coverage", "Demand coverage"),
    ("expected_total_tnd", "M1 expected TND"),
    ("m2_service_rate", "M2 service rate"),
]
for col, (key, label) in zip(cols, labels):
    val = k.get(key)
    col.metric(label, "-" if val is None else round(float(val), 3))

tabs = st.tabs(["Map", "Hubs", "Flows", "M2 allocation", "Readiness"])

with tabs[0]:
    if m1["hubs"].empty and (zones is None):
        st.info("No run data and no ADM2 file found.")
    else:
        st.plotly_chart(build_map_figure(m1, zones), use_container_width=True)
        if zones is not None:
            st.caption("Zones: GeoBoundaries ADM2; population: WorldPop female 15-64.")

with tabs[1]:
    st.subheader("Open hubs")
    st.dataframe(m1["hubs"], use_container_width=True, height=280)
    st.subheader("Capacities")
    st.dataframe(m1["capacities"], use_container_width=True, height=280)
    st.subheader("Cost components")
    st.plotly_chart(build_cost_figure(m1), use_container_width=True)

with tabs[2]:
    st.plotly_chart(build_flow_figure(m1, zones), use_container_width=True)
    st.subheader("Block assignment (first scenarios)")
    st.dataframe(m1["block_assignment"].head(2000), use_container_width=True, height=320)
    st.subheader("Flows")
    st.dataframe(m1["flows"].head(2000), use_container_width=True, height=320)

with tabs[3]:
    if m2 is None:
        st.info(f"No M2 run at {m2_dir}. Run: python scripts\\run_m2.py --demo")
    else:
        rep = m2.get("report", {})
        c = st.columns(3)
        c[0].metric("Method", str(rep.get("method", "-")))
        c[1].metric("Cost (TND)", round(float(rep.get("cost_tnd") or 0.0), 3))
        c[2].metric("Unserved (kg)", round(float(rep.get("unserved_kg") or 0.0), 3))
        st.subheader("Orders")
        st.dataframe(m2["orders"], use_container_width=True)
        st.subheader("Allocations")
        st.dataframe(m2["allocations"], use_container_width=True)
        st.subheader("Fairness")
        st.dataframe(m2["fairness"], use_container_width=True)
        st.subheader("Producer revenue")
        st.dataframe(m2["revenue"], use_container_width=True)

with tabs[4]:
    st.subheader("M1 blockers")
    try:
        r = audit_m1(cfg)
        st.write("READY" if r.ready else f"{len(r.blockers)} blockers")
        for b in r.blockers:
            st.caption(f"- {b}")
    except Exception as exc:  # pragma: no cover
        st.caption(f"audit failed: {exc}")
    if m2 is not None:
        st.subheader("M2 report")
        st.json(m2.get("report", {}))
