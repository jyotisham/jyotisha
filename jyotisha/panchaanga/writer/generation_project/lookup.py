"""Query pre-generated current and historical jyotisha calendar summary TSVs.

Reads the annual ``<YYYY>.tsv`` summary tables generated under
``hugo-source/content/output/<city>/<computation_system>/gregorian/<CC>00s/<CC>D0s/<YYYY>.tsv``
(with optional on-the-fly ``DailyPanchaanga`` fallback when ``--compute`` is requested).

CLI usage examples:
    python -m jyotisha.panchaanga.writer.generation_project.lookup inventory
    python -m jyotisha.panchaanga.writer.generation_project.lookup samvatsara plava --years 1600s
    python -m jyotisha.panchaanga.writer.generation_project.lookup samvatsara raudra --years 2020s --samvatsara-system northern
    python -m jyotisha.panchaanga.writer.generation_project.lookup date 2-9-1667
    python -m jyotisha.panchaanga.writer.generation_project.lookup date 1667-09-02 --calendar gregorian
    python -m jyotisha.panchaanga.writer.generation_project.lookup search --years 1600s --samvatsara plava --masa vaishakha --tithi shukla-3 --vaara shani

Tables store Southern lunisolar saṃvatsara names in ``lunar_samvatsara``;
``--samvatsara-system northern`` matches the query exactly against the
pre-generated Bārhaspatya columns (``barhaspatya_samvatsara*``), and reports
kṣaya-expunged names via ``barhaspatya_kshaya_expunged``.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import glob
import json
import os
import re
from typing import Dict, List, Optional, Sequence, Tuple

from indic_transliteration import sanscript

from jyotisha.panchaanga.temporal.names import NAMES
from jyotisha.panchaanga.writer.generation_project import output_dir as DEFAULT_OUTPUT_DIR


SYSTEM_ALIASES: Dict[str, str] = {
  "amaanta": "MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180",
  "amanta": "MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180",
  "purnimanta": "MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_PURNIMANTA__CHITRA_AT_180",
  "puurnimaanta": "MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_PURNIMANTA__CHITRA_AT_180",
  "full_moon": "MULTI_FULL_MOON_SIDEREAL_MONTH_ADHIKA__CHITRA_AT_180",
  "full-moon": "MULTI_FULL_MOON_SIDEREAL_MONTH_ADHIKA__CHITRA_AT_180",
  "kaundinyayana": "SOLSTICE_POST_DARK_10_ADHIKA__CHITRA_AT_180",
  "solstice": "SOLSTICE_POST_DARK_10_ADHIKA__CHITRA_AT_180",
}

# Preferred single city per year when querying a system without --city / --all-cities.
# Pune is preferred over Mysore in the 1730-1849 overlap (avoiding the 3 older Mysore
# files that miswrote सौम्यः as बुधः and omitted shaka/kali years).
DEFAULT_CITY_PRIORITY: Tuple[str, ...] = (
  "Hampi",
  "Pune",
  "sahakAra nagar, bengaLUru",
  "Mysore",
  "Chennai",
  "Ujjain",
  "Delhi",
  "Dallas",
)

# Common English / regional / Sanskrit spelling aliases mapped to jyotisha's exact Devanagari.
SAMVATSARA_ALIASES: Dict[str, str] = {
  "angiras": "अङ्गिराः",
  "pramoduta": "प्रमोदः",
  "pramodota": "प्रमोदः",
  "svabhanu": "सुभानुः",
  "swabhanu": "सुभानुः",
  "dhatu": "धाता",
  "hemalambi": "हेमलम्बः",
  "hevilambi": "हेमलम्बः",
  "vilambi": "विलम्बः",
  "subhakritu": "शुभकृत्",
  "subhakrta": "शुभकृत्",
  "shobhakrit": "शोभनः",
  "shobhakrta": "शोभनः",
  "anala": "नलः",
  "kalayukta": "कालयुक्तिः",
  "siddhartha": "सिद्धार्थी",
  "raudri": "रौद्रः",
  "raktakshi": "रक्ताक्षः",
  "krodhi": "क्रोधी",
  "akṣaya": "क्षयः",
  "akshaya": "क्षयः",
}

MASA_ALIASES: Dict[str, str] = {
  "ashvina": "आश्वयुजः",
  "ashvin": "आश्वयुजः",
  "ashwayuja": "आश्वयुजः",
  "asvina": "आश्वयुजः",
  "asvayuja": "आश्वयुजः",
  "jyeshtha": "ज्यैष्ठः",
  "jyeshta": "ज्यैष्ठः",
  "kartika": "कार्त्तिकः",
  "karthika": "कार्त्तिकः",
  "margashira": "मार्गशीर्षः",
  "margashirsha": "मार्गशीर्षः",
  "margasira": "मार्गशीर्षः",
  "agrahayana": "मार्गशीर्षः",
  "bhadra": "भाद्रपदः",
  "bhadrapada": "भाद्रपदः",
  "sravana": "श्रावणः",
  "shravana": "श्रावणः",
  "pausha": "पौषः",
  "pushya": "पौषः",
  "magha": "माघः",
  "phalguna": "फाल्गुनः",
  "chaitra": "चैत्रः",
  "vaishakha": "वैशाखः",
  "ashadha": "आषाढः",
}

VARA_ALIASES: Dict[str, str] = {
  "sun": "भानुः",
  "sunday": "भानुः",
  "ravi": "भानुः",
  "ravivara": "भानुः",
  "aditya": "भानुः",
  "bhanu": "भानुः",
  "mon": "सोमः",
  "monday": "सोमः",
  "soma": "सोमः",
  "somavara": "सोमः",
  "indu": "सोमः",
  "chandra": "सोमः",
  "tue": "मङ्गलः",
  "tues": "मङ्गलः",
  "tuesday": "मङ्गलः",
  "mangala": "मङ्गलः",
  "mangalavara": "मङ्गलः",
  "bhauma": "मङ्गलः",
  "kuja": "मङ्गलः",
  "wed": "बुधः",
  "wednesday": "बुधः",
  "budha": "बुधः",
  "budhavara": "बुधः",
  "saumya": "बुधः",
  "thu": "गुरुः",
  "thur": "गुरुः",
  "thurs": "गुरुः",
  "thursday": "गुरुः",
  "guru": "गुरुः",
  "guruvara": "गुरुः",
  "brihaspati": "गुरुः",
  "brhaspati": "गुरुः",
  "fri": "शुक्रः",
  "friday": "शुक्रः",
  "shukra": "शुक्रः",
  "shukravara": "शुक्रः",
  "bhrigu": "शुक्रः",
  "sat": "शनिः",
  "saturday": "शनिः",
  "shani": "शनिः",
  "shanivara": "शनिः",
  "manda": "शनिः",
  "sthiravara": "शनिः",
}

NAKSHATRA_ALIASES: Dict[str, str] = {
  "bharani": "अपभरणी",
  "mrigashira": "मृगशीर्षम्",
  "mrigashirsha": "मृगशीर्षम्",
  "mrigasira": "मृगशीर्षम्",
  "ashlesha": "आश्रेषा",
  "aslesha": "आश्रेषा",
  "purvaphalguni": "पूर्वफल्गुनी",
  "uttaraphalguni": "उत्तरफल्गुनी",
  "swati": "स्वाती",
  "svati": "स्वाती",
  "anuradha": "अनूराधा",
  "mula": "मूला",
  "moola": "मूला",
  "dhanishtha": "श्रविष्ठा",
  "dhanishta": "श्रविष्ठा",
  "shravishtha": "श्रविष्ठा",
  "shatabhisha": "शतभिषक्",
  "satabhisha": "शतभिषक्",
  "purvabhadra": "पूर्वप्रोष्ठपदा",
  "purvabhadrapada": "पूर्वप्रोष्ठपदा",
  "uttarabhadra": "उत्तरप्रोष्ठपदा",
  "uttarabhadrapada": "उत्तरप्रोष्ठपदा",
}

TITHI_ORDINAL_TO_INDEX: Dict[str, int] = {
  "1": 1, "prathama": 1, "pratipada": 1, "pratipat": 1, "padyami": 1,
  "2": 2, "dvitiya": 2, "dwitiya": 2, "bidige": 2,
  "3": 3, "tritiya": 3, "trtiya": 3, "tadige": 3,
  "4": 4, "chaturthi": 4, "caturthi": 4, "chauti": 4,
  "5": 5, "panchami": 5, "pancami": 5,
  "6": 6, "shashthi": 6, "sasthi": 6, "shashti": 6,
  "7": 7, "saptami": 7,
  "8": 8, "ashtami": 8, "astami": 8,
  "9": 9, "navami": 9,
  "10": 10, "dashami": 10, "dasami": 10,
  "11": 11, "ekadashi": 11, "ekadasi": 11,
  "12": 12, "dvadashi": 12, "dwadashi": 12, "dvadasi": 12,
  "13": 13, "trayodashi": 13, "trayodasi": 13,
  "14": 14, "chaturdashi": 14, "caturdasi": 14,
  "15": 15, "purnima": 15, "paurnamasi": 15, "pournami": 15, "poornima": 15,
  "30": 30, "amavasya": 30, "amavasi": 30, "amavasye": 30,
}

_DIACRITIC_MAP = str.maketrans("āīūṛṝḷḹēōṃṁḥṅñṭḍṇśṣ", "aiurrlleommhnntdnss")


def normalize_key(text: str) -> str:
  """Normalize Devanagari, IAST, OPTITRANS, or plain-ASCII Sanskrit to a collision-free key."""
  s = text.strip()
  if any("\u0900" <= ch <= "\u097f" for ch in s):
    s = sanscript.transliterate(s, sanscript.DEVANAGARI, sanscript.IAST)
  s = s.lower().translate(_DIACRITIC_MAP)
  s = re.sub(r"[^a-z0-9]", "", s)
  s = (
    s.replace("x", "ks")
    .replace("sh", "s")
    .replace("ch", "c")
    .replace("ri", "r")
    .replace("ee", "i")
    .replace("oo", "u")
  )
  s = re.sub(r"([a-z])\1+", r"\1", s)
  if s.endswith("h") and len(s) > 3:
    s = s[:-1]
  return s


def _build_lookup_map(name_group: str, aliases: Optional[Dict[str, str]] = None) -> Dict[str, str]:
  mapping: Dict[str, str] = {}
  for val in NAMES[name_group]["sa"]["devanagari"]:
    if val == "अस्पष्टम्":
      continue
    mapping[normalize_key(val)] = val
  if aliases:
    for alias, canonical in aliases.items():
      mapping[normalize_key(alias)] = canonical
  return mapping


_SAMVATSARA_MAP = _build_lookup_map("SAMVATSARA_NAMES", SAMVATSARA_ALIASES)
_MASA_MAP = _build_lookup_map("CHANDRA_MASA_NAMES", MASA_ALIASES)
_VARA_MAP = _build_lookup_map("VARA_NAMES", VARA_ALIASES)
_NAKSHATRA_MAP = _build_lookup_map("NAKSHATRA_NAMES", NAKSHATRA_ALIASES)
_TITHI_MAP = _build_lookup_map("TITHI_NAMES")
_TITHI_INDEX_TO_NAME: Dict[int, str] = {
  idx: val for idx, val in enumerate(NAMES["TITHI_NAMES"]["sa"]["devanagari"]) if idx > 0
}
_MASA_INDEX_TO_NAME: Dict[int, str] = {
  idx: val for idx, val in enumerate(NAMES["CHANDRA_MASA_NAMES"]["sa"]["devanagari"]) if idx > 0
}


def resolve_samvatsara(query: str) -> str:
  key = normalize_key(query)
  if key in _SAMVATSARA_MAP:
    return _SAMVATSARA_MAP[key]
  raise ValueError(f"Unknown samvatsara {query!r}. Use Devanagari, IAST, or OPTITRANS (e.g. 'plava', 'प्लवः').")


SAMVATSARA_SYSTEMS: Tuple[str, ...] = ("southern", "northern")

# Bārhaspatya (northern) table columns written by to_table_dict / backfill_barhaspatya.
BARHASPATYA_COLUMNS: Tuple[str, ...] = (
  "barhaspatya_samvatsara",
  "barhaspatya_samvatsara_surya",
  "barhaspatya_samvatsara_surya_bija",
  "barhaspatya_samvatsara_arya",
  "barhaspatya_samvatsara_brihatsamhita",
)
BARHASPATYA_KSHAYA_COLUMN = "barhaspatya_kshaya_expunged"


def _samvatsara_names() -> List[str]:
  return [v for v in NAMES["SAMVATSARA_NAMES"]["sa"]["devanagari"] if v != "अस्पष्टम्"]


def samvatsara_index(dev: str) -> int:
  """1-based Prabhavādi index of a Devanagari saṃvatsara name (0 if unknown)."""
  try:
    return _samvatsara_names().index(dev) + 1
  except ValueError:
    return 0


def northern_candidate_gregorian_years(northern_dev: str, start_year: int, end_year: int,
                                       include_kshaya: bool = False) -> set:
  """Gregorian file years whose rows can carry a northern saṃvatsara label.

  A row in Gregorian year Y belongs to solar year S in {Y - 79, Y - 78}; its
  northern label (per any siddhanta) is samvatsara_index(S). With
  include_kshaya, also includes solar years where the name is expunged (rows
  carry it in barhaspatya_kshaya_expunged). Exact: uses the same siddhantic
  rules that generated the table columns.
  """
  from jyotisha.panchaanga.temporal import barhaspatya as bara
  n_idx = samvatsara_index(northern_dev)
  if n_idx <= 0:
    return set()
  siddhantas = ("auto",) + tuple(bara.SIDDHANTAS)
  out = set()
  for y in range(start_year, end_year + 1):
    for s in (y - 79, y - 78):
      if any(bara.samvatsara_index(s, siddhanta=sid) == n_idx for sid in siddhantas):
        out.add(y)
        break
      if include_kshaya and bara.kshaya_in_solar_year(s) == n_idx:
        out.add(y)
        break
  return out


def resolve_samvatsara_system(system: Optional[str]) -> str:
  s = (system or "southern").strip().lower()
  if s in SAMVATSARA_SYSTEMS:
    return s
  raise ValueError(f"Unknown saṃvatsara system {system!r}. Use one of: {', '.join(SAMVATSARA_SYSTEMS)}.")


def resolve_masa(query: str) -> Tuple[str, Optional[bool]]:
  """Return ``(canonical_masa_devanagari, is_adhika_or_None)``."""
  raw = query.strip()
  is_adhika: Optional[bool] = None
  if "अधिक" in raw or re.search(r"\badhika\b", raw, flags=re.IGNORECASE):
    is_adhika = True
    raw = re.sub(r"(\(अधिकः\)|अधिकः?|adhika)", "", raw, flags=re.IGNORECASE).strip(" -_")
  num_match = re.fullmatch(r"(\d{1,2})(\.5)?", raw)
  if num_match:
    idx = int(num_match.group(1))
    if idx not in _MASA_INDEX_TO_NAME:
      raise ValueError(f"Lunar month number out of range (1..12): {query!r}")
    if num_match.group(2):
      is_adhika = True
    return _MASA_INDEX_TO_NAME[idx], is_adhika
  key = normalize_key(raw)
  if key in _MASA_MAP:
    return _MASA_MAP[key], is_adhika
  raise ValueError(f"Unknown lunar month {query!r}.")


def resolve_vaara(query: str) -> str:
  key = normalize_key(query)
  if key in _VARA_MAP:
    return _VARA_MAP[key]
  raise ValueError(f"Unknown vaara {query!r} (e.g. 'shani', 'saturday', 'शनिः').")


def resolve_nakshatra(query: str) -> str:
  key = normalize_key(query)
  if key in _NAKSHATRA_MAP:
    return _NAKSHATRA_MAP[key]
  raise ValueError(f"Unknown nakshatra {query!r}.")


def resolve_tithi(query: str) -> Tuple[int, str]:
  """Return ``(tithi_index_1_to_30, canonical_tithi_devanagari)``."""
  raw = query.strip()
  # Direct integer 1..30
  if re.fullmatch(r"\d{1,2}", raw):
    idx = int(raw)
    if idx in _TITHI_INDEX_TO_NAME:
      return idx, _TITHI_INDEX_TO_NAME[idx]
    raise ValueError(f"Tithi number out of range (1..30): {query!r}")

  # Shorthand like S3, K11, shukla-3, krishna-dvadashi, bahula-5, suddha-10
  paksha_match = re.fullmatch(
    r"(s|shukla|sukla|suddha|shuddha|शुक्ल|k|krishna|krsna|bahula|vadya|कृष्ण)[-_\s]*([a-zA-Z0-9\u0900-\u097f]+)",
    raw,
    flags=re.IGNORECASE,
  )
  if paksha_match:
    paksha_tok = paksha_match.group(1).lower()
    is_krishna = paksha_tok.startswith(("k", "b", "v")) or paksha_tok == "कृष्ण"
    tithi_tok = normalize_key(paksha_match.group(2))
    ord_idx = None
    for alias, num in TITHI_ORDINAL_TO_INDEX.items():
      if normalize_key(alias) == tithi_tok:
        ord_idx = num
        break
    if ord_idx is not None:
      if ord_idx == 30:
        return 30, _TITHI_INDEX_TO_NAME[30]
      if ord_idx == 15:
        return (30, _TITHI_INDEX_TO_NAME[30]) if is_krishna else (15, _TITHI_INDEX_TO_NAME[15])
      final_idx = ord_idx + (15 if is_krishna else 0)
      return final_idx, _TITHI_INDEX_TO_NAME[final_idx]

  key = normalize_key(raw)
  if key in _TITHI_MAP:
    dev = _TITHI_MAP[key]
    idx = NAMES["TITHI_NAMES"]["sa"]["devanagari"].index(dev)
    return idx, dev
  for alias, num in (("purnima", 15), ("paurnamasi", 15), ("pournami", 15), ("poornima", 15), ("amavasya", 30), ("amavasi", 30)):
    if normalize_key(alias) == key:
      return num, _TITHI_INDEX_TO_NAME[num]
  raise ValueError(
    f"Unknown tithi {query!r}. Examples: 'shukla-3', 'S3', 'K11', 'purnima', 'amavasya', 'शुक्ल-तृतीया'."
  )


def parse_year_range(spec: Optional[str]) -> Tuple[Optional[int], Optional[int]]:
  """Parse specs like '1600s', '1660s', '1600-1699', '1600..1699', '1667' -> (start, end)."""
  if not spec:
    return None, None
  s = spec.strip().lower()
  m = re.fullmatch(r"(\d{3,4})s", s)
  if m:
    base = int(m.group(1))
    if base % 100 == 0:
      return base, base + 99
    if base % 10 == 0:
      return base, base + 9
    return base, base
  m = re.fullmatch(r"(\d{3,4})\s*(?:-|\.\.|:)\s*(\d{3,4})", s)
  if m:
    lo, hi = int(m.group(1)), int(m.group(2))
    return (lo, hi) if lo <= hi else (hi, lo)
  m = re.fullmatch(r"\d{3,4}", s)
  if m:
    y = int(s)
    return y, y
  raise ValueError(f"Cannot parse year range {spec!r}. Use e.g. '1600s', '1660s', '1600-1699', or '1667'.")


def parse_civil_date(date_str: str, mdy: bool = False) -> Tuple[int, int, int]:
  """Parse 'YYYY-MM-DD', 'D-M-YYYY', 'D/M/YYYY' (or M-D-YYYY when mdy=True) -> (year, month, day)."""
  s = date_str.strip()
  m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
  if m:
    return int(m.group(1)), int(m.group(2)), int(m.group(3))
  m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{3,4})", s)
  if m:
    a, b, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    month, day = (a, b) if mdy else (b, a)
    if not (1 <= month <= 12 and 1 <= day <= 31):
      raise ValueError(f"Invalid month/day in {date_str!r} (mdy={mdy}).")
    return year, month, day
  raise ValueError(f"Cannot parse date {date_str!r}. Expected YYYY-MM-DD or D-M-YYYY.")


def resolve_systems(system_spec: str, available_systems: Sequence[str]) -> List[str]:
  s = system_spec.strip().lower()
  if s == "all":
    return sorted(set(available_systems))
  if s == "both":
    return [SYSTEM_ALIASES["amaanta"], SYSTEM_ALIASES["purnimanta"]]
  if s in SYSTEM_ALIASES:
    return [SYSTEM_ALIASES[s]]
  # Exact system directory name or unique case-insensitive substring
  for avail in available_systems:
    if avail.lower() == s:
      return [avail]
  matches = [avail for avail in available_systems if s in avail.lower()]
  if matches:
    return sorted(set(matches))
  raise ValueError(
    f"Unknown computation system {system_spec!r}. Use one of: amaanta, purnimanta, both, full_moon, kaundinyayana, all."
  )


@dataclass(frozen=True)
class CalendarFile:
  city: str
  system: str
  year: int
  path: str


def discover_calendar_files(output_dir: str = DEFAULT_OUTPUT_DIR) -> List[CalendarFile]:
  """Discover all pre-generated annual ``<YYYY>.tsv`` summary tables under ``output_dir``."""
  if not os.path.isdir(output_dir):
    return []
  files: List[CalendarFile] = []
  pattern = os.path.join(output_dir, "*", "*", "gregorian", "*", "*", "*.tsv")
  for path in sorted(glob.glob(pattern)):
    rel = os.path.relpath(path, output_dir).split(os.sep)
    if len(rel) < 6:
      continue
    stem = os.path.splitext(rel[-1])[0]
    if not stem.isdigit():
      continue
    files.append(CalendarFile(city=rel[0], system=rel[1], year=int(stem), path=path))
  return files


def get_inventory(output_dir: str = DEFAULT_OUTPUT_DIR) -> List[Dict[str, object]]:
  """Return per-(city, system) year coverage summary."""
  grouped: Dict[Tuple[str, str], List[int]] = {}
  for cf in discover_calendar_files(output_dir):
    grouped.setdefault((cf.city, cf.system), []).append(cf.year)
  summary = []
  for (city, system), years in sorted(grouped.items()):
    years_sorted = sorted(set(years))
    missing = sorted(set(range(years_sorted[0], years_sorted[-1] + 1)) - set(years_sorted))
    summary.append({
      "city": city,
      "system": system,
      "start_year": years_sorted[0],
      "end_year": years_sorted[-1],
      "count": len(years_sorted),
      "missing_years": missing,
    })
  return summary


def select_calendar_files(
  output_dir: str = DEFAULT_OUTPUT_DIR,
  system: str = "amaanta",
  city: Optional[str] = None,
  start_year: Optional[int] = None,
  end_year: Optional[int] = None,
  all_cities: bool = False,
) -> List[CalendarFile]:
  """Select matching annual TSV files, deduplicating overlapping cities by priority unless ``all_cities``."""
  all_files = discover_calendar_files(output_dir)
  if not all_files:
    return []
  available_systems = sorted({cf.system for cf in all_files})
  target_systems = set(resolve_systems(system, available_systems))

  city_filter = city.strip().lower() if city else None
  filtered = []
  for cf in all_files:
    if cf.system not in target_systems:
      continue
    if start_year is not None and cf.year < start_year:
      continue
    if end_year is not None and cf.year > end_year:
      continue
    if city_filter and city_filter not in cf.city.lower():
      continue
    filtered.append(cf)

  if all_cities or city_filter:
    return sorted(filtered, key=lambda c: (c.system, c.city, c.year))

  # Deduplicate overlapping cities for the same (system, year) using DEFAULT_CITY_PRIORITY.
  priority_rank = {name: idx for idx, name in enumerate(DEFAULT_CITY_PRIORITY)}
  best: Dict[Tuple[str, int], CalendarFile] = {}
  for cf in filtered:
    key = (cf.system, cf.year)
    if key not in best:
      best[key] = cf
    else:
      cur_rank = priority_rank.get(best[key].city, 999)
      new_rank = priority_rank.get(cf.city, 999)
      if new_rank < cur_rank:
        best[key] = cf
  return sorted(best.values(), key=lambda c: (c.system, c.year))


def _coerce_value(raw):
  if isinstance(raw, str) and re.fullmatch(r"-?\d+", raw):
    return int(raw)
  return raw


def _load_rows_if_prefilter_matches(path: str, must_contain: Sequence[str] = ()) -> List[dict]:
  """Load TSV summary rows, skipping the file fast when a prefilter token is absent.

  Prefilter tokens are bare substrings (TSV has no quoting); exact matching
  always happens per-row afterwards, so looser tokens only cost parse time.
  """
  with open(path, encoding="utf-8") as fp:
    raw = fp.read()
  for token in must_contain:
    if token not in raw:
      return []
  reader = csv.DictReader(raw.splitlines(), delimiter="\t")
  return [
    {k: _coerce_value(v) for k, v in row.items()}
    for row in reader
    if row.get("gregorian")
  ]


def find_samvatsara_spans(
  samvatsara: str,
  years: Optional[str] = None,
  system: str = "amaanta",
  city: Optional[str] = None,
  all_cities: bool = False,
  output_dir: str = DEFAULT_OUTPUT_DIR,
  samvatsara_system: str = "southern",
) -> Tuple[List[Dict[str, object]], List[Dict[str, object]]]:
  """Find contiguous Gregorian/Julian spans where the query saṃvatsara occurs.

  Southern (default): matches ``lunar_samvatsara`` exactly. Northern:
  matches the query exactly against the pre-generated Bārhaspatya label
  columns; rows whose solar year expunged the name (never labelled) are
  returned separately as kṣaya spans via ``barhaspatya_kshaya_expunged``.

  Returns ``(spans, kshaya_spans)``. Northern label spans carry
  ``samvatsara_system="northern"``, ``southern`` (table lunisolar name),
  ``barhaspatya`` (all 5 label columns), and ``kshaya_in_span`` (expunged
  names inside the span); kṣaya spans carry ``kshaya_of``.
  """
  sam_sys = resolve_samvatsara_system(samvatsara_system)
  canonical = resolve_samvatsara(samvatsara)
  start_year, end_year = parse_year_range(years)
  # Extend end_year by +1 so a saṃvatsara starting in the final year of the range shows its full end date.
  query_end = end_year + 1 if end_year is not None else None
  files = select_calendar_files(
    output_dir=output_dir,
    system=system,
    city=city,
    start_year=start_year,
    end_year=query_end,
    all_cities=all_cities,
  )

  # Collect matched rows grouped by (system, city_group). Northern queries
  # match the exact Bārhaspatya table columns; kṣaya-expunged names (which
  # never label a year) are collected separately for the expunction report.
  rows_by_series: Dict[Tuple[str, str], List[Tuple[str, dict]]] = {}
  kshaya_by_series: Dict[Tuple[str, str], List[Tuple[str, dict]]] = {}
  if sam_sys == "northern":
    file_years = sorted({cf.year for cf in files})
    if file_years:
      cand = northern_candidate_gregorian_years(canonical, file_years[0] - 1, file_years[-1] + 1,
                                                include_kshaya=True)
      files = [cf for cf in files if cf.year in cand]
  prefilter_tokens = (canonical,)
  for cf in files:
    series_key = (cf.system, cf.city if (all_cities or city) else "*")
    for row in _load_rows_if_prefilter_matches(cf.path, must_contain=prefilter_tokens):
      if sam_sys == "northern":
        if any(row.get(col) == canonical for col in BARHASPATYA_COLUMNS):
          rows_by_series.setdefault(series_key, []).append((cf.city, row))
        elif row.get(BARHASPATYA_KSHAYA_COLUMN) == canonical:
          kshaya_by_series.setdefault(series_key, []).append((cf.city, row))
        continue
      if row.get("lunar_samvatsara") != canonical:
        continue
      rows_by_series.setdefault(series_key, []).append((cf.city, row))

  def _runs(city_rows):
    city_rows = sorted(city_rows, key=lambda item: item[1]["gregorian"])
    runs = []
    run = []
    prev_year = None
    for item in city_rows:
      yr = int(item[1]["gregorian"][:4])
      if prev_year is not None and yr - prev_year > 2:
        runs.append(run)
        run = []
      run.append(item)
      prev_year = yr
    if run:
      runs.append(run)
    return runs

  def _span_dict(grp, sys_name):
    _first_city, first = grp[0]
    _last_city, last = grp[-1]
    first_yr = int(first["gregorian"][:4])
    last_yr = int(last["gregorian"][:4])
    if start_year is not None and last_yr < start_year:
      return None
    if end_year is not None and first_yr > end_year:
      return None
    cities_used = list(dict.fromkeys(c for c, _ in grp))
    return {
      "samvatsara": canonical,
      "system": sys_name,
      "cities": cities_used,
      "gregorian_start": first["gregorian"],
      "gregorian_end": last["gregorian"],
      "julian_start": first.get("julian"),
      "julian_end": last.get("julian"),
      "shaka": first.get("lunar_year (shaka)"),
      "vikrama": first.get("lunar_year (vikrama)"),
      "kali": first.get("lunar_year (kali)"),
      "days": len(grp),
    }

  spans: List[Dict[str, object]] = []
  for (sys_name, _), city_rows in sorted(rows_by_series.items()):
    # Split into contiguous runs (consecutive runs of the same saṃvatsara are 60 years apart).
    for grp in _runs(city_rows):
      span = _span_dict(grp, sys_name)
      if span is None:
        continue
      if sam_sys == "northern":
        span["samvatsara_system"] = "northern"
        span["southern"] = grp[0][1].get("lunar_samvatsara")
        span["barhaspatya"] = {col: grp[0][1].get(col) for col in BARHASPATYA_COLUMNS}
        kshaya_vals = sorted({r.get(BARHASPATYA_KSHAYA_COLUMN) for _, r in grp} - {"", None})
        span["kshaya_in_span"] = kshaya_vals
      spans.append(span)

  kshaya_spans: List[Dict[str, object]] = []
  for (sys_name, _), city_rows in sorted(kshaya_by_series.items()):
    for grp in _runs(city_rows):
      span = _span_dict(grp, sys_name)
      if span is None:
        continue
      span["kshaya_of"] = canonical
      span["southern"] = grp[0][1].get("lunar_samvatsara")
      kshaya_spans.append(span)
  return spans, kshaya_spans


def search_days(
  years: Optional[str] = None,
  system: str = "both",
  city: Optional[str] = None,
  all_cities: bool = False,
  samvatsara: Optional[str] = None,
  masa: Optional[str] = None,
  adhika: Optional[bool] = None,
  tithi: Optional[str] = None,
  sunrise_tithi_only: bool = False,
  vaara: Optional[str] = None,
  nakshatra: Optional[str] = None,
  shaka: Optional[int] = None,
  vikrama: Optional[int] = None,
  kali: Optional[int] = None,
  mauludi: Optional[int] = None,
  islamic: Optional[str] = None,
  festival: Optional[str] = None,
  output_dir: str = DEFAULT_OUTPUT_DIR,
  samvatsara_system: str = "southern",
) -> List[Dict[str, object]]:
  """Search pre-generated calendar rows by any combination of jyotisha attributes.

  With ``samvatsara_system="northern"`` the query name is matched exactly
  against the pre-generated Bārhaspatya table columns.
  """
  sam_sys = resolve_samvatsara_system(samvatsara_system)
  start_year, end_year = parse_year_range(years)
  sam_dev = resolve_samvatsara(samvatsara) if samvatsara else None
  masa_dev, masa_adhika = resolve_masa(masa) if masa else (None, None)
  if adhika is None:
    adhika = masa_adhika
  tithi_idx, tithi_dev = resolve_tithi(tithi) if tithi else (None, None)
  vaara_dev = resolve_vaara(vaara) if vaara else None
  nak_dev = resolve_nakshatra(nakshatra) if nakshatra else None

  must_contain: List[str] = []
  if sam_dev:
    # Northern names occur verbatim in the Bārhaspatya (and kṣaya) columns.
    must_contain.append(sam_dev)
  if masa_dev:
    must_contain.append(masa_dev)
  if vaara_dev:
    must_contain.append(vaara_dev)
  if tithi_dev and not sunrise_tithi_only:
    must_contain.append(tithi_dev)
  if nak_dev:
    must_contain.append(nak_dev)
  if islamic:
    must_contain.append(islamic)

  files = select_calendar_files(
    output_dir=output_dir,
    system=system,
    city=city,
    start_year=start_year,
    end_year=end_year,
    all_cities=all_cities,
  )

  # Northern queries use exact Bārhaspatya-table pruning instead of scanning
  # (kṣaya-expunged years included — search_days surfaces them as kshaya hits).
  if sam_dev and sam_sys == "northern" and start_year is not None and end_year is not None:
    cand = northern_candidate_gregorian_years(sam_dev, start_year - 1, end_year + 1,
                                              include_kshaya=True)
    files = [cf for cf in files if cf.year in cand]

  hits: List[Dict[str, object]] = []
  for cf in files:
    for row in _load_rows_if_prefilter_matches(cf.path, must_contain=must_contain):
      if sam_dev:
        if sam_sys == "northern":
          if any(row.get(col) == sam_dev for col in BARHASPATYA_COLUMNS):
            row = dict(row, match_kind="label")
          elif row.get(BARHASPATYA_KSHAYA_COLUMN) == sam_dev:
            row = dict(row, match_kind="kshaya")
          else:
            continue
        elif row.get("lunar_samvatsara") != sam_dev:
          continue
      if masa_dev:
        row_masa = row.get("lunar_month", "")
        if not row_masa.startswith(masa_dev):
          continue
        row_is_adhika = "अधिक" in row_masa
        if adhika is True and not row_is_adhika:
          continue
        if adhika is False and row_is_adhika:
          continue
      elif adhika is True and "अधिक" not in row.get("lunar_month", ""):
        continue
      elif adhika is False and "अधिक" in row.get("lunar_month", ""):
        continue
      if vaara_dev and row.get("vaara") != vaara_dev:
        continue
      if tithi_idx is not None:
        if sunrise_tithi_only:
          lunar_parts = row.get("lunar", "").split("-")
          if len(lunar_parts) != 2 or int(lunar_parts[1]) != tithi_idx:
            continue
        else:
          if tithi_dev not in row.get("tithis", ""):
            continue
      if nak_dev and nak_dev not in row.get("lunar_nakshatras", ""):
        continue
      if shaka is not None and row.get("lunar_year (shaka)") != shaka:
        continue
      if vikrama is not None and row.get("lunar_year (vikrama)") != vikrama:
        continue
      if kali is not None and row.get("lunar_year (kali)") != kali:
        continue
      if mauludi is not None and row.get("lunar_year (maudUdI)") != mauludi:
        continue
      if islamic and not row.get("islamic", "").startswith(islamic):
        continue
      if festival and festival.lower() not in row.get("festivals", "").lower():
        continue
      hits.append({"city": cf.city, "system": cf.system, **row})
  return hits


def _compute_single_day_row(year: int, month: int, day: int, city_name: str, system_name: str) -> Dict[str, object]:
  """On-the-fly DailyPanchaanga fallback when no pre-generated TSV exists."""
  import logging

  logging.disable(logging.CRITICAL)
  from jyotisha.panchaanga.spatio_temporal import City, daily
  from jyotisha.panchaanga.temporal import ComputationSystem, era
  from jyotisha.panchaanga.temporal.festival.rules import RulesRepo
  from jyotisha.panchaanga.temporal.time import Date
  from jyotisha.panchaanga.temporal.zodiac import AngaType

  cs_map = {
    SYSTEM_ALIASES["amaanta"]: ComputationSystem.MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_180,
    SYSTEM_ALIASES["purnimanta"]: ComputationSystem.MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_PURNIMANTA__CHITRA_180,
    SYSTEM_ALIASES["full_moon"]: ComputationSystem.MULTI_FULL_MOON_SIDEREAL_MONTH_ADHIKA__CHITRA_180,
    SYSTEM_ALIASES["kaundinyayana"]: ComputationSystem.SOLSTICE_POST_DARK_10_ADHIKA__CHITRA_180,
  }
  cs = cs_map.get(system_name, ComputationSystem.DEFAULT)
  city = City.get_city_from_db(city_name)
  dp = daily.DailyPanchaanga(city=city, date=Date(year, month, day), computation_system=cs)
  row: Dict[str, object] = {
    "city": city.name,
    "system": str(cs),
    "computed": True,
    "gregorian": dp.date.get_date_str(),
    "islamic": dp.date.to_islamic_date().get_date_str(),
    "islamic_month": dp.get_month_str(month_type=RulesRepo.ISLAMIC_MONTH_DIR, script=sanscript.DEVANAGARI),
    "Indian_civil": dp.date.to_indian_civil_date().get_date_str(),
    "lunar": dp.get_date(month_type=RulesRepo.LUNAR_MONTH_DIR).get_date_str(),
    "lunar_month": dp.get_month_str(month_type=RulesRepo.LUNAR_MONTH_DIR, script=sanscript.DEVANAGARI),
    "lunar_samvatsara": dp.get_samvatsara(month_type=RulesRepo.LUNAR_MONTH_DIR).get_name(script=sanscript.DEVANAGARI),
    "lunar_year (shaka)": dp.get_year_number(month_type=RulesRepo.LUNAR_MONTH_DIR, era_id=era.ERA_SHAKA),
    "lunar_year (vikrama)": dp.get_year_number(month_type=RulesRepo.LUNAR_MONTH_DIR, era_id=era.ERA_VIKRAMA),
    "lunar_year (kali)": dp.get_year_number(month_type=RulesRepo.LUNAR_MONTH_DIR, era_id=era.ERA_KALI),
    "tropical": dp.get_date(month_type=RulesRepo.TROPICAL_MONTH_DIR).get_date_str(),
    "tropical_month": dp.get_month_str(month_type=RulesRepo.TROPICAL_MONTH_DIR, script=sanscript.DEVANAGARI),
    "sidereal_solar": dp.get_date(month_type=RulesRepo.SIDEREAL_SOLAR_MONTH_DIR).get_date_str(),
    "sidereal_solar_month": dp.get_month_str(month_type=RulesRepo.SIDEREAL_SOLAR_MONTH_DIR, script=sanscript.DEVANAGARI),
    "tithis": dp.sunrise_day_angas.get_anga_data_md(
      anga_type=AngaType.TITHI, script=sanscript.DEVANAGARI, reference_jd=dp.julian_day_start
    ),
    "vaara": NAMES["VARA_NAMES"]["sa"][sanscript.DEVANAGARI][dp.date.get_weekday()],
    "lunar_nakshatras": dp.sunrise_day_angas.get_anga_data_md(
      anga_type=AngaType.NAKSHATRA, script=sanscript.DEVANAGARI, reference_jd=dp.julian_day_start
    ),
    "festivals": "",
  }
  if year <= 1800:
    row["julian"] = dp.date.to_juluan_date().get_date_str()
  return row


def lookup_date(
  date_str: str,
  calendar: str = "auto",
  mdy: bool = False,
  system: str = "both",
  city: Optional[str] = None,
  all_cities: bool = False,
  compute: bool = False,
  compute_city: str = "Ujjain",
  output_dir: str = DEFAULT_OUTPUT_DIR,
) -> List[Dict[str, object]]:
  """Look up full calendar details for a civil date (Gregorian, Julian, or both for year <= 1800)."""
  year, month, day = parse_civil_date(date_str, mdy=mdy)
  iso = f"{year:04d}-{month:02d}-{day:02d}"
  cal = calendar.strip().lower()
  if cal == "auto":
    cal = "both" if year <= 1800 else "gregorian"
  if cal not in ("gregorian", "julian", "both"):
    raise ValueError(f"calendar must be gregorian, julian, both, or auto; got {calendar!r}")

  # Julian dates late in Dec can land in Gregorian year+1 (e.g. Jul 1667-12-25 = Greg 1668-01-04).
  files = select_calendar_files(
    output_dir=output_dir,
    system=system,
    city=city,
    start_year=year - 1 if cal in ("julian", "both") else year,
    end_year=year + 1 if cal in ("julian", "both") else year,
    all_cities=all_cities,
  )

  results: List[Dict[str, object]] = []
  for cf in files:
    for row in _load_rows_if_prefilter_matches(cf.path, must_contain=(iso,)):
      matched_as = []
      if cal in ("gregorian", "both") and row.get("gregorian") == iso:
        matched_as.append("gregorian")
      if cal in ("julian", "both") and row.get("julian") == iso:
        matched_as.append("julian")
      if matched_as:
        results.append({"matched_as": "+".join(matched_as), "city": cf.city, "system": cf.system, **row})

  if not results and compute:
    target_systems = resolve_systems(system, list(SYSTEM_ALIASES.values()))
    for sys_name in target_systems:
      row = _compute_single_day_row(year, month, day, city_name=city or compute_city, system_name=sys_name)
      row["matched_as"] = "gregorian"
      results.append(row)

  return results


def _short_system(system: str) -> str:
  for short, full in (
    ("amānta", SYSTEM_ALIASES["amaanta"]),
    ("pūrṇimānta", SYSTEM_ALIASES["purnimanta"]),
    ("full-moon", SYSTEM_ALIASES["full_moon"]),
    ("kauṇḍinyāyana", SYSTEM_ALIASES["kaundinyayana"]),
  ):
    if system == full:
      return short
  return system


def _format_day_detail(row: Dict[str, object]) -> str:
  header_parts = [f"{row.get('city', '?')} ({_short_system(str(row.get('system', '')))})"]
  if row.get("matched_as"):
    header_parts.append(f"matched as {row['matched_as']}")
  if row.get("computed"):
    header_parts.append("computed on the fly; festivals not populated")
  lines = [f"=== {' | '.join(header_parts)} ==="]

  civil = f"Gregorian: {row.get('gregorian')}"
  if row.get("julian"):
    civil += f" | Julian: {row['julian']}"
  civil += f" | Indian civil: {row.get('Indian_civil')}"
  lines.append(f"  {civil}")

  if row.get("islamic"):
    lines.append(
      f"  Islamic (Hijri): {row.get('islamic')} ({row.get('islamic_month', '')})"
    )

  eras = []
  if row.get("lunar_year (shaka)") is not None:
    eras.append(f"Śaka {row['lunar_year (shaka)']}")
  if row.get("lunar_year (vikrama)") is not None:
    eras.append(f"Vikrama {row['lunar_year (vikrama)']}")
  if row.get("lunar_year (kali)") is not None:
    eras.append(f"Kali {row['lunar_year (kali)']}")
  if row.get("lunar_year (maudUdI)") is not None:
    eras.append(f"Maulūdī {row['lunar_year (maudUdI)']}")
  lines.append(
    f"  Lunar: {row.get('lunar_samvatsara')} | {row.get('lunar_month')} ({row.get('lunar')}) | {', '.join(eras)}"
  )
  if row.get("barhaspatya_samvatsara"):
    north = f"  North (Bārhaspatya, auto): {row['barhaspatya_samvatsara']}"
    variants = ", ".join(
      f"{k.split('barhaspatya_samvatsara_')[-1]}:{v}"
      for k, v in sorted(row.items())
      if k.startswith("barhaspatya_samvatsara_") and v and v != row["barhaspatya_samvatsara"]
    )
    if variants:
      north += f" (also: {variants})"
    if row.get("barhaspatya_kshaya_expunged"):
      north += f" [kṣaya: {row['barhaspatya_kshaya_expunged']} expunged]"
    lines.append(north)
  if row.get("lunar_month_tipu"):
    lines.append(f"  Tipu month: {row['lunar_month_tipu']}")

  solar_month = row.get("sidereal_solar_month") or row.get("sidereal_solar")
  solar_day = f" ({row['sidereal_solar']})" if row.get("sidereal_solar_month") else ""
  lines.append(
    f"  Solar: sidereal {solar_month}{solar_day} | tropical {row.get('tropical_month')} ({row.get('tropical')})"
  )
  lines.append(f"  Vāra: {row.get('vaara')}")
  lines.append(f"  Tithis: {row.get('tithis')}")
  lines.append(f"  Nakṣatras: {row.get('lunar_nakshatras')}")
  if row.get("festivals"):
    lines.append(f"  Festivals: {row['festivals']}")
  return "\n".join(lines)


def _format_day_compact(row: Dict[str, object]) -> str:
  jul = f" (Jul {row['julian']})" if row.get("julian") else ""
  shaka = f"Śaka {row['lunar_year (shaka)']}" if row.get("lunar_year (shaka)") is not None else ""
  vik = f"/Vik {row['lunar_year (vikrama)']}" if row.get("lunar_year (vikrama)") is not None else ""
  sam = str(row.get("lunar_samvatsara"))
  north = ""
  if row.get("barhaspatya_samvatsara"):
    north = f" | North(auto) {row['barhaspatya_samvatsara']}"
    if row.get("barhaspatya_kshaya_expunged"):
      north += f" (kṣaya: {row['barhaspatya_kshaya_expunged']} expunged)"
  kshaya_tag = " [kṣaya-match]" if row.get("match_kind") == "kshaya" else ""
  return (
    f"{row.get('gregorian')}{jul} [{row.get('city')}/{_short_system(str(row.get('system', '')))}] "
    f"{sam}{north}{kshaya_tag} {shaka}{vik} | {row.get('lunar_month')} ({row.get('lunar')}) | "
    f"{row.get('vaara')} | {row.get('tithis')} | {row.get('lunar_nakshatras')}"
  )


def build_parser() -> argparse.ArgumentParser:
  parser = argparse.ArgumentParser(
    prog="python -m jyotisha.panchaanga.writer.generation_project.lookup",
    description="Query pre-generated current and historical jyotisha calendar TSVs.",
  )
  parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR, help="Calendar output root directory.")
  parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
  sub = parser.add_subparsers(dest="command", required=True)

  sub.add_parser("inventory", help="List available pre-generated cities, systems, and year ranges.")

  p_sam = sub.add_parser("samvatsara", help="Find Gregorian/Julian year spans for a saṃvatsara.")
  p_sam.add_argument("name", help="Saṃvatsara name in Devanagari, IAST, or OPTITRANS (e.g. plava, प्लवः).")
  p_sam.add_argument("--years", help="Year or range, e.g. 1600s, 1660s, 1600-1699, 1661.")
  p_sam.add_argument("--system", default="amaanta", help="amaanta (default), purnimanta, both, full_moon, kaundinyayana, all.")
  p_sam.add_argument("--city", help="Filter to a specific city (substring match).")
  p_sam.add_argument("--all-cities", action="store_true", help="Do not deduplicate overlapping cities.")
  p_sam.add_argument("--samvatsara-system", default="southern", choices=["southern", "northern"],
                     help="southern (default): tables' lunisolar names; northern: exact Bārhaspatya table columns.")

  p_date = sub.add_parser("date", help="Get full calendar details for a civil date.")
  p_date.add_argument("date", help="Date as YYYY-MM-DD or D-M-YYYY (e.g. 2-9-1667 or 1667-09-02).")
  p_date.add_argument("--calendar", default="auto", choices=["auto", "gregorian", "julian", "both"],
                      help="Treat input as gregorian, julian, both, or auto (both for year <= 1800).")
  p_date.add_argument("--mdy", action="store_true", help="Interpret D-M-YYYY as M-D-YYYY instead.")
  p_date.add_argument("--system", default="both", help="both (default), amaanta, purnimanta, full_moon, kaundinyayana, all.")
  p_date.add_argument("--city", help="Filter to a specific city.")
  p_date.add_argument("--all-cities", action="store_true", help="Show all cities covering that year.")
  p_date.add_argument("--compute", action="store_true", help="Fall back to on-the-fly DailyPanchaanga if not pre-generated.")
  p_date.add_argument("--compute-city", default="Ujjain", help="City for --compute fallback (default: Ujjain).")

  p_search = sub.add_parser("search", help="Narrow down dates matching partial jyotisha clues.")
  p_search.add_argument("--years", help="Year or range, e.g. 1600s, 1660-1670, 1667.")
  p_search.add_argument("--system", default="both", help="both (default), amaanta, purnimanta, full_moon, kaundinyayana, all.")
  p_search.add_argument("--city", help="Filter to a specific city.")
  p_search.add_argument("--all-cities", action="store_true", help="Do not deduplicate overlapping cities.")
  p_search.add_argument("--samvatsara", help="Exact saṃvatsara (Devanagari/IAST/OPTITRANS).")
  p_search.add_argument("--samvatsara-system", default="southern", choices=["southern", "northern"],
                        help="Saṃvatsara reckoning: southern lunisolar (default, matches lunar column) or northern Bārhaspatya (exact table columns).")
  p_search.add_argument("--masa", "--month", dest="masa", help="Lunar month name or number (1..12, 2.5).")
  adhika_grp = p_search.add_mutually_exclusive_group()
  adhika_grp.add_argument("--adhika", dest="adhika", action="store_true", default=None, help="Match only adhika months.")
  adhika_grp.add_argument("--nija", dest="adhika", action="store_false", help="Exclude adhika months.")
  p_search.add_argument("--tithi", help="Tithi (e.g. shukla-3, S3, K11, purnima, amavasya, शुक्ल-तृतीया).")
  p_search.add_argument("--sunrise-tithi", action="store_true", help="Match only the sunrise tithi (lunar column).")
  p_search.add_argument("--vaara", help="Weekday (e.g. shani, saturday, शनिः).")
  p_search.add_argument("--nakshatra", help="Nakṣatra (e.g. rohini, bharani, हस्तः).")
  p_search.add_argument("--shaka", type=int, help="Śaka lunar year.")
  p_search.add_argument("--vikrama", type=int, help="Vikrama lunar year.")
  p_search.add_argument("--kali", type=int, help="Kali lunar year.")
  p_search.add_argument("--mauludi", type=int, help="Tipu Maulūdī lunar year.")
  p_search.add_argument("--islamic", help="Hijri date prefix (e.g. 1078-03).")
  p_search.add_argument("--festival", help="Festival title substring.")
  p_search.add_argument("--limit", type=int, default=50, help="Max rows to print in text mode (default: 50).")

  return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
  parser = build_parser()
  args = parser.parse_args(argv)

  if args.command == "inventory":
    inv = get_inventory(output_dir=args.output_dir)
    if args.as_json:
      print(json.dumps(inv, ensure_ascii=False, indent=2))
    else:
      for item in inv:
        miss = f" (missing: {item['missing_years']})" if item["missing_years"] else ""
        print(
          f"{item['city']:28} | {_short_system(str(item['system'])):14} | "
          f"{item['start_year']}..{item['end_year']} ({item['count']} yrs){miss}"
        )
    return 0

  if args.command == "samvatsara":
    spans, kshaya_spans = find_samvatsara_spans(
      samvatsara=args.name,
      years=args.years,
      system=args.system,
      city=args.city,
      all_cities=args.all_cities,
      output_dir=args.output_dir,
      samvatsara_system=args.samvatsara_system,
    )
    if args.as_json:
      print(json.dumps({"spans": spans, "kshaya_spans": kshaya_spans}, ensure_ascii=False, indent=2))
      return 0
    if not spans and not kshaya_spans:
      print("No matching saṃvatsara spans found.")
      return 0
    for sp in spans:
      jul = f" | Jul {sp['julian_start']}..{sp['julian_end']}" if sp["julian_start"] else ""
      eras = [f"Śaka {sp['shaka']}" if sp["shaka"] is not None else ""]
      if sp["vikrama"] is not None:
        eras.append(f"Vikrama {sp['vikrama']}")
      if sp["kali"] is not None:
        eras.append(f"Kali {sp['kali']}")
      era_str = ", ".join(e for e in eras if e)
      cities_str = "+".join(sp["cities"])
      extra = ""
      if sp.get("samvatsara_system") == "northern":
        bara = sp.get("barhaspatya", {})
        auto_val = bara.get("barhaspatya_samvatsara")
        variants = ", ".join(f"{k.split('barhaspatya_samvatsara_')[-1]}:{v}" for k, v in sorted(bara.items()) if k != "barhaspatya_samvatsara" and v and v != auto_val)
        extra = f" [northern; table auto={auto_val}" + (f"; southern={sp.get('southern')}" if sp.get("southern") else "") + (f"; also: {variants}" if variants else "") + "]"
        if sp.get("kshaya_in_span"):
          extra += f" [kṣaya in span: {', '.join(sp['kshaya_in_span'])} expunged]"
      print(
        f"{sp['samvatsara']}{extra} [{cities_str} / {_short_system(str(sp['system']))}]: "
        f"Greg {sp['gregorian_start']}..{sp['gregorian_end']}{jul} "
        f"({sp['days']} days; {era_str})"
      )
    for sp in kshaya_spans:
      jul = f" | Jul {sp['julian_start']}..{sp['julian_end']}" if sp["julian_start"] else ""
      cities_str = "+".join(sp["cities"])
      print(
        f"# kṣaya: {sp['kshaya_of']} expunged in this span [{cities_str} / {_short_system(str(sp['system']))}]: "
        f"Greg {sp['gregorian_start']}..{sp['gregorian_end']}{jul} "
        f"({sp['days']} days; southern label then: {sp.get('southern')})"
      )
    return 0

  if args.command == "date":
    rows = lookup_date(
      date_str=args.date,
      calendar=args.calendar,
      mdy=args.mdy,
      system=args.system,
      city=args.city,
      all_cities=args.all_cities,
      compute=args.compute,
      compute_city=args.compute_city,
      output_dir=args.output_dir,
    )
    if args.as_json:
      print(json.dumps(rows, ensure_ascii=False, indent=2))
    elif not rows:
      print("No matching pre-generated rows found. Try --compute for on-the-fly computation.")
    else:
      print("\n\n".join(_format_day_detail(r) for r in rows))
    return 0

  if args.command == "search":
    rows = search_days(
      years=args.years,
      system=args.system,
      city=args.city,
      all_cities=args.all_cities,
      samvatsara=args.samvatsara,
      masa=args.masa,
      adhika=args.adhika,
      tithi=args.tithi,
      sunrise_tithi_only=args.sunrise_tithi,
      vaara=args.vaara,
      nakshatra=args.nakshatra,
      shaka=args.shaka,
      vikrama=args.vikrama,
      kali=args.kali,
      mauludi=args.mauludi,
      islamic=args.islamic,
      festival=args.festival,
      output_dir=args.output_dir,
      samvatsara_system=args.samvatsara_system,
    )
    if args.as_json:
      print(json.dumps(rows, ensure_ascii=False, indent=2))
    elif not rows:
      print("No matching days found.")
    else:
      for r in rows[:args.limit]:
        print(_format_day_compact(r))
      if len(rows) > args.limit:
        print(f"... ({len(rows) - args.limit} more rows; pass --limit {len(rows)} or --json)")
    return 0

  return 1


if __name__ == "__main__":
  raise SystemExit(main())
