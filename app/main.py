"""Interface R1 du projet RO : `streamlit run app/main.py`.

Ce script tourne à chaque interaction : style, navigation, barre latérale (scénario, semaine), puis
la page choisie. Le contexte est passé aux pages par `st.session_state["ctx"]`.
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
import scenarios_meta as SM  # noqa: E402

st.set_page_config(page_title="Projet RO", page_icon=":material/hub:", layout="wide", initial_sidebar_state="auto")
st.markdown(f"<style>{(ICI / 'style.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
st.logo(str(ICI / "static" / "logo.svg"), size="large")


def _choix(cle: str, options: list, defaut=None):
    """Garde la valeur choisie si elle est encore dans les options, sinon revient au défaut."""
    if f"{cle}_voulu" in st.session_state:  # demandé par une page (bouton) au passage précédent
        st.session_state[cle] = st.session_state.pop(f"{cle}_voulu")
    if st.session_state.get(cle) not in options:
        st.session_state[cle] = defaut
    st.session_state[cle] = st.session_state[cle]  # garde la valeur même si le widget n'est pas affiché


def barre_laterale() -> dict:
    sb = st.sidebar
    liste = R.lister_runs()
    if not liste:
        sb.info("Aucun scénario calculé. Ouvrez la page Scénarios pour les lancer.")
        return {"run": None, "semaine": None, "runs": []}
    noms = [p.name for p in liste]
    _choix("sel_run", noms, noms[0])

    def libelle(n: str) -> str:
        i = SM.infos(n)
        return f"{i['num']} · {i['titre']}" if i["num"] else n

    nom = sb.selectbox("Scénario affiché", noms, key="sel_run", format_func=libelle,
                        help="Toutes les pages suivent ce choix.")
    run = liste[noms.index(nom)]
    sem = I.semaines(run)
    semaine = None
    if sem:
        _choix("sel_semaine", sem, sem[0])
        semaine = sb.segmented_control("Semaine", sem, key="sel_semaine", width="stretch", required=True)
    else:
        sb.info("Semaine indisponible (pas de tournees.csv).")
    sb.markdown("<div class='demo'>Données de démonstration : plausibles, mais pas des statistiques officielles.</div>",
                unsafe_allow_html=True)
    return {"run": run, "semaine": semaine, "runs": liste}


# Dossier « ecrans » et non « pages » : Streamlit ouvrirait sinon /Carte sans passer par ce script.
pages = st.navigation([
    st.Page("ecrans/5_Scenarios.py", title="Scénarios", icon=":material/grid_view:", default=True),
    st.Page("ecrans/0_Analyse.py", title="Analyse du scénario", icon=":material/insights:"),
    st.Page("ecrans/1_Carte.py", title="Carte", icon=":material/map:"),
    st.Page("ecrans/2_Tableau_de_bord.py", title="Tableau de bord", icon=":material/monitoring:"),
    st.Page("ecrans/3_Productrices.py", title="Productrices", icon=":material/groups:"),
    st.Page("ecrans/4_Prix.py", title="Prix", icon=":material/sell:"),
    st.Page("ecrans/6_Import_Export.py", title="Données", icon=":material/folder_open:"),
])
st.session_state["ctx"] = barre_laterale()
pages.run()
