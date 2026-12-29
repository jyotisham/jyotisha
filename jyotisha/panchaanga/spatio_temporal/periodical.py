import copy
import logging
import sys
from collections import defaultdict
from typing import Dict

import methodtools
import regex
from timebudget import timebudget

from jyotisha.panchaanga.spatio_temporal import daily
from jyotisha.panchaanga.temporal import time, set_constants, ComputationSystem, AngaType, era
from jyotisha.panchaanga.temporal.festival import FestivalInstance
from jyotisha.panchaanga.temporal.festival import nirnaya
from jyotisha.panchaanga.temporal.festival.applier import tithi_festival, ecliptic, solar, vaara, rule_repo_based, \
  FestivalAssigner
from jyotisha import rust_client
from jyotisha.panchaanga.temporal.interval import Interval
from jyotisha.panchaanga.temporal.time import Date, Timezone
from jyotisha.panchaanga.temporal.tithi import ShraaddhaTithiAssigner
from jyotisha.panchaanga.temporal.zodiac.angas import Tithi
from jyotisha.util import default_if_none
from sanskrit_data import collection_helper
from sanskrit_data.schema import common

timebudget.set_quiet(True)  # don't show measurements as they happen
# timebudget.report_at_exit()  # Generate report when the program exits

set_constants()


class Panchaanga(common.JsonObject):
  """This class enables the construction of a panchaanga for arbitrary periods, with festival_id_to_instance.
  
    Generally, which days is a given festival associated with (esp pre-sunrise events)? We follow the same conventions as the adyatithi repo.
    """
  LATEST_VERSION = "0.0.7"  # 0.0.5: Saturday durmuhurtas corrected; 0.0.6: Rahu/Ketu by the mean node; 0.0.7: astropy ephemeris backend replaces Swiss Ephemeris. Older caches are recomputed

  def __init__(self, city, start_date, end_date, year_type = None, computation_system: ComputationSystem = None, recompute_festivals=True):
    """Constructor for the panchaanga.
        """
    super(Panchaanga, self).__init__()
    self.version = Panchaanga.LATEST_VERSION
    self.city = city
    self.start_date = Date(*([int(x) for x in start_date.split('-')])) if isinstance(start_date, str) else start_date
    self.start_date.set_time_to_day_start()
    self.end_date = Date(*([int(x) for x in end_date.split('-')])) if isinstance(end_date, str) else end_date
    self.end_date.set_time_to_day_start()
    self.year_type = year_type

    self.computation_system = default_if_none(computation_system, ComputationSystem.DEFAULT)

    self.jd_start = time.utc_gregorian_to_jd(self.start_date)
    self.jd_end = time.utc_gregorian_to_jd(self.end_date)

    self.duration = int(self.jd_end - self.jd_start) + 1

    # For accurate festival assignment, we sometimes need panchaanga information about succeeding or preceding days. 
    # For example, consider a festival to be selebrated during naxatra 27 in solar sideral month 9. If naxatra 27 occurs twice in sidereal_solar_month 9 (gap of 27+ daus), the latter occurence is to be selected - the former day will not get a festival. 
    self.duration_posterior_padding = int(self.duration + 30)
    self.duration_prior_padding = 2

    self.weekday_start = time.get_weekday(self.jd_start)

    self.festival_id_to_days = defaultdict(set, {})
    self.compute_angas(compute_lagnas=self.computation_system.festival_options.lagnas)
    if not self.computation_system.festival_options.no_fests and recompute_festivals:
      self.update_festival_details()

  @timebudget
  def compute_angas(self, compute_lagnas=True):
    """Compute the entire panchaanga
    """

    # INITIALISE VARIABLES
    self.date_str_to_panchaanga: Dict[str, daily.DailyPanchaanga] = {}


    #############################################################
    # Compute all parameters -- sun/moon latitude/longitude etc #
    #############################################################

    for d in range(-self.duration_prior_padding, self.duration_posterior_padding - 1):
      # The below block is temporary code to make the transition seamless.
      date_d = time.jd_to_utc_gregorian(self.jd_start + d)
      date_d.set_time_to_day_start()
      previous_daily_panchaanga = self.date_str_to_panchaanga.get(date_d.offset_date(days=-1).get_date_str(), None)
      daily_panchaanga = daily.DailyPanchaanga(city=self.city, date=date_d,
                                               computation_system=self.computation_system,
                                               previous_day_panchaanga=previous_daily_panchaanga)
      if compute_lagnas:
        daily_panchaanga.get_lagna_data()
      self.date_str_to_panchaanga[date_d.get_date_str()] = daily_panchaanga

  @methodtools.lru_cache(maxsize=10)
  def daily_panchaangas_sorted(self, skip_padding_days=False):
    if not skip_padding_days:
      return sorted(self.date_str_to_panchaanga.values())
    else:
      full_list = sorted(self.date_str_to_panchaanga.values())
      return [x for x in full_list if self.start_date <= x.date and x.date <= self.end_date]

  def daily_panchaanga_for_jd(self, jd):
    date = self.city.get_timezone_obj().julian_day_to_local_time(julian_day=jd)
    return self.daily_panchaanga_for_date(date=date)

  def daily_panchaanga_for_date(self, date):
    return self.date_str_to_panchaanga.get(date.get_date_str(), None)

  def pre_sunset_daily_panchaanga_for_jd(self, jd):
    panchaanga = self.daily_panchaanga_for_jd(jd=jd)
    if panchaanga is None:
      return None
    elif panchaanga.jd_sunset >= jd:
      return panchaanga
    else:
      return self.daily_panchaanga_for_date(date=panchaanga.date + 1)

  def post_sunrise_daily_panchaanga_for_jd(self, jd):
    panchaanga = self.daily_panchaanga_for_jd(jd=jd)
    if panchaanga is None:
      return None
    elif panchaanga.jd_sunrise <= jd:
      return panchaanga
    else:
      return self.daily_panchaanga_for_date(date=panchaanga.date - 1)

  def get_interval_anga_spans(self, date, interval_id, anga_type):
    dp = self.daily_panchaanga_for_date(date)
    (anga_spans, _) = dp.get_interval_anga_spans(interval_id=interval_id, anga_type=anga_type)
    anga_spans = copy.deepcopy(anga_spans)

    if anga_type == AngaType.TITHI:
      for span in anga_spans:
        if span.anga.index in (1, 2):
          # The below is necessary because tithi 1 or 2 may start after sunrise.
          dp_next = self.daily_panchaanga_for_date(date + 1)
          # Lunar month below may be incorrect (adhika mAsa complication) if dp_next is not available (eg when the next day is beyond this panchaanga duration). Downstream code should be aware of that case.
          month = dp_next.lunar_date.month if dp_next is not None else dp.lunar_date.month + 1
          span.anga = Tithi.from_anga(anga=span.anga, month=month)
        else:
          span.anga = Tithi.from_anga(anga=span.anga, month=dp.lunar_date.month)

    return anga_spans

  def clear_padding_day_festivals(self):
    """Festival assignments for padding days are not trustworthy - since one would need to look-ahead or before into further days for accurate festival assignment. They were computed only to ensure accurate computation of the core days in this panchaanga. To avoid misleading, we ought to clear festivals provisionally assigned to the padding days."""
    daily_panchaangas = self.daily_panchaangas_sorted()
    for dp in daily_panchaangas[:self.duration_prior_padding]:
      self.delete_festivals_on_date(date=dp.date)
    for dp in daily_panchaangas[self.duration_prior_padding + self.duration:]:
      self.delete_festivals_on_date(date=dp.date)

  def _assign_vaara_festivals(self):
    """Vaara assigner, delegated to jyotishar when JYOTISHA_USE_RUST=1
    (see jyotisha/rust_client.py); pure-Python VaraFestivalAssigner
    otherwise / on any Rust failure.  The Rust side receives the
    mahAzivarAtriH dates already assigned by the tithi assigner as
    seeds, exactly what assign_vishesha_mahashivaratri consumes."""
    client = rust_client.get_client()
    if client is None:
      vaara.VaraFestivalAssigner(panchaanga=self).assign_all()
      return
    try:
      self._assign_vaara_via_rust(client)
    except rust_client.RustError as exc:
      logging.warning("jyotishar vaara assignment failed (%s); retrying in Python.", exc)
      vaara.VaraFestivalAssigner(panchaanga=self).assign_all()
    except Exception as exc:
      rust_client.disable(exc)
      vaara.VaraFestivalAssigner(panchaanga=self).assign_all()

  def _rust_common_params(self, seed_fest_id=None):
    """Shared jyotishar range-request parameters for this panchaanga."""
    cs = self.computation_system
    assigner_name = str(getattr(cs, "lunar_month_assigner_type", "")).upper()
    if "PURNIMANTA" in assigner_name:
      lunar = "purnimanta"
    elif "FULL_MOON" in assigner_name:
      lunar = "full_moon"
    elif "SOLSTICE" in assigner_name:
      lunar = "solstice"  # not yet ported in Rust -> RustError -> Python fallback
    else:
      lunar = "amaanta"
    aya_name = str(getattr(cs, "ayanaamsha_id", "")).upper()
    if "RASHTRIYA" in aya_name:
      ayanamsha = "lahiri"
    elif "ASHVINI" in aya_name:
      ayanamsha = "ashvini"
    elif "VERNAL" in aya_name or "EQUINOX" in aya_name:
      ayanamsha = "none"
    else:
      ayanamsha = "chitra"
    first_daily = self.date_str_to_panchaanga[self.start_date.get_date_str()]
    tz_offset = Timezone(self.city.timezone).get_timezone_offset_hours_from_jd(first_daily.julian_day_start)
    seed_festivals = {}
    if isinstance(seed_fest_id, dict):
      seed_festivals = seed_fest_id
    elif seed_fest_id:
      for fest_date in self.festival_id_to_days.get(seed_fest_id, []):
        seed_festivals.setdefault(fest_date.get_date_str(), []).append(seed_fest_id)
    rules_dirs = []
    for repo in (self.computation_system.festival_options.repos or []):
      try:
        repo_path = repo.get_path()
      except Exception:
        continue
      if repo_path and repo_path not in rules_dirs:
        rules_dirs.append(repo_path)
    return dict(
      start_str=self.start_date.get_date_str(),
      end_str=self.end_date.get_date_str(),
      lat=self.city.latitude, lon=self.city.longitude, tz_offset=tz_offset,
      ayanamsha=ayanamsha, lunar=lunar,
      rules_dir=rules_dirs, seed_festivals=seed_festivals)

  def _apply_rust_festivals(self, festivals_map, renamed_original, deleted=()):
    """Apply a jyotishar festivals map to this panchaanga.
    `renamed_original(fest_id)` returns the seeded festival id that a
    renamed replacement supersedes on that date (to be deleted first),
    or None.  Everything is materialised before any mutation, so a
    failure cannot leave a half-assigned set behind."""
    excluded_id_pattern = self.computation_system.festival_options.get_fest_id_pattern_excluded()
    to_add = []
    to_delete = []  # (original_fest_id, date)
    for date_str, id_to_interval in festivals_map.items():
      date = Date(*[int(x) for x in date_str.split("-")])
      for fest_id, (jd_start, jd_end) in id_to_interval.items():
        if excluded_id_pattern.fullmatch(fest_id):
          continue
        original_id = renamed_original(fest_id)
        if original_id:
          to_delete.append((original_id, date))
        interval = Interval(jd_start=jd_start, jd_end=jd_end) if (jd_start is not None or jd_end is not None) else None
        to_add.append((FestivalInstance(name=fest_id, interval=interval), date))
    for deleted_date_str, deleted_id in deleted:
      to_delete.append((deleted_id, Date(*[int(x) for x in deleted_date_str.split("-")])))
    for original_id, date in to_delete:
      daily_p = self.date_str_to_panchaanga.get(date.get_date_str())
      if daily_p is not None and original_id in daily_p.festival_id_to_instance:
        self.delete_festival_date(fest_id=original_id, date=date)
    for festival_instance, date in to_add:
      self.add_festival_instance(festival_instance=festival_instance, date=date)

  def _assign_vaara_via_rust(self, client):
    resp = client.range(festivals=True, **self._rust_common_params(seed_fest_id="mahAzivarAtriH"))
    # The Rust vishesha-mahashivaratri logic deletes the plain
    # mahAzivarAtriH date and re-adds it under a weekday-prefixed id;
    # mirror that deletion on the Python side, where the tithi
    # assigner already placed the original instance.
    def renamed_original(fest_id):
      if fest_id.endswith("mahAzivarAtriH") and fest_id != "mahAzivarAtriH":
        return "mahAzivarAtriH"
      return None
    self._apply_rust_festivals(resp.get("festivals", {}), renamed_original)

  def _assign_rule_lookup_festivals(self, fallback_assigner):
    """Rule-lookup (TOML rules) phase 1, delegated to jyotishar like
    the Vaara/Solar assigners.  Relative festivals stay in Python
    (assign_relative_festivals runs later, after all other assigners)."""
    client = rust_client.get_client()
    if client is None:
      fallback_assigner.apply_festival_from_rules_repos()
      return
    try:
      fo = self.computation_system.festival_options
      julian_handling = "as_gregorian" if "treated" in str(getattr(fo, "julian_handling", "")) else "to_gregorian"
      resp = client.range(
        festivals=False, festivals_solar=False, festivals_rule_lookup=True,
        aparaahna_as_second_half=bool(getattr(fo, "aparaahna_as_second_half", False)),
        prefer_eight_fold_day_division=bool(getattr(fo, "prefer_eight_fold_day_division", False)),
        julian_handling=julian_handling,
        **self._rust_common_params())
      self._apply_rust_festivals(resp.get("festivals", {}), lambda fest_id: None)
    except rust_client.RustError as exc:
      logging.warning("jyotishar rule-lookup failed (%s); retrying in Python.", exc)
      fallback_assigner.apply_festival_from_rules_repos()
    except Exception as exc:
      rust_client.disable(exc)
      fallback_assigner.apply_festival_from_rules_repos()

  def _assign_tithi_festivals(self):
    """Tithi assigner, delegated to jyotishar like the Vaara/Solar ones.
    Seeds are the whole current collection (rule-lookup + ecliptic +
    nirnaya results), exactly what the Python assigner reads; Rust
    returns touched instances plus explicit deletions, and ekadashi
    description instances are rebuilt afterwards by
    TithiFestivalAssigner.upgrade_ekadashi_festival_instances."""
    client = rust_client.get_client()
    if client is None:
      tithi_festival.TithiFestivalAssigner(panchaanga=self).assign_all()
      return
    try:
      fo = self.computation_system.festival_options
      seeds = {}
      for fest_id, fest_days in self.festival_id_to_days.items():
        for fest_date in fest_days:
          seeds.setdefault(fest_date.get_date_str(), []).append(fest_id)
      resp = client.range(
        festivals=False, festivals_solar=False, festivals_tithi=True,
        aparaahna_as_second_half=bool(getattr(fo, "aparaahna_as_second_half", False)),
        prefer_eight_fold_day_division=bool(getattr(fo, "prefer_eight_fold_day_division", False)),
        **self._rust_common_params(seed_fest_id=seeds))
      self._apply_rust_festivals(resp.get("festivals", {}), lambda fest_id: None,
                                  deleted=resp.get("deleted_festivals", []))
      tithi_festival.TithiFestivalAssigner(panchaanga=self).upgrade_ekadashi_festival_instances()
    except rust_client.RustError as exc:
      logging.warning("jyotishar tithi assignment failed (%s); retrying in Python.", exc)
      tithi_festival.TithiFestivalAssigner(panchaanga=self).assign_all()
    except Exception as exc:
      rust_client.disable(exc)
      tithi_festival.TithiFestivalAssigner(panchaanga=self).assign_all()

  def _assign_nirnaya_festivals(self):
    """Nirnaya (upaakarma) assigner, delegated to jyotishar.  Seeds are
    the whole current collection with real intervals (the eclipse-flaw
    check reads interval starts of already-assigned grahaNam
    instances); deletions of pre-existing upakarma ids/companions are
    applied explicitly."""
    def _fallback():
      nirnaya.NirnayaFestivalAssigner(panchaanga=self).assign_all()
    client = rust_client.get_client()
    if client is None:
      _fallback()
      return
    try:
      fo = self.computation_system.festival_options
      seeds = {}
      seed_intervals = {}
      for fid, fest_days in self.festival_id_to_days.items():
        for fest_date in fest_days:
          ds = fest_date.get_date_str()
          seeds.setdefault(ds, []).append(fid)
          inst = self.date_str_to_panchaanga.get(ds, None)
          entry = inst.festival_id_to_instance.get(fid) if inst is not None else None
          if entry is not None and entry.interval is not None:
            seed_intervals.setdefault(ds, {})[fid] = [entry.interval.jd_start, entry.interval.jd_end]
      resp = client.range(
        festivals=False, festivals_solar=False, festivals_nirnaya=True,
        seed_intervals=seed_intervals,
        aparaahna_as_second_half=bool(getattr(fo, "aparaahna_as_second_half", False)),
        prefer_eight_fold_day_division=bool(getattr(fo, "prefer_eight_fold_day_division", False)),
        **self._rust_common_params(seed_fest_id=seeds))
      self._apply_rust_festivals(resp.get("festivals", {}), lambda fest_id: None,
                                  deleted=resp.get("deleted_festivals", []))
    except rust_client.RustError as exc:
      logging.warning("jyotishar nirnaya assignment failed (%s); retrying in Python.", exc)
      _fallback()
    except Exception as exc:
      rust_client.disable(exc)
      _fallback()

  def _assign_ecliptic_festivals(self, post_clear=False):
    """Ecliptic assigner (assign_all phase, or the post-clear
    baalya/maudhya phase), delegated to jyotishar.  Description-bearing
    instances (eclipses, yuddhas, maudhya family, pushkara) are rebuilt
    Python-side from the Rust extras; no excluded-id filtering applies
    on this path, matching the Python assigner."""
    def _fallback():
      if post_clear:
        ecliptic.EclipticFestivalAssigner(panchaanga=self).assign_baalya_vardhakya()
        ecliptic.EclipticFestivalAssigner(panchaanga=self).assign_maudhya()
      else:
        ecliptic.EclipticFestivalAssigner(panchaanga=self).assign_all()
    client = rust_client.get_client()
    if client is None:
      _fallback()
      return
    try:
      fo = self.computation_system.festival_options
      resp = client.range(
        festivals=False, festivals_solar=False,
        festivals_ecliptic=not post_clear,
        festivals_ecliptic_post_clear=post_clear,
        tropical_month_start=getattr(fo, "tropical_month_start", "mAdhava_at_equinox"),
        **self._rust_common_params())
      self._apply_rust_ecliptic_festivals(resp.get("festivals", {}))
    except rust_client.RustError as exc:
      logging.warning("jyotishar ecliptic assignment failed (%s); retrying in Python.", exc)
      _fallback()
    except Exception as exc:
      rust_client.disable(exc)
      _fallback()

  def _apply_rust_ecliptic_festivals(self, festivals_map):
    from indic_transliteration import sanscript
    from jyotisha.panchaanga.temporal import names
    from jyotisha.panchaanga.temporal.body import Graha
    from jyotisha.panchaanga.temporal.festival import (
      PushkaraFestivalInstance, TransitionFestivalInstance,
      eclipse_description, graha_yuddha_description)
    assigner = ecliptic.EclipticFestivalAssigner(panchaanga=self)
    BODY_TO_GRAHA = {
      "sun": Graha.SUN, "moon": Graha.MOON, "mercury": Graha.MERCURY,
      "venus": Graha.VENUS, "mars": Graha.MARS, "jupiter": Graha.JUPITER,
      "saturn": Graha.SATURN, "rahu": Graha.RAHU, "ketu": Graha.KETU,
    }
    hk = sanscript.roman.HK_DRAVIDIAN
    tz = self.city.get_timezone_obj()
    general_yuddha_note, general_yuddha_shlokas = assigner._get_general_graha_yuddha_note(sanscript.DEVANAGARI)
    pushkara_rule = assigner.rules_collection.name_to_rule.get('puSkara-sAmAnya-niyamAH')
    if pushkara_rule is not None:
      _pd = pushkara_rule.get_description_dict(script=sanscript.DEVANAGARI)
      pushkara_general_note, pushkara_shlokas = _pd['detailed'], _pd['shlokas']
      pushkara_references, pushkara_url = _pd['references'], _pd['url']
    else:
      pushkara_general_note = pushkara_shlokas = pushkara_references = pushkara_url = ''
    to_add = []
    for date_str, id_to_entry in festivals_map.items():
      date = Date(*[int(x) for x in date_str.split("-")])
      for fest_id, entry in id_to_entry.items():
        extra = entry.get("extra") if isinstance(entry, dict) else None
        raw_interval = entry["interval"] if isinstance(entry, dict) else entry
        interval = Interval(jd_start=raw_interval[0], jd_end=raw_interval[1])
        if extra is None:
          to_add.append((FestivalInstance(name=fest_id, interval=interval), date))
          continue
        kind = extra["kind"]
        if kind in ("solar_eclipse", "lunar_eclipse"):
          if kind == "solar_eclipse":
            blurb, fields = eclipse_description.solar_eclipse_fields(
              grasta=extra["grasta"], suff=extra["suff"], is_cudamani=extra["is_cudamani"],
              magnitude=extra["magnitude"], retflag=extra["retflag"],
              jd_contact_start=extra["jd_contact_start"], jd_contact_end=extra["jd_contact_end"],
              nakshatra_index=extra["nakshatra_index"], rashi_index=extra["rashi_index"],
              niyama_start_jd=extra["niyama_start_jd"], tz=tz)
            description = assigner._render_eclipse_description('sUrya-grahaNa-varNanam', blurb, fields)
            fest_names = eclipse_description.sanskrit_name(
              luminary_sa='सूर्य', grasta=extra["grasta"], suff=extra["suff"], is_cudamani=extra["is_cudamani"])
          else:
            blurb, fields = eclipse_description.lunar_eclipse_fields(
              grasta=extra["grasta"], suff=extra["suff"], is_cudamani=extra["is_cudamani"],
              magnitude=extra["magnitude"], retflag=extra["retflag"],
              jd_contact_start=extra["jd_contact_start"], jd_contact_end=extra["jd_contact_end"],
              nakshatra_index=extra["nakshatra_index"], rashi_index=extra["rashi_index"],
              niyama_start_jd=extra["niyama_start_jd"], tz=tz)
            description = assigner._render_eclipse_description('candra-grahaNa-varNanam', blurb, fields)
            fest_names = eclipse_description.sanskrit_name(
              luminary_sa='चन्द्र', grasta=extra["grasta"], suff=extra["suff"], is_cudamani=extra["is_cudamani"])
          to_add.append((FestivalInstance(name=fest_id, interval=interval, description=description, names=fest_names), date))
        elif kind == "graha_yuddha":
          details = {}
          for d in extra["details"]:
            details[BODY_TO_GRAHA[d["body"]]] = {
              'longitude': d["longitude"],
              'nakshatra': names.NAMES['NAKSHATRA_NAMES']['sa'][hk][d["nakshatra_index"]],
              'pada': d["pada"],
              'rashi': names.NAMES['RASHI_NAMES']['sa'][hk][d["rashi_index"]],
              'latitude': d["latitude"], 'lat_dir': d["latitude"] and ('S' if d["latitude"] < 0 else 'N') or 'N',
              'speed': d["speed"], 'motion': 'vakra' if d["speed"] < 0 else 'Rju',
              'diameter': d["diameter"], 'diameter_trend': d["diameter_trend"],
              'magnitude': d["magnitude"], 'elongation': d["elongation"], 'elong_dir': d["elong_dir"],
            }
          g1, g2 = BODY_TO_GRAHA[extra["graha1"]], BODY_TO_GRAHA[extra["graha2"]]
          details['separation'] = extra["separation"]
          details['disc_separation'] = extra["disc_separation"]
          details['winner'] = BODY_TO_GRAHA[extra["winner"]]
          details['loser'] = BODY_TO_GRAHA[extra["loser"]]
          description = graha_yuddha_description.describe_graha_yuddha(
            graha1=g1, graha2=g2, details=details,
            general_note=general_yuddha_note, shlokas=general_yuddha_shlokas)
          to_add.append((FestivalInstance(name=fest_id, interval=interval, description=description), date))
        elif kind == "maudhya":
          graha = BODY_TO_GRAHA[extra["graha"]]
          mk = extra["maudhya_kind"]
          jd_event = interval.jd_start if interval.jd_start is not None else interval.jd_end
          template, fields_extra = {
            "astamaya": ('graha-mauDhya-astamayaH', {'direction_sa': extra["direction_sa"], 'direction_en': ecliptic.EclipticFestivalAssigner.DIRECTION_EN.get(extra["direction_sa"], extra["direction_sa"])}),
            "udaya": ('graha-mauDhya-udayaH', {'direction_sa': extra["direction_sa"], 'direction_en': ecliptic.EclipticFestivalAssigner.DIRECTION_EN.get(extra["direction_sa"], extra["direction_sa"])}),
            "vardhakya-prArambha": ('graha-vArdhakya-prArambhaH', {'days': extra["days"]}),
            "vardhakya-samApanam": ('graha-vArdhakya-samApanam', {}),
            "balya-prArambha": ('graha-bAlya-prArambhaH', {'days': extra["days"]}),
            "balya-samApanam": ('graha-bAlya-samApanam', {}),
          }[mk]
          description = assigner._render_maudhya_family_description(template, graha, jd_event, **fields_extra)
          to_add.append((FestivalInstance(name=fest_id, interval=interval, description=description), date))
        elif kind == "transition":
          to_add.append((TransitionFestivalInstance(
            name=fest_id,
            status_1_hk=names.NAMES['RASHI_NAMES']['sa'][hk][extra["rashi1"]],
            status_2_hk=names.NAMES['RASHI_NAMES']['sa'][hk][extra["rashi2"]],
            interval=interval), date))
        elif kind == "pushkara":
          if date.get_date_str() not in self.date_str_to_panchaanga:
            continue
          river_hk = names.NAMES['PUSHKARA_NAMES']['sa'][hk][extra["rashi_index"]]
          river_rule = assigner.rules_collection.name_to_rule.get('%s-puSkara-viSeSaH' % river_hk.replace('/', '__'))
          river_dict = river_rule.get_description_dict(script=sanscript.DEVANAGARI) if river_rule is not None else {}
          url = ' '.join(dict.fromkeys(u for u in (river_dict.get('url', ''), pushkara_url) if u))
          to_add.append((PushkaraFestivalInstance(
            rashi_index=extra["rashi_index"], role=extra["role"], stage=extra["stage"],
            interval=interval, general_note=pushkara_general_note, shlokas=pushkara_shlokas,
            references=pushkara_references, url=url,
            legend=river_dict.get('detailed', '').strip()), date))
        else:
          logging.warning("Unknown ecliptic extra kind %s; adding plain instance.", kind)
          to_add.append((FestivalInstance(name=fest_id, interval=interval), date))
    for festival_instance, date in to_add:
      self.add_festival_instance(festival_instance=festival_instance, date=date)

  def _assign_solar_festivals(self):
    """Solar assigner, delegated to jyotishar like the Vaara one.
    The Rust side receives vyatIpAta-zrAddham dates already assigned
    upstream as seeds, exactly what assign_vishesha_vyatipata consumes."""
    client = rust_client.get_client()
    if client is None:
      solar.SolarFestivalAssigner(panchaanga=self).assign_all()
      return
    try:
      resp = client.range(festivals=False, festivals_solar=True,
                           **self._rust_common_params(seed_fest_id="vyatIpAta-zrAddham"))
      def renamed_original(fest_id):
        if fest_id in ("mahAdhanurvyatIpAta-zrAddham", "mahAvyatIpAta-zrAddham"):
          return "vyatIpAta-zrAddham"
        return None
      self._apply_rust_festivals(resp.get("festivals", {}), renamed_original)
    except rust_client.RustError as exc:
      logging.warning("jyotishar solar assignment failed (%s); retrying in Python.", exc)
      solar.SolarFestivalAssigner(panchaanga=self).assign_all()
    except Exception as exc:
      rust_client.disable(exc)
      solar.SolarFestivalAssigner(panchaanga=self).assign_all()

  @timebudget
  def update_festival_details(self, compute_shraaddha_tithis=False):
    """

    Festival data may be updated more frequently and a precomputed panchaanga may go out of sync. Hence we keep this method separate.
    :return:
    """
    self._reset_festivals()
    rule_lookup_assigner = rule_repo_based.RuleLookupAssigner(panchaanga=self)
    self._assign_rule_lookup_festivals(rule_lookup_assigner)
    if compute_shraaddha_tithis:
      ShraaddhaTithiAssigner(panchaanga=self).assign_shraaddha_tithi()
    self._assign_ecliptic_festivals()
    self._assign_nirnaya_festivals()
    self._assign_tithi_festivals()
    self._assign_solar_festivals()
    self._assign_vaara_festivals()
    generic_assigner = FestivalAssigner(panchaanga=self)
    rule_lookup_assigner.assign_relative_festivals()
    # self._sync_festivals_dict_and_daily_festivals(here_to_daily=True, daily_to_here=True)
    generic_assigner.assign_festival_numbers()
    tithi_festival.TithiFestivalAssigner(panchaanga=self).assign_relative_anadhyayana_days()
    generic_assigner.cleanup_anadhyayana_festivals()
    generic_assigner.cleanup_festivals()
    tithi_festival.TithiFestivalAssigner(panchaanga=self).upgrade_anadhyayana_festival_instances()
    self.clear_padding_day_festivals()
    # Must run after clear_padding_day_festivals(): these events are
    # deliberately computed via look-ahead/look-behind beyond
    # [jd_start, jd_end] (see EclipticFestivalAssigner.assign_baalya_vardhakya
    # and .assign_maudhya), so they would otherwise be wiped right back out
    # as "untrustworthy" padding-day festivals.
    self._assign_ecliptic_festivals(post_clear=True)


  def _sync_festivals_dict_and_daily_festivals(self, here_to_daily=False, daily_to_here=True):
    if here_to_daily:
      for festival_id, days in self.festival_id_to_days.items():
        for fest_day in days:
          if not isinstance(fest_day, Date):
            logging.fatal(festival_id + " " + str(days))
          fest_day_str = fest_day.get_date_str()
          if fest_day_str in self.date_str_to_panchaanga and festival_id not in self.date_str_to_panchaanga[fest_day_str].festival_id_to_instance:
            self.date_str_to_panchaanga[fest_day_str].festival_id_to_instance[festival_id] =  FestivalInstance(name=festival_id)

    if daily_to_here:
      for dp in self.date_str_to_panchaanga.values():
        for fest in dp.festival_id_to_instance.values():
          days = self.festival_id_to_days.get(fest.name, set())
          if dp.date not in days:
            days.add(dp.date)
          self.festival_id_to_days[fest.name] = days

  def _reset_festivals(self):
    self.festival_id_to_days = defaultdict(set, {})
    for daily_panchaanga in self.date_str_to_panchaanga.values():
      daily_panchaanga.festival_id_to_instance = {}

  def delete_festival(self, fest_id):
    for date in self.festival_id_to_days.pop(fest_id, []):
      self.date_str_to_panchaanga[date.get_date_str()].festival_id_to_instance.pop(fest_id, None)

  def add_festival(self, fest_id, date, interval_id="full_day", interval=None):
    """ `interval`, if given, is used as is (eg. a muhUrta chosen by a nirNaya procedure) instead of looking up
    `interval_id` on that day. """
    if date.get_date_str() not in self.date_str_to_panchaanga:
      return
    excluded_id_pattern = self.computation_system.festival_options.get_fest_id_pattern_excluded()
    if excluded_id_pattern.fullmatch(fest_id):
      return 


    if interval is None:
      interval = self.date_str_to_panchaanga[date.get_date_str()].get_interval(interval_id=interval_id)
    self.add_festival_instance(date=date, festival_instance=FestivalInstance(name=fest_id, interval=interval))

  def add_festival_instance(self, festival_instance, date):
    from jyotisha.panchaanga.temporal.festival import rules
    festival_instance.name = rules.clean_id(id=festival_instance.name)
    p_fday = self.date_str_to_panchaanga.get(date.get_date_str(), None)
    if p_fday is not None:
      p_fday.festival_id_to_instance[festival_instance.name] = festival_instance
    self.festival_id_to_days[festival_instance.name].add(date)

  def delete_festival_date(self, fest_id, date):
    self.festival_id_to_days[fest_id].discard(date)
    if len(self.festival_id_to_days[fest_id]) == 0:
      # Avoid empty items (when serializing).
      self.delete_festival(fest_id=fest_id)
    self.date_str_to_panchaanga[date.get_date_str()].festival_id_to_instance.pop(fest_id, None)

  def delete_festivals_on_date(self, date):
    # Reason for casting to list below: Avoid RuntimeError: dictionary changed size during iteration
    dp = self.date_str_to_panchaanga[date.get_date_str()]
    for fest_id in list(dp.festival_id_to_instance.keys()):
      self.delete_festival_date(fest_id=fest_id, date=dp.date)


  def _refill_daily_panchaangas(self):
    """Avoids duplication for memory efficiency.
    
    Inverse of _force_non_redundancy_in_daily_panchaangas
    """
    for daily_panchaanga in self.date_str_to_panchaanga.values():
      daily_panchaanga.city = self.city
      daily_panchaanga.computation_system = self.computation_system

  def _force_non_redundancy_in_daily_panchaangas(self):
    """Avoids duplication for memory efficiency."""
    for daily_panchaanga in self.date_str_to_panchaanga.values():
      daily_panchaanga.city = None
      daily_panchaanga.computation_system = None

  def post_load_ops(self):
    self._refill_daily_panchaangas()
    self.festival_id_to_days = collection_helper.lists_to_sets(self.festival_id_to_days)

  @timebudget
  def dump_to_file(self, filename, floating_point_precision=None, sort_keys=True):
    self._force_non_redundancy_in_daily_panchaangas()
    self.festival_id_to_days = collection_helper.sets_to_lists(self.festival_id_to_days)
    super(Panchaanga, self).dump_to_file(filename=filename, floating_point_precision=floating_point_precision,
                                         sort_keys=sort_keys)
    self.festival_id_to_days = collection_helper.lists_to_sets(self.festival_id_to_days)
    self._refill_daily_panchaangas()


# Essential for depickling to work.
common.update_json_class_index(sys.modules[__name__])
