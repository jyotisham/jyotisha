from pprint import pprint

from sanskrit_data import collection_helper

from jyotisha.panchaanga.temporal.festival import rules


def test_rules_dicts():
  rule_set = rules.RulesCollection.get_cached(repos_tuple=rules.rule_repos)
  pprint(rule_set)
  assert 'pUrNimA~vratam' in rule_set.tree[rules.RulesRepo.LUNAR_MONTH_DIR][rules.RulesRepo.TITHI_DIR]["00"]["15"]


def test_get_url():
  rule_set = rules.RulesCollection.get_cached(repos_tuple=rules.rule_repos)
  assert rule_set.tree[rules.RulesRepo.GREGORIAN_MONTH_DIR][rules.RulesRepo.DAY_DIR]["02"]["09"]["proklas-janma"][collection_helper.LEAVES_KEY][0].get_url() == "https://jyotisham.github.io/adyatithi/mahApuruSha/general-indic-tropical/julian/day/02/08/proklas-janma/"
  assert rule_set.name_to_rule["AgrayaNa~hOmaH~draviDadeshe~4"].get_url() == "https://jyotisham.github.io/adyatithi/gRhya/general/sidereal_solar_month/tithi/08/30/AgrayaNa~hOmaH~draviDadeshe~4/"
  assert rule_set.name_to_rule["manvAdiH~(cAkSuSaH~[6])"].get_url() == "https://jyotisham.github.io/adyatithi/time_focus/manvAdiH/lunar_month/tithi/10/11/manvAdiH~cAkSuSaH~6/"
  assert rule_set.name_to_rule["kArttika-prathamA~mahAbhAratE"].get_url() == "https://jyotisham.github.io/adyatithi/itihAsa/mahAbhAratam/intersections/kArttika-prathamA~mahAbhAratE/"

  # Also verify legacy GitHub blob base_url (e.g. from precomputed JSONs) resolves to the site URL.
  legacy_repo = rules.RulesRepo(name="gRhya/general", base_url="https://github.com/jyotisham/adyatithi/blob/content")
  legacy_rule = rules.HinduCalendarEvent(id="AgrayaNa~hOmaH~draviDadeshe~4")
  legacy_rule.repo = legacy_repo
  legacy_rule.timing = rules.HinduCalendarEventTiming()
  legacy_rule.timing.month_type = "sidereal_solar_month"
  legacy_rule.timing.month_number = 8
  legacy_rule.timing.anga_type = "tithi"
  legacy_rule.timing.anga_number = 30
  assert legacy_rule.get_url() == "https://jyotisham.github.io/adyatithi/gRhya/general/sidereal_solar_month/tithi/08/30/AgrayaNa~hOmaH~draviDadeshe~4/"


def test_md_roundtrip_preserves_rule(tmp_path):
  from jyotisha.panchaanga.temporal.festival.rules import md_io

  event = rules.HinduCalendarEvent(id="test-event~1")
  event.tags = ["CommonFestivals", "RareDays"]
  event.default_to_none = True
  event.timing = rules.HinduCalendarEventTiming()
  event.timing.month_type = "lunar_month"
  event.timing.month_number = 6
  event.timing.anga_type = "tithi"
  event.timing.anga_number = 4
  event.timing.kaala = "मध्याह्नः"
  event.names = {"sa": ["परीक्षा-पर्व"]}
  event.description = {
    "en": "Intro text with `saMskRta`.\n\n## Details\nBody text.",
    "sa": "विवरणम्।",
  }
  event.shlokas = "प्रथमः पादः।\nद्वितीयः पादः॥१॥\n---पुराणे"
  event.references_primary = ["Bhavishya Purana 1.2"]
  event.references_secondary = ["Smriti Kaustubha"]

  md_path = tmp_path / "test-event~1.md"
  event.dump_to_file(str(md_path))
  text = md_path.read_text(encoding="utf-8")
  assert 'title = "परीक्षा-पर्व"' in text
  assert "## Timing\n" in text
  assert "## Description (en)\n" in text
  assert "### Details\n" in text
  assert "## Description (sa)\n" in text
  assert "## Shlokas\nप्रथमः पादः।  \n" in text
  assert "## References\n### Primary\n- Bhavishya Purana 1.2" in text
  assert md_io.is_festival_markdown(text)

  reloaded = rules.HinduCalendarEvent.read_from_file(str(md_path))
  assert reloaded.to_json_map() == event.to_json_map()


def test_md_hugo_titles_devanagari():
  from jyotisha.panchaanga.temporal.festival.rules import md_io

  pushkara = rules.HinduCalendarEvent(id="bhadrA-puSkara-viSeSaH")
  assert 'title = "भद्रा-पुष्कर-विशेषः"' in md_io.format_festival_markdown(pushkara)

  combo = rules.HinduCalendarEvent(id="sindhu__brahmaputra-puSkara-viSeSaH")
  assert 'title = "सिन्धु/ब्रह्मपुत्र-पुष्कर-विशेषः"' in md_io.format_festival_markdown(combo)

  ta_ev = rules.HinduCalendarEvent(id="ADi~veLLikkizhamai")
  ta_ev.names = {"ta": ["ADi~veLLikkizhamai"]}
  assert 'title = "आडि-वॆळ्ळिक्किऴमै"' in md_io.format_festival_markdown(ta_ev)


def test_adyatithi_structure():
  import os
  from jyotisha.panchaanga.temporal import festival
  from jyotisha.panchaanga.temporal.festival.rules import md_io

  data_dir = os.path.join(os.path.dirname(festival.__file__), "data")
  assert os.path.isdir(data_dir), f"Missing festival data directory: {data_dir}"
  issues = md_io.validate_festival_tree(data_dir)
  assert issues == [], "Festival Markdown structure violations:\n" + "\n".join(issues[:30])


def test_validate_festival_tree_catches_violations(tmp_path):
  from jyotisha.panchaanga.temporal.festival.rules import md_io

  (tmp_path / "_index.md").write_text('+++\ntitle = "+अद्यतिथिः"\n+++\n', encoding="utf-8")
  sub = tmp_path / "hybrid"
  sub.mkdir()
  (sub / "_index.md").write_text('+++\ntitle = "+special-tithis"\n+++\n', encoding="utf-8")
  (sub / "bad.md").write_text(
    '+++\ntitle = "bad-id"\nid = "bad-id"\njsonClass = "HinduCalendarEvent"\n+++\n\n'
    "Stray preamble.\n\n"
    "## Description\nUn-tagged language.\n",
    encoding="utf-8",
  )
  issues = md_io.validate_festival_tree(tmp_path)
  joined = "\n".join(issues)
  assert "hybrid/_index.md" in joined
  assert "event title 'bad-id' must contain Devanagari" in joined
  assert "unexpected preamble" in joined
  assert "unexpected H2 section 'Description'" in joined


def test_md_roundtrip_all_loaded_rules(tmp_path):
  import unicodedata

  rule_set = rules.RulesCollection.get_cached(repos_tuple=rules.rule_repos, julian_handling=None)

  def _norm(val):
    if isinstance(val, dict):
      out = {}
      for k, v in val.items():
        if k in ("path_actual", "repo"):
          continue
        nv = _norm(v)
        if k == "shlokas" and nv == "":
          nv = None
        if nv is not None and nv != {}:
          out[k] = nv
      return out
    if isinstance(val, list):
      return [_norm(x) for x in val]
    if isinstance(val, str):
      return unicodedata.normalize("NFC", "\n".join(line.strip() for line in val.strip().splitlines()))
    return val

  for idx, rule in enumerate(rule_set.name_to_rule.values()):
    md_path = tmp_path / f"rule_{idx}.md"
    rule.dump_to_file(str(md_path))
    reloaded = rules.HinduCalendarEvent.read_from_file(str(md_path))
    assert _norm(reloaded.to_json_map()) == _norm(rule.to_json_map()), f"Round-trip mismatch for {rule.id}"


def test_xatra_later_references_and_paths():
  """Every mahApuruSha/xatra-later event must carry verified References and a
  timing-consistent path/id (no duplicate ids, no stale redirect/blog URLs)."""
  import os
  import re
  from pathlib import Path

  from jyotisha.panchaanga.temporal import festival

  data_dir = os.path.join(
    os.path.dirname(festival.__file__), "data", "mahApuruSha", "xatra-later")
  assert os.path.isdir(data_dir), f"Missing xatra-later data directory: {data_dir}"

  md_files = sorted(
    p for p in Path(data_dir).rglob("*.md") if p.name != "_index.md")
  assert len(md_files) >= 354, f"Expected at least 354 xatra-later events, found {len(md_files)}"

  seen_ids = {}
  problems = []
  url_pat = re.compile(r"\[[^\]]+\]\((https?://[^()\s]+(?:\([^()\s]+\))?)\)")
  for path in md_files:
    rel = str(path.relative_to(data_dir))
    try:
      event = rules.HinduCalendarEvent.read_from_file(str(path))
    except Exception as exc:
      problems.append(f"{rel}: failed to parse: {exc}")
      continue
    seen_ids.setdefault(event.id, []).append(rel)
    if not (event.references_primary or event.references_secondary):
      problems.append(f"{rel}: missing ## References")
    expected = "%s/%s/%02d/%02d/%s.md" % (
      event.timing.month_type, event.timing.anga_type,
      event.timing.month_number, event.timing.anga_number, event.id)
    if rel != expected:
      problems.append(f"{rel}: path != timing (expected {expected})")
    for item in (event.references_primary or []) + (event.references_secondary or []):
      if item.count("`") % 2 != 0:
        problems.append(f"{rel}: unbalanced backticks in reference: {item[:80]!r}")
      for url in url_pat.findall(item):
        if "vertexaisearch" in url or "twitter.com" in url:
          problems.append(f"{rel}: disallowed URL in reference: {url}")
  for eid, rels in sorted(seen_ids.items()):
    if len(rels) > 1:
      problems.append(f"duplicate id {eid!r} in {rels}")
  assert problems == [], "xatra-later reference/path violations:\n" + "\n".join(problems[:40])
