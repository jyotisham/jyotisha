import logging

import numpy

from jyotisha.panchaanga.temporal import body
from jyotisha.panchaanga.temporal.body import Graha, Transit
from jyotisha.panchaanga.temporal.zodiac import Ayanamsha

logging.basicConfig(
  level=logging.DEBUG,
  format="%(levelname)s: %(asctime)s {%(filename)s:%(lineno)d}: %(message)s "
)


def test_graha_get_longitude():
  numpy.testing.assert_approx_equal(Graha.singleton(Graha.SUN).get_longitude(jd=2458434.083333251), 229.12286985575702)

def test_longitude_difference():
  numpy.testing.assert_approx_equal(body.longitude_difference(jd=2458484.545, body1=Graha.singleton(Graha.SUN), body2=Graha.singleton(Graha.MARS)), -79.66, significant=2)
  numpy.testing.assert_approx_equal(body.longitude_difference(jd=2458485.5453, body1=Graha.singleton(Graha.SUN), body2=Graha.singleton(Graha.MARS)), -79.31, significant=2)
  # A.D. 2024 December 8	01:03 UT (6:33 IST)
  numpy.testing.assert_approx_equal(body.longitude_difference(jd=2460652.544190, body1=Graha.singleton(Graha.SUN), body2=Graha.singleton(Graha.JUPITER)), -179.80360178539186, significant=2)


def test_graha_get_next_raashi_transit():
  from jyotisha.panchaanga.temporal.zodiac import Ayanamsha
  from jyotisha.panchaanga.temporal.zodiac import AngaType
  transits = Graha.singleton(Graha.JUPITER).get_transits(jd_start=2457755, jd_end=2458120, anga_type=AngaType.RASHI, ayanaamsha_id=Ayanamsha.CHITRA_AT_180)
  from sanskrit_data import collection_helper
  # Expected jd is the Swiss Ephemeris (DE431) value.  Precision is 2 dp
  # (~14 min) rather than 4 dp because astropy's builtin ephemeris differs
  # from DE431 by ~1-2 arcsec for Jupiter in 2017, shifting this transit by
  # ~3 minutes (2458008.4531 with the builtin ephemeris).
  collection_helper.assert_approx_equals(transits, [
           Transit(body=Graha.JUPITER, jd=2458008.4510242934, anga_type=AngaType.RASHI.name, value_1=6, value_2=7)], floating_point_precision=2)
  assert Graha.singleton(Graha.SUN).get_transits(jd_start=2458162.545722, jd_end=2458177.545722, anga_type=AngaType.RASHI, ayanaamsha_id=Ayanamsha.CHITRA_AT_180) == []


def test_get_star_longitude():
  numpy.testing.assert_approx_equal(body.get_star_longitude(star="Spica", jd=2458434.083333251), 204.09485939669307)
