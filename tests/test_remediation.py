"""Unit, causal-allocation, action A-F, approval-cap, accounting, and audit tests for P1 Remediation."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, timedelta

import pytest

from src.config import ROOT_DIR, settings
from src.reasoning.provenance import EXPERIMENT_VERSION, SCHEMA_VERSION, load_audit_artifact
from src.reasoning.remediation import (
    ACTION_CODES,
    APPROVAL_LIMITS,
    IS_SAMPLE_BUSINESS_PARAMETERS,
    PARAMETER_SOURCE,
    SAMPLE_BUSINESS_PARAMETERS,
    SAMPLE_PARAMETERS_NOTICE,
    allocate_primary_day,
    classify_approval_authority,
    generate_action_options,
    get_test_interior_days,
    load_enriched_test_orders_by_day,
    run_147_day_remediation,
    solve_day_remediation,
)


@pytest.fixture
def public_data_available():
    prep_path = settings.artifacts_path / "data_prep_report.json"
    if not prep_path.exists():
        pytest.skip("Requires prepared DataCo artifacts")
    if json.loads(prep_path.read_text())["data_source"] != "kaggle_dataco_real_csv":
        pytest.skip("Requires public DataCo split")


def test_sample_business_parameters_disclosure():
    assert IS_SAMPLE_BUSINESS_PARAMETERS is True
    assert PARAMETER_SOURCE == "illustrative_tianjin_europe_sample"
    assert "illustrative" in SAMPLE_PARAMETERS_NOTICE.lower()
    assert SAMPLE_BUSINESS_PARAMETERS["is_sample_business_parameters"] is True
    assert SAMPLE_BUSINESS_PARAMETERS["parameter_source"] == PARAMETER_SOURCE
    assert SAMPLE_BUSINESS_PARAMETERS["lane"] == "CNTSN -> NLRTM/DEHAM"
    assert SAMPLE_BUSINESS_PARAMETERS["primary_slot_caps"] == {
        "Standard Class": 60,
        "Second Class": 35,
        "First Class": 35,
        "Same Day": 8,
    }
    assert SAMPLE_BUSINESS_PARAMETERS["primary_cbm_caps"] == {
        "Standard Class": 140.0,
        "Second Class": 80.0,
        "First Class": 80.0,
        "Same Day": 18.0,
    }
    assert len(SAMPLE_BUSINESS_PARAMETERS["actions"]) == 6


def test_enrichment_required_fields_and_causal_primary_allocation(public_data_available):
    days = get_test_interior_days()
    assert len(days) == 147
    assert days[0] == "2017-09-06"
    assert days[-1] == "2018-01-30"

    by_day = load_enriched_test_orders_by_day()
    total_orders = sum(len(v) for v in by_day.values())
    assert total_orders == 9766

    sample_day = days[0]
    orders = by_day[sample_day]
    required_fields = {
        "order_id",
        "order_date",
        "order_hour",
        "shipping_mode",
        "cbm",
        "gross_weight_kg",
        "chargeable_weight_kg",
        "buying_rate",
        "selling_rate",
        "baseline_gross_profit",
        "baseline_gross_margin_pct",
        "etd",
        "eta",
        "original_eta",
        "customer_priority",
        "carrier_capacity",
    }
    for o in orders[:10]:
        assert required_fields.issubset(o.keys())
        assert o["cbm"] >= 0.45
        assert o["chargeable_weight_kg"] >= o["gross_weight_kg"]
        assert o["selling_rate"] > o["buying_rate"] > 0.0
        assert o["customer_priority"] in {"P1_VIP", "P2_CORPORATE", "P3_STANDARD"}

    # Causality: permuting or inflating CBM of late-hour orders must NOT alter earlier-hour normal allocations
    norm_orig, _, _ = allocate_primary_day(orders)
    early_ids_orig = [o["order_id"] for o in norm_orig if o["order_hour"] <= 10]

    perturbed = [dict(o) for o in reversed(orders)]  # reversed input order must still sort by (hour, id)
    for o in perturbed:
        if o["order_hour"] > 10:
            o["cbm"] = 999.0
    norm_pert, _, _ = allocate_primary_day(perturbed)
    early_ids_pert = [o["order_id"] for o in norm_pert if o["order_hour"] <= 10]
    assert early_ids_orig == early_ids_pert


def test_all_six_actions_cost_eta_and_eligibility():
    base_order = {
        "order_id": "ORD-TEST-001",
        "order_date": "2017-10-15 10:00:00",
        "day": "2017-10-15",
        "order_hour": 10,
        "shipping_mode": "Second Class",
        "scheduled_days": 2,
        "market": "Europe",
        "order_region": "Western Europe",
        "category_name": "Fishing",
        "customer_segment": "Corporate",
        "quantity": 2,
        "item_count": 2,
        "sales_usd": 650.0,
        "cbm": 1.6,
        "gross_weight_kg": 368.0,
        "chargeable_weight_kg": 368.0,
        "ocean_revenue_ton": 1.6,
        "buying_rate": 325.0,
        "selling_rate": 417.75,
        "baseline_gross_profit": 92.75,
        "baseline_gross_margin_pct": 22.2,
        "etd": "2017-10-16",
        "eta": "2017-11-11",
        "original_eta": "2017-11-11",
        "promised_transit_days": 26,
        "customer_priority": "P1_VIP",
        "base_delay_risk": 0.81,
    }
    opts = {opt["action_code"]: opt for opt in generate_action_options(base_order)}
    assert set(opts.keys()) == set(ACTION_CODES)

    # Check exact transit deltas and ETA arithmetic
    orig_eta = date.fromisoformat(base_order["original_eta"])
    assert opts["A"]["transit_delta_days"] == 3
    assert opts["B"]["transit_delta_days"] == 1
    assert opts["C"]["transit_delta_days"] == 0
    assert opts["D"]["transit_delta_days"] == 7
    assert opts["E"]["transit_delta_days"] == 4
    assert opts["F"]["transit_delta_days"] == -(26 - 5)
    assert opts["F"]["remediated_eta"] == (date.fromisoformat(base_order["etd"]) + timedelta(days=5)).isoformat()
    assert opts["D"]["remediated_eta"] == (orig_eta + timedelta(days=7)).isoformat()
    assert opts["E"]["sla_penalty_usd"] == pytest.approx(0.5 * opts["D"]["sla_penalty_usd"], abs=0.01)
    assert "urgent_eta" in opts["E"] and "deferred_eta" in opts["E"]

    # Small P3 single-item order: E ineligible (cbm < 1.2, item_count == 1, qty == 1) and F ineligible
    small_p3 = dict(base_order)
    small_p3.update(
        {
            "customer_priority": "P3_STANDARD",
            "customer_segment": "Consumer",
            "cbm": 0.5,
            "gross_weight_kg": 140.0,
            "chargeable_weight_kg": 140.0,
            "quantity": 1,
            "item_count": 1,
            "sales_usd": 60.0,
            "buying_rate": 132.5,
            "selling_rate": 167.0,
            "base_delay_risk": 0.20,
        }
    )
    small_opts = {opt["action_code"]: opt for opt in generate_action_options(small_p3)}
    assert "E" not in small_opts
    assert "F" not in small_opts
    assert set(small_opts.keys()) == {"A", "B", "C", "D"}


def test_approval_authority_thresholds_and_daily_caps(public_data_available):
    assert classify_approval_authority("A", 20.0) == ("Ops Specialist (Auto)", "AUTO_APPROVED")
    assert classify_approval_authority("D", 35.0) == ("Ops Specialist (Auto)", "AUTO_APPROVED")
    assert classify_approval_authority("B", 35.01) == ("Shift Supervisor", "SUPERVISOR_APPROVED")
    assert classify_approval_authority("E", 150.0) == ("Shift Supervisor", "SUPERVISOR_APPROVED")
    assert classify_approval_authority("C", 150.01) == ("Regional Ops Manager", "MANAGER_APPROVED")
    assert classify_approval_authority("F", 45.0) == ("Regional Ops Manager", "MANAGER_APPROVED")

    # Verify daily caps enforced on tightest high-volume day
    days = get_test_interior_days()
    for d in days[:20]:
        res = solve_day_remediation(d)
        assert res["approval_counts"]["Shift Supervisor"] <= APPROVAL_LIMITS["max_supervisor_approvals"]
        assert res["approval_counts"]["Regional Ops Manager"] <= APPROVAL_LIMITS["max_manager_approvals"]
        assert (
            res["carrier_capacity"]["air_kg_used"]
            <= res["carrier_capacity"]["remediation_pools"]["total_air_kg_cap"] + 1e-6
        )
        assert (
            res["accounting"]["total_remediation_cost_usd"]
            <= res["carrier_capacity"]["remediation_pools"]["daily_remediation_budget_usd"] + 0.01
        )


def test_remediation_hooks_for_p2_stress_and_prebooked_buffers(public_data_available):
    day = get_test_interior_days()[10]

    # Rate spike with vs without prebooked spot/air buffer
    no_buf = solve_day_remediation(
        day,
        rate_multipliers={"C": 2.5, "F": 1.75},
        solver_backend="highs",
    )
    with_buf = solve_day_remediation(
        day,
        rate_multipliers={"C": 2.5, "F": 1.75},
        prebooked_buffers={"spot": 4, "air_slots": 2, "air_kg": 1500.0},
        solver_backend="highs",
        reservation_cost_usd=350.0,
    )
    assert with_buf["accounting"]["reservation_cost_usd"] == 350.0
    assert with_buf["total_orders"] == no_buf["total_orders"]
    assert (
        len(with_buf["normal_allocation"])
        + len(with_buf["remediation_actions"])
        + len(with_buf["unresolved_orders"])
        == with_buf["total_orders"]
    )

    # Sailing cancellation disables Action A and cuts primary slots
    cancelled = solve_day_remediation(day, sailing_cancelled=True, solver_backend="cp_sat")
    assert cancelled["action_counts"]["A"] == 0

    # Demand surge scales order volume deterministically
    surge = solve_day_remediation(day, demand_multiplier=1.65, solver_backend="highs")
    assert surge["total_orders"] > no_buf["total_orders"]

    # Policy mode no_remediation leaves zero remediated orders
    no_rem = solve_day_remediation(day, policy_mode="no_remediation")
    assert len(no_rem["remediation_actions"]) == 0
    assert len(no_rem["unresolved_orders"]) > 0


def test_147_day_completeness_and_exact_accounting(public_data_available):
    report = run_147_day_remediation(policy_mode="optimal", solver_backend="cp_sat")
    assert report["is_sample_business_parameters"] is True
    assert report["parameter_source"] == PARAMETER_SOURCE
    assert report["days_evaluated"] == 147
    assert report["skipped_days"] == 0

    s = report["summary"]
    assert s["total_orders"] == 9766
    assert s["normal_count"] + s["remediated_count"] + s["unresolved_count"] == 9766

    # All 6 actions A-F exercised across the 147-day operational horizon
    for code in ACTION_CODES:
        assert report["action_counts"][code] > 0, f"Action {code} was never selected"

    # Exact accounting reconciliation at aggregate and every single day
    comp_sum = (
        s["total_buying_cost_usd"]
        + s["total_remediation_cost_usd"]
        + s["total_sla_penalty_usd"]
        + s["total_unresolved_penalty_usd"]
        + s["total_reservation_cost_usd"]
    )
    assert abs(s["total_cost_usd"] - comp_sum) <= 0.01
    assert abs(s["net_gross_profit_usd"] - (s["total_selling_revenue_usd"] - s["total_cost_usd"])) <= 0.01

    for rec in report["daily_records"]:
        acc = rec["accounting"]
        assert rec["total_orders"] == rec["normal_count"] + rec["remediated_count"] + rec["unresolved_count"]
        d_comp = (
            acc["total_buying_cost_usd"]
            + acc["total_remediation_cost_usd"]
            + acc["total_sla_penalty_usd"]
            + acc["total_unresolved_penalty_usd"]
            + acc["reservation_cost_usd"]
        )
        assert abs(acc["total_cost_usd"] - d_comp) <= 0.01
        assert abs(acc["net_gross_profit_usd"] - (acc["total_selling_revenue_usd"] - acc["total_cost_usd"])) <= 0.01


def test_eval_cli_guard_and_frozen_remediation_artifact(public_data_available):
    # CLI guard must refuse running without --out when ARTIFACTS_DIR points to default artifacts/
    proc = subprocess.run(
        [sys.executable, "-m", "eval.remediation"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "ARTIFACTS_DIR": "artifacts"},
    )
    assert proc.returncode != 0
    assert "audit-env.sh" in proc.stderr or "audit-env.sh" in proc.stdout

    # Frozen docs/audit/remediation.json must exist and reconcile cleanly
    audit = load_audit_artifact("remediation.json", source="frozen")
    assert audit["experiment_version"] == EXPERIMENT_VERSION
    assert audit["version"] == SCHEMA_VERSION
    assert audit["load_source"] == "frozen_docs_audit"
    assert audit["is_sample_business_parameters"] is True
    assert audit["parameter_source"] == PARAMETER_SOURCE
    assert audit["days_evaluated"] == 147
    assert len(audit["daily_records"]) == 147
    assert audit["summary"]["total_orders"] == 9766
    for code in ACTION_CODES:
        assert audit["action_counts"][code] > 0
