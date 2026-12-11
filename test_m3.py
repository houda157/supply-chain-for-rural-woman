"""
Tests de validation de M3 sur un jeu de données jouet (2 hubs, 4 productrices,
3 produits dont 1 frais non stockable, 8 semaines).

    python test_m3.py          (ou : pytest test_m3.py)

Les fichiers d'entrée de M2, R2 et M1 sont fabriqués à la main, au format exact
du Catalogue des fichiers.
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import pandas as pd

from m3_stock_tampon import run_M3

SEMAINES = range(1, 9)


def _params(horizon: int = 8) -> pd.DataFrame:
    rows = [
        ("horizon_M3_semaines", horizon, "semaines", "M3"),
        ("penalite_rupture_dt_kg", 6.0, "DT/kg", "M3"),
        ("penalite_stock_securite_dt_kg", 1.0, "DT/kg", "M3"),
        ("n_max_transferts_semaine", 2, "", "M3"),
        ("time_limit_s", 60, "s", "M1, M5"),
        ("mip_gap", 0.0, "0-1", "M1, M5"),
    ]
    return pd.DataFrame(rows, columns=["cle", "valeur", "unite", "utilise_par"])


def build_toy(d: Path, horizon: int = 8, cout_fixe: float = 50.0) -> None:
    d.mkdir(parents=True, exist_ok=True)

    pd.DataFrame([
        ("PR01", "Thym frais", "frais", 1, 0, 1, 0.0, 0.0, 0.0, 6, 5.0, 1.0),
        ("PR02", "Sauge sechee", "seche", 1, 1, 3, 0.05, 0.2, 8.0, 10, "", 1.0),
        ("PR03", "Miel", "fini", 1, 1, 4, 0.02, 0.1, 12.0, 5, "", 1.5),
    ], columns=["produit_id", "nom", "categorie", "kg_par_unite", "stockable",
                "duree_vie_semaines", "taux_perte_reception", "cout_stockage_dt_kg_semaine",
                "valeur_perte_dt_kg", "stock_securite_kg", "delai_max_frais_h",
                "coef_volume"]).to_csv(d / "produits.csv", index=False)
    # NB : colonnes inutiles à M3 omises (prix_catalogue_dt_kg...) : M3 ne les lit pas.

    pd.DataFrame([
        ("H01", "retrofit", 150, 1000, 1, 1, 1, cout_fixe),
        ("H02", "retrofit", 100, 1000, 1, 1, 1, 40.0),
    ], columns=["hub_id", "option_construction", "capacite_stockage_kg",
                "capacite_traitement_kg_semaine", "accepte_frais", "accepte_seche",
                "accepte_fini", "cout_fixe_transfert_dt"]).to_csv(d / "hubs.csv", index=False)

    pd.DataFrame([("P001", "H01"), ("P002", "H01"), ("P003", "H02"), ("P004", "H02")],
                 columns=["productrice_id", "hub_id"]).to_csv(
        d / "affectation_productrices.csv", index=False)
    pd.DataFrame([("Z01", "H01"), ("Z02", "H02")], columns=["zone_id", "hub_id"]).to_csv(
        d / "affectation_zones.csv", index=False)

    pd.DataFrame([
        ("P001", "productrice", "", "Z01", "F01"), ("P002", "productrice", "", "Z01", "F01"),
        ("P003", "productrice", "", "Z02", "F02"), ("P004", "productrice", "", "Z02", "F02"),
        ("C0001", "client", "particulier", "Z01", ""), ("C0002", "client", "labo", "Z02", ""),
    ], columns=["point_id", "type_point", "sous_type", "zone_id",
                "zone_cueillette_id"]).to_csv(d / "points.csv", index=False)

    # Offres : P001 a un gros surplus en semaine 1 puis une basse saison (stock utile)
    off = []
    for w in SEMAINES:
        off += [("P001", "PR02", w, 200 if w == 1 else 20), ("P001", "PR03", w, 40),
                ("P001", "PR01", w, 60), ("P002", "PR02", w, 30), ("P002", "PR03", w, 20),
                ("P003", "PR02", w, 50), ("P003", "PR03", w, 30), ("P004", "PR03", w, 10)]
    pd.DataFrame(off, columns=["productrice_id", "produit_id", "semaine", "kg_declares"]).to_csv(
        d / "offres.csv", index=False)

    dem = []
    for w in SEMAINES:
        dem += [("Z01", "PR02", w, 100), ("Z01", "PR03", w, 70), ("Z01", "PR01", w, 50),
                ("Z02", "PR02", w, 40), ("Z02", "PR03", w, 25)]
    dem_df = pd.DataFrame(dem, columns=["zone_id", "produit_id", "semaine", "kg"])
    dem_df.to_csv(d / "demande_base.csv", index=False)
    dem_df[dem_df.semaine == 1].to_csv(d / "demande_attendue.csv", index=False)

    pd.DataFrame([("GRP001", "C0002", "PR03", 20, 4, 3, 1)],
                 columns=["commande_id", "client_id", "produit_id", "quantite_kg", "semaine",
                          "delai_max_jours", "grade_min"]).to_csv(
        d / "commandes_groupees.csv", index=False)

    pd.DataFrame([(1, "P001", "H01", 1.5), (1, "P002", "H01", 2.0),
                  (1, "P003", "H02", 1.2), (1, "P004", "H02", 1.8)],
                 columns=["semaine", "productrice_id", "hub_id", "cout_dt_kg"]).to_csv(
        d / "couts_collecte.csv", index=False)

    # Sorties de M2 (semaine 1), faites à la main
    pd.DataFrame([(1, "P001", "PR02", 100), (1, "P001", "PR03", 10), (1, "P001", "PR01", 0),
                  (1, "P002", "PR02", 30), (1, "P002", "PR03", 20),
                  (1, "P003", "PR02", 10), (1, "P003", "PR03", 30), (1, "P004", "PR03", 10)],
                 columns=["semaine", "productrice_id", "produit_id", "kg_restant"]).to_csv(
        d / "offre_restante.csv", index=False)
    # Quota F01 / PR02 = 120 < 100 + 30 : le quota est actif
    pd.DataFrame([(1, "F01", "PR02", 120), (1, "F02", "PR02", 15)],
                 columns=["semaine", "zone_cueillette_id", "produit_id", "quota_restant_kg"]).to_csv(
        d / "quota_restant.csv", index=False)
    pd.DataFrame([(1, "CMD00001", "stock", "H01", "H01", "PR03", 3, 15),
                  (1, "CMD00002", "productrice", "P003", "H02", "PR02", "", 20)],
                 columns=["semaine", "commande_id", "source_type", "source_id", "hub_source_id",
                          "produit_id", "classe_age", "quantite_kg"]).to_csv(
        d / "affectations_M2.csv", index=False)

    pd.DataFrame([(1, "H01", "PR03", 1, 30), (1, "H01", "PR03", 3, 20), (1, "H01", "PR03", 4, 5),
                  (1, "H02", "PR02", 2, 12)],
                 columns=["semaine", "hub_id", "produit_id", "classe_age", "kg"]).to_csv(
        d / "stock_hubs.csv", index=False)

    _params(horizon).to_csv(d / "parametres.csv", index=False)


# ----------------------------------------------------------------------------
def _lire(d: Path, nom: str, semaine: int) -> pd.DataFrame:
    df = pd.read_csv(d / nom)
    return df[df["semaine"] == semaine]


def _dep(d: Path) -> float:
    return _lire(d, "transferts_M3.csv", 1)["quantite_kg"].sum()


def test_validation() -> None:
    tmp = Path(tempfile.mkdtemp())
    try:
        d = tmp / "data"
        build_toy(d)
        res = run_M3(1, d)
        print("Résumé :", {k: v for k, v in res.items() if k != "avertissements"})
        print("Avertissements :", res["avertissements"])

        tr = _lire(d, "transferts_M3.csv", 1)
        st = _lire(d, "stock_hubs.csv", 2)
        print("\nTransferts semaine 1 :\n", tr.to_string(index=False))
        print("\nStock début semaine 2 :\n", st.to_string(index=False))

        prod = pd.read_csv(d / "produits.csv").set_index("produit_id")
        hubs = pd.read_csv(d / "hubs.csv").set_index("hub_id")
        aff = pd.read_csv(d / "affectation_productrices.csv").set_index("productrice_id")["hub_id"]

        # Test 3 : aucun dépôt au-delà de l'offre restante ni du quota restant
        rest = _lire(d, "offre_restante.csv", 1).set_index(["productrice_id", "produit_id"])
        for r in tr.itertuples():
            assert r.quantite_kg <= rest.loc[(r.productrice_id, r.produit_id), "kg_restant"] + 1e-6
        assert tr[tr.produit_id == "PR02"].query("productrice_id in ['P001','P002']")[
            "quantite_kg"].sum() <= 120 + 1e-6, "quota F01 dépassé"
        assert "PR01" not in set(tr.produit_id), "une plante fraîche a été déposée"
        assert _dep(d) > 0, "le jeu de test doit provoquer un dépôt"

        # Test 2 : conservation du stock, classe par classe
        s0 = _lire(d, "stock_hubs.csv", 1).set_index(["hub_id", "produit_id", "classe_age"])["kg"]
        m2 = _lire(d, "affectations_M2.csv", 1).query("source_type == 'stock'")
        v = m2.groupby(["source_id", "produit_id", "classe_age"])["quantite_kg"].sum()
        v.index = v.index.set_levels(v.index.levels[2].astype(int), level=2)
        s1 = st.set_index(["hub_id", "produit_id", "classe_age"])["kg"]
        dep_hp = tr.assign(hub_id=tr.productrice_id.map(aff)).groupby(
            ["hub_id", "produit_id"])["quantite_kg"].sum()
        for h in hubs.index:
            for p in ("PR02", "PR03"):
                L, theta = int(prod.loc[p, "duree_vie_semaines"]), prod.loc[p, "taux_perte_reception"]
                got1 = s1.get((h, p, 1), 0.0)
                assert abs(got1 - (1 - theta) * dep_hp.get((h, p), 0.0)) < 1e-4, (h, p, "classe 1")
                for a in range(1, L):
                    attendu = max(0.0, s0.get((h, p, a), 0.0) - v.get((h, p, a), 0.0))
                    assert abs(s1.get((h, p, a + 1), 0.0) - attendu) < 1e-4, (h, p, a)

        # Test 4 : capacité de stockage (kg pondérés par coef_volume)
        for h in hubs.index:
            vol = sum(r.kg * prod.loc[r.produit_id, "coef_volume"] for r in st[st.hub_id == h].itertuples())
            assert vol <= hubs.loc[h, "capacite_stockage_kg"] + 1e-4, (h, vol)

        # Péremption : lignes cohérentes avec stock_hubs
        pe = _lire(d, "stock_peremption.csv", 2)
        for r in pe.itertuples():
            L = int(prod.loc[r.produit_id, "duree_vie_semaines"])
            att = st[(st.hub_id == r.hub_id) & (st.produit_id == r.produit_id) &
                     (st.classe_age >= L - 1)]["kg"].sum()
            assert abs(att - r.kg) < 1e-4

        # Rejeu : relancer la même semaine ne duplique aucune ligne
        run_M3(1, d)
        assert len(_lire(d, "transferts_M3.csv", 1)) == len(tr)
        assert len(_lire(d, "stock_hubs.csv", 2)) == len(st)
        assert len(_lire(d, "stock_hubs.csv", 1)) == 4, "les lignes de la semaine 1 (R2) sont intactes"

        # Test 5 : coût fixe énorme -> plus aucun dépôt
        d2 = tmp / "data_F"
        build_toy(d2, cout_fixe=1e7)
        pd.read_csv(d2 / "hubs.csv").assign(cout_fixe_transfert_dt=1e7).to_csv(d2 / "hubs.csv", index=False)
        run_M3(1, d2)
        assert _dep(d2) < 1e-6, "avec un coût fixe énorme, aucun dépôt n'est attendu"

        # Test 6 : sensibilité à l'horizon (les décisions de la semaine t doivent se stabiliser)
        print("\nDépôts de la semaine 1 selon l'horizon :")
        for H in (1, 2, 4, 8):
            dh = tmp / f"data_H{H}"
            build_toy(dh, horizon=H)
            r_ = run_M3(1, dh)
            print(f"  H = {H} : {_dep(dh):7.2f} kg déposés, objectif = {r_['objectif']:.2f}")

        print("\nTous les tests de validation de M3 sont passés.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    test_validation()
