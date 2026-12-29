import os
from pathlib import Path

import pytest

from src.reasoning import remediation as rem
from src.reasoning.temporal_validation import SCENARIOS, audit_day, verify_selection


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_hourly_decisions_and_resources(scenario):
    day = "2020-01-02"
    mode = "Standard Class"
    rows = [
        rem.enrich_order(
            {
                "order_id": f"ID{i:03}",
                "order_hour": h,
                "order_date": f"{day} {h:02}:00:00",
                rem.MODE: mode,
                rem.SLA: 4,
                "Sales": 350 + i,
                "Market": "Europe",
                "Order Region": "Western Europe",
                "Category Name": "Books",
            },
            {(mode, h >= 12, 4): (0.8 if i % 2 else 0.2, 100)},
        )
        for i, h in enumerate([8] * 20 + [9] * 20 + [11] * 10 + [12] * 20 + [18] * 30)
    ]
    report = audit_day(day, rows, scenario)
    assert report["hours_checked"] == 5
    assert len(report["checks"]) == 6 and all(report["checks"].values())


def test_training_and_validation_ignore_replaced_test_data():
    if not os.getenv("CVAR_PUBLIC_PROCESSED") or not os.getenv("CVAR_PUBLIC_RAW"):
        pytest.skip("Requires public DataCo splits")
    lock = verify_selection(
        Path(os.environ["CVAR_PUBLIC_PROCESSED"]), Path(os.environ["CVAR_PUBLIC_RAW"])
    )
    assert lock["selected"]["alpha"] in {0, 0.5, 0.85}
