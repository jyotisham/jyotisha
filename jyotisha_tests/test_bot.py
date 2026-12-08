import os
from unittest.mock import patch

from jyotisha.bot import get_panchaanga_messages
from jyotisha.panchaanga import spatio_temporal
from jyotisha.panchaanga.spatio_temporal.periodical import Panchaanga


def test_get_panchaanga_messages():
  json_path = os.path.join(
    os.path.dirname(__file__), "spatio_temporal", "data", "Chennai-2019.json"
  )
  panchaanga_2019 = Panchaanga.read_from_file(filename=json_path)
  city = spatio_temporal.City.get_city_from_db("Chennai")

  with patch(
    "jyotisha.panchaanga.spatio_temporal.annual.get_panchaanga_for_year",
    return_value=panchaanga_2019,
  ):
    messages = get_panchaanga_messages(
      city=city,
      computation_system_str="MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180",
      date_str="2019-01-14",
      next_day=False,
      max_length=4096,
    )

  # First message: pre-utsava portions only (viewer URL + day summary, no utsava heading).
  assert len(messages) > 1
  pre_utsava = messages[0]
  assert "https://jyotisham.github.io/jyotisha/day-details/" in pre_utsava
  assert "### 2019-01-14" in pre_utsava
  assert "उत्सवाः" not in pre_utsava

  # Each subsequent message corresponds to one utsava event.
  utsava_messages = messages[1:]
  dp = next(
    d for d in panchaanga_2019.daily_panchaangas_sorted()
    if d.date.get_date_str() == "2019-01-14"
  )
  assert len(utsava_messages) == len(dp.festival_id_to_instance)
  for msg in utsava_messages:
    assert msg.startswith("##### ")
    assert len(msg) <= 4096
    assert "Edit config file" not in msg
