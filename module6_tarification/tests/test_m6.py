"""Tests de validation de M6 (section 6 de la note M6 - Tarification)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from donnees_m6 import fabrique  # noqa: E402
from src.m6_tarification import run_M6  # noqa: E402

TOL = 1e-6


def _prix(d, type_prix):
    df = pd.read_csv(d / "prix_semaine.csv")
    df = df[(df["semaine"] == 2) & (df["type_prix"] == type_prix)]
    return dict(zip(df["element_id"], df["valeur"])), dict(zip(df["element_id"], df["niveau_id"]))


def _kpi(d, nom, element=None):
    k = pd.read_csv(d / "kpi_M6.csv", keep_default_na=False)
    k = k[k["indicateur"] == nom]
    if element is not None:
        k = k[k["element_id"] == element]
    return float(k["valeur"].iloc[0])


def test_0_semaine_inexistante(tmp_path):
    fabrique(tmp_path)
    assert run_M6(2, tmp_path) is None  # pas de semaine 3
    assert not (tmp_path / "prix_semaine.csv").exists()


def test_cout_reel_par_zone_et_zone_sans_commande(tmp_path):
    fabrique(tmp_path)
    r = run_M6(1, tmp_path)
    # Z01 : (6 + 3 + 4) / 3 commandes ; Z02 : (6 + 2 + 5) / 2 ; Z03 : moyenne des zones avec commandes
    assert r["c_z"]["Z01"] == pytest.approx(13 / 3)
    assert r["c_z"]["Z02"] == pytest.approx(13 / 2)
    assert r["c_z"]["Z03"] == pytest.approx((13 / 3 + 13 / 2) / 2)
    assert r["C_col"] == pytest.approx(20.0)


def test_1_equilibre_frais(tmp_path):
    fabrique(tmp_path)
    r = run_M6(1, tmp_path)
    recette = _kpi(tmp_path, "recette_frais_prevue")
    cout = sum(r["c_z"][z] * r["N"][z, o] for z, o in r["frais"].items())
    assert recette >= cout - 0.01
    assert _kpi(tmp_path, "deficit_frais") == 0


def test_1b_deficit_frais_ecrit_si_impossible(tmp_path):
    fabrique(tmp_path, frais_max=1)  # seuls NF1 (0) et aucun autre : coûts trop élevés
    r = run_M6(1, tmp_path)
    assert _kpi(tmp_path, "deficit_frais") > 0
    assert r["deficit_frais"] > 0


def test_2_ecart_entre_zones(tmp_path):
    fabrique(tmp_path, ecart=3)
    run_M6(1, tmp_path)
    valeurs, _ = _prix(tmp_path, "frais")
    assert max(valeurs.values()) - min(valeurs.values()) <= 3 + TOL
    # avec un écart plus serré, la contrainte reste respectée
    fabrique(tmp_path, ecart=0)
    run_M6(1, tmp_path)
    valeurs, _ = _prix(tmp_path, "frais")
    assert max(valeurs.values()) - min(valeurs.values()) <= TOL


def test_3_budget_et_remise_max(tmp_path):
    fabrique(tmp_path, budget=15, remise_max=0.10)
    run_M6(1, tmp_path)
    assert _kpi(tmp_path, "budget_promo_utilise") <= 15 + 0.01
    remises, _ = _prix(tmp_path, "remise")
    assert max(remises.values()) <= 0.10 + TOL


def test_4_peremption_declenche_une_remise(tmp_path):
    sans, avec = tmp_path / "sans", tmp_path / "avec"
    fabrique(sans, budget=100, remise_max=0.10, stock_peremption_pr02=0)
    fabrique(avec, budget=100, remise_max=0.10, stock_peremption_pr02=40)
    run_M6(1, sans)
    run_M6(1, avec)
    assert _prix(sans, "remise")[0]["PR02"] == 0
    assert _prix(avec, "remise")[0]["PR02"] > 0
    assert _kpi(avec, "kg_peremption_ecoules", "PR02") > 0


def test_5_commission_couvre_la_collecte(tmp_path):
    simple, double = tmp_path / "simple", tmp_path / "double"
    fabrique(simple, frais_fixes=10)
    fabrique(double, frais_fixes=10, cout_collecte_facteur=2.0)
    run_M6(1, simple)
    run_M6(1, double)
    assert _kpi(simple, "recette_commission_prevue") >= 20 + 10 - 0.01
    assert _kpi(double, "recette_commission_prevue") >= 40 + 10 - 0.01
    # doubler les coûts de collecte fait monter la commission
    assert sum(_prix(double, "commission")[0].values()) > sum(_prix(simple, "commission")[0].values())


def test_5b_deficit_commission_ecrit_si_impossible(tmp_path):
    fabrique(tmp_path, frais_fixes=1_000_000)
    run_M6(1, tmp_path)
    assert _kpi(tmp_path, "deficit_commission") > 0


def test_6_coherence_demande_attendue(tmp_path):
    # Cas général : demande attendue = base x coef frais x coef remise des niveaux choisis
    fabrique(tmp_path)
    run_M6(1, tmp_path)
    base = pd.read_csv(tmp_path / "demande_base.csv")
    base = base[base["semaine"] == 2]
    att = pd.read_csv(tmp_path / "demande_attendue.csv")
    att = att[att["semaine"] == 2].set_index(["zone_id", "produit_id"])["kg"]
    rf = pd.read_csv(tmp_path / "reponse_frais.csv").set_index(["zone_id", "niveau_frais_id"])["coef_demande"]
    rr = pd.read_csv(tmp_path / "reponse_remise.csv").set_index(["produit_id", "niveau_remise_id"])["coef_demande"]
    _, nf = _prix(tmp_path, "frais")
    _, nr = _prix(tmp_path, "remise")
    for b in base.itertuples():
        attendu = b.kg * rf[(b.zone_id, nf[b.zone_id])] * rr[(b.produit_id, nr[b.produit_id])]
        assert att[(b.zone_id, b.produit_id)] == pytest.approx(attendu, abs=1e-3)


def test_6b_niveaux_de_reference_partout(tmp_path):
    fabrique(tmp_path, seulement_reference=True)
    run_M6(1, tmp_path)
    base = pd.read_csv(tmp_path / "demande_base.csv")
    base = base[base["semaine"] == 2].set_index(["zone_id", "produit_id"])["kg"]
    att = pd.read_csv(tmp_path / "demande_attendue.csv")
    att = att[att["semaine"] == 2].set_index(["zone_id", "produit_id"])["kg"]
    assert (att - base).abs().max() < 1e-6


def test_7_relance_ne_duplique_pas_les_lignes(tmp_path):
    fabrique(tmp_path)
    run_M6(1, tmp_path)
    n1 = (len(pd.read_csv(tmp_path / "prix_semaine.csv")), len(pd.read_csv(tmp_path / "demande_attendue.csv")),
          len(pd.read_csv(tmp_path / "kpi_M6.csv")))
    run_M6(1, tmp_path)
    n2 = (len(pd.read_csv(tmp_path / "prix_semaine.csv")), len(pd.read_csv(tmp_path / "demande_attendue.csv")),
          len(pd.read_csv(tmp_path / "kpi_M6.csv")))
    assert n1 == n2


def test_8_ne_touche_pas_aux_autres_semaines(tmp_path):
    fabrique(tmp_path)
    pd.DataFrame([[1, "frais", "Z01", "NF3", 5.0]],
                 columns=["semaine", "type_prix", "element_id", "niveau_id", "valeur"]).to_csv(
        tmp_path / "prix_semaine.csv", index=False)
    run_M6(1, tmp_path)
    p = pd.read_csv(tmp_path / "prix_semaine.csv")
    assert (p["semaine"] == 1).sum() == 1