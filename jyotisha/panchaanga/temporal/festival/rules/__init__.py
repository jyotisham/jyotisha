import codecs
import logging
import os
import sys
from pathlib import Path

import methodtools
import regex
import toml
from curation_utils import file_helper
from indic_transliteration import sanscript
from sanskrit_data import collection_helper
from sanskrit_data.schema import common
from timebudget import timebudget

from jyotisha import custom_transliteration
from jyotisha.panchaanga.temporal import names


def transliterate_quoted_text(text, script):
  transliterated_text = text
  pieces = transliterated_text.split('`')
  if len(pieces) > 1:
    if len(pieces) % 2 == 1:
      # We much have matching backquotes, the contents of which can be neatly transliterated
      for i, piece in enumerate(pieces):
        if (i % 2) == 1:
          pieces[i] = custom_transliteration.tr(piece, script, titled=True)
      transliterated_text = ''.join(pieces)
    else:
      logging.warning('Unmatched backquotes in string: %s' % transliterated_text)
  return transliterated_text


# Plain-spelling aliases that HK-Dravidian transliteration (see _build_vaara_name_to_index) doesn't produce
# directly -- eg. its "maGgalaH"/"zukraH"/"zaniH"/"bhRguH" lower/strip to "maggala"/"zukra"/"zani"/"bhrgu",
# not the common spellings below -- so these are added on top rather than derived.
_VAARA_COMMON_SPELLING_ALIASES = {"mangala": 3, "shukra": 6, "shani": 7, "bhrigu": 6}


def _build_vaara_name_to_index():
  """Accepted names for AngaType.VARA's 1=Sunday..7=Saturday index (so a TOML rule can write eg.
  `vaara = "budha"` instead of a bare number), built from the same VARA_NAMES/VARA_NAMES_ALT data
  AngaType.VARA's own names_dict is built from (see zodiac/angas.py), so the accepted spellings stay in sync
  with what the codebase already considers each weekday's name(s) to be -- plus a few common plain-English
  spellings (_VAARA_COMMON_SPELLING_ALIASES) that the HK-Dravidian-derived forms don't cover."""
  primary = names.NAMES['VARA_NAMES']['sa']['hk_dravidian']
  alt = names.NAMES['VARA_NAMES_ALT']['sa']['hk_dravidian']
  name_to_index = {}
  for index_0based, (p, a) in enumerate(zip(primary, alt)):
    for name in (p, a):
      name_to_index[name.rstrip('H').lower()] = index_0based + 1
  name_to_index.update(_VAARA_COMMON_SPELLING_ALIASES)
  return name_to_index


VAARA_NAME_TO_INDEX = _build_vaara_name_to_index()


def resolve_vaara_index(value):
  """Resolve a `vaara` (or an intersection_groups `anga_number` for anga_type="vaara") value -- either an int
  (1=Sunday..7=Saturday) or one of VAARA_NAME_TO_INDEX's names (case-insensitive) -- to that integer index."""
  if value is None or isinstance(value, int):
    return value
  key = value.strip().lower()
  if key not in VAARA_NAME_TO_INDEX:
    raise ValueError("Unrecognized vaara name %r (expected an int 1-7, or one of %s)" % (value, sorted(VAARA_NAME_TO_INDEX)))
  return VAARA_NAME_TO_INDEX[key]


def clean_id(id):
  id = id.replace('/','__').strip('{}')
  id = regex.sub(" +", "_", id)
  return id


def inverse_clean_id(id):
  id = id.replace('__', '/')
  id = regex.sub("_", " ", id)
  return id


class HinduCalendarEventTiming(common.JsonObject):
  schema = common.recursively_merge_json_schemas(common.JsonObject.schema, ({
    "type": "object",
    "properties": {
      common.TYPE_FIELD: {
        "enum": ["HinduCalendarEventTiming"]
      },
      "month_type": {
        "type": "string",
        "enum": ["lunar_month", "sidereal_solar_month", "tropical_month"],
        "description": "",
      },
      "month_number": {
        "type": "integer",
        "description": "",
      },
      "adhika_maasa_handling": {
        "type": "string",
        "enum": ["adhika_only", "adhika_if_exists", "adhika_and_nija", "nija_only"],
        "description": "",
      },
      "anga_type": {
        "type": "string",
        "enum": ["tithi", "nakshatra", "yoga", "day"],
        "description": "",
      },
      "anga_number": {
        "type": "integer",
        "description": "",
      },
      "kaala": {
        "type": "string",
        "description": "",
      },
      "priority": {
        "type": "string",
        "description": "",
      },
      "year_start": {
        "type": "integer",
        "description": "",
      },
      "anchor_festival_id": {
        "type": "string",
        "description": "A festival may be (say) 8 days before some other event xyz. The xyz is stored here.",
      },
      "offset": {
        "type": "integer",
        "description": "A festival may be 8 days before some other event xyz. The 8 is stored here.",
      },
      "intersection_groups": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "angas": {
              "type": "array",
              "items": {
                "type": "object",
                "properties": {
                  "anga_type": {
                    "type": "string",
                    "description": "An AngaType name (eg. \"tithi\", \"nakshatra\", \"yoga\", \"karana\", \"vaara\", \"solar_nakshatra\", \"nakshatra_pada\"), lower-cased.",
                  },
                  "anga_number": {
                    "description": "Either a single anga index, or a list of indices (any-of / OR semantics). For anga_type=\"vaara\", a name (eg. \"budha\") is also accepted instead of an index -- see VAARA_NAME_TO_INDEX.",
                  },
                },
              },
            },
          },
        },
        "description": "A multi-anga conjunction (traditionally called a yoga): each entry's `angas` list is a group of angas that must ALL simultaneously hold (AND, within `window`); the festival is assigned wherever ANY one group is satisfied (OR across groups) -- most rules only need a single group. Mutually exclusive with anga_type/anga_number above.",
      },
      "window": {
        "type": "string",
        "enum": ["full_period", "sunrise_to_sunset", "sunrise_to_next_sunrise", "sunrise_to_purvaahna", "padded_1_day"],
        "description": "With `intersection_groups`: bounds to search the conjunction within (full_period/sunrise_to_sunset/sunrise_to_next_sunrise/padded_1_day; defaults to full_period).",
      },
      "vaara": {
        "description": "A weekday filter: either an int (1=Sunday...7=Saturday, matching AngaType.VARA's index convention) or a name (eg. \"budha\", \"saumya\" -- see VAARA_NAME_TO_INDEX for all accepted names/aliases). The festival recurs on every day within `month_type`/`month_number` (and, if `anga_type`/`anga_number` or `angas` are also set, touching that anga / all of those angas, per `kaala`) whose weekday matches. Unlike `intersection_groups`, this is a plain per-day predicate over already-known daily facts -- no search. Mutually exclusive with `intersection_groups`.",
      },
      "nirnaya": {
        "type": "string",
        "description": "Name of a decision procedure (nirNaya) in jyotisha.panchaanga.temporal.festival.nirnaya that decides this festival's date(s) instead of the generic rule engine -- for festivals whose day needs fall-backs or conditions no other timing field can express (eg. \"upaakarma\"). The other timing fields (month/anga/kaala/priority) then describe the primary candidate, as read by that procedure; `nirnaya_options` holds its own parameters. Such a rule is stored under `nirnaya/` in its repo, and no generic engine sees it. Mutually exclusive with anchor_festival_id/offset, intersection_groups, vaara and angas.",
      },
      "nirnaya_options": {
        "type": "object",
        "description": "Parameters for the `nirnaya` procedure; see that procedure's docstring.",
      },
      "angas": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "anga_type": {
              "type": "string",
              "description": "An AngaType name (eg. \"tithi\", \"nakshatra\"), lower-cased -- same vocabulary as intersection_groups.angas.",
            },
            "anga_number": {
              "description": "A single anga index (or, for anga_type=\"vaara\", a name).",
            },
          },
        },
        "description": "For `vaara`-conditioned rules that need more than one anga checked at once (all must touch the `kaala` interval -- AND semantics), eg. vAjapEyaphala-snAna-yOgaH (tithi AND nakshatra, both at sunrise). Shorthand for a single anga: use `anga_type`/`anga_number` instead. Mutually exclusive with `anga_type`/`anga_number` and with `intersection_groups`.",
      },
    }
  }))

  def from_details(cls, month_type, month_number, anga_type, anga_number, kaala, year_start, adhika_maasa_handling):
    # This is not a constructor so as to not jinx (de)serialization.
    timing = HinduCalendarEventTiming()
    timing.month_type = month_type
    timing.month_number = month_number
    timing.anga_type = anga_type
    timing.anga_number = anga_number
    timing.kaala = kaala
    timing.year_start = year_start
    timing.adhika_maasa_handling = adhika_maasa_handling
    timing.anchor_festival_id = None
    timing.offset = None
    timing.julian_handling = None
    timing.validate_schema()
    return timing

  def get_kaala(self):
    return "सूर्योदयः" if self.kaala is None else self.kaala

  def get_priority(self):
    return "puurvaviddha" if self.priority is None else self.priority

  def get_window(self):
    return "full_period" if self.window is None else self.window

  def get_vaara_index(self):
    return resolve_vaara_index(self.vaara)

  def get_adhika_maasa_handling(self):
    if self.month_type == RulesRepo.LUNAR_MONTH_DIR:
      return "nija_only" if self.adhika_maasa_handling is None else self.adhika_maasa_handling
    else:
      return None
    
  def get_month_name_en(self, script):
    return names.get_month_name_en(month_type=self.month_type, month_number=self.month_number, script=script)

# noinspection PyUnresolvedReferences
class HinduCalendarEvent(common.JsonObject):
  schema = common.recursively_merge_json_schemas(common.JsonObject.schema, ({
    "type": "object",
    "properties": {
      common.TYPE_FIELD: {
        "enum": ["HinduCalendarEvent"]
      },
      "timing": HinduCalendarEventTiming.schema,
      "tags": {
        "type": "array",
        "items": {
          "type": "string"
        },
        "description": "",
      },
      "comments": {
        "type": "string",
        "description": "",
      },
      "image": {
        "type": "string",
        "description": "",
      },
      "description": {
        "type": "object",
        "description": "Language code to text mapping.",
      },
      "names": {
        "type": "object",
        "description": "Language code to text array mapping.",
      },
      "shlokas": {
        "type": "array",
        "items": {
          "type": "string"
        }
      },
      "references_primary": {
        "type": "array",
        "items": {
          "type": "string"
        }
      },
      "references_secondary": {
        "type": "array",
        "items": {
          "type": "string"
        }
      },
    }
  }))
  
  def __init__(self, id):
    super().__init__()
    self.id = id
    self.timing = None
    self.tags = None
    self.references_primary = None
    self.references_secondary = None
    self.names = None
    self.description = None
    self.image = None
    self.path_actual = None

  def _default_extension(self, extension=None):
    if extension is not None:
      return extension
    if getattr(self, "path_actual", None) and str(self.path_actual).endswith(".toml"):
      return ".toml"
    return ".md"

  def get_storage_file_name_flat(self, base_dir, extension=None):
    ext = self._default_extension(extension=extension)
    return "%(base_dir)s/%(id)s%(ext)s" % dict(
      base_dir=base_dir,
      id=self.id,
      ext=ext,
    )

  def get_storage_file_name(self, base_dir, undo_conversions, extension=None):
    ext = self._default_extension(extension=extension)
    if self.timing is not None and self.timing.nirnaya is not None:
      # Decided by a named procedure (see festival.nirnaya), not by the generic engines, which find their rules
      # through the timing-keyed paths below -- so storing it here keeps it out of all of them.
      path = "nirnaya/%(id)s%(ext)s" % dict(id=self.id, ext=ext)
    elif self.timing.anchor_festival_id is not None:
      path = "relative_event/%(anchor_festival_id)s/offset__%(offset)02d/%(id)s%(ext)s" % dict(
        anchor_festival_id=self.timing.anchor_festival_id.replace('/','__'),
        offset=self.timing.offset,
        id=self.id,
        ext=ext,
      )
    elif self.timing.intersection_groups is not None:
      # Intersection (multi-anga conjunction) rules aren't keyed by a single (month_type, anga_type, month,
      # anga) slot, so they don't fit the tree-indexed path below; store them flatly by id instead. They live in
      # their own dedicated repo (time_focus/yoga_intersections), whose base_dir already supplies that category
      # path, so only the bare filename is appended here.
      path = "%(id)s%(ext)s" % dict(id=self.id, ext=ext)
    elif self.timing.vaara is not None or self.timing.angas is not None:
      # A vaara-conditioned or angas-list rule is driven by apply_vaara_conditioned_events regardless of
      # whether it also sets anga_type/month_number (eg. pizAcamOcanam does) or has no vaara at all (eg.
      # jayantI~aSTamI: month + two angas, no weekday), so it's stored here uniformly rather than falling into
      # the anga_type/anga_number-indexed path below, which is specific to apply_month_anga_events. It lives in
      # its own dedicated repo (time_focus/vaara_conditioned), whose base_dir already supplies that category
      # path, so only the bare filename is appended here.
      path = "%(id)s%(ext)s" % dict(id=self.id, ext=ext)
    elif self.timing is None or self.timing.month_number is None:
      path = "description_only/%(id)s%(ext)s" % dict(
        id=self.id,
        ext=ext,
      )
    else:
      try:
        month_type = self.timing.month_type
        anga_type = self.timing.anga_type
        month_number = self.timing.month_number
        anga_number = self.timing.anga_number
        if undo_conversions:
          if self.timing.julian_handling == RulesCollection.JULIAN_TO_GREGORIAN:
            from jyotisha.panchaanga.temporal import time
            jul_date = time.Date.to_julian_date(year=self.timing.year_start, month=self.timing.month_number, day=self.timing.anga_number)
            anga_number = jul_date.day
            month_number = jul_date.month
            month_type = RulesRepo.JULIAN_MONTH_DIR
        path = "%(month_type)s/%(anga_type)s/%(month_number)02d/%(anga_number)02d/%(id)s%(ext)s" % dict(
          month_type=month_type,
          anga_type=anga_type,
          month_number=month_number,
          anga_number=anga_number,
          id=self.id,
          ext=ext,
        )
      except Exception:
        logging.error(str(self))
        raise 
    if base_dir.startswith("http"):
      from urllib.parse import quote
      path = quote(path)  
    return "%s/%s" % (base_dir, path)

  @classmethod
  def read_from_file(cls, filename, name_to_json_class_index_extra=None, **kwargs):
    if str(filename).endswith(".md"):
      if name_to_json_class_index_extra is not None:
        common.json_class_index.update(name_to_json_class_index_extra)
      from jyotisha.panchaanga.temporal.festival.rules import md_io
      with codecs.open(filename, "r", encoding="utf-8") as fhandle:
        raw_text = fhandle.read()
      input_dict = md_io.parse_festival_markdown(raw_text, file_path=str(filename))
      obj = cls.make_from_dict(input_dict=input_dict, **kwargs)
      obj.post_load_ops()
      return obj
    return super().read_from_file(filename=filename, name_to_json_class_index_extra=name_to_json_class_index_extra, **kwargs)

  def dump_to_file(self, filename: str, floating_point_precision: int = None, sort_keys: bool = True, timing_summary: str = None) -> None:
    if str(filename).endswith(".md"):
      from jyotisha.panchaanga.temporal.festival.rules import md_io
      parent = os.path.dirname(str(filename))
      if parent:
        os.makedirs(parent, exist_ok=True)
      with codecs.open(filename, "w", encoding="utf-8") as fhandle:
        fhandle.write(md_io.format_festival_markdown(self, timing_summary=timing_summary))
      return
    super().dump_to_file(filename=filename, floating_point_precision=floating_point_precision, sort_keys=sort_keys)

  def get_url(self):
    base_url = self.repo.base_url if self.repo is not None else ADYATITHI_SITE_URL
    match = _ADYATITHI_BASE_RE.match(base_url.rstrip("/"))
    if match is not None:
      from urllib.parse import quote
      subpath = (match.group(1) or "").strip("/")
      site_base = "%s/%s" % (ADYATITHI_SITE_URL, subpath) if subpath else ADYATITHI_SITE_URL
      rel_path = None
      if getattr(self, "path_actual", None) and self.repo is not None:
        repo_root = os.path.abspath(self.repo.get_path())
        actual_abs = os.path.abspath(self.path_actual)
        try:
          if os.path.commonpath([repo_root, actual_abs]) == repo_root:
            rel_path = os.path.relpath(actual_abs, repo_root).replace(os.sep, "/")
        except ValueError:
          rel_path = None
      if rel_path is None:
        rel_path = self.get_storage_file_name(base_dir="", undo_conversions=True)
      rel_path = regex.sub(r"\.(md|toml)$", "", rel_path).lstrip("/")
      # Hugo strips punctuation/symbols such as (), [], ★, –, — when generating page URLs.
      hugo_rel = regex.sub(r"[()\[\]★–—]", "", rel_path)
      encoded_rel = quote(hugo_rel, safe="/~+").replace("%7E", "~")
      return "%s/%s/" % (site_base.rstrip("/"), encoded_rel)
    encoded_url = self.get_storage_file_name(base_dir=base_url, undo_conversions=True)
    # https://github.com/jyotisham/jyotisha/runs/1229399248?check_suite_focus=true shows that ~ is being replaced there, which breaks tests. Hence the below.
    return encoded_url.replace("%7E", "~")

  def get_description_string(self, script, include_url=False, include_images=False, 
                             include_shlokas=False, is_brief=False, truncate=False, header_md="#####"):
    from jyotisha.panchaanga.temporal.festival.rules import summary
    final_description_string = summary.describe_fest(self, include_images, include_shlokas, include_url, is_brief, script,
    truncate, header_md=header_md)

    return final_description_string

  def get_description_dict(self, script):
    from jyotisha.panchaanga.temporal.festival.rules import summary

    description_dict = {}

    description_dict['blurb'] = summary.get_timing_summary(self)
    description_dict['detailed'] = summary.get_description_str_with_shlokas(False, self, script)
    if self.image is None:
      description_dict['image'] = ''
    else:
      description_dict['image'] = self.image

    description_dict['references'] = summary.get_references_md(self)
    
    description_dict['url'] = summary.get_url(self)

    if self.shlokas is not None:
      description_dict['shlokas'] = sanscript.transliterate(self.shlokas.replace("\n", "  \n"), sanscript.DEVANAGARI, script)
    else:
      description_dict['shlokas'] = ''

    return description_dict

  def to_gregorian(self, julian_handling):
    if self.timing.month_type != RulesRepo.JULIAN_MONTH_DIR:
      return 
    if julian_handling == RulesCollection.JULIAN_TO_GREGORIAN:
      from jyotisha.panchaanga.temporal import time 
      greg_date = time.Date.from_julian_date(year=self.timing.year_start, month=self.timing.month_number, day=self.timing.anga_number)
      self.timing.julian_handling = julian_handling
      self.timing.anga_number = greg_date.day
      self.timing.month_number = greg_date.month
      self.timing.month_type = RulesRepo.GREGORIAN_MONTH_DIR
    elif julian_handling == RulesCollection.JULIAN_AS_GREGORIAN:
      self.timing.julian_handling = julian_handling
      self.timing.month_type = RulesRepo.GREGORIAN_MONTH_DIR
      


def get_festival_rules_map(dir_path, julian_handling, repo=None):
  from jyotisha.panchaanga.temporal.festival.rules import md_io
  base_path = Path(dir_path)
  md_file_paths = sorted(base_path.glob("**/*.md"))
  toml_file_paths = sorted(base_path.glob("**/*.toml"))
  festival_rules = {}
  loaded_stems = set()
  for file_path in md_file_paths:
    if file_path.name in ("_index.md", "README.md"):
      continue
    with codecs.open(str(file_path), "r", encoding="utf-8") as fp:
      raw_text = fp.read()
    if not md_io.is_festival_markdown(raw_text):
      continue
    event = HinduCalendarEvent.read_from_file(filename=str(file_path))
    event.path_actual = str(file_path)
    event.repo = repo
    event.to_gregorian(julian_handling=julian_handling)
    festival_rules[event.id] = event
    loaded_stems.add(file_path.with_suffix(""))
  for file_path in toml_file_paths:
    if file_path.with_suffix("") in loaded_stems:
      continue
    event = HinduCalendarEvent.read_from_file(filename=str(file_path))
    event.path_actual = str(file_path)
    event.repo = repo
    event.to_gregorian(julian_handling=julian_handling)
    festival_rules[event.id] = event
  if len(festival_rules) == 0:
    logging.warning("No festival rule found at %s", dir_path)
  return festival_rules


DATA_ROOT = os.path.join(os.path.dirname(__file__), "../data")
_ADYATITHI_REPOS_PATH = os.path.join(DATA_ROOT, "repos.toml")
ADYATITHI_SITE_URL = "https://jyotisham.github.io/adyatithi"
_ADYATITHI_BASE_RE = regex.compile(
  r"^https?://(?:github\.com/jyotisham/adyatithi/blob/(?:content|master)|jyotisham\.github\.io/adyatithi)(/.*)?$"
)


class RulesRepo(common.JsonObject):
  LUNAR_MONTH_DIR = "lunar_month"
  SIDEREAL_SOLAR_MONTH_DIR = "sidereal_solar_month"
  TROPICAL_MONTH_DIR = "tropical"
  GREGORIAN_MONTH_DIR = "gregorian"
  ISLAMIC_MONTH_DIR = "islamic"
  JULIAN_MONTH_DIR = "julian"
  RELATIVE_EVENT_DIR = "relative_event"
  DAY_DIR = "day"
  TITHI_DIR = "tithi"
  NAKSHATRA_DIR = "nakshatra"
  YOGA_DIR = "yoga"

  def __init__(self, name, path=None, base_url=ADYATITHI_SITE_URL):
    super().__init__()
    self.name = name
    self.path = path
    self.base_url = "%s/%s" % (base_url.rstrip("/"), name)

  def get_path(self):
    #  We don't set the path in __init__ so as to avoid storing machine-specific paths for canonical repos_tuple.
    return self.path if self.path is not None else os.path.join(DATA_ROOT, self.name)


class RulesCollection(common.JsonObject):
  JULIAN_AS_GREGORIAN = "treated as Gregorian"
  JULIAN_TO_GREGORIAN = "converted to Gregorian"


  def __init__(self, repos, julian_handling=JULIAN_TO_GREGORIAN):
    super().__init__()
    self.repos = repos
    self.name_to_rule = {}
    self.tree = None 
    self.set_rule_dicts(julian_handling=julian_handling)

  @methodtools.lru_cache()  # the order is important!
  @classmethod
  def get_cached(cls, repos_tuple, julian_handling=JULIAN_TO_GREGORIAN):
    return RulesCollection(repos=repos_tuple, julian_handling=julian_handling)

  def fix_content(self):
    for repo in self.repos:
      base_dir = repo.get_path()
      rules_map = get_festival_rules_map(
        os.path.join(DATA_ROOT, repo.get_path()), julian_handling=None, repo=repo)
      for rule in rules_map.values():
        rule.path_actual = None
        rule.repo = None
        rule.dump_to_file(filename=rule.get_storage_file_name(base_dir=base_dir, undo_conversions=True))

  def fix_filenames(self):
    for repo in self.repos:
      base_dir = repo.get_path()
      rules_map = get_festival_rules_map(
        os.path.join(DATA_ROOT, repo.get_path()), repo=repo, julian_handling=None)
      for rule in rules_map.values():
        update_path = False
        old_id = rule.id
        rule.id = clean_id(rule.id)
        update_path = update_path or old_id != rule.id
        if rule.timing.anchor_festival_id is not None:
          old_id = rule.timing.anchor_festival_id
          rule.timing.anchor_festival_id = clean_id(rule.timing.anchor_festival_id)
          update_path = update_path or old_id != rule.timing.anchor_festival_id
        expected_path = rule.get_storage_file_name(base_dir=base_dir, undo_conversions=True)
        update_path = update_path or rule.path_actual != expected_path
        if update_path:
          logging.info(str((rule.path_actual, expected_path)))
          os.remove(str(rule.path_actual))
          rule.path_actual = None
          rule.repo = None
          rule.dump_to_file(filename=rule.get_storage_file_name(base_dir=base_dir, undo_conversions=True))
          # os.makedirs(os.path.dirname(expected_path), exist_ok=True)
      file_helper.remove_empty_dirs(path=os.path.join(DATA_ROOT, repo.get_path()))

  @timebudget
  def set_rule_dicts(self, julian_handling):
    for repo in self.repos:
      self.name_to_rule.update(get_festival_rules_map(
        os.path.join(DATA_ROOT, repo.get_path()), repo=repo, julian_handling=julian_handling))

    from sanskrit_data import collection_helper
    self.tree = collection_helper.tree_maker(leaves=self.name_to_rule.values(), path_fn=lambda x: regex.sub(r"\.(md|toml)$", "", x.get_storage_file_name(base_dir="", undo_conversions=False)))

  def get_month_anga_fests(self, month_type, month, anga_type_id, anga):
    if int(month) != month and month != 0:
      # Deal with adhika mAsas
      month_str = "%02d.5" % month
    else:
      month_str = "%02d" % month
    from jyotisha.panchaanga.temporal.zodiac import Anga
    if isinstance(anga, Anga):
      anga = anga.index
    try:
      subtree = self.tree[month_type.lower()][anga_type_id.lower()][month_str]["%02d" % anga]
      tree_out = {}
      for x, y in subtree.items():
        if x != collection_helper.LEAVES_KEY:
          tree_out[x] = y[collection_helper.LEAVES_KEY][0]
      return tree_out
    except KeyError:
      return {}

  def get_possibly_relevant_fests(self, month_type, month, anga_type_id, angas):
    def _get_month(anga):
      if isinstance(anga, Tithi):
        return anga.month.index
      else:
        return month
      
    fest_dict = {}
    for anga in angas:
      from jyotisha.panchaanga.temporal.zodiac.angas import Tithi
      if month_type == RulesRepo.LUNAR_MONTH_DIR:
        _m = _get_month(anga)
        months_list = [_m, 0]
        is_adhika = int(_m) != _m

        if not is_adhika:
          # Add the adhika masa also
          months_list.append(_m - 0.5)
        else:
          # Add the nija masa also
          months_list.append(_m + 0.5)
      else:
        months_list = [month, 0]

      if int(month) != month:
        if month - 1 in months_list:
          # Previous "adhika" does not exist - added because we are looking at the month of the supplied angas
          months_list.remove(month - 1)
        if month - 0.5 in months_list:
          # Previous maasa is also not relevant!
          months_list.remove(month - 0.5)

      for m in months_list:
        new_fests = self.get_month_anga_fests(month_type=month_type, month=m, anga_type_id=anga_type_id, anga=anga)
        if month_type == RulesRepo.LUNAR_MONTH_DIR:
          if m == 0:
            _filter_by_adhikamaasa_relevance(month=month, fest_dict=new_fests)
          else:
            m = _get_month(anga=anga)
            _filter_by_adhikamaasa_relevance(month=m, fest_dict=new_fests)
        fest_dict.update(new_fests)

    def _check_month_tithi_match(month, angas):
      for anga in angas:
        if anga.month.index in (month, fest_rule.timing.month_number) and anga.index == fest_rule.timing.anga_number:
          return True
      return False

    del_fest = []
    for fest in fest_dict:
      fest_rule = fest_dict[fest]
      if fest_rule.timing.anga_type == 'tithi' and fest_rule.timing.month_type == RulesRepo.LUNAR_MONTH_DIR:
        if not _check_month_tithi_match(month, angas):
          del_fest.append(fest)

    if del_fest:
      for fest in del_fest:
        del fest_dict[fest]

    return fest_dict
  

def _filter_by_adhikamaasa_relevance(month, fest_dict):
  del_fests = []  # adhika fests to be deleted in nija masas, and nija festivals to be deleted in adhika masas!
  is_adhika = int(month) != month
  for fest in fest_dict:
    adhika_maasa_handling = fest_dict[fest].timing.get_adhika_maasa_handling()
    if adhika_maasa_handling == 'adhika_only' and not is_adhika:
      del_fests.append(fest)
    elif adhika_maasa_handling == 'nija_only' and is_adhika:
      del_fests.append(fest)
  for fest in del_fests:
    del fest_dict[fest]


# Essential for depickling to work.
common.update_json_class_index(sys.modules[__name__])
# logging.debug(common.json_class_index)


# The below is filled by load_repos() below.
rule_repos = ()


def dump_repos():
  repos = [repo.to_json_map() for repo in rule_repos]
  repos.sort(key=lambda x: x["name"])
  with codecs.open(_ADYATITHI_REPOS_PATH, "w") as fp:
    toml.dump({"data": repos}, fp)


def load_repos():
  """
  
  common.update_json_class_index should be called before calling this. 
  :return: 
  """
  global rule_repos
  with codecs.open(_ADYATITHI_REPOS_PATH, "r") as fp:
    repos = toml.load(fp)
    rule_repos = tuple(common.JsonObject.make_from_dict_list(repos["data"]))


load_repos()
