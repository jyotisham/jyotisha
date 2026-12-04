import os
import pytest

from jyotisha.panchaanga.writer.generation_project import lookup


SAMPLE_TOML_1601 = """
[[data]]
gregorian = "1601-04-03"
julian = "1601-03-24"
islamic = "1009-09-29"
islamic_month = "Ramaḍān"
Indian_civil = "1523-01-13"
lunar = "12-30"
lunar_month = "फाल्गुनः"
lunar_samvatsara = "शार्वरी"
"lunar_year (shaka)" = 1522
"lunar_year (kali)" = 4701
tropical = "01-13"
tropical_month = "मधुः"
sidereal_solar = "मीनः"
tithis = "**तिथिः** — अमावास्या►18:00; शुक्ल-प्रथमा►"
vaara = "मङ्गलः"
lunar_nakshatras = "**नक्षत्रम्** — रेवती►15:00; अश्विनी►"
festivals = ""

[[data]]
gregorian = "1601-04-04"
julian = "1601-03-25"
islamic = "1009-10-01"
islamic_month = "Shawwāl"
Indian_civil = "1523-01-14"
lunar = "01-01"
lunar_month = "चैत्रः"
lunar_samvatsara = "प्लवः"
"lunar_year (shaka)" = 1523
"lunar_year (kali)" = 4702
tropical = "01-14"
tropical_month = "मधुः"
sidereal_solar = "मीनः"
tithis = "**तिथिः** — शुक्ल-प्रथमा►16:00; शुक्ल-द्वितीया►"
vaara = "बुधः"
lunar_nakshatras = "**नक्षत्रम्** — अश्विनी►14:00; अपभरणी►"
festivals = "युगादिः"
"""

SAMPLE_TOML_1602 = """
[[data]]
gregorian = "1602-03-23"
julian = "1602-03-13"
islamic = "1010-09-29"
islamic_month = "Ramaḍān"
Indian_civil = "1524-01-02"
lunar = "12-30"
lunar_month = "फाल्गुनः"
lunar_samvatsara = "प्लवः"
"lunar_year (shaka)" = 1523
"lunar_year (kali)" = 4702
tropical = "01-02"
tropical_month = "मधुः"
sidereal_solar = "मीनः"
tithis = "**तिथिः** — अमावास्या►19:00; शुक्ल-प्रथमा►"
vaara = "शनिः"
lunar_nakshatras = "**नक्षत्रम्** — उत्तरप्रोष्ठपदा►10:00; रेवती►"
festivals = ""
"""

SAMPLE_TOML_1607 = """
[[data]]
gregorian = "1607-04-10"
julian = "1607-03-31"
islamic = "1015-12-12"
islamic_month = "Dhū al-Ḥijjah"
Indian_civil = "1529-01-20"
lunar = "01-14"
lunar_month = "चैत्रः"
lunar_samvatsara = "प्लवङ्गः"
"lunar_year (shaka)" = 1529
"lunar_year (kali)" = 4708
tropical = "01-20"
tropical_month = "मधुः"
sidereal_solar = "मेषः"
tithis = "**तिथिः** — शुक्ल-चतुर्दशी►12:00; पौर्णमासी►"
vaara = "शुक्रः"
lunar_nakshatras = "**नक्षत्रम्** — हस्तः►11:00; चित्रा►"
festivals = ""
"""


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
  (base / "1601.toml").write_text(SAMPLE_TOML_1601, encoding="utf-8")
  (base / "1602.toml").write_text(SAMPLE_TOML_1602, encoding="utf-8")
  (base / "1607.toml").write_text(SAMPLE_TOML_1607, encoding="utf-8")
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
  spans = lookup.find_samvatsara_spans(
    "plava", years="1600s", system="amaanta", output_dir=sample_output_dir
  )
  assert len(spans) == 1
  assert spans[0]["samvatsara"] == "प्लवः"
  assert spans[0]["gregorian_start"] == "1601-04-04"
  assert spans[0]["gregorian_end"] == "1602-03-23"
  assert spans[0]["shaka"] == 1523


def test_samvatsara_systems_north_south():
  # Anchors shared with the Hugo lookup page (calendar-lookup.js).
  assert lookup.samvatsara_index("प्रभवः") == 1
  assert lookup.samvatsara_index("प्लवः") == 35
  assert lookup.samvatsara_index("रौद्रः") == 54
  assert lookup.samvatsara_by_index(61) == "प्रभवः"
  assert lookup.north_minus_south_offset(906) == 0
  assert lookup.north_minus_south_offset(1971) == 13
  assert lookup.north_minus_south_offset(2026) == 14
  # 2026: Northern Raudra == Southern Parābhava (documented anchor).
  assert lookup.southern_to_northern_approx("पराभवः", 2026) == "रौद्रः"
  assert lookup.resolve_samvatsara_system(None) == "southern"
  assert lookup.resolve_samvatsara_system("northern") == "northern"
  with pytest.raises(ValueError):
    lookup.resolve_samvatsara_system("jovian")


def test_northern_samvatsara_maps_to_southern_tables(sample_output_dir):
  # Sample tables store Southern names; Northern Plava (~1601) maps to
  # Southern Vijaya/Nandana/Khara across the 1600s (offset ~8 there), so a
  # Northern "plava" query must NOT false-positive on Southern Plava rows.
  assert lookup.search_days(
    years="1600s", system="amaanta", samvatsara="plava",
    samvatsara_system="northern", output_dir=sample_output_dir,
  ) == []
  # Northern Saumya (43) in 1601 = Southern Plava (35) + offset 8.
  spans = lookup.find_samvatsara_spans(
    "saumya", years="1600s", system="amaanta", output_dir=sample_output_dir,
    samvatsara_system="northern",
  )
  assert len(spans) == 1
  assert spans[0]["samvatsara_system"] == "northern"
  assert spans[0]["southern_equivalent"] == "प्लवः"
  assert spans[0]["gregorian_start"] == "1601-04-04"
  assert spans[0]["gregorian_end"] == "1602-03-23"
  hits = lookup.search_days(
    years="1600s", system="amaanta", samvatsara="saumya",
    samvatsara_system="northern", masa="chaitra", tithi="S1",
    vaara="wed", nakshatra="bharani", output_dir=sample_output_dir,
  )
  assert len(hits) == 1
  assert hits[0]["gregorian"] == "1601-04-04"
  # ...while the Southern query matches the Southern table value directly.
  hits_south = lookup.search_days(
    years="1600s", system="amaanta", samvatsara="plava",
    output_dir=sample_output_dir,
  )
  assert {h["gregorian"] for h in hits_south} >= {"1601-04-04", "1602-03-23"}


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
      "1667.toml",
    )
  ),
  reason="Pre-generated calendar output submodule not populated",
)
def test_real_output_plava_1600s_and_1667():
  spans = lookup.find_samvatsara_spans("plava", years="1600s", system="amaanta")
  assert [(s["gregorian_start"], s["gregorian_end"]) for s in spans] == [
    ("1601-04-04", "1602-03-23"),
    ("1661-03-31", "1662-03-20"),
  ]
  rows = lookup.lookup_date("2-9-1667", calendar="both", system="amaanta")
  assert {r["gregorian"] for r in rows} == {"1667-09-02", "1667-09-12"}
