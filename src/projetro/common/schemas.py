"""Canonical exchange-table and contract-file schemas.

Mirrors maths reference §9.2 (exchange tables) and docs/DATA_SOURCES_AND_FORMATS.md §4
(contract files the team supplies). Used by validation + fail-loud loaders.
"""

from __future__ import annotations

# --- §9.2 canonical exchange tables: primary key + required fields -----------
CANONICAL_EXCHANGE: dict[str, dict] = {
    "hubs": {
        "primary_key": ("hub_id",),
        "required": {
            "hub_id": "string", "build_option": "string", "open": "int",
            "inbound_capacity_kg_per_period": "float", "storage_capacity_m3": "float",
            "processing_capacity_kg_per_week": "float",
        },
    },
    "producer_assignment": {
        "primary_key": ("producer_id", "scenario_id"),
        "required": {
            "producer_id": "string", "scenario_id": "string", "block_id": "string",
            "hub_id": "string", "harvest_zone_id": "string",
            "post_eligible": "int", "assigned_channel": "string",
        },
    },
    "supply_forecast_m1": {
        "primary_key": ("scenario_id", "block_id", "product_id", "m1_period_id"),
        "required": {
            "scenario_id": "string", "block_id": "string", "product_id": "string",
            "m1_period_id": "string", "supply_kg": "float", "natural_quota_kg": "float",
        },
    },
    "supply_forecast_weekly": {
        "primary_key": ("scenario_id", "block_id", "product_id", "week_id"),
        "required": {
            "scenario_id": "string", "block_id": "string", "product_id": "string",
            "week_id": "string", "weekly_supply_kg": "float", "weekly_quota_kg": "float",
        },
    },
    "demand_forecast_weekly": {
        "primary_key": ("scenario_id", "zone_id", "product_id", "week_id"),
        "required": {
            "scenario_id": "string", "zone_id": "string", "product_id": "string",
            "week_id": "string", "demand_kg": "float", "contract_demand_kg": "float",
        },
    },
    "group_order_allocations": {
        "primary_key": ("order_id", "producer_id", "week_id"),
        "required": {
            "order_id": "string", "producer_id": "string", "week_id": "string",
            "product_id": "string", "destination_zone_id": "string",
            "allocation_kg": "float", "deadline": "string", "hub_id": "string",
        },
    },
    "inventory_state_weekly": {
        "primary_key": ("hub_id", "product_id", "week_id"),
        "required": {
            "hub_id": "string", "product_id": "string", "week_id": "string",
            "opening_kg": "float", "received_kg": "float", "reserved_kg": "float",
            "available_kg": "float", "dispatched_kg": "float", "closing_kg": "float",
            "near_expiry_kg": "float", "expiry_kg": "float",
        },
    },
    "commercial_options_weekly": {
        "primary_key": ("zone_id", "product_id", "week_id"),
        "required": {
            "zone_id": "string", "product_id": "string", "week_id": "string",
            "selected_fee_tnd": "float", "delay_days": "float",
            "commission_rate": "float", "discount_rate": "float",
            "expected_demand_kg": "float",
        },
    },
    "weekly_flows": {
        "primary_key": ("order_id", "week_id", "route_option_id"),
        "required": {
            "order_id": "string", "week_id": "string", "route_option_id": "string",
            "flow_kg": "float", "route_legs": "string", "channel_usage": "string",
            "estimated_tnd_per_kg": "float", "deadline": "string",
        },
    },
    "routing_tasks": {
        "primary_key": ("task_id",),
        "required": {
            "task_id": "string", "hub_id": "string", "road_node_id": "string",
            "task_type": "string", "quantity_kg": "float", "service_time_h": "float",
            "time_window_start_h": "float", "time_window_end_h": "float",
            "vehicle_restrictions": "string",
        },
    },
    "vehicle_routes": {
        "primary_key": ("run_id", "route_id"),
        "required": {
            "run_id": "string", "route_id": "string", "vehicle_id": "string",
            "ordered_stop_ids": "string", "ordered_road_edge_ids": "string",
            "distance_km": "float", "duration_h": "float", "climb_m": "float",
            "load_profile_kg": "string", "actual_cost_tnd": "float",
        },
    },
}

# --- §4 contract files the team supplies (exact CSV headers) ------------------
CONTRACT_HEADERS: dict[str, tuple[str, ...]] = {
    "producer_registry.csv": (
        "producer_id", "block_id", "governorate", "delegation", "imada_sector",
        "lat", "lon", "harvest_zone_id", "is_active", "registered_year", "notes",
    ),
    "harvest_zone_params.csv": (
        "harvest_zone_id", "product_id", "m1_period_id", "species_area_ha",
        "sustainable_yield_kg_per_ha", "accessible_share", "rotation_share",
        "protected_flag", "climate_factor", "burn_share", "source", "date",
    ),
    "candidate_sites.csv": (
        "hub_id", "lat", "lon", "build_option", "existing_building_area_m2",
        "land_cost_tnd", "building_unit_cost_tnd_per_m2", "water_availability",
        "dist_to_oued_m", "slope_pct_p90", "land_cover_class", "protected_flag",
        "dist_to_road_m", "access_work_cost_tnd", "electricity_connection_cost_tnd",
        "source", "date",
    ),
    "declared_offers.csv": (
        "producer_id", "product_id", "week_id", "offer_kg", "grade", "pool",
        "source", "date",
    ),
    "group_orders.csv": (
        "order_id", "product_id", "zone_id", "quantity_kg", "deadline_week_id",
        "min_grade", "order_price_tnd_per_kg", "source", "date",
    ),
    "buyer_contract_demand.csv": (
        "zone_id", "product_id", "m1_period_id", "contract_demand_kg", "source", "date",
    ),
    "transport_quotes.csv": (
        "origin_id", "destination_id", "mode", "road_cost_rate_tnd_per_kg_km",
        "fixed_trip_cost_tnd", "source", "date",
    ),
    "vehicle_fleet.csv": (
        "vehicle_id", "hub_id", "vehicle_class", "payload_kg", "shift_start",
        "shift_end", "fixed_cost_tnd_per_day", "fuel_rate_l_per_km", "load_factor",
        "source", "date",
    ),
    "postal_tariff.csv": (
        "service", "origin_zone", "destination_zone", "weight_band_min_kg",
        "weight_band_max_kg", "fixed_tariff_tnd", "per_extra_kg_tnd", "max_weight_kg",
        "source_url", "date",
    ),
    "scenario_probabilities.csv": (
        "scenario_id", "description", "closure_severity", "hub_availability_json", "prob_s",
    ),
    "seasonal_profile.csv": (
        "product_id", "m1_period_id", "season_weight",
    ),
    "penetration_profile.csv": (
        "zone_id", "year", "pen_max", "p_d", "q_d", "gamma", "current_pen",
    ),
    "commercial_pricing.csv": (
        "zone_id", "product_id", "week_id", "option_o", "delay_days", "fee_tnd",
        "commission_level", "discount_level", "demand_kg", "capacity_kg",
        "c_log_tnd", "kg_per_order_p", "price_tnd_per_kg",
    ),
    "expiry_inputs.csv": (
        "product_id", "week_id", "near_expiry_kg_E", "expiry_penalty_psi",
    ),
}
