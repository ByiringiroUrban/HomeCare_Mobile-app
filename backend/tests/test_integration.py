"""Integration tests (API + database + middleware), Section 8.3 of the plan.

Each test checks two or more parts working together through the real API.
Needs uvicorn on 127.0.0.1:8000 and the Neon database.
"""
from datetime import date, timedelta

import pytest

pytestmark = pytest.mark.api


# ---------- IT-03: API <-> database (user row + doctor profile row together) ----------
def test_IT_03_registration_persists_user_and_profile(api, admin_headers, lifecycle):
    profile = api.get(f"/doctors/{lifecycle['doctor_id']}", headers=lifecycle["doctor_headers"])
    assert profile.status_code == 200
    body = profile.json()["doctor"]
    assert body["specialty"] == "General Medicine"
    assert body["licenseNumber"] == lifecycle["license_number"]

    queue = api.get("/admin/doctors", headers=admin_headers)
    assert queue.status_code == 200
    assert any(d["userId"] == lifecycle["doctor_id"] for d in queue.json())


# ---------- IT-05: middleware <-> routers (token role propagation) ----------
def test_IT_05_role_token_reaches_the_right_router(api, patient_headers, admin_headers, lifecycle):
    # patient token on doctor route
    forbidden = api.get("/doctor/profile", headers=patient_headers)
    assert forbidden.status_code in (401, 403)
    # patient token on admin route
    assert api.get("/admin/metrics", headers=patient_headers).status_code == 403
    # admin token on admin route works, patient token on patient route works
    assert api.get("/admin/metrics", headers=admin_headers).status_code == 200
    assert api.get("/patient/visits", headers=patient_headers).status_code == 200
    # doctor token resolves the doctor account
    own = api.get("/doctor/profile", headers=lifecycle["doctor_headers"])
    assert own.status_code == 200 and own.json()["userId"] == lifecycle["doctor_id"]


# ---------- IT-07: gateway callback <-> API <-> database ----------
def test_IT_07_unknown_callback_is_acknowledged_without_state_change(api, admin_headers):
    before = api.get("/admin/metrics", headers=admin_headers).json()
    response = api.post(
        "/payments/callback",
        json={"depositId": "unknown-it07", "status": "COMPLETED"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "IGNORED"
    after = api.get("/admin/metrics", headers=admin_headers).json()
    assert before["totalVisits"] == after["totalVisits"]


# ---------- IT-08: client booking <-> slot state <-> visits list ----------
def test_IT_08_booking_marks_slot_booked_and_lists_visit(api, patient_headers, lifecycle):
    detail = api.get(f"/doctors/{lifecycle['doctor_id']}", headers=patient_headers).json()
    slot = next(s for s in detail["slots"] if s["id"] == lifecycle["slot"]["id"])
    assert slot["isBooked"] is True

    visits = api.get("/patient/visits", headers=patient_headers).json()
    assert any(v["id"] == lifecycle["visit"]["id"] for v in visits)


# ---------- IT-09: serializer <-> API contract (camelCase, numbers as numbers) ----------
def test_IT_09_doctor_payload_contract(api, patient_headers, lifecycle):
    detail = api.get(f"/doctors/{lifecycle['doctor_id']}", headers=patient_headers).json()
    doctor = detail["doctor"]
    for key in ("userId", "name", "specialty", "consultationFeeRwf", "travelFeeRwf", "currency"):
        assert key in doctor, f"missing contract key {key}"
    assert isinstance(doctor["consultationFeeRwf"], int)
    assert isinstance(doctor["travelFeeRwf"], int)
    assert isinstance(detail["slots"], list)
    assert "consultation_fee_rwf" not in doctor  # no snake_case leak


# ---------- IT-02: client error path <-> API 4xx body ----------
def test_IT_02_api_error_body_has_readable_detail(api):
    response = api.post("/auth/login", json={"identifier": "diane.uwase@example.rw", "password": "wrong-password"})
    assert response.status_code == 401
    body = response.json()
    assert isinstance(body.get("detail"), str) and body["detail"]
    assert "Traceback" not in response.text


# ---------- IT-11: a service error is reported, not crashed ----------
def test_IT_11_booking_for_unknown_doctor_is_refused_cleanly(api, patient_headers):
    response = api.post(
        "/patient/visits",
        headers=patient_headers,
        json={
            "doctorId": "00000000-0000-0000-0000-000000000000",
            "scheduledDate": (date.today() + timedelta(days=4)).isoformat(),
            "scheduledTime": "10:00",
            "conditionDescription": "IT-11 clean error check",
            "visitAddress": "KG 11 Ave",
            "district": "Gasabo",
            "paymentMethod": "cash_on_visit",
        },
    )
    assert response.status_code in (400, 404)
    assert "detail" in response.json()
