"""Phase 1 - Unit tests (white-box). No server needed.

These map to the UT-xx cases in the Software Testing Plan, Section 6.3.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from jose import jwt

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash, verify_password
from app.services import pawapay
from app.services.serializers import doctor_profile_out, iso, slot_out, user_out

pytestmark = pytest.mark.unit


def decode(token: str) -> dict:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


# ---------- JWT handling (REQ-25 / UT-05, UT-06, UT-07) ----------
def test_UT_05_valid_token_carries_the_user_id():
    token = create_access_token("usr-patient-001")
    payload = decode(token)
    assert payload["sub"] == "usr-patient-001"
    assert "exp" in payload


def test_UT_06_tampered_signature_is_rejected():
    token = create_access_token("usr-patient-001")
    head, body, signature = token.split(".")
    tampered = f"{head}.{body}.{signature[:-4]}AAAA"  # break the signature only
    with pytest.raises(Exception):
        decode(tampered)


def test_UT_07_expired_token_is_rejected():
    token = create_access_token("usr-patient-001", expires_delta=timedelta(minutes=-5))
    with pytest.raises(Exception):
        decode(token)


def test_UT_password_hash_round_trip():
    hashed = get_password_hash("Password123!")
    assert hashed != "Password123!"
    assert verify_password("Password123!", hashed) is True
    assert verify_password("wrong-password", hashed) is False


# ---------- Serializers (UT-08) ----------
def test_UT_08_serializer_keeps_camel_case_keys_and_nulls():
    now = datetime(2026, 11, 24, 9, 0, tzinfo=timezone.utc)
    user = SimpleNamespace(
        id="usr-doc-1",
        name="Dr. Test",
        email="doc@example.rw",
        phone="+250788000000",
        role="doctor",
        avatar_url=None,
        is_verified=True,
        is_active=True,
        created_at=now,
    )
    profile = SimpleNamespace(
        specialty="General Medicine",
        license_number="RMDC/1",
        qualifications=None,
        experience_years=None,
        coverage_districts=None,
        city=None,
        country=None,
        bio=None,
        languages=None,
        consultation_fee_rwf=None,
        travel_fee_rwf=None,
        currency=None,
        verification_status="approved",
        is_online=False,
        working_days=None,
        working_hours_start=None,
        working_hours_end=None,
    )
    out = doctor_profile_out(user, profile, rating=0, review_count=0, config={})

    for key in ("userId", "licenseNumber", "coverageDistricts", "consultationFeeRwf", "verificationStatus"):
        assert key in out
    assert out["userId"] == "usr-doc-1"
    assert out["coverageDistricts"] == []
    assert out["qualifications"] == []
    assert out["consultationFeeRwf"] == 0
    assert out["workingHours"] == {"start": "08:00", "end": "17:00"}


def test_UT_08b_iso_treats_naive_timestamps_as_utc():
    assert iso(None) is None
    assert iso(datetime(2026, 11, 24, 9, 0)) == "2026-11-24T09:00:00+00:00"


def test_UT_08c_slot_serializer_uses_camel_case():
    slot = SimpleNamespace(
        id="slot-1", doctor_id="usr-doc-1", date="2026-11-24",
        start_time="09:00", end_time="09:30", is_booked=False, is_blocked=False,
    )
    out = slot_out(slot)
    assert out == {
        "id": "slot-1",
        "doctorId": "usr-doc-1",
        "date": "2026-11-24",
        "startTime": "09:00",
        "endTime": "09:30",
        "isBooked": False,
        "isBlocked": False,
    }


# ---------- PawaPay request builder (UT-17) ----------
def test_UT_17_pawapay_deposit_payload_is_well_formed(monkeypatch):
    captured: dict = {}

    async def fake_request(method, path, payload=None):
        captured.update(method=method, path=path, payload=payload)
        return {"status": "ACCEPTED", "depositId": "dep-1"}

    monkeypatch.setattr(pawapay, "_request", fake_request)

    result = asyncio.run(
        pawapay.initiate_deposit(
            deposit_id="dep-1",
            amount=5000,
            currency="rwf",
            phone_number="250788123456",
            provider="MTN_MOMO_RWA",
            client_reference_id="visit-1",
            customer_message="HomeCare visit",
        )
    )

    assert result["status"] == "ACCEPTED"
    assert captured["method"] == "POST"
    assert captured["path"] == "/v2/deposits"
    body = captured["payload"]
    assert body["depositId"] == "dep-1"
    assert body["amount"] == "5000"  # whole amount: no decimals
    assert body["currency"] == "RWF"
    assert body["payer"]["accountDetails"]["phoneNumber"] == "250788123456"
    assert body["clientReferenceId"] == "visit-1"


def test_UT_17b_msisdn_and_amount_formatting():
    assert pawapay.normalize_msisdn("+250 788 123 456") == "250788123456"
    assert pawapay.normalize_msisdn("0788 123 456", prefix="250") == "250788123456"
    assert pawapay.format_amount(5000) == "5000"
    assert pawapay.format_amount(250.5) == "250.50"
