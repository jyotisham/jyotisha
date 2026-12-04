import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import logging
import os

from doc_curation.md.library import arrangement
from jyotisha.panchaanga.spatio_temporal import City
from jyotisha.panchaanga.temporal import ComputationSystem, FestivalOptions
from jyotisha.panchaanga.writer.generation_project import dump_summary, output_dir as DEFAULT_OUTPUT_DIR


SYSTEM_PRESETS = {
  "amaanta": ComputationSystem.MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_180,
  "purnimanta": ComputationSystem.MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_PURNIMANTA__CHITRA_180,
  "full_moon": ComputationSystem.MULTI_FULL_MOON_SIDEREAL_MONTH_ADHIKA__CHITRA_180,
  "kaundinyayana": ComputationSystem.SOLSTICE_POST_DARK_10_ADHIKA__CHITRA_180,
}


def _make_system(system_name: str, no_fests: bool) -> ComputationSystem:
  base = SYSTEM_PRESETS[system_name]
  if not no_fests or base.festival_options.no_fests:
    return base
  return ComputationSystem(
    lunar_month_assigner_type=base.lunar_month_assigner_type,
    ayanaamsha_id=base.ayanaamsha_id,
    festival_options=FestivalOptions(no_fests=True),
  )


def _worker_dump_year(args_tuple):
  year, city_name, system_name, no_fests, overwrite, target_output_dir = args_tuple
  logging.disable(logging.CRITICAL)
  city = City.get_city_from_db(name=city_name)
  cs = _make_system(system_name, no_fests=no_fests)
  dump_summary(
    year=year,
    city=city,
    computation_system=cs,
    allow_precomputed=False,
    overwrite=overwrite,
    precomputed_json_dir=None,
    fix_index=False,
    target_output_dir=target_output_dir,
  )
  return year


def dump_range(
  city_name: str,
  start_year: int,
  end_year: int,
  system_name: str = "amaanta",
  no_fests: bool = True,
  overwrite: bool = False,
  workers: int = 1,
  target_output_dir: str = DEFAULT_OUTPUT_DIR,
  fix_index: bool = True,
):
  years = list(range(start_year, end_year + 1))
  tasks = [(y, city_name, system_name, no_fests, overwrite, target_output_dir) for y in years]
  if workers <= 1 or len(tasks) <= 1:
    for idx, t in enumerate(tasks, 1):
      yr = _worker_dump_year(t)
      if idx % 25 == 0 or idx == len(tasks):
        print(f"[{city_name}/{system_name}] completed {idx}/{len(tasks)} (year {yr})", flush=True)
  else:
    done = 0
    with ProcessPoolExecutor(max_workers=workers) as ex:
      futures = [ex.submit(_worker_dump_year, t) for t in tasks]
      for fut in as_completed(futures):
        yr = fut.result()
        done += 1
        if done % 25 == 0 or done == len(tasks):
          print(f"[{city_name}/{system_name}] completed {done}/{len(tasks)} (latest {yr})", flush=True)
  if fix_index and os.path.isdir(target_output_dir):
    arrangement.fix_index_files(dir_path=target_output_dir, transliteration_target=None, dry_run=False)


def dump_ujjain_history(workers: int = 4, target_output_dir: str = DEFAULT_OUTPUT_DIR):
  dump_range("Ujjain", 200, 1299, system_name="amaanta", no_fests=True, workers=workers, target_output_dir=target_output_dir, fix_index=False)
  dump_range("Ujjain", 200, 923, system_name="purnimanta", no_fests=True, workers=workers, target_output_dir=target_output_dir, fix_index=True)


def dump_delhi_history():
  c = City.get_city_from_db(name="Delhi")
  for year in range(924, 2050):
    dump_summary(year=year, city=c, computation_system=ComputationSystem.MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_PURNIMANTA__CHITRA_180, overwrite=True)


def dump_mysore_history():
  maisUru = City.get_city_from_db(name="Mysore")
  for year in range(1740, 1810):
    dump_summary(year=year, city=maisUru)


def dump_pune_history():
  city = City.get_city_from_db(name="Pune")
  for year in range(1625, 1850):
    dump_summary(year=year, city=city)


def dump_hampi_history():
  city = City.get_city_from_db(name="Hampi")
  for year in range(1300, 1625):
    dump_summary(year=year, city=city)


def dump_bengaluru_history():
  city = City.get_city_from_db(name="sahakAra nagar, bengaLUru")
  for year in range(2010, 2023):
    dump_summary(year=year, city=city, allow_precomputed=False)


def main():
  parser = argparse.ArgumentParser(description="Batch-generate historical panchaanga summary TOMLs.")
  parser.add_argument("--city", required=True, help="City name from places_lat_lon_tz_db.tsv (e.g. Ujjain)")
  parser.add_argument("--system", default="amaanta", choices=sorted(SYSTEM_PRESETS.keys()))
  parser.add_argument("--start", type=int, required=True, help="Start Gregorian year (inclusive)")
  parser.add_argument("--end", type=int, required=True, help="End Gregorian year (inclusive)")
  parser.add_argument("--no-fests", action="store_true", help="Skip festival evaluation (recommended for historical summaries)")
  parser.add_argument("--overwrite", action="store_true", help="Overwrite existing .toml files")
  parser.add_argument("--workers", type=int, default=1, help="Parallel worker processes")
  parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR, help="Output directory root")
  parser.add_argument("--no-fix-index", action="store_true", help="Skip arrangement.fix_index_files at the end")
  args = parser.parse_args()

  dump_range(
    city_name=args.city,
    start_year=args.start,
    end_year=args.end,
    system_name=args.system,
    no_fests=args.no_fests,
    overwrite=args.overwrite,
    workers=args.workers,
    target_output_dir=args.output_dir,
    fix_index=not args.no_fix_index,
  )


if __name__ == '__main__':
  main()
