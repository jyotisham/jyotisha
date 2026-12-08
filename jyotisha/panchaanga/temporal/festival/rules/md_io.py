"""Read and write HinduCalendarEvent definitions in Hugo-style Markdown (.md)
files with TOML frontmatter (+++ ... +++) and structured Markdown sections,
using md_curation frontmatter and section helpers.
"""

from __future__ import annotations

import logging
import re

import md_curation
from md_curation.content_processor import section_helper
from md_curation.file import MdFile, has_toml_frontmatter


_BODY_ONLY_FIELDS = frozenset({
  "description",
  "shlokas",
  "references_primary",
  "references_secondary",
  "comments",
})

_FRONTMATTER_TRANSIENT_FIELDS = frozenset({
  "title",
  "_file_path",
})

_DESC_LANG_ORDER = {"en": 0, "sa": 1, "ta": 2, "kn": 3}


def is_festival_markdown(raw_text: str) -> bool:
  """Return True when `raw_text` is a HinduCalendarEvent Hugo-style Markdown file."""
  if not has_toml_frontmatter(raw_text):
    return False
  try:
    fm_dict, _ = MdFile.from_string(raw_text, frontmatter_type=MdFile.TOML)
  except Exception:
    return False
  return isinstance(fm_dict, dict) and fm_dict.get("jsonClass") == "HinduCalendarEvent"


def parse_festival_markdown(raw_text: str, file_path: str | None = None) -> dict:
  """Parse a Hugo-style festival Markdown document into a HinduCalendarEvent dict."""
  if not has_toml_frontmatter(raw_text):
    raise ValueError(f"Missing +++ TOML frontmatter in {file_path or '<string>'}")

  fm_dict, body = MdFile.from_string(raw_text, frontmatter_type=MdFile.TOML)
  data = dict(fm_dict)
  for key in _FRONTMATTER_TRANSIENT_FIELDS:
    data.pop(key, None)

  _, sections = section_helper.split_preamble_and_raw_sections(
    body,
    level=2,
    skip_frontmatter=False,
  )
  descriptions = dict(data.get("description") or {})

  for sec in sections:
    heading = sec.normalized_title
    section_body = sec.body.strip()
    if heading.casefold() == "timing":
      # Human-readable Timing section is derived from [timing] / Python assigners.
      continue
    desc_match = re.match(r"^Description\s*\(([^)]+)\)\s*$", heading, re.IGNORECASE)
    if desc_match:
      lang = desc_match.group(1).strip()
      unfolded = section_helper.shift_heading_levels(
        section_body,
        delta=-1,
        skip_frontmatter=False,
      ).strip()
      if unfolded:
        descriptions[lang] = unfolded
      continue
    if heading.casefold() == "shlokas":
      parsed_shlokas = md_curation.unmarkdownify_linebreaks(section_body)
      if parsed_shlokas:
        data["shlokas"] = parsed_shlokas
      continue
    if heading.casefold() == "references":
      _, sub_sections = sec.subsections(level=3)
      if sub_sections:
        for sub_sec in sub_sections:
          items = section_helper.parse_bullet_list(sub_sec.body)
          if not items:
            continue
          sub_title = sub_sec.normalized_title.casefold()
          if sub_title == "primary":
            data["references_primary"] = items
          elif sub_title == "secondary":
            data["references_secondary"] = items
          else:
            logging.warning("Unknown References subsection %r in %s", sub_sec.title, file_path)
      else:
        items = section_helper.parse_bullet_list(section_body)
        if items:
          data["references_primary"] = items
      continue
    if heading.casefold() == "comments":
      if section_body:
        data["comments"] = section_body
      continue
    logging.debug("Ignoring unrecognized H2 section %r in %s", sec.title, file_path)

  if descriptions:
    data["description"] = descriptions

  return data


def _hk_to_devanagari(text: str) -> str:
  from indic_transliteration import sanscript

  normalized = text.replace("-viSeSaH", "-vizESaH").replace("~", "-")
  return sanscript.transliterate(
    normalized,
    sanscript.roman.HK_DRAVIDIAN,
    sanscript.DEVANAGARI,
    togglers={"##"},
  )


def _derive_hugo_title(event_map: dict) -> str:
  names = event_map.get("names") or {}
  if isinstance(names, dict):
    sa_names = names.get("sa")
    if isinstance(sa_names, list) and sa_names and str(sa_names[0]).strip():
      return str(sa_names[0]).strip()
    for lang, lang_names in names.items():
      if isinstance(lang_names, list) and lang_names and str(lang_names[0]).strip():
        cand = str(lang_names[0]).strip()
        if lang == "ta" and not re.search(r"[\u0900-\u097F]", cand):
          return _hk_to_devanagari(cand)
        return cand
  raw_id = str(event_map.get("id") or "")
  if not raw_id:
    return ""
  return _hk_to_devanagari(raw_id.replace("__", "/").replace("_", " "))


def format_festival_markdown(event, timing_summary: str | None = None) -> str:
  """Serialize a HinduCalendarEvent into Hugo-style Markdown with TOML frontmatter."""
  raw_map = event.to_json_map()
  fm = {}
  title = _derive_hugo_title(raw_map)
  if title:
    fm["title"] = title

  for key, val in raw_map.items():
    if key in _BODY_ONLY_FIELDS or key in _FRONTMATTER_TRANSIENT_FIELDS or key in ("path_actual", "repo"):
      continue
    if val is None:
      continue
    fm[key] = val

  body_sections = []

  if timing_summary is None:
    from jyotisha.panchaanga.temporal.festival.rules import summary
    timing_summary = summary.get_markdown_timing_section(event)
  if timing_summary and timing_summary.strip():
    body_sections.append(section_helper.format_section("Timing", timing_summary.strip(), level=2))

  description = raw_map.get("description") or {}
  if isinstance(description, dict) and description:
    ordered_langs = sorted(
      description.keys(),
      key=lambda lang: (_DESC_LANG_ORDER.get(lang, 99), lang),
    )
    for lang in ordered_langs:
      text = (description[lang] or "").strip()
      if text:
        folded = section_helper.shift_heading_levels(text, delta=1, skip_frontmatter=False)
        body_sections.append(section_helper.format_section(f"Description ({lang})", folded, level=2))

  shlokas = raw_map.get("shlokas")
  if isinstance(shlokas, str) and shlokas.strip():
    body_sections.append(
      section_helper.format_section("Shlokas", md_curation.markdownify_plain_text(shlokas), level=2)
    )

  refs_primary = raw_map.get("references_primary") or []
  refs_secondary = raw_map.get("references_secondary") or []
  if refs_primary or refs_secondary:
    ref_parts = []
    if refs_primary:
      ref_parts.append(section_helper.format_section("Primary", section_helper.format_bullet_list(refs_primary), level=3))
    if refs_secondary:
      ref_parts.append(section_helper.format_section("Secondary", section_helper.format_bullet_list(refs_secondary), level=3))
    body_sections.append(section_helper.format_section("References", "\n\n".join(ref_parts), level=2))

  comments = raw_map.get("comments")
  if isinstance(comments, str) and comments.strip():
    body_sections.append(section_helper.format_section("Comments", comments.strip(), level=2))

  body_text = "\n" + "\n\n".join(body_sections) if body_sections else ""
  return MdFile.format_toml_md(fm, body_text)


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

ALLOWED_ENGLISH_INDEX_TITLES = frozenset({
  "+Eclipses",
  "+computation systems",
  "+day",
  "+description only",
  "+general",
  "+general-indic-non-tropical",
  "+general-indic-tropical",
  "+gregorian",
  "+images",
  "+intersections",
  "+jagadgurus",
  "+julian",
  "+lunar month",
  "+luno-tropical",
  "+misc",
  "+misc combinations",
  "+misc data",
  "+misc-fauna",
  "+misc-flora",
  "+monthly",
  "+period names",
  "+references",
  "+relative event",
  "+sci-tech",
  "+sidereal solar month",
  "+solar month",
  "+temples",
  "+time focus",
  "+tropical",
})

_ALLOWED_EVENT_SECTIONS = frozenset({"Timing", "Shlokas", "References", "Comments"})
_ALLOWED_REF_SUBSECTIONS = frozenset({"Primary", "Secondary"})


def validate_festival_file(file_path, root_dir=None) -> list[str]:
  """Validate frontmatter, title script, and Markdown section structure of one festival or _index file."""
  from pathlib import Path

  p = Path(file_path)
  rel = str(p.relative_to(root_dir)) if root_dir is not None else str(p)
  raw_text = p.read_text(encoding="utf-8")
  if not has_toml_frontmatter(raw_text):
    return [f"{rel}: missing +++ TOML frontmatter"]
  try:
    fm, body = MdFile.from_string(raw_text, frontmatter_type=MdFile.TOML)
  except Exception as exc:
    return [f"{rel}: invalid TOML frontmatter: {exc}"]

  issues: list[str] = []
  if p.name == "_index.md":
    title = fm.get("title")
    if not isinstance(title, str) or not title.startswith("+"):
      issues.append(f"{rel}: _index.md title must start with '+', got {title!r}")
    elif (
      not re.fullmatch(r"\+\d+", title)
      and not title.startswith("+offset ")
      and title not in ALLOWED_ENGLISH_INDEX_TITLES
      and not _DEVANAGARI_RE.search(title)
    ):
      issues.append(f"{rel}: _index.md title {title!r} must contain Devanagari or be a whitelisted English label")
    return issues

  if fm.get("jsonClass") != "HinduCalendarEvent":
    return issues

  eid = fm.get("id")
  if not isinstance(eid, str) or not eid or "/" in eid or any(ch.isspace() for ch in eid):
    issues.append(f"{rel}: invalid event id {eid!r}")

  title = fm.get("title")
  if not isinstance(title, str) or not _DEVANAGARI_RE.search(title):
    issues.append(f"{rel}: event title {title!r} must contain Devanagari")

  pre, sections = section_helper.split_preamble_and_raw_sections(
    body,
    level=2,
    skip_frontmatter=False,
  )
  if pre.strip():
    issues.append(f"{rel}: unexpected preamble before first H2 heading: {pre.strip()[:60]!r}")

  for sec in sections:
    heading = sec.normalized_title
    if heading in _ALLOWED_EVENT_SECTIONS:
      if heading == "References":
        _, subs = sec.subsections(level=3)
        for sub in subs:
          if sub.normalized_title not in _ALLOWED_REF_SUBSECTIONS:
            issues.append(f"{rel}: unexpected References subsection {sub.title!r}")
      continue
    if re.fullmatch(r"Description \([a-z]{2,3}\)", heading):
      continue
    issues.append(f"{rel}: unexpected H2 section {heading!r}")

  try:
    parse_festival_markdown(raw_text, file_path=rel)
  except Exception as exc:
    issues.append(f"{rel}: parse_festival_markdown failed: {exc}")

  return issues


def validate_festival_tree(root_dir) -> list[str]:
  """Validate directory _index.md coverage and Markdown structure across a festival data tree."""
  from pathlib import Path

  root = Path(root_dir)
  issues: list[str] = []

  dirs = [root] + sorted(d for d in root.rglob("*") if d.is_dir())
  for d in dirs:
    if d != root and any(part.startswith(".") for part in d.relative_to(root).parts):
      continue
    if not (d / "_index.md").is_file():
      rel = "." if d == root else str(d.relative_to(root))
      issues.append(f"{rel}: missing _index.md")

  for p in sorted(root.rglob("*.md")):
    if any(part.startswith(".") for part in p.relative_to(root).parts):
      continue
    issues.extend(validate_festival_file(p, root_dir=root))

  return issues
