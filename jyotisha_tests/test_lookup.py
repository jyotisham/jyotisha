import os
import pytest

from jyotisha.panchaanga.writer.generation_project import lookup


def _row(gregorian, julian, islamic, islamic_month, indian_civil, lunar,
         lunar_month, lunar_samvatsara, shaka, kali, tropical, tropical_month,
         sidereal_solar, tithis, vaara, lunar_nakshatras, festivals):
  return {
    "gregorian": gregorian,
    "julian": julian,
    "islamic": islamic,
    "islamic_month": islamic_month,
    "Indian_civil": indian_civil,
    "lunar": lunar,
    "lunar_month": lunar_month,
    "lunar_samvatsara": lunar_samvatsara,
    "lunar_year (shaka)": shaka,
    "lunar_year (kali)": kali,
    "tropical": tropical,
    "tropical_month": tropical_month,
    "sidereal_solar": sidereal_solar,
    "tithis": tithis,
    "vaara": vaara,
    "lunar_nakshatras": lunar_nakshatras,
    "festivals": festivals,
  }


SAMPLE_ROWS_1601 = [
  _row("1601-04-03", "1601-03-24", "1009-09-29", "Ramaḍān", "1523-01-13",
       "12-30", "फाल्गुनः", "शार्वरी", 1522, 4701, "01-13", "मधुः", "मीनः",
       "**तिथिः** — अमावास्या►18:00; शुक्ल-प्रथमा►", "मङ्गलः",
       "**नक्षत्रम्** — रेवती►15:00; अश्विनी►", ""),
  _row("1601-04-04", "1601-03-25", "1009-10-01", "Shawwāl", "1523-01-14",
       "01-01", "चैत्रः", "प्लवः", 1523, 4702, "01-14", "मधुः", "मीनः",
       "**तिथिः** — शुक्ल-प्रथमा►16:00; शुक्ल-द्वितीया►", "बुधः",
       "**नक्षत्रम्** — अश्विनी►14:00; अपभरणी►", "युगादिः"),
]

SAMPLE_ROWS_1602 = [
  _row("1602-03-23", "1602-03-13", "1010-09-29", "Ramaḍān", "1524-01-02",
       "12-30", "फाल्गुनः", "प्लवः", 1523, 4702, "01-02", "मधुः", "मीनः",
       "**तिथिः** — अमावास्या►19:00; शुक्ल-प्रथमा►", "शनिः",
       "**नक्षत्रम्** — उत्तरप्रोष्ठपदा►10:00; रेवती►", ""),
]

SAMPLE_ROWS_1607 = [
  _row("1607-04-10", "1607-03-31", "1015-12-12", "Dhū al-Ḥijjah", "1529-01-20",
       "01-14", "चैत्रः", "प्लवङ्गः", 1529, 4708, "01-20", "मधुः", "मेषः",
       "**तिथिः** — शुक्ल-चतुर्दशी►12:00; पौर्णमासी►", "शुक्रः",
       "**नक्षत्रम्** — हस्तः►11:00; चित्रा►", ""),
]


def _write_sample_tsv(path, rows):
  from jyotisha.panchaanga.writer.table.day_details import rows_to_tsv
  path.write_text(rows_to_tsv({"data": rows}), encoding="utf-8")


@pytest.fixture
def sample_output_dir(tmp_path):
  base = (
    tmp_path
    / "Hampi"
    / "MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180"
    / "gregorian"
    / "1600s"
    / "1600s"
  )
  base.mkdir(parents=True)
  _write_sample_tsv(base / "1601.tsv", SAMPLE_ROWS_1601)
  _write_sample_tsv(base / "1602.tsv", SAMPLE_ROWS_1602)
  _write_sample_tsv(base / "1607.tsv", SAMPLE_ROWS_1607)
  return str(tmp_path)


def test_resolvers():
  assert lookup.resolve_samvatsara("plava") == "प्लवः"
  assert lookup.resolve_samvatsara("प्लव") == "प्लवः"
  assert lookup.resolve_samvatsara("plavanga") == "प्लवङ्गः"
  assert lookup.resolve_samvatsara("xaya") == "क्षयः"
  assert lookup.resolve_samvatsara("hevilambi") == "हेमलम्बः"

  assert lookup.resolve_masa("ashvina") == ("आश्वयुजः", None)
  assert lookup.resolve_masa("jyeshtha") == ("ज्यैष्ठः", None)
  assert lookup.resolve_masa("adhika jyeshtha") == ("ज्यैष्ठः", True)
  assert lookup.resolve_masa("2.5") == ("वैशाखः", True)

  assert lookup.resolve_vaara("saturday") == "शनिः"
  assert lookup.resolve_vaara("ravi") == "भानुः"
  assert lookup.resolve_nakshatra("bharani") == "अपभरणी"
  assert lookup.resolve_nakshatra("dhanishtha") == "श्रविष्ठा"

  assert lookup.resolve_tithi("S3") == (3, "शुक्ल-तृतीया")
  assert lookup.resolve_tithi("shukla-3") == (3, "शुक्ल-तृतीया")
  assert lookup.resolve_tithi("K11") == (26, "कृष्ण-एकादशी")
  assert lookup.resolve_tithi("purnima") == (15, "पौर्णमासी")
  assert lookup.resolve_tithi("amavasya") == (30, "अमावास्या")


def test_parse_year_range_and_date():
  assert lookup.parse_year_range("1600s") == (1600, 1699)
  assert lookup.parse_year_range("1660s") == (1660, 1669)
  assert lookup.parse_year_range("1625-1650") == (1625, 1650)
  assert lookup.parse_year_range("1667") == (1667, 1667)

  assert lookup.parse_civil_date("2-9-1667") == (1667, 9, 2)
  assert lookup.parse_civil_date("2-9-1667", mdy=True) == (1667, 2, 9)
  assert lookup.parse_civil_date("1667-09-02") == (1667, 9, 2)


def test_samvatsara_does_not_confuse_plava_and_plavanga(sample_output_dir):
  spans, _kshaya = lookup.find_samvatsara_spans(
    "plava", years="1600s", system="amaanta", output_dir=sample_output_dir
  )
  assert len(spans) == 1
  assert spans[0]["samvatsara"] == "प्लवः"
  assert spans[0]["gregorian_start"] == "1601-04-04"
  assert spans[0]["gregorian_end"] == "1602-03-23"
  assert spans[0]["shaka"] == 1523


def test_samvatsara_systems_north_south():
  # Helpers shared with the JS lookup page (same siddhantic rules).
  assert lookup.samvatsara_index("प्रभवः") == 1
  assert lookup.samvatsara_index("प्लवः") == 35
  assert lookup.samvatsara_index("रौद्रः") == 54
  assert lookup.resolve_samvatsara_system(None) == "southern"
  assert lookup.resolve_samvatsara_system("northern") == "northern"
  with pytest.raises(ValueError):
    lookup.resolve_samvatsara_system("jovian")
  # Exact Gregorian-year pruning for northern queries (rule-based, no approximations).
  # Northern Plava in the 1600s falls on 1652-04..1653-04 (solar S=1574, auto).
  assert lookup.northern_candidate_gregorian_years("प्लवः", 1600, 1699) == {1652, 1653}
  assert 2026 in lookup.northern_candidate_gregorian_years("रौद्रः", 2020, 2029)
  assert lookup.northern_candidate_gregorian_years("xyzzy", 1600, 1699) == set()


def test_northern_exact_matching_with_backfill(sample_output_dir):
  from jyotisha.panchaanga.writer.generation_project import backfill_barhaspatya
  backfill_barhaspatya.backfill(output_dir=sample_output_dir, workers=1)
  # Northern Kilaka labels the 1601-04-03/04 rows (solar S=1522, auto).
  hits = lookup.search_days(
    years="1600s", system="amaanta", samvatsara="kilaka",
    samvatsara_system="northern", output_dir=sample_output_dir,
  )
  assert {h["gregorian"] for h in hits} == {"1601-04-03", "1601-04-04"}
  spans, kshaya_spans = lookup.find_samvatsara_spans(
    "kilaka", years="1600s", system="amaanta", output_dir=sample_output_dir,
    samvatsara_system="northern",
  )
  assert len(spans) == 1
  assert spans[0]["samvatsara"] == "कीलकः"
  assert spans[0]["gregorian_start"] == "1601-04-03"
  assert spans[0]["gregorian_end"] == "1601-04-04"
  assert spans[0]["barhaspatya"]["barhaspatya_samvatsara"] == "कीलकः"
  # Saumya was expunged in solar S=1522 (auto kṣaya): the backfilled column
  # carries it even though no label column does under auto.
  assert spans[0]["kshaya_in_span"] == ["सौम्यः"]
  assert kshaya_spans == []  # same rows already matched as labels via arya/surya
  # ...while the Southern query still matches the Southern table value directly.
  hits_south = lookup.search_days(
    years="1600s", system="amaanta", samvatsara="plava",
    output_dir=sample_output_dir,
  )
  assert {h["gregorian"] for h in hits_south} >= {"1601-04-04", "1602-03-23"}
  # Northern Saumya search matches the same rows via the Ārya/Sūrya label
  # columns (auto expunged Saumya in solar S=1522 but other siddhantas label
  # it) — exact multi-column matching, no approximation.
  hits_sa = lookup.search_days(
    years="1600s", system="amaanta", samvatsara="saumya",
    samvatsara_system="northern", output_dir=sample_output_dir,
  )
  assert {h["gregorian"] for h in hits_sa} == {"1601-04-03", "1601-04-04"}
  assert {h["match_kind"] for h in hits_sa} == {"label"}


def test_northern_kshaya_only_spans(tmp_path):
  # Hand-built rows: kṣaya_expunged set, but no label column carries the name
  # (the expunged samvatsara never labels a year).
  from jyotisha.panchaanga.writer.generation_project import backfill_barhaspatya
  base = tmp_path / "Ujjain" / "SYS" / "gregorian" / "1850s" / "1850s"
  base.mkdir(parents=True)
  rows = []
  for day in ["1856-04-20", "1856-04-21", "1856-05-01"]:
    rows.append({
      "gregorian": day,
      "lunar_samvatsara": "X",
      "lunar": "01-01",
      "lunar_month": "चैत्रः",
      "sidereal_solar": "मेषः",
      "tithis": "x",
      "vaara": "शनिः",
      "lunar_nakshatras": "y",
      "festivals": "",
    })
  header = backfill_barhaspatya._ordered_header(
    list(rows[0].keys()) + list(backfill_barhaspatya._NEW_KEYS))
  backfill_barhaspatya._dump_tsv(str(base / "1856.tsv"), header, rows)
  # Wipe every label column to Prabhava; only the kṣaya column names Vibhava.
  from jyotisha.panchaanga.writer.generation_project.lookup import BARHASPATYA_COLUMNS
  fieldnames, data = backfill_barhaspatya._read_tsv(str(base / "1856.tsv"))
  for r in data:
    for col in BARHASPATYA_COLUMNS:
      r[col] = "प्रभवः"
    r[backfill_barhaspatya.BARHASPATYA_KSHAYA_COLUMN] = "विभवः"
  backfill_barhaspatya._dump_tsv(str(base / "1856.tsv"), backfill_barhaspatya._ordered_header(fieldnames), data)
  spans, kshaya = lookup.find_samvatsara_spans(
    "vibhava", years="1850s", system="all", output_dir=str(tmp_path),
    samvatsara_system="northern", all_cities=True,
  )
  assert spans == []
  assert len(kshaya) == 1
  assert kshaya[0]["kshaya_of"] == "विभवः"
  assert kshaya[0]["gregorian_start"] == "1856-04-20"
  assert kshaya[0]["gregorian_end"] == "1856-05-01"
  # search_days likewise surfaces wiped-label rows as kṣaya hits.
  hits = lookup.search_days(
    years="1850s", system="all", output_dir=str(tmp_path),
    samvatsara="vibhava", samvatsara_system="northern", all_cities=True,
  )
  assert {h["gregorian"] for h in hits} == {"1856-04-20", "1856-04-21", "1856-05-01"}
  assert {h["match_kind"] for h in hits} == {"kshaya"}


def test_date_lookup_gregorian_and_julian(sample_output_dir):
  rows = lookup.lookup_date("25-3-1601", calendar="both", system="amaanta", output_dir=sample_output_dir)
  assert len(rows) == 1
  assert rows[0]["matched_as"] == "julian"
  assert rows[0]["gregorian"] == "1601-04-04"
  assert rows[0]["lunar_samvatsara"] == "प्लवः"


def test_search_days_filters(sample_output_dir):
  hits = lookup.search_days(
    years="1600s",
    system="amaanta",
    samvatsara="plava",
    masa="chaitra",
    tithi="S1",
    vaara="wed",
    nakshatra="bharani",
    output_dir=sample_output_dir,
  )
  assert len(hits) == 1
  assert hits[0]["gregorian"] == "1601-04-04"


@pytest.mark.skipif(
  not os.path.isdir(lookup.DEFAULT_OUTPUT_DIR)
  or not os.path.exists(
    os.path.join(
      lookup.DEFAULT_OUTPUT_DIR,
      "Pune",
      "MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180",
      "gregorian",
      "1600s",
      "1660s",
      "1667.tsv",
    )
  ),
  reason="Pre-generated calendar output submodule not populated",
)
def test_real_output_plava_1600s_and_1667():
  spans, _kshaya = lookup.find_samvatsara_spans("plava", years="1600s", system="amaanta")
  assert [(s["gregorian_start"], s["gregorian_end"]) for s in spans] == [
    ("1601-04-04", "1602-03-23"),
    ("1661-03-31", "1662-03-20"),
  ]
  rows = lookup.lookup_date("2-9-1667", calendar="both", system="amaanta")
  assert {r["gregorian"] for r in rows} == {"1667-09-02", "1667-09-12"}
