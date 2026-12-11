"""Canonical <-> vault bridge: params, weeks, M2 contracts/outputs (no guessing)."""
import pandas as pd
import pytest

from projetro.common.bridge import (
    WeekMap,
    canonical_allocations_to_vault,
    canonical_offers_to_vault,
    canonical_orders_to_vault,
    canonical_params_to_vault_rows,
    vault_affectations_to_canonical,
    vault_params_to_canonical,
)


def test_params_weighted_round_trip():
    rows, warns = canonical_params_to_vault_rows({
        "s_max": 0.40, "unserved_penalty_tnd_per_kg": 5.0,
        "mode": "weighted", "lam_eq": 2.5})
    assert warns == []
    d = {r["cle"]: float(r["valeur"]) for r in rows}
    assert d["s_max"] == 0.40 and d["penalite_non_servi_dt_kg"] == 5.0
    assert d["lambda_equite_dt"] == 2.5 and d["alpha_max"] == 1.0
    back, warns2 = vault_params_to_canonical(rows)
    assert back["mode"] == "weighted" and back["lam_eq"] == 2.5
    assert back["s_max"] == 0.40 and warns2 == []


def test_params_lexicographic_warns_and_zeroes_lambda():
    rows, warns = canonical_params_to_vault_rows({"mode": "lexicographic"})
    d = {r["cle"]: float(r["valeur"]) for r in rows}
    assert d["lambda_equite_dt"] == 0.0
    assert any("lexicographic" in w for w in warns)
    back, _ = vault_params_to_canonical({"s_max": 0.6, "alpha_max": 0.5})
    assert back["mode"] == "lexicographic" and back["s_max"] == 0.6
    assert back["alpha_max"] == 0.5


def test_weekmap_strict():
    wm = WeekMap.from_ordered(["2026-W01", "2026-W02"])
    assert wm.to_semaine("2026-W02") == 2 and wm.to_week(1) == "2026-W01"
    with pytest.raises(KeyError):
        wm.to_semaine("2026-W09")  # never guessed
    with pytest.raises(ValueError):
        WeekMap({"semaine1": 1})
    with pytest.raises(ValueError):
        WeekMap({"2026-W01": 1, "2026-W02": 1})


def test_offers_and_orders_conversion():
    wm = WeekMap.from_ordered(["2026-W01"])
    offers = pd.DataFrame([
        {"producer_id": "P1", "product_id": "FIG", "week_id": "2026-W01",
         "offer_kg": 100.0, "grade": "A", "pool": "shared"},
        {"producer_id": "P2", "product_id": "FIG", "week_id": "2026-W01",
         "offer_kg": 50.0, "grade": "A", "pool": "M3"},
    ])
    out = canonical_offers_to_vault(offers, wm)
    assert list(out.columns) == ["productrice_id", "produit_id", "semaine", "kg_declares"]
    assert len(out) == 1 and out.iloc[0]["productrice_id"] == "P1"  # M3 pool excluded

    orders = pd.DataFrame([{
        "order_id": "C1", "product_id": "FIG", "zone_id": "Z1",
        "quantity_kg": 80.0, "deadline_week_id": "2026-W01", "min_grade": "B"}])
    with pytest.raises(ValueError, match="client"):
        canonical_orders_to_vault(orders, wm, client_by_order={}, delay_by_order={})
    with pytest.raises(ValueError, match="grade_rank"):
        canonical_orders_to_vault(orders, wm, client_by_order={"C1": "CL1"},
                                  delay_by_order={"C1": 3})  # "B" needs a rank map
    conv = canonical_orders_to_vault(
        orders, wm, client_by_order={"C1": "CL1"}, delay_by_order={"C1": 3},
        grade_rank={"A": 3, "B": 2, "C": 1})
    assert conv.iloc[0]["commande_id"] == "C1" and conv.iloc[0]["semaine"] == 1
    assert conv.iloc[0]["grade_min"] == 2


def test_allocations_round_trip_and_stock_skip():
    wm = WeekMap.from_ordered(["2026-W01", "2026-W02"])
    allocs = [{"producer_id": "P1", "order_id": "C1", "product_id": "FIG",
               "week_id": "2026-W02", "allocated_kg": 12.5}]
    vault = canonical_allocations_to_vault(allocs, wm, {"P1": "H01"})
    assert vault.iloc[0]["semaine"] == 2 and vault.iloc[0]["hub_source_id"] == "H01"
    back, warns = vault_affectations_to_canonical(vault, wm)
    assert back[0]["week_id"] == "2026-W02" and back[0]["allocated_kg"] == 12.5

    mixed = pd.concat([vault, pd.DataFrame([{
        "semaine": 1, "commande_id": "C9", "source_type": "stock",
        "source_id": "H01", "hub_source_id": "H01", "produit_id": "FIG",
        "classe_age": 3, "quantite_kg": 5.0}])], ignore_index=True)
    back2, warns2 = vault_affectations_to_canonical(mixed, wm)
    assert len(back2) == 1 and any("stock" in w for w in warns2)
