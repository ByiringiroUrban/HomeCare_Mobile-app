"""Regression tests - check that fixed behaviour still works.

Run after any change to the API or the app data layer. Every case here passed
in an earlier run and must keep passing (RG-xx in the report).
"""
from datetime import date, timedelta

import pytest

pytestmark = pytest.mark.api


# RG-01: login works for all three roles (fixed: doctor/admin session error)
def test_RG_01_all_three_roles_can_log_in(api, admin_session, patient_session, lifecycle):
    doctor_login = api.post(
        "/auth/login", json={"identifier": lifecycle["email"], "password": "Password123!"}
    )
    assert doctor_login.status_code == 200
    assert doctor_login.json()["user"]["role"] == "doctor"
    assert admin_session["user"]["role"] == "admin"
    assert patient_session["user"]["role"] == "patient"


# RG-02: wrong password shows the real message, not "session expired"
def test_RG_02_wrong_password_message_is_not_session_expired(api):
    response = api.post("/auth/login", json={"identifier": "admin@homecare.rw", "password": "not-the-password"})
    assert response.status_code == 401
    detail = response.json()["detail"]
    assert "session has expired" not in detail.lower()
    assert "invalid credentials" in detail.lower()


# RG-03: approved doctor stays visible in the patient directory and search
def test_RG_03_approved_doctor_is_found_in_directory(api, patient_headers, lifecycle):
    listed = api.get("/doctors", headers=patient_headers).json()
    assert any(d["userId"] == lifecycle["doctor_id"] for d in listed)

    searched = api.get("/doctors", params={"search": lifecycle["email"].split(".")[1]}, headers=patient_headers)
    assert searched.status_code == 200
    assert isinstance(searched.json(), list)


# RG-04: booking fee still comes from the doctor profile, not the client
def test_RG_04_booking_total_ignores_client_fee(api, patient_headers, lifecycle):
    response = api.post(
        "/patient/visits",
        headers=patient_headers,
        json={
            "doctorId": lifecycle["doctor_id"],
            "scheduledDate": (date.today() + timedelta(days=8)).isoformat(),
            "scheduledTime": "15:10",
            "conditionDescription": "RG-04 regression fee check",
            "visitAddress": "KG 11 Ave",
            "district": "Gasabo",
            "paymentMethod": "cash_on_visit",
            "totalFeeRwf": 1,
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    expected = lifecycle["profile"]["consultationFeeRwf"] + lifecycle["profile"]["travelFeeRwf"]
    assert body["totalFeeRwf"] == expected
    api.post(f"/patient/visits/{body['id']}/cancel", headers=patient_headers, json={"reason": "regression cleanup"})


# RG-05: backward status transition is still refused
def test_RG_05_backward_status_change_is_refused(api, lifecycle, visit_factory):
    visit_id = visit_factory(confirm=True)
    for status in ("on_the_way", "arrived"):
        moved = api.post(
            f"/doctor/visits/{visit_id}/status", headers=lifecycle["doctor_headers"], json={"status": status}
        )
        assert moved.status_code == 200
    back = api.post(
        f"/doctor/visits/{visit_id}/status", headers=lifecycle["doctor_headers"], json={"status": "on_the_way"}
    )
    assert back.status_code == 400
    assert "Invalid status transition" in back.text
