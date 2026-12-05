from indic_transliteration import sanscript
from jyotisha.panchaanga.spatio_temporal import City
from jyotisha.panchaanga.temporal import barhaspatya, names, AngaType, era
from jyotisha.panchaanga.temporal.festival import rules
from jyotisha.panchaanga.temporal.festival.rules import RulesRepo

ujjain = City.get_city_from_db(name="Ujjain")

#: Canonical column order for TSV summary tables (one header row + tab-separated
#: rows; far more compact than TOML's repeated `key = value` per row).
#: Per-file headers are this order filtered to keys present in the file, plus
#: any unexpected extra keys (sorted) appended at the end.
TABLE_COLUMN_ORDER = [
  "gregorian",
  "julian",
  "islamic",
  "islamic_month",
  "Indian_civil",
  "lunar",
  "lunar_month",
  "lunar_samvatsara",
  "barhaspatya_samvatsara",
  "barhaspatya_samvatsara_surya",
  "barhaspatya_samvatsara_surya_bija",
  "barhaspatya_samvatsara_arya",
  "barhaspatya_samvatsara_brihatsamhita",
  "barhaspatya_kshaya_expunged",
  "lunar_year (shaka)",
  "lunar_year (vikrama)",
  "lunar_year (kali)",
  "lunar_year (maudUdI)",
  "lunar_month_tipu",
  "tropical",
  "tropical_month",
  "sidereal_solar",
  "sidereal_solar_month",
  "tithis",
  "vaara",
  "lunar_nakshatras",
  "festivals",
]


def table_header(year_table) -> list:
  """Deterministic TSV header for a ``to_table_dict`` year table."""
  present = set()
  for row in year_table["data"]:
    present.update(row.keys())
  header = [c for c in TABLE_COLUMN_ORDER if c in present]
  return header + sorted(present - set(header))


def rows_to_tsv(year_table) -> str:
  """Serialize a ``to_table_dict`` year table to TSV text (header + rows)."""
  import csv
  import io
  header = table_header(year_table)
  buf = io.StringIO()
  writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
  writer.writerow(header)
  for row in year_table["data"]:
    values = ["" if row.get(col) is None else row.get(col) for col in header]
    for v in values:
      s = str(v)
      assert "\t" not in s and "\n" not in s and "\r" not in s, f"TSV-unsafe value: {s!r}"
    writer.writerow(values)
  return buf.getvalue()


def to_table_dict(panchaanga, script=sanscript.DEVANAGARI):
  final_dict = {"data": []}
  no_fests = bool(panchaanga.computation_system.festival_options.no_fests)
  rules_collection = None if no_fests else rules.RulesCollection.get_cached(
    repos_tuple=tuple(panchaanga.computation_system.festival_options.repos), julian_handling=panchaanga.computation_system.festival_options.julian_handling)
  for daily_panchaanga in panchaanga.daily_panchaangas_sorted(skip_padding_days=True):
    day_dict = {}
    day_dict["gregorian"] = daily_panchaanga.date.get_date_str()
    islamic_date = daily_panchaanga.date.to_islamic_date()
    if islamic_date.year > 0:
      day_dict["islamic"] = islamic_date.get_date_str()
      day_dict["islamic_month"] = daily_panchaanga.get_month_str(month_type=RulesRepo.ISLAMIC_MONTH_DIR, script=script)
    if not panchaanga.start_date.year > 1800:
      day_dict["julian"] = daily_panchaanga.date.to_juluan_date().get_date_str()
    day_dict["Indian_civil"] = daily_panchaanga.date.to_indian_civil_date().get_date_str()
    day_dict["lunar"] = daily_panchaanga.get_date(month_type=RulesRepo.LUNAR_MONTH_DIR).get_date_str()
    day_dict["lunar_month"] = daily_panchaanga.get_month_str(month_type=RulesRepo.LUNAR_MONTH_DIR, script=script)
    if panchaanga.city.name == "Mysore" and panchaanga.start_date.year in range(1700, 1820):
      lunar_month = daily_panchaanga.get_date(month_type=RulesRepo.LUNAR_MONTH_DIR).month
      day_dict["lunar_month_tipu"] = names.get_tipu_month_str(month=lunar_month)
      day_dict["lunar_year (maudUdI)"] = daily_panchaanga.get_year_number(month_type=RulesRepo.LUNAR_MONTH_DIR, era_id=era.ERA_TIPU_MAULUDI)
    day_dict["lunar_samvatsara"] = daily_panchaanga.get_samvatsara(month_type=RulesRepo.LUNAR_MONTH_DIR).get_name(script=script)
    expired_saka = daily_panchaanga.get_year_number(month_type=RulesRepo.SIDEREAL_SOLAR_MONTH_DIR, era_id=era.ERA_SHAKA)
    day_dict["barhaspatya_samvatsara"] = daily_panchaanga.get_barhaspatya_samvatsara().get_name(script=script)
    for siddhanta in ("surya", "surya_bija", "arya", "brihatsamhita"):
      day_dict["barhaspatya_samvatsara_%s" % siddhanta] = daily_panchaanga.get_barhaspatya_samvatsara(
        siddhanta=siddhanta).get_name(script=script)
    expunged_index = barhaspatya.kshaya_in_solar_year(expired_saka)
    day_dict["barhaspatya_kshaya_expunged"] = names.NAMES['SAMVATSARA_NAMES']['sa'][script][
      expunged_index] if expunged_index is not None else ""
    day_dict["lunar_year (shaka)"] = daily_panchaanga.get_year_number(month_type=RulesRepo.LUNAR_MONTH_DIR, era_id=era.ERA_SHAKA)
    day_dict["lunar_year (vikrama)"] = daily_panchaanga.get_year_number(month_type=RulesRepo.LUNAR_MONTH_DIR, era_id=era.ERA_VIKRAMA)
    day_dict["lunar_year (kali)"] = daily_panchaanga.get_year_number(month_type=RulesRepo.LUNAR_MONTH_DIR, era_id=era.ERA_KALI)
    day_dict["tropical"] = daily_panchaanga.get_date(month_type=RulesRepo.TROPICAL_MONTH_DIR).get_date_str()
    day_dict["tropical_month"] = daily_panchaanga.get_month_str(month_type=RulesRepo.TROPICAL_MONTH_DIR, script=script)
    day_dict["sidereal_solar"] = daily_panchaanga.get_date(month_type=RulesRepo.SIDEREAL_SOLAR_MONTH_DIR).get_date_str()
    day_dict["sidereal_solar_month"] = daily_panchaanga.get_month_str(month_type=RulesRepo.SIDEREAL_SOLAR_MONTH_DIR, script=script)
    day_dict["tithis"] = daily_panchaanga.sunrise_day_angas.get_anga_data_md(anga_type=AngaType.TITHI, script=script, reference_jd=daily_panchaanga.julian_day_start)
    day_dict["vaara"] = names.NAMES['VARA_NAMES']['sa'][script][daily_panchaanga.date.get_weekday()]
    day_dict["lunar_nakshatras"] = daily_panchaanga.sunrise_day_angas.get_anga_data_md(anga_type=AngaType.NAKSHATRA, script=script, reference_jd=daily_panchaanga.julian_day_start)
    if rules_collection is not None and daily_panchaanga.festival_id_to_instance:
      day_dict["festivals"] = ", ".join([x.get_full_title(fest_details_dict=rules_collection.name_to_rule) for x in daily_panchaanga.festival_id_to_instance.values()])
    else:
      day_dict["festivals"] = ""
    final_dict["data"].append(day_dict)
  return final_dict
