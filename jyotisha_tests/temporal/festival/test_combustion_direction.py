"""East (prAk) or west (pratyak) for a graha setting into or rising out of combustion: by its
elongation from the Sun, so an evening object sets/rises in the west and a morning one in the east."""
import pytest

from jyotisha.panchaanga.temporal import time
from jyotisha.panchaanga.temporal.body import Graha
from jyotisha.panchaanga.temporal.festival.applier.ecliptic import EclipticFestivalAssigner
from jyotisha.panchaanga.temporal.time import Date


def _jd(y, m, d, h=0):
  return time.utc_gregorian_to_jd(Date(year=y, month=m, day=d, hour=h))


@pytest.mark.parametrize("graha, when, expected", [
  # Venus: inferior conjunction on 2028-06-01. Before it, an evening star that sets into the
  # Sun in the west; after it, a morning star rising in the east.
  (Graha.VENUS, (2028, 5, 26, 22), "pratyak"),
  (Graha.VENUS, (2028, 6, 6, 0), "prAk"),
  # Jupiter: the Sun overtakes it from the west, so it sets in the west and rises in the east.
  (Graha.JUPITER, (2028, 9, 16, 13), "pratyak"),
  (Graha.JUPITER, (2028, 10, 14, 18), "prAk"),
])
def test_combustion_direction(graha, when, expected):
  assert EclipticFestivalAssigner.get_combustion_direction(None, graha, _jd(*when)) == expected
