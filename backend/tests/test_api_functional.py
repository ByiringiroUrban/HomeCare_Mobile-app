"""Phase 2/3 - Functional and integration tests against the running API.

Each test name carries the case ID from the Software Testing Plan so the result
can be copied straight into the report. The suite uses the real database.
"""
import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest

from app.core.security import create_access_token

pytestmark = pytest.mark.api


# ---------- Accounts and authentication (Group A) ----------
def test_FT_06_login_works_for_each_role(api, admin_session, patient_session, lifecycle):
    assert admin_session["user"]["role"] == "admin"
    assert patient_session["user"]["role"] == "patient"

    doctor_login = api.post(
        "/auth/login", json={"identifier": lifecycle["email"], "password": "Password123!"}
    )
    assert doctor_login.status_code == 200
    assert doctor_login.json()["user"]["role"] == "doctor"
    assert doctor_login.json()["accessToken"]


def test_FT_07_wrong_password_is_refused(api):
    response = api.post("/auth/login", json={"identifier": "diane.uwase@example.rw", "password": "wrong-pass"})
    assert response.status_code == 401
    assert "Invalid credentials" in response.text
    assert "accessToken" not in response.text


def test_FT_04_unverified_doctor_login_is_refused(lifecycle):
    response = lifecycle["early_login"]
    assert response.status_code == 403
    detail = response.json()["detail"]
    assert detail["code"] == "account_not_verified"


def test_FT_52_missing_token_is_refused(api):
    response = api.get("/patient/visits")
    assert response.status_code == 401


def test_FT_53_expired_token_is_refused(api, patient_session):
    expired = create_access_token(patient_session["user"]["id"], expires_delta=timedelta(minutes=-5))
    response = api.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401


# ---------- Doctor onboarding and directory (Group B) ----------
def test_FT_11_doctor_registration_stores_credentials(lifecycle):
    assert lifecycle["registration"].status_code == 201
    assert lifecycle["registration"].json()["user"]["role"] == "doctor"
    assert lifecycle["profile"]["licenseNumber"] == lifecycle["license_number"]
    assert lifecycle["profile"]["specialty"] == "General Medicine"
    assert lifecycle["profile"]["experienceYears"] == 7


def test_FT_14_new_doctor_appears_in_admin_queue(lifecycle):
    assert lifecycle["doctor_id"] in lifecycle["pending_ids"]


def test_FT_13_pending_doctor_is_hidden_from_patients(lifecycle):
    listed = [d["userId"] for d in lifecycle["directory_before"]]
    assert lifecycle["doctor_id"] not in listed


def test_FT_15_admin_approves_doctor(lifecycle):
    assert lifecycle["approval"].status_code == 200
    assert lifecycle["approval"].json()["verificationStatus"] == "approved"


def test_FT_16_approved_doctor_appears_in_directory(lifecycle):
    match = next((d for d in lifecycle["directory_after"] if d["userId"] == lifecycle["doctor_id"]), None)
    assert match is not None
    assert match["specialty"] == "General Medicine"
    assert match["consultationFeeRwf"] >= 0
    assert match["country"] == "RW"


def test_FT_18_specialty_filter_returns_only_that_specialty(api, patient_headers):
    doctors = api.get("/doctors", headers=patient_headers, params={"specialty": "General Medicine"}).json()
    assert doctors
    assert all(d["specialty"].lower() == "general medicine" for d in doctors)


def test_FT_19_filter_with_no_matches_returns_empty_list(api, patient_headers):
    response = api.get("/doctors", headers=patient_headers, params={"specialty": "Astro Nephrology"})
    assert response.status_code == 200
    assert response.json() == []


def test_FT_20_partial_name_search_is_case_insensitive(api, patient_headers, lifecycle):
    term = lifecycle["profile"]["name"].split()[1].lower()  # the unique suffix
    doctors = api.get("/doctors", headers=patient_headers, params={"query": term}).json()
    assert any(d["userId"] == lifecycle["doctor_id"] for d in doctors)


def test_FT_21_doctor_detail_returns_bio_fees_and_slots(lifecycle):
    detail = lifecycle["details"]
    assert detail["doctor"]["userId"] == lifecycle["doctor_id"]
    assert "consultationFeeRwf" in detail["doctor"]
    assert any(s["id"] == lifecycle["slot"]["id"] for s in detail["slots"])


# ---------- Availability (Group C) ----------
def test_FT_22_created_slot_is_listed_for_doctor_and_patient(api, lifecycle):
    slots = api.get("/doctor/slots", headers=lifecycle["doctor_headers"]).json()
    assert any(s["id"] == lifecycle["slot"]["id"] for s in slots)
    detail = api.get(f"/doctors/{lifecycle['doctor_id']}", headers=lifecycle["doctor_headers"]).json()
    assert any(s["id"] == lifecycle["slot"]["id"] for s in detail["slots"])


def test_FT_23_slot_in_the_past_is_refused(api, lifecycle):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    response = api.post(
        "/doctor/slots",
        headers=lifecycle["doctor_headers"],
        json={"date": yesterday, "startTime": "09:00", "endTime": "09:30"},
    )
    assert response.status_code == 400
    assert "past" in response.text.lower()


def test_FT_24_overlapping_slot_is_refused(api, lifecycle):
    response = api.post(
        "/doctor/slots",
        headers=lifecycle["doctor_headers"],
        json={"date": lifecycle["slot_date"], "startTime": "11:15", "endTime": "11:45"},
    )
    assert response.status_code == 409
    assert "overlap" in response.text.lower()


def test_FT_25_unbooked_slot_can_be_deleted(api, lifecycle):
    created = api.post(
        "/doctor/slots",
        headers=lifecycle["doctor_headers"],
        json={"date": lifecycle["slot_date"], "startTime": "13:00", "endTime": "13:30"},
    )
    assert created.status_code == 201
    slot_id = created.json()["id"]

    removed = api.delete(f"/doctor/slots/{slot_id}", headers=lifecycle["doctor_headers"])
    assert removed.status_code == 204
    left = api.get("/doctor/slots", headers=lifecycle["doctor_headers"]).json()
    assert all(s["id"] != slot_id for s in left)


def test_FT_26_online_toggle_is_saved(api, lifecycle):
    headers = lifecycle["doctor_headers"]
    on = api.put("/doctor/online", headers=headers, json={"isOnline": True})
    assert on.status_code == 200 and on.json()["isOnline"] is True
    assert api.get("/doctor/profile", headers=headers).json()["isOnline"] is True

    off = api.put("/doctor/online", headers=headers, json={"isOnline": False})
    assert off.status_code == 200 and off.json()["isOnline"] is False
    assert api.get("/doctor/profile", headers=headers).json()["isOnline"] is False

    api.put("/doctor/online", headers=headers, json={"isOnline": True})  # restore


def test_FT_27_booked_slot_cannot_be_deleted(api, lifecycle):
    response = api.delete(f"/doctor/slots/{lifecycle['slot']['id']}", headers=lifecycle["doctor_headers"])
    assert response.status_code == 400
    assert "booked" in response.text.lower()


# ---------- Booking and visit lifecycle (Group D) ----------
def test_FT_28_booking_uses_the_doctor_profile_fee(lifecycle):
    visit = lifecycle["visit"]
    expected = lifecycle["profile"]["consultationFeeRwf"] + lifecycle["profile"]["travelFeeRwf"]
    assert visit["totalFeeRwf"] == expected
    assert visit["currency"] == "RWF"
    assert visit["status"] == "pending"


def test_FT_29_client_supplied_fee_is_ignored(api, patient_headers, lifecycle):
    scheduled = (date.today() + timedelta(days=7)).isoformat()
    response = api.post(
        "/patient/visits",
        headers=patient_headers,
        json={
            "doctorId": lifecycle["doctor_id"],
            "scheduledDate": scheduled,
            "scheduledTime": "14:20",
            "conditionDescription": "Automated fee tampering check",
            "visitAddress": "KG 11 Ave",
            "district": "Gasabo",
            "paymentMethod": "cash_on_visit",
            "consultationFeeRwf": 1,
            "travelFeeRwf": 0,
            "totalFeeRwf": 1,
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    expected = lifecycle["profile"]["consultationFeeRwf"] + lifecycle["profile"]["travelFeeRwf"]
    assert body["totalFeeRwf"] == expected
    # clean up the extra visit
    api.post(f"/patient/visits/{body['id']}/cancel", headers=patient_headers, json={"reason": "test cleanup"})


def test_FT_30_double_booking_of_one_slot_is_refused(api, patient_headers, lifecycle):
    response = api.post(
        "/patient/visits",
        headers=patient_headers,
        json={
            "doctorId": lifecycle["doctor_id"],
            "slotId": lifecycle["slot"]["id"],
            "scheduledDate": lifecycle["slot_date"],
            "scheduledTime": "11:00",
            "conditionDescription": "Automated double booking check",
            "visitAddress": "KG 11 Ave",
            "district": "Gasabo",
            "paymentMethod": "cash_on_visit",
        },
    )
    assert response.status_code == 409


def test_FT_31_doctor_receives_the_request(lifecycle):
    requests = lifecycle["doctor_requests_before_accept"]
    assert any(v["id"] == lifecycle["visit"]["id"] for v in requests)


def test_FT_32_doctor_acceptance_confirms_and_notifies(api, patient_headers, lifecycle):
    response = lifecycle["acceptance"]
    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"

    notifications = api.get("/notifications", headers=patient_headers).json()
    assert any(
        n["referenceId"] == lifecycle["visit"]["id"] and "confirm" in n["title"].lower() for n in notifications
    )


def test_FT_36_visit_follows_the_execution_chain(api, lifecycle, visit_factory):
    visit_id = visit_factory(confirm=True)
    for status in ("on_the_way", "arrived", "in_consultation", "completed"):
        response = api.post(
            f"/doctor/visits/{visit_id}/status",
            headers=lifecycle["doctor_headers"],
            json={"status": status},
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status


def test_FT_37_backward_transition_is_refused(api, lifecycle, visit_factory):
    visit_id = visit_factory(confirm=True)
    for status in ("on_the_way", "arrived", "in_consultation", "completed"):
        api.post(f"/doctor/visits/{visit_id}/status", headers=lifecycle["doctor_headers"], json={"status": status})

    response = api.post(
        f"/doctor/visits/{visit_id}/status", headers=lifecycle["doctor_headers"], json={"status": "in_consultation"}
    )
    assert response.status_code == 400
    assert "Invalid status transition" in response.text


def test_FT_38_skipping_states_is_refused(api, lifecycle, visit_factory):
    visit_id = visit_factory(confirm=True)
    response = api.post(
        f"/doctor/visits/{visit_id}/status", headers=lifecycle["doctor_headers"], json={"status": "completed"}
    )
    assert response.status_code == 400


# ---------- Consultation and records (Group E) ----------
def test_FT_39_consultation_is_published_with_prescriptions(api, lifecycle, visit_factory):
    visit_id = visit_factory(confirm=True)
    for status in ("on_the_way", "arrived", "in_consultation"):
        api.post(f"/doctor/visits/{visit_id}/status", headers=lifecycle["doctor_headers"], json={"status": status})

    response = api.put(
        f"/doctor/visits/{visit_id}/consultation",
        headers=lifecycle["doctor_headers"],
        json={
            "consultationNotes": "Automated test: chest clear, mild sore throat.",
            "physicalExamination": "Temperature 37.4 C",
            "diagnosis": "Acute pharyngitis",
            "prescriptions": [
                {
                    "medicationName": "Amoxicillin",
                    "dosage": "500mg",
                    "frequency": "Three times daily",
                    "durationDays": 5,
                    "instructions": "Take after meals",
                },
                {
                    "medicationName": "Paracetamol",
                    "dosage": "500mg",
                    "frequency": "As needed",
                    "durationDays": 3,
                    "instructions": "",
                },
            ],
            "recommendations": ["Warm fluids", "Rest"],
            "publish": True,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["isDraft"] is False
    assert body["publishedAt"]
    assert len(body["prescriptions"]) == 2
    assert body["prescriptions"][0]["medicationName"] == "Amoxicillin"

    duplicate = api.put(
        f"/doctor/visits/{visit_id}/consultation",
        headers=lifecycle["doctor_headers"],
        json={"diagnosis": "Different diagnosis", "publish": True},
    )
    assert duplicate.status_code == 409  # FT-41: publishing twice is refused, no duplicate row


def test_FT_40_publishing_without_a_diagnosis_is_refused(api, lifecycle, visit_factory):
    visit_id = visit_factory(confirm=True)
    response = api.put(
        f"/doctor/visits/{visit_id}/consultation",
        headers=lifecycle["doctor_headers"],
        json={"consultationNotes": "", "diagnosis": "", "publish": True},
    )
    assert response.status_code == 400
    assert "Diagnosis is required" in response.text


def test_FT_42_patient_sees_own_published_record(api, patient_headers, lifecycle, visit_factory):
    visit_id = visit_factory(confirm=True)
    for status in ("on_the_way", "arrived", "in_consultation"):
        api.post(f"/doctor/visits/{visit_id}/status", headers=lifecycle["doctor_headers"], json={"status": status})
    published = api.put(
        f"/doctor/visits/{visit_id}/consultation",
        headers=lifecycle["doctor_headers"],
        json={
            "consultationNotes": "Automated record visibility check",
            "diagnosis": "Acute pharyngitis",
            "prescriptions": [{"medicationName": "Amoxicillin", "dosage": "500mg"}],
            "publish": True,
        },
    )
    assert published.status_code == 200, published.text

    records = api.get("/patient/records", headers=patient_headers).json()
    match = next((c for c in records["consultations"] if c["visitId"] == visit_id), None)
    assert match is not None
    assert match["diagnosis"] == "Acute pharyngitis"
    assert match["prescriptions"][0]["medicationName"] == "Amoxicillin"


def test_FT_44_visit_events_create_notifications(api, patient_headers, lifecycle):
    notifications = api.get("/notifications", headers=patient_headers).json()
    assert any(n["referenceId"] == lifecycle["visit"]["id"] for n in notifications)


def test_FT_45_notifications_can_be_marked_read(api, patient_headers):
    notifications = api.get("/notifications", headers=patient_headers).json()
    unread = next((n for n in notifications if not n["isRead"]), None)
    if unread is None:
        pytest.skip("BLOCKED: no unread notification available in this account")

    marked = api.post(f"/notifications/{unread['id']}/read", headers=patient_headers)
    assert marked.status_code == 200
    after = api.get("/notifications", headers=patient_headers).json()
    assert any(n["id"] == unread["id"] and n["isRead"] for n in after)

    assert api.post("/notifications/read-all", headers=patient_headers).status_code == 200
    assert all(n["isRead"] for n in api.get("/notifications", headers=patient_headers).json())


# ---------- Administration, payments and session (Group F) ----------
def test_FT_50_admin_metrics_return_real_counts(api, admin_headers):
    response = api.get("/admin/metrics", headers=admin_headers)
    assert response.status_code == 200
    metrics = response.json()
    assert metrics["totalDoctors"] >= 1
    assert metrics["totalVisits"] >= 1
    assert isinstance(metrics["revenueByCurrency"], dict)
    assert "avgRating" in metrics


def test_FT_51_metrics_are_forbidden_to_a_patient(api, patient_headers):
    assert api.get("/admin/metrics", headers=patient_headers).status_code == 403


def test_FT_48_unknown_payment_callback_is_ignored(api):
    response = api.post("/payments/callback", json={"depositId": "dep-does-not-exist"})
    assert response.status_code == 200
    assert response.json()["status"] == "IGNORED"


def test_FT_46_payment_initiation_requires_pawapay(api, patient_headers):
    config = api.get("/payments/config", headers=patient_headers)
    assert config.status_code == 200
    if not config.json().get("enabled"):
        pytest.skip("BLOCKED: PAWAPAY_API_TOKEN is not set on the server, so no sandbox deposit can be made")

    response = api.post(
        "/payments/deposits",
        headers=patient_headers,
        json={"phoneNumber": "+250788123456", "provider": "MTN_MOMO_RWA", "amount": 250, "currency": "RWF"},
    )
    assert response.status_code in (200, 201, 202)
