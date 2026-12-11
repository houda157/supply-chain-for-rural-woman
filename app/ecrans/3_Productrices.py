"""Page Productrices : offre, ventes, dépôts et revenu d'affichage sur toutes les semaines du run."""
import streamlit as st

import scenarios_meta as SM
import fichiers as F
import graphes as G
import indicateurs as I

ctx = st.session_state.get("ctx", {})
run = ctx.get("run")

st.title("Productrices")
if run is None:
    st.info("Aucun run à afficher. Lancez un scénario depuis la page Scénarios.")
    st.stop()

sem = I.semaines(run)
st.caption(f"{SM.infos(run.name)['titre']} · semaines {', '.join(map(str, sem)) if sem else I.INDISPONIBLE}")
manquants = [n for n in (F.OFFRES, F.AFFECTATIONS_M2, F.TRANSFERTS_M3, F.PRODUITS, F.PRIX_SEMAINE) if not F.existe(run, n)]
if manquants:
    st.warning("Fichiers absents (colonnes correspondantes indisponibles) : " + ", ".join(manquants))

t = I.table_productrices(run)
if t.empty:
    st.error("points.csv absent ou sans productrice.")
    st.stop()

REV = "revenu d’affichage (DT)"
for c in ("kg déclarés", "kg vendus", "kg déposés", "part vendue", REV):
    t[c] = t[c].astype("Float64")
noms = I.noms_points(run)
t["hub"] = t["hub"].map(noms).fillna(I.INDISPONIBLE)

c = st.columns(3)
c[0].metric("Productrices", len(t))
c[1].metric("Ont vendu au moins une fois", I.INDISPONIBLE if t["kg vendus"].isna().all() else int((t["kg vendus"] > 0).sum()))
offert, vendu = t["kg déclarés"].sum(min_count=1), t["kg vendus"].sum(min_count=1)
c[2].metric("Part de l'offre vendue", I.fmt(vendu / offert if not I.pd.isna(vendu) and not I.pd.isna(offert) and offert else None, pct=True))

f1, f2 = st.columns([2, 1])
mot = f1.text_input("Rechercher une productrice", placeholder="Nom ou identifiant")
hub = f2.selectbox("Hub", ["Tous"] + sorted(t["hub"].unique()))
aff = t
if mot:
    aff = aff[(aff["productrice_id"] + " " + aff["nom"]).str.contains(mot, case=False, regex=False)]
if hub != "Tous":
    aff = aff[aff["hub"] == hub]
aff = aff.sort_values("part vendue", na_position="last")
if aff.empty:
    st.info("Aucune productrice ne correspond. Effacez la recherche ou choisissez un autre hub.")
else:
    N = st.column_config.NumberColumn
    st.dataframe(aff.assign(**{"part vendue": aff["part vendue"] * 100}), hide_index=True, width="stretch",
                 height=35 * (len(aff) + 1) + 3, placeholder="–", column_config={
        "productrice_id": "Identifiant", "nom": "Nom", "hub": "Hub",
        "kg déclarés": N("Proposé", format="%.0f kg"), "kg vendus": N("Vendu", format="%.0f kg"),
        "kg déposés": N("Mis en stock", format="%.0f kg"),
        "part vendue": st.column_config.ProgressColumn("Part vendue", format="%.0f %%", min_value=0, max_value=100),
        REV: N("Revenu estimé", format="%.0f DT", help="Prix catalogue moins la commission, fois les kg vendus. Calcul "
               "d'affichage, pas une sortie de module. Vide : non calculable.")})
st.caption("Triées de celle qui vend la plus petite part de son offre à celle qui en vend le plus. Cliquez un titre pour trier autrement.")

st.markdown("## Revenu estimé par productrice")
rev = aff.set_index("productrice_id")[REV].dropna().astype(float)
if rev.empty:
    st.caption(I.INDISPONIBLE)
else:
    G.montrer(G.barres(rev.sort_values(ascending=False).rename("dt").reset_index(), "productrice_id", "dt", "DT"), 280)

st.markdown("## Équité entre productrices")
st.caption("Part de son offre que chaque productrice est sûre de vendre, au minimum (alpha de M2).")
al = I.alpha_par_produit(run)
if al.empty:
    st.caption(I.INDISPONIBLE)
else:
    pr = F.lire(run, F.PRODUITS)
    al = al.rename(index=dict(zip(pr["produit_id"], pr["nom"])) if "nom" in pr else {})
    al.columns = [f"Semaine {x}" for x in al.columns]
    al.index.name = "Produit"
    st.dataframe(al * 100, width="stretch", column_config={x: st.column_config.ProgressColumn(x, format="%.0f %%", min_value=0, max_value=100) for x in al.columns})
