"""Page Scénarios (accueil) : une carte par scénario, comparée à la semaine normale ; lancement des calculs."""
import html

import streamlit as st

import carte
import fichiers as F
import graphes as G
import indicateurs as I
import runs as R
import scenarios_meta as SM

runs = {p.name: p for p in R.lister_runs()}
scripts = R.scripts_scenarios()
ref = I.bilan(runs[SM.REFERENCE]) if SM.REFERENCE in runs else {}


bilans = {n: I.bilan(r) for n, r in runs.items()}
rangs = sorted(((b["service"], n) for n, b in bilans.items() if b), reverse=True)
barres = "".join(f"<div class='hb{' min' if k == len(rangs) - 1 and k else ''}'><span>{html.escape(SM.infos(n)['titre'])}</span>"
                 f"<i><u style='width:{100 * v:.0f}%'></u></i><span>{G.fr(100 * v)} %</span></div>" for k, (v, n) in enumerate(rangs))
st.html("<div class='hero'><div><h1>Que se passe-t-il quand un maillon lâche ?</h1><p>Un réseau de productrices rurales vend thym, miel "
        "et huile d'olive à travers la Tunisie. Choisissez une situation : panne, hub fermé, pic de demande… et voyez combien de "
        "commandes arrivent encore chez le client.</p></div>"
        + (f"<div class='barres'><b>Commandes livrées, par situation</b>{barres}</div>" if rangs else "") + "</div>")


def ouvrir(nom: str, page: str, semaine: int | None = None) -> None:
    st.session_state["sel_run_voulu"] = nom
    if semaine:
        st.session_state["sel_semaine_voulu"] = semaine
    st.switch_page(page)


def lancer(liste: list[dict]) -> None:
    sorties = []
    with st.status(f"Calcul de {len(liste)} scénario(s), environ 15 s chacun", expanded=True) as etat:
        for sc in liste:
            etat.write(SM.infos(sc["nom"], sc["doc"])["titre"])
            code, sortie, _ = R.lancer(sc)
            sorties.append((sc["nom"], code, sortie))
    st.session_state["sorties"] = sorties
    st.rerun()


def ecart(v, r, unite: str, mieux_si_plus: bool, dec: int = 0) -> str:
    if v is None or r is None:
        return "<div class='sc-delta'>comparaison indisponible</div>"
    d = v - r
    if abs(d) < 0.5 * 10 ** -dec:
        return "<div class='sc-delta'>comme en semaine normale</div>"
    cl = "mieux" if (d > 0) == mieux_si_plus else "pire"
    return f"<div class='sc-delta {cl}'>{'+' if d > 0 else '−'}{G.fr(abs(d), dec)} {unite} / normale</div>"


with st.expander("Première visite ? Trois étapes pour prendre en main l'application", icon=":material/help:"):
    st.html("<div class='etapes'><div><b>1. Choisissez une situation</b>Chaque carte ci-dessous raconte un incident et son effet sur "
            "les livraisons.</div><div><b>2. Analysez-la</b>« Analyser » explique pourquoi les commandes sont perdues, comparé à une "
            "semaine normale.</div><div><b>3. Voyez-la sur la carte</b>« Voir la carte » puis « Jouer la semaine » : les camions "
            "roulent à leurs horaires calculés.</div></div>")
manquants = [s for s in scripts if s["nom"] not in runs]
if manquants:
    c1, c2 = st.columns([3, 1], vertical_alignment="center")
    c1.info(f"{len(manquants)} scénario(s) pas encore calculé(s).")
    if c2.button("Calculer les manquants", type="primary", width="stretch"):
        lancer(manquants)

noms = [s["nom"] for s in scripts] + [n for n in runs if n not in {s["nom"] for s in scripts}]
docs = {s["nom"]: s["doc"] for s in scripts}
for i in range(0, len(noms), 3):
    cols = st.columns(3, gap="medium")
    for c, nom in zip(cols, noms[i:i + 3]):
        inf = SM.infos(nom, docs.get(nom, ""))
        with c.container(border=True, key=f"sc_{nom}", height="stretch"):
            tete = (f"<div class='sc-titre'><span class='sc-num'>{inf['num']}</span><span>{html.escape(inf['titre'])}</span></div>"
                    f"<div class='sc-resume'>{html.escape(inf['resume'])}</div>")
            if nom not in runs:
                st.html(tete + "<div class='sc-delta'>Pas encore calculé.</div>")
                if st.button("Calculer", key=f"calc_{nom}", width="stretch"):
                    lancer([s for s in scripts if s["nom"] == nom])
                continue
            run = runs[nom]
            t = inf["semaine"]
            st.html(f"<div class='sc-vignette'>{carte.vignette(str(run), F.signature(run), t)}</div>{tete}")
            b, h = I.bilan(run), I.bilan_hebdo(run)
            if not b:
                st.html(f"<div class='sc-delta'>Résultats {I.INDISPONIBLE}s.</div>")
            else:
                refh = I.bilan_hebdo(runs[SM.REFERENCE]) if ref else None
                sem = "".join(
                    f"<div class='sem'><span>Sem. {w}</span><i><b style='width:{100 * r['service']:.0f}%'></b>"
                    + (f"<u style='left:{100 * refh.loc[w, 'service']:.0f}%'></u>" if refh is not None and w in refh.index and nom != SM.REFERENCE else "")
                    + f"</i><span>{G.fr(100 * r['service'])} %</span></div>" for w, r in h.iterrows())
                d1 = ("<div class='sc-delta'>référence</div>" if nom == SM.REFERENCE else
                      ecart(100 * b["service"], 100 * ref["service"] if ref else None, "points", True))
                st.html(f"<div class='sc-chiffres'><div><div class='sc-lab'>Commandes livrées</div>"
                        f"<div class='sc-val'>{G.fr(100 * b['service'])} %</div>{d1}</div><div style='align-self:center'>{sem}</div></div>")
            b1, b2 = st.columns(2)
            if b1.button("Analyser", key=f"ana_{nom}", type="primary", width="stretch"):
                ouvrir(nom, "ecrans/0_Analyse.py", t)
            if b2.button("Voir la carte", key=f"map_{nom}", width="stretch"):
                ouvrir(nom, "ecrans/1_Carte.py", t)
st.caption("Commandes livrées : part des kg commandés qui arrivent chez le client, pertes de M2, M4 et M5 déduites. Trait noir : "
           "semaine normale. Plans : tournées de la semaine la plus parlante, croix rouge = commande bloquée au transport.")

if len(runs) >= 2:
    st.markdown("## Comparer les chiffres")
    tous = st.multiselect("Scénarios", list(runs), default=list(runs), format_func=lambda n: SM.infos(n)["titre"], label_visibility="collapsed")
    if len(tous) >= 2:
        lignes = []
        for n in tous:
            b, po = I.bilan(runs[n]), F.lire(runs[n], F.PRIX_OMBRE)
            lignes.append({"Scénario": SM.infos(n)["titre"], "Livré": 100 * b["service"] if b else None, "Commandé": b.get("commande"),
                           "Non livré": b.get("perdu"), "Coût réel": b.get("cout"), "Coût par kg": b.get("cout_kg"),
                           "Hubs": I.kpi_valeur(runs[n], "M1", "nb_hubs"), "Distance": I.kpi_valeur(runs[n], "M5", "km_total"),
                           "Prix d'ombre max.": po["valeur_dt_kg"].max() if "valeur_dt_kg" in po else None})
        N = st.column_config.NumberColumn
        st.dataframe(lignes, hide_index=True, width="stretch", column_config={
            "Livré": st.column_config.ProgressColumn("Livré", format="%.0f %%", min_value=0, max_value=100),
            "Commandé": N(format="%.0f kg"), "Non livré": N(format="%.0f kg"), "Coût réel": N(format="%.0f DT"),
            "Coût par kg": N("Coût par kg livré", format="%.2f DT"), "Hubs": N("Hubs ouverts", format="%d"),
            "Distance": N("Km parcourus", format="%.0f km"),
            "Prix d'ombre max.": N(format="%.2f DT/kg", help="Gain d'un kg de capacité en plus sur la contrainte la plus serrée (M4).")})
        st.caption("Totaux sur les semaines simulées. Coût réel : envois externes + tournées. Les volumes commandés diffèrent d'un scénario "
                   "à l'autre, car M6 change les prix : comparez plutôt le pourcentage livré et le coût par kg.")

st.markdown("## Relancer un calcul")
c1, c2, c3 = st.columns([3, 1, 1], vertical_alignment="bottom")
choix = c1.selectbox("Scénario à recalculer", scripts, format_func=lambda s: SM.infos(s["nom"], s["doc"])["titre"])
if c2.button("Recalculer", width="stretch", disabled=choix is None):
    lancer([choix])
if c3.button("Tout recalculer", width="stretch"):
    lancer(scripts)
for nom, code, sortie in st.session_state.get("sorties", []):
    (st.success if code == 0 else st.error)(f"{SM.infos(nom)['titre']} : " + ("calcul terminé." if code == 0 else f"échec (code {code})."))
    with st.expander("Journal du calcul", expanded=code != 0):
        st.code(sortie[-20000:] or "(vide)", language="text")
