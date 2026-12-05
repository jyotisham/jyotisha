"""
Module where we generate and present certain calendars automatically for handy use and as usage examples.
"""
import codecs
import logging
import os

import jyotisha
from jyotisha.panchaanga.spatio_temporal import annual
from jyotisha.panchaanga.temporal import ComputationSystem, era
from jyotisha.panchaanga.writer import ics
from jyotisha.panchaanga.writer.table.day_details import to_table_dict, rows_to_tsv

output_dir = os.path.join(os.path.dirname(os.path.dirname(jyotisha.__file__)), "hugo-source", "content", "output")


def dump_ics(panchaanga, period_str):
  """Write only the .ics calendar (no .md pages — those are served by the
  dynamic year-summary / year-details viewer pages)."""
  ics_calendar = ics.compute_calendar(panchaanga)
  (year_type, year) = period_str.split("/")
  year = int(year)
  out_path = get_canonical_path(city=panchaanga.city.name, computation_system_str=str(panchaanga.computation_system), year=year, year_type=year_type)
  os.makedirs(os.path.dirname(out_path), exist_ok=True)
  ics.write_to_file(ics_calendar, os.path.join(out_path + ".ics"))


def dump_ics_md_pair(panchaanga, period_str):
  """Back-compat alias — writes only the .ics (md pages retired)."""
  dump_ics(panchaanga=panchaanga, period_str=period_str)


def dump_detailed(year, city, year_type, computation_system=ComputationSystem.MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_180, allow_precomputed=False):
  logging.info("Generating detailed panchaanga for %s year %d (%s), with computation system %s ", city.name, year, year_type, str(computation_system))
  panchaanga = annual.get_panchaanga_for_year(city=city, year=year, computation_system=computation_system, year_type=year_type, allow_precomputed=allow_precomputed)
  dump_ics_md_pair(panchaanga=panchaanga, period_str="%s/%04d" % (year_type, year))
  dump_summary(year=year, city=city, year_type=year_type, computation_system=computation_system, allow_precomputed=True)


def dump_summary(year, city, year_type=era.ERA_GREGORIAN, computation_system=ComputationSystem.MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_180, allow_precomputed=False, overwrite=False, precomputed_json_dir="~/Documents/jyotisha", target_output_dir=None):
  """Write the year's summary TSV (no .md pages — served by viewer pages)."""
  dest_root = target_output_dir or output_dir
  out_path = get_canonical_path(city=city.name, computation_system_str=str(computation_system), year=year, year_type=year_type, output_dir=dest_root)
  if os.path.exists(out_path + ".tsv") and not overwrite:
    logging.info(f"{out_path}.tsv exists. skipping")
    return
  logging.info("Generating summary panchaanga for %s year %d (%s), with computation system %s ", city.name, year, year_type, str(computation_system))
  panchaanga = annual.get_panchaanga_for_year(city=city, year=year, computation_system=computation_system, year_type=year_type, allow_precomputed=allow_precomputed, precomputed_json_dir=precomputed_json_dir)
  year_table = to_table_dict(panchaanga=panchaanga)
  os.makedirs(os.path.dirname(out_path), exist_ok=True)
  with codecs.open(out_path + ".tsv", "w", encoding="utf-8") as fp:
    fp.write(rows_to_tsv(year_table))


def get_canonical_path(city, computation_system_str, year, year_type=era.ERA_GREGORIAN, output_dir=output_dir):
  if isinstance(year, str):
    year = int(year)
  out_path = os.path.join(output_dir, city, computation_system_str, year_type,
                          '%02d00s/%03d0s/%04d' % (int(year / 100), int(year / 10), year))
  return out_path
