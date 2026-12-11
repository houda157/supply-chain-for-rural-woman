"""Interface R1 du projet RO : `streamlit run app/main.py`.

Ce script tourne à chaque interaction : bandeau, style, barre latérale (run, semaine, jour,
scénario M1), puis la page choisie. Le contexte choisi est passé aux pages par
`st.session_state["ctx"]`.
"""
from __future__ import annotations

import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
if str(ICI) not in sys.path:
    sys.path.insert(0, str(ICI))

import streamlit as st  # noqa: E402

import indicateurs as I  # noqa: E402
import runs as R  # noqa: E402

st.set_page_config(page_title="Projet RO · carte de décision", page_icon="🗺️", layout="wide")
st.markdown(f"<style>{(ICI / 'style.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
st.markdown("<div class='bandeau-demo'>Données de démonstration (hypothèses), pas des statistiques officielles</div>",
            unsafe_allow_html=True)


def _choix(cle: str, options: list, defaut=None):
    """Garde la valeur choisie si elle est encore dans les options, sinon revient au défaut."""
    if cle in st.session_state and st.session_state[cle] not in options:
        del st.session_state[cle]
    if cle not in st.session_state and defaut in options:
        st.session_state[cle] = defaut


def barre_laterale() -> dict:
    sb = st.sidebar
    sb.markdown("### Run")
    liste = R.lister_runs()
    if not liste:
        sb.warning("Aucun run dans `runs/`. Lancez un scénario depuis la page Scénarios.")
        return {"run": None, "semaine": None, "jour": None, "scenario": "S0"}
    noms = [p.name for p in liste]
    _choix("sel_run", noms, noms[0])
    nom = sb.selectbox("Run", noms, key="sel_run", label_visibility="collapsed")
    run = liste[noms.index(nom)]
    desc = R.decrire(run)
    if desc.get("date"):
        sb.caption(f"Lancé le {desc['date'].replace('T', ' à ')}")

    sem = I.semaines(run)
    if sem:
        _choix("sel_semaine", sem, sem[0])
        semaine = sb.selectbox("Semaine", sem, key="sel_semaine")
    else:
        sb.info("Semaine : indisponible (pas de tournees.csv)")
        semaine = None

    n = I.jours_ouvres(run)
    if n:
        jours = list(range(1, n + 1))
        _choix("sel_jour", jours, 1)
        jour = sb.selectbox("Jour (tournées)", jours, key="sel_jour")
    else:
        sb.info("Jour : indisponible (jours_ouvres absent)")
        jour = None

    scs = I.scenarios_m1(run)
    _choix("sel_scenario", scs, "S0")
    scenario = sb.selectbox("Scénario M1", scs, key="sel_scenario")
    sb.markdown("---")
    sb.caption("Source : fichiers CSV du run, au format du catalogue.")
    return {"run": run, "semaine": semaine, "jour": jour, "scenario": scenario}


pages = st.navigation([
    st.Page("pages/1_Carte.py", title="Carte", icon="🗺️", default=True),
    st.Page("pages/2_Tableau_de_bord.py", title="Tableau de bord", icon="📊"),
    st.Page("pages/3_Productrices.py", title="Productrices", icon="🧺"),
    st.Page("pages/4_Prix.py", title="Prix", icon="🏷️"),
    st.Page("pages/5_Scenarios.py", title="Scénarios", icon="🧪"),
    st.Page("pages/6_Import_Export.py", title="Import / Export", icon="📦"),
])
st.session_state["ctx"] = barre_laterale()
pages.run()
