import logging
from datetime import datetime, timedelta

import regex

from jyotisha.panchaanga.temporal import era

# Site base serving the dynamic panchaanga viewer pages.
SITE_BASE = "https://jyotisham.github.io/jyotisha"


def _resolve_daily_panchaanga(city, computation_system_str, date_str, next_day):
  """Compute/load the panchaanga and resolve the target day + viewer URL."""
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

  from jyotisha.panchaanga.spatio_temporal import annual
  from jyotisha.panchaanga.temporal import ComputationSystem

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
  city_slug = regex.sub("[^a-zA-Z]+", "-", city.name)
  viewer_url = "%s/day-details/?city=%s&system=%s&date=%s" % (
    SITE_BASE, city_slug, computation_system_str, date_str)
  return date_str, computation_system, panchaanga, day_index, daily_panchaanga, viewer_url


def _truncate_message(md, max_length, fallback_url=None):
  if len(md) >= max_length - 50:
    if fallback_url:
      truncation_message = "\n\n Message truncated. Please visit %s for full details." % fallback_url
    else:
      truncation_message = "\n\n Message truncated. Please visit URL at top for full details."
    md = md[:max_length - len(truncation_message) - 10] + truncation_message
  return md


def get_panchaanga_messages(city, computation_system_str, date_str, next_day, max_length):
  """Return [pre_utsava_md, utsava_1_md, ...] for bots that send one message per section/event."""
  from indic_transliteration import sanscript
  from jyotisha.panchaanga.writer.md import day_details

  date_str, computation_system, panchaanga, day_index, daily_panchaanga, viewer_url = _resolve_daily_panchaanga(
    city, computation_system_str, date_str, next_day)
  (title, details) = day_details.day_summary(
    d=day_index, panchaanga=panchaanga, script=sanscript.DEVANAGARI, subsection_md="####")
  pre_utsava_md = "%s\n\n### %s\n%s\n#### %s\n%s" % (
    viewer_url, date_str, computation_system.get_short_id_str(), title, details)
  messages = [_truncate_message(pre_utsava_md, max_length=max_length)]
  festival_mds = day_details.get_festival_mds(
    daily_panchaanga=daily_panchaanga, panchaanga=panchaanga,
    languages=["sa"], scripts=[sanscript.DEVANAGARI], subsection_md="#####")
  for fest_md in festival_mds:
    url_match = regex.search(r"https://jyotisham\.github\.io/adyatithi/[^\s)]+", fest_md)
    fallback_url = url_match.group(0) if url_match else viewer_url
    messages.append(_truncate_message(fest_md, max_length=max_length, fallback_url=fallback_url))
  for msg in messages:
    logging.info("Sending message: \n%s", msg)
  return messages


def get_panchaanga_md(city, computation_system_str, date_str, next_day, max_length):
  """Compute the day's panchaanga markdown on the fly (no pre-generated files needed)."""
  from indic_transliteration import sanscript
  from jyotisha.panchaanga.temporal import names
  from jyotisha.panchaanga.writer.md import day_details

  date_str, computation_system, panchaanga, day_index, daily_panchaanga, viewer_url = _resolve_daily_panchaanga(
    city, computation_system_str, date_str, next_day)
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

  md = "%s\n\n%s" % (viewer_url, md)
  md = _truncate_message(md, max_length=max_length)
  logging.info("Sending message: \n%s", md)
  return md
