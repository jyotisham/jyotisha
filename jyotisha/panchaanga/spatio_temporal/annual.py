import logging
import os
import sys
import traceback

from jyotisha.panchaanga.spatio_temporal import periodical
from jyotisha.panchaanga.spatio_temporal.periodical import Panchaanga
from jyotisha.panchaanga.temporal import ComputationSystem, set_constants, time, era
from jyotisha.panchaanga.temporal.festival.rules import RulesRepo
from jyotisha.panchaanga.temporal.time import Date, Timezone
from jyotisha.panchaanga.temporal.body import Graha
from jyotisha.panchaanga.temporal.zodiac import AngaSpanFinder, Ayanamsha
from sanskrit_data.schema import common
from jyotisha.panchaanga.temporal.zodiac.angas import AngaType

common.update_json_class_index(sys.modules[__name__])

set_constants()


def load_panchaanga(fname, fallback_fn):
  try:
    panchaanga = Panchaanga.read_from_file(filename=fname, name_to_json_class_index_extra={"Panchangam": periodical.Panchaanga})
  except Exception:
    # A cache file written by a different jyotisha version can reference a
    # jsonClass (e.g. a since-added/renamed FestivalInstance subclass) that
    # isn't in this process's json_class_index, which raises a bare KeyError
    # deep inside sanskrit_data's deserialization -- well before the version
    # field below is ever inspected. Any such failure means the cache is
    # incompatible with the running code, so fall back exactly as the
    # explicit-version-mismatch case below does.
    logging.warning("Precomputed Panchanga at %s could not be deserialized (likely written by an incompatible jyotisha version); recomputing." % fname)
    logging.debug(traceback.format_exc())
    return fallback_fn()
  logging.info('Loaded pre-computed panchaanga from %s.' % fname)
  if getattr(panchaanga, 'version', None) is None or panchaanga.version != periodical.Panchaanga.LATEST_VERSION:
    logging.warning("Precomputed Panchanga obsolete.")
    return fallback_fn()
  else:
    panchaanga.dump_to_file(filename=fname)
    return panchaanga
  
def get_kali_year_jds(year):
  """
  Returns the start and end Julian days for the given Kali year.
  """
  start_year_civil = year - era.get_year_0_offset(era_id=era.ERA_KALI)
  anga_span_finder = AngaSpanFinder.get_cached(ayanaamsha_id=Ayanamsha.CHITRA_AT_180, anga_type=AngaType.GRAHA_RASHI[Graha.SUN])
  start_mesha = anga_span_finder.find(jd1=time.utc_gregorian_to_jd(Date(year=start_year_civil, month=2, day=1)), jd2=time.utc_gregorian_to_jd(Date(year=start_year_civil, month=7, day=1)), target_anga_id=1)
  end_mina = anga_span_finder.find(jd1=time.utc_gregorian_to_jd(Date(year=start_year_civil  + 1, month=1, day=1)), jd2=time.utc_gregorian_to_jd(Date(year=start_year_civil + 1, month=6, day=1)), target_anga_id=1)
  return start_mesha.jd_start, end_mina.jd_start

def get_panchaanga_for_kali_year(city, year, precomputed_json_dir="~/Documents/jyotisha", computation_system: ComputationSystem = None, allow_precomputed=True, recompute_festivals=True, include_next_year_first_day=False):
  year = int(year)
  # A year computed with the next year's first day is a different panchaanga (one day longer), so it
  # is cached apart; and an obsolete or unreadable cache file is recomputed with the same request.
  # Before, the fallback dropped include_next_year_first_day, and the file it then wrote served
  # later callers who had asked for the extra day.
  suffix = '__with_next_year_first_day' if include_next_year_first_day else ''
  fname = os.path.expanduser('%s/%s__kali_%s__%s%s.json' % (precomputed_json_dir, city.name, year, computation_system, suffix))
  if os.path.isfile(fname) and allow_precomputed:
    fn = lambda: get_panchaanga_for_kali_year(city=city, year=year, precomputed_json_dir=precomputed_json_dir,
                                               computation_system=computation_system, allow_precomputed=False,
                                               include_next_year_first_day=include_next_year_first_day)
    panchaanga = load_panchaanga(fname=fname, fallback_fn=fn)
    # Fest repos to be used might have changed in this call.
    panchaanga.computation_system = computation_system
    if recompute_festivals:
      panchaanga.update_festival_details(compute_shraaddha_tithis=True)
    return panchaanga
  else:
    logging.info('No precomputed data available or allowed. Computing panchaanga...\n')
    mesha_start, mina_end = get_kali_year_jds(year=year)
    jd_next_sunset_start_mesha = city.get_setting_time(julian_day_start=mesha_start, body=Graha.SUN)
    jd_preceding_sunset_end_mina = city.get_setting_time(julian_day_start=mina_end - 1, body=Graha.SUN)
    tz = Timezone(city.timezone)
    panchaanga = periodical.Panchaanga(city=city, start_date=tz.julian_day_to_local_time(julian_day=jd_next_sunset_start_mesha), end_date=tz.julian_day_to_local_time(julian_day=jd_preceding_sunset_end_mina + include_next_year_first_day), year_type = era.ERA_KALI, computation_system=computation_system, recompute_festivals=False)
    panchaanga.update_festival_details(compute_shraaddha_tithis=True)
    panchaanga.year = year
    # Festival data may be updated more frequently and a precomputed panchaanga may go out of sync. Hence we keep this method separate.
    logging.info('Writing computed panchaanga to %s...\n' % fname)

    try:
      panchaanga.dump_to_file(filename=fname)
    except EnvironmentError:
      logging.warning("Not able to save.")
      logging.error(traceback.format_exc())
    return panchaanga


def get_panchaanga_for_shaka_year(city, year, precomputed_json_dir="~/Documents/jyotisha", computation_system: ComputationSystem = None, allow_precomputed=True):
  fname = os.path.expanduser('%s/%s__shaka_%s__%s.json' % (precomputed_json_dir, city.name, year, computation_system))
  if os.path.isfile(fname) and allow_precomputed:
    fn = lambda: get_panchaanga_for_shaka_year(city=city, year=year, precomputed_json_dir=precomputed_json_dir,
                                               computation_system=computation_system, allow_precomputed=False)
    panchaanga = load_panchaanga(fname=fname, fallback_fn=fn)
    # Fest repos to be used might have changed in this call.
    panchaanga.computation_system = computation_system
    panchaanga.update_festival_details(compute_shraaddha_tithis=True)
    return panchaanga
  else:
    logging.info('No precomputed data available. Computing panchaanga...\n')
    SHAKA_CIVIL_ERA_DIFF = 78
    start_year_civil = year + era.get_year_0_offset(era_id=era.ERA_SHAKA)
    anga_span_finder = AngaSpanFinder.get_cached(ayanaamsha_id=Ayanamsha.ASHVINI_STARTING_0, anga_type=AngaType.GRAHA_RASHI[Graha.SUN])
    start_equinox = anga_span_finder.find(jd1=time.utc_gregorian_to_jd(Date(year=start_year_civil, month=3, day=1)), jd2=time.utc_gregorian_to_jd(Date(year=start_year_civil, month=5, day=1)), target_anga_id=1)
    end_equinox = anga_span_finder.find(jd1=time.utc_gregorian_to_jd(Date(year=start_year_civil  + 1, month=3, day=1)), jd2=time.utc_gregorian_to_jd(Date(year=start_year_civil + 1, month=5, day=1)), target_anga_id=1)
    tz = Timezone(city.timezone)
    panchaanga = periodical.Panchaanga(city=city, start_date=tz.julian_day_to_local_time(julian_day=start_equinox.jd_start), end_date=tz.julian_day_to_local_time(julian_day=end_equinox.jd_start), year_type = era.ERA_SHAKA, computation_system=computation_system)
    panchaanga.year = year
    # Festival data may be updated more frequently and a precomputed panchaanga may go out of sync. Hence we keep this method separate.
    logging.info('Writing computed panchaanga to %s...\n' % fname)

    try:
      panchaanga.dump_to_file(filename=fname)
    except EnvironmentError:
      logging.warning("Not able to save.")
      logging.error(traceback.format_exc())
    return panchaanga


def get_panchaanga_for_civil_year(city, year, precomputed_json_dir="~/Documents/jyotisha",
                                  computation_system: ComputationSystem = None, allow_precomputed=True):
  fname = os.path.expanduser('%s/%s__gregorian_%s__%s.json' % (precomputed_json_dir, city.name, year, computation_system)) if precomputed_json_dir else None
  if fname and os.path.isfile(fname) and allow_precomputed:
    fn = lambda: get_panchaanga_for_civil_year(city=city, year=year, precomputed_json_dir=precomputed_json_dir,
                                            computation_system=computation_system, allow_precomputed=False)
    panchaanga = load_panchaanga(fname=fname, fallback_fn=fn)
    return panchaanga
  else:
    logging.info('No precomputed data available or allowed. Computing panchaanga...\n')
    panchaanga = periodical.Panchaanga(city=city, start_date='%d-01-01' % year, end_date='%d-12-31' % year, year_type = era.ERA_GREGORIAN, computation_system=computation_system)
    panchaanga.year = year
    if fname:
      logging.info('Writing computed panchaanga to %s...\n' % fname)
      panchaanga.dump_to_file(filename=fname)
    return panchaanga


def get_panchaanga_for_year(city, year, year_type, computation_system, allow_precomputed=True, precomputed_json_dir="~/Documents/jyotisha"):
  if year_type == era.ERA_GREGORIAN:
    return get_panchaanga_for_civil_year(city=city, year=year, computation_system=computation_system, allow_precomputed=allow_precomputed, precomputed_json_dir=precomputed_json_dir)
  elif year_type == era.ERA_KALI:
    return get_panchaanga_for_kali_year(city=city, year=year, computation_system=computation_system, allow_precomputed=allow_precomputed)
  elif year_type == era.ERA_SHAKA:
    return get_panchaanga_for_shaka_year(city=city, year=year, computation_system=computation_system, allow_precomputed=allow_precomputed)


def get_panchaanga_for_given_dates(city, start_date, end_date, precomputed_json_dir="~/Documents/jyotisha",
                                  computation_system: ComputationSystem = None, allow_precomputed=True):
  fname = os.path.expanduser('%s/%s__%s-%s__%s.json' % (precomputed_json_dir, city.name, start_date, end_date, computation_system))
  if os.path.isfile(fname) and allow_precomputed:
    fn = lambda: get_panchaanga_for_given_dates(city=city, start_date=start_date, end_date=end_date,
                                                precomputed_json_dir=precomputed_json_dir,
                                                computation_system=computation_system, allow_precomputed=False)
    panchaanga = load_panchaanga(fname=fname, fallback_fn=fn)
    return panchaanga
  else:
    logging.info('No precomputed data available or allowed. Computing panchaanga...\n')
    panchaanga = periodical.Panchaanga(city=city, start_date=start_date, end_date=end_date, computation_system=computation_system)
    logging.info('Writing computed panchaanga to %s...\n' % fname)

    panchaanga.dump_to_file(filename=fname)
    return panchaanga


