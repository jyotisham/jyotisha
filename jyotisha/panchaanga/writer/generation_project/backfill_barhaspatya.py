"""One-off backfill: add Bārhaspatya samvatsara columns to pre-generated summary TSVs.

Derives everything from data already present in each row (Gregorian date +
sidereal solar rāśi), so no panchanga recomputation is needed:

    python -m jyotisha.panchaanga.writer.generation_project.backfill_barhaspatya --workers 4

New keys per row (Devanagari, matching the existing TSV schema):
  barhaspatya_samvatsara            -- northern label, Sewell Table I convention ("auto")
  barhaspatya_samvatsara_surya / _surya_bija / _arya / _brihatsamhita
  barhaspatya_kshaya_expunged       -- expunged samvatsara name, or "" if none

The solar year S (expired Śaka) of a row is S = Y - 79 for January-March
dates (or early-April pre-Meṣa days, detected via sidereal solar Meena),
else S = Y - 78 -- the same reckoning DailyPanchaanga.get_year_number with
SIDEREAL_SOLAR_MONTH_DIR uses.
"""

from __future__ import annotations

import argparse
import csv
from concurrent.futures import ProcessPoolExecutor, as_completed
import glob
import logging
import os

from indic_transliteration import sanscript

from jyotisha.panchaanga.temporal import barhaspatya
from jyotisha.panchaanga.temporal.names import NAMES
from jyotisha.panchaanga.writer.generation_project import output_dir as DEFAULT_OUTPUT_DIR
from jyotisha.panchaanga.writer.table.day_details import TABLE_COLUMN_ORDER


def _read_tsv(path: str) -> tuple[list, list]:
  with open(path, encoding="utf-8") as fp:
    reader = csv.DictReader(fp.read().splitlines(), delimiter="\t")
    return (reader.fieldnames or [], list(reader))


def _dump_tsv(path: str, header: list, rows: list) -> None:
  import io
  buf = io.StringIO()
  writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
  writer.writerow(header)
  for row in rows:
    writer.writerow(["" if row.get(col) is None else row.get(col) for col in header])
  with open(path, "w", encoding="utf-8") as fp:
    fp.write(buf.getvalue())


def _ordered_header(fieldnames: list) -> list:
  """Canonical column order first, then any unknown extras (sorted)."""
  header = [c for c in TABLE_COLUMN_ORDER if c in fieldnames]
  return header + sorted(set(fieldnames) - set(header))


_RASHI_NAMES = NAMES["RASHI_NAMES"]["sa"][sanscript.DEVANAGARI]
# Alternate rāśi spellings found in older generated tables.
_RASHI_ALIASES = {"कटकः": "कर्कटः"}
_RASHI_INDEX = {name: idx for idx, name in enumerate(_RASHI_NAMES) if idx > 0}
_RASHI_INDEX.update({alias: _RASHI_INDEX[canon] for alias, canon in _RASHI_ALIASES.items()})

#: Bārhaspatya (northern) table columns written per row (mirrors
#: lookup.BARHASPATYA_COLUMNS / lookup.BARHASPATYA_KSHAYA_COLUMN).
BARHASPATYA_COLUMNS: tuple = (
  "barhaspatya_samvatsara",
  "barhaspatya_samvatsara_surya",
  "barhaspatya_samvatsara_surya_bija",
  "barhaspatya_samvatsara_arya",
  "barhaspatya_samvatsara_brihatsamhita",
)
BARHASPATYA_KSHAYA_COLUMN = "barhaspatya_kshaya_expunged"
_SAMVAT_NAMES = NAMES["SAMVATSARA_NAMES"]["sa"][sanscript.DEVANAGARI]
_SIDDHANTAS = ("surya", "surya_bija", "arya", "brihatsamhita")
_NEW_KEYS = (["barhaspatya_samvatsara"]
             + ["barhaspatya_samvatsara_" + s for s in _SIDDHANTAS]
             + [BARHASPATYA_KSHAYA_COLUMN])


def solar_rashi_index(row: dict) -> int:
  """1-based sidereal solar rāśi index (Meṣa = 1) for a summary-TSV row."""
  name = row.get("sidereal_solar_month") or row.get("sidereal_solar", "")
  if "-" in str(name):
    # Numeric "MM-DD" form (newer dumps) without a month-name key: unusable.
    raise ValueError(f"Cannot determine solar rāśi from {name!r}.")
  try:
    return _RASHI_INDEX[str(name)]
  except KeyError:
    raise ValueError(f"Unknown solar rāśi {name!r}.")


def expired_saka_for_row(row: dict) -> int:
  """Expired Śaka of the row's solar year (S = Y - 79 before Meṣa, else Y - 78)."""
  year, month, _day = (int(x) for x in str(row["gregorian"]).split("-"))
  solar_idx = solar_rashi_index(row)
  if month <= 3 or (month == 4 and solar_idx == 12):
    return year - 79
  return year - 78


def barhaspatya_columns(row: dict) -> dict:
  """Compute the six Bārhaspatya columns for one summary-TSV row."""
  expired_saka = expired_saka_for_row(row)
  cols = {
    "barhaspatya_samvatsara": _SAMVAT_NAMES[barhaspatya.samvatsara_index(expired_saka)],
  }
  for siddhanta in _SIDDHANTAS:
    cols["barhaspatya_samvatsara_" + siddhanta] = _SAMVAT_NAMES[
      barhaspatya.samvatsara_index(expired_saka, siddhanta=siddhanta)]
  expunged = barhaspatya.kshaya_in_solar_year(expired_saka)
  cols[BARHASPATYA_KSHAYA_COLUMN] = _SAMVAT_NAMES[expunged] if expunged is not None else ""
  return cols


def _backfill_file(path: str, overwrite: bool = False) -> tuple:
  try:
    fieldnames, rows = _read_tsv(path)
  except Exception as exc:  # noqa: BLE001 - report and continue with other files
    return (path, 0, f"unparseable: {exc}")
  if not fieldnames or not rows:
    return (path, 0, "empty file")
  # New columns slot into canonical TABLE_COLUMN_ORDER (not appended at end).
  header = _ordered_header(list(fieldnames) + [k for k in _NEW_KEYS if k not in fieldnames])
  if rows and not overwrite and all(k in fieldnames for k in _NEW_KEYS):
    # Normalize column order even when values are already present.
    if list(fieldnames) != header:
      try:
        _dump_tsv(path, header, rows)
      except Exception as exc:  # noqa: BLE001
        return (path, 0, f"write failed: {exc}")
      return (path, 0, "reordered")
    return (path, 0, "already done")
  done = 0
  for row in rows:
    try:
      row.update(barhaspatya_columns(row))
    except Exception as exc:  # noqa: BLE001 - report file, keep going
      return (path, done, f"row {row.get('gregorian')}: {exc}")
    done += 1
  try:
    _dump_tsv(path, header, rows)
  except Exception as exc:  # noqa: BLE001
    return (path, done, f"write failed: {exc}")
  return (path, done, None)


def backfill(output_dir: str = DEFAULT_OUTPUT_DIR, overwrite: bool = False, workers: int = 1,
             limit: int | None = None) -> None:
  paths = sorted(glob.glob(os.path.join(output_dir, "**", "*.tsv"), recursive=True))
  if limit is not None:
    paths = paths[:limit]
  logging.info("Backfilling %d TSV files (workers=%d, overwrite=%s).", len(paths), workers, overwrite)
  total_rows = 0
  problems: list = []
  if workers <= 1:
    results = [_backfill_file(p, overwrite) for p in paths]
  else:
    results = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
      futures = [ex.submit(_backfill_file, p, overwrite) for p in paths]
      for i, fut in enumerate(as_completed(futures), 1):
        results.append(fut.result())
        if i % 500 == 0 or i == len(futures):
          print(f"  ... {i}/{len(futures)} files", flush=True)
  for path, nrows, err in results:
    total_rows += nrows
    if err not in (None, "already done", "reordered"):
      problems.append((path, err))
  print(f"Backfilled {total_rows} rows in {len(paths)} files.")
  if problems:
    print(f"{len(problems)} files with problems:")
    for path, err in problems[:20]:
      print(f"  {path}: {err}")


def main() -> None:
  parser = argparse.ArgumentParser(description="Backfill Bārhaspatya columns into pre-generated summary TSVs.")
  parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
  parser.add_argument("--overwrite", action="store_true", help="Recompute even where columns exist.")
  parser.add_argument("--workers", type=int, default=1)
  parser.add_argument("--limit", type=int, default=None, help="Only process the first N files (smoke test).")
  args = parser.parse_args()
  backfill(output_dir=args.output_dir, overwrite=args.overwrite, workers=args.workers, limit=args.limit)


if __name__ == "__main__":
  main()
