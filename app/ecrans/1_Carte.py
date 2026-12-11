"""Page Carte : carte de décision plein écran (composant MapLibre, voir app/composant_carte)."""
import streamlit as st

import carte
import fichiers as F

ctx = st.session_state.get("ctx", {})
run, semaine = ctx.get("run"), ctx.get("semaine")

st.markdown("<style>.block-container{padding:12px 12px 0!important;max-width:none}"
            "[data-testid=stAppViewContainer]:has([data-testid=stSidebar][aria-expanded=true]) [data-testid=stHeader]{height:0;min-height:0}"
            "iframe[title*=carte_decision]{height:calc(100vh - 24px)!important;min-height:600px}"
            "[data-testid=stAppViewContainer]:not(:has([data-testid=stSidebar][aria-expanded=true])) iframe[title*=carte_decision]{height:calc(100vh - 64px)!important}</style>", unsafe_allow_html=True)
if run is None:
    st.title("Carte")
    st.info("Aucun scénario à afficher. Lancez-en un depuis la page Scénarios.")
    st.stop()
for nom in (F.POINTS, F.HUBS):
    if not F.existe(run, nom):
        st.error(f"Le fichier {nom} manque dans {run.name} : la carte ne peut pas être dessinée.")
        st.stop()


def _changement():
    """Scénario ou semaine choisis sur la carte : la barre latérale suit."""
    v = st.session_state.get("carte") or {}
    if v.get("run"):
        st.session_state["sel_run"] = v["run"]
    if v.get("semaine"):
        st.session_state["sel_semaine"] = int(v["semaine"])


carte.afficher(ctx["runs"], run, semaine, _changement)
