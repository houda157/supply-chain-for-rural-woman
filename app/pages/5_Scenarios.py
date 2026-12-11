"""Page Scénarios : lancer les scripts de scenarios/ dans runs/<nom>, comparer 2 ou 3 runs."""
import copy

import streamlit as st
from streamlit_folium import st_folium

import carte
import fichiers as F
import indicateurs as I
import runs as R

st.title("Scénarios")

st.markdown("### Lancer un scénario")
st.caption("Chaque script exécute la chaîne M1 → M6 (Gurobi, environ 15 s) et écrit ses fichiers dans "
           "`runs/<nom du script>` (variable PROJETRO_RUN_DIR). Un run existant du même nom est remplacé.")
existants = {p.name for p in R.lister_runs()}
for sc in R.scripts_scenarios():
    c1, c2, c3 = st.columns([2, 5, 1])
    c1.markdown(f"**{sc['nom']}**" + (" ✅" if sc["nom"] in existants else ""))
    c2.caption(sc["doc"] or I.INDISPONIBLE)
    if c3.button("Lancer", key=f"lancer_{sc['nom']}"):
        with st.spinner(f"Calcul de {sc['nom']}…"):
            code, sortie, dossier = R.lancer(sc)
        st.session_state["derniere_sortie"] = (sc["nom"], code, sortie)
        st.rerun()

if "derniere_sortie" in st.session_state:
    nom, code, sortie = st.session_state["derniere_sortie"]
    (st.success if code == 0 else st.error)(f"{nom} : code de retour {code}"
                                            + ("" if code == 0 else " (voir la sortie console)"))
    with st.expander(f"Sortie console de {nom}", expanded=code != 0):
        st.code(sortie[-20000:] or "(vide)", language="text")

st.markdown("### Comparer des runs")
tous = R.lister_runs()
if len(tous) < 2:
    st.info("Il faut au moins deux runs pour comparer.")
    st.stop()
noms = [p.name for p in tous]
choix = st.multiselect("Runs à comparer (2 ou 3)", noms, default=noms[:2], max_selections=3)
if len(choix) < 2:
    st.caption("Choisissez au moins deux runs.")
    st.stop()
sel = [tous[noms.index(n)] for n in choix]
st.dataframe(I.comparaison(sel), width="stretch")
st.caption("« dernière sem. » : dernière semaine présente dans kpi_Mx.csv ; « total » : somme des semaines "
           "(moyenne pour un taux). Sommes et moyennes d'affichage des fichiers kpi_Mx.csv.")


@st.cache_resource(show_spinner=False, max_entries=12)
def _mini(run: str, signature: tuple):
    return carte.mini_carte(run)


st.markdown("#### Hubs ouverts de chaque run")
cols = st.columns(len(sel))
for c, r in zip(cols, sel):
    with c:
        h = F.lire(r, F.HUBS)
        st.markdown(f"**{r.name}** · {len(h)} hubs : {', '.join(h['hub_id']) if len(h) else I.INDISPONIBLE}")
        st_folium(copy.deepcopy(_mini(str(r), F.signature(r))), height=320, use_container_width=True,
                  returned_objects=[], key=f"mini_{r.name}")
