"""Generate per-year gzipped detail TOMLs for the year-details viewer page.

Each ``<YYYY>.details.toml.gz`` holds one ``[[day]]`` table per day with the
fully rendered day text (same content the old per-day .md files carried, plus
the current Bahrspatya lines):

    [[day]]
    gregorian = "2026-01-01"
    title = "..."
    details = '''...'''
    festivals = '''...'''

The viewer fetches the year's file, gunzips it in-browser
(``DecompressionStream``) and renders the requested day with a tiny
markdown-subset renderer — no per-day files on the branch.

Usage:
    python -m jyotisha.panchaanga.writer.generation_project.details \
      --city "sahakAra nagar, bengaLUru" --system amaanta --start 2020 --end 2026
"""

import argparse
import gzip
import logging
import os
import re

from indic_transliteration import sanscript

from jyotisha.panchaanga.spatio_temporal import City, annual
from jyotisha.panchaanga.temporal import ComputationSystem, era, names
from jyotisha.panchaanga.writer.generation_project import get_canonical_path
from jyotisha.panchaanga.writer.md import day_details

SYSTEM_PRESETS = {
  "amaanta": ComputationSystem.MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_180,
  "purnimanta": ComputationSystem.MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_PURNIMANTA__CHITRA_180,
  "full_moon": ComputationSystem.MULTI_FULL_MOON_SIDEREAL_MONTH_ADHIKA__CHITRA_180,
  "kaundinyayana": ComputationSystem.SOLSTICE_POST_DARK_10_ADHIKA__CHITRA_180,
}


def _quote_literal(value: str) -> str:
  # Safety for both spec parsers and the viewer's mini-reader (which splits on
  # exact `[[day]]` lines and full-line `key = "v"` matches).
  assert "'''" not in value, f"TOML-unsafe triple-quote in value: {value[:80]!r}"
  if "\n" not in value:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
  lines = value.split("\n")
  assert all(line.strip() != "'''" for line in lines), f"Triple-quote line in value: {value[:80]!r}"
  assert all(line.strip() != "[[day]]" for line in lines), f"Day-header line in value: {value[:80]!r}"
  assert not any(
    re.match(r"^(gregorian|title|details|festivals)\s*=", line.strip()) for line in lines
  ), f"Key-like line in value: {value[:80]!r}"
  # Closing delimiter always on its own line (round-trips trailing newlines).
  return "'''\n" + value + "\n'''"


def dump_details_toml(city_name: str, system_name: str, year: int, target_output_dir: str) -> str:
  """Compute the year's annual panchaanga and write ``<YYYY>.details.toml.gz``. Returns path."""
  city = City.get_city_from_db(city_name)
  cs = SYSTEM_PRESETS[system_name]
  logging.info("Generating detail TOML for %s year %d (%s)", city_name, year, system_name)
  panchaanga = annual.get_panchaanga_for_year(
    city=city, year=year, computation_system=cs, year_type=era.ERA_GREGORIAN, allow_precomputed=True)
  dailies = panchaanga.daily_panchaangas_sorted()
  out_path = get_canonical_path(
    city=city.name, computation_system_str=str(cs), year=year,
    year_type=era.ERA_GREGORIAN, output_dir=target_output_dir) + ".details.toml"
  os.makedirs(os.path.dirname(out_path), exist_ok=True)
  parts = []
  n_days = 0
  for day_index, dp in enumerate(dailies):
    if dp.date < panchaanga.start_date or dp.date > panchaanga.end_date:
      continue
    date_str = dp.date.get_date_str()
    (title, details) = day_details.day_summary(
      d=day_index, panchaanga=panchaanga, script=sanscript.DEVANAGARI, subsection_md="####")
    festival_md = day_details.get_festivals_md(
      daily_panchaanga=dp, panchaanga=panchaanga,
      languages=["sa"], scripts=[sanscript.DEVANAGARI], subsection_md="#####")
    parts.append("[[day]]\n"
                 f"gregorian = { _quote_literal(date_str)}\n"
                 f"title = {_quote_literal(title)}\n"
                 f"details = {_quote_literal(details)}\n"
                 f"festivals = {_quote_literal(festival_md)}\n")
    n_days += 1
  toml_text = "".join(parts)
  # Validate spec compliance with the stdlib parser (the third-party `toml`
  # package misparses some large literal blocks — do NOT use it here).
  import tomllib
  parsed_days = tomllib.loads(toml_text)["day"]
  assert len(parsed_days) == n_days, f"TOML reparse yielded {len(parsed_days)} days, expected {n_days}"
  gz_path = out_path + ".gz"
  with gzip.open(gz_path, "wt", encoding="utf-8") as fp:
    fp.write(toml_text)
  logging.info("Wrote %s (%d days)", gz_path, n_days)
  return gz_path


def main():
  parser = argparse.ArgumentParser(description="Batch-generate gzipped per-year detail TOMLs.")
  parser.add_argument("--city", required=True)
  parser.add_argument("--system", default="amaanta", choices=sorted(SYSTEM_PRESETS.keys()))
  parser.add_argument("--start", type=int, required=True)
  parser.add_argument("--end", type=int, required=True)
  parser.add_argument("--output-dir", default=None, help="Output directory root (default: hugo output dir).")
  args = parser.parse_args()
  from jyotisha.panchaanga.writer.generation_project import output_dir as DEFAULT_OUTPUT_DIR
  for year in range(args.start, args.end + 1):
    dump_details_toml(city_name=args.city, system_name=args.system, year=year,
                      target_output_dir=args.output_dir or DEFAULT_OUTPUT_DIR)
    print(f"[{args.city}/{args.system}] completed year {year}", flush=True)


if __name__ == "__main__":
  main()
