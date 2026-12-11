import json
from pathlib import Path

TEMPLATE = (Path(__file__).resolve().parents[1]
            / "data" / "contracts" / "data_contracts_template.json")


def _load():
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def test_template_has_core_sections():
    d = _load()
    assert "sources" in d and d["sources"]
    assert "datasets" in d and d["datasets"]
    src_ids = {s["source_id"] for s in d["sources"]}
    assert {"crda", "dgf", "ins_rgph2024", "worldpop", "osm", "la_poste"} <= src_ids


def test_required_team_datasets_present():
    d = _load()
    for name in ("producer_registry", "harvest_zone_params", "candidate_sites",
                 "declared_offers", "group_orders", "transport_quotes",
                 "vehicle_fleet", "cost_parameters", "scenario_probabilities",
                 "seasonal_profile", "penetration_profile"):
        assert name in d["datasets"], name


def test_placeholders_are_flagged():
    d = _load()
    for name, ds in d["datasets"].items():
        if ds.get("placeholder"):
            has_shape = ("fields" in ds and any(
                "example_value" in f for f in ds["fields"])) or "parameters" in ds
            assert has_shape, f"{name} is placeholder but has no example shape"


def test_real_postal_tariff_not_placeholder():
    d = _load()
    postal = d["datasets"]["postal_tariff"]
    assert postal["placeholder"] is False
    fixed = next(f for f in postal["fields"] if f["name"] == "fixed_tariff_tnd")
    assert fixed["example_value"] == 4.3
