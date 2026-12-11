"""
Tests de validation de M4 sur un jeu jouet (2 hubs, 2 productrices, 2 clients, 3 produits).

    python -m pytest test_m4.py

Les fichiers d'entrée de M2, M3, R2 et M1 sont fabriqués à la main, au format exact du
Catalogue des fichiers.
"""
from __future__ import annotations

import pandas as pd
import pytest

from m4_flux_canaux import run_M4

DAYS = "1;2;3;4;5;6"
NAV_DELAY = 1  # jours
# commande : (id, client, zone, produit, kg, j0, delai_max)
CMD1 = ("CMD00001", "C0001", "Z01", "PR02", 50, 1, 4)   # P001/H01 -> client du hub H01
CMD2 = ("CMD00002", "C0002", "Z02", "PR03", 40, 1, 5)   # P001/H01 -> client du hub H02


def build(d, orders=(CMD1,), deposits=(), canal_cap=500.0, veh_cap=100.0, trait_cap=1000.0,
          interdits=(), poste_cap=None, corriges=(), p001_days=DAYS):
    """Écrit toutes les entrées de la semaine 1 dans d. `orders` : commandes servies par la
    productrice P001 (hub H01)."""
    def w(name, cols, rows):
        pd.DataFrame(rows, columns=cols).to_csv(d / name, index=False)

    w("parametres.csv", ["cle", "valeur", "unite", "utilise_par"], [
        ("jours_ouvres", 6, "jours", "tous"), ("delai_hub_jours", 1, "jours", "M4"),
        ("cout_manutention_hub_dt_kg", 0.1, "DT/kg", "M4"),
        ("penalite_non_servi_dt_kg", 50, "DT/kg", "M4")])
    w("produits.csv", ["produit_id", "categorie"],
      [("PR01", "frais"), ("PR02", "seche"), ("PR03", "fini")])
    pts = [("P001", "productrice"), ("P002", "productrice"), ("H01", "hub"), ("H02", "hub"),
           ("C0001", "client"), ("C0002", "client")]
    w("points.csv", ["point_id", "type_point", "jours_disponibles"], [(p, t, p001_days if p == "P001" else DAYS) for p, t in pts])
    w("hubs.csv", ["hub_id", "capacite_traitement_kg_semaine"], [("H01", trait_cap), ("H02", trait_cap)])
    w("affectation_productrices.csv", ["productrice_id", "hub_id"], [("P001", "H01"), ("P002", "H02")])
    w("affectation_zones.csv", ["zone_id", "hub_id"], [("Z01", "H01"), ("Z02", "H02")])
    w("flotte.csv", ["vehicule_id", "hub_id", "type_vehicule", "capacite_kg", "disponible"],
      [("V01", "H01", "camionnette", veh_cap, 1), ("V02", "H02", "camionnette", veh_cap, 1),
       ("V03", "H01", "location", 999, 1)])
    pc = canal_cap if poste_cap is None else poste_cap
    w("canaux.csv", ["canal_id", "cout_fixe_dt", "cout_dt_kg_km", "capacite_kg_semaine", "delai_jours",
                     "poids_max_kg", "frais_autorise", "vers_client", "entre_hubs"],
      [("POSTE", 5, 0.001, pc, 3, 30, 0, 1, 0), ("TRANSP", 20, 0.002, canal_cap, 2, "", 1, 1, 0),
       ("LOUAGE", 10, 0.001, canal_cap, 1, "", 1, 0, 1)])
    mat = []
    for a in ("H01", "H02"):
        for b in ("P001", "P002", "H01", "H02", "C0001", "C0002"):
            if a != b:
                mat.append((a, b, "camionnette", 50 if b.startswith("H") else 10, 1))
    w("matrices.csv", ["from_id", "to_id", "type_vehicule", "km", "accessible"], mat)
    w("couts_collecte.csv", ["semaine", "productrice_id", "hub_id", "cout_dt_kg"],
      [(1, "P001", "H01", 1.0), (1, "P002", "H02", 1.0)])
    w("couts_livraison.csv", ["semaine", "hub_id", "zone_id", "cout_dt_kg"],
      [(1, "H01", "Z01", 2.0), (1, "H02", "Z02", 2.0)])
    w("couts_navette.csv", ["semaine", "hub_origine_id", "hub_destination_id", "cout_dt_kg", "delai_jours"],
      [(1, "H01", "H02", 1.5, NAV_DELAY), (1, "H02", "H01", 1.5, NAV_DELAY)])
    w("commandes.csv", ["commande_id", "client_id", "zone_id", "produit_id", "quantite_kg", "semaine",
                        "jour_commande", "delai_max_jours"],
      [(o[0], o[1], o[2], o[3], o[4], 1, o[5], o[6]) for o in orders])
    w("affectations_M2.csv", ["semaine", "commande_id", "source_type", "source_id", "hub_source_id",
                              "produit_id", "classe_age", "quantite_kg"],
      [(1, o[0], "productrice", "P001", "H01", o[3], "", o[4]) for o in orders])
    w("transferts_M3.csv", ["semaine", "productrice_id", "hub_id", "produit_id", "quantite_kg"],
      [(1, p, h, pr, q) for p, h, pr, q in deposits])
    w("interdits_flotte.csv", ["semaine", "commande_id", "type_arret", "point_id", "produit_id"],
      [(1, *i) for i in interdits])
    w("couts_corriges.csv", ["semaine", "type_cout", "hub_id", "element_id", "cout_dt_kg"],
      [(1, *c) for c in corriges])


def load(d, name):
    df = pd.read_csv(d / name, dtype=str, keep_default_na=False)
    for c in ("quantite_kg", "kg_non_servis", "cout_dt", "valeur_dt_kg", "valeur"):
        if c in df:
            df[c] = df[c].astype(float)
    return df


def kpi(d, ind, el=""):
    k = load(d, "kpi_M4.csv")
    return k[(k.indicateur == ind) & (k.element_id == el)].valeur.iloc[0]


def check_invariants(d, orders, deposits=()):
    """Tests 1, 2 (conservation, capacités) et 3 (fenêtres) génériques."""
    pts, tro = load(d, "points_M4.csv"), load(d, "troncons_M4.csv")
    ce, ns = load(d, "canaux_externes.csv"), load(d, "non_servis_M4.csv")
    # 2. capacités
    for _, r in load(d, "kpi_M4.csv").iterrows():
        if r.indicateur.startswith("utilisation"):
            assert float(r.valeur) <= 1 + 1e-6, r.to_dict()
    # 3. fenêtres
    assert (pts.jour_min.astype(int) <= pts.jour_max.astype(int)).all()
    # somme des tronçons = ligne
    s = tro.groupby("ligne_id").quantite_kg.sum()
    for _, r in pts.iterrows():
        assert s[r.ligne_id] == pytest.approx(r.quantite_kg)
    # 1. conservation : kg sortis (livraison/dépôt collecté/canal) + non servis = kg d'entrée
    for o in orders:
        cid, q = o[0], o[4]
        served = tro[(tro.commande_id == cid) & (tro.type_arret == "livraison")].quantite_kg.sum()
        by_canal_end = ce[ce.commande_id == cid]
        # un kg part soit par livraison flotte, soit par un canal vers le client (hors louage)
        ext = by_canal_end[by_canal_end.canal_id != "LOUAGE"].quantite_kg.sum()
        lost = ns[ns.commande_id == cid].kg_non_servis.sum()
        assert served + ext + lost == pytest.approx(q), cid
    for p, h, pr, q in deposits:
        cid = f"DEPOT-{p}-{pr}"
        got = tro[(tro.commande_id == cid) & (tro.type_arret == "collecte")].quantite_kg.sum()
        assert got + ns[ns.commande_id == cid].kg_non_servis.sum() == pytest.approx(q)


def test_cheapest_path_then_capacity_switch_and_shadow_price(tmp_path):
    # POSTE : n=2 envois, 5*2/50 + .001*10 + 1.1 = 1.31 ; TRANSP : 20/50 + .02 + 1.1 = 1.52 ;
    # flotte : 1 + .1 + 2 = 3.1  -> tout par la poste.
    build(tmp_path)
    run_M4(1, tmp_path)
    ce = load(tmp_path, "canaux_externes.csv")
    assert list(ce.canal_id) == ["POSTE"] and ce.quantite_kg.iloc[0] == pytest.approx(50)
    assert kpi(tmp_path, "cout_estime_total") == pytest.approx(1.31 * 50)
    check_invariants(tmp_path, [CMD1])

    # capacité de la poste réduite à 20 kg : 20 kg poste + 30 kg transporteur
    build(tmp_path, poste_cap=20)
    run_M4(1, tmp_path)
    ce = load(tmp_path, "canaux_externes.csv").set_index("canal_id")
    assert ce.quantite_kg["POSTE"] == pytest.approx(20) and ce.quantite_kg["TRANSP"] == pytest.approx(30)
    c20 = kpi(tmp_path, "cout_estime_total")
    assert c20 == pytest.approx(1.31 * 20 + 1.52 * 30)
    po = load(tmp_path, "prix_ombre.csv")
    price = po[(po.contrainte == "canal") & (po.element_id == "POSTE")].valeur_dt_kg.iloc[0]
    assert price == pytest.approx(1.52 - 1.31)

    # 5. prix d'ombre : +1 kg de capacité baisse le coût d'environ le prix d'ombre
    build(tmp_path, poste_cap=21)
    run_M4(1, tmp_path)
    assert c20 - kpi(tmp_path, "cout_estime_total") == pytest.approx(price)

    # canaux saturés à 0 : bascule sur la flotte propre (3.1 DT/kg)
    build(tmp_path, canal_cap=0)
    run_M4(1, tmp_path)
    assert load(tmp_path, "canaux_externes.csv").empty
    assert kpi(tmp_path, "cout_estime_total") == pytest.approx(3.1 * 50)
    assert set(load(tmp_path, "points_M4.csv").type_arret) == {"collecte", "livraison"}


def test_fleet_multihub_windows_and_deposit(tmp_path):
    dep = [("P002", "H02", "PR02", 30)]
    build(tmp_path, orders=(CMD1, CMD2), deposits=dep, canal_cap=0)
    run_M4(1, tmp_path)
    check_invariants(tmp_path, [CMD1, CMD2], dep)
    pts, tro = load(tmp_path, "points_M4.csv"), load(tmp_path, "troncons_M4.csv")
    assert set(pts.type_arret) == {"collecte", "livraison", "navette"}
    nav = pts[pts.type_arret == "navette"].iloc[0]
    assert (nav.point_id, nav.hub_id) == ("H02", "H01")
    dp = pts[pts.commande_ids.str.contains("DEPOT-P002-PR02")].iloc[0]
    assert (dp.jour_min, dp.jour_max, dp.type_arret, dp.hub_id) == ("1", "6", "collecte", "H02")

    # 3. ordre et délais de CMD00002 : jour_max + délai qui suit <= jour_min suivant
    ids = tro[tro.commande_id == "CMD00002"].set_index("type_arret").ligne_id
    w = {t: pts[pts.ligne_id == ids[t]].iloc[0] for t in ("collecte", "navette", "livraison")}
    assert int(w["collecte"].jour_max) + 1 <= int(w["navette"].jour_min)
    assert int(w["navette"].jour_max) + NAV_DELAY + 1 <= int(w["livraison"].jour_min)
    assert int(w["livraison"].jour_max) <= CMD2[5] + CMD2[6]


def test_fleet_capacity_counts_collect_and_delivery(tmp_path):
    # K^fl(H01) = 6 * 10 = 60 ; un kg collecté puis livré par H01 compte 2 -> 30 kg max
    build(tmp_path, veh_cap=10, canal_cap=0)
    run_M4(1, tmp_path)
    tro = load(tmp_path, "troncons_M4.csv")
    assert tro[tro.type_arret == "livraison"].quantite_kg.sum() == pytest.approx(30)
    ns = load(tmp_path, "non_servis_M4.csv")
    assert ns.kg_non_servis.iloc[0] == pytest.approx(20) and ns.raison.iloc[0] == "capacite"
    assert kpi(tmp_path, "utilisation_flotte", "H01") == pytest.approx(1.0)
    check_invariants(tmp_path, [CMD1])


def test_processing_capacity(tmp_path):
    build(tmp_path, trait_cap=25, canal_cap=0)
    run_M4(1, tmp_path)
    assert load(tmp_path, "troncons_M4.csv").query("type_arret == 'collecte'").quantite_kg.sum() \
        == pytest.approx(25)
    assert kpi(tmp_path, "utilisation_traitement", "H01") == pytest.approx(1.0)


def test_fresh_plant_never_by_poste(tmp_path):
    fresh = ("CMD00001", "C0001", "Z01", "PR01", 50, 1, 4)
    build(tmp_path, orders=(fresh,))
    run_M4(1, tmp_path)
    ce = load(tmp_path, "canaux_externes.csv")
    assert "POSTE" not in set(ce.canal_id) and set(ce.canal_id) == {"TRANSP"}
    assert load(tmp_path, "points_M4.csv").plante_fraiche.iloc[0] == "1"


def test_r3_loop_forbidden_stop(tmp_path):
    ban = [("CMD00001", "livraison", "C0001", "PR02")]
    build(tmp_path, interdits=ban, canal_cap=0)  # plus de canal : flux perdu
    run_M4(1, tmp_path)
    ns = load(tmp_path, "non_servis_M4.csv")
    assert ns.kg_non_servis.iloc[0] == pytest.approx(50) and ns.raison.iloc[0] == "capacite"  # canaux admissibles mais pleins
    assert load(tmp_path, "points_M4.csv").empty

    build(tmp_path, interdits=ban)  # canaux ouverts : le flux passe par un canal externe
    run_M4(1, tmp_path)
    assert load(tmp_path, "non_servis_M4.csv").empty
    assert load(tmp_path, "canaux_externes.csv").quantite_kg.sum() == pytest.approx(50)
    assert "livraison" not in set(load(tmp_path, "points_M4.csv").type_arret)


def test_collecte_impossible_only_this_flow(tmp_path):
    other = ("CMD00002", "C0001", "Z01", "PR03", 10, 1, 4)
    build(tmp_path, orders=(CMD1, other), canal_cap=0,
          interdits=[("CMD00001", "collecte", "P001", "PR02")])
    run_M4(1, tmp_path)
    ns = load(tmp_path, "non_servis_M4.csv")
    assert list(ns.commande_id) == ["CMD00001"] and ns.raison.iloc[0] == "collecte_impossible"
    assert load(tmp_path, "troncons_M4.csv").commande_id.unique().tolist() == ["CMD00002"]


def test_too_slow_is_delai(tmp_path):
    build(tmp_path, orders=(("CMD00001", "C0001", "Z01", "PR02", 50, 1, 0),))
    run_M4(1, tmp_path)
    assert load(tmp_path, "non_servis_M4.csv").raison.iloc[0] == "delai"


def test_greedy_grouping_and_idempotent_rewrite(tmp_path):
    # deux commandes même produit/client/hub : une seule ligne de livraison, quantités sommées
    a = ("CMD00001", "C0001", "Z01", "PR02", 20, 1, 4)
    b = ("CMD00002", "C0001", "Z01", "PR02", 30, 1, 4)
    build(tmp_path, orders=(a, b), canal_cap=0)
    run_M4(1, tmp_path)
    run_M4(1, tmp_path)  # relancer ne duplique pas les lignes de la semaine
    pts = load(tmp_path, "points_M4.csv")
    liv = pts[pts.type_arret == "livraison"]
    assert len(liv) == 1 and liv.quantite_kg.iloc[0] == pytest.approx(50)
    assert liv.commande_ids.iloc[0] == "CMD00001;CMD00002"
    assert pts.ligne_id.is_unique
    check_invariants(tmp_path, [a, b])


def test_corrected_cost_changes_choice(tmp_path):
    # coût réel de livraison très bas : la flotte (1 + .1 + .1 = 1.2) bat la poste (1.31)
    build(tmp_path, corriges=[("livraison", "H01", "Z01", 0.1)])
    run_M4(1, tmp_path)
    assert load(tmp_path, "canaux_externes.csv").empty
    assert kpi(tmp_path, "cout_estime_total") == pytest.approx(1.2 * 50)


def test_grouped_window_keeps_an_available_day(tmp_path):
    # P001 n'est visitable que les jours 1, 3, 5 : l'intersection de deux fenêtres qui contiennent
    # chacune un jour disponible peut n'en contenir aucun (ex. [3,4] ∩ [4,5]) -> pas de regroupement.
    orders = tuple((f"CMD{i:05d}", "C0001", "Z01", "PR02", 5, j0, dm)
                   for i, (j0, dm) in enumerate([(1, 3), (2, 3), (2, 4), (3, 2), (1, 5), (3, 3), (2, 2)], 1))
    build(tmp_path, orders=orders, canal_cap=0, p001_days="1;3;5")
    run_M4(1, tmp_path)
    pts = load(tmp_path, "points_M4.csv")
    col = pts[pts.point_id == "P001"]
    assert len(col) >= 1
    for _, r in col.iterrows():
        assert any(int(r.jour_min) <= d <= int(r.jour_max) for d in (1, 3, 5)), r.to_dict()
    check_invariants(tmp_path, list(orders))
