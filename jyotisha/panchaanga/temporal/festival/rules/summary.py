import logging

from md_curation.content_processor import section_helper

from indic_transliteration import sanscript
from jyotisha import custom_transliteration
from jyotisha.panchaanga.temporal import AngaType, names
from jyotisha.util import default_if_none


def transliterate_quoted_text(text, script):
  transliterated_text = text
  pieces = transliterated_text.split('`')
  if len(pieces) > 1:
    if len(pieces) % 2 == 1:
      # We much have matching backquotes, the contents of which can be neatly transliterated
      for i, piece in enumerate(pieces):
        if (i % 2) == 1:
          pieces[i] = custom_transliteration.tr(piece, script, titled=True)
      transliterated_text = ''.join(pieces)
    else:
      logging.warning('Unmatched backquotes in string: %s' % transliterated_text)
  return transliterated_text



def describe_fest(rule, include_images, include_shlokas, include_url, is_brief, script, truncate, header_md="#####"):
  # Get the Blurb
  blurb = get_timing_summary(rule)
  # Get the URL
  description_string = get_description_str_with_shlokas(include_shlokas, rule, script)
  description_string = section_helper.shift_heading_levels(
    description_string,
    delta=header_md.count("#") - 2,
    skip_frontmatter=False,
  ).lstrip()
  if include_images:
    if rule.image is not None:
      image_string = '![](https://github.com/jyotisham/adyatithi/blob/content/images/%s)\n\n' % rule.image
  # Now compose the description string based on the values of
  # include_url, include_images, is_brief
  if not is_brief:
    final_description_string = blurb
  else:
      final_description_string = ''
  final_description_string += "\n\n" + description_string
  if include_images:
    final_description_string += image_string
  url = rule.get_url()
  if truncate:
    if len(final_description_string) > 450:
      # Truncate
      final_description_string = '\n\n%s Details\n- [Edit config file](%s)\n- Tags: %s\n\n' % (header_md, url, ' '.join(default_if_none(rule.tags, [])))
  if not is_brief:
    ref_list = get_references_md(rule)
    final_description_string += '\n\n%s Details\n%s- [Edit config file](%s)\n- Tags: %s\n\n' % (header_md, ref_list, url, ' '.join(default_if_none(rule.tags, [])))
  return final_description_string


def get_url(rule):
  return rule.get_url()


def get_description_str_with_shlokas(include_shlokas, rule, script):
  # Get the description
  description_string = ''
  descriptions = {}
  if rule.description is not None:
    # description_string = json.dumps(rule.description)
    for language in rule.description:
      if language == "en":
        descriptions["en"] = get_english_description(description_string, rule)
      else:
        descriptions[language] = rule.description[language]
  description_items = sorted(descriptions.items(), key=lambda pair: {"en": 0, "sa": 1, "ta": 2, "kn": 3}.get(pair[0], 99))
  description_string = "\n\n".join([x[1].strip() for x in description_items])
  if rule.shlokas is not None and include_shlokas:
    shlokas = sanscript.transliterate(rule.shlokas.strip().replace("\n", "  \n"), sanscript.DEVANAGARI, script)
    description_string = description_string + '\n\n' + shlokas + '\n\n'
  return description_string


def transliterate_backticked_terms(text):
  """Backtick-quoted spans (e.g. "on account of `manvAdi`") are transliterated to ISO
  unconditionally -- this holds regardless of the description's own output script, for both
  TOML-authored `en` text and any precomputed FestivalInstance.description text that follows
  the same backtick convention (see FestivalInstance's description-builder modules)."""
  pieces = text.split('`')
  if len(pieces) > 1:
    if len(pieces) % 2 == 1:
      # We much have matching backquotes, the contents of which can be neatly transliterated
      for i, piece in enumerate(pieces):
        if (i % 2) == 1:
          pieces[i] = custom_transliteration.tr(piece, sanscript.ISO, False)
      text = ''.join(pieces)
    else:
      logging.warning('Unmatched backquotes in description string: %s' % text)
  return text


def get_english_description(description_string, rule):
  if "en" not in rule.description:
    return ""
  description_string += rule.description["en"]
  return transliterate_backticked_terms(description_string)


def get_references_md(rule):
  ref_list = ''
  if rule.references_primary is not None or rule.references_secondary is not None:
    ref_list = '- References\n'
    if rule.references_primary is not None:
      for ref in rule.references_primary:
        ref_list += '  - %s\n' % transliterate_quoted_text(ref, sanscript.ISO)
    elif rule.references_secondary is not None:
      for ref in rule.references_secondary:
        ref_list += '  - %s\n' % transliterate_quoted_text(ref, sanscript.ISO)
  return ref_list


def get_timing_summary(rule):
  if rule.timing is None:
    return ""
  blurb = ''
  month = ''
  angam = ''
  from jyotisha.panchaanga.temporal.festival.rules import RulesRepo
  if rule.timing is not None and rule.timing.month_type is not None:
    if rule.timing.month_type in ['julian', 'gregorian'] and rule.timing.year_start is not None:
      blurb = "Event occured on %04d-%02d-%02d (%s). " % (rule.timing.year_start, rule.timing.month_number, rule.timing.anga_number, rule.timing.month_type)
      if rule.timing.julian_handling is not None:
        blurb += 'Julian date was %s in this reckoning. ' % (rule.timing.julian_handling)
      return blurb
    month = ' of %s (%s) month' % (rule.timing.get_month_name_en(script=sanscript.ISO), rule.timing.month_type.replace("_month", "").replace("_", " "))
    if rule.timing.month_number == 0:
      if rule.timing.anga_type in ['yoga', 'nakshatra']:
        month = ''
        angam = 'every occurrence of '
  if rule.timing is not None and rule.timing.anga_type is not None:
    if rule.timing.anga_type in ['tithi', 'yoga', 'nakshatra']:
      angam = 'Observed on ' + angam
      anga_type = AngaType.from_name(name=rule.timing.anga_type)
      angam += '%s %s' % (anga_type.names_dict[sanscript.ISO][rule.timing.anga_number], rule.timing.anga_type)
    elif rule.timing.anga_type == 'day':
      angam = 'Observed on ' + angam
      angam += 'day %d' % rule.timing.anga_number
    if rule.timing.vaara is not None:
      angam += ' falling on %s' % AngaType.VARA.names_dict[sanscript.ISO][rule.timing.get_vaara_index()]
  elif rule.timing is not None and rule.timing.vaara is not None:
    angam = 'Observed on ' + AngaType.VARA.names_dict[sanscript.ISO][rule.timing.get_vaara_index()]
  else: # No timing or anga_type
    if rule.description is None:
      logging.warning("No anga_type in %s or description even!!", rule.id)

  if angam is not None:
    blurb += angam
  if month is not None:
    blurb += month
  if blurb != '':
    if rule.timing.month_type not in [RulesRepo.GREGORIAN_MONTH_DIR, RulesRepo.JULIAN_MONTH_DIR]:
      kaala = names.translate_or_transliterate(rule.timing.get_kaala(), script=sanscript.ISO, source_script=sanscript.DEVANAGARI)
      priority = rule.timing.get_priority()
      kaala_str = ' (%s/%s)' % (kaala, priority)
    else:
      kaala_str = ""
    blurb += "%s. " % kaala_str
    if rule.timing.nirnaya is not None:
      blurb = "Primary day: %sThe day is decided by the `%s` nirNaya, which may move it (see below). " % (
        blurb.replace("Observed on ", ""), rule.timing.nirnaya)
    # logging.debug(blurb)
  if rule.timing.year_start is not None:
    blurb += "The event occurred in %s (%s era).  \n" % (rule.timing.year_start, rule.timing.year_start_era.capitalize())
  return blurb


def _format_anga_spec(anga_type_name, anga_number):
  if isinstance(anga_number, (list, tuple)):
    return " or ".join(_format_anga_spec(anga_type_name, n) for n in anga_number)
  if anga_type_name == "vaara":
    from jyotisha.panchaanga.temporal.festival.rules import resolve_vaara_index
    idx = resolve_vaara_index(anga_number)
    return "%s vāra" % AngaType.VARA.names_dict[sanscript.ISO][idx]
  if anga_type_name == "nakshatra_pada":
    naks_idx = (int(anga_number) - 1) // 4 + 1
    pada_num = (int(anga_number) - 1) % 4 + 1
    naks_name = AngaType.NAKSHATRA.names_dict[sanscript.ISO][naks_idx]
    return "%s nakṣatra pāda %d" % (naks_name, pada_num)
  try:
    at = AngaType.from_name(name=anga_type_name)
    if at.names_dict and sanscript.ISO in at.names_dict:
      return "%s %s" % (at.names_dict[sanscript.ISO][anga_number], anga_type_name.replace("_", " "))
  except Exception:
    pass
  return "%s %s" % (anga_type_name.replace("_", " "), anga_number)


_PYTHON_TIMING_EXACT = {
  "karaka-caturthI": "Observed on Āśvayuja Kr̥ṣṇa-Caturthī tithi at moonrise (coinciding with Vakratuṇḍa Saṅkaṭahara Caturthī).",
  "EkaviMzati-divasa-gaNapati-vratam": "21-day observance beginning on Śrāvaṇa Śukla-Caturthī (`EkaviMzati-divasa-gaNapati-vrata-ArambhaH`) and ending 20 days later (`EkaviMzati-divasa-gaNapati-vrata-samApanam`).",
  "candra-darzanam": "Observed on the first evening after Amāvāsyā when the crescent Moon is visible above the horizon after sunset (computed via akṣāṃśa-corrected dr̥k-gaṇita lunar visibility).",
  "bhAdrapada-candra-darzanam": "Observed on the first evening after Bhādrapada Amāvāsyā when the crescent Moon is visible above the horizon after sunset.",
  "SaSThI-vratam": "Observed on Śukla-Ṣaṣṭhī tithi (Madhyāhnaḥ/puurvaviddha) in lunar months without a dedicated Ṣaṣṭhī festival name.",
  "kumAra-SaSThI-vratam": "Observed on Āṣāḍha Śukla-Ṣaṣṭhī tithi (Madhyāhnaḥ/puurvaviddha).",
  "SaSThIdEvI-SaSThI-vratam": "Observed on Bhādrapada Śukla-Ṣaṣṭhī tithi (Madhyāhnaḥ/puurvaviddha).",
  "skandaSaSThI-vratam": "Observed on Kārttika Śukla-Ṣaṣṭhī tithi (Madhyāhnaḥ/puurvaviddha).",
  "subrahmaNya-SaSThI-vratam": "Observed on Mārgaśīrṣa Śukla-Ṣaṣṭhī tithi (Madhyāhnaḥ/puurvaviddha).",
  "bhRguvAra-subrahmaNya-vratam": "Observed on the first Friday of Tulā (sidereal solar) month (if Tulā Saṅkrānti falls after Madhyāhna start on day 1, deferred to the following Friday).",
  "varalakSmI-vratam": "Observed on the Friday immediately preceding Nija Śrāvaṇa Pūrṇimā (or 7 days earlier if Pūrṇimā itself falls on Friday).",
  "mahAlakSmI-vratam": "16-day observance from Bhādrapada Śukla-Navamī (`mahAlakSmI-vrata-ArambhaH`) through Bhādrapada Kr̥ṣṇa-Saptamī (`mahAlakSmI-vrata-samApanam`), with Kr̥ṣṇa-Aṣṭamī noted in Āśvayuja.",
  "tulasI-vivAhOtsavaH": "Observed in Kārttika from Śukla-Navamī (`tulasI-vivAhOtsava-ArambhaH`) through Śukla-Dvādaśī (`tulasI-vivAhOtsava-samApanam`).",
  "tulA-kAvErI-snAnam": "Observed throughout the sidereal solar month of Tulā (from `tulA-kAvErI-snAna-ArambhaH` to `tulA-kAvErI-snAna-samApanam`).",
  "mahAdhanurvyatIpAta-zrAddham": "Observed when `vyatIpAta-zrAddham` (Vyatīpāta yoga in sidereal solar reckoning) falls in Dhanuḥ (sidereal solar) month.",
  "mahAvyatIpAta-zrAddham": "Observed when `vyatIpAta-zrAddham` (Vyatīpāta yoga in sidereal solar reckoning) falls in Bhādrapada (lunar) month.",
  "mahAlaya-pakSaH": "Observed over the dark fortnight of Bhādrapada from Kr̥ṣṇa-Prathamā (`mahAlaya-pakSa-ArambhaH`) through Amāvāsyā (`mahAlaya-pakSa-samApanam`, extended to Prathamā if < 16 days).",
  "saptama-(apara)-pakSaH": "Observed over the 7th dark fortnight counted from Āṣāḍha (secondary śrāddha period when an adhika month shifts Mahālaya Pakṣa).",
  "saptama-(apara)-pakSa-ArambhaH": "Start of the 7th dark fortnight counted from Āṣāḍha.",
  "saptama-(apara)-pakSa-samApanam": "End (Amāvāsyā) of the 7th dark fortnight counted from Āṣāḍha.",
  "navama-(apara)-pakSaH": "Observed over the 9th dark fortnight counted from Āṣāḍha (secondary śrāddha period when an adhika month shifts Mahālaya Pakṣa).",
  "navama-(apara)-pakSa-ArambhaH": "Start of the 9th dark fortnight counted from Āṣāḍha.",
  "navama-(apara)-pakSa-samApanam": "End (Amāvāsyā) of the 9th dark fortnight counted from Āṣāḍha.",
  "bhaumavAra-mahAzivarAtriH": "Observed when `mahAzivarAtriH` (Māgha Kr̥ṣṇa-Caturdaśī at Niśītha) falls on a Tuesday (without Śiva yoga).",
  "ravivAra-mahAzivarAtriH": "Observed when `mahAzivarAtriH` (Māgha Kr̥ṣṇa-Caturdaśī at Niśītha) falls on a Sunday (without Śiva yoga).",
  "★bhaumavAra-mahAzivarAtriH": "Observed when `mahAzivarAtriH` (Māgha Kr̥ṣṇa-Caturdaśī at Niśītha) falls on a Tuesday and coincides with Śiva yoga at sunrise/next sunrise.",
  "★ravivAra-mahAzivarAtriH": "Observed when `mahAzivarAtriH` (Māgha Kr̥ṣṇa-Caturdaśī at Niśītha) falls on a Sunday and coincides with Śiva yoga at sunrise/next sunrise.",
  "durgA-vratam": "Observance beginning on Śrāvaṇa Śukla-Aṣṭamī (`durgA-vrata-ArambhaH`).",
  "vArAhI-navarAtraH": "9-day observance from Āṣāḍha Śukla-Prathamā (`vArAhI-navarAtra-ArambhaH`) to Śukla-Navamī (`vArAhI-navarAtra-samApanam`).",
  "vanadurgAnavarAtraH": "9-day observance from Mārgaśīrṣa Śukla-Prathamā (`vanadurgAnavarAtra-ArambhaH`) to Śukla-Navamī (`vanadurgAnavarAtra-samApanam`).",
  "zyAmaLAnavarAtraH": "9-day observance from Māgha Śukla-Prathamā (`zyAmaLAnavarAtra-ArambhaH`) to Śukla-Navamī (`zyAmaLAnavarAtra-samApanam`).",
  "gOpadma-vratam": "Observed from Āṣāḍha Śukla-Ekādaśī (`gOpadma-vrata-ArambhaH`) to Kārttika Śukla-Dvādaśī (`gOpadma-vrata-samApanam`).",
  "kucEla-dinam": "Observed on the first Wednesday of Dhanuḥ (sidereal solar month 9, days 1–7).",
  "darsheShTiH": "Observed on the first day whose sunrise-to-sunset midday follows the Parva-Prathamā sandhi after Amāvāsyā (`techSandhi = jd_end(Amāvāsyā) + (len(Prathamā) - 1)/2`).",
  "pUrNamAseShTiH": "Observed on the first day whose sunrise-to-sunset midday follows the Parva-Prathamā sandhi after Pūrṇimā (`techSandhi = jd_end(Pūrṇimā) + (len(Prathamā) - 1)/2`).",
  "sthAlIpAkaH_1": "Observed on the same day as `darsheShTiH` (following the Amāvāsyā-Prathamā sandhi).",
  "sthAlIpAkaH_16": "Observed on the same day as `pUrNamAseShTiH` (following the Pūrṇimā-Prathamā sandhi).",
  "AkAzadIpaH": "Observed from Tulā day 1 (`AkAzadIpa-ArambhaH`) until the day before Kārttikā Maṇḍala Pārāyaṇa (`AkAzadIpa-samApanam`).",
  "akSaya-tRtIyA~(alabhyam–budha-rOhiNI)": "Observed when `akSaya-tRtIyA` (Vaiśākha Śukla-Tr̥tīyā) falls on a Wednesday with Rohiṇī nakṣatra touching sunrise or sunset.",
  "bOdhAyana-kAtyAyana-iSTiH": "Observed on the day preceding `candra-darzanam` (coinciding with or immediately after the lunar month's Amāvāsyā).",
  "bhISma-paJcaka-vratam": "5-day observance from Kārttika Śukla-Ekādaśī (`bhISma-paJcaka-vrata-ArambhaH`) to Kārttika Pūrṇimā (`bhISma-paJcaka-vrata-samApanam`).",
  "bhrAtRprApti-vratam": "Observance beginning on Caitra Śukla-Dvādaśī (`bhrAtRprApti-vrata-ArambhaH`).",
  "dadhi-vratam": "Month-long observance from Śrāvaṇa Śukla-Dvādaśī (`dadhi-vrata-ArambhaH`) to Bhādrapada Śukla-Dvādaśī (`dadhi-vrata-samApanam`).",
  "dhanurmAsa-uSaHkAla-pUjA": "Observed throughout sidereal Dhanuḥ month (`dhanurmAsa-uSaHkAla-pUjA-ArambhaH` to `dhanurmAsa-uSaHkAla-pUjA-samApanam`).",
  "dhanurmAsa-uSaHkAla-pUjA-ArambhaH": "First sunrise of sidereal Dhanuḥ month whose preceding uṣaḥkāla follows Dhanuḥ Saṅkrānti (day 1 if Saṅkrānti precedes uṣaḥkāla end, else day 2).",
  "dhanurmAsa-uSaHkAla-pUjA-samApanam": "Last morning of sidereal Dhanuḥ month before Makara Saṅkrānti (ending on the day if Makara Saṅkrānti precedes uṣaḥkāla start, else next morning).",
  "sahOmAsa-uSaHkAla-pUjA": "Observed throughout tropical Sahas month (`sahOmAsa-uSaHkAla-pUjA-ArambhaH` to `sahOmAsa-uSaHkAla-pUjA-samApanam`).",
  "sahOmAsa-uSaHkAla-pUjA-ArambhaH": "First sunrise of tropical Sahas month whose preceding uṣaḥkāla follows the tropical Sahas transition.",
  "sahOmAsa-uSaHkAla-pUjA-samApanam": "Last morning of tropical Sahas month before the tropical Sahasya (Uttarāyaṇa) transition.",
  "dvidala-vratam": "Month-long observance from Āśvayuja Śukla-Dvādaśī (`dvidala-vrata-ArambhaH`) to Kārttika Śukla-Dvādaśī (`dvidala-vrata-samApanam`).",
  "kArttika-mAsa-antimatrayatithi-vratam": "3-day observance over the last three tithis of Kārttika Śukla-pakṣa (Trayodaśī, Caturdaśī, Pūrṇimā).",
  "mAgha-mAsa-antimatrayatithi-vratam": "3-day observance over the last three tithis of Māgha Śukla-pakṣa (Trayodaśī, Caturdaśī, Pūrṇimā).",
  "vaizAkha-mAsa-antimatrayatithi-vratam": "3-day observance over the last three tithis of Vaiśākha Śukla-pakṣa (Trayodaśī, Caturdaśī, Pūrṇimā).",
  "payOvratam": "Month-long observance from Bhādrapada Śukla-Dvādaśī (`payOvrata-ArambhaH`) to Āśvayuja Śukla-Dvādaśī (`payOvrata-samApanam`).",
  "aditi-payOvratam": "12-day observance from Phālguna Śukla-Prathamā (`aditi-payOvrata-ArambhaH`) to Phālguna Śukla-Dvādaśī (`aditi-payOvrata-samApanam`).",
  "vasantanavarAtraH": "9-day observance from Caitra Śukla-Prathamā (`vasantanavarAtra-ArambhaH`) to Caitra Śukla-Navamī (`vasantanavarAtra-samApanam`).",
  "zarannavarAtraH": "9-day observance from Āśvayuja Śukla-Prathamā (`zarannavarAtra-ArambhaH`) to Āśvayuja Śukla-Navamī (`zarannavarAtra-samApanam`).",
  "zAkavratam": "Month-long observance from Āṣāḍha Śukla-Dvādaśī (`zAkavrata-ArambhaH`) to Śrāvaṇa Śukla-Dvādaśī (`zAkavrata-samApanam`).",
  "zAlihOtra-vratam": "Observance beginning on Caitra Śukla-Pañcamī (`zAlihOtra-vrata-ArambhaH`).",
  "garbhOTTam-Arambham": "Instant when the Sun enters solar nakṣatra 20 (Pūrvāṣāḍhā).",
  "garbhOTTam-muDivu": "Instant when the Sun exits solar nakṣatra 20 (Pūrvāṣāḍhā).",
  "kAraDaiyAn2_nOn2bu": "Observed at the Meṣa-Mīna (or Kumbha-Mīna) Mīna Saṅkrānti transition on Mīna day 1 (previous night if Kumbha prevailed 2 ghaṭikās before sunrise, else Mīna day 1).",
  "viSukkan2i": "Observed on day 1 of Meṣa (sidereal solar month 1).",
  "alarmElmaGgApurE_plavOtsavaH": "5-day festival ending on Jyeṣṭha Pūrṇimā (`alarmElmaGgApurE_plavOtsava-samApanam`, starting 4 days earlier).",
  "vEGkaTAcalE_plavOtsavaH": "5-day festival ending on Phālguna Pūrṇimā (`vEGkaTAcalE_plavOtsava-samApanam`, starting 4 days earlier).",
  "vEGkaTAcalE_padmAvatI-pariNayOtsavaH": "3-day festival centered on Vaiśākha Śukla-Daśamī (`vEGkaTAcalE_padmAvatI-pariNayam_(azva-vAhanam)` ± 1 day).",
  "tiruvizalUr_gaGgAkarSaNa-mahOtsavaH": "10-day festival ending on Kārttika Amāvāsyā (`tiruvizalUr_gaGgAkarSaNa-mahOtsava-samApanam`, starting 9 days earlier).",
  "guruvAyupura-EkAdazI": "Observed on the Vaiṣṇava Śukla-Ekādaśī falling in sidereal Vr̥ścika month.",
  "kaizika-EkAdazI": "Observed on the Vaiṣṇava Śukla-Ekādaśī falling in sidereal Vr̥ścika month.",
  "raMgabharI_EkAdazI": "Observed on Smārta Phālguna Śukla-Ekādaśī.",
  "ASADhI-vArI": "Observed on Smārta Āṣāḍha Śukla-Ekādaśī.",
  "vaikuNTha-EkAdazI": "Observed on Śukla-Ekādaśī falling in sidereal Dhanuḥ month (split into `sarva-vaikuNTha-EkAdazI` or `smArta`/`vaiSNava` variants at runtime).",
  "harivAsaraH": "First quarter (15 ghaṭikās / 1 pāda) of Dvādaśī tithi following Ekādaśī (recorded on the day if Harivāsara ends after the next sunrise).",
  "agninakSatram": "Period when the Sun transits solar Kr̥ttikā nakṣatra (from solar Kr̥ttikā pāda 3 start to Rohiṇī pāda 1 end).",
  "agninakSatra-ArambhaH": "Instant when the Sun enters solar nakṣatra pāda 7 (Kr̥ttikā pāda 3).",
  "agninakSatra-samApanam": "Instant when the Sun exits solar nakṣatra pāda 13 (Rohiṇī pāda 1).",
  "cAturmAsyavratam": "4-month observance from Āṣāḍha Śukla-Ekādaśī (`cAturmAsyavrata-ArambhaH`) to Kārttika Śukla-Dvādaśī (`cAturmAsyavrata-samApanam`).",
  "yaticAturmAsyavratam": "2-month observance from Āṣāḍha Pūrṇimā (`yaticAturmAsyavrata-ArambhaH`) to Bhādrapada Pūrṇimā (`yaticAturmAsyavrata-samApanam`).",
  "kRttikA-maNDala-pArAyaNam": "48-day observance beginning on Vr̥ścika day 1 (`kRttikA-maNDala-pArAyaNa-ArambhaH`).",
  "paJcAGga-paThanam": "Observed on day 1 of Meṣa (sidereal solar month 1, alongside `sauramAna-saMvatsarArambhaH`).",
  "pAtArka-yOgaH": "Observed on any Sunday when Vyatīpāta yoga (index 17) touches daytime (`dinamāna`).",
  "ravipuSya-yOgaH": "Observed on any Sunday when Puṣya nakṣatra (index 8) touches morning or first yāma of night (Amr̥ta-siddhi yoga, without viṣa-tithi exclusion).",
  "sAyana-vyatIpAtaH": "Assigned when the sum of tropical longitudes of Sun and Moon reaches 180° (end of tropical yoga pāda 54).",
  "sAyana-vaidhRtiH": "Assigned when the sum of tropical longitudes of Sun and Moon reaches 360° (end of tropical yoga pāda 108).",
  "ardhOdaya-puNyakAlaH": "Observed on a Sunday in Pauṣa or Māgha with Amāvāsyā, Śravaṇa nakṣatra, and Vyatīpāta yoga between sunrise and sunset.",
  "mahOdaya-puNyakAlaH": "Observed on a Monday in Pauṣa or Māgha with Amāvāsyā, Śravaṇa nakṣatra, and Vyatīpāta yoga between sunrise and sunset.",
  "dinakSayaH": "Observed on any civil day during which three distinct tithis occur (two consecutive tithis end before next sunrise).",
  "mahAmaghOtsavaH": "Observed once in ~12 years when Jupiter is in Siṃha rāśi, Sun is in Kumbha rāśi, and Moon is in Maghā nakṣatra (preferring Vr̥ṣabha lagna / Madhyāhna overlap).",
  "mahAmahAvAruNI~trayOdazI": "Observed on Phālguna Kr̥ṣṇa-Trayodaśī coinciding with Śatabhiṣak nakṣatra, Śubha yoga (index 23), and Saturday.",
  "mahAvAruNI~trayOdazI": "Observed on Phālguna Kr̥ṣṇa-Trayodaśī coinciding with Śatabhiṣak nakṣatra on Saturday (without Śubha yoga).",
  "vAruNI~trayOdazI": "Observed on Phālguna Kr̥ṣṇa-Trayodaśī coinciding with Śatabhiṣak nakṣatra (on weekdays other than Saturday).",
  "padmaka-yOga-puNyakAlaH": "Observed on a Sunday when Viṣṭi karaṇa and Vyatīpāta yoga (index 17) simultaneously touch sunrise or sunset.",
  "padmaka-yOgaH-2": "Observed on a Sunday when Śukla-Ṣaṣṭhī prevails at sunrise and Śukla-Saptamī prevails at sunset.",
  "bhAnusaptamI": "Observed on any Sunday when Kr̥ṣṇa-Saptamī prevails at sunrise.",
  "bhAnusaptamI★": "Observed on any Sunday when Kr̥ṣṇa-Saptamī and Revatī nakṣatra both prevail at sunrise.",
  "vijayA~bhAnusaptamI": "Observed on any Sunday when Śukla-Saptamī prevails at sunrise.",
  "vijayA~bhAnusaptamI★": "Observed on any Sunday when Śukla-Saptamī and Revatī nakṣatra both prevail at sunrise.",
  "bhadrA~saptamI": "Observed on any Śukla-Saptamī at sunrise coinciding with Hasta nakṣatra pāda 1 (nakṣatra-pāda 49).",
  "mahAjayA~saptamI": "Observed on any Śukla-Saptamī at sunrise falling on a sidereal solar Saṅkrānti day.",
  "ravivAra-caturthI": "Any Caturthī tithi coinciding with Sunday (reference rule; Sankatahara Caturthī on Sunday is tagged dynamically as `ravivAra-...-saGkaTahara-caturthI-vratam`).",
  "anadhyAyaH~adhika-trayOdazI": "Observed on a Trayodaśī tithi spanning an entire sunrise-to-next-sunrise day (vr̥ddhi-tithi); also triggers `anadhyAyaH~14` the next day.",
  "anadhyAyaH~divAsaGkramaNa": "Observed on the day of a daytime sidereal or tropical Saṅkrānti.",
  "anadhyAyaH~divAsaGkramaNa~pUrvarAtrau": "Observed during the night preceding a daytime sidereal or tropical Saṅkrānti.",
  "anadhyAyaH~divAsaGkramaNa~pararAtrau": "Observed during the night following a daytime sidereal or tropical Saṅkrānti.",
  "anadhyAyaH~rAtrisaGkramaNa": "Observed on the civil day of a nighttime sidereal or tropical Saṅkrānti.",
  "anadhyAyaH~rAtrisaGkramaNa~pUrvAhNE": "Observed during the daytime preceding a nighttime sidereal or tropical Saṅkrānti.",
  "anadhyAyaH~rAtrisaGkramaNa~parAhNE": "Observed during the daytime following a nighttime sidereal or tropical Saṅkrānti.",
  "anadhyAyaH~dvAdazI-yOgaH": "Observed in Āṣāḍha, Bhādrapada, or Kārttika when Śukla-Dvādaśī coincides with Anurādhā, Śravaṇa, or Revatī.",
  "anadhyAyaH~pUrvarAtrau": "Observed during the night preceding any `anadhyAyaH` day.",
  "unmIlanI~mahAdvAdazI": "Observed on the second of two consecutive days with Ekādaśī tithi at sunrise.",
  "vyaJjulI~mahAdvAdazI": "Observed on the first of two consecutive days with Dvādaśī tithi at sunrise.",
  "trisprzA~mahAdvAdazI": "Observed on the Ekādaśī day when Ekādaśī is at sunrise and Trayodaśī is at the next sunrise (Dvādaśī completely within the day).",
  "pakSavardhinI~mahAdvAdazI": "Observed 3 days before two consecutive days with Pūrṇimā or Amāvāsyā at sunrise.",
  "pApanAzinI~mahAdvAdazI": "Observed when Dvādaśī and Puṣya nakṣatra coincide at sunrise.",
  "jayantI~mahAdvAdazI": "Observed when Śukla-Dvādaśī and Rohiṇī nakṣatra coincide at sunrise.",
  "jayA~mahAdvAdazI": "Observed when Dvādaśī and Punarvasu nakṣatra coincide at sunrise.",
  "gOvinda~mahAdvAdazI": "Observed in Phālguna when Dvādaśī and Puṣya nakṣatra coincide at sunrise.",
  "vijayA~zravaNa-mahAdvAdazI": "Observed when Śukla-Dvādaśī coincides with Śravaṇa nakṣatra (at sunrise or Dvādaśī end/boundary).",
  "zravaNa-mahAdvAdazI": "Observed when Kr̥ṣṇa-Dvādaśī coincides with Śravaṇa nakṣatra (at sunrise or Dvādaśī end/boundary).",
  "pradOSa-vratam": "Observed on Trayodaśī tithi overlapping Pradoṣa (evening twilight) on Tuesday (Kr̥ṣṇa), Wednesday, or Thursday.",
  "sOma-pradOSa-vratam": "Observed when Pradoṣa Vratam (Trayodaśī at Pradoṣa) falls on a Monday.",
  "zani-pradOSa-vratam": "Observed when Kr̥ṣṇa-Trayodaśī Pradoṣa Vratam falls on a Saturday.",
  "ravivAra-zukla-pradOSa-vratam": "Observed when Śukla-Trayodaśī Pradoṣa Vratam falls on a Sunday.",
  "bhaumavAra-zukla-pradOSa-vratam": "Observed when Śukla-Trayodaśī Pradoṣa Vratam falls on a Tuesday.",
  "zukravAra-zukla-pradOSa-vratam": "Observed when Śukla-Trayodaśī Pradoṣa Vratam falls on a Friday.",
  "zanivAra-zukla-pradOSa-vratam": "Observed when Śukla-Trayodaśī Pradoṣa Vratam falls on a Saturday.",
  "sOmavatI_amAvAsyA": "Observed when Amāvāsyā prevails at sunrise on a Monday.",
  "puSkalA-amAvAsyA": "Assigned dynamically when a lunar month's sidereal-solar Amāvāsyā falls on a Monday, Tuesday, or Thursday.",
  "alabhya-nakSatra-amAvAsyA": "Assigned dynamically when Amāvāsyā overlaps Svāti, Viśākhā, Anurādhā, Ārdrā, Punarvasu, Puṣya, Śraviṣṭhā, Śatabhiṣak, or Pūrvabhādrapadā in Aparāhṇa.",
  "mAgha-zatabhiSak-amAvAsyA": "Assigned dynamically when Māgha Amāvāsyā coincides with Śatabhiṣak nakṣatra in Aparāhṇa.",
  "mAgha-zraviSThA-amAvAsyA": "Assigned dynamically when Māgha Amāvāsyā coincides with Śraviṣṭhā nakṣatra in Aparāhṇa.",
  "vyatIpAta-yOgaH_(alabhyam)": "Observed on any Sunday when Amāvāsyā and Śravaṇa, Aśvinī, Śraviṣṭhā, Ārdrā, or Āśleṣā coincide at sunrise or sunset.",
}

_AMRITA_SIDDHI_TIMING = {
  "Adityahasta-yOgaH": "Sunday with Hasta nakṣatra (excluding Pañcamī tithi).",
  "bhRgurEvatI-yOgaH": "Friday with Revatī nakṣatra (excluding Daśamī tithi).",
  "bhaumAzvinI-yOgaH": "Tuesday with Aśvinī nakṣatra (excluding Saptamī tithi).",
  "budhAnurAdhA-yOgaH": "Wednesday with Anurādhā nakṣatra (excluding Aṣṭamī tithi).",
  "gurupuSya-yOgaH": "Thursday with Puṣya nakṣatra (excluding Navamī tithi).",
  "sOmamRgazIrSa-yOgaH": "Monday with Mr̥gaśīrṣa nakṣatra (excluding Ṣaṣṭhī tithi).",
  "sOmazravaNa-yOgaH": "Monday with Śravaṇa nakṣatra (excluding Ṣaṣṭhī tithi).",
  "zanirOhiNI-yOgaH": "Saturday with Rohiṇī nakṣatra (excluding Ekādaśī tithi).",
}

_NAKTA_VRATA_TIMING = {
  "Adityahasta-naktavrata-yOgaH": "Sunday with Hasta nakṣatra at sunset or first yāma of night.",
  "sOmacitrA-naktavrata-yOgaH": "Monday with Citrā nakṣatra at sunset or first yāma of night.",
  "aGgArakasvAtI-naktavrata-yOgaH": "Tuesday with Svātī nakṣatra at sunset or first yāma of night.",
  "budhavizAkhA-naktavrata-yOgaH": "Wednesday with Viśākhā nakṣatra at sunset or first yāma of night.",
  "guru-anurAdhA-naktavrata-yOgaH": "Thursday with Anurādhā nakṣatra at sunset or first yāma of night.",
  "bhRgujyESTha-naktavrata-yOgaH": "Friday with Jyeṣṭhā nakṣatra at sunset or first yāma of night.",
  "zanimUlA-naktavrata-yOgaH": "Saturday with Mūlā nakṣatra at sunset or first yāma of night.",
}

_MAHA_PAURNAMI_TIMING = {
  "mahA-caitrI-yOgaH": "Thursday in Caitra lunar month with Pūrṇimā and Citrā nakṣatra at sunrise or sunset.",
  "mahA-vaizAkhI-yOgaH": "Thursday in Vaiśākha lunar month with Pūrṇimā and Viśākhā nakṣatra at sunrise or sunset.",
  "mahA-jyaiSThI-yOgaH": "Thursday in Jyeṣṭha lunar month with Pūrṇimā and Jyeṣṭhā nakṣatra at sunrise or sunset.",
  "mahA-ASADhI-yOgaH": "Thursday in Āṣāḍha lunar month with Pūrṇimā and Pūrvāṣāḍhā nakṣatra at sunrise or sunset.",
  "mahA-zrAvaNI-yOgaH": "Thursday in Śrāvaṇa lunar month with Pūrṇimā and Śravaṇa nakṣatra at sunrise or sunset.",
  "mahA-bhAdrapadI-yOgaH": "Thursday in Bhādrapada lunar month with Pūrṇimā and Pūrvabhādrapadā nakṣatra at sunrise or sunset.",
  "mahA-AzvayujI-yOgaH": "Thursday in Āśvayuja lunar month with Pūrṇimā and Aśvinī nakṣatra at sunrise or sunset.",
  "mahA-kArtikI-yOgaH": "Thursday in Kārttika lunar month with Pūrṇimā and Kr̥ttikā nakṣatra at sunrise or sunset.",
  "mahA-mArgazIrSI-yOgaH": "Thursday in Mārgaśīrṣa lunar month with Pūrṇimā and Mr̥gaśīrṣa nakṣatra at sunrise or sunset.",
  "mahA-pauSI-yOgaH": "Thursday in Pauṣa lunar month with Pūrṇimā and Puṣya nakṣatra at sunrise or sunset.",
  "mahA-mAghI-yOgaH": "Thursday in Māgha lunar month with Pūrṇimā and Maghā nakṣatra at sunrise or sunset.",
  "mahA-phAlgunI-yOgaH": "Thursday in Phālguna lunar month with Pūrṇimā and Pūrvaphalgunī nakṣatra at sunrise or sunset.",
}


def _describe_description_only_timing(rule) -> str:
  fid = rule.id
  if fid in _PYTHON_TIMING_EXACT:
    return _PYTHON_TIMING_EXACT[fid]
  if fid in _AMRITA_SIDDHI_TIMING:
    return "Observed on " + _AMRITA_SIDDHI_TIMING[fid]
  if fid in _NAKTA_VRATA_TIMING:
    return "Observed on " + _NAKTA_VRATA_TIMING[fid]
  if fid in _MAHA_PAURNAMI_TIMING:
    return "Observed on " + _MAHA_PAURNAMI_TIMING[fid]

  # Sankatahara Chaturthi (12 months + adhika variants)
  if "saGkaTahara-caturthI-vratam" in fid:
    sank_names = names.NAMES["SANKATAHARA_CHATURTHI_NAMES"]["sa"][sanscript.roman.HK_DRAVIDIAN]
    for m_idx in range(1, len(sank_names)):
      if fid.startswith(sank_names[m_idx] + "-mahAgaNapati-"):
        if m_idx == 13:
          return "Observed in an Adhika lunar month when Kr̥ṣṇa-Caturthī tithi prevails at moonrise (or paraviddha if neither day's moonrise touches Caturthī)."
        month_iso = names.get_chandra_masa(m_idx, sanscript.ISO)
        return "Observed in %s (lunar) month when Kr̥ṣṇa-Caturthī tithi prevails at moonrise (or paraviddha if neither day's moonrise touches Caturthī)." % month_iso

  # Named Ekadashis (24 normal + 2 adhika)
  if fid.endswith("-EkAdazI") and fid not in ("vaikuNTha-EkAdazI", "guruvAyupura-EkAdazI", "raMgabharI_EkAdazI", "kaizika-EkAdazI"):
    shukla = names.NAMES["SHUKLA_EKADASHI_NAMES"]["sa"][sanscript.roman.HK_DRAVIDIAN]
    krishna = names.NAMES["KRISHNA_EKADASHI_NAMES"]["sa"][sanscript.roman.HK_DRAVIDIAN]
    for m_idx in range(1, len(shukla)):
      if fid == f"{shukla[m_idx]}-EkAdazI":
        m_str = "Adhika lunar" if m_idx == 13 else "%s (lunar)" % names.get_chandra_masa(m_idx, sanscript.ISO)
        return "Observed on Śukla-Ekādaśī of %s month (Smārta and Vaiṣṇava/Yati dates decided by daśamī-viddha at sunrise/aruṇodaya)." % m_str
    for m_idx in range(1, len(krishna)):
      if fid == f"{krishna[m_idx]}-EkAdazI":
        m_str = "Adhika lunar" if m_idx == 13 else "%s (lunar)" % names.get_chandra_masa(m_idx, sanscript.ISO)
        return "Observed on Kr̥ṣṇa-Ekādaśī of %s month (Smārta and Vaiṣṇava/Yati dates decided by daśamī-viddha at sunrise/aruṇodaya)." % m_str

  # Month-specific Amavasyas (assigned by assign_solar_sidereal_amaavaasyaa)
  if fid.endswith("-amAvAsyA"):
    return "Assigned dynamically from `sidereal_solar_month_amAvAsyA` based on the lunar/adhika/sidereal-solar month (with `sarva-` or `bOdhAyana-kAtyAyana-` prefixing by lunar crescent visibility)."

  # Eclipses, Graha Maudhya, Pushkara, Sankranti, Rtu, Lunar-month mAsaH entries
  repo_name = getattr(getattr(rule, "repo", None), "name", "") or ""
  if "Eclipses" in repo_name or "grahaNa" in fid:
    if "sAmAnya-niyamAH" in fid:
      return "Informational / general eclipse rules (applied to all solar and lunar eclipse occurrences)."
    return "Computed dynamically from exact lunar/solar eclipse geometry (dr̥k-gaṇita contact times and weekday/rāhu-ketu node)."
  if "graha-maudhya" in repo_name or fid.startswith("graha-"):
    return "Computed dynamically for tārā grahas (Budha, Śukra, Maṅgala, Guru, Śani) entering/exiting combustion (`mauDhyam`), `vArdhakya`, and `bAlya`."
  if "puShkara" in repo_name or "puSkara" in fid:
    if "sAmAnya-niyamAH" in fid:
      return "Informational / general Puṣkara rules."
    return "Computed dynamically when Jupiter (`guru`) enters or exits the corresponding zodiac sign (`rāśi`, marking Ādya/Antya Puṣkara)."
  if "sankrAnti" in repo_name or "saGkrAnti" in fid or "puNyakAla" in fid:
    return "Computed dynamically from solar or planetary rāśi transit (`saṅkrānti`) instants and local sunrise/sunset windows."
  if "Rtu/" in repo_name or "mAsaH" in fid:
    if "Rtu/" in repo_name:
      return "Computed dynamically at the Sun's transit into the corresponding tropical solar month (`sāyana saṅkrānti`)."
    return "Observed from Śukla-Prathamā (start) of the corresponding lunar month."

  return "Informational / general reference entry (no single calendar date rule)."


def get_markdown_timing_section(rule) -> str:
  """Return a complete human-readable timing description for a rule's `## Timing` section."""
  if rule.timing is None:
    return _describe_description_only_timing(rule)

  t = rule.timing
  if t.anchor_festival_id is not None:
    offset = t.offset or 0
    if offset == 0:
      text = "Observed on the same day as `%s`." % t.anchor_festival_id
    elif offset > 0:
      day_word = "day" if offset == 1 else "days"
      text = "Observed %d %s after `%s` (offset +%d)." % (offset, day_word, t.anchor_festival_id, offset)
    else:
      day_word = "day" if offset == -1 else "days"
      text = "Observed %d %s before `%s` (offset %d)." % (abs(offset), day_word, t.anchor_festival_id, offset)
    if t.adhika_maasa_handling is not None:
      text += " Adhika māsa handling: `%s`." % t.adhika_maasa_handling
    return text

  if t.intersection_groups is not None:
    parts = []
    if t.month_type is not None and t.month_number is not None:
      m_name = t.get_month_name_en(script=sanscript.ISO)
      m_type_label = t.month_type.replace("_month", "").replace("_", " ")
      if t.month_number == 0:
        parts.append("Observed in every %s month" % m_type_label)
      else:
        parts.append("Observed in %s (%s) month" % (m_name, m_type_label))
    else:
      parts.append("Observed")
    group_strs = []
    for grp in t.intersection_groups:
      angas = grp.get("angas", []) if isinstance(grp, dict) else getattr(grp, "angas", [])
      a_strs = []
      for a in angas:
        at_name = a["anga_type"] if isinstance(a, dict) else a.anga_type
        a_num = a["anga_number"] if isinstance(a, dict) else a.anga_number
        a_strs.append(_format_anga_spec(at_name, a_num))
      group_strs.append(" AND ".join(a_strs))
    conj_str = " OR ".join(f"({g})" if len(group_strs) > 1 else g for g in group_strs)
    parts.append("when %s coincide" % conj_str)
    window = t.get_window().replace("_", " ")
    kaala = names.translate_or_transliterate(t.get_kaala(), script=sanscript.ISO, source_script=sanscript.DEVANAGARI).replace("##~##", " ").replace("##", "")
    text = " ".join(parts) + " (window: %s; kāla: %s)." % (window, kaala)
    if t.adhika_maasa_handling is not None:
      text += " Adhika māsa handling: `%s`." % t.adhika_maasa_handling
    return text

  if t.angas is not None:
    anga_strs = []
    for a in t.angas:
      at_name = a["anga_type"] if isinstance(a, dict) else a.anga_type
      a_num = a["anga_number"] if isinstance(a, dict) else a.anga_number
      anga_strs.append(_format_anga_spec(at_name, a_num))
    m_name = t.get_month_name_en(script=sanscript.ISO) if t.month_number is not None else "every"
    m_type_label = (t.month_type or "").replace("_month", "").replace("_", " ")
    text = "Observed on %s" % " AND ".join(anga_strs)
    if t.vaara is not None:
      text += " falling on %s" % AngaType.VARA.names_dict[sanscript.ISO][t.get_vaara_index()]
    if t.month_number is not None:
      text += " of %s (%s) month" % (m_name, m_type_label)
    kaala = names.translate_or_transliterate(t.get_kaala(), script=sanscript.ISO, source_script=sanscript.DEVANAGARI).replace("##~##", " ").replace("##", "")
    text += " (%s/%s)." % (kaala, t.get_priority())
    if t.adhika_maasa_handling is not None:
      text += " Adhika māsa handling: `%s`." % t.adhika_maasa_handling
    return text

  if t.nirnaya is not None:
    text = get_timing_summary(rule).replace("##~##", " ").replace("##", "").strip()
    opts = getattr(t, "nirnaya_options", None)
    if isinstance(opts, dict) and opts:
      opt_bits = []
      if "maudhya_graha" in opts:
        opt_bits.append("maudhya check: `%s`" % opts["maudhya_graha"])
      if "on_flaw" in opts:
        opt_bits.append("on flaw: `%s`" % opts["on_flaw"])
      if "fallbacks" in opts and isinstance(opts["fallbacks"], list):
        fb_strs = []
        for fb in opts["fallbacks"]:
          m_num = fb.get("month_number", t.month_number)
          at_name = fb.get("anga_type", t.anga_type)
          a_num = fb.get("anga_number", t.anga_number)
          m_str = names.get_month_name_en(m_num, t.month_type, script=sanscript.ISO) if m_num is not None else ""
          a_str = _format_anga_spec(at_name, a_num) if at_name and a_num else ""
          k_str = fb.get("kaala", t.kaala)
          k_iso = names.translate_or_transliterate(k_str, script=sanscript.ISO, source_script=sanscript.DEVANAGARI).replace("##~##", " ").replace("##", "") if k_str else ""
          bit = f"{m_str} {a_str}".strip()
          if k_iso:
            bit += f" ({k_iso})"
          fb_strs.append(bit)
        opt_bits.append("fallbacks: " + " → ".join(fb_strs))
      if opt_bits:
        text += " Options: " + "; ".join(opt_bits) + "."
    return text

  if t.month_number is not None or t.anga_type is not None or t.vaara is not None:
    text = get_timing_summary(rule).replace("##~##", " ").replace("##", "").strip()
    if t.adhika_maasa_handling is not None:
      text += " Adhika māsa handling: `%s`." % t.adhika_maasa_handling
    return text

  return _describe_description_only_timing(rule)
