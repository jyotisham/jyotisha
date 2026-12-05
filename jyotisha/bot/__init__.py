import logging
from datetime import datetime, timedelta

import regex

from jyotisha.panchaanga.temporal import era

# Site base serving the dynamic panchaanga viewer pages.
SITE_BASE = "https://jyotisham.github.io/jyotisha"


def get_panchaanga_md(city, computation_system_str, date_str, next_day, max_length):
  """Compute the day's panchaanga markdown on the fly (no pre-generated files needed)."""
  if date_str is None:
    today = city.get_timezone_obj().current_time()
    date_str = "%04d-%02d-%02d" % (today.year, today.month, today.day)
    year = int(today.year)
  else:
    year = int(date_str[:4])
  if next_day:
    tomorrow = datetime.strptime(date_str, "%Y-%m-%d") + timedelta(days=1)
    date_str = "%04d-%02d-%02d" % (tomorrow.year, tomorrow.month, tomorrow.day)
    year = int(tomorrow.year)

  from indic_transliteration import sanscript
  from jyotisha.panchaanga.spatio_temporal import annual
  from jyotisha.panchaanga.temporal import ComputationSystem, names
  from jyotisha.panchaanga.writer.md import day_details

  # Directory names use ...__CHITRA_AT_180; the enum members use ...__CHITRA_180.
  computation_system = getattr(
    ComputationSystem, computation_system_str.replace("__CHITRA_AT_180", "__CHITRA_180"))
  panchaanga = annual.get_panchaanga_for_year(
    city=city, year=year, year_type=era.ERA_GREGORIAN,
    computation_system=computation_system, allow_precomputed=True)
  dailies = panchaanga.daily_panchaangas_sorted()
  day_index = next(
    i for i, dp in enumerate(dailies) if dp.date.get_date_str() == date_str)
  daily_panchaanga = dailies[day_index]
  (title, details) = day_details.day_summary(
    d=day_index, panchaanga=panchaanga, script=sanscript.DEVANAGARI, subsection_md="####")
  md = "### %s\n%s\n#### %s\n%s" % (
    date_str, computation_system.get_short_id_str(), title, details)
  festival_md = day_details.get_festivals_md(
    daily_panchaanga=daily_panchaanga, panchaanga=panchaanga,
    languages=["sa"], scripts=[sanscript.DEVANAGARI], subsection_md="#####")
  if festival_md != "":
    md += "\n#### %s\n%s" % (
      names.translate_or_transliterate(text="utsavAH", script=sanscript.DEVANAGARI), festival_md)

  city_slug = regex.sub("[^a-zA-Z]+", "-", city.name)
  viewer_url = "%s/year-details/?city=%s&system=%s&date=%s" % (
    SITE_BASE, city_slug, computation_system_str, date_str)
  md = "%s\n\n%s" % (viewer_url, md)
  if len(md) >= max_length - 50:
    truncation_message = "\n\n Message truncated. Please visit URL at top for full details."
    md = md[:max_length - len(truncation_message) - 10] + truncation_message
  logging.info("Sending message: \n%s", md)
  return md
