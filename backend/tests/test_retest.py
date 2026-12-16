"""Retest tests for the two open defects (DEF-01, DEF-02).

A retest runs the same check again after the defect report. The defect is
still open, so each test is marked xfail (expected to fail). Result in the
report: RETEST = FAIL (defect still present).
When the code is fixed, the test will XPASS: remove the xfail mark and record
the retest as PASS.

Run only the retests: python -m pytest -v tests/test_retest.py
"""
from datetime import date, datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.api


# DEF-01 / FT-56: booking a time that already passed today must be refused
@pytest.mark.xfail(reason="DEF-01 open: same-day past time is accepted", strict=False)
def test_RETEST_DEF_01_past_time_today_is_refused(api, patient_headers, lifecycle):
    now = datetime.now(timezone.utc)
    if now.hour == 0 and now.minute < 5:
        pytest.skip("Boundary cannot be reproduced in the first minutes of a UTC day")

    past_time = (now - timedelta(hours=2)).strftime("%H:%M")
    response = api.post(
        "/patient/visits",
        headers=patient_headers,
        json={
            "doctorId": lifecycle["doctor_id"],
            "scheduledDate": date.today().isoformat(),
            "scheduledTime": past_time,
            "conditionDescription": "Retest DEF-01: time already passed today",
            "visitAddress": "KG 11 Ave",
            "district": "Gasabo",
            "paymentMethod": "cash_on_visit",
        },
    )
    if response.status_code == 201:
        api.post(
            f"/patient/visits/{response.json()['id']}/cancel",
            headers=patient_headers,
            json={"reason": "retest cleanup"},
        )
    assert response.status_code == 400, f"DEF-01 still open: HTTP {response.status_code} for {past_time} UTC today"


# DEF-02 / FT-38: skipping execution states must be refused
@pytest.mark.xfail(reason="DEF-02 open: confirmed -> completed is accepted", strict=False)
def test_RETEST_DEF_02_skipping_states_is_refused(api, lifecycle, visit_factory):
    visit_id = visit_factory(confirm=True)
    response = api.post(
        f"/doctor/visits/{visit_id}/status",
        headers=lifecycle["doctor_headers"],
        json={"status": "completed"},
    )
    assert response.status_code == 400, f"DEF-02 still open: HTTP {response.status_code} for confirmed -> completed"
