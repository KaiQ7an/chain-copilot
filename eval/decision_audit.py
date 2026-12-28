"""Offline replay. Run with python -m eval.decision_audit after a strict rebuild."""

import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import brier_score_loss, roc_auc_score

from src.config import settings
from src.data.leakage_audit import ALL_MODEL_FEATURES as X
from src.data.leakage_audit import DERIVED_ACTIONABLE_FEATURE as DAYS
from src.data.leakage_audit import PRIMARY_ACTIONABLE_FEATURE as MODE
from src.data.leakage_audit import SHIPPING_MODE_TIERS as TIERS
from src.data.leakage_audit import TARGET_COLUMN as Y
from src.data.leakage_audit import assert_no_leakage
from src.ml.causal_ipw import run_causal_ipw_audit
from src.ml.predict import get_predictor
from src.ml.train import _fit_isotonic_calibrator, compute_ece_and_curve
from src.reasoning.optimizer import (
    load_batch_orders,
    load_shipping_options,
    run_penalty_sensitivity,
    solve_batch_optimization,
)


def metrics(y, p):
    if not np.isfinite(p).all():
        raise ValueError("Nonfinite scores")
    return {
        "n": len(p),
        "observed": float(np.mean(y)),
        "predicted": float(np.mean(p)),
        "auc": float(roc_auc_score(y, p)),
        "brier": float(brier_score_loss(y, p)),
        "ece": compute_ece_and_curve(y, p)[0],
        "endpoints": {
            str(i): {"n": int(sum(p == i)), "late": int(y[p == i].sum())} for i in (0, 1)
        },
    }


def audit_risk(train, val, test):
    assert_no_leakage(X)
    all_rows = pd.concat([train, val, test])
    assert all_rows["Order Id"].is_unique and all_rows.order_date.is_monotonic_increasing
    model = get_predictor()
    assert all_rows[MODE].map(model.schedule_map).eq(all_rows[DAYS]).all()
    raw = pd.read_csv(
        settings.raw_dataco_path,
        encoding="latin1",
        usecols=[
            "Order Id",
            Y,
            DAYS,
            MODE,
            "Days for shipping (real)",
            "Delivery Status",
            "shipping date (DateOrders)",
        ],
    )
    assert raw.groupby("Order Id")[[Y, DAYS, MODE]].nunique().max().max() == 1
    orders = raw.drop_duplicates("Order Id").set_index("Order Id")
    assert orders.loc[all_rows["Order Id"], Y].tolist() == all_rows[Y].tolist()
    mismatch = (orders["Days for shipping (real)"] > orders[DAYS]) != orders[Y]
    ship = pd.to_datetime(orders["shipping date (DateOrders)"], format="mixed")
    out = {
        "raw_sha256": hashlib.sha256(settings.raw_dataco_path.read_bytes()).hexdigest(),
        "raw_rows": len(raw),
        "unique_orders": len(orders),
        "splits": [len(train), len(val), len(test)],
        "features": X,
        "schedule": model.schedule_map,
        "schedule_label_disagreements": orders.loc[mismatch, "Delivery Status"]
        .value_counts()
        .to_dict(),
        "cancelled": int((orders["Delivery Status"] == "Shipping canceled").sum()),
        "max_shipping_days": int(orders["Days for shipping (real)"].max()),
        "unseen_categories": int((~test["Category Name"].isin(train["Category Name"])).sum()),
    }
    raw_p = model.raw_pipeline.predict_proba(test[X])[:, 1]
    p = model.calibrated_model.predict_proba(test[X])[:, 1]
    y = test[Y].to_numpy()
    out.update(
        raw=metrics(y, raw_p),
        calibrated=metrics(y, p),
        by_mode={k: metrics(y[g.index], p[g.index]) for k, g in test.groupby(MODE)},
    )
    # Historical shipping timestamp is an imperfect proxy for label availability.
    fit = []
    for past, future in [(train, val), (val, test)]:
        start = future.order_date.min()
        out.setdefault("shipping_at_or_after_boundary", []).append(
            int((ship.loc[past["Order Id"]] >= start).sum())
        )
        fit.append(past.loc[past.order_date < start - pd.Timedelta(days=7)])
    a, b = fit
    pipe = clone(model.raw_pipeline).fit(a[X], a[Y])
    cal = _fit_isotonic_calibrator(pipe, b[X], b[Y].to_numpy())
    out["seven_day_gap"] = {
        "train": len(a),
        "val": len(b),
        "test_metrics": metrics(y, cal.predict_proba(test[X])[:, 1]),
    }
    switches = test.loc[test[MODE] == "First Class"].copy()
    before = p[switches.index]
    switches[MODE] = "Same Day"
    switches[DAYS] = model.schedule_map["Same Day"]
    after = model.calibrated_model.predict_proba(switches[X])[:, 1]
    out["first_to_same"] = {
        "n": len(before),
        "one_to_zero": int(((before == 1) & (after == 0)).sum()),
        "mean_change": float((after - before).mean()),
    }
    # Freeze the hour across every split before fitting and scoring. Keep column order.
    same = test[MODE] == "Same Day"
    out["same_day_clock"] = {}
    for label, mask in (
        ("before_noon", same & (test.order_hour < 12)),
        ("from_noon", same & (test.order_hour >= 12)),
    ):
        out["same_day_clock"][label] = {"n": int(mask.sum()), "late": int(test.loc[mask, Y].sum())}
    frozen = [df[X].assign(order_hour=0) for df in (train, val, test, switches)]
    ablated = clone(model.raw_pipeline).fit(frozen[0], train[Y])
    alt = _fit_isotonic_calibrator(ablated, frozen[1], val[Y].to_numpy())
    pred = alt.predict_proba(frozen[2])[:, 1]
    switched = alt.predict_proba(frozen[3])[:, 1]
    out["constant_hour"] = {
        "overall": metrics(y, pred),
        "same_day": metrics(y[same], pred[same]),
        "one_to_zero": int(((pred[switches.index] == 1) & (switched == 0)).sum()),
    }
    return out


def verify(result):
    """Check both plans from the per-order choices, independently of solver variables."""
    c = result["constraints"]
    for key, field in [
        ("cp_sat", "recommended_mode"),
        ("bang_for_buck_greedy", "greedy_mode"),
        ("risk_first_greedy", "risk_first_mode"),
    ]:
        plan = result[key]
        if not plan or not plan["feasible"]:
            continue
        cost = loss = 0
        tiers = Counter()
        hubs = Counter()
        for a in result["allocations"]:
            m = a[field]
            opt = a["options"][m]
            tiers[m] += 1
            if m != a["current_mode"]:
                assert TIERS.index(m) > TIERS.index(a["current_mode"])
                assert a["order_hour"] <= c["cutoff_hours"][m]
                hubs[a["market"]] += 1
            cost += opt["upgrade_cost_cents"]
            loss += opt["expected_loss_cents"]
        assert cost / 100 == plan["total_upgrade_cost_usd"] <= c["total_budget_usd"]
        assert loss / 100 == plan["total_expected_loss_usd"]
        assert all(n <= c["shared_capacities"][m] for m, n in tiers.items())
        assert max(hubs.values(), default=0) <= c["market_express_cap"]
    if result["status"] == "OPTIMAL" and result["bang_for_buck_greedy"]["feasible"]:
        assert result["combinatorial_gain_vs_strong_greedy_usd"] >= 0


def rolling(test):
    # All complete calendar days. Each day pools three eight-hour intake batches.
    rng = np.random.default_rng(42)
    days = list(test.groupby(test.order_date.dt.date))[1:-1]
    rows = []
    for source in ["DataCo", "synthetic"]:
        for day, g in days:
            g = g.copy()
            if source == "synthetic":
                # Stress only: resample booking attributes and generate new commercial inputs.
                g = g.iloc[rng.integers(0, len(g), len(g))].copy()
                g["order_id"] = [f"S-{day}-{i}" for i in range(len(g))]
                g["Sales"] = rng.lognormal(np.log(450), 0.8, len(g)).round(2)
                g["Market"] = rng.choice(["Europe", "LATAM", "Pacific Asia"], len(g))
            batches = (g.order_hour // 8).value_counts().reindex(range(3), fill_value=0).tolist()
            for budget in (110, 250):
                r = solve_batch_optimization(orders=g.to_dict("records"), total_budget=budget)
                if r["cp_sat"]:
                    verify(r)
                row = {
                    "source": source,
                    "day": str(day),
                    "batches": batches,
                    "n": len(g),
                    "budget": budget,
                    "blocked": r["constraints"]["cutoff_blocked_candidates"],
                    "baseline": r["baseline"],
                    "cp": r["cp_sat"],
                    "greedy": r["bang_for_buck_greedy"],
                    "status": r["status"],
                    "gain": r["combinatorial_gain_vs_strong_greedy_usd"],
                    "differences": r.get("decision_differences"),
                    "conflicts": r["conflict_diagnosis"],
                }
                row["changed"] = [
                    [a["order_id"], a["recommended_mode"], a["greedy_mode"]]
                    for a in r["allocations"]
                    if a["recommended_mode"] != a["greedy_mode"]
                ]
                rows.append(row)
    summary = []
    for source in ["DataCo", "synthetic"]:
        for budget in (110, 250):
            group = [r for r in rows if r["source"] == source and r["budget"] == budget]
            paired = [r for r in group if r["gain"] is not None and r["status"] == "OPTIMAL"]
            item = {
                "source": source,
                "budget": budget,
                "days": len(group),
                "orders": sum(r["n"] for r in group),
                "cp_status": dict(Counter(r["status"] for r in group)),
                "greedy_invalid": sum(not r["greedy"]["feasible"] for r in group),
                "pairs": len(paired),
                "wins": sum(r["gain"] > 0 for r in paired),
                "different_days": sum(r["differences"] > 0 for r in paired),
                "gain": round(sum(r["gain"] for r in paired), 2),
            }
            for k in ["cp", "greedy"]:
                if paired:
                    item[k] = {
                        "spend": round(sum(r[k]["total_upgrade_cost_usd"] for r in paired), 2),
                        "loss": round(sum(r[k]["total_expected_loss_usd"] for r in paired), 2),
                        "risk": float(
                            np.average(
                                [r[k]["mean_late_probability"] for r in paired],
                                weights=[r["n"] for r in paired],
                            )
                        ),
                        "median_ms": float(np.median([r[k]["runtime_ms"] for r in paired])),
                    }
            summary.append(item)
    return {
        "seed": 42,
        "penalty": 0.15,
        "market_cap": 3,
        "cutoffs": r["constraints"]["cutoff_hours"],
        "catalog": load_shipping_options(),
        "summary": summary,
        "days": rows,
    }


def main():
    out = settings.artifacts_path
    if out.resolve() == Path("artifacts").resolve():
        raise SystemExit("Source scripts/audit-env.sh first")
    prep = json.loads((out / "data_prep_report.json").read_text())
    assert prep["data_source"] == "kaggle_dataco_real_csv"
    train, val, test = [
        pd.read_csv(settings.processed_path / f"{s}.csv", parse_dates=["order_date"])
        for s in ["train", "val", "test"]
    ]

    def save(name, data):
        (out / f"{name}.json").write_text(json.dumps(data, indent=2, allow_nan=False))

    rep = run_penalty_sensitivity()
    historical = json.loads(Path("docs/audit/legacy.json").read_text())
    scenarios = []
    for s, old in zip(rep["scenarios"], historical["scenarios"], strict=True):
        assert all(old[k] == v for k, v in s.items())
        r = solve_batch_optimization(penalty_multiplier=s["penalty_multiplier"])
        verify(r)
        scenarios.append(r)
    save("replay", scenarios)
    example = test[test.order_date.dt.strftime("%Y-%m-%d") == "2017-09-11"]
    detail = solve_batch_optimization(orders=example.to_dict("records"))
    verify(detail)
    save("example", detail)
    top = load_batch_orders()
    risk = audit_risk(train, val, test)
    risk["top30_unseen_category"] = sum(
        r["Category Name"] not in set(train["Category Name"]) for r in top
    )
    save("risk", risk)
    run_causal_ipw_audit()
    experiment = rolling(test)
    save("rolling", experiment)
    save("summary", experiment["summary"])
    print(experiment["summary"])


if __name__ == "__main__":
    main()
