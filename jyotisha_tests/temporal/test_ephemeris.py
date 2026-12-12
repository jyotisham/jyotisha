"""Tests for the astropy-backed ephemeris backend (ephemeris.py).

Expected values were validated against Swiss Ephemeris (pyswisseph) output
before that dependency was removed; tolerances below reflect the known
differences between astropy's built-in ephemeris and Swiss's DE431
(Sun ~0.1", Moon ~2", outer planets up to ~25").
"""
import numpy

from jyotisha.panchaanga.temporal import ephemeris


def test_ephemeris_tier_candidates(monkeypatch):
  # Default range 1000-2100: DE430 only where its coverage overlaps
  # (1550-2100); slim DE441 (when present) next; built-in last.
  monkeypatch.setattr(ephemeris, "_ENV_EPHEMERIS", None)
  monkeypatch.setattr(ephemeris, "_de430_unavailable", False)
  monkeypatch.setattr(ephemeris, "_slim_unavailable", False)
  monkeypatch.setattr(ephemeris, "_find_de441_tier", lambda: ("de441_slim", "/fake/de441_slim.npz"))
  jd_1200 = ephemeris.gregorian_to_jd(1200, 6, 1)
  jd_1700 = ephemeris.gregorian_to_jd(1700, 6, 1)
  jd_2100 = ephemeris.gregorian_to_jd(2099, 6, 1)  # within default range ending 2100-01-01
  jd_2200 = ephemeris.gregorian_to_jd(2200, 6, 1)
  jd_900 = ephemeris.gregorian_to_jd(900, 6, 1)
  assert ephemeris._ephemeris_candidates(jd_1700)[0] == ("astropy", "de430")
  assert ephemeris._ephemeris_candidates(jd_2100)[0] == ("astropy", "de430")
  assert ephemeris._ephemeris_candidates(jd_1200)[0] == ("de441_slim", "/fake/de441_slim.npz")
  assert ephemeris._ephemeris_candidates(jd_2200)[0] == ("de441_slim", "/fake/de441_slim.npz")
  assert ephemeris._ephemeris_candidates(jd_900)[0] == ("de441_slim", "/fake/de441_slim.npz")
  assert ephemeris._ephemeris_candidates(jd_2200)[-1] == ("astropy", "builtin")
  # Without a slim kernel: DE430 in its overlap, built-in elsewhere.
  monkeypatch.setattr(ephemeris, "_find_de441_tier", lambda: None)
  assert ephemeris._ephemeris_candidates(jd_1700)[0] == ("astropy", "de430")
  assert ephemeris._ephemeris_candidates(jd_1200) == [("astropy", "builtin")]
  assert ephemeris._ephemeris_candidates(jd_2200) == [("astropy", "builtin")]


def test_moon_mean_node_longitude():
  # Swiss MEAN_NODE at this JD: 120.23710521049675 (true node would be
  # 119.22126124075892; Rahu/Ketu follow the mean node, as printed
  # panchaangas reckon them).
  numpy.testing.assert_allclose(
    ephemeris.moon_mean_node_longitude(2458434.083333251), 120.23710521049675, atol=0.005)


def test_lahiri_ayanamsa():
  # Swiss SIDM_LAHIRI at this JD: 24.12057425753318
  numpy.testing.assert_allclose(
    ephemeris.lahiri_ayanamsa(2458434.083333251), 24.12057425753318, atol=1e-4)


def test_star_longitude_spica():
  # Swiss fixstar_ut("Spica") at this JD: 204.094859396641
  numpy.testing.assert_allclose(
    ephemeris.star_longitude("Spica", 2458434.083333251), 204.094859396641, atol=1e-4)


def test_rise_set_and_azimuth():
  # Chennai.  Swiss rise_trans (BIT_DISC_CENTER|BIT_NO_REFRACTION):
  #   Sun rise 2458434.527735545, Sun set 2458434.004267 (search from 2458434.0)
  jd_rise, az_rise = ephemeris.find_rise("sun", 2458434.0, 80.27, 13.08)
  jd_set, az_set = ephemeris.find_set("sun", 2458434.0, 80.27, 13.08)
  numpy.testing.assert_allclose(jd_rise, 2458434.527735545, atol=1e-4)
  numpy.testing.assert_allclose(jd_set, 2458434.004267, atol=1e-4)
  # Azimuths from north: sunrise in the east, sunset in the west.
  assert 90 < az_rise < 130
  assert 230 < az_set < 280


def test_ascendant_longitude():
  # Swiss houses_ex cusp 1 at this JD (Chennai lat/lon): 77.6280640058697
  numpy.testing.assert_allclose(
    ephemeris.ascendant_longitude(2458434.083333251, 13.08, 80.27),
    77.6280640058697, atol=0.01)


def test_phenomena():
  # Swiss pheno_ut at this JD agreed to <=0.001 mag, <=0.002" diameter.
  elong, diam, mag = ephemeris.get_phenomena("venus", 2458434.083333251)
  numpy.testing.assert_allclose(elong, 23.5234, atol=0.01)
  numpy.testing.assert_allclose(diam, 0.0152667, atol=1e-6)
  numpy.testing.assert_allclose(mag, -4.6385, atol=0.002)

  elong, diam, mag = ephemeris.get_phenomena(
    "jupiter", 2458434.083333251, topo=(80.27, 13.08, 0))
  numpy.testing.assert_allclose(mag, -1.7385, atol=0.002)


def test_next_solar_eclipse_chennai_2019():
  # 2019-12-26 annular eclipse, seen as partial from Chennai.
  # Swiss sol_eclipse_when_loc: greatest 2458843.669966606, magnitude 0.888957.
  info = ephemeris.next_solar_eclipse(2458830.0, 80.27, 13.08)
  assert info is not None
  assert info.eclipse_type == "partial"
  numpy.testing.assert_allclose(info.greatest_jd, 2458843.669966606, atol=1e-4)
  numpy.testing.assert_allclose(info.magnitude, 0.888957, atol=0.002)
  assert info.first_contact_jd < info.greatest_jd < info.fourth_contact_jd


def test_next_lunar_eclipse_chennai_2019():
  # 2019-07-16 partial lunar eclipse from Chennai.
  # Swiss lun_eclipse_when_loc: greatest 2458681.3963153576, magnitude 0.653662.
  info = ephemeris.next_lunar_eclipse(2458670.0, 80.27, 13.08)
  assert info is not None
  assert info.eclipse_type == "partial"
  numpy.testing.assert_allclose(info.greatest_jd, 2458681.3963153576, atol=1e-4)
  numpy.testing.assert_allclose(info.magnitude, 0.653662, atol=0.002)
  assert info.penumbral_start_jd < info.first_contact_jd < info.fourth_contact_jd < info.penumbral_end_jd


def test_lunar_eclipse_skips_below_horizon_event():
  # The 2019-01-21 total lunar eclipse occurred in Chennai daytime;
  # when_loc semantics skip it and return the next visible one (2019-07-16).
  info = ephemeris.next_lunar_eclipse(2458490.0, 80.27, 13.08)
  assert info is not None
  numpy.testing.assert_allclose(info.greatest_jd, 2458681.3963153576, atol=1e-4)
