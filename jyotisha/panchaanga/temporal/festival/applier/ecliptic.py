import os
import sys
from math import floor
from typing import NamedTuple
import logging

from jyotisha.panchaanga.temporal import ephemeris, names
from jyotisha.panchaanga.temporal import interval
from jyotisha.panchaanga.temporal import zodiac
from jyotisha.panchaanga.temporal.body import Graha, oblique_ascension
from jyotisha.panchaanga.temporal.festival import FestivalInstance, TransitionFestivalInstance, PushkaraFestivalInstance
from jyotisha.panchaanga.temporal.festival.applier import FestivalAssigner
from jyotisha.panchaanga.temporal.interval import Interval
from jyotisha.panchaanga.temporal.zodiac import AngaType
from scipy.optimize import brentq, minimize_scalar
from sanskrit_data.schema import common
from indic_transliteration import sanscript

GRAHA_NAMES = {Graha.SUN: 'sUryaH', Graha.MOON: 'candraH', Graha.VENUS: 'zukraH', Graha.MERCURY: 'budhaH', Graha.MARS: 'aGgArakaH',
    Graha.SATURN: 'zaniH', Graha.JUPITER: 'guruH'}

# Genitive-case forms, for events that are properties/periods "of" a graha
# (e.g. "gurOH vArdhakya-prArambhaH" - "the start of Guru's old age").
GRAHA_GENITIVE_NAMES = {Graha.VENUS: 'zukrasya', Graha.JUPITER: 'gurOH'}

# bAlya (infancy, after udaya) and vArdhakya (old age, before asta) durations,
# in days, flanking a maudhya (combustion) period. Per:
#   zaizavaM prAk tu paJcAhaM pazcAd dazadinaM smRtam
#   zaizavaM vArdhakaM pakSaM prAk pazcAc ca bRhaspateH
# (first tradition; only stated for zukra and bRhaspati -- not applied to the
# other tArA-grahas).
BAALYA_VARDHAKYA_DAYS = {
    Graha.VENUS: {'baalya': 5, 'vardhakya': 15},
    Graha.JUPITER: {'baalya': 15, 'vardhakya': 15},
}

# Dedicated logger (and log file) for graha-yuddha, maudhya etc. events -- see
# EclipticFestivalAssigner.get_graha_events_log_path()/add_graha_events_log_handler().
graha_events_logger = logging.getLogger('jyotisha.graha_events')
graha_events_logger.setLevel(logging.INFO)


class ConjunctionInterval(NamedTuple):
  """
  A period during which two grahas' separation is below some delta.
  start_clamped/end_clamped are True when t_start/t_end is not a genuine
  entry/exit crossing but the edge of the queried [jd_start, jd_end] window
  itself -- i.e. the period was already in progress when the scan started,
  or was still in progress when the scan ended (see compute_conjunction_intervals).
  """
  t_start: float
  t_zero: float
  t_end: float
  start_clamped: bool = False
  end_clamped: bool = False


class MaudhyaInterval(NamedTuple):
  """Like ConjunctionInterval, with the graha's setting/rising direction at t_start/t_end."""
  t_start: float
  t_zero: float
  t_end: float
  dir_set: str
  dir_rise: str
  start_clamped: bool = False
  end_clamped: bool = False


class EclipticFestivalAssigner(FestivalAssigner):
  def assign_all(self):
    self.set_jupiter_transits()
    self.compute_solar_eclipses()
    self.compute_lunar_eclipses()
    self.assign_tropical_sankranti_punyakaala()
    self.assign_tropical_sankranti()
    self.set_other_graha_transits()
    self.add_graha_yuddhas()
    # Force computation, mirroring the old assign_chandra_darshanam_legacy()
    # call in TithiFestivalAssigner: assign_bodhaayana_amaavaasyaa() (which
    # runs later, in TithiFestivalAssigner.assign_all()) needs
    # festival_id_to_days['candra-darzanam'] regardless of whether the user's
    # ruleset actually wants candra-darzanam reported; it deletes the festival
    # again at the end if not.
    self.assign_chandra_darshanam(force_computation=True)


  def assign_tropical_sankranti_punyakaala(self):
    if 'viSu-puNyakAlaH' not in self.rules_collection.name_to_rule:
      return
    
    fname = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data/misc_data/sankranti_punyakaala.toml')
    with open(fname) as f:
      import toml
      punyakaala_dict = toml.load(f)

      PUNYA_KAALA = {int(s): punyakaala_dict['PUNYA_KAALA'][s] for s in punyakaala_dict['PUNYA_KAALA']}

    tropical_transition_jds = [self.daily_panchaangas[d].tropical_date_sunset.month_transition for d in range(self.panchaanga.duration_prior_padding, self.panchaanga.duration + self.panchaanga.duration_prior_padding) if self.daily_panchaangas[d].tropical_date_sunset.month_transition is not None]

    for jd_transition in tropical_transition_jds:
      if not (self.panchaanga.jd_start <= jd_transition <= self.panchaanga.jd_end):
        continue

      for d_pos in range(self.panchaanga.duration_prior_padding, self.panchaanga.duration + self.panchaanga.duration_prior_padding):
        if self.daily_panchaangas[d_pos].jd_sunrise < jd_transition < self.daily_panchaangas[d_pos].jd_next_sunrise:
          d = d_pos
          break

      sankranti_id = (self.daily_panchaangas[d + 1].tropical_date_sunset.month - 2) % 12 + 1
      punya_kaala_str = names.NAMES['TROPICAL_SANKRANTI_PUNYAKALA_NAMES']['sa'][sanscript.roman.HK_DRAVIDIAN][sankranti_id] + '-puNyakAlaH'
      if sankranti_id%3 != 1:
        # Except for Ayana/Vishuva, add sAyana tag!
        punya_kaala_str = 'sAyana-' + punya_kaala_str
      
      # TODO: convert carefully to relative nadikas!
      punya_kaala_start_jd = jd_transition - PUNYA_KAALA[sankranti_id][0] * 1/60
      punya_kaala_end_jd = jd_transition + PUNYA_KAALA[sankranti_id][1] * 1/60

      if jd_transition < self.daily_panchaangas[d].day_length_based_periods.fifteen_fold_division.aahneya.jd_end:
        fday = d
        is_puurva_half_day = jd_transition < self.daily_panchaangas[d].day_length_based_periods.puurvaahna.jd_end
        if sankranti_id == 10: # Uttarayana
          if jd_transition < self.daily_panchaangas[d].jd_sunset:
            fday = d
            is_puurva_half_day = jd_transition < self.daily_panchaangas[d].day_length_based_periods.puurvaahna.jd_end
          else:
            fday = d + 1
            is_puurva_half_day = True
      else:
        if sankranti_id == 4:
          fday = d # Previous day only for Dakshinayana
          is_puurva_half_day = jd_transition < self.daily_panchaangas[d].day_length_based_periods.puurvaahna.jd_end
        else:
          if jd_transition > self.daily_panchaangas[d].day_length_based_periods.fifteen_fold_division.vaidhaatra.jd_end:
            # logging.debug('Crossed vaidhaatra')
            fday = d + 1
            is_puurva_half_day = True
          else:
            # Decide based on tithi at sunset being same as tithi at transit
            # logging.debug('Deciding based on tithi at sunset and transit')
            if sankranti_id % 3 == 0: 
              fday = d + 1
              is_puurva_half_day = True
            else:
              tithi_sunset = self.daily_panchaangas[d].sunrise_day_angas.get_anga_at_jd(jd=self.daily_panchaangas[d].jd_sunset, anga_type=zodiac.AngaType.TITHI).index
              tithi_transit = self.daily_panchaangas[d].sunrise_day_angas.get_anga_at_jd(jd=jd_transition, anga_type=zodiac.AngaType.TITHI).index
              if tithi_sunset == tithi_transit:
                fday = d
                is_puurva_half_day = False
              else:
                fday = d + 1
                is_puurva_half_day = True

      if is_puurva_half_day:
        half_day = 'pUrvAhNa'
        half_day_interval = self.daily_panchaangas[fday].day_length_based_periods.puurvaahna
      else:
        half_day = 'aparAhNa'
        half_day_interval = self.daily_panchaangas[fday].day_length_based_periods.aparaahna
      self.panchaanga.add_festival_instance(festival_instance=FestivalInstance(name='sAyana-saGkramaNa-dina-%s-puNyakAlaH' % half_day, interval=half_day_interval), date=self.daily_panchaangas[fday].date)

      punya_kaala_start_jd = max(punya_kaala_start_jd, self.daily_panchaangas[fday].jd_sunrise)
      punya_kaala_end_jd = min(punya_kaala_end_jd, self.daily_panchaangas[fday].jd_sunset)
      if punya_kaala_end_jd > punya_kaala_start_jd:
        self.panchaanga.add_festival_instance(festival_instance=FestivalInstance(name=punya_kaala_str, interval=Interval(jd_start=punya_kaala_start_jd, jd_end=punya_kaala_end_jd)), date=self.daily_panchaangas[fday].date)
      else:
        self.panchaanga.add_festival_instance(festival_instance=FestivalInstance(name=punya_kaala_str, interval=Interval(jd_start=None, jd_end=None)),
                                              date=self.daily_panchaangas[fday].date)

      if sankranti_id not in [2, 5, 8, 11]: # these cases are redundant!
        saamaanya_punya_kaala_start_jd = jd_transition - 16 * 1/60
        saamaanya_punya_kaala_end_jd = jd_transition + 16 * 1/60

        saamaanya_punya_kaala_start_jd = max(saamaanya_punya_kaala_start_jd, self.daily_panchaangas[fday].jd_sunrise)
        # if sankranti_id == 10 and saamaanya_punya_kaala_start_jd < jd_transition < saamaanya_punya_kaala_end_jd:
        #   saamaanya_punya_kaala_start_jd = jd_transition

        saamaanya_punya_kaala_end_jd = min(saamaanya_punya_kaala_end_jd, self.daily_panchaangas[fday].jd_sunset)
        # if sankranti_id == 4 and saamaanya_punya_kaala_start_jd < jd_transition < saamaanya_punya_kaala_end_jd:
        #   saamaanya_punya_kaala_end_jd = jd_transition

        if saamaanya_punya_kaala_end_jd > saamaanya_punya_kaala_start_jd:
          self.panchaanga.add_festival_instance(festival_instance=FestivalInstance(name='sAyana-ravi-saGkramaNa-puNyakAlaH', interval=Interval(jd_start=saamaanya_punya_kaala_start_jd, jd_end=saamaanya_punya_kaala_end_jd)), date=self.daily_panchaangas[fday].date)

  def assign_tropical_sankranti(self):
    if 'viSu-puNyakAlaH' not in self.rules_collection.name_to_rule:
      return
    if self.panchaanga.computation_system.festival_options.tropical_month_start == 'mAdhava_at_equinox':
      RTU_MASA_TAGS = {
      1: "/vasantaRtuH",
      2: "",
      3: "/grISmaRtuH",
      4: "",
      5: "/varSaRtuH/dakSiNAyanam",
      6: "",
      7: "/zaradRtuH",
      8: "",
      9: "/hEmantaRtuH",
      10: "",
      11: "/ziziraRtuH/uttarAyaNam",
      12: "",
      }
    else:
      RTU_MASA_TAGS = {
        1: "/vasantaRtuH",
        2: "",
        3: "/grISmaRtuH",
        4: "/dakSiNAyanam",
        5: "/varSaRtuH",
        6: "",
        7: "/zaradRtuH",
        8: "",
        9: "/hEmantaRtuH",
        10: "/uttarAyaNam",
        11: "/ziziraRtuH",
        12: "",
      }
    for d in range(self.panchaanga.duration_prior_padding, self.panchaanga.duration + self.panchaanga.duration_prior_padding):
      if self.daily_panchaangas[d].tropical_date_sunset.month_transition is not None:
        jd_transition = self.daily_panchaangas[d].tropical_date_sunset.month_transition

        # Addsankranti
        if self.panchaanga.computation_system.festival_options.tropical_month_start == 'mAdhava_at_equinox':
          masa_id = self.daily_panchaangas[d + 1].tropical_date_sunset.month
        else:
          masa_id = (self.daily_panchaangas[d + 1].tropical_date_sunset.month - 2) % 12 + 1
        masa_name = names.NAMES['RTU_MASA_NAMES']['sa'][sanscript.roman.HK_DRAVIDIAN][masa_id] + RTU_MASA_TAGS[masa_id]
        if jd_transition < self.daily_panchaangas[d].jd_sunrise:
          fday = d - 1
        else:
          fday = d
        self.panchaanga.add_festival_instance(festival_instance=FestivalInstance(name=masa_name, interval=Interval(jd_start=jd_transition, jd_end=None)), date=self.daily_panchaangas[fday].date)

  def is_retrograde(self, graha: int, jd: float) -> bool:
    """
    Check if a graha is retrograde at a given Julian day.
    :param graha: Graha constant (e.g., Graha.SUN, Graha.MOON, etc.)
    :param jd: Julian day
    :return: True if the graha is retrograde, False otherwise
    """
    g = Graha.singleton(graha)
    return g.get_speed(jd) < 0

  def get_combustion_direction(self, graha: int, jd: float) -> str:
    """
    The side of the sky on which a graha sets into or rises out of combustion (mAudhya) at jd.

    A graha east of the Sun (in longitude) is an evening object: it is seen in the west after
    sunset, and it disappears into the Sun's glare, or reappears from it, there ("pratyak"). A
    graha west of the Sun is a morning object, seen in the east before sunrise ("prAk"). Jupiter,
    Saturn and Mars therefore set in the west and rise in the east; Mercury and Venus can do either.

    (Where the graha crosses the horizon on that day is no guide: every graha rises in the east and
    sets in the west. The previous code took that azimuth, so it answered "prAk" for every udaya and
    "pratyak" for every astamaya.)

    :param graha: Graha constant (e.g., Graha.VENUS, Graha.JUPITER, etc.)
    :param jd: Julian day of the setting or rising
    :return: "prAk" (east, a morning object) or "pratyak" (west, an evening object)
    """
    from jyotisha.panchaanga.temporal.body import longitude_difference
    elongation = longitude_difference(jd=jd, body1=Graha.singleton(graha), body2=Graha.singleton(Graha.SUN))
    return "pratyak" if elongation > 0 else "prAk"

  def get_setting_direction(self, graha: int, jd: float) -> str:
    """Where a graha sets into combustion: see get_combustion_direction."""
    return self.get_combustion_direction(graha, jd)

  def get_rising_direction(self, graha: int, jd: float) -> str:
    """Where a graha rises out of combustion: see get_combustion_direction."""
    return self.get_combustion_direction(graha, jd)

 
  def compute_maudhya_intervals(self, graha: int, jd_start: float, jd_end: float, step: float = 0.5, use_latitude: bool = False) -> list[MaudhyaInterval]:
    """
    Compute combustion (maudhya) intervals for a graha between jd_start and jd_end.
    Each interval includes:
      - setting direction at the start (t_start)
      - rising direction at the end (t_end)
    dir_set/dir_rise are None when start_clamped/end_clamped (see
    ConjunctionInterval) -- there is no genuine setting/rising moment at a
    clamped boundary, since the graha was already combust (or still is) at
    that point, not becoming so right then.

    :param use_latitude: see compute_conjunction_intervals - applies the
      akSAMza (observer-latitude, oblique-ascension) correction rather than
      plain ecliptic longitude. This is the empirically-verified convention
      used by drik-gaNita candra-darzanam tables and is recommended whenever
      self.panchaanga.city is meaningful for the event (definitely for Moon;
      likely appropriate for the other grahas too, though only validated
      against a reference table for Moon so far).
    """
    MAUDHYA_LIMITS = {
        Graha.MERCURY: {'prograde': 14.0, 'retrograde': 12.0},
        Graha.VENUS: {'prograde': 10.0, 'retrograde': 8.0},
        Graha.MARS: {'prograde': 17.0, 'retrograde': 17.0},
        Graha.JUPITER: {'prograde': 11.0, 'retrograde': 11.0},
        Graha.SATURN: {'prograde': 15.0, 'retrograde': 15.0},
        Graha.MOON: {'prograde': 12.0, 'retrograde': 12.0},
    }

    limits = MAUDHYA_LIMITS[graha]
    # Prograde/retrograde state (and hence the applicable delta) can differ
    # from one conjunction to the next within [jd_start, jd_end], so we can't
    # just check it once at jd_start. Scan wide first (using the looser of
    # the two limits) to bracket every conjunction, then re-bracket each one
    # individually with the delta that actually applies to it.
    scan_delta = max(limits['prograde'], limits['retrograde'])
    candidate_intervals = self.compute_conjunction_intervals(
        graha1=graha,
        graha2=Graha.SUN,
        jd_start=jd_start,
        jd_end=jd_end,
        delta=scan_delta,
        step=step,
        use_latitude=use_latitude
    )

    conjunction_intervals = []
    for ci in candidate_intervals:
        is_retro = self.is_retrograde(graha, ci.t_zero)
        delta = limits["retrograde" if is_retro else "prograde"]
        if delta == scan_delta:
            conjunction_intervals.append(ci)
            continue
        # delta is narrower than scan_delta: re-bracket within the
        # already-found (wider) window using the correct, narrower delta.
        refined = self.compute_conjunction_intervals(
            graha1=graha,
            graha2=Graha.SUN,
            jd_start=ci.t_start,
            jd_end=ci.t_end,
            delta=delta,
            step=step,
            use_latitude=use_latitude
        )
        if refined:
            conjunction_intervals.append(refined[0])
        else:
            logging.warning(f"Could not refine maudhya interval near jd={ci.t_zero} for {graha} with delta={delta}")

    intervals = []

    for ci in conjunction_intervals:
        try:
            dir_set = None if ci.start_clamped else self.get_setting_direction(graha, ci.t_start)
            dir_rise = None if ci.end_clamped else self.get_rising_direction(graha, ci.t_end)
            intervals.append(MaudhyaInterval(ci.t_start, ci.t_zero, ci.t_end, dir_set, dir_rise, ci.start_clamped, ci.end_clamped))
        except Exception as e:
            logging.warning(f"Could not determine directions for maudhya interval ({ci.t_start}, {ci.t_end}): {e}")
    return intervals


  # Comfortably more than any tArA graha's maudhya half-duration (elongation change is dominated by
  # the Sun's ~1deg/day motion, and even Saturn's +-15deg window is under 30 days) -- see
  # assign_baalya_vardhakya, which uses the same padding for the same reason.
  MAUDHYA_SCAN_PAD_DAYS = 60

  MOTION_EN = {'vakra': 'retrograde', 'Rju': 'direct'}
  DIRECTION_EN = {'prAk': 'east', 'pratyak': 'west'}

  def _maudhya_family_fields(self, graha, jd):
    """Common substitution fields (graha's own position/motion/brightness relative to the Sun at
    `jd`) shared by every mAudhya-family TOML template (graha-mauDhya-astamayaH/udayaH,
    graha-vArdhakya-*, graha-bAlya-*) -- see template_description.render_template."""
    details = self.get_graha_yuddha_details(graha, Graha.SUN, jd)
    d = details[graha]
    tz = self.panchaanga.city.get_timezone_obj()
    return dict(
        graha=GRAHA_NAMES[graha],
        date=tz.julian_day_to_local_datetime(jd).strftime('%Y-%b-%d %H:%M'),
        nakshatra=d['nakshatra'], pada=d['pada'], rashi=d['rashi'],
        latitude=self.format_dms(d['latitude']), lat_dir=d['lat_dir'],
        motion_sa=d['motion'], motion_en=self.MOTION_EN[d['motion']],
        magnitude='%+.2f' % d['magnitude'],
        elongation=self.format_dms(d['elongation']), elong_dir=d['elong_dir'],
    )

  def _render_maudhya_family_description(self, rule_id, graha, jd, **extra_fields):
    """Look up `rule_id` (one of the graha-mauDhya-*/graha-vArdhakya-*/graha-bAlya-* TOML
    templates) and render it with this occurrence's fields. Returns None (rather than a dict) if
    the rule doesn't exist or renders empty, so the caller can leave FestivalInstance.description
    unset and fall back to the ordinary (fest-id-based) lookup path instead of masking a missing
    TOML file with a blank description."""
    rule = self.rules_collection.name_to_rule.get(rule_id)
    if rule is None:
      return None
    from jyotisha.panchaanga.temporal.festival import template_description
    fields = self._maudhya_family_fields(graha, jd)
    fields.update(extra_fields)
    detailed = template_description.render_template(rule, **fields)
    if not detailed:
      return None
    return {'blurb': '', 'detailed': detailed, 'image': '', 'references': '', 'url': '', 'shlokas': ''}

  def add_maudhya_events(self, graha: int, log_path=None):
    """
    Add astamayaH (setting into combustion)/udayaH (rising out of combustion) events for `graha`.

    Deliberately NOT called from assign_all() (see assign_maudhya): like
    add_baalya_vardhakya_events, this scans well beyond [self.panchaanga.jd_start,
    self.panchaanga.jd_end] so that an astamayaH/udayaH just outside the requested range is
    still pinned to its true date via _jd_to_display_date (add_festival_instance records it
    under that date in festival_id_to_days regardless of whether a daily panchaanga exists for
    it, so it still surfaces in summary/front-page tables), rather than being clamped onto the
    last/first *computed* day -- which is misleading, since the event doesn't actually happen
    that day. If even the padded scan can't bracket a genuine start/end (mi.start_clamped/
    end_clamped still true), that boundary is silently skipped, exactly as
    add_baalya_vardhakya_events does -- no festival is added for it at all, rather than a
    guessed placeholder on an arbitrary day.
    """
    log_path = self.add_graha_events_log_handler(log_path)
    pad = self.MAUDHYA_SCAN_PAD_DAYS
    # use_latitude=True: apply the akSAMza (observer-latitude, oblique-ascension)
    # correction - see compute_conjunction_intervals docstring. This is the
    # empirically-validated convention, and applies uniformly to every graha,
    # Chandra included, not just the five star-planets.
    maudhya_intervals = self.compute_maudhya_intervals(
        graha, self.panchaanga.jd_start - pad, self.panchaanga.jd_end + pad, use_latitude=True)
    for mi in maudhya_intervals:
        details = self.get_graha_yuddha_details(graha, Graha.SUN, mi.t_zero)
        graha_events_logger.info(self.format_graha_event_report(
            event_label=f"mauDhyam ({GRAHA_NAMES[graha]})", graha1=graha, graha2=Graha.SUN, jd=mi.t_zero,
            details=details, include_winner=False))
        if not mi.start_clamped:
          description = self._render_maudhya_family_description(
              'graha-mauDhya-astamayaH', graha, mi.t_start,
              direction_sa=mi.dir_set, direction_en=self.DIRECTION_EN.get(mi.dir_set, mi.dir_set))
          self.panchaanga.add_festival_instance(FestivalInstance(
              name=f"{GRAHA_NAMES[graha]}–astamayaH ({mi.dir_set})",
              interval=Interval(jd_start=mi.t_start, jd_end=None), description=description
          ), date=self._jd_to_display_date(mi.t_start))
        else:
          logging.warning(f"{GRAHA_NAMES[graha]} mauDhya astamayaH near jd={mi.t_zero} still start_clamped "
                           f"even with a {pad}-day scan pad; skipping.")
        if not mi.end_clamped:
          description = self._render_maudhya_family_description(
              'graha-mauDhya-udayaH', graha, mi.t_end,
              direction_sa=mi.dir_rise, direction_en=self.DIRECTION_EN.get(mi.dir_rise, mi.dir_rise))
          self.panchaanga.add_festival_instance(FestivalInstance(
              name=f"{GRAHA_NAMES[graha]}–udayaH ({mi.dir_rise})",
              interval=Interval(jd_start=None, jd_end=mi.t_end), description=description
          ), date=self._jd_to_display_date(mi.t_end))
        else:
          logging.warning(f"{GRAHA_NAMES[graha]} mauDhya udayaH near jd={mi.t_zero} still end_clamped "
                           f"even with a {pad}-day scan pad; skipping.")

  def assign_maudhya(self):
    """
    Add mauDhya (combustion) astamayaH/udayaH events for every graha in TARA_GRAHAS (see
    add_maudhya_events).

    Deliberately NOT called from assign_all() (and hence not from add_maudhya_events itself) --
    see the docstring on assign_baalya_vardhakya for why: these events are meant to be computed
    via look-ahead/look-behind beyond the requested [jd_start, jd_end] range, but
    Panchaanga.clear_padding_day_festivals() (run at the very end of update_festival_details(),
    after assign_all()) wipes any festival landing on a padding day, on the premise that
    padding-day festival assignments in general aren't trustworthy without further look-ahead.
    That's exactly what add_maudhya_events's own wider scan already provides, so it must run
    after clear_padding_day_festivals(), not as part of the normal assign_all() pass, or its
    results would be wiped right back out. See Panchaanga.update_festival_details().
    """
    for graha in (Graha.MERCURY, Graha.VENUS, Graha.MARS, Graha.JUPITER, Graha.SATURN):
      self.add_maudhya_events(graha)

  def assign_baalya_vardhakya(self):
    """
    Add bAlya/vArdhakya events for every graha in BAALYA_VARDHAKYA_DAYS (see
    add_baalya_vardhakya_events).

    Deliberately NOT called from assign_all() (and hence not from
    add_maudhya_events itself): these events are meant to be computed via
    look-ahead/look-behind beyond the requested [jd_start, jd_end], but
    Panchaanga.clear_padding_day_festivals() (run at the very end of
    update_festival_details(), after assign_all()) wipes any festival
    landing on a padding day, on the premise that padding-day festival
    assignments in general aren't trustworthy without further look-ahead.
    That's exactly what add_baalya_vardhakya_events's own wider scan
    already provides, so it must run after clear_padding_day_festivals(),
    not as part of the normal assign_all() pass, or its results would be
    wiped right back out. See Panchaanga.update_festival_details().
    """
    for graha in BAALYA_VARDHAKYA_DAYS:
      self.add_baalya_vardhakya_events(graha)

  def _jd_to_display_date(self, jd: float):
    """
    Civil date to attribute `jd` to: sunrise-relative within
    self.daily_panchaangas' covered range (matching the rest of this class),
    falling back to a plain local-midnight-based date outside it. The
    fallback loses exact sunrise-relative attribution (no sunrise is
    computed for a date outside the covered range), but that only matters
    for an occurrence within a few hours of a civil-day boundary, and only
    when it falls outside the requested period in the first place.
    """
    fday = int(jd - self.daily_panchaangas[0].julian_day_start)
    if 0 <= fday < len(self.daily_panchaangas):
      if jd < self.daily_panchaangas[fday].jd_sunrise:
        fday -= 1
      if 0 <= fday < len(self.daily_panchaangas):
        return self.daily_panchaangas[fday].date
    return self.panchaanga.city.get_timezone_obj().julian_day_to_local_time(julian_day=jd)

  def add_baalya_vardhakya_events(self, graha: int):
    """
    For zukra/bRhaspati (see BAALYA_VARDHAKYA_DAYS): add both boundaries of
    vArdhakya (old age, ending when the graha enters combustion) and bAlya
    (infancy, starting when it emerges) - e.g. gurOH~vArdhakya-prArambhaH
    and gurOH~vArdhakya-samApanam.

    Scans well beyond [self.panchaanga.jd_start, self.panchaanga.jd_end] (60
    days of padding, comfortably more than the 15-day maximum vArdhakya/
    bAlya duration) so that a vArdhakya/bAlya period poking into the
    requested range from just before/after it is still pinned to its true
    date, rather than being silently skipped the way add_maudhya_events's
    own astamayaH/udayaH are when genuinely clamped -- these dates matter
    (e.g. for a front/summary page) even when the graha's actual astamayaH/
    udayaH instant falls just outside the requested period itself.
    """
    days = BAALYA_VARDHAKYA_DAYS.get(graha)
    if days is None:
      return
    pad = 60
    maudhya_intervals = self.compute_maudhya_intervals(
        graha, self.panchaanga.jd_start - pad, self.panchaanga.jd_end + pad, use_latitude=True)
    genitive = GRAHA_GENITIVE_NAMES[graha]
    for mi in maudhya_intervals:
      if not mi.start_clamped:
        vardhakya_start_jd = mi.t_start - days['vardhakya']
        self._add_point_festival(f"{genitive}~vArdhakya-prArambhaH", vardhakya_start_jd,
            description=self._render_maudhya_family_description(
                'graha-vArdhakya-prArambhaH', graha, vardhakya_start_jd, days=days['vardhakya']))
        self._add_point_festival(f"{genitive}~vArdhakya-samApanam", mi.t_start,
            description=self._render_maudhya_family_description('graha-vArdhakya-samApanam', graha, mi.t_start))
      if not mi.end_clamped:
        self._add_point_festival(f"{genitive}~bAlya-prArambhaH", mi.t_end,
            description=self._render_maudhya_family_description(
                'graha-bAlya-prArambhaH', graha, mi.t_end, days=days['baalya']))
        baalya_end_jd = mi.t_end + days['baalya']
        self._add_point_festival(f"{genitive}~bAlya-samApanam", baalya_end_jd,
            description=self._render_maudhya_family_description('graha-bAlya-samApanam', graha, baalya_end_jd))

  def _add_point_festival(self, name: str, jd: float, description=None):
    date = self._jd_to_display_date(jd)
    self.panchaanga.add_festival_instance(FestivalInstance(
        name=name, interval=Interval(jd_start=jd, jd_end=None), description=description), date=date)

  def assign_chandra_darshanam(self, force_computation=False):
    """
    candra-darzanam (new-crescent visibility): the first evening the Moon
    clears the Sun by the maudhya threshold (12deg, akSAMza/oblique-ascension
    corrected for self.panchaanga.city.latitude) - see compute_maudhya_intervals.
    Empirically validated to the minute against a real drik-gaNita reference
    table. Supersedes TithiFestivalAssigner.assign_chandra_darshanam_legacy()'s
    tithi-at-moonset heuristic, which is retained there for reference.

    Unlike add_baalya_vardhakya_events, this deliberately doesn't scan past
    [jd_start, jd_end] or special-case a clamped mi.t_end: the Moon's
    maudhya cycle is a couple of days at most, so a clamped interval right
    at jd_end is rare and the following evening's occurrence (computed on
    the next run, with jd_start shifted forward) covers it -- not worth the
    extra complexity that matters for the slow-moving grahas' bAlya/vArdhakya.
    """
    if 'candra-darzanam' not in self.rules_collection.name_to_rule and not force_computation:
      return
    maudhya_intervals = self.compute_maudhya_intervals(Graha.MOON, self.panchaanga.jd_start, self.panchaanga.jd_end, use_latitude=True)
    for mi in maudhya_intervals:
      try:
        fday = int(mi.t_end - self.daily_panchaangas[0].julian_day_start)
        if mi.t_end < self.daily_panchaangas[fday].jd_sunrise:
          fday -= 1
        if mi.t_end > self.daily_panchaangas[fday].jd_sunset:
          # This panchaanga-day's sunset has already passed by t_end (the Moon
          # hadn't cleared the akSAMza threshold yet that evening) - the first
          # upcoming viewing opportunity is the following evening.
          fday += 1
        fest_name = 'candra-darzanam'
        if self.daily_panchaangas[fday].lunar_date.month.index == 6:
          fest_name = 'bhAdrapada-' + fest_name
        fest = FestivalInstance(
            name=fest_name,
            interval=Interval(jd_start=self.daily_panchaangas[fday].jd_sunset, jd_end=self.daily_panchaangas[fday].graha_set_jd[Graha.MOON])
        )
        self.panchaanga.add_festival_instance(festival_instance=fest, date=self.daily_panchaangas[fday].date)
      except (ValueError, IndexError):
        logging.warning(f"Could not assign candra-darzanam for maudhya interval ending {mi.t_end}.")

  def compute_conjunction_intervals(
    self,
    graha1: int,
    graha2: int,
    jd_start: float,
    jd_end: float,
    delta: float = 1.0,
    step: float = 0.5,
    debug: bool = False,
    use_latitude: bool = False
    ) -> list[ConjunctionInterval]:
    """
    Compute intervals where the angular separation between two grahas is less than `delta`.
    Returns a list of ConjunctionInterval.

    :param use_latitude: If False (default), separation is just the ecliptic
      longitude difference (kranti-vRtta convention). If True, the entry/exit
      boundaries (t_start/t_end) are instead found using the difference in
      oblique ascension (OA = RA - asin(tan(dec)*tan(observer_latitude))) at
      self.panchaanga.city.latitude - the standard akSAMza (observer-latitude)
      correction for rise/set-relative, site-dependent phenomena like
      combustion visibility. This is NOT the same as correcting for a graha's
      own ecliptic latitude (vikSepa/zara), which is a geocentric, observer-
      independent quantity and is the wrong correction for this purpose - see
      https://groups.io/g/swisseph/message/710 . The conjunction instant
      t_zero is always the same-ecliptic-longitude moment, regardless of this
      flag.
    """
    g1 = Graha.singleton(graha1)
    g2 = Graha.singleton(graha2)
    intervals = []

    def wrapped_longitude_diff(jd):
        # Signed difference in (-180, 180], avoiding the 0deg/360deg wraparound
        # bug that raw subtraction has near conjunction/opposition boundaries.
        diff = g1.get_longitude(jd, ayanaamsha_id=self.ayanaamsha_id) - g2.get_longitude(jd, ayanaamsha_id=self.ayanaamsha_id)
        return (diff + 180) % 360 - 180

    def separation(jd):
        if not use_latitude:
            return abs(wrapped_longitude_diff(jd))
        observer_latitude = self.panchaanga.city.latitude
        ra1, dec1 = g1.get_ra_dec(jd)
        ra2, dec2 = g2.get_ra_dec(jd)
        oa1 = oblique_ascension(ra1, dec1, observer_latitude)
        oa2 = oblique_ascension(ra2, dec2, observer_latitude)
        return abs((oa1 - oa2 + 180) % 360 - 180)

    inside = False
    start_clamped = False
    t_start = None
    jd = jd_start

    if separation(jd_start) < delta:
        # Already within the threshold at the start of the scan window (e.g. a
        # maudhya/conjunction period straddling jd_start) -- there is no
        # outside->inside crossing to bracket within [jd_start, jd_end], so
        # every subsequent sample would otherwise hit the not-inside branch
        # and fail to bracket forever (both endpoints on the same side),
        # silently dropping the whole interval. Clamp the start to jd_start.
        inside = True
        start_clamped = True
        t_start = jd_start

    while jd <= jd_end:
        sep = separation(jd)

        if not inside and sep < delta:
            try:
                t_start = brentq(lambda x: separation(x) - delta, jd - step, jd)
                inside = True
                start_clamped = False
            except ValueError:
                logging.warning(f"Could not bracket start of proximity at {jd}")
        elif inside and sep > delta:
            try:
                t_end = brentq(lambda x: separation(x) - delta, jd - step, jd)
                # Now compute t_zero (exact conjunction), always longitude-based.
                try:
                    t_zero = brentq(wrapped_longitude_diff, t_start, t_end)
                    intervals.append(ConjunctionInterval(t_start, t_zero, t_end, start_clamped, False))
                except ValueError:
                    logging.warning(f"Could not find t_zero between {t_start} and {t_end}")
                inside = False
            except ValueError:
                logging.warning(f"Could not bracket end of proximity at {jd}")
        jd += step

    if inside:
        # Still inside at the end of the scan window (the period's true exit
        # is beyond jd_end) -- clamp the end to jd_end rather than silently
        # dropping the interval. t_zero may or may not fall within range;
        # skip it (with a warning) if it doesn't.
        try:
            t_zero = brentq(wrapped_longitude_diff, t_start, jd_end)
            intervals.append(ConjunctionInterval(t_start, t_zero, jd_end, start_clamped, True))
        except ValueError:
            logging.warning(f"Proximity interval starting {t_start} does not end (or reach exact conjunction) by jd_end={jd_end}; dropping it")

    if debug:
      # Show the longitudes of each graha at the start and end of the interval
      logging.debug(f"Intervals for {graha1} and {graha2}:")
      for ci in intervals:
          logging.debug(f"  Interval   : {Interval(jd_start=ci.t_start, jd_end=ci.t_end)} (start_clamped={ci.start_clamped}, end_clamped={ci.end_clamped})")
          logging.debug(f"  Conjunction: {Interval(jd_start=ci.t_zero, jd_end=ci.t_zero)}")
          logging.debug(f"  Start: t_start, {g1.get_longitude(ci.t_start, ayanaamsha_id=self.ayanaamsha_id)}, {g2.get_longitude(ci.t_start, ayanaamsha_id=self.ayanaamsha_id)}")
          logging.debug(f"  End: t_end, {g1.get_longitude(ci.t_end, ayanaamsha_id=self.ayanaamsha_id)}, {g2.get_longitude(ci.t_end, ayanaamsha_id=self.ayanaamsha_id)}")

    return intervals
  
  def get_topocentric_longitude_difference(self, graha1: int, graha2: int, jd: float) -> float:
    """Signed topocentric longitude difference (degrees, in (-180, 180]) between two grahas."""
    g1 = Graha.singleton(graha1)
    g2 = Graha.singleton(graha2)
    city = self.panchaanga.city
    lon1, _ = g1.get_topocentric_lon_lat(jd, city.longitude, city.latitude, ayanaamsha_id=self.ayanaamsha_id)
    lon2, _ = g2.get_topocentric_lon_lat(jd, city.longitude, city.latitude, ayanaamsha_id=self.ayanaamsha_id)
    return ((lon1 - lon2 + 180) % 360) - 180

  def get_angular_separation(self, graha1: int, graha2: int, jd: float) -> float:
    """
    True angular separation (degrees) between two grahas, accounting for both
    longitude and ecliptic latitude. Graha-yuddha (amshu-vimarda) is defined
    by proximity of the two discs, not merely by longitude, so latitude must
    be taken into account to identify the interval and moment of conflict
    correctly.

    Uses topocentric (parallax-corrected, for self.panchaanga.city) positions
    rather than geocentric ones -- graha-yuddha is a locally-observed
    phenomenon, and parallax (mainly affecting the nearer of the two grahas)
    can shift the moment of closest apparent approach measurably.
    """
    g1 = Graha.singleton(graha1)
    g2 = Graha.singleton(graha2)
    city = self.panchaanga.city
    lon1, lat1 = g1.get_topocentric_lon_lat(jd, city.longitude, city.latitude, ayanaamsha_id=self.ayanaamsha_id)
    lon2, lat2 = g2.get_topocentric_lon_lat(jd, city.longitude, city.latitude, ayanaamsha_id=self.ayanaamsha_id)
    dlon = ((lon1 - lon2 + 180) % 360) - 180
    dlat = lat1 - lat2
    return (dlon ** 2 + dlat ** 2) ** 0.5

  def compute_yuddha_intervals(self, graha1: int, graha2: int, jd_start: float, jd_end: float, delta: float = 1.0, step: float = 0.5) -> list[tuple[float, float, float]]:
    """
    Compute intervals during which the true angular separation (see
    get_angular_separation) between two grahas is less than `delta` degrees,
    together with the jd of exact longitude-equality (t_zero, the classical
    "yuti" instant) within each interval. Returns a list of
    (t_start, t_zero, t_end) tuples.

    t_zero is the moment of exact (topocentric) longitude equality, not the
    moment of minimum total (longitude+latitude) separation -- verified
    against a published graha-yuddha report (the 2020-Dec-21 Jupiter-Saturn
    "great conjunction"): the report's timestamp and longitude match the
    longitude-equality instant to the second/arcsecond, while the
    minimum-separation instant (found by minimizing get_angular_separation)
    was off by ~45 minutes, since the separation curve for slow-moving grahas
    is nearly flat near its minimum.
    """
    intervals = []
    inside = False
    t_start = None
    jd = jd_start

    def sep(x):
      return self.get_angular_separation(graha1, graha2, x)

    def lon_diff(x):
      return self.get_topocentric_longitude_difference(graha1, graha2, x)

    def find_t_zero(t_start, t_end):
      try:
        return brentq(lon_diff, t_start, t_end)
      except ValueError:
        # No exact longitude-equality moment in this window (can happen
        # when the discs' proximity is dominated by latitude rather than
        # longitude) -- fall back to the minimum-separation instant.
        logging.warning(f"No longitude-equality moment between {t_start} and {t_end}; using minimum-separation instant instead")
        return minimize_scalar(sep, bounds=(t_start, t_end), method='bounded').x

    if sep(jd_start) < delta:
      # Already within the threshold at the start of the scan window -- there
      # is no outside->inside crossing to bracket within [jd_start, jd_end],
      # so every subsequent sample would otherwise hit the not-inside branch
      # and fail to bracket forever (both endpoints on the same side),
      # silently dropping the whole interval. Clamp the start to jd_start.
      inside = True
      t_start = jd_start

    while jd <= jd_end:
      d = sep(jd)
      if not inside and d < delta:
        try:
          t_start = brentq(lambda x: sep(x) - delta, jd - step, jd)
          inside = True
        except ValueError:
          logging.warning(f"Could not bracket start of graha-yuddha at {jd}")
      elif inside and d > delta:
        try:
          t_end = brentq(lambda x: sep(x) - delta, jd - step, jd)
          intervals.append((t_start, find_t_zero(t_start, t_end), t_end))
        except ValueError:
          logging.warning(f"Could not bracket end of graha-yuddha at {jd}")
        inside = False
      jd += step

    if inside:
      # Still inside at the end of the scan window (the period's true exit is
      # beyond jd_end) -- clamp the end to jd_end rather than silently
      # dropping the interval.
      intervals.append((t_start, find_t_zero(t_start, jd_end), jd_end))

    return intervals

  @staticmethod
  def format_dms(value_degrees: float) -> str:
    """Format an angle (in degrees) as D°MM′SS.SS″."""
    total_sec = abs(value_degrees) * 3600
    d = int(total_sec // 3600)
    m = int((total_sec % 3600) // 60)
    s = total_sec % 60
    return f"{d}°{m:02d}′{s:05.2f}″"

  @staticmethod
  def format_arcmin(value_degrees: float) -> str:
    """Format an angle (in degrees, expected to be small) as MM′SS.SS″ (arcminutes not wrapped modulo 60)."""
    total_sec = abs(value_degrees) * 3600
    m = int(total_sec // 60)
    s = total_sec % 60
    return f"{m}′{s:05.2f}″"

  def get_graha_yuddha_details(self, graha1: int, graha2: int, jd: float) -> dict:
    """
    Compute the full set of graha-yuddha (amshu-vimarda) details at the
    moment `jd` of closest approach between graha1 and graha2: their
    center-to-center and disc-to-disc (edge-to-edge) separation, and for each
    graha: (topocentric) longitude (with nakshatra/pada/rashi), latitude,
    motion (gati, direct/retrograde), apparent angular diameter (with
    increasing/decreasing trend), apparent magnitude, and elongation from
    the sun.

    The graha with the larger apparent diameter (i.e. nearer the earth, and
    hence brighter/more prominent) is taken to be the victor (jayI) -- per
    the classical criterion that the smaller, fainter graha is defeated.
    """
    details = {'separation': self.get_angular_separation(graha1, graha2, jd)}
    dt = 0.01
    city = self.panchaanga.city
    sun_lon, _ = Graha.singleton(Graha.SUN).get_topocentric_lon_lat(jd, city.longitude, city.latitude, ayanaamsha_id=self.ayanaamsha_id)
    for graha in (graha1, graha2):
      g = Graha.singleton(graha)
      lon, lat = g.get_topocentric_lon_lat(jd, city.longitude, city.latitude, ayanaamsha_id=self.ayanaamsha_id)
      speed = g.get_speed(jd)
      elongation, diameter, magnitude = g.get_phenomena(jd, geo_lon=city.longitude, geo_lat=city.latitude)
      _, diameter_next, _ = g.get_phenomena(jd + dt, geo_lon=city.longitude, geo_lat=city.latitude)
      nak_index = int(lon // zodiac.AngaType.NAKSHATRA.arc_length) + 1
      pada = int((lon % zodiac.AngaType.NAKSHATRA.arc_length) // (zodiac.AngaType.NAKSHATRA.arc_length / 4)) + 1
      rashi_index = int(lon // zodiac.AngaType.RASHI.arc_length) + 1
      elong_diff = ((lon - sun_lon + 180) % 360) - 180
      details[graha] = {
          'longitude': lon,
          'nakshatra': names.NAMES['NAKSHATRA_NAMES']['sa'][sanscript.roman.HK_DRAVIDIAN][nak_index],
          'pada': pada,
          'rashi': names.NAMES['RASHI_NAMES']['sa'][sanscript.roman.HK_DRAVIDIAN][rashi_index],
          'latitude': lat,
          'lat_dir': 'S' if lat < 0 else 'N',
          'speed': speed,
          'motion': 'vakra' if speed < 0 else 'Rju',
          'diameter': diameter,
          'diameter_trend': 'increasing' if diameter_next > diameter else 'decreasing',
          'magnitude': magnitude,
          'elongation': elongation,
          'elong_dir': 'W' if elong_diff < 0 else 'E',
      }
    # Disc (rim-to-rim) separation: center-to-center separation minus the sum
    # of the two angular radii -- the actual visible gap between the discs,
    # as opposed to 'separation' above (a center-to-center distance).
    details['disc_separation'] = details['separation'] - (details[graha1]['diameter'] + details[graha2]['diameter']) / 2
    details['winner'] = graha1 if details[graha1]['diameter'] >= details[graha2]['diameter'] else graha2
    details['loser'] = graha2 if details['winner'] == graha1 else graha1
    return details

  def get_graha_events_log_path(self) -> str:
    """Default path for the graha-events (maudhya, graha-yuddha, ...) log file."""
    city_str = self.panchaanga.city.name.replace(' ', '').replace('/', '_')
    fname = f"{city_str}_{self.panchaanga.year}-graha-events.log"
    return os.path.expanduser(os.path.join("~/Documents/jyotisha", fname))

  def add_graha_events_log_handler(self, log_path: str = None) -> str:
    """
    Ensure graha_events_logger writes to `log_path` (or get_graha_events_log_path()
    if not given), and return the path used. Safe to call repeatedly -- a given
    file is only attached once.
    """
    log_path = os.path.abspath(log_path or self.get_graha_events_log_path())
    if not any(isinstance(h, logging.FileHandler) and h.baseFilename == log_path for h in graha_events_logger.handlers):
      os.makedirs(os.path.dirname(log_path), exist_ok=True)
      handler = logging.FileHandler(log_path)
      handler.setFormatter(logging.Formatter('%(message)s'))
      graha_events_logger.addHandler(handler)
    return log_path

  def format_graha_event_report(self, event_label: str, graha1: int, graha2: int, jd: float, details: dict, include_winner: bool = True) -> str:
    """
    Render `details` (as returned by get_graha_yuddha_details) as a
    human-readable multi-line report, in the spirit of:

      Date: 2021-Mar-05 08:57 -
        Amshuvimarda ,   0°19'42.70" separation
        Guru   , lat:    0°35'08.87" S
                 gati:     13'28.59" riju
                 dia:       0'32.48" increasing
        ...
        Elongation:     27°13'32.29" W
    """
    tz = self.panchaanga.city.get_timezone_obj()
    disc_sep = details['disc_separation']
    disc_sep_str = ("overlapping by " + self.format_dms(disc_sep)) if disc_sep < 0 else self.format_dms(disc_sep)
    lines = [
        f"{event_label}",
        f"Date: {tz.julian_day_to_local_time_str(jd)} -",
        f"  Separation (center-to-center): {self.format_dms(details['separation'])}",
        f"  Separation (disc/edge-to-edge): {disc_sep_str}",
    ]
    for graha in (graha1, graha2):
      d = details[graha]
      name = GRAHA_NAMES.get(graha, graha)
      lines.append(f"  {name}, longitude: {self.format_dms(d['longitude'])} {d['nakshatra']}-{d['pada']} {d['rashi']}")
      lines.append(f"           lat: {self.format_dms(d['latitude'])} {d['lat_dir']}")
      lines.append(f"           gati: {self.format_arcmin(d['speed'])} {d['motion']}")
      lines.append(f"           dia: {self.format_arcmin(d['diameter'])} {d['diameter_trend']}")
      lines.append(f"           magnitude: {d['magnitude']:+.2f}")
      lines.append(f"           elongation: {self.format_dms(d['elongation'])} {d['elong_dir']}")
    if include_winner:
      lines.append(f"  jayI (victor): {GRAHA_NAMES.get(details['winner'], details['winner'])}")
    return "\n".join(lines) + "\n"

  def _get_general_graha_yuddha_note(self, script):
    """Returns (detailed, shlokas) from the graha-yuddha-sAmAnya-niyamAH rule, or ('', '') if
    absent -- mirrors set_jupiter_transits' own inline fetch of puSkara-sAmAnya-niyamAH's
    description dict, which also pulls both detailed and shlokas rather than just detailed."""
    rule = self.rules_collection.name_to_rule.get('graha-yuddha-sAmAnya-niyamAH')
    if rule is None:
      return '', ''
    general_note_dict = rule.get_description_dict(script=script)
    return general_note_dict.get('detailed', '').strip(), general_note_dict.get('shlokas', '')

  def add_graha_yuddhas(self, log_path=None):
    TARA_GRAHAS = (Graha.MERCURY, Graha.VENUS, Graha.MARS, Graha.JUPITER, Graha.SATURN)
    log_path = self.add_graha_events_log_handler(log_path)
    from jyotisha.panchaanga.temporal.festival import graha_yuddha_description
    general_note, general_shlokas = self._get_general_graha_yuddha_note(sanscript.DEVANAGARI)

    for graha1 in TARA_GRAHAS:
      for graha2 in TARA_GRAHAS:
        if graha1 < graha2:
          intervals = self.compute_yuddha_intervals(graha1, graha2, self.panchaanga.jd_start, self.panchaanga.jd_end, delta=1.0)
          for t_start, t_zero, t_end in intervals:
            if not (self.panchaanga.jd_start < t_zero < self.panchaanga.jd_end):
              continue
            fday = int(t_zero - self.daily_panchaangas[0].julian_day_start)
            if t_zero < self.daily_panchaangas[fday].jd_sunrise:
              fday -= 1

            details = self.get_graha_yuddha_details(graha1, graha2, t_zero)
            graha_events_logger.info(self.format_graha_event_report(
                event_label=f"graha-yuddhaH ({GRAHA_NAMES[graha1]}-{GRAHA_NAMES[graha2]})", graha1=graha1, graha2=graha2,
                jd=t_zero, details=details))

            # Both grahas share the same longitude at t_zero by definition, so
            # either side's nakshatra/rashi identifies where the yuddha peaks.
            peak_rashi = details[graha1]['rashi']
            peak_nakshatra = details[graha1]['nakshatra']
            description = graha_yuddha_description.describe_graha_yuddha(
                graha1=graha1, graha2=graha2, details=details, general_note=general_note, shlokas=general_shlokas)
            fest = FestivalInstance(
                name=f"graha-yuddhaH~(★{GRAHA_NAMES[details['winner']]}-{GRAHA_NAMES[details['loser']]},~{peak_nakshatra}~{peak_rashi})",
                interval=Interval(jd_start=t_start, jd_end=t_end),
                description=description,
            )
            self.panchaanga.add_festival_instance(fest, date=self.daily_panchaangas[fday].date)

  def _get_general_eclipse_note(self, script):
    rule = self.rules_collection.name_to_rule.get('grahaNa-sAmAnya-niyamAH')
    if rule is None:
      return ''
    return rule.get_description_dict(script=script).get('detailed', '').strip()

  def _render_eclipse_description(self, template_rule_id, blurb, fields):
    """Render `fields` (from eclipse_description.solar_eclipse_fields/lunar_eclipse_fields) into
    `template_rule_id` (sUrya-grahaNa-varNanam/candra-grahaNa-varNanam), and assemble the full
    description dict -- mirroring _render_maudhya_family_description, except `blurb` is passed
    in ready-made (see eclipse_description module docstring) rather than templated."""
    from jyotisha.panchaanga.temporal.festival import eclipse_description, template_description
    fields = dict(fields, general_note=self._get_general_eclipse_note(sanscript.DEVANAGARI))
    rule = self.rules_collection.name_to_rule.get(template_rule_id)
    detailed = template_description.render_template(rule, **fields).strip()
    return {
        'blurb': blurb, 'detailed': detailed, 'image': '',
        'references': eclipse_description.REFERENCE_NOTE, 'url': '', 'shlokas': '',
    }

  def _yaama_niyama_start(self, fday, jd_contact_start, n_yaamas):
    from jyotisha.panchaanga.temporal.festival import eclipse_description
    if fday - 1 < 0 or fday + 1 >= len(self.daily_panchaangas):
      return None
    prev_edf = self.daily_panchaangas[fday - 1].day_length_based_periods.eight_fold_division
    edf = self.daily_panchaangas[fday].day_length_based_periods.eight_fold_division
    yaama_intervals = prev_edf.ahar_yaama + prev_edf.raatri_yaama + edf.ahar_yaama + edf.raatri_yaama
    return eclipse_description.yaama_aligned_start(yaama_intervals, jd_contact_start, n_yaamas)

  def compute_solar_eclipses(self):
    if 'sUrya-grahaNam' not in self.rules_collection.name_to_rule:
      return
    from jyotisha.panchaanga.temporal.festival import eclipse_description
    from jyotisha.panchaanga.temporal.zodiac import NakshatraDivision
    jd = self.panchaanga.jd_start
    while 1:
      next_eclipse_sol = self.panchaanga.city.get_solar_eclipse_time(jd_start=jd)
      if next_eclipse_sol is None:
        break
      jd = next_eclipse_sol.greatest_jd
      jd_eclipse_solar_start = next_eclipse_sol.first_contact_jd
      jd_eclipse_solar_end = next_eclipse_sol.fourth_contact_jd
      # -1 is to not miss an eclipse that occurs after sunset on 31-Dec!
      if jd_eclipse_solar_start > self.panchaanga.jd_end + 1:
        break
      else:
        fday = int(jd_eclipse_solar_end - self.daily_panchaangas[0].julian_day_start)
        suff = 'a'
        jd_contact_start = jd_eclipse_solar_start
        jd_contact_end = jd_eclipse_solar_end
        if (jd_eclipse_solar_start < self.daily_panchaangas[fday].jd_sunrise):
          # Grastodaya
          suff = 'Odaya'
          jd_eclipse_solar_start = self.daily_panchaangas[fday].jd_sunrise
        if jd_eclipse_solar_end > self.daily_panchaangas[fday].jd_sunset:
          # Grastastamana
          suff = 'Astamana'
          jd_eclipse_solar_end = self.daily_panchaangas[fday].jd_sunset
        if jd_eclipse_solar_start == 0.0 or jd_eclipse_solar_end == 0.0:
          # Move towards the next eclipse... at least the next new
          # moon (>=25 days away)
          jd += MIN_DAYS_NEXT_ECLIPSE
          continue
        if abs (Graha.singleton(Graha.SUN).get_longitude(jd_eclipse_solar_end) - Graha.singleton(Graha.RAHU).get_longitude(
            jd_eclipse_solar_end)) < 10:
          grasta = 'rAhumukhagrast'
        else:
          grasta = 'rAhupucchagrast'
        solar_eclipse_str = 'sUrya-grahaNam~(' + grasta + suff + ')'
        is_cudamani = self.daily_panchaangas[fday].date.get_weekday() == 0
        if is_cudamani:
          solar_eclipse_str = '★cUDAmaNi-' + solar_eclipse_str
        eclipse_angas = NakshatraDivision(jd, ayanaamsha_id=self.ayanaamsha_id)
        niyama_start_jd = self._yaama_niyama_start(fday, jd_contact_start, eclipse_description.SOLAR_NIYAMA_YAAMAS_BEFORE)
        blurb, fields = eclipse_description.solar_eclipse_fields(
          grasta=grasta, suff=suff, is_cudamani=is_cudamani, magnitude=next_eclipse_sol.magnitude, retflag=next_eclipse_sol.retflag,
          jd_contact_start=jd_contact_start, jd_contact_end=jd_contact_end,
          nakshatra_index=eclipse_angas.get_anga(AngaType.NAKSHATRA).index, rashi_index=eclipse_angas.get_anga(AngaType.RASHI).index,
          niyama_start_jd=niyama_start_jd, tz=self.panchaanga.city.get_timezone_obj())
        description = self._render_eclipse_description('sUrya-grahaNa-varNanam', blurb, fields)
        names = eclipse_description.sanskrit_name(luminary_sa='सूर्य', grasta=grasta, suff=suff, is_cudamani=is_cudamani)
        fest = FestivalInstance(name=solar_eclipse_str, interval=Interval(jd_start=jd_eclipse_solar_start, jd_end=jd_eclipse_solar_end),
                                 description=description, names=names)
      self.panchaanga.add_festival_instance(festival_instance=fest, date=self.daily_panchaangas[fday].date)
      jd = jd + MIN_DAYS_NEXT_ECLIPSE

  def compute_lunar_eclipses(self):
    if '★cUDAmaNi-candra-grahaNam' not in self.rules_collection.name_to_rule:
      return
      # Set location
    from jyotisha.panchaanga.temporal.festival import eclipse_description
    from jyotisha.panchaanga.temporal.zodiac import NakshatraDivision
    jd = self.panchaanga.jd_start

    while 1:
      next_eclipse_lun = self.panchaanga.city.get_lunar_eclipse_time(jd)
      if next_eclipse_lun is None:
        break
      jd = next_eclipse_lun.greatest_jd
      jd_eclipse_lunar_start = next_eclipse_lun.first_contact_jd  # umbral begin
      jd_eclipse_lunar_end = next_eclipse_lun.fourth_contact_jd  # umbral end
      jd_contact_start = next_eclipse_lun.penumbral_start_jd  # penumbral begin (eclipse begin)
      jd_contact_end = next_eclipse_lun.penumbral_end_jd  # penumbral end (eclipse end)

      if jd > self.panchaanga.jd_end:
        break

      if jd_eclipse_lunar_start == 0.0 or jd_eclipse_lunar_end == 0.0:
        # Penumbral-only eclipse (no umbral phase).  The previous
        # swisseph-based code skipped these (0.0 umbral contacts); preserve
        # that behaviour for now.
        # Move towards the next eclipse... at least the next full
        # moon (>=25 days away)
        jd += MIN_DAYS_NEXT_ECLIPSE
        continue

      suff = 'a'
      # Grastodaya / grastastamana: umbral phase already in progress at
      # moonrise / still in progress at moonset.
      moonrise_jd = self.panchaanga.city.get_rising_time(julian_day_start=jd_eclipse_lunar_start - 0.3, body=Graha.MOON)
      if moonrise_jd and jd_eclipse_lunar_start < moonrise_jd <= jd_eclipse_lunar_end:
        suff = 'Odaya'
        jd_eclipse_lunar_start = moonrise_jd
      else:
        moonset_jd = self.panchaanga.city.get_setting_time(julian_day_start=jd_eclipse_lunar_start, body=Graha.MOON)
        if moonset_jd and jd_eclipse_lunar_start < moonset_jd < jd_eclipse_lunar_end:
          suff = 'Astamana'
          jd_eclipse_lunar_end = moonset_jd

      # fday = int(floor(jd_eclipse_lunar_start) - floor(self.panchaanga.jd_start) + 1)
      fday = int(jd_eclipse_lunar_start - self.daily_panchaangas[0].julian_day_start)
      if jd_eclipse_lunar_start < self.daily_panchaangas[fday].jd_sunrise:
        fday -= 1

      # print '%%', jd, fday, self.date_str_to_panchaanga[fday].jd_sunrise,
      # self.date_str_to_panchaanga[fday-1].jd_sunrise, eclipse_lunar_start,
      # eclipse_lunar_end

      if abs (Graha.singleton(Graha.MOON).get_longitude(jd_eclipse_lunar_end) - Graha.singleton(Graha.RAHU).get_longitude(
            jd_eclipse_lunar_end)) < 10:
        grasta = 'rAhumukhagrast'
      else:
        grasta = 'rAhupucchagrast'

      lunar_eclipse_str = 'candra-grahaNam~(' + grasta + suff + ')'
      is_cudamani = self.daily_panchaangas[fday].date.get_weekday() == 1
      if is_cudamani:
        lunar_eclipse_str = '★cUDAmaNi-' + lunar_eclipse_str

      # Penumbral contact times (tret[6]/tret[7]) may be unset for a below-horizon
      # partial phase; fall back to the (possibly moonrise/moonset-clipped) display
      # interval so the food-restriction window isn't computed relative to jd=0.0.
      if not jd_contact_start:
        jd_contact_start = jd_eclipse_lunar_start
      if not jd_contact_end:
        jd_contact_end = jd_eclipse_lunar_end

      eclipse_angas = NakshatraDivision(jd, ayanaamsha_id=self.ayanaamsha_id)
      niyama_start_jd = self._yaama_niyama_start(fday, jd_contact_start, eclipse_description.LUNAR_NIYAMA_YAAMAS_BEFORE)
      blurb, fields = eclipse_description.lunar_eclipse_fields(
        grasta=grasta, suff=suff, is_cudamani=is_cudamani,
        magnitude=next_eclipse_lun.magnitude, retflag=next_eclipse_lun.retflag,
        jd_contact_start=jd_contact_start, jd_contact_end=jd_contact_end,
        nakshatra_index=eclipse_angas.get_anga(AngaType.NAKSHATRA).index, rashi_index=eclipse_angas.get_anga(AngaType.RASHI).index,
        niyama_start_jd=niyama_start_jd, tz=self.panchaanga.city.get_timezone_obj())
      description = self._render_eclipse_description('candra-grahaNa-varNanam', blurb, fields)
      names = eclipse_description.sanskrit_name(luminary_sa='चन्द्र', grasta=grasta, suff=suff, is_cudamani=is_cudamani)
      fest = FestivalInstance(name=lunar_eclipse_str, interval=Interval(jd_start=jd_eclipse_lunar_start, jd_end=jd_eclipse_lunar_end),
                               description=description, names=names)
      logging.warning(f'Lunar eclipse: {jd_eclipse_lunar_start} → {jd_eclipse_lunar_end}')
      self.panchaanga.add_festival_instance(festival_instance=fest, date=self.daily_panchaangas[fday].date)
      jd += MIN_DAYS_NEXT_ECLIPSE

  def set_jupiter_transits(self):
    if 'guru-saGkrAntiH' not in self.rules_collection.name_to_rule:
      return
    from jyotisha.panchaanga.temporal.festival import pushkara_description
    general_note_rule = self.rules_collection.name_to_rule.get('puSkara-sAmAnya-niyamAH')
    if general_note_rule is not None:
      general_note_dict = general_note_rule.get_description_dict(script=sanscript.DEVANAGARI)
      pushkara_general_note = general_note_dict['detailed']
      pushkara_shlokas = general_note_dict['shlokas']
      # No individual river TOML file exists anymore (all 72 were collapsed into this one
      # boilerplate) -- point the "edit this file" link at the boilerplate instead of leaving
      # it blank.
      pushkara_references = general_note_dict['references']
      pushkara_url = general_note_dict['url']
    else:
      pushkara_general_note = ''
      pushkara_shlokas = ''
      pushkara_references = ''
      pushkara_url = ''

    def _get_river_legend_dict(rashi_index):
      """A river's own `<river>-puSkara-viSeSaH` entry (e.g. notable temples/ghats where that
      river's puSkaram is specially celebrated), if one exists -- same for all 4 (role x stage)
      instances of that river, unlike the role/stage-specific closing sentence."""
      river_hk = names.NAMES['PUSHKARA_NAMES']['sa'][sanscript.roman.HK_DRAVIDIAN][rashi_index]
      river_legend_rule = self.rules_collection.name_to_rule.get('%s-puSkara-viSeSaH' % river_hk.replace('/', '__'))
      if river_legend_rule is None:
        return {}
      return river_legend_rule.get_description_dict(script=sanscript.DEVANAGARI)

    def _add_pushkara_instance(rashi_index, role, stage, date):
      dp = self.panchaanga.date_str_to_panchaanga.get(date.get_date_str())
      if dp is None:
        return
      river_dict = _get_river_legend_dict(rashi_index)
      # Both the river's own `-puSkara-viSeSaH` file (if any -- an invitation to fill it in,
      # same as Ekadashi/Anadhyayana's stubs) and the shared boilerplate contribute to this
      # description -- show edit links for both.
      url = ' '.join(dict.fromkeys(u for u in (river_dict.get('url', ''), pushkara_url) if u))
      fest = PushkaraFestivalInstance(rashi_index=rashi_index, role=role, stage=stage,
                                       interval=dp.get_interval(interval_id="full_day"),
                                       general_note=pushkara_general_note, shlokas=pushkara_shlokas,
                                       references=pushkara_references, url=url,
                                       legend=river_dict.get('detailed', '').strip())
      self.panchaanga.add_festival_instance(festival_instance=fest, date=date)

    jd_end = self.panchaanga.jd_start + self.panchaanga.duration + 13
    check_window = 400  # Max t between two Jupiter transits is ~396 (checked across 180y)
    # Let's check for transitions in a relatively large window
    # to finalise what is the FINAL transition post retrograde movements
    transits = Graha.singleton(Graha.JUPITER).get_transits(self.panchaanga.jd_start - 13, jd_end + check_window, anga_type=AngaType.RASHI,
                                                           ayanaamsha_id=self.ayanaamsha_id)
    if len(transits) > 0:
      for i, transit in enumerate(transits):
        (jd_transit, rashi1, rashi2) = (transit.jd, transit.value_1, transit.value_2)
        if self.panchaanga.jd_start - 13 < jd_transit < jd_end:
          fday = int(jd_transit - self.daily_panchaangas[0].julian_day_start)
          if jd_transit < self.daily_panchaangas[fday].jd_sunrise:
            fday -= 1
          fest = TransitionFestivalInstance(name='guru-saGkrAntiH',
            status_1_hk=names.NAMES['RASHI_NAMES']['sa'][sanscript.roman.HK_DRAVIDIAN][rashi1],
            status_2_hk=names.NAMES['RASHI_NAMES']['sa'][sanscript.roman.HK_DRAVIDIAN][rashi2], interval
            =Interval(jd_start=jd_transit, jd_end=None))
          self.panchaanga.add_festival_instance(festival_instance=fest, date=self.daily_panchaangas[fday].date)
          if (rashi1 % 12 + 1) == rashi2 and ((transits[i + 1].value_1 % 12) + 1) == transits[i + 1].value_2:
            # Considering only non-retrograde transits for pushkara computations
            # logging.debug('Non-retrograde transit; we have a pushkaram!')
            (madhyanha_start, madhyaahna_end) = interval.get_interval(self.daily_panchaangas[fday].jd_sunrise,
                                                                                                   self.daily_panchaangas[fday].jd_sunset, 2, 5).to_tuple()
            if jd_transit < madhyaahna_end:
              fday_pushkara = fday
            else:
              fday_pushkara = fday + 1
            pushkara_date = self.daily_panchaangas[fday_pushkara].date
            _add_pushkara_instance(rashi_index=rashi2, role=pushkara_description.ROLE_ADYA, stage=pushkara_description.STAGE_ARAMBHAH, date=pushkara_date)
            _add_pushkara_instance(rashi_index=rashi2, role=pushkara_description.ROLE_ADYA, stage=pushkara_description.STAGE_SAMAPANAM, date=pushkara_date + 11)
            _add_pushkara_instance(rashi_index=rashi1, role=pushkara_description.ROLE_ANTYA, stage=pushkara_description.STAGE_SAMAPANAM, date=pushkara_date - 1)
            _add_pushkara_instance(rashi_index=rashi1, role=pushkara_description.ROLE_ANTYA, stage=pushkara_description.STAGE_ARAMBHAH, date=pushkara_date - 12)

  def set_other_graha_transits(self):
    if 'guru-saGkrAntiH' not in self.rules_collection.name_to_rule:
      return 
    jd_end = self.panchaanga.jd_start + self.panchaanga.duration 
    GRAHA_NAMES = {Graha.VENUS: 'zukraH', Graha.MERCURY: 'budhaH', Graha.MARS: 'aGgArakaH', 
        Graha.SATURN: 'zaniH', Graha.RAHU: 'rAhuH', Graha.KETU: 'kEtuH'}
    
    for graha in Graha.MERCURY, Graha.VENUS, Graha.MARS, Graha.SATURN, Graha.RAHU:
      transits = Graha.singleton(graha).get_transits(self.panchaanga.jd_start, jd_end, anga_type=AngaType.RASHI,
                                                           ayanaamsha_id=self.ayanaamsha_id)
      if len(transits) > 0:
        for i, transit in enumerate(transits):
          (jd_transit, rashi1, rashi2) = (transit.jd, transit.value_1, transit.value_2)
          if self.panchaanga.jd_start < jd_transit < jd_end:
            fday = int(jd_transit - self.daily_panchaangas[0].julian_day_start)
            if jd_transit < self.daily_panchaangas[fday].jd_sunrise:
              fday -= 1
            fest = TransitionFestivalInstance(name='%s-saGkrAntiH' % GRAHA_NAMES[graha][:-1],
              status_1_hk=names.NAMES['RASHI_NAMES']['sa'][sanscript.roman.HK_DRAVIDIAN][rashi1], 
              status_2_hk=names.NAMES['RASHI_NAMES']['sa'][sanscript.roman.HK_DRAVIDIAN][rashi2], interval
              =Interval(jd_start=jd_transit, jd_end=None))
            self.panchaanga.add_festival_instance(festival_instance=fest, date=self.daily_panchaangas[fday].date)



MIN_DAYS_NEXT_ECLIPSE = 25

# Essential for depickling to work.
common.update_json_class_index(sys.modules[__name__])
