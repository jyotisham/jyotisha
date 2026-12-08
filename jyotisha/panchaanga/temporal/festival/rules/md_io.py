"""Read and write HinduCalendarEvent definitions in Hugo-style Markdown (.md)
files with TOML frontmatter (+++ ... +++) and structured Markdown sections.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections import OrderedDict

import toml

try:
  import tomllib
except ImportError:  # Python < 3.11
  tomllib = None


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


def _loads_toml(toml_text: str) -> dict:
  if tomllib is not None:
    return tomllib.loads(toml_text)
  try:
    return toml.loads(toml_text)
  except toml.TomlDecodeError:
    import qtoml
    return qtoml.loads(toml_text)


def split_frontmatter_and_body(raw_text: str) -> tuple[dict | None, str]:
  """Split a Hugo-style TOML-frontmatter Markdown document into (frontmatter, body).

  Returns (None, raw_text) if the text does not start with a +++ frontmatter block.
  """
  normalized = raw_text.lstrip("\ufeff").replace("\r\n", "\n")
  if not normalized.startswith("+++\n"):
    return (None, normalized)
  lines = normalized.split("\n")
  end_idx = None
  for idx in range(1, len(lines)):
    if lines[idx].strip() == "+++":
      end_idx = idx
      break
  if end_idx is None:
    raise ValueError("Unterminated TOML frontmatter block (missing closing '+++').")
  fm_text = "\n".join(lines[1:end_idx])
  body = "\n".join(lines[end_idx + 1 :])
  fm_dict = _loads_toml(fm_text) if fm_text.strip() else {}
  return (fm_dict, body)


def is_festival_markdown(raw_text: str) -> bool:
  """Return True when `raw_text` is a HinduCalendarEvent Hugo-style Markdown file."""
  try:
    fm_dict, _ = split_frontmatter_and_body(raw_text)
  except Exception:
    return False
  if not isinstance(fm_dict, dict):
    return False
  return fm_dict.get("jsonClass") == "HinduCalendarEvent"


def _fold_headings(text: str, delta: int) -> str:
  """Shift ATX Markdown headings by `delta` levels (+1 to nest inside ##, -1 to restore)."""
  def _repl(match):
    hashes = match.group(1)
    rest = match.group(2)
    new_level = max(1, min(6, len(hashes) + delta))
    return ("#" * new_level) + rest

  return re.sub(r"^(#{1,6})(\s+.*)$", _repl, text, flags=re.MULTILINE)


def _format_shlokas_md(shlokas_text: str) -> str:
  """Ensure every non-empty shloka line ends with two spaces for Markdown line breaks."""
  lines = shlokas_text.replace("\r\n", "\n").strip().splitlines()
  out_lines = []
  for line in lines:
    if line.strip():
      out_lines.append(line.rstrip() + "  ")
    else:
      out_lines.append("")
  return "\n".join(out_lines)


def _parse_shlokas_md(section_body: str) -> str:
  """Reverse `_format_shlokas_md` by trimming trailing spaces per line."""
  lines = section_body.replace("\r\n", "\n").strip().splitlines()
  return "\n".join(line.rstrip() for line in lines)


def _split_heading_sections(text: str, level: int) -> list[tuple[str, str]]:
  """Split `text` into `(heading_title, body)` tuples at ATX headings of exact `level`."""
  pattern = re.compile(rf"^#{{{level}}}(?!#)\s*(.+?)\s*$", re.MULTILINE)
  matches = list(pattern.finditer(text))
  sections = []
  for i, match in enumerate(matches):
    title = match.group(1).strip()
    start = match.end()
    end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
    body = text[start:end].lstrip("\n").rstrip()
    sections.append((title, body))
  return sections


def _parse_bullet_list(text: str) -> list[str]:
  items = []
  for line in text.replace("\r\n", "\n").splitlines():
    stripped = line.strip()
    if not stripped:
      continue
    m = re.match(r"^[-*]\s+(.*)$", stripped)
    if m:
      items.append(m.group(1).strip())
    elif items:
      items[-1] = items[-1] + "\n" + stripped
    else:
      items.append(stripped)
  return items


def parse_festival_markdown(raw_text: str, file_path: str | None = None) -> dict:
  """Parse a Hugo-style festival Markdown document into a HinduCalendarEvent dict."""
  fm_dict, body = split_frontmatter_and_body(raw_text)
  if fm_dict is None:
    raise ValueError(f"Missing +++ TOML frontmatter in {file_path or '<string>'}")

  data = dict(fm_dict)
  for key in _FRONTMATTER_TRANSIENT_FIELDS:
    data.pop(key, None)

  sections = _split_heading_sections(body, level=2)
  descriptions = dict(data.get("description") or {})

  for heading, section_body in sections:
    if heading.casefold() == "timing":
      # Human-readable Timing section is derived from [timing] / Python assigners.
      continue
    desc_match = re.match(r"^Description\s*\(([^)]+)\)\s*$", heading, re.IGNORECASE)
    if desc_match:
      lang = desc_match.group(1).strip()
      unfolded = _fold_headings(section_body.strip(), delta=-1).strip()
      if unfolded:
        descriptions[lang] = unfolded
      continue
    if heading.casefold() == "shlokas":
      parsed_shlokas = _parse_shlokas_md(section_body)
      if parsed_shlokas:
        data["shlokas"] = parsed_shlokas
      continue
    if heading.casefold() == "references":
      sub_sections = _split_heading_sections(section_body, level=3)
      if sub_sections:
        for sub_heading, sub_body in sub_sections:
          items = _parse_bullet_list(sub_body)
          if not items:
            continue
          if sub_heading.casefold() == "primary":
            data["references_primary"] = items
          elif sub_heading.casefold() == "secondary":
            data["references_secondary"] = items
          else:
            logging.warning("Unknown References subsection %r in %s", sub_heading, file_path)
      else:
        items = _parse_bullet_list(section_body)
        if items:
          data["references_primary"] = items
      continue
    if heading.casefold() == "comments":
      if section_body.strip():
        data["comments"] = section_body.strip()
      continue
    logging.debug("Ignoring unrecognized H2 section %r in %s", heading, file_path)

  if descriptions:
    data["description"] = descriptions

  return data


def _derive_hugo_title(event_map: dict) -> str:
  names = event_map.get("names") or {}
  if isinstance(names, dict):
    sa_names = names.get("sa")
    if isinstance(sa_names, list) and sa_names and str(sa_names[0]).strip():
      return str(sa_names[0]).strip()
    for lang_names in names.values():
      if isinstance(lang_names, list) and lang_names and str(lang_names[0]).strip():
        return str(lang_names[0]).strip()
  return str(event_map.get("id") or "")


def format_festival_markdown(event, timing_summary: str | None = None) -> str:
  """Serialize a HinduCalendarEvent into Hugo-style Markdown with TOML frontmatter."""
  raw_map = event.to_json_map()
  fm = OrderedDict()
  title = _derive_hugo_title(raw_map)
  if title:
    fm["title"] = title

  # Keep top-level scalar/array keys before [table] keys so toml.dumps stays valid TOML.
  table_items = []
  for key, val in raw_map.items():
    if key in _BODY_ONLY_FIELDS or key in _FRONTMATTER_TRANSIENT_FIELDS or key in ("path_actual", "repo"):
      continue
    if val is None:
      continue
    if isinstance(val, dict):
      table_items.append((key, val))
    elif isinstance(val, list) and val and all(isinstance(x, dict) for x in val):
      table_items.append((key, val))
    else:
      fm[key] = val
  for key, val in table_items:
    fm[key] = val

  toml_out = toml.dumps(fm).rstrip()

  body_sections = []

  if timing_summary is None:
    from jyotisha.panchaanga.temporal.festival.rules import summary
    timing_summary = summary.get_markdown_timing_section(event)
  if timing_summary and timing_summary.strip():
    body_sections.append(f"## Timing\n{timing_summary.strip()}")

  description = raw_map.get("description") or {}
  if isinstance(description, dict) and description:
    ordered_langs = sorted(
      description.keys(),
      key=lambda lang: (_DESC_LANG_ORDER.get(lang, 99), lang),
    )
    for lang in ordered_langs:
      text = (description[lang] or "").strip()
      if text:
        folded = _fold_headings(text, delta=1)
        body_sections.append(f"## Description ({lang})\n{folded}")

  shlokas = raw_map.get("shlokas")
  if isinstance(shlokas, str) and shlokas.strip():
    body_sections.append(f"## Shlokas\n{_format_shlokas_md(shlokas)}")

  refs_primary = raw_map.get("references_primary") or []
  refs_secondary = raw_map.get("references_secondary") or []
  if refs_primary or refs_secondary:
    ref_parts = ["## References"]
    if refs_primary:
      ref_parts.append("### Primary\n" + "\n".join(f"- {r.strip()}" for r in refs_primary if str(r).strip()))
    if refs_secondary:
      ref_parts.append("### Secondary\n" + "\n".join(f"- {r.strip()}" for r in refs_secondary if str(r).strip()))
    body_sections.append("\n\n".join(ref_parts))

  comments = raw_map.get("comments")
  if isinstance(comments, str) and comments.strip():
    body_sections.append(f"## Comments\n{comments.strip()}")

  body_text = "\n\n".join(body_sections)
  out = f"+++\n{toml_out}\n+++\n"
  if body_text:
    out += f"\n{body_text}\n"
  return unicodedata.normalize("NFC", out)
