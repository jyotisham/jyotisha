import logging
import math
import sys

import methodtools
import swisseph as swe
from scipy.optimize import brentq

from sanskrit_data.schema import common
from sanskrit_data.schema.common import JsonObject


class Transit(JsonObject):
  def __init__(self, body, jd, anga_type, value_1, value_2):
    super().__init__()
    self.body = body
    self.jd = jd
    self.anga_type = anga_type
    self.value_1 = value_1
    self.value_2 = value_2


class Graha(JsonObject):
  SUN = "sun"
  MOON = "moon"
  JUPITER = "jupiter"
  VENUS = "venus"
  MERCURY = "mercury"
  MARS = "mars"
  SATURN = "saturn"
  RAHU = "rahu"
  KETU = "ketu"
  PLANETS_REVERSE_ORDER = [SATURN, JUPITER, MARS, VENUS, MERCURY, RAHU, KETU]

  BODY_TO_ANGULAR_DIA_DEGREES = {SUN: .53, JUPITER: 0.0147222, VENUS: 0.0183333, SATURN: 0.005583, MARS: 0.006972, MERCURY: 0.00361111}

  @methodtools.lru_cache(maxsize=None)
  @classmethod
  def singleton(cls, body_name):
    return cls(body_name=body_name)

  def __init__(self, body_name):
    super().__init__()
    self.body_name = body_name

  def _get_swisseph_id(self):
    body_id = -1
    if self.body_name == Graha.SUN:
      body_id = swe.SUN
    elif self.body_name == Graha.MOON:
      body_id = swe.MOON
    elif self.body_name == Graha.JUPITER:
      body_id = swe.JUPITER
    elif self.body_name == Graha.VENUS:
      body_id = swe.VENUS
    elif self.body_name == Graha.MERCURY:
      body_id = swe.MERCURY
    elif self.body_name == Graha.MARS:
      body_id = swe.MARS
    elif self.body_name == Graha.SATURN:
      body_id = swe.SATURN
    elif self.body_name == Graha.RAHU:
      # The mean node, as the siddhaantas and printed panchaangas reckon Rahu (and Ketu, opposite it);
      # the true node swings up to about 1.7 degrees about it, moving its rashi changes by up to weeks.
      body_id = swe.MEAN_NODE
    return body_id

  @methodtools.lru_cache(maxsize=10)
  def get_longitude(self, jd, ayanaamsha_id=None):
    """
    
    :param jd: 
    :param ayanaamsha_id: 
    Default value of ayanaamsha_id here is deliberately None.
    :return: 
    """
    if ayanaamsha_id is not None:
      from jyotisha.panchaanga.temporal.zodiac import Ayanamsha
      return (self.get_longitude(jd=jd) - Ayanamsha.singleton(ayanaamsha_id).get_offset(jd)) % 360
    else:
      
      if self.body_name == Graha.KETU:
        return (swe.degnorm(swe.calc_ut(jd, swe.MEAN_NODE)[0][0]) + 180) % 360
      return swe.degnorm(swe.calc_ut(jd, self._get_swisseph_id())[0][0])

  @methodtools.lru_cache(maxsize=10)
  def get_latitude(self, jd):
    """
    Ecliptic latitude in degrees (signed; north of the ecliptic is positive).
    Unlike longitude, this is unaffected by ayanaamsha, since precession
    correction is a rotation about the ecliptic pole.
    """
    if self.body_name == Graha.KETU:
      return -swe.calc_ut(jd, swe.MEAN_NODE)[0][1]
    return swe.calc_ut(jd, self._get_swisseph_id())[0][1]

  @methodtools.lru_cache(maxsize=10)
  def get_ra_dec(self, jd):
    """
    (right ascension, declination) in degrees, equatorial coordinates.
    """
    if self.body_name == Graha.KETU:
      ra, dec = swe.calc_ut(jd, swe.MEAN_NODE, swe.FLG_EQUATORIAL)[0][0:2]
      return (ra + 180) % 360, -dec
    ra, dec = swe.calc_ut(jd, self._get_swisseph_id(), swe.FLG_EQUATORIAL)[0][0:2]
    return ra, dec

  def get_transits(self, jd_start: float, jd_end: float, ayanaamsha_id: str, anga_type: object) -> [Transit]:
    """Returns the next transit of the given planet e.g. jupiter

      Args:
        float jd_start, jd_end: The Julian Days between which transits must be computed
        int planet  - e.g. sun, jupiter, ...
    
      Returns:
        List of tuples [(float jd_transit, int old_rashi, int new_rashi)]
    
      
    """

    transits = []
    arc_length = anga_type.arc_length
    MIN_JUMP = min(1.0, jd_end - jd_start)
    # TODO: Could be tweaked based on planet using a dict?

    curr_L_bracket = jd_start
    curr_R_bracket = jd_start + MIN_JUMP

    while curr_R_bracket <= jd_end:
      L_division = math.floor(self.get_longitude(curr_L_bracket,
                                                     ayanaamsha_id=ayanaamsha_id) / arc_length) + 1
      R_division = math.floor(self.get_longitude(curr_R_bracket,
                                                     ayanaamsha_id=ayanaamsha_id) / arc_length) + 1

      if L_division == R_division:
        curr_R_bracket += MIN_JUMP
      else:
        # We have bracketed a transit!
        if L_division < R_division:
          target = R_division
        else:
          # retrograde transit
          target = L_division
        try:
          def get_longitude_offset(jd):
            return self.get_longitude(jd=jd, ayanaamsha_id=ayanaamsha_id) + (-target + 1) * arc_length

          # noinspection PyTypeChecker
          jd_transit = \
            brentq(get_longitude_offset,
                   curr_L_bracket, curr_R_bracket)
          transits += [Transit(body=self.body_name, jd=jd_transit, anga_type=anga_type.name, value_1=L_division, value_2=R_division)]
          curr_R_bracket += MIN_JUMP
          curr_L_bracket = jd_transit + MIN_JUMP
        except ValueError:
          logging.error('Unable to compute transit of planet;\
                                   possibly could not bracket correctly!\n')
          return None

    if len(transits) == 0:
      from jyotisha.panchaanga.temporal.time import ist_timezone
      logging.info("Could not find a transit of %s between %s (%f) and %s (%f)", self.body_name, ist_timezone.julian_day_to_local_time_str(jd_start), jd_start, ist_timezone.julian_day_to_local_time_str(jd_end), jd_end)
    return transits

  def get_speed(self, jd):
    """
    Get the speed of the body in degrees per day.

    :param jd:
    :return:
    """
    delta = 0.0001
    return (self.get_longitude(jd + delta) - self.get_longitude(jd - delta)) / (2 * delta)

  def get_phenomena(self, jd, geo_lon=None, geo_lat=None, geo_alt=0):
    """
    Get the (elongation from the sun, apparent angular diameter of disc,
    apparent magnitude) of the body at a given jd, using swisseph's phenomena
    computation (accounts for the body's actual distance from the earth, and
    -- for diameter -- its true, oblateness-corrected volumetric-mean size,
    not just its equatorial diameter).

    :param jd:
    :param geo_lon, geo_lat, geo_alt: if given, computes topocentric phenomena
      (parallax-corrected for an observer at this location) instead of
      geocentric. Matters little for diameter/magnitude, but keeps this
      consistent with get_topocentric_lon_lat when both are used together.
    :return: (elongation_degrees, diameter_degrees, magnitude)
    """
    flag = swe.FLG_SWIEPH
    if geo_lon is not None and geo_lat is not None:
      swe.set_topo(geo_lon, geo_lat, geo_alt)
      flag |= swe.FLG_TOPOCTR
    attr = swe.pheno_ut(jd, self._get_swisseph_id(), flag)
    return attr[2], attr[3], attr[4]

  def get_topocentric_lon_lat(self, jd, geo_lon, geo_lat, geo_alt=0, ayanaamsha_id=None):
    """
    (longitude, latitude) in degrees, topocentric -- i.e. parallax-corrected
    for an observer at geo_lon/geo_lat/geo_alt, rather than geocentric (as
    get_longitude/get_latitude are). Parallax is negligible for the ecliptic
    latitude of distant bodies but can shift a nearby body's apparent
    longitude by a measurable amount, which matters when precisely timing a
    locally-observed phenomenon like graha-yuddha.

    :param ayanaamsha_id: if given, the returned longitude is sidereal
      (ayanaamsha-corrected), matching get_longitude's convention.
    """
    swe.set_topo(geo_lon, geo_lat, geo_alt)
    if self.body_name == Graha.KETU:
      res = swe.calc_ut(jd, swe.MEAN_NODE, swe.FLG_TOPOCTR)[0]
      lon, lat = (res[0] + 180) % 360, -res[1]
    else:
      res = swe.calc_ut(jd, self._get_swisseph_id(), swe.FLG_TOPOCTR)[0]
      lon, lat = swe.degnorm(res[0]), res[1]
    if ayanaamsha_id is not None:
      from jyotisha.panchaanga.temporal.zodiac import Ayanamsha
      lon = (lon - Ayanamsha.singleton(ayanaamsha_id).get_offset(jd)) % 360
    return lon, lat


def longitude_difference(jd, body1, body2):
  """
  
  Specs - 15 - 24 == -9, 15-4 = 11, 15 - 290 = 85
  
  :param jd: 
  :param body1: 
  :param body2: 
  :return: 
  """
  diff = body1.get_longitude(jd=jd) - body2.get_longitude(jd=jd)
  if diff <= 180 and diff >= 0:
    return diff
  if diff <= 0 and diff >= -180:
    return diff
  if diff > 180:
    return diff - 360
  if diff < -180:
    return 360 + diff


def oblique_ascension(ra, dec, latitude):
  """
  Oblique ascension (degrees): the point on the celestial equator that rises
  (or sets) at the same local sidereal time as a body of the given right
  ascension/declination, for an observer at the given geographic latitude.

  OA = RA - ascensional_difference, ascensional_difference = asin(tan(dec) * tan(latitude)).

  This is the standard latitude ("akSAMza") correction for site-dependent
  rise/set-relative phenomena (e.g. combustion/visibility), as distinct from
  a graha's own ecliptic latitude (vikSepa/zara), which is a different,
  observer-independent quantity. Using plain ecliptic longitude in place of
  this is a common but incorrect shortcut for such phenomena.
  """
  x = math.tan(math.radians(dec)) * math.tan(math.radians(latitude))
  x = max(-1.0, min(1.0, x))
  return (ra - math.degrees(math.asin(x))) % 360

def get_star_longitude(star, jd):
  """ Calculate star longitude based on sefstars.txt.
  
  :param star: Example: Spica. 
  :param jd: 
  :return: 
  """
  from jyotisha.panchaanga.temporal import data
  import os
  swe.set_ephe_path(os.path.dirname(data.__file__))
  (long, lat, _, _, _, _) = swe.fixstar_ut(star, jd)[0]
  return long

# Essential for depickling to work.
common.update_json_class_index(sys.modules[__name__])
