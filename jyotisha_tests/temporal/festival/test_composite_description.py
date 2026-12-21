"""Festivals whose description jyotisha composes from two rules (aGgArakI~ and ravivAra- caturthI,
alabhyam amAvAsyA): each rule's verses must stay on lines of their own. Rules read from adyatithi's
Markdown have no newline at the end of their shlokas (TOML's had one), so plain concatenation ran
the last verse of one rule into the first of the next."""
from jyotisha.panchaanga.temporal import festival


class _Rule:
  def __init__(self, shlokas):
    self.shlokas = shlokas

  def get_description_dict(self, script):
    return {"detailed": "", "references": "", "shlokas": self.shlokas, "url": ""}


def test_join_lines():
  assert festival._join_lines("a॥", "b॥") == "a॥  \nb॥"
  assert festival._join_lines("a॥\n", "b॥") == "a॥\nb॥"  # as it came from TOML: unchanged
  assert festival._join_lines("", "b॥") == "b॥"
  assert festival._join_lines("a॥", "") == "a॥"


def test_chaturthi_verses_on_separate_lines():
  rules = {"gajAnana-saGkaTahara-caturthI": _Rule("gaNAdhipa॥ (bhaviSyapurANam)"),
           "aGgArakI~caturthI": _Rule("amAvAsyA tu sOmena॥")}
  desc = festival.handle_chaturthi("aGgArakI~gajAnana-saGkaTahara-caturthI", rules, "devanagari", None)
  assert desc["shlokas"] == "gaNAdhipa॥ (bhaviSyapurANam)  \namAvAsyA tu sOmena॥"


def test_amavasya_verses_on_separate_lines():
  rules = {"sOmavatI-amAvAsyA": _Rule("sOma॥"), "amAvAsyA": _Rule("darza॥")}
  desc = festival.handle_amavasya("sarva-amAvAsyA~(alabhyam–sOmavatI)", rules, "devanagari", None)
  assert desc["shlokas"] == "sOma॥  \ndarza॥"
