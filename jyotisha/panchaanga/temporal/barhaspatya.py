"""Bārhaspatya (Jupiter-cycle, northern) samvatsara computation.

Implements the siddhantic rules from Sewell & Dikshit, "The Hindu Calendar",
Art. 59 (rules a–d: Surya-Siddhanta without/with bija, Arya-Siddhanta,
Brihatsamhita), with kṣaya (expunction) handling per Art. 54 and the Art. 55
coupling convention: a solar year is labelled by the samvatsara current at
its (apparent) Meṣa-saṅkrānti, even if another one begins during the year.

Background: a Bārhaspatya samvatsara (~361.03 days of Jupiter's mean motion
through one rāśi) is shorter than the solar year (~365.25 days). Roughly once
every 85–86 solar years two samvatsaras begin in one solar year; the first is
then "expunged" (kṣaya) and never labels a year. Southern almanacs dropped
the expunction after Śaka 828/831 (~905–908 CE) and simply cycle the 60 names
(see DailyPanchaanga.get_samvatsara); this module computes the unbroken
northern (Jupiter-based) reckoning, which is what matters for deciphering
inscriptions (cf. https://github.com/jyotisham/jyotisha/issues/83).

Conventions used here (following Sewell & Dikshit):
- Years are counted by EXPIRED Śaka of the solar year: the solar year whose
  Meṣa-saṅkrānti falls in Gregorian year Y has S = Y − 78 (e.g. Meṣa 311 CE
  → S = 233, Meṣa 2026 CE → S = 1948). This is exactly what
  DailyPanchaanga.get_year_number(SIDEREAL_SOLAR_MONTH_DIR, ERA_SHAKA)
  returns. The expired Kali year is K = S + 3179.
- Samvatsara indices are 1-based from Prabhava (= 1) to Kṣaya (= 60).
- "auto" siddhanta follows Sewell Table I: Surya-Siddhanta without bija up
  to (solar years beginning in) AD 1500, with bija from AD 1501 (S >= 1423).
"""

import logging
from functools import lru_cache

from jyotisha.panchaanga.temporal import ephemeris
from jyotisha.panchaanga.temporal.body import Graha
from jyotisha.panchaanga.temporal.zodiac import AngaSpanFinder
from jyotisha.panchaanga.temporal.zodiac.angas import AngaType


SIDDHANTA_SURYA = "surya"
SIDDHANTA_SURYA_BIJA = "surya_bija"
SIDDHANTA_ARYA = "arya"
SIDDHANTA_BRIHATSAMHITA = "brihatsamhita"
SIDDHANTAS = (SIDDHANTA_SURYA, SIDDHANTA_SURYA_BIJA, SIDDHANTA_ARYA, SIDDHANTA_BRIHATSAMHITA)

# Solar years with expired Śaka S >= this use the bija-corrected Surya rule
# (Sewell Table I: without bija up to AD 1500, with bija from AD 1501).
BIJA_CUTOFF_SAKA = 1423

# Mean Bārhaspatya samvatsara length in days (Surya-Siddhanta, Art. 54).
# Used only to split the inter-transition window when reporting which
# samvatsara is astronomically current on a date inside a kṣaya year; the
# year label, kṣaya flag and transition moments do not depend on it.
JOVIAN_YEAR_DAYS = 361.026721

# Per-siddhanta rule parameters. Kali-based rules share the form
#   Q, R = divmod(K * mult + add, div); index = (Q + K + 27) % 60 (0 → 60);
# the Brihatsamhita rule uses expired Śaka S instead:
#   Q, R = divmod(S * mult + add, div); index = (Q + S + 1) % 60 (0 → 60).
# end_corr_* is added to (div - R) * 361 / div days to get the samvatsara's
# end after the (apparent) Meṣa-saṅkrānti.
_RULES = {
  # Rule (a): Surya-Siddhanta without bija.
  SIDDHANTA_SURYA: {
    "base": "kali", "mult": 211, "add": -108, "div": 18000,
    "end_corr_days": 0, "end_corr_ghatikas": 0, "end_corr_palas": 15,
  },
  # Rule (c): Surya-Siddhanta with bija (years after ~1500 AD).
  SIDDHANTA_SURYA_BIJA: {
    "base": "kali", "mult": 117, "add": -60, "div": 10000,
    "end_corr_days": 0, "end_corr_ghatikas": 0, "end_corr_palas": 15,
  },
  # Rule (b): Arya-Siddhanta (also the Jyotishatattva/Sripati rule).
  SIDDHANTA_ARYA: {
    "base": "kali", "mult": 22, "add": -11, "div": 1875,
    "end_corr_days": 0, "end_corr_ghatikas": 1, "end_corr_palas": 45,
  },
  # Rule (d): Brihatsamhita (expired Śaka S as the base).
  SIDDHANTA_BRIHATSAMHITA: {
    "base": "saka", "mult": 44, "add": 8589, "div": 3750,
    "end_corr_days": 0, "end_corr_ghatikas": 0, "end_corr_palas": 0,
  },
}


def resolve_siddhanta(siddhanta, expired_saka):
  """Resolve "auto" to surya/surya_bija by era; validate explicit names."""
  if siddhanta is None:
    siddhanta = "auto"
  siddhanta = str(siddhanta).strip().lower()
  if siddhanta == "auto":
    return SIDDHANTA_SURYA_BIJA if expired_saka >= BIJA_CUTOFF_SAKA else SIDDHANTA_SURYA
  if siddhanta not in _RULES:
    raise ValueError(f"Unknown siddhanta {siddhanta!r}. Use one of {('auto',) + SIDDHANTAS}.")
  return siddhanta


def _quotient_remainder(expired_saka, siddhanta):
  rule = _RULES[siddhanta]
  if rule["base"] == "kali":
    year_number = expired_saka + 3179
  else:
    year_number = expired_saka
  quotient, remainder = divmod(year_number * rule["mult"] + rule["add"], rule["div"])
  return quotient, remainder, year_number


def samvatsara_index(expired_saka, siddhanta="auto"):
  """1-based Bārhaspatya samvatsara index current at the solar year's Meṣa-saṅkrānti.

  This is the Art. 55 year label: it already skips kṣaya (expunged)
  samvatsaras, since consecutive solar years differ by +2 (mod 60) across an
  expunction instead of the usual +1.
  """
  siddhanta = resolve_siddhanta(siddhanta, expired_saka)
  rule = _RULES[siddhanta]
  quotient, _, year_number = _quotient_remainder(expired_saka, siddhanta)
  if rule["base"] == "kali":
    total = quotient + year_number + 27
  else:
    total = quotient + year_number + 1
  index = total % 60
  return 60 if index == 0 else index


def end_offset_after_meshasankranti(expired_saka, siddhanta="auto"):
  """Time from the year's (apparent) Meṣa-saṅkrānti to the end of the current samvatsara.

  Returns {"days", "ghatikas", "palas", "total_days"} with days/ghatikas as
  ints and palas/total_days as floats (1 day = 60 ghaṭikās = 3600 palas).
  """
  siddhanta = resolve_siddhanta(siddhanta, expired_saka)
  rule = _RULES[siddhanta]
  _, remainder, _ = _quotient_remainder(expired_saka, siddhanta)
  total_days = (rule["div"] - remainder) * 361.0 / rule["div"]
  total_days += rule["end_corr_days"] + rule["end_corr_ghatikas"] / 60.0 + rule["end_corr_palas"] / 3600.0
  days = int(total_days)
  rem_ghatikas = (total_days - days) * 60.0
  ghatikas = int(rem_ghatikas)
  palas = (rem_ghatikas - ghatikas) * 60.0
  return {"days": days, "ghatikas": ghatikas, "palas": palas, "total_days": total_days}


def kshaya_in_solar_year(expired_saka, siddhanta="auto"):
  """Index (1..60) of the samvatsara expunged in this solar year, else None.

  Per Art. 54, when two samvatsaras begin during one solar year the first is
  expunged. Equivalently, the label jumps by +2 (mod 60) across the next
  Meṣa-saṅkrānti instead of the usual +1.
  """
  siddhanta = resolve_siddhanta(siddhanta, expired_saka)
  index = samvatsara_index(expired_saka, siddhanta=siddhanta)
  next_index = samvatsara_index(expired_saka + 1, siddhanta=siddhanta)
  if (next_index - index) % 60 == 2:
    return index % 60 + 1
  return None


@lru_cache(maxsize=None)
def get_meshasankranti_jd(gregorian_year, ayanaamsha_id):
  """Julian Day of the apparent Meṣa-saṅkrānti (true-Sun sidereal ingress into Meṣa).

  Searches March 1 – May 15 of the given proleptic Gregorian year.
  """
  jd_start = ephemeris.gregorian_to_jd(gregorian_year, 3, 1, 0.0)
  jd_end = ephemeris.gregorian_to_jd(gregorian_year, 5, 15, 0.0)
  finder = AngaSpanFinder.get_cached(ayanaamsha_id=ayanaamsha_id, anga_type=AngaType.GRAHA_RASHI[Graha.SUN])
  span = finder.find(jd1=jd_start, jd2=jd_end, target_anga_id=1)
  if span is None or span.jd_start is None:
    raise ValueError(f"Could not find Meṣa-saṅkrānti in {gregorian_year} (ayanaamsha {ayanaamsha_id}).")
  return span.jd_start


def analyse_solar_year(expired_saka, siddhanta="auto", mesha_jd=None, date_jd=None,
                       ayanaamsha_id=None):
  """Full Bārhaspatya picture of one solar year (pure arithmetic + optional JDs).

  :param expired_saka: expired Śaka of the solar year (= repo Saka year number).
  :param mesha_jd: JD of this year's Meṣa-saṅkrānti (apparent). If None and
    ayanaamsha_id is given, it is computed; transition/current fields are
    None without it.
  :return: dict with keys index, siddhanta, expired_saka, solar_year_start_jd,
    ends_after_meshasankranti (dict), transition_jd, next_index, kshaya (bool),
    expunged_index (or None), current_index (or None when date_jd is None).
  """
  siddhanta = resolve_siddhanta(siddhanta, expired_saka)
  index = samvatsara_index(expired_saka, siddhanta=siddhanta)
  end_offset = end_offset_after_meshasankranti(expired_saka, siddhanta=siddhanta)
  if mesha_jd is None and ayanaamsha_id is not None:
    mesha_jd = get_meshasankranti_jd(expired_saka + 78, ayanaamsha_id)
  transition_jd = None if mesha_jd is None else mesha_jd + end_offset["total_days"]
  next_index = index % 60 + 1
  expunged_index = kshaya_in_solar_year(expired_saka, siddhanta=siddhanta)
  current_index = None
  if date_jd is not None and transition_jd is not None:
    if date_jd < transition_jd:
      current_index = index
    else:
      # The next samvatsara runs transition_jd .. transition_jd + ~1 Jovian
      # year; in a kṣaya year its tail belongs to the following one.
      split_jd = transition_jd + JOVIAN_YEAR_DAYS
      if expunged_index is not None and date_jd >= split_jd:
        current_index = expunged_index % 60 + 1
      else:
        current_index = next_index
  return {
    "index": index,
    "siddhanta": siddhanta,
    "expired_saka": expired_saka,
    "solar_year_start_jd": mesha_jd,
    "ends_after_meshasankranti": end_offset,
    "transition_jd": transition_jd,
    "next_index": next_index,
    "kshaya": expunged_index is not None,
    "expunged_index": expunged_index,
    "current_index": current_index,
  }
