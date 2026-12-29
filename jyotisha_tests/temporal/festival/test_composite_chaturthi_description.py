"""A saGkaTahara caturthI on a Tuesday (aGgArakI~) or a Sunday (ravivAra-): its description string
(get_description, used by the Markdown and ICS writers) is the month's caturthI followed by what
aGgArakI~caturthI or ravivAra-caturthI adds, as the description dict (handle_chaturthi) has it. It
used to drop the aGgArakI~caturthI text, and to have no description at all on a Sunday."""
import pytest

from jyotisha.panchaanga.temporal import festival
from jyotisha.panchaanga.temporal.festival import FestivalInstance

BASE = "gajAnana-mahAgaNapati-saGkaTahara-caturthI-vratam"


class _Rule:
  def __init__(self, text):
    self.text = text

  def get_description_string(self, script, include_url=False, include_images=False, include_shlokas=False,
                             is_brief=False, truncate=False, header_md="#####"):
    return "%s (shlokas=%s, truncate=%s)\n\n" % (self.text, include_shlokas, truncate)


RULES = {BASE: _Rule("month"), "aGgArakI~caturthI": _Rule("tuesday"), "ravivAra-caturthI": _Rule("sunday")}


def describe(fest_id, rules=RULES, truncate=False):
  return festival.get_description(FestivalInstance(name=fest_id), rules, "devanagari", truncate=truncate)


@pytest.mark.parametrize("prefix,extra", [("aGgArakI~", "tuesday"), ("ravivAra-", "sunday")])
def test_month_then_weekday(prefix, extra):
  assert describe(prefix + BASE) == ("month (shlokas=True, truncate=False)\n\n"
                                     "%s (shlokas=True, truncate=False)\n\n" % extra)


def test_truncate_passed_on():
  assert describe("ravivAra-" + BASE, truncate=True).count("truncate=True") == 2


def test_plain_caturthi_unchanged():
  assert describe(BASE) == "month (shlokas=True, truncate=False)\n\n"


def test_weekday_rule_missing():
  rules = {BASE: _Rule("month")}
  assert describe("ravivAra-" + BASE, rules) == "month (shlokas=True, truncate=False)\n\n"


def test_parts_start_paragraphs():
  rules = dict(RULES, **{BASE: type("R", (), {"get_description_string": lambda self, **kw: "month"})()})
  assert describe("aGgArakI~" + BASE, rules).startswith("month\n\ntuesday")
