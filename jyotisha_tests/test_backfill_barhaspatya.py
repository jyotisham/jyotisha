from jyotisha.panchaanga.writer.generation_project import backfill_barhaspatya


def _write_tsv(path, rows):
  header = backfill_barhaspatya._ordered_header(list(rows[0].keys()))
  backfill_barhaspatya._dump_tsv(path, header, rows)


def _row(gregorian, lunar_samvatsara, sidereal_solar, lunar="01-01"):
  return {
    "gregorian": gregorian,
    "lunar_samvatsara": lunar_samvatsara,
    "lunar": lunar,
    "lunar_month": "चैत्रः",
    "sidereal_solar": sidereal_solar,
    "tithis": "x",
    "vaara": "बुधः",
    "lunar_nakshatras": "y",
    "festivals": "",
  }


def _tree(tmp_path):
  base = tmp_path / "Ujjain" / "SYS" / "gregorian" / "1800s" / "1850s"
  base.mkdir(parents=True)
  # Solar S=1778 (Mesha 1856-57): auto=Prabhava, kṣaya=Vibhava (art. 54 example).
  _write_tsv(str(base / "1856.tsv"), [
    _row("1856-01-15", "X", "मकरः"),   # Jan: S = 1856 - 79 = 1777
    _row("1856-04-10", "X", "मीनः"),   # pre-Meṣa April: S = 1778 - 1 = 1777
    _row("1856-04-20", "X", "मेषः"),   # post-Meṣa April: S = 1778
    _row("1856-07-09", "X", "कटकः"),   # old-spelling alias for Karkaṭa
  ])
  _write_tsv(str(base / "1857.tsv"), [
    _row("1857-03-23", "X", "मीनः"),   # March: S = 1857 - 79 = 1778
  ])
  return str(tmp_path)


def test_expired_saka_derivation():
  assert backfill_barhaspatya.expired_saka_for_row({"gregorian": "1856-01-15", "sidereal_solar": "मकरः"}) == 1777
  assert backfill_barhaspatya.expired_saka_for_row({"gregorian": "1856-04-10", "sidereal_solar": "मीनः"}) == 1777
  assert backfill_barhaspatya.expired_saka_for_row({"gregorian": "1856-04-20", "sidereal_solar": "मेषः"}) == 1778
  assert backfill_barhaspatya.expired_saka_for_row({"gregorian": "2026-09-02", "sidereal_solar": "सिंहः"}) == 1948
  assert backfill_barhaspatya.expired_saka_for_row({"gregorian": "2026-02-09", "sidereal_solar": "कुम्भः"}) == 1947
  assert backfill_barhaspatya.solar_rashi_index({"sidereal_solar": "कटकः"}) == 4
  assert backfill_barhaspatya.solar_rashi_index({"sidereal_solar": "धनुः"}) == 9


def test_backfill_writes_exact_columns(tmp_path):
  root = _tree(tmp_path)
  backfill_barhaspatya.backfill(output_dir=root, workers=1)
  rows = {}
  import glob
  for p in sorted(glob.glob(root + "/**/*.tsv", recursive=True)):
    _header, data = backfill_barhaspatya._read_tsv(p)
    for r in data:
      rows[r["gregorian"]] = r
  # S=1777 rows: auto resolves to surya_bija (S >= 1423).
  assert rows["1856-01-15"]["barhaspatya_samvatsara"] == rows["1856-01-15"]["barhaspatya_samvatsara_surya_bija"]
  assert rows["1856-01-15"]["barhaspatya_samvatsara"] == "क्षयः"
  assert rows["1856-01-15"]["barhaspatya_samvatsara_surya"] == "प्रभवः"
  assert rows["1856-01-15"]["barhaspatya_kshaya_expunged"] == ""
  # S=1778 rows: auto (surya_bija) = Prabhava, Vibhava expunged.
  assert rows["1856-04-20"]["barhaspatya_samvatsara"] == "प्रभवः"
  assert rows["1856-04-20"]["barhaspatya_kshaya_expunged"] == "विभवः"
  assert rows["1856-04-20"]["barhaspatya_samvatsara_arya"] == "विभवः"
  assert rows["1857-03-23"]["barhaspatya_samvatsara"] == "प्रभवः"
  assert rows["1857-03-23"]["barhaspatya_kshaya_expunged"] == "विभवः"
  # New columns slot into canonical TABLE_COLUMN_ORDER (not appended at end).
  header, _data = backfill_barhaspatya._read_tsv(
    root + "/Ujjain/SYS/gregorian/1800s/1850s/1856.tsv")
  from jyotisha.panchaanga.writer.table.day_details import TABLE_COLUMN_ORDER
  assert header == [c for c in TABLE_COLUMN_ORDER if c in header]
  # Idempotent rerun skips finished files without touching them.
  import os, time
  p = os.path.join(root, "Ujjain", "SYS", "gregorian", "1800s", "1850s", "1856.tsv")
  mtime_before = os.path.getmtime(p)
  time.sleep(0.02)
  backfill_barhaspatya.backfill(output_dir=root, workers=1)
  assert os.path.getmtime(p) == mtime_before
