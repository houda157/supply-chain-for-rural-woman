import pandas as pd
import pytest

from projetro.common import validation as v
from projetro.common.config import DataConfig
from projetro.common.io import MissingDataError, load_contract_csv
from projetro.common.schemas import CANONICAL_EXCHANGE, CONTRACT_HEADERS


def test_exchange_registry_has_core_tables():
    for table in (
        "hubs", "producer_assignment", "supply_forecast_m1",
        "supply_forecast_weekly", "demand_forecast_weekly",
        "group_order_allocations", "inventory_state_weekly",
        "commercial_options_weekly", "weekly_flows", "routing_tasks",
        "vehicle_routes",
    ):
        assert table in CANONICAL_EXCHANGE
        assert CANONICAL_EXCHANGE[table]["primary_key"]
        assert CANONICAL_EXCHANGE[table]["required"]


def test_contract_headers_present():
    for name in ("producer_registry.csv", "group_orders.csv", "postal_tariff.csv"):
        assert name in CONTRACT_HEADERS


def test_check_probabilities():
    v.check_probabilities([0.5, 0.3, 0.2])
    with pytest.raises(v.ValidationError):
        v.check_probabilities([0.5, 0.6])
    with pytest.raises(v.ValidationError):
        v.check_probabilities([1.2, -0.2])


def test_sum_to_one_and_nonneg():
    df = pd.DataFrame({
        "product_id": ["a", "a", "b", "b"],
        "t": ["t1", "t2", "t1", "t2"],
        "w": [0.4, 0.6, 0.5, 0.5],
    })
    v.check_sum_to_one(df, ["product_id"], "w")
    v.ensure_nonneg(df, ["w"])
    with pytest.raises(v.ValidationError):
        v.ensure_nonneg(pd.DataFrame({"w": [-1]}), ["w"])


def test_leq():
    v.check_leq(pd.DataFrame({"a": [1, 2], "b": [3, 2]}), "a", "b")
    with pytest.raises(v.ValidationError):
        v.check_leq(pd.DataFrame({"a": [5], "b": [3]}), "a", "b")


def test_objective_tolerance():
    v.check_objective_tolerance(100.0, 100.0)
    with pytest.raises(v.ValidationError):
        v.check_objective_tolerance(101.0, 100.0, tol=1e-3)


def test_load_missing_contract_fails_loud(tmp_path):
    cfg = DataConfig(
        data_root=tmp_path, contracts_dir=tmp_path,
        processed_dir=tmp_path, scenarios_dir=tmp_path,
    )
    with pytest.raises(MissingDataError, match="group_orders.csv"):
        load_contract_csv(cfg, "group_orders.csv")
