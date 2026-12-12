"""Ephemeris backend: planetary positions, rise/set, eclipses and related
astronomical quantities, computed with astropy (BSD-3) instead of the
AGPL-licensed Swiss Ephemeris (pyswisseph).

This module is the single layer through which the rest of jyotisha accesses
ephemeris data (see the note in jyotisha/__init__.py).  Conventions, chosen to
match the previous Swiss Ephemeris behaviour as closely as possible:

- Julian days are UTC (as they were for swisseph's ``*_ut`` functions, and as
  the rest of this codebase treats them).
- Geocentric longitudes/latitudes are ecliptic coordinates *of date*
  (tropical, true equinox of date), obtained from astropy's
  ``GeocentricTrueEcliptic(equinox=<date>)``.  Note that the equinox must be
  set to the date -- astropy's default is J2000, which introduces a spurious
  precession offset of ~50 arcsec/year from J2000.
- RA/Dec are obtained by rotating the ecliptic-of-date vector by the *mean*
  obliquity of date.  Empirically this agrees with Swiss Ephemeris'
  ``FLG_EQUATORIAL`` output to ~8 arcsec.
- Rise/set is the crossing of *geometric* altitude 0 by the body's centre
  (Swiss flags ``BIT_DISC_CENTER | BIT_NO_REFRACTION``), as seen from the
  observer's geodetic position.

Positions are sampled from astropy on a coarse grid (40-day blocks) and
interpolated with cubic splines (stored as cubic Hermite segments).  A
0.25-0.5 day sampling reproduces even the Moon's longitude to <0.3 arcsec,
while making the many root-finding evaluations in this codebase fast
(astropy scalar calls are ~200x slower than the old C library).

Ephemeris selection (default accurate range 1000-2100 CE, with fallbacks
outside it, to maximise the accurate historical range):

- Windows within 1000-2100 that also lie within JPL DE430's coverage
  (~1550-2650 CE) use DE430 itself (downloaded once into astropy's cache,
  ~120 MB; sub-arcsec planetary positions).
- Windows outside that intersection (1000-1550, and beyond 2100) use a
  locally present slim/packed DE441 kernel (built by the companion
  grahachAra package, https://github.com/jyotisham/grahachAra -- see
  _find_de441_tier) when one is found, giving accurate positions over
  ~13200 BCE to 17191 CE.
- Otherwise they use astropy's built-in (ERFA) polynomial ephemeris,
  which returns values for any date but degrades outside ~1900-2100
  (arcminutes for the Moon by ~1000 CE, worse earlier).  If a preferred
  tier fails (e.g. DE430 download offline), the next tier is tried.
- Setting ``JYOTISHA_ASTROPY_EPHEMERIS`` (e.g. ``de441``, a URL, or a local
  .bsp path) forces that ephemeris for all windows -- DE441 covers
  ~13200 BCE to 17191 CE at the cost of a multi-GB download.  On failure
  the backend again falls back to the built-in ephemeris with a warning.

Rahu/Ketu use the Moon's *mean* node (as the siddhantas and printed
panchaangas reckon them; the true node swings ~1.7 degrees about it),
computed from Meeus/Simon mean elements plus nutation in longitude.
"""

import bisect
import logging
import math
import os
import warnings
from typing import NamedTuple, Optional

import numpy

# Astropy is imported lazily-at-import-time inside functions that sample the
# ephemeris, but the module-level import here is cheap and this module is only
# imported when ephemeris computations are actually needed via body.py etc.
import erfa
from astropy.coordinates import GeocentricTrueEcliptic, get_body
from astropy.time import Time
import astropy.units as u
from scipy.interpolate import CubicSpline
from scipy.optimize import brentq, minimize_scalar

# Optional forced ephemeris (name/URL/path understood by astropy), see module
# docstring.  Deliberately not applied via solar_system_ephemeris.set() at
# import time: that would trigger downloads on import.
_ENV_EPHEMERIS = os.environ.get("JYOTISHA_ASTROPY_EPHEMERIS") or None
# Default accurate range (1000-01-01 to 2100-01-01) and JPL DE430's own
# coverage (1550-01-01 to 2650-01-01), as Julian days.
_DEFAULT_RANGE_JD = (2086302.5, 2488069.5)
_DE430_COVERAGE_JD = (2287185.5, 2688952.5)
_de430_unavailable = False

# Optional jyotishar (Rust) backend: when JYOTISHA_USE_RUST=1, the hot
# ephemeris entry points below delegate to `jyotishar serve` (see
# jyotisha/rust_client.py) and fall back to the astropy paths here on
# any failure.  Rahu/Ketu stay on the Python side (their mean-node
# convention includes a nutation term the Rust port has not yet
# replicated bit-for-bit).
try:
  from jyotisha import rust_client as _rust_client_module
except Exception:  # pragma: no cover - import only fails in exotic setups
  _rust_client_module = None


def _rust_try(fn):
  """fn(client) via the Rust backend, or None to use the Python path.
  Application-level Rust errors (e.g. an unsupported body) fall back
  per-call; transport failures disable the backend for the process."""
  if _rust_client_module is None:
    return None
  client = _rust_client_module.get_client()
  if client is None:
    return None
  try:
    return fn(client)
  except _rust_client_module.RustError:
    return None
  except Exception as exc:
    _rust_client_module.disable(exc)
    return None


def _ephemeris_candidates(jd):
  """Ordered (kind, value) ephemeris tiers to try for a window at jd:
  kind is "astropy" (value is an astropy ephemeris name/URL/path) or
  "de441_slim" (value is a slim .npz kernel path, built and read by the
  grahachAra package, https://github.com/jyotisham/grahachAra).

  Default: DE430 within the default 1000-2100 range intersected with
  DE430's coverage, then a locally present slim DE441 kernel, then
  astropy's built-in ephemeris.  An env-forced ephemeris goes first."""
  if _ENV_EPHEMERIS:
    if _ENV_EPHEMERIS.endswith(".npz"):
      return [("de441_slim", _ENV_EPHEMERIS), ("astropy", "builtin")]
    return [("astropy", _resolve_ephemeris_value(_ENV_EPHEMERIS)), ("astropy", "builtin")]
  candidates = []
  if (
    not _de430_unavailable
    and _DEFAULT_RANGE_JD[0] <= jd <= _DEFAULT_RANGE_JD[1]
    and _DE430_COVERAGE_JD[0] <= jd <= _DE430_COVERAGE_JD[1]
  ):
    candidates.append(("astropy", "de430"))
  de441 = _find_de441_tier()
  if de441 is not None and not (de441[0] == "de441_slim" and _slim_unavailable):
    candidates.append(de441)
  candidates.append(("astropy", "builtin"))
  deduped = []
  for cand in candidates:
    if cand not in deduped:
      deduped.append(cand)
  return deduped


def _ephemeris_for_jd(jd):
  """First-choice ephemeris tier for jd (see _ephemeris_candidates)."""
  return _ephemeris_candidates(jd)[0]


def _resolve_ephemeris_value(value):
  """Resolve an ephemeris identifier (astropy name/URL/path) to one astropy
  can use directly, decompressing a local ``.gz`` kernel if needed (jplephem
  cannot read gzip-compressed SPK files)."""
  if isinstance(value, str) and value.endswith(".gz") and os.path.isfile(value):
    return _decompress_kernel_gz(value)
  return value


def _decompress_kernel_gz(gz_path):
  """Decompress a gzipped SPK kernel next to the cache dir, once."""
  import gzip
  import shutil

  cache_dir = os.path.expanduser("~/.cache/jyotisha")
  os.makedirs(cache_dir, exist_ok=True)
  base = os.path.basename(gz_path)[: -len(".gz")]
  out_path = os.path.join(cache_dir, base)
  gz_mtime = os.path.getmtime(gz_path)
  if os.path.isfile(out_path) and os.path.getmtime(out_path) >= gz_mtime:
    return out_path
  tmp_path = out_path + ".tmp"
  with gzip.open(gz_path, "rb") as fin, open(tmp_path, "wb") as fout:
    shutil.copyfileobj(fin, fout, length=1 << 20)
  os.replace(tmp_path, out_path)
  return out_path


_de441_tier_cache = "unchecked"
_slim_unavailable = False


def _find_de441_tier():
  """Widest-range tier: a locally present DE441 kernel (~13200 BCE to
  17191 CE), if the user has fetched one (full kernel ~3.3 GB; prefer the
  slim/packed .npz built by grahachAra's fetch_slim_de441.py, which drops
  Uranus/Neptune/Pluto segments).  Locations searched,
  in order: $JYOTISHA_DE441_PATH, ~/.cache/jyotisha/de441_slim.npz,
  ~/Documents/jyotisha/de441_slim.npz, then full .bsp[.gz] at
  ~/.cache/jyotisha/ and ~/Documents/jyotisha/.  A ``.gz`` kernel is
  decompressed on first use.  Returns ("de441_slim", path) /
  ("astropy", path) or None; searched only once per process."""
  global _de441_tier_cache
  if _de441_tier_cache != "unchecked":
    return _de441_tier_cache
  result = None
  candidates = []
  env_path = os.environ.get("JYOTISHA_DE441_PATH")
  if env_path:
    candidates.append(os.path.expanduser(env_path))
  candidates += [
    os.path.expanduser("~/.cache/jyotisha/de441_helio_packed.npz"),
    os.path.expanduser("~/Documents/jyotisha/de441_helio_packed.npz"),
    os.path.expanduser("~/.cache/jyotisha/de441_slim.npz"),
    os.path.expanduser("~/Documents/jyotisha/de441_slim.npz"),
    os.path.expanduser("~/.cache/jyotisha/de441.bsp"),
    os.path.expanduser("~/.cache/jyotisha/de441.bsp.gz"),
    os.path.expanduser("~/Documents/jyotisha/de441.bsp"),
    os.path.expanduser("~/Documents/jyotisha/de441.bsp.gz"),
  ]
  for cand in candidates:
    if os.path.isfile(cand):
      if cand.endswith(".npz"):
        result = ("de441_slim", cand)
      else:
        result = ("astropy", _resolve_ephemeris_value(cand))
      break
  _de441_tier_cache = result
  return result


# Slim/packed DE441 kernel evaluation is provided by the grahachara package
# (https://github.com/jyotisham/grahachAra): see _find_de441_tier above for
# where such a kernel is searched for, and grahachara's README/scripts for
# how to build one.  grahachara returns apparent geocentric equatorial-J2000
# vectors; we rotate them to ecliptic-of-date here.
_grahachara_kernels = {}


def _grahachara_kernel(path):
  import grahachara

  if path not in _grahachara_kernels:
    _grahachara_kernels[path] = grahachara.load_kernel(path)
  return _grahachara_kernels[path]


def _slim_geocentric_ecliptic_cartesian(body, times, path=None):
  """Apparent geocentric ecliptic-of-date cartesian (n, 3) km for `body`
  from the slim/packed DE441 kernel at astropy `times` (UTC), via grahachara."""
  if path is None:
    _kind, path = ("de441_slim", _find_de441_tier()[1])
  kernel = _grahachara_kernel(path)
  geo_eq = kernel.geocentric_apparent_equatorial_km(body, times.tdb.jd)  # (3, n)
  out = numpy.empty_like(geo_eq)
  for i in range(len(times)):
    with warnings.catch_warnings():
      warnings.simplefilter("ignore")
      t_i = times[i]
      rot = erfa.pnm06a(t_i.jd1, t_i.jd2)
      eps = erfa.obl06(t_i.jd1, t_i.jd2)
    eq_true = rot @ geo_eq[:, i]
    out[0, i] = eq_true[0]
    out[1, i] = math.cos(eps) * eq_true[1] + math.sin(eps) * eq_true[2]
    out[2, i] = -math.sin(eps) * eq_true[1] + math.cos(eps) * eq_true[2]
  return out.T



J2000_JD = 2451545.0

# Body name (as used by Graha in body.py) -> astropy get_body() name.
ASTROPY_BODY_NAME = {
  "sun": "sun",
  "moon": "moon",
  "mercury": "mercury",
  "venus": "venus",
  "mars": "mars",
  "jupiter": "jupiter",
  "saturn": "saturn",
}
# 'rahu' (true ascending node) and 'ketu' (= rahu + 180) are derived from the
# Moon's orbit in this module; see moon_node_longitude().

# Volumetric mean radii (km), for angular diameters / eclipse geometry.
BODY_RADIUS_KM = {
  "sun": 695700.0,
  "moon": 1737.4,
  "mercury": 2439.4,
  "venus": 6051.8,
  "mars": 3389.5,
  "jupiter": 69911.0,
  "saturn": 58232.0,
}
EARTH_RADIUS_KM = 6378.137  # WGS84 equatorial radius
AU_KM = 149597870.7

# Eclipse retflag bits.  Values intentionally match Swiss Ephemeris' ECL_*
# constants so that downstream flag tests keep their meaning.
ECL_CENTRAL = 1
ECL_NONCENTRAL = 2
ECL_TOTAL = 4
ECL_ANNULAR = 8
ECL_PARTIAL = 16
ECL_ANNULAR_TOTAL = 32  # == ECL_HYBRID
ECL_PENUMBRAL = 64


# ---------------------------------------------------------------------------
# Small helpers: angles, calendar, sidereal time, obliquity
# ---------------------------------------------------------------------------

def degnorm(deg: float) -> float:
  return deg % 360.0


def _wrap180(deg: float) -> float:
  return (deg + 180.0) % 360.0 - 180.0


def gregorian_to_jd(year, month, day, hour=0.0) -> float:
  """Julian day (UT) of a proleptic Gregorian calendar date/time.

  Replaces swisseph's ``julday(..., GREG_CAL)``.  Uses the Fliegel-Van
  Flandern Julian Day Number algorithm; the returned JD begins at midnight
  for hour=0 (i.e. JDN - 0.5 + hour/24).
  """
  a = (14 - month) // 12
  y = year + 4800 - a
  m = month + 12 * a - 3
  jdn = (
    day
    + (153 * m + 2) // 5
    + 365 * y
    + y // 4
    - y // 100
    + y // 400
    - 32045
  )
  return jdn - 0.5 + hour / 24.0


def gmst_deg(jd: float) -> float:
  """Greenwich mean sidereal time in degrees at a UT Julian day.

  Standard polynomial (Meeus, Astronomical Algorithms).  Accurate to a few
  arcseconds, which is well within our needs (sub-second for rise times,
  arcseconds for the lagna) and consistent with the mean-frame quantities
  used elsewhere in this module.
  """
  t = (jd - J2000_JD) / 36525.0
  return (
    280.46061837 + 360.98564736629 * (jd - J2000_JD) + 0.000387933 * t * t - t ** 3 / 38710000.0
  ) % 360.0


def lst_deg(jd: float, longitude_deg: float) -> float:
  """Local mean sidereal time in degrees for an east longitude."""
  return (gmst_deg(jd) + longitude_deg) % 360.0


def mean_obliquity_deg(jd: float) -> float:
  """Mean obliquity of the ecliptic in degrees (IAU 1976 polynomial)."""
  t = (jd - J2000_JD) / 36525.0
  arcsec = 84381.448 - 46.8150 * t - 0.00059 * t * t + 0.001813 * t ** 3
  return arcsec / 3600.0


# ---------------------------------------------------------------------------
# Cubic Hermite interpolation over sampled ephemeris grids
# ---------------------------------------------------------------------------

class _Hermite:
  """Piecewise cubic Hermite interpolation (values + derivatives at knots)."""

  __slots__ = ("xs", "ys", "ms")

  def __init__(self, xs, ys, ms):
    self.xs = [float(x) for x in xs]
    self.ys = [float(y) for y in ys]
    self.ms = [float(m) for m in ms]

  @classmethod
  def from_samples(cls, xs, ys):
    spline = CubicSpline(xs, ys)
    ms = spline.derivative()(xs)
    return cls(xs, ys, ms)

  def _segment(self, x):
    xs = self.xs
    if x <= xs[0]:
      i = 0
    elif x >= xs[-1]:
      i = len(xs) - 2
    else:
      i = bisect.bisect_right(xs, x) - 1
    h = xs[i + 1] - xs[i]
    return i, h, (x - xs[i]) / h

  def __call__(self, x):
    i, h, t = self._segment(float(x))
    t2 = t * t
    t3 = t2 * t
    return (
      (2 * t3 - 3 * t2 + 1) * self.ys[i]
      + (t3 - 2 * t2 + t) * h * self.ms[i]
      + (-2 * t3 + 3 * t2) * self.ys[i + 1]
      + (t3 - t2) * h * self.ms[i + 1]
    )

  def derivative(self, x):
    i, h, t = self._segment(float(x))
    t2 = t * t
    return (
      (6 * t2 - 6 * t) * self.ys[i] / h
      + (3 * t2 - 4 * t + 1) * self.ms[i]
      + (-6 * t2 + 6 * t) * self.ys[i + 1] / h
      + (3 * t2 - 2 * t) * self.ms[i + 1]
    )


_BLOCK_DAYS = 40.0
_STEP_DAYS = {"moon": 0.25}  # all other bodies: _DEFAULT_STEP_DAYS
_DEFAULT_STEP_DAYS = 0.5


class _BodyWindow:
  __slots__ = ("jd_lo", "jd_hi", "x", "y", "z")

  def __init__(self, jd_lo, jd_hi, xs, ys):
    self.jd_lo = jd_lo
    self.jd_hi = jd_hi
    self.x = _Hermite.from_samples(xs, ys[:, 0])
    self.y = _Hermite.from_samples(xs, ys[:, 1])
    self.z = _Hermite.from_samples(xs, ys[:, 2])

  def contains(self, jd):
    return self.jd_lo <= jd <= self.jd_hi

  def position(self, jd):
    """Geocentric ecliptic-of-date cartesian position (km)."""
    return (self.x(jd), self.y(jd), self.z(jd))

  def velocity(self, jd):
    """Geocentric ecliptic-of-date cartesian velocity (km/day)."""
    return (self.x.derivative(jd), self.y.derivative(jd), self.z.derivative(jd))


_body_windows = {}


def _build_body_window(body, jd):
  step = _STEP_DAYS.get(body, _DEFAULT_STEP_DAYS)
  k = math.floor((jd - J2000_JD) / _BLOCK_DAYS)
  jd_lo = J2000_JD + k * _BLOCK_DAYS
  jd_hi = jd_lo + _BLOCK_DAYS
  n = int(round((jd_hi - jd_lo) / step)) + 1
  xs = jd_lo + step * numpy.arange(n)
  times = Time(xs, format="jd", scale="utc")
  with warnings.catch_warnings():
    # ERFA warns about out-of-range/dubious dates for the builtin ephemeris
    # outside ~1900-2100; those positions are still computed (with degraded
    # accuracy, see module docstring) and the warnings are not actionable.
    warnings.simplefilter("ignore")
    ys = None
    last_exc = None
    for choice_kind, choice_value in _ephemeris_candidates(float(jd_lo)):
      try:
        if choice_kind == "de441_slim":
          ys = _slim_geocentric_ecliptic_cartesian(body, times, path=choice_value)
        else:
          coord = get_body(ASTROPY_BODY_NAME[body], times, ephemeris=choice_value)
          gte = coord.transform_to(GeocentricTrueEcliptic(equinox=times, obstime=times))
          cart = gte.cartesian
          ys = numpy.column_stack(
            [
              cart.x.to(u.km).value,
              cart.y.to(u.km).value,
              cart.z.to(u.km).value,
            ]
          )
        break
      except Exception as exc:
        # Covers e.g. DE430 download failure (offline), missing jplephem, a
        # window straddling a kernel's coverage boundary, or a broken slim
        # kernel: try the next tier.  A tier that fails for a reason other
        # than being out of coverage for this window is not retried again
        # this process.
        last_exc = exc
        global _de430_unavailable, _slim_unavailable
        if choice_value == "de430" and "outside" not in str(exc).lower():
          _de430_unavailable = True
        if choice_kind == "de441_slim" and "outside" not in str(exc).lower():
          _slim_unavailable = True
        logging.warning(
          "Ephemeris %r unavailable for %s near JD %s (%s); trying next tier.",
          choice_value, body, jd_lo, exc,
        )
    if ys is None:
      raise last_exc
  return _BodyWindow(jd_lo, float(xs[-1]), xs, ys)


def _window(body, jd):
  win = _body_windows.get(body)
  if win is None or not win.contains(jd):
    win = _build_body_window(body, jd)
    _body_windows[body] = win
  return win


# ---------------------------------------------------------------------------
# Observer geometry
# ---------------------------------------------------------------------------

_WGS84_A_KM = 6378.137
_WGS84_F = 1.0 / 298.257223563


def _geocentric_lat_radius_km(lat_deg, alt_m):
  """Geodetic latitude/altitude -> (geocentric latitude deg, radius km)."""
  phi = math.radians(lat_deg)
  e2 = _WGS84_F * (2 - _WGS84_F)
  sin_phi = math.sin(phi)
  n = _WGS84_A_KM / math.sqrt(1 - e2 * sin_phi * sin_phi)
  alt_km = alt_m / 1000.0
  p = (n + alt_km) * math.cos(phi)
  z = (n * (1 - e2) + alt_km) * sin_phi
  return math.degrees(math.atan2(z, p)), math.hypot(p, z)


def observer_offset_ecliptic_km(jd, longitude_deg, latitude_deg, altitude_m=0.0):
  """Observer's geocentric position (km) in ecliptic-of-date coordinates.

  Equivalent of swisseph's ``set_topo`` state, but computed statelessly per
  call (the old global ``set_topo`` was a thread-safety hazard).
  """
  lat_gc, radius = _geocentric_lat_radius_km(latitude_deg, altitude_m)
  theta = math.radians(lst_deg(jd, longitude_deg))
  phi_gc = math.radians(lat_gc)
  # Equatorial (mean-of-date) inertial components.
  x_eq = radius * math.cos(phi_gc) * math.cos(theta)
  y_eq = radius * math.cos(phi_gc) * math.sin(theta)
  z_eq = radius * math.sin(phi_gc)
  # Rotate equatorial -> ecliptic by the mean obliquity.
  eps = math.radians(mean_obliquity_deg(jd))
  return (
    x_eq,
    math.cos(eps) * y_eq + math.sin(eps) * z_eq,
    -math.sin(eps) * y_eq + math.cos(eps) * z_eq,
  )


# ---------------------------------------------------------------------------
# Core body positions
# ---------------------------------------------------------------------------

def geocentric_cartesian_km(body, jd):
  """Geocentric ecliptic-of-date cartesian position (km) for a planet body.

  For "rahu" the direction of the true ascending node scaled to the Moon's
  distance is returned (only its direction is ever used).
  For "ketu", the opposite direction.
  """
  if body == "rahu":
    lon = math.radians(moon_node_longitude(jd))
    dist = _body_distance_km("moon", jd)
    return (dist * math.cos(lon), dist * math.sin(lon), 0.0)
  if body == "ketu":
    lon = math.radians((moon_node_longitude(jd) + 180.0) % 360.0)
    dist = _body_distance_km("moon", jd)
    return (dist * math.cos(lon), dist * math.sin(lon), 0.0)
  return _window(body, jd).position(jd)


def _body_distance_km(body, jd):
  x, y, z = _window(body, jd).position(jd)
  return math.sqrt(x * x + y * y + z * z)


def moon_mean_node_longitude(jd) -> float:
  """Tropical ecliptic longitude of the Moon's *mean* ascending node,
  replacing swisseph's ``MEAN_NODE``.

  Rahu/Ketu are reckoned by the mean node in the siddhantas and printed
  panchaangas (the true/osculating node swings up to ~1.7 degrees about
  the mean, moving Rahu's rashi changes by up to weeks).  Formula: Meeus/
  Simon mean-element polynomial in Julian centuries from J2000, plus
  nutation in longitude (ERFA nut06a) to refer it to the true equinox of
  date.  Agrees with Swiss Ephemeris' MEAN_NODE to ~0.2 arcsec for
  1850-2100 and a few arcsec over wider ranges.
  """
  t_centuries = (jd - J2000_JD) / 36525.0
  omega_deg = (
    125.0445479
    - 1934.1362891 * t_centuries
    + 0.0020754 * t_centuries * t_centuries
    + t_centuries ** 3 / 46744131.0
  )
  jd_time = Time(jd, format="jd", scale="utc")
  with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    dpsi_rad = erfa.nut06a(jd_time.jd1, jd_time.jd2)[0]
  return degnorm(omega_deg + math.degrees(dpsi_rad))


# Backwards-compatible alias within this (new) module's callers.
moon_node_longitude = moon_mean_node_longitude


def _cartesian_to_lon_lat_dist(cart):
  x, y, z = cart
  dist = math.sqrt(x * x + y * y + z * z)
  lon = degnorm(math.degrees(math.atan2(y, x)))
  lat = math.degrees(math.asin(z / dist)) if dist > 0 else 0.0
  return lon, lat, dist


def _ecliptic_cartesian(body, jd, topo=None):
  """Ecliptic cartesian (km) of body as seen from geocentre (topo=None) or
  from an observer at topo=(lon_deg, lat_geodetic_deg, alt_m)."""
  cart = geocentric_cartesian_km(body, jd)
  if topo is not None and body not in ("rahu", "ketu"):
    # The nodes are directions (points on the ecliptic), not physical
    # bodies at the Moon's distance: applying lunar parallax to them (as a
    # naive topocentric computation would) shifts their apparent direction
    # by up to a degree.  Swiss Ephemeris' TRUE_NODE rise/topocentric
    # values are geocentric-direction values; match that.
    lon_e, lat_e, alt_m = topo
    ox, oy, oz = observer_offset_ecliptic_km(jd, lon_e, lat_e, alt_m)
    cart = (cart[0] - ox, cart[1] - oy, cart[2] - oz)
  return cart


def ecliptic_lon_lat_dist(body, jd, topo=None):
  """(longitude_deg, latitude_deg, distance_km), tropical ecliptic of date,
  geocentric or topocentric (if topo=(lon, lat, alt_m) is given).
  Replaces swisseph calc_ut (default and FLG_TOPOCTR flags)."""
  # Delegated per-call when Rust is on: a roundtrip (~67us) costs more
  # than one spline eval (~43us), but it avoids building astropy
  # sampling windows (~50ms per body per 40-day block), which dominates
  # for multi-day spans.  (ascendant/altaz stay Python-side: pure
  # formulas / spline evals with no window-build avoidance benefit.)
  if body not in ("rahu", "ketu"):
    rust_result = _rust_try(lambda c: c.ecliptic(body, jd, topo=topo))
    if rust_result is not None:
      return rust_result
  if body in ("rahu", "ketu"):
    # Node lies on the ecliptic by definition; its direction is geocentric
    # even for topocentric requests (see _ecliptic_cartesian).
    lon = moon_node_longitude(jd)
    return (lon + 180.0) % 360.0 if body == "ketu" else lon, 0.0, _body_distance_km("moon", jd)
  return _cartesian_to_lon_lat_dist(_ecliptic_cartesian(body, jd, topo=topo))


def ecliptic_to_equatorial(longitude_deg, latitude_deg, obliquity_deg):
  """Rotate ecliptic (lon, lat) in degrees to equatorial (RA, Dec) degrees
  for a given obliquity.  Replaces swisseph cotrans (distance-independent)."""
  lon = math.radians(longitude_deg)
  lat = math.radians(latitude_deg)
  x = math.cos(lat) * math.cos(lon)
  y = math.cos(lat) * math.sin(lon)
  z = math.sin(lat)
  eps = math.radians(obliquity_deg)
  y_eq = math.cos(eps) * y - math.sin(eps) * z
  z_eq = math.sin(eps) * y + math.cos(eps) * z
  ra = degnorm(math.degrees(math.atan2(y_eq, x)))
  dec = math.degrees(math.asin(max(-1.0, min(1.0, z_eq))))
  return ra, dec


def equatorial_ra_dec(body, jd, topo=None):
  """(RA_deg, Dec_deg) of date; replaces calc_ut(FLG_EQUATORIAL)."""
  lon, lat, _dist = ecliptic_lon_lat_dist(body, jd, topo=topo)
  return ecliptic_to_equatorial(lon, lat, mean_obliquity_deg(jd))


# ---------------------------------------------------------------------------
# Phenomena: elongation, angular diameter, magnitude (replaces pheno_ut)
# ---------------------------------------------------------------------------

def _phase_angle_deg(body, jd, topo=None):
  """Phase angle at the body (Sun-body-observer), degrees."""
  bx, by, bz = _ecliptic_cartesian(body, jd, topo=topo)
  sx, sy, sz = _ecliptic_cartesian("sun", jd, topo=topo)
  # Vectors from body: to Sun, and to observer (origin of topo frame).
  to_sun = (sx - bx, sy - by, sz - bz)
  to_obs = (-bx, -by, -bz)
  ns = math.sqrt(sum(c * c for c in to_sun))
  no = math.sqrt(sum(c * c for c in to_obs))
  cosang = sum(a * b for a, b in zip(to_sun, to_obs)) / (ns * no)
  return math.degrees(math.acos(max(-1.0, min(1.0, cosang))))


# Magnitude phase corrections, following Mallama & Hilton (2018),
# "Computing apparent planetary magnitudes for The Astronomical Almanac",
# Astronomy & Computing 25, 10-24 (arXiv:1808.01973) -- the same formulae
# Swiss Ephemeris' pheno_ut uses (validated to <=0.001 mag for the five
# tara grahas).  m = 5*log10(r*Delta) + polynomial(phase), with
# r = Sun-body and Delta = observer-body distances in AU, phase in degrees.
def _magnitude(body, jd, topo=None):
  if body == "sun":
    # Mallama & Hilton give planetary formulae only; the Sun's apparent
    # magnitude is conventionally -26.74.  (Must precede the r*Delta
    # logarithm below, which is 0 for the Sun itself.)
    return -26.74
  bx, by, bz = _ecliptic_cartesian(body, jd, topo=topo)
  sx, sy, sz = _ecliptic_cartesian("sun", jd, topo=topo)
  r_au = math.sqrt((sx - bx) ** 2 + (sy - by) ** 2 + (sz - bz) ** 2) / AU_KM
  delta_au = math.sqrt(bx * bx + by * by + bz * bz) / AU_KM
  x = 5.0 * math.log10(r_au * delta_au)
  a = _phase_angle_deg(body, jd, topo=topo)
  if body == "mercury":
    return x - 0.613 + 6.3280e-2 * a - 1.6336e-3 * a ** 2 + 3.3644e-5 * a ** 3 - 3.4265e-7 * a ** 4 + 1.6893e-9 * a ** 5 - 3.0334e-12 * a ** 6
  if body == "venus":
    if a <= 163.7:
      return x - 4.384 - 1.044e-3 * a + 3.687e-4 * a ** 2 - 2.814e-6 * a ** 3 + 8.938e-9 * a ** 4
    return x + 236.05828 - 2.81914 * a + 8.39034e-3 * a ** 2
  if body == "mars":
    # Mallama & Hilton also have rotational terms L(lambda_e)+L(lambda_s);
    # Swiss Ephemeris omits them too, so we omit them for parity.
    if a <= 50:
      return x - 1.601 + 2.267e-2 * a - 1.302e-4 * a ** 2
    return x - 0.367 - 0.02573 * a + 3.445e-4 * a ** 2
  if body == "jupiter":
    if a <= 12:
      return x - 9.395 - 3.7e-4 * a + 6.16e-4 * a ** 2
    q = a / 180.0
    return x - 9.428 - 2.5 * math.log10(1.0 - 1.507 * q - 0.363 * q ** 2 - 0.062 * q ** 3 + 2.809 * q ** 4 - 1.876 * q ** 5)
  if body == "saturn":
    beta = _saturn_ring_beta_deg(jd, topo=topo)
    sin_beta = math.sin(math.radians(beta))
    return x - 8.914 - 1.825 * sin_beta + 0.026 * a - 0.378 * sin_beta * math.exp(-2.25 * a)
  if body == "moon":
    # Crude lunar magnitude (not used for graha-yuddha details, which involve
    # only the five tara grahas); full Moon ~ -12.7 at mean distance.
    return -12.73 + 0.026 * a + 4e-5 * a * a
  raise ValueError(f"No magnitude formula for body {body!r}")


# Saturn's north pole in ICRF equatorial coordinates (unit vector).
_SATURN_POLE_EQ_J2000 = (0.08547883, 0.07323576, 0.99364475)
_J2000_MEAN_OBLIQUITY_DEG = 23.43929111111111


def _general_precession_deg(jd):
  """Lieske general precession in longitude since J2000, degrees."""
  t = (jd - J2000_JD) / 36525.0
  return (5029.0966 * t + 1.11113 * t * t - 0.000185 * t ** 3) / 3600.0


def _ecliptic_of_date_dir_to_equatorial_j2000(vec, jd):
  """Rotate an ecliptic-of-date direction vector to equatorial J2000:
  first remove general precession (rotation about the ecliptic pole),
  then rotate ecliptic->equatorial by the J2000 obliquity."""
  psi = math.radians(_general_precession_deg(jd))
  x, y, z = vec
  # Longitude decreases by psi.
  x1 = math.cos(psi) * x + math.sin(psi) * y
  y1 = -math.sin(psi) * x + math.cos(psi) * y
  eps = math.radians(_J2000_MEAN_OBLIQUITY_DEG)
  return (x1, math.cos(eps) * y1 - math.sin(eps) * z, math.sin(eps) * y1 + math.cos(eps) * z)


def _saturn_ring_beta_deg(jd, topo=None):
  """Effective ring-plane tilt beta (deg) for Mallama & Hilton's Saturn
  formula: the mean of |beta_E| (observer) and |beta_S| (Sun), where each
  beta is the planetocentric latitude of the respective body as seen from
  Saturn.  Swiss Ephemeris uses this mean-|beta| rule (rather than the
  paper's geometric-mean rule); validated against pheno_ut to ~0.002 mag.
  """
  sat = geocentric_cartesian_km("saturn", jd)
  sun = geocentric_cartesian_km("sun", jd)
  if topo is not None:
    obs = observer_offset_ecliptic_km(jd, topo[0], topo[1], topo[2])
  else:
    obs = (0.0, 0.0, 0.0)

  def planetocentric_lat_deg(from_saturn_vec):
    eq = _ecliptic_of_date_dir_to_equatorial_j2000(from_saturn_vec, jd)
    norm = math.sqrt(sum(c * c for c in eq))
    sin_beta = sum(p * c for p, c in zip(_SATURN_POLE_EQ_J2000, eq)) / norm
    return math.degrees(math.asin(max(-1.0, min(1.0, sin_beta))))

  to_obs = (obs[0] - sat[0], obs[1] - sat[1], obs[2] - sat[2])
  to_sun = (sun[0] - sat[0], sun[1] - sat[1], sun[2] - sat[2])
  beta_e = planetocentric_lat_deg(to_obs)
  beta_s = planetocentric_lat_deg(to_sun)
  return (abs(beta_e) + abs(beta_s)) / 2.0


def get_phenomena(body, jd, topo=None):
  """(elongation_deg, diameter_deg, magnitude), replacing swe.pheno_ut.

  topo=(lon, lat, alt_m) gives topocentric values, else geocentric.
  Diameter uses the volumetric-mean radius at the observer-body distance.
  """
  if body not in ("rahu", "ketu"):
    rust_result = _rust_try(lambda c: c.phenomena(body, jd, topo=topo))
    if rust_result is not None:
      return rust_result
  bx, by, bz = _ecliptic_cartesian(body, jd, topo=topo)
  sx, sy, sz = _ecliptic_cartesian("sun", jd, topo=topo)
  dist_body = math.sqrt(bx * bx + by * by + bz * bz)
  dist_sun = math.sqrt(sx * sx + sy * sy + sz * sz)
  cos_elong = (bx * sx + by * sy + bz * sz) / (dist_body * dist_sun)
  elongation = math.degrees(math.acos(max(-1.0, min(1.0, cos_elong))))
  radius = BODY_RADIUS_KM[body]
  diameter = math.degrees(2 * math.asin(radius / dist_body))
  return elongation, diameter, _magnitude(body, jd, topo=topo)


# ---------------------------------------------------------------------------
# Fixed stars (Spica): sampled splines because the of-date transform
# (precession+nutation) is expensive scalar-wise in astropy.
# ---------------------------------------------------------------------------

# J2000 (ICRS/Hipparcos) astrometry from the former sefstars.txt entry.
# RA 13h25m11.57937s, Dec -11deg09'40.7501", pmRA*cosDec -42.35 mas/yr,
# pmDec -30.67 mas/yr, parallax 13.06 mas.  (Catalogue facts; coordinates
# themselves are not copyrightable expression.)
_STAR_CATALOG = {
  "spica": dict(
    ra_deg=15.0 * (13 + 25 / 60 + 11.57937 / 3600),
    dec_deg=-(11 + 9 / 60 + 40.7501 / 3600),
    pm_ra_cosdec_mas_yr=-42.35,
    pm_dec_mas_yr=-30.67,
    parallax_mas=13.06,
  ),
}
_star_windows = {}
_STAR_BLOCK_DAYS = 3652.5  # 10 years
_STAR_STEP_DAYS = 1.0  # daily; needed to resolve short-period nutation terms


def _build_star_window(star_key, jd):
  from astropy.coordinates import SkyCoord

  cat = _STAR_CATALOG[star_key]
  k = math.floor((jd - J2000_JD) / _STAR_BLOCK_DAYS)
  jd_lo = J2000_JD + k * _STAR_BLOCK_DAYS
  jd_hi = jd_lo + _STAR_BLOCK_DAYS + _STAR_STEP_DAYS
  n = int(round((jd_hi - jd_lo) / _STAR_STEP_DAYS)) + 1
  xs = jd_lo + _STAR_STEP_DAYS * numpy.arange(n)
  times = Time(xs, format="jd", scale="utc")
  dist_pc = 1000.0 / cat["parallax_mas"]
  sc = SkyCoord(
    ra=cat["ra_deg"] * u.deg,
    dec=cat["dec_deg"] * u.deg,
    distance=dist_pc * u.pc,
    pm_ra_cosdec=cat["pm_ra_cosdec_mas_yr"] * u.mas / u.yr,
    pm_dec=cat["pm_dec_mas_yr"] * u.mas / u.yr,
    obstime=Time("J2000"),
    frame="icrs",
  )
  with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    sc_at = sc.apply_space_motion(new_obstime=times.tdb)
    gte = sc_at.transform_to(GeocentricTrueEcliptic(equinox=times, obstime=times))
  lons = numpy.unwrap(gte.lon.rad)
  herm = _Hermite.from_samples(xs, lons)
  return (float(xs[0]), float(xs[-1]), herm)


def star_longitude(star, jd) -> float:
  """Tropical ecliptic longitude of date of a fixed star, replacing
  swisseph fixstar_ut.  Only stars in _STAR_CATALOG are supported (Spica is
  the only one jyotisha uses)."""
  key = star.strip().lower()
  if key not in _STAR_CATALOG:
    raise ValueError(
      f"Fixed star {star!r} not in the built-in catalogue {sorted(_STAR_CATALOG)}; "
      "jyotisha only needs Spica (for CHITRA_AT_180 ayanamsha)."
    )
  # NOTE: not delegated to jyotishar: the Rust rotation is
  # nutation-free, putting its Spica longitude ~19" from Swiss/astropy,
  # which would shift every sidereal crossing in mixed Rust/Python
  # computations.  (Rust-internal computations use its Spica
  # consistently, so Rust-only results are self-consistent.)
  win = _star_windows.get(key)
  if win is None or not (win[0] <= jd <= win[1]):
    win = _build_star_window(key, jd)
    _star_windows[key] = win
  return degnorm(math.degrees(win[2](jd)))


def lahiri_ayanamsa(jd) -> float:
  """Lahiri ayanamsha in degrees (replaces SIDM_LAHIRI get_ayanamsa_ut).

  Defined as the value at J2000 (calibrated against Swiss Ephemeris:
  23.8570923537 deg at JD 2451545.0) plus Lieske's general precession in
  longitude accumulated since J2000.  Agrees with Swiss Ephemeris to
  ~0.1 arcsec over 1900-2100 and a few arcsec over millennia.
  """
  t = (jd - J2000_JD) / 36525.0
  psi_arcsec = 5029.0966 * t + 1.11113 * t * t - 0.000185 * t ** 3
  return 23.857092353708822 + psi_arcsec / 3600.0


_AYANAMSA_NAMES = {
  0: "Fagan-Bradley",
  1: "Lahiri",
  2: "Delhi",
  3: "Raman",
  4: "Krishnamurti",
  5: "Sassanian",
  6: "Galactic Center",
  7: "J2000",
  8: "J1900",
  9: "B1950",
  10: "Surya Siddhanta",
  11: "Surya Siddhanta, Mean Sun",
  12: "Aryabhata",
  13: "Aryabhata, Mean Sun",
  14: "SS Revati",
  15: "SS Revati, Mean Sun",
  16: "True Chitra",
  17: "Chitra Paksha",
  18: "True Pushya",
  19: "True Pushya, Mean Sun",
  20: "True Revati",
  21: "True Revati, Mean Sun",
  22: "Dwija Chitra",
  23: "Dwija Pushya",
  24: "Dwija Revati",
}


def ayanamsha_name(ayanaamsha_id) -> str:
  """Name for a Swiss-style sidereal mode id, replacing get_ayanamsa_name.
  (jyotisha-internal ayanamsha ids are strings; numeric ids fall back to
  this table, which matches Swiss Ephemeris' documented SIDM_* names.)"""
  try:
    key = int(ayanaamsha_id)
  except (TypeError, ValueError):
    return str(ayanaamsha_id)
  return _AYANAMSA_NAMES.get(key, str(ayanaamsha_id))


# ---------------------------------------------------------------------------
# Altitude/azimuth and rise/set
# ---------------------------------------------------------------------------

def _equatorial_from_ecliptic_cartesian(cart, jd):
  eps = math.radians(mean_obliquity_deg(jd))
  x, y, z = cart
  return (x, math.cos(eps) * y - math.sin(eps) * z, math.sin(eps) * y + math.cos(eps) * z)


def altitude_azimuth_deg(body, jd, longitude_deg, latitude_deg, altitude_m=0.0):
  """Topocentric (altitude_deg, azimuth_deg-from-north) of a body."""
  # Not delegated per-call (see ecliptic_lon_lat_dist note): callers in
  # tight loops (lagna bisection via ascendant, crossing searches)
  # would pay a pipe roundtrip per sample.  Wholesale find_rise/set
  # delegation below covers the search use-case.
  cart = _ecliptic_cartesian(body, jd, topo=(longitude_deg, latitude_deg, altitude_m))
  ex, ey, ez = _equatorial_from_ecliptic_cartesian(cart, jd)
  dist = math.sqrt(ex * ex + ey * ey + ez * ez)
  if dist == 0:
    return 0.0, 0.0
  # Hour angle from mean LST and RA.
  ra = math.atan2(ey, ex)
  lst = math.radians(lst_deg(jd, longitude_deg))
  ha = lst - ra
  dec = math.asin(ez / dist)
  phi = math.radians(latitude_deg)
  sin_alt = math.sin(dec) * math.sin(phi) + math.cos(dec) * math.cos(phi) * math.cos(ha)
  alt = math.asin(max(-1.0, min(1.0, sin_alt)))
  # Horizon components (see derivation): north and east unit vectors in
  # (meridian-equator, west, NCP) equatorial basis.
  north_comp = math.sin(dec) * math.cos(phi) - math.cos(dec) * math.cos(ha) * math.sin(phi)
  east_comp = -math.cos(dec) * math.sin(ha)
  az = math.degrees(math.atan2(east_comp, north_comp)) % 360.0
  return math.degrees(alt), az


def _find_crossing(body, jd_start, longitude_deg, latitude_deg, altitude_m, rising, max_days=3.0):
  """Next altitude-0 crossing (rise if rising else set) at/after jd_start.

  Returns (jd_crossing, azimuth_deg) or (0.0, 0.0) if none within max_days
  (mirroring swisseph rise_trans returning 0.0 when the body does not
  rise/set, e.g. polar day/night)."""
  step = 0.02  # ~29 min; altitude sign changes are unambiguous at this step
  jd_prev = float(jd_start)
  alt_prev = altitude_azimuth_deg(body, jd_prev, longitude_deg, latitude_deg, altitude_m)[0]
  jd = jd_prev
  jd_limit = jd_prev + max_days
  while jd < jd_limit:
    jd_next = min(jd + step, jd_limit)
    alt_next = altitude_azimuth_deg(body, jd_next, longitude_deg, latitude_deg, altitude_m)[0]
    crossed_up = alt_prev < 0.0 <= alt_next
    crossed_down = alt_prev > 0.0 >= alt_next
    if (rising and crossed_up) or ((not rising) and crossed_down):
      def alt_at(x):
        return altitude_azimuth_deg(body, x, longitude_deg, latitude_deg, altitude_m)[0]

      try:
        jd_cross = brentq(alt_at, jd, jd_next, xtol=1e-10, rtol=1e-12)
      except ValueError:
        jd_cross = jd_next
      az = altitude_azimuth_deg(body, jd_cross, longitude_deg, latitude_deg, altitude_m)[1]
      return float(jd_cross), float(az)
    jd_prev, alt_prev = jd_next, alt_next
    jd = jd_next
  return 0.0, 0.0


def find_rise(body, jd_start, longitude_deg, latitude_deg, altitude_m=0.0):
  """(jd_of_next_rise, azimuth_deg); jd=0.0 if none within 3 days."""
  rust_result = _rust_try(lambda c: c.rise(body, jd_start, longitude_deg, latitude_deg, altitude_m) if body not in ("rahu", "ketu") else None)
  if rust_result is not None:
    return rust_result
  return _find_crossing(body, jd_start, longitude_deg, latitude_deg, altitude_m, rising=True)


def find_set(body, jd_start, longitude_deg, latitude_deg, altitude_m=0.0):
  """(jd_of_next_set, azimuth_deg); jd=0.0 if none within 3 days."""
  rust_result = _rust_try(lambda c: c.set_(body, jd_start, longitude_deg, latitude_deg, altitude_m) if body not in ("rahu", "ketu") else None)
  if rust_result is not None:
    return rust_result
  return _find_crossing(body, jd_start, longitude_deg, latitude_deg, altitude_m, rising=False)


def ascendant_longitude(jd, latitude_deg, longitude_deg) -> float:
  """Tropical ecliptic longitude of the ascendant (lagna), replacing
  swisseph houses_ex cusp 1.  Agrees with Swiss Ephemeris to ~20 arcsec."""
  theta = math.radians(lst_deg(jd, longitude_deg))  # RAMC
  eps = math.radians(mean_obliquity_deg(jd))
  phi = math.radians(latitude_deg)
  lam = math.atan2(
    math.cos(theta),
    -math.sin(theta) * math.cos(eps) - math.tan(phi) * math.sin(eps),
  )
  return degnorm(math.degrees(lam))


# ---------------------------------------------------------------------------
# Eclipses (implemented in eclipse section below)
# ---------------------------------------------------------------------------

class EclipseInfo(NamedTuple):
  """Circumstances of one eclipse as seen from a location.

  Contact conventions follow Swiss Ephemeris' tret arrays:
  solar: first..fourth contact = partial phase begin/end (and totality/
  annularity begin/end for second/third when they occur).
  lunar: umbral_start/umbral_end and penumbral_start/penumbral_end;
  for solar eclipses umbral_* alias second/third contact and
  penumbral_* alias first/fourth contact.
  Zero means the contact does not occur (e.g. no totality).
  """

  greatest_jd: float
  first_contact_jd: float  # solar: partial begin; lunar: umbral begin
  second_contact_jd: float  # solar: totality begin; lunar: umbral end
  third_contact_jd: float
  fourth_contact_jd: float
  penumbral_start_jd: float
  penumbral_end_jd: float
  magnitude: float
  retflag: int
  eclipse_type: str  # 'total' | 'annular' | 'partial' | 'penumbral' | 'annular-total'


def _sun_moon_longitudes(jd):
  sun_lon = ecliptic_lon_lat_dist("sun", jd)[0]
  moon_lon = ecliptic_lon_lat_dist("moon", jd)[0]
  return sun_lon, moon_lon


def _find_conjunction(jd_start, target_diff_deg, search_days=40.0):
  """First jd >= jd_start where (moon_lon - sun_lon) == target (mod 360),
  searching forward in 0.25-day steps and refining with brentq on the
  wrapped difference.  Returns None if not found within search_days."""
  def diff(jd):
    sun_lon, moon_lon = _sun_moon_longitudes(jd)
    return (moon_lon - sun_lon - target_diff_deg + 180.0) % 360.0 - 180.0

  step = 0.25
  jd_prev = float(jd_start)
  d_prev = diff(jd_prev)
  jd = jd_prev
  while jd < jd_start + search_days:
    jd_next = jd + step
    d_next = diff(jd_next)
    # Sign change indicates a crossing (difference is ~monotonic at 0.25 d
    # steps except exactly at the +-180 wrap, far from the targets 0/180 used here;
    # for target 180 the wrapped diff passes through sign change at conjunction too).
    if d_prev == 0.0:
      return jd_prev
    if d_prev * d_next < 0 and abs(d_next - d_prev) < 180:
      try:
        return float(brentq(diff, jd, jd_next, xtol=1e-10))
      except ValueError:
        pass
    jd_prev, d_prev = jd_next, d_next
    jd = jd_next
  return None


def _angular_separation_deg(cart1, cart2):
  n1 = math.sqrt(sum(c * c for c in cart1))
  n2 = math.sqrt(sum(c * c for c in cart2))
  cosang = sum(a * b for a, b in zip(cart1, cart2)) / (n1 * n2)
  return math.degrees(math.acos(max(-1.0, min(1.0, cosang))))


def _angular_radius_deg(radius_km, distance_km):
  return math.degrees(math.asin(radius_km / distance_km))


def _minimize_over_window(func, jd_lo, jd_hi):
  # Optimize in offset from jd_lo: Brent's tolerance on absolute JD
  # (~2.45e6) would otherwise degrade the minimum location.
  width = jd_hi - jd_lo
  res = minimize_scalar(
    lambda tau: func(jd_lo + tau), bounds=(0.0, width), method="bounded", options={"xatol": 1e-9}
  )
  return float(jd_lo + res.x), float(res.fun)


def _solve_contacts(sep_func, jd_center, level, half_width_days=0.35):
  """Solve sep_func(t)=level on both sides of jd_center (a minimum).

  Returns (t_before, t_after) with 0.0 for a side where no crossing occurs
  within the window."""
  results = []
  for lo, hi in [(jd_center - half_width_days, jd_center), (jd_center, jd_center + half_width_days)]:
    flo = sep_func(lo) - level
    fhi = sep_func(hi) - level
    if flo == 0.0:
      results.append(lo)
    elif flo * fhi < 0:
      try:
        results.append(float(brentq(lambda x: sep_func(x) - level, lo, hi, xtol=1e-10)))
      except ValueError:
        results.append(0.0)
    else:
      results.append(0.0)
  return results[0], results[1]


def next_solar_eclipse(jd_start, longitude_deg, latitude_deg, altitude_m=0.0, max_search_days=5 * 366.0) -> Optional[EclipseInfo]:
  """Next solar eclipse visible from (lon, lat) at/after jd_start.

  "Visible" means the topocentric solar and lunar discs overlap while the
  Sun is above the horizon at this location (mirroring the semantics of
  swisseph's sol_eclipse_when_loc as used by existing callers, who clip
  contacts to sunrise/sunset themselves).
  """
  rust_result = _rust_try(lambda c: (True, c.solar_eclipse(jd_start, longitude_deg, latitude_deg, altitude_m, max_search_days)))
  if rust_result is not None:
    return EclipseInfo(**rust_result[1]) if rust_result[1] else None
  topo = (longitude_deg, latitude_deg, altitude_m)
  jd = float(jd_start)
  deadline = jd + max_search_days
  while jd <= deadline:
    jd_conj = _find_conjunction(jd, 0.0)
    if jd_conj is None:
      break
    jd = jd_conj
    # Node proximity screen: Moon's geocentric ecliptic latitude at
    # conjunction must be small for any solar eclipse (generous bound).
    _mlon, mlat, _mdist = ecliptic_lon_lat_dist("moon", jd_conj)
    if abs(mlat) > 1.8:
      jd = jd_conj + 20.0
      continue

    def sep_and_radii(t):
      sun_cart = _ecliptic_cartesian("sun", t, topo=topo)
      moon_cart = _ecliptic_cartesian("moon", t, topo=topo)
      sep = _angular_separation_deg(sun_cart, moon_cart)
      r_sun = _angular_radius_deg(BODY_RADIUS_KM["sun"], math.sqrt(sum(c * c for c in sun_cart)))
      r_moon = _angular_radius_deg(BODY_RADIUS_KM["moon"], math.sqrt(sum(c * c for c in moon_cart)))
      return sep, r_sun, r_moon

    def sep_func(t):
      return sep_and_radii(t)[0]

    t_min, sep_min = _minimize_over_window(sep_func, jd_conj - 0.7, jd_conj + 0.7)
    _s, r_sun, r_moon = sep_and_radii(t_min)
    if sep_min >= r_sun + r_moon:
      jd = jd_conj + 20.0
      continue
    # Bisector: contacts where sep = r_sun + r_moon.  Radii vary slowly;
    # use values at t_min (variation over the eclipse is <0.1%).
    t1, t4 = _solve_contacts(sep_func, t_min, r_sun + r_moon)
    if t1 == 0.0 or t4 == 0.0:
      jd = jd_conj + 20.0
      continue
    # Sun above horizon at some point during the eclipse at this location?
    # Sample altitude at greatest eclipse and contacts.
    vis = any(
      altitude_azimuth_deg("sun", t, longitude_deg, latitude_deg, altitude_m)[0] > 0.0
      for t in (t1, t_min, t4)
    )
    if not vis:
      jd = jd_conj + 20.0
      continue
    internal_half = abs(r_moon - r_sun)
    t2 = t3 = 0.0
    retflag = ECL_PARTIAL
    eclipse_type = "partial"
    if sep_min < internal_half:
      t2, t3 = _solve_contacts(sep_func, t_min, internal_half, half_width_days=0.2)
      if r_moon >= r_sun:
        retflag = ECL_TOTAL
        eclipse_type = "total"
      else:
        retflag = ECL_ANNULAR
        eclipse_type = "annular"
    magnitude = (r_sun + r_moon - sep_min) / (2.0 * r_sun)
    return EclipseInfo(
      greatest_jd=t_min,
      first_contact_jd=t1,
      second_contact_jd=t2,
      third_contact_jd=t3,
      fourth_contact_jd=t4,
      penumbral_start_jd=t1,
      penumbral_end_jd=t4,
      magnitude=magnitude,
      retflag=retflag,
      eclipse_type=eclipse_type,
    )
  return None


def _shadow_radii_km(jd, moon_topo_dist_km):
  """(umbra_radius_km, penumbra_radius_km) at the Moon's distance.

  Cone geometry from Earth/Sun radii and the Sun-Earth distance, with
  small multiplicative enlargements (umbra x1.01395, penumbra x1.00810)
  fitted so computed contacts agree with Swiss Ephemeris' to ~0.1 min
  (these absorb Earth's atmosphere's effect on the shadow).
  """
  sun_cart = _ecliptic_cartesian("sun", jd)
  d_es = math.sqrt(sum(c * c for c in sun_cart))
  r_e = EARTH_RADIUS_KM
  r_s = BODY_RADIUS_KM["sun"]
  s = moon_topo_dist_km  # distance along shadow axis ~ geocentric Moon distance
  r_umbra = (r_e - s * (r_s - r_e) / d_es) * 1.01395
  r_pen = (r_e + s * (r_s + r_e) / d_es) * 1.00810
  return r_umbra, r_pen


def next_lunar_eclipse(jd_start, longitude_deg, latitude_deg, altitude_m=0.0, max_search_days=5 * 366.0) -> Optional[EclipseInfo]:
  """Next lunar eclipse visible from (lon, lat) at/after jd_start.

  "Visible" means the Moon is above the horizon at this location at some
  point while it is within the penumbra.  Contacts are geocentric-geometry
  times (Earth's shadow does not depend on the observer); the visibility
  restriction and the callers' moonrise/moonset clipping handle locality.
  """
  rust_result = _rust_try(lambda c: (True, c.lunar_eclipse(jd_start, longitude_deg, latitude_deg, altitude_m, max_search_days)))
  if rust_result is not None:
    return EclipseInfo(**rust_result[1]) if rust_result[1] else None
  jd = float(jd_start)
  deadline = jd + max_search_days
  while jd <= deadline:
    jd_conj = _find_conjunction(jd, 180.0)
    if jd_conj is None:
      break
    jd = jd_conj
    _mlon, mlat, _mdist = ecliptic_lon_lat_dist("moon", jd_conj)
    if abs(mlat) > 1.8:
      jd = jd_conj + 20.0
      continue

    def shadow_sep(t):
      """(perpendicular distance of Moon centre from shadow axis (km),
      umbra radius km, penumbra radius km, moon radius km)"""
      moon_cart = _ecliptic_cartesian("moon", t)
      sun_cart = _ecliptic_cartesian("sun", t)
      # Shadow axis unit vector: away from the Sun.
      ns = math.sqrt(sum(c * c for c in sun_cart))
      axis = tuple(-c / ns for c in sun_cart)
      along = sum(a * b for a, b in zip(moon_cart, axis))
      perp2 = sum(c * c for c in moon_cart) - along * along
      d_perp = math.sqrt(max(0.0, perp2))
      d_moon = math.sqrt(sum(c * c for c in moon_cart))
      r_umbra, r_pen = _shadow_radii_km(t, d_moon)
      return d_perp, r_umbra, r_pen, BODY_RADIUS_KM["moon"], d_moon

    def d_perp_func(t):
      return shadow_sep(t)[0]

    t_min, d_min = _minimize_over_window(d_perp_func, jd_conj - 0.7, jd_conj + 0.7)
    _d, r_umbra, r_pen, r_moon, _dm = shadow_sep(t_min)
    if d_min >= r_pen + r_moon:
      jd = jd_conj + 20.0
      continue
    p1, p4 = _solve_contacts(d_perp_func, t_min, r_pen + r_moon, half_width_days=0.45)
    if p1 == 0.0 or p4 == 0.0:
      jd = jd_conj + 20.0
      continue
    # Visible from this location? Moon above horizon at some point during
    # the penumbral passage itself (mirrors swisseph when_loc, which skips
    # eclipses occurring entirely below the horizon at this location).
    vis = any(
      altitude_azimuth_deg("moon", p1 + (p4 - p1) * i / 12.0, longitude_deg, latitude_deg, altitude_m)[0] > 0.0
      for i in range(13)
    )
    if not vis:
      jd = jd_conj + 20.0
      continue
    u1 = u4 = 0.0
    retflag = ECL_PENUMBRAL
    eclipse_type = "penumbral"
    # Swiss Ephemeris clamps attr[0] (umbral magnitude) to 0 for
    # penumbral-only eclipses; match that here.
    magnitude = 0.0
    if d_min < r_umbra + r_moon:
      u1, u4 = _solve_contacts(d_perp_func, t_min, r_umbra + r_moon, half_width_days=0.35)
      magnitude = (r_umbra + r_moon - d_min) / (2.0 * r_moon)
      if d_min < r_umbra - r_moon:
        retflag = ECL_TOTAL
        eclipse_type = "total"
      else:
        retflag = ECL_PARTIAL
        eclipse_type = "partial"
      if u1 == 0.0 or u4 == 0.0:
        u1 = u4 = 0.0
        retflag = ECL_PENUMBRAL
        eclipse_type = "penumbral"
        magnitude = 0.0
    return EclipseInfo(
      greatest_jd=t_min,
      first_contact_jd=u1,
      second_contact_jd=0.0,
      third_contact_jd=0.0,
      fourth_contact_jd=u4,
      penumbral_start_jd=p1,
      penumbral_end_jd=p4,
      magnitude=magnitude,
      retflag=retflag,
      eclipse_type=eclipse_type,
    )
  return None
