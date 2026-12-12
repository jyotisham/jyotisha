"""Tests for jyotisha.panchaanga.temporal.barhaspatya.

Ground truth comes from the worked examples in Sewell & Dikshit,
"The Hindu Calendar", Art. 59 (rules a–d), the Art. 54 kṣaya example
(Saka 1779: Vibhava expunged), Shastri's Saka 1893 check
(Brihatsamhita → 58 Raktaksha), and modern northern-almanac anchors
(Vikram 2028 ↔ 58, Vikram 2083 ↔ 54 Raudra per IMD/Rashtriya Panchang).
"""
import logging

from jyotisha.panchaanga.spatio_temporal import City, daily
from jyotisha.panchaanga.temporal import barhaspatya
from jyotisha.panchaanga.temporal.body import Graha
from jyotisha.panchaanga.temporal.time import Date
from jyotisha.panchaanga.temporal.zodiac import Ayanamsha

logging.disable(logging.CRITICAL)


def test_sewell_example_surya_saka_233():
  # Saka 233 expired = Kali 3412 expired → Raktaksha (58), ending
  # 3 d 32 gh ~2.2 pa after the apparent Mesha-sankranti (Art. 59a).
  assert barhaspatya.samvatsara_index(233, siddhanta="surya") == 58
  end = barhaspatya.end_offset_after_meshasankranti(233, siddhanta="surya")
  assert end["days"] == 3
  assert end["ghatikas"] == 32
  assert abs(end["palas"] - 2.2) < 1.0


def test_sewell_example_arya_saka_230():
  # Saka 230 expired = Kali 3409 expired → Durmati (55), ending
  # 2 d 31 gh ~55.6 pa after the apparent Mesha-sankranti (Art. 59b).
  assert barhaspatya.samvatsara_index(230, siddhanta="arya") == 55
  end = barhaspatya.end_offset_after_meshasankranti(230, siddhanta="arya")
  assert end["days"] == 2
  assert end["ghatikas"] == 31
  assert abs(end["palas"] - 55.6) < 2.0


def test_sewell_example_surya_bija_saka_1436():
  # Saka 1436 expired = Kali 4615 expired → Vrisha (15), ending
  # 3 d 47 gh 40.8 pa after the apparent Mesha-sankranti (Art. 59c).
  assert barhaspatya.samvatsara_index(1436, siddhanta="surya_bija") == 15
  end = barhaspatya.end_offset_after_meshasankranti(1436, siddhanta="surya_bija")
  assert end["days"] == 3
  assert end["ghatikas"] == 47
  assert abs(end["palas"] - 40.8) < 1.0


def test_sewell_kshaya_example_saka_1779():
  # Prabhava current at the beginning of (solar) Saka 1779; Vibhava begins
  # ~3.3 days after Mesha and is expunged, Sukla follows (Art. 54).
  assert barhaspatya.samvatsara_index(1778, siddhanta="surya_bija") == 1
  assert barhaspatya.samvatsara_index(1779, siddhanta="surya_bija") == 3
  assert barhaspatya.kshaya_in_solar_year(1778, siddhanta="surya_bija") == 2
  assert barhaspatya.kshaya_in_solar_year(1779, siddhanta="surya_bija") is None
  end = barhaspatya.end_offset_after_meshasankranti(1778, siddhanta="surya_bija")
  assert abs(end["total_days"] - 3.3) < 0.1


def test_shastri_saka_1893_brihatsamhita():
  # Shastri (Brhat Samhita, Intro p.90): Saka 1893 → 58 Raktaksha (northern),
  # vs 45 Virodhikrt in the southern count.
  assert barhaspatya.samvatsara_index(1893, siddhanta="brihatsamhita") == 58
  # ...while all siddhantas agree here (1971): surya_bija and arya too.
  assert barhaspatya.samvatsara_index(1893, siddhanta="surya_bija") == 58
  assert barhaspatya.samvatsara_index(1893, siddhanta="arya") == 58


def test_modern_north_1971_and_2026():
  # Solar Saka 1893 (1971-72): northern 58 = southern 45 + 13 (all rules agree).
  # Solar Saka 1948 (2026-27, Vikram 2083): Arya/Brihatsamhita give 54 Raudra,
  # matching north Indian almanacs and the IMD Rashtriya Panchang; the
  # Surya-with-bija rule lags by one here (its kṣaya history differs).
  assert barhaspatya.samvatsara_index(1893, siddhanta="arya") == 58
  assert barhaspatya.samvatsara_index(1948, siddhanta="arya") == 54
  assert barhaspatya.samvatsara_index(1948, siddhanta="brihatsamhita") == 54
  assert barhaspatya.samvatsara_index(1948, siddhanta="surya_bija") == 53


def test_auto_siddhanta_cutoff():
  assert barhaspatya.resolve_siddhanta("auto", 1422) == "surya"
  assert barhaspatya.resolve_siddhanta("auto", 1423) == "surya_bija"
  assert barhaspatya.samvatsara_index(1422) == barhaspatya.samvatsara_index(1422, siddhanta="surya")
  assert barhaspatya.samvatsara_index(1423) == barhaspatya.samvatsara_index(1423, siddhanta="surya_bija")


def test_daily_panchaanga_integration():
  ujjain = City.get_city_from_db("Ujjain")
  # 2026-06-15 is in solar year Saka 1948 (Mesha 2026-27), Vikram 2083.
  panchaanga = daily.DailyPanchaanga(city=ujjain, date=Date(2026, 6, 15))
  arya = panchaanga.get_barhaspatya_samvatsara(siddhanta="arya")
  assert arya.index == 54
  from indic_transliteration import sanscript
  assert arya.get_name(script=sanscript.DEVANAGARI) == "रौद्रः"
  details = panchaanga.get_barhaspatya_details(siddhanta="arya")
  assert details["index"] == 54
  assert details["expired_saka"] == 1948
  assert details["kshaya"] is False
  assert details["expunged_index"] is None
  assert details["transition_jd"] > details["solar_year_start_jd"]
  # Southern label for the same date is Parabhava (40): the +14 offset.
  from jyotisha.panchaanga.temporal.festival.rules import RulesRepo
  southern = panchaanga.get_samvatsara(month_type=RulesRepo.LUNAR_MONTH_DIR)
  assert southern.index == 40


def test_current_index_kshaya_year():
  # Solar year Saka 1778 (Mesha 1856): Prabhava label; Vibhava begins ~3.3
  # days later and is expunged; Sukla follows ~361 days after Vibhava began.
  mesha_1856 = barhaspatya.get_meshasankranti_jd(1856, Ayanamsha.CHITRA_AT_180)
  analysis = barhaspatya.analyse_solar_year(1778, siddhanta="surya_bija",
                                            mesha_jd=mesha_1856, date_jd=mesha_1856 + 1.0)
  assert analysis["index"] == 1  # Prabhava labels the whole year (Art. 55 coupling)
  assert analysis["kshaya"] is True
  assert analysis["expunged_index"] == 2  # Vibhava
  assert analysis["current_index"] == 1  # still Prabhava just after Mesha
  analysis_later = barhaspatya.analyse_solar_year(1778, siddhanta="surya_bija",
                                                  mesha_jd=mesha_1856, date_jd=mesha_1856 + 10.0)
  assert analysis_later["current_index"] == 2  # Art. 55 exception: the expunged name is in force
  analysis_next_year = barhaspatya.analyse_solar_year(
    1779, siddhanta="surya_bija",
    mesha_jd=barhaspatya.get_meshasankranti_jd(1857, Ayanamsha.CHITRA_AT_180),
    date_jd=barhaspatya.get_meshasankranti_jd(1857, Ayanamsha.CHITRA_AT_180) + 10.0)
  assert analysis_next_year["index"] == 3  # Sukla
  assert analysis_next_year["kshaya"] is False
  assert analysis_next_year["current_index"] == 3


def test_meshasankranti_jd():
  # Apparent Mesha-saṅkrānti 2026 falls on April 14 (sidereal, Chitra-180).
  jd = barhaspatya.get_meshasankranti_jd(2026, Ayanamsha.CHITRA_AT_180)
  lon = Graha.singleton(Graha.SUN).get_longitude(jd=jd, ayanaamsha_id=Ayanamsha.CHITRA_AT_180) % 360
  assert min(lon, 360.0 - lon) < 1.0  # circular distance from 0° Meṣa
  from jyotisha.panchaanga.temporal.time import jd_to_utc_gregorian
  greg = jd_to_utc_gregorian(jd)
  assert (greg.year, greg.month) == (2026, 4) and 13 <= greg.day <= 15
