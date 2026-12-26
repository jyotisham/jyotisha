"""get_panchaanga_for_kali_year's cache: a year asked for with the next year's first day must keep that
day when its cache file is obsolete and recomputed, and must not be served a file written without it.
The astronomy is stubbed out; only the caching logic runs."""
import os

from jyotisha.panchaanga.spatio_temporal import annual


class _City:
  name = "Testpur"
  timezone = "Asia/Kolkata"

  def get_setting_time(self, julian_day_start, body):
    return julian_day_start


class _Timezone:
  def __init__(self, name):
    pass

  def julian_day_to_local_time(self, julian_day):
    return julian_day


class _Panchaanga:
  """Records the span it was asked for; dumps a file so that the cache exists afterwards."""
  LATEST_VERSION = "test"
  made = []

  def __init__(self, city, start_date, end_date, **kwargs):
    self.end_date = end_date
    self.computation_system = None
    _Panchaanga.made.append(self)

  def update_festival_details(self, **kwargs):
    pass

  def dump_to_file(self, filename):
    with open(filename, "w") as f:
      f.write(str(self.end_date))


def _stub(monkeypatch, obsolete_files):
  _Panchaanga.made = []
  monkeypatch.setattr(annual, "get_kali_year_jds", lambda year: (100.0, 465.0))
  monkeypatch.setattr(annual, "Timezone", _Timezone)
  monkeypatch.setattr(annual.periodical, "Panchaanga", _Panchaanga)

  def load(fname, fallback_fn):
    obsolete_files.append(os.path.basename(fname))
    return fallback_fn()  # as load_panchaanga does for an obsolete or unreadable file

  monkeypatch.setattr(annual, "load_panchaanga", load)


def test_obsolete_cache_keeps_next_year_first_day(tmp_path, monkeypatch):
  loaded = []
  _stub(monkeypatch, loaded)
  city = _City()
  first = annual.get_panchaanga_for_kali_year(city=city, year=5130, precomputed_json_dir=str(tmp_path),
                                              computation_system="SYS", include_next_year_first_day=True)
  assert first.end_date == 465.0 - 1 + 1
  # The file now exists; load it as obsolete, so that the fallback recomputes.
  again = annual.get_panchaanga_for_kali_year(city=city, year=5130, precomputed_json_dir=str(tmp_path),
                                              computation_system="SYS", include_next_year_first_day=True)
  assert loaded, "the cache file was not consulted"
  assert again.end_date == first.end_date, "the recomputed year lost the next year's first day"


def test_years_with_and_without_next_day_are_cached_apart(tmp_path, monkeypatch):
  loaded = []
  _stub(monkeypatch, loaded)
  city = _City()
  annual.get_panchaanga_for_kali_year(city=city, year=5130, precomputed_json_dir=str(tmp_path),
                                      computation_system="SYS", include_next_year_first_day=False)
  with_day = annual.get_panchaanga_for_kali_year(city=city, year=5130, precomputed_json_dir=str(tmp_path),
                                                 computation_system="SYS", include_next_year_first_day=True)
  assert not loaded, "a year without the next day's first day was served for one with it"
  assert with_day.end_date == 465.0
  assert sorted(os.listdir(tmp_path)) == ["Testpur__kali_5130__SYS.json",
                                          "Testpur__kali_5130__SYS__with_next_year_first_day.json"]
