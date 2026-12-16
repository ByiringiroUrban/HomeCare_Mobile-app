"""White-box (unit) tests - no server needed.

These look inside the code and run every branch of the small helper
functions: token signing, password hashing, serializer defaults and the
PawaPay formatter. They map to UT-05..UT-08 and UT-17 in the test plan.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from jose import jwt

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash, verify_password
from app.services import pawapay
from app.services.serializers import iso, slot_out

pytestmark = pytest.mark.unit


def decode(token: str) -> dict:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


# ---------- Branch 1: token payload (UT-05) ----------
def test_WB_01_token_has_subject_and_expiry_window():
    before = datetime.now(timezone.utc)
    payload = decode(create_access_token("usr-wb-1"))
    assert payload["sub"] == "usr-wb-1"
    exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    assert exp > before


def test_WB_02_custom_expiry_delta_is_applied():
    payload = decode(create_access_token("usr-wb-2", expires_delta=timedelta(minutes=3)))
    exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    assert exp - datetime.now(timezone.utc) < timedelta(minutes=4)


# ---------- Branch 2: password hash and verify ----------
def test_WB_03_hash_uses_a_random_salt():
    a = get_password_hash("Password123!")
    b = get_password_hash("Password123!")
    assert a != b
    assert verify_password("Password123!", a) and verify_password("Password123!", b)


def test_WB_04_verify_returns_false_on_wrong_secret():
    hashed = get_password_hash("Password123!")
    assert verify_password("", hashed) is False
    assert verify_password("password123!", hashed) is False


# ---------- Branch 3: serializer defaults (UT-08) ----------
def test_WB_05_iso_none_and_naive_branches():
    assert iso(None) is None
    assert iso(datetime(2026, 1, 2, 3, 4)) == "2026-01-02T03:04:00+00:00"
    aware = datetime(2026, 1, 2, 3, 4, tzinfo=timezone.utc)
    assert iso(aware) == "2026-01-02T03:04:00+00:00"


def test_WB_06_slot_out_keeps_false_flags():
    slot = SimpleNamespace(
        id="s1", doctor_id="d1", date="2026-12-20",
        start_time="08:00", end_time="08:30", is_booked=True, is_blocked=True,
    )
    out = slot_out(slot)
    assert out["isBooked"] is True and out["isBlocked"] is True
    assert set(out) == {"id", "doctorId", "date", "startTime", "endTime", "isBooked", "isBlocked"}


# ---------- Branch 4: PawaPay formatters (UT-17) ----------
def test_WB_07_amount_format_two_branches():
    assert pawapay.format_amount(5000) == "5000"          # whole number
    assert pawapay.format_amount(250.5) == "250.50"       # decimal part


def test_WB_08_msisdn_format_two_branches():
    assert pawapay.normalize_msisdn("+250 788 123 456") == "250788123456"  # already has prefix
    assert pawapay.normalize_msisdn("0788 123 456", prefix="250") == "250788123456"  # local 0 replaced
