"""Tests for the optional jyotishar (Rust) backend delegation.

Skipped unless JYOTISHA_USE_RUST=1 and a jyotishar binary + packed
kernel are available (local dev only; CI has neither).
"""

import os

import pytest

from jyotisha import rust_client


def _rust_ready():
  if os.environ.get("JYOTISHA_USE_RUST", "").lower() not in ("1", "true", "yes"):
    return False
  if rust_client._DISABLED or rust_client.find_binary() is None:
    return False
  # Kernel presence is jyotishar's concern; a failed ping disables and
  # get_client() then returns None.
  return rust_client.get_client() is not None


pytestmark = pytest.mark.skipif(not _rust_ready(), reason="jyotishar backend not available")


def test_ping():
  client = rust_client.get_client()
  assert client.ping()["ok"] is True


def test_ecliptic_moon_matches_python_reference():
  client = rust_client.get_client()
  lon, lat, dist = client.ecliptic("moon", 2458484.5)
  # Python (astropy DE430 tier) reference at this JD.
  assert abs(lon - 222.3700999745698) < 0.01
  assert abs(lat - 5.07920754446224) < 0.01
  assert dist == pytest.approx(387046.5314464097, rel=1e-4)


def test_daily_range_and_vaara():
  client = rust_client.get_client()
  day = client.daily("2019-01-01", 13.09, 80.27, 5.5)
  assert day["tithi_at_sunrise"] == 26
  assert day["nakshatra_at_sunrise"] == 15
  assert day["lunar_month_index"] == 9.0
  assert abs(day["jd_sunrise"] - 2458484.5450240234) < 1e-3
