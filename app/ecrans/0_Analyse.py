"""Page Analyse : l'histoire d'un scénario, ses chiffres et la preuve, face à la semaine normale."""
import html

import pandas as pd
import streamlit as st

import carte
import fichiers as F
import graphes as G
import indicateurs as I
import scenarios_meta as SM

ctx = st.session_state.get("ctx", {})
run, semaine = ctx.get("run"), ctx.get("semaine")
if run is None:
    st.title("Analyse du scénario")
    st.info("Aucun scénario à afficher. Lancez-en un depuis la page Scénarios.")
    st.stop()

inf = SM.infos(run.name)
noms = [p.name for p in ctx["runs"]]
pos = noms.index(run.name)


def aller(n: str) -> None:
    st.session_state["sel_run_voulu"] = n


g, p, s = st.columns([6, 1, 1], vertical_alignment="center")
g.title(f"{inf['num']}  {inf['titre']}".strip())
p.button("Précédent", icon=":material/arrow_back:", disabled=pos == 0, on_click=aller, args=(noms[max(0, pos - 1)],), width="stretch")
s.button("Suivant", icon=":material/arrow_forward:", disabled=pos == len(noms) - 1, on_click=aller,
         args=(noms[min(len(noms) - 1, pos + 1)],), width="stretch", type="primary")

g, d = st.columns([1, 1], gap="large")
with g:
    st.markdown(f"<p class='chapeau' style='margin-top:.2rem'>{html.escape(inf['histoire'])}</p>", unsafe_allow_html=True)
    st.markdown(f"**Ce qui change.** {inf['changement']}")
    st.markdown(f"**À regarder.** {inf['regarder']}")
    if inf.get("alerte"):
        st.warning(inf["alerte"])
    if st.button("Ouvrir sur la carte", icon=":material/map:"):
        st.switch_page("ecrans/1_Carte.py")
with d:
    st.html(f"<div class='sc-vignette'>{carte.vignette(str(run), F.signature(run), semaine or 1, 560, 290)}</div>")
    st.caption(f"Tournées de la semaine {semaine}. Croix rouge : commande bloquée au transport.")

ref = next((r for r in ctx["runs"] if r.name == SM.REFERENCE), None)
compare = ref is not None and ref != run
b, h = I.bilan(run), I.bilan_hebdo(run)
if not b:
    st.warning("Résultats indisponibles : un fichier du run manque.")
    st.stop()
br, hr = (I.bilan(ref), I.bilan_hebdo(ref)) if compare else ({}, pd.DataFrame())

st.markdown("## Le résultat")
c = st.columns(4)


def mesure(col, lab, v, r, f, df, sens):
    delta = None if r is None or abs(v - r) < 5e-3 else df(v - r)
    col.metric(lab, f(v), delta, delta_color=sens if delta else "off")


sg = lambda x, s: ("+" if x > 0 else "-") + s  # noqa: E731
mesure(c[0], "Commandes livrées", b["service"], br.get("service"), lambda v: f"{G.fr(100 * v)} %", lambda x: sg(x, f"{G.fr(abs(100 * x))} points"), "normal")
mesure(c[1], "Non livré", b["perdu"], br.get("perdu"), lambda v: f"{G.fr(v)} kg", lambda x: sg(x, f"{G.fr(abs(x))} kg"), "inverse")
mesure(c[2], "Commandé", b["commande"], br.get("commande"), lambda v: f"{G.fr(v)} kg", lambda x: sg(x, f"{G.fr(abs(x))} kg"), "off")
mesure(c[3], "Coût réel par kg livré", b["cout_kg"], br.get("cout_kg"), lambda v: f"{G.fr(v, 2)} DT", lambda x: sg(x, f"{G.fr(abs(x), 2)} DT"), "inverse")
st.caption("Total des semaines simulées" + (", écart avec la semaine normale." if compare else "."))


# --------------------------------------------------------------------------- ce que montre ce scénario
def constat(t: str, prudence: bool = False):
    st.markdown(f"<div class='constat{' prudence' if prudence else ''}'>{t}</div>", unsafe_allow_html=True)


pc = lambda v: f"{G.fr(100 * v)} %"  # noqa: E731
ombre = F.lire(run, F.PRIX_OMBRE)
st.markdown("## Ce que montre le calcul")
gauche, droite = st.columns([1, 1.25], gap="large")
pire = h["service"].idxmin()
with gauche:
    constat(f"La semaine {pire} est la plus difficile : <b>{pc(h.loc[pire, 'service'])}</b> des kg commandés arrivent chez le client"
            + (f", contre {pc(hr.loc[pire, 'service'])} en semaine normale." if compare and pire in hr.index else "."))
    kv = inf["preuve"]
    if kv == "hubs" and compare:
        a, z = set(F.lire(run, F.HUBS)["hub_id"]), set(F.lire(ref, F.HUBS)["hub_id"])
        np_ = I.noms_points(run)
        k1, k2 = (I.kpi_valeur(x, "M1", "km_moyen_productrice_hub") for x in (run, ref))
        if z - a:
            constat(f"M1 abandonne <b>{html.escape(', '.join(np_.get(x, x) for x in sorted(z - a)))}</b>.")
        if k1 and k2:
            constat(f"Une productrice est en moyenne à <b>{G.fr(k1, 1)} km</b> de son hub, contre {G.fr(k2, 1)} km avec trois hubs.")
    if kv == "poste":
        v = ombre[(ombre["contrainte"] == "canal") & (ombre["element_id"] == "POSTE")] if len(ombre) else ombre
        if len(v):
            m = v.loc[v["valeur_dt_kg"].idxmax()]
            constat(f"En semaine {m['semaine']}, un kilo de place postale en plus ferait gagner <b>{G.fr(m['valeur_dt_kg'], 2)} DT</b>.")
        constat(f"Livrer coûte moins cher : M6 baisse les frais et les commandes montent à <b>{G.fr(h['commande'].iloc[-1])} kg</b> "
                f"la dernière semaine." if compare and h["commande"].iloc[-1] > hr["commande"].iloc[-1] else "Les commandes ne montent pas.")
    if kv == "promesse":
        constat(f"Cette semaine-là, M2 accepte <b>{pc(h.loc[pire, 'accepte'])}</b> des commandes sans voir que les hubs ne suivent pas. "
                "L'écart est découvert trop tard, par M4.")
        v = ombre[ombre["contrainte"] == "traitement_hub"] if len(ombre) else ombre
        if len(v) and v["valeur_dt_kg"].max() > 0:
            constat(f"Un kilo de capacité de traitement en plus vaut jusqu'à <b>{G.fr(v['valeur_dt_kg'].max(), 2)} DT</b> : c'est là qu'il faut investir.")
    if kv == "pertes":
        constat(f"<b>{G.fr(h.loc[pire, 'm4'])} kg</b> restent bloqués faute de camions. La semaine suivante, "
                f"{pc(h.loc[pire + 1, 'service'])} des commandes sont livrées." if pire + 1 in h.index else "Pas de semaine suivante simulée.")
    if kv == "demande":
        constat(f"Les commandes passent de {G.fr(h['commande'].iloc[0])} à <b>{G.fr(h['commande'].iloc[-1])} kg</b>, les livraisons de "
                f"{G.fr(h['livre'].iloc[0])} à <b>{G.fr(h['livre'].iloc[-1])} kg</b> : les productrices n'ont pas plus à vendre.")
    if kv == "offre" and compare:
        o, o_ref = (F.lire(x, F.OFFRES).groupby("semaine")["kg_declares"].sum() for x in (run, ref))
        constat(f"En semaine {pire}, les productrices proposent <b>{G.fr(o[pire])} kg</b>, contre {G.fr(o_ref[pire])} kg en semaine normale.")
        constat(f"M2 refuse <b>{G.fr(h.loc[pire, 'm2'])} kg</b> de commandes faute de produits, contre {G.fr(hr.loc[pire, 'm2'])} kg.")
    if kv == "equite" and compare:
        kg = I.kg_deplaces(run, ref)
        if kg:
            constat(f"Seulement <b>{G.fr(kg[0])} kg sur {G.fr(kg[1])}</b> changent de productrice : les ventes étaient déjà réparties presque ainsi.")
        constat(f"Le transport, lui, coûte <b>{G.fr(b['cout'] - br['cout'])} DT</b> de plus au total." if b["cout"] > br["cout"]
                else "Le transport ne coûte pas plus cher.")
        constat("À lire avec prudence : l'écart de coût apparaît dans M4 et M5. Le calcul ne permet pas de dire qu'il vient de l'équité.", True)
    if kv == "region":
        noms_p = I.noms_points(run)
        constat(f"M1 ouvre ses hubs à <b>{html.escape(', '.join(noms_p.get(x, x) for x in F.lire(run, F.HUBS)['hub_id']))}</b>.")
        k1, k2 = (I.kpi_valeur(x, "M1", "km_moyen_productrice_hub") for x in (run, ref or run))
        if compare and k1 and k2:
            constat(f"Une productrice est en moyenne à <b>{G.fr(k1, 1)} km</b> de son hub, contre {G.fr(k2, 1)} km dans le Nord-Ouest.")
        n4 = F.lire(run, F.NON_SERVIS_M4)
        kg = n4.loc[n4["raison"] == "collecte_impossible", "kg_non_servis"].sum()
        if kg > 0:
            constat(f"<b>{G.fr(kg)} kg</b> ne partent pas car les camions n'ont pas pu passer chez la productrice à temps.")
    if kv == "modes":
        k = I.kpi_lignes(run, "M4", "kg_par_mode")
        tot = k["valeur"].sum()
        if tot:
            constat(f"Les camions assurent <b>{pc(k.loc[k['element_id'] == 'flotte', 'valeur'].sum() / tot)}</b> des kg transportés "
                    "(collecte et livraison comptées séparément).")
    if kv in ("promesse", "pertes"):
        constat("À lire avec prudence : M6 compte une commande non livrée comme ayant coûté 0 DT. Les frais de la semaine suivante sont donc "
                "trop bas et la demande remonte malgré la crise.", True)
with droite:
    kv = inf["preuve"]
    if kv == "poste":
        st.markdown("**Prix d'ombre de la poste (DT par kg de capacité en plus)**")
        v = ombre[ombre["element_id"] == "POSTE"].assign(sem=lambda x: "S" + x["semaine"].astype(str))
        G.montrer(G.barres(v, "sem", "valeur_dt_kg", "DT/kg", 2), 290)
    elif kv == "promesse":
        st.markdown("**Commandes vraiment livrées, et commandes acceptées par M2**")
        G.montrer(G.courbes({"Vraiment livré": h["service"], "Accepté par M2": h["accepte"]}, "", pct=True), 290)
    elif kv in ("demande", "offre"):
        st.markdown("**Kg livrés et kg commandés**")
        G.montrer(G.courbes({"Livré": h["livre"], "Commandé": h["commande"]}, "kg"), 290)
    elif kv == "modes":
        st.markdown("**Kg transportés par mode**")
        G.montrer(G.modes(I.kpi_par_element(run, "M4", "kg_par_mode")), 210)
    elif kv == "equite" and compare:
        st.markdown("**Coût réel des livraisons (DT)**")
        G.montrer(G.courbes({"Ce scénario": h["cout"], "Semaine normale": hr["cout"]}, "DT"), 290)
    else:
        st.markdown("**Part des commandes livrées**")
        G.montrer(G.courbes({"Ce scénario": h["service"], **({"Semaine normale": hr["service"]} if compare else {})}, "", pct=True), 290)

st.markdown("## Que deviennent les kg commandés ?")
c1, c2 = st.columns([1.45, 1], gap="large")
with c1:
    st.markdown("**Kg par semaine**")
    G.montrer(G.devenir({**({"Normale": hr} if compare else {}), "Ce scénario" if compare else "Normale": h}).properties(width=150), 280)
with c2:
    st.markdown("**Coût réel par kg livré**")
    G.montrer(G.courbes({"Ce scénario": h["cout_kg"], **({"Semaine normale": hr["cout_kg"]} if compare else {})}, "DT"), 290)
with st.expander("Voir les chiffres"):
    t = h[["commande", "livre", "m2", "m4", "m5", "service", "cout", "cout_kg"]].copy()
    t["service"] *= 100
    t.columns = ["Commandé (kg)", "Livré (kg)", "Refusé M2 (kg)", "Bloqué M4 (kg)", "Raté M5 (kg)", "Livré (%)", "Coût réel (DT)", "Coût par kg (DT)"]
    st.dataframe(t.round(2), width="stretch")
    if compare:
        st.markdown("**Indicateurs des modules**")
        st.dataframe(I.comparaison([ref, run]), width="stretch")
