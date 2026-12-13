"""Defect found during execution - this test is EXPECTED TO FAIL.

Test case : FT-56 (boundary value - booking time)
Requirement: REQ-14 / REQ-17
Expected   : a visit whose scheduled date and time are already in the past is refused.
Actual     : the API only compares the date with today, so any time earlier
             today (for example 00:00 when it is already afternoon) is accepted
             and a real visit is created. See DEF-01 in the report.

This file is kept separate on purpose. It is the FAIL result required by the
course procedure, and it is a real defect, not a broken test.

Run everything        : python -m pytest -v          (ends with 1 failed)
Run everything else   : python -m pytest -v -k "not FT_56"
"""
from datetime import date, datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.api


def test_FT_56_booking_a_time_already_passed_today_is_refused(api, patient_headers, lifecycle):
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
            "conditionDescription": "Boundary test: time already passed today",
            "visitAddress": "KG 11 Ave",
            "district": "Gasabo",
            "paymentMethod": "cash_on_visit",
        },
    )

    if response.status_code == 201:
        # Keep the database clean even though the assertion below will fail.
        api.post(
            f"/patient/visits/{response.json()['id']}/cancel",
            headers=patient_headers,
            json={"reason": "automated boundary test cleanup"},
        )

    assert response.status_code == 400, (
        f"DEF-01: booking a time that already passed today ({past_time} UTC) "
        f"was accepted with HTTP {response.status_code}"
    )
