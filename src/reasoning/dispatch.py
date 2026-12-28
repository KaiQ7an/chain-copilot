"""Fixed original deadline and irreversible wave decisions. No test outcomes at inference."""

import itertools
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.config import ROOT_DIR, settings
from src.data.leakage_audit import DEFAULT_SHIPPING_MODE_TO_SCHEDULED_DAYS as DAYS
from src.data.leakage_audit import SHIPPING_MODE_TIERS as TIERS
from src.reasoning.optimizer import solve_options

MODE = "Shipping Mode"
SLA = "Days for shipment (scheduled)"
FIELDS = [
    "order_id",
    "order_date",
    MODE,
    SLA,
    "order_hour",
    "Market",
    "Order Region",
    "Category Name",
    "Sales",
]
ENDS = (7, 15, 23)


class Quote(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    price_cents: int = Field(ge=0, le=100000000)
    slots: int = Field(ge=0, le=100000)
    cutoff: int = Field(ge=0, le=23)


class Policy(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    source: Literal["illustrative", "local_unverified"]
    currency: Literal["USD"]
    clock: Literal["recorded_hour"]
    budget_cents: int = Field(ge=0, le=100000000)
    penalty_bps: int = Field(ge=0, le=10000)
    market_limit: int = Field(ge=0, le=100000)
    tiers: dict[str, Quote]

    @model_validator(mode="after")
    def check_catalog(self):
        if set(self.tiers) != set(TIERS):
            raise ValueError("Expected the four DataCo tiers")
        prices = [self.tiers[m].price_cents for m in TIERS]
        if any(b <= a for a, b in itertools.pairwise(prices)):
            raise ValueError("Tier prices must increase")
        return self


def policy(path: Path | None = None):
    file = path or ROOT_DIR / "docs/example-policy.json"
    result = Policy.model_validate_json(file.read_text())
    if path and result.source != "local_unverified":
        raise ValueError("External inputs must be marked local_unverified")
    return result


def outcomes():
    return (
        pd.read_csv(
            settings.raw_dataco_path,
            encoding="latin1",
            usecols=["Order Id", "Days for shipping (real)", "Delivery Status"],
        )
        .drop_duplicates("Order Id")
        .set_index("Order Id")
    )


def failures(frame, deadline):
    return (frame["Days for shipping (real)"] > deadline) | (
        frame["Delivery Status"] == "Shipping canceled"
    )


@lru_cache(maxsize=1)
def inputs():
    prep = json.loads((settings.artifacts_path / "data_prep_report.json").read_text())
    if prep["data_source"] != "kaggle_dataco_real_csv":
        raise ValueError("Requires the public DataCo split")
    train = pd.read_csv(
        settings.processed_path / "train.csv",
        usecols=["Order Id", MODE, "order_date", "order_hour"],
    )
    test = pd.read_csv(settings.processed_path / "test.csv", usecols=FIELDS)
    boundary = pd.Timestamp(prep["splits"]["val_calibration"]["date_min"])
    train = train[pd.to_datetime(train.order_date) < boundary - pd.Timedelta(days=7)]
    train = train.join(outcomes(), on="Order Id", validate="one_to_one")
    if train.isna().any().any() or not test[MODE].map(DAYS).eq(test[SLA]).all():
        raise ValueError("Missing outcomes or mismatched schedules")
    rates = {}
    for (mode, pm), g in train.groupby([MODE, train.order_hour >= 12]):
        for deadline in DAYS.values():
            n = len(g)
            rates[mode, bool(pm), deadline] = ((int(failures(g, deadline).sum()) + 1) / (n + 2), n)
    dates = train.order_date.str[:10]
    # Include zero-demand days and exclude boundary dates.
    reserves = {}
    for end in ENDS:
        future = train[(train[MODE] == "Same Day") & (train.order_hour > end)]
        counts = (
            future.groupby(future.order_date.str[:10])
            .size()
            .reindex(sorted(dates.unique())[1:-1], fill_value=0)
        )
        reserves[end] = int(counts.quantile(0.9, interpolation="higher"))
    return (
        rates,
        reserves,
        {day: g.to_dict("records") for day, g in test.groupby(test.order_date.str[:10])},
    )


def matrix(rows, rates, config):
    entries = []
    blocked = 0
    for row in rows:
        current = row[MODE]
        end = ENDS[row["order_hour"] // 8]
        penalty = round(round(row["Sales"] * 100) * config.penalty_bps / 10000)
        options = {}
        for m in TIERS[TIERS.index(current) :]:
            q = config.tiers[m]
            if m != current and end > q.cutoff:
                blocked += 1
                continue
            fee = q.price_cents - config.tiers[current].price_cents
            prob, n = rates[m, row["order_hour"] >= 12, row[SLA]]
            loss = fee + round(penalty * prob)
            options[m] = {
                "is_upgrade": m != current,
                "upgrade_cost_cents": fee,
                "upgrade_cost_usd": fee / 100,
                "calibrated_prob": prob,
                "expected_loss_cents": loss,
                "support": n,
            }
        entries.append(
            {
                "order": row,
                "current_mode": current,
                "market": row["Market"],
                "penalty_usd": penalty / 100,
                "options": options,
            }
        )
    return entries, blocked


def dispatch(rows, rates, config, method, *, oracle=False, reserve=None):
    """Commit a wave atomically. Stop on failure without consuming its resources."""
    budget = config.budget_cents
    slots = {m: q.slots for m, q in config.tiers.items()}
    used = Counter()
    ledger = []
    loss = risk = runtime = 0
    complete = True
    for end in (23,) if oracle else ENDS:
        wave = [r for r in rows if oracle or ENDS[r["order_hour"] // 8] == end]
        if not wave:
            continue
        entries, blocked = matrix(wave, rates, config)
        caps = {r["Market"]: config.market_limit - used[r["Market"]] for r in wave}
        available = slots.copy()
        locked = sum(r[MODE] == "Same Day" for r in wave)
        held = min((reserve or {}).get(end, 0), max(0, slots["Same Day"] - locked))
        available["Same Day"] -= held
        res = solve_options(
            entries,
            available,
            budget / 100,
            caps,
            config.penalty_bps / 10000,
            {m: q.cutoff for m, q in config.tiers.items()},
            blocked,
            "fixed",
        )
        plan = res[method]
        status = plan["status"] if plan else res["status"]
        ms = plan["runtime_ms"] if plan else res["solver_metadata"]["solve_time_ms"]
        runtime += ms
        step = {
            "reserved": held,
            "end": end,
            "orders": len(wave),
            "status": status,
            "blocked": blocked,
            "budget_before": budget,
            "slots_before": slots.copy(),
            "market_remaining": caps,
            "decisions": [],
        }
        ledger.append(step)
        if not plan or not plan["feasible"]:
            complete = False
            step["reason"] = res["conflict_diagnosis"] or plan["violations"]
            break
        field = "recommended_mode" if method == "cp_sat" else "greedy_mode"
        chosen = {a["order_id"]: a[field] for a in res["allocations"]}
        subtotal = 0
        for e in entries:
            r = e["order"]
            m = chosen[r["order_id"]]
            opt = e["options"][m]
            slots[m] -= 1
            budget -= opt["upgrade_cost_cents"]
            subtotal += opt["expected_loss_cents"]
            risk += opt["calibrated_prob"]
            if opt["is_upgrade"]:
                used[e["market"]] += 1
            step["decisions"].append(
                {
                    "id": r["order_id"],
                    "original": r[MODE],
                    "selected": m,
                    "promise_days": r[SLA],
                    "risk": opt["calibrated_prob"],
                    "base_risk": e["options"][r[MODE]]["calibrated_prob"],
                    "fee": opt["upgrade_cost_cents"],
                    "support": opt["support"],
                }
            )
        if (
            min(slots.values()) < 0
            or budget < 0
            or max(used.values(), default=0) > config.market_limit
            or subtotal != round(plan["total_expected_loss_usd"] * 100)
        ):
            raise RuntimeError("Resource or objective reconciliation failed")
        loss += subtotal
        step.update(
            budget_after=budget,
            slots_after=slots.copy(),
            market_used=dict(used),
            loss_cents=subtotal,
        )
    return {
        "complete": complete,
        "waves": ledger,
        "loss_cents": loss if complete else None,
        "committed_cents": config.budget_cents - budget,
        "mean_risk": risk / len(rows) if complete else None,
        "solver_ms": round(runtime, 4),
    }


def compare(day, config):
    rates, reserves, days = inputs()
    if day not in days:
        raise ValueError("Day outside test split")
    rows = days[day]
    return {
        "day": day,
        "config": config.model_dump(),
        "orders": len(rows),
        "cp": dispatch(rows, rates, config, "cp_sat"),
        "greedy": dispatch(rows, rates, config, "bang_for_buck_greedy"),
        "protected": dispatch(rows, rates, config, "cp_sat", reserve=reserves),
        "protected_greedy": dispatch(rows, rates, config, "bang_for_buck_greedy", reserve=reserves),
        "oracle": dispatch(rows, rates, config, "cp_sat", oracle=True),
    }
