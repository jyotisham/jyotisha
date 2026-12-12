"""Optional delegation of intensive computations to the jyotishar Rust
backend (https://github.com/jyotisham/jyotishar).

Python jyotisha remains the public API / shell (objects, writers,
festival rules, transliteration); when enabled, hot paths -- ephemeris
evaluations and the Vaara festival assigner -- are computed by a
long-lived ``jyotishar serve`` subprocess over a JSON-lines protocol
(see jyotishar's src/serve.rs).

Enable with ``JYOTISHA_USE_RUST=1``.  The binary is located via
``JYOTISHAR_BIN``, then ``PATH``, then a sibling ``jyotishar`` checkout
(dev tree) / common install locations.  The packed DE441 kernel is
found by jyotishar itself (``JYOTISHAR_KERNEL`` or the usual
``~/.cache/jyotisha`` locations).  On any failure the client disables
itself (once, with a warning) and callers fall back to the pure-Python
paths, so results are identical either way (up to the documented
sub-arcsecond ephemeris differences between the Rust packed kernel and
the astropy tiers).
"""

import json
import logging
import os
import shutil
import subprocess
import threading
from pathlib import Path

log = logging.getLogger(__name__)

_DISABLED = False
_CLIENT = None
_CLIENT_LOCK = threading.Lock()


def enabled():
  return (not _DISABLED) and os.environ.get("JYOTISHA_USE_RUST", "").lower() in ("1", "true", "yes")


def disable(exc=None):
  """Permanently (for this process) fall back to pure Python."""
  global _DISABLED
  if not _DISABLED:
    _DISABLED = True
    log.warning("jyotishar Rust backend unavailable (%s); using pure-Python paths.", exc)


def find_binary():
  env_bin = os.environ.get("JYOTISHAR_BIN")
  if env_bin and os.path.isfile(env_bin):
    return env_bin
  on_path = shutil.which("jyotishar")
  if on_path:
    return on_path
  here = Path(__file__).resolve()
  candidates = [
    # Dev tree: <...>/jyotisham/jyotisha/jyotisha/rust_client.py with the
    # jyotishar checkout as a sibling of the jyotisha repo.
    here.parents[2] / "jyotishar" / "target" / "release" / "jyotishar",
    here.parents[2] / "jyotishar" / "target" / "debug" / "jyotishar",
    Path.home() / ".cargo" / "bin" / "jyotishar",
    Path.home() / ".local" / "bin" / "jyotishar",
  ]
  for cand in candidates:
    if cand.is_file() and os.access(cand, os.X_OK):
      return str(cand)
  return None


class RustError(RuntimeError):
  """The Rust backend answered ok:false (an application-level error,
  e.g. unknown body).  Distinct from transport failures, which disable
  the backend for the rest of the process."""


class RustClient:
  """A single long-lived ``jyotishar serve`` process (thread-safe)."""

  def __init__(self, binary=None):
    self.binary = binary or find_binary()
    if not self.binary:
      raise RuntimeError("jyotishar binary not found (set JYOTISHAR_BIN or put it on PATH)")
    self._lock = threading.Lock()
    self._proc = subprocess.Popen(
      [self.binary, "serve"],
      stdin=subprocess.PIPE,
      stdout=subprocess.PIPE,
      stderr=subprocess.DEVNULL,
      text=True,
      bufsize=1,
    )

  def request(self, payload):
    line = json.dumps(payload)
    with self._lock:
      if self._proc.poll() is not None:
        raise ConnectionError("jyotishar serve exited with code %s" % self._proc.returncode)
      self._proc.stdin.write(line + "\n")
      self._proc.stdin.flush()
      resp_line = self._proc.stdout.readline()
    if not resp_line:
      raise ConnectionError("jyotishar serve closed stdout unexpectedly")
    resp = json.loads(resp_line)
    if not resp.get("ok"):
      raise RustError("jyotishar error: %s" % resp.get("error"))
    return resp

  def ping(self):
    return self.request({"op": "ping"})

  def ecliptic(self, body, jd, topo=None):
    resp = self.request({"op": "ecliptic", "body": body, "jd": jd,
                          "topo": list(topo) if topo is not None else None})
    lon, lat, dist = resp["result"]
    return float(lon), float(lat), float(dist)

  def equatorial(self, body, jd, topo=None):
    resp = self.request({"op": "equatorial", "body": body, "jd": jd,
                          "topo": list(topo) if topo is not None else None})
    ra, dec = resp["result"]
    return float(ra), float(dec)

  def altaz(self, body, jd, longitude_deg, latitude_deg, altitude_m=0.0):
    resp = self.request({"op": "altaz", "body": body, "jd": jd,
                          "lon": longitude_deg, "lat": latitude_deg, "alt": altitude_m})
    alt, az = resp["result"]
    return float(alt), float(az)

  def rise(self, body, jd_start, longitude_deg, latitude_deg, altitude_m=0.0):
    resp = self.request({"op": "rise", "body": body, "jd_start": jd_start,
                          "lon": longitude_deg, "lat": latitude_deg, "alt": altitude_m})
    jd, az = resp["result"]
    return float(jd), float(az)

  def set_(self, body, jd_start, longitude_deg, latitude_deg, altitude_m=0.0):
    resp = self.request({"op": "set", "body": body, "jd_start": jd_start,
                          "lon": longitude_deg, "lat": latitude_deg, "alt": altitude_m})
    jd, az = resp["result"]
    return float(jd), float(az)

  def phenomena(self, body, jd, topo=None):
    resp = self.request({"op": "phenomena", "body": body, "jd": jd,
                          "topo": list(topo) if topo is not None else None})
    elong, diam, mag = resp["result"]
    return float(elong), float(diam), float(mag)

  def solar_eclipse(self, jd_start, longitude_deg, latitude_deg, altitude_m=0.0, max_search_days=1830.0):
    return self._eclipse("solar_eclipse", jd_start, longitude_deg, latitude_deg, altitude_m, max_search_days)

  def lunar_eclipse(self, jd_start, longitude_deg, latitude_deg, altitude_m=0.0, max_search_days=1830.0):
    return self._eclipse("lunar_eclipse", jd_start, longitude_deg, latitude_deg, altitude_m, max_search_days)

  def _eclipse(self, op, jd_start, longitude_deg, latitude_deg, altitude_m, max_search_days):
    resp = self.request({"op": op, "jd_start": jd_start, "lon": longitude_deg,
                          "lat": latitude_deg, "alt": altitude_m,
                          "max_search_days": max_search_days})
    return resp["result"]  # EclipseInfo-shaped dict, or None

  def star(self, star, jd):
    resp = self.request({"op": "star", "star": star, "jd": jd})
    return float(resp["result"])

  def ascendant(self, jd, latitude_deg, longitude_deg):
    resp = self.request({"op": "ascendant", "jd": jd, "lat": latitude_deg, "lon": longitude_deg})
    return float(resp["result"])

  def daily(self, date_str, lat, lon, tz_offset, ayanamsha="chitra", lunar="amaanta"):
    return self.request({"op": "daily", "date": date_str, "lat": lat, "lon": lon,
                          "tz_offset": tz_offset, "ayanamsha": ayanamsha, "lunar": lunar})["day"]

  def range(self, start_str, end_str, lat, lon, tz_offset, ayanamsha="chitra", lunar="amaanta",
            festivals=False, festivals_solar=False, festivals_rule_lookup=False,
            festivals_tithi=False, festivals_ecliptic=False,
            festivals_ecliptic_post_clear=False, festivals_nirnaya=False,
            tropical_month_start=None,
            rules_dir=None, seed_festivals=None, seed_intervals=None,
            aparaahna_as_second_half=None,
            prefer_eight_fold_day_division=None, julian_handling=None):
    payload = {"op": "range", "start": start_str, "end": end_str, "lat": lat, "lon": lon,
               "tz_offset": tz_offset, "ayanamsha": ayanamsha, "lunar": lunar,
               "festivals": festivals, "festivals_solar": festivals_solar,
               "festivals_rule_lookup": festivals_rule_lookup,
               "festivals_tithi": festivals_tithi,
               "festivals_ecliptic": festivals_ecliptic,
               "festivals_ecliptic_post_clear": festivals_ecliptic_post_clear,
               "festivals_nirnaya": festivals_nirnaya}
    if seed_intervals is not None:
      payload["seed_intervals"] = seed_intervals
    if tropical_month_start is not None:
      payload["tropical_month_start"] = tropical_month_start
    if aparaahna_as_second_half is not None:
      payload["aparaahna_as_second_half"] = aparaahna_as_second_half
    if prefer_eight_fold_day_division is not None:
      payload["prefer_eight_fold_day_division"] = prefer_eight_fold_day_division
    if julian_handling is not None:
      payload["julian_handling"] = julian_handling
    if rules_dir is not None:
      payload["rules_dir"] = rules_dir
    if seed_festivals is not None:
      payload["seed_festivals"] = seed_festivals
    return self.request(payload)

  def close(self):
    try:
      if self._proc.poll() is None:
        self._proc.stdin.close()
        self._proc.terminate()
    except Exception:
      pass


def get_client():
  """The shared client, or None (with a one-time warning) if unavailable.
  Returns None immediately when JYOTISHA_USE_RUST is not enabled."""
  global _CLIENT
  if not enabled():
    return None
  if _CLIENT is not None:
    return _CLIENT
  with _CLIENT_LOCK:
    if _CLIENT is not None:
      return _CLIENT
    try:
      _CLIENT = RustClient()
      _CLIENT.ping()
    except Exception as exc:
      disable(exc)
      return None
    return _CLIENT
