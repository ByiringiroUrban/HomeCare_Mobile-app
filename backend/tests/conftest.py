"""Shared fixtures for the HomeCare automated test suite (pytest = Python's JUnit).

Run from the backend folder:

    ./venv/Scripts/python.exe -m pytest -v

The API must be running on 127.0.0.1:8000 and the database must be reachable
(the shared Neon test database). The suite creates its own doctor account,
slots and visits and deletes them again at the end.
"""
import asyncio
import itertools
import os
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import delete, select, update

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import AsyncSessionLocal, engine  # noqa: E402
from app.models.domain import (  # noqa: E402
    AvailabilitySlot,
    Complaint,
    ConsultationRecord,
    LabSample,
    Notification,
    Payment,
    ResultDocument,
    Review,
    Visit,
)
from app.models.user import DoctorProfile, User  # noqa: E402

API_URL = os.getenv("HOMECARE_API_URL", "http://127.0.0.1:8000/api/v1").rstrip("/")
ROOT_URL = API_URL.split("/api/")[0]

ADMIN = ("admin@homecare.rw", "AdminHomeCare2026!")
PATIENT = ("diane.uwase@example.rw", "Password123!")
PASSWORD = "Password123!"


# --------------------------------------------------------------------------- #
# Database helpers (used only to verify an e-mail and to clean up test rows)
# --------------------------------------------------------------------------- #
async def _mark_verified(email: str) -> None:
    """Skip the e-mailed OTP for the test doctor so the run needs no mailbox."""
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.email == email).values(is_verified=True))
        await db.commit()
    await engine.dispose()


async def _delete_visits(visit_ids: list[str]) -> None:
    if not visit_ids:
        return
    async with AsyncSessionLocal() as db:
        await db.execute(delete(Complaint).where(Complaint.visit_id.in_(visit_ids)))
        await db.execute(delete(Review).where(Review.visit_id.in_(visit_ids)))
        await db.execute(delete(ConsultationRecord).where(ConsultationRecord.visit_id.in_(visit_ids)))
        await db.execute(delete(LabSample).where(LabSample.visit_id.in_(visit_ids)))
        await db.execute(delete(ResultDocument).where(ResultDocument.visit_id.in_(visit_ids)))
        await db.execute(delete(Notification).where(Notification.reference_id.in_(visit_ids)))
        await db.execute(delete(Payment).where(Payment.reference.in_(visit_ids)))
        await db.execute(delete(Visit).where(Visit.id.in_(visit_ids)))
        await db.commit()
    await engine.dispose()


async def _delete_doctor(email: str) -> None:
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == email))).scalars().first()
        if not user:
            return
        visit_ids = (await db.execute(select(Visit.id).where(Visit.doctor_id == user.id))).scalars().all()
        await db.execute(delete(Complaint).where(Complaint.visit_id.in_(visit_ids)))
        await db.execute(delete(Review).where(Review.visit_id.in_(visit_ids)))
        await db.execute(delete(ConsultationRecord).where(ConsultationRecord.visit_id.in_(visit_ids)))
        await db.execute(delete(LabSample).where(LabSample.visit_id.in_(visit_ids)))
        await db.execute(delete(ResultDocument).where(ResultDocument.visit_id.in_(visit_ids)))
        await db.execute(delete(Notification).where(Notification.reference_id.in_(visit_ids)))
        await db.execute(delete(Payment).where(Payment.reference.in_(visit_ids)))
        await db.execute(delete(Visit).where(Visit.doctor_id == user.id))
        await db.execute(delete(AvailabilitySlot).where(AvailabilitySlot.doctor_id == user.id))
        await db.execute(delete(Notification).where(Notification.recipient_user_id == user.id))
        await db.execute(delete(DoctorProfile).where(DoctorProfile.user_id == user.id))
        await db.execute(delete(User).where(User.id == user.id))
        await db.commit()
    await engine.dispose()


# --------------------------------------------------------------------------- #
# HTTP fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def api():
    """One HTTP client for the whole run. Skips clearly when the API is down."""
    try:
        health = httpx.get(f"{ROOT_URL}/health", timeout=90)
    except httpx.HTTPError as exc:
        pytest.skip(f"BLOCKED: API not reachable at {ROOT_URL} ({exc}). Start uvicorn first.")
    if health.status_code != 200:
        pytest.skip(f"BLOCKED: health check returned HTTP {health.status_code}.")
    with httpx.Client(base_url=API_URL, timeout=120) as client:
        yield client


def login(api: httpx.Client, identifier: str, password: str) -> httpx.Response:
    return api.post("/auth/login", json={"identifier": identifier, "password": password})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def admin_session(api):
    response = login(api, *ADMIN)
    assert response.status_code == 200, f"admin login failed: {response.status_code} {response.text}"
    body = response.json()
    return {"token": body["accessToken"], "user": body["user"], "headers": bearer(body["accessToken"])}


@pytest.fixture(scope="session")
def patient_session(api):
    response = login(api, *PATIENT)
    assert response.status_code == 200, f"patient login failed: {response.status_code} {response.text}"
    body = response.json()
    return {"token": body["accessToken"], "user": body["user"], "headers": bearer(body["accessToken"])}


@pytest.fixture(scope="session")
def admin_headers(admin_session):
    return admin_session["headers"]


@pytest.fixture(scope="session")
def patient_headers(patient_session):
    return patient_session["headers"]


# --------------------------------------------------------------------------- #
# One complete doctor + slot + visit, created through the real API
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def lifecycle(api, admin_headers, patient_headers):
    suffix = uuid.uuid4().hex[:8]
    email = f"pytest.doctor.{suffix}@homecare.test"
    license_number = f"PYT/{suffix}"
    slot_date = (date.today() + timedelta(days=3)).isoformat()

    registration = api.post(
        "/auth/register/doctor",
        json={
            "name": f"Dr. Pytest {suffix}",
            "email": email,
            "phone": f"+25078{suffix[:7].translate(str.maketrans('abcdef', '123456'))}",
            "password": PASSWORD,
            "specialty": "General Medicine",
            "licenseNumber": license_number,
            "experienceYears": 7,
            "qualifications": ["MBChB (pytest)"],
            "coverageDistricts": ["Gasabo", "Kicukiro"],
            "city": "Kigali",
            "country": "RW",
        },
    )
    assert registration.status_code == 201, f"doctor registration failed: {registration.status_code} {registration.text}"
    doctor_id = registration.json()["user"]["id"]

    # Unverified doctor must not get a session yet (REQ-04 / FT-04)
    early_login = login(api, email, PASSWORD)

    asyncio.run(_mark_verified(email))
    session = login(api, email, PASSWORD)
    assert session.status_code == 200, f"verified doctor login failed: {session.status_code} {session.text}"
    doctor_headers = bearer(session.json()["accessToken"])

    # Before approval the doctor must not be visible to patients (REQ-09 / FT-13)
    directory_before = api.get("/doctors", headers=patient_headers).json()
    queue = api.get("/admin/doctors", headers=admin_headers)
    assert queue.status_code == 200, f"admin queue failed: {queue.status_code} {queue.text}"
    pending_ids = [d["userId"] for d in queue.json() if d["verificationStatus"] == "pending"]

    approval = api.patch(
        f"/admin/doctors/{doctor_id}/verification", headers=admin_headers, json={"status": "approved"}
    )
    assert approval.status_code == 200, f"approval failed: {approval.status_code} {approval.text}"

    profile = api.get("/doctor/profile", headers=doctor_headers)
    assert profile.status_code == 200, f"profile failed: {profile.status_code} {profile.text}"
    profile_body = profile.json()

    directory_after = api.get("/doctors", headers=patient_headers).json()

    slot = api.post(
        "/doctor/slots",
        headers=doctor_headers,
        json={"date": slot_date, "startTime": "11:00", "endTime": "11:30"},
    )
    assert slot.status_code == 201, f"slot creation failed: {slot.status_code} {slot.text}"
    slot_body = slot.json()

    details = api.get(f"/doctors/{doctor_id}", headers=patient_headers).json()

    booking = api.post(
        "/patient/visits",
        headers=patient_headers,
        json={
            "doctorId": doctor_id,
            "slotId": slot_body["id"],
            "scheduledDate": slot_date,
            "scheduledTime": "11:00",
            "conditionDescription": "Automated test: cough for two days",
            "commonSymptoms": ["Persistent Cough"],
            "visitAddress": "KG 11 Ave, House 7",
            "district": "Gasabo",
            "paymentMethod": "cash_on_visit",
        },
    )
    assert booking.status_code == 201, f"booking failed: {booking.status_code} {booking.text}"
    visit = booking.json()

    doctor_requests_before_accept = api.get("/doctor/visits", headers=doctor_headers).json()
    acceptance = api.post(f"/doctor/visits/{visit['id']}/accept", headers=doctor_headers)
    assert acceptance.status_code == 200, f"accept failed: {acceptance.status_code} {acceptance.text}"

    data = {
        "email": email,
        "doctor_id": doctor_id,
        "license_number": license_number,
        "doctor_headers": doctor_headers,
        "slot": slot_body,
        "slot_date": slot_date,
        "visit": visit,
        "registration": registration,
        "early_login": early_login,
        "directory_before": directory_before,
        "pending_ids": pending_ids,
        "approval": approval,
        "profile": profile_body,
        "directory_after": directory_after,
        "details": details,
        "doctor_requests_before_accept": doctor_requests_before_accept,
        "acceptance": acceptance,
    }
    yield data

    asyncio.run(_delete_visits([visit["id"]]))
    asyncio.run(_delete_doctor(email))


@pytest.fixture(scope="session")
def visit_factory(api, lifecycle, patient_headers):
    """Create extra visits for this doctor, with unique date/time, and clean them up."""
    created: list[str] = []
    counter = itertools.count(1)

    def make(confirm: bool = True, day: int = 5) -> str:
        n = next(counter)
        scheduled_date = (date.today() + timedelta(days=day + n // 48)).isoformat()
        scheduled_time = f"{9 + (n // 6) % 12:02d}:{(n % 6) * 10:02d}"
        response = api.post(
            "/patient/visits",
            headers=patient_headers,
            json={
                "doctorId": lifecycle["doctor_id"],
                "scheduledDate": scheduled_date,
                "scheduledTime": scheduled_time,
                "conditionDescription": "Automated test visit for the status flow",
                "visitAddress": "KG 11 Ave, House 7",
                "district": "Gasabo",
                "paymentMethod": "cash_on_visit",
            },
        )
        assert response.status_code == 201, f"factory booking failed: {response.status_code} {response.text}"
        visit_id = response.json()["id"]
        created.append(visit_id)
        if confirm:
            accepted = api.post(f"/doctor/visits/{visit_id}/accept", headers=lifecycle["doctor_headers"])
            assert accepted.status_code == 200, f"factory accept failed: {accepted.status_code} {accepted.text}"
        return visit_id

    yield make
    asyncio.run(_delete_visits(created))
