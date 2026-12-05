+++
title = "Today"
unicode_script = "devanagari"
+++

## बॆङ्गळूरु-नगरस्य
- <a id="blr_kaundinyAyana">आर्तव-चान्द्रम् - उप-कौण्डिन्यायन-मानम्</a>
- <a id="blr_common">साधारण-सौर-नक्षत्र-मूल-मानम्</a>



<script source="javascript">

function setIst() {
  let today = new Date();
  let dateStr = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  console.log(dateStr);

  const city = "sahakAra-nagar-bengaLUru";
  document.getElementById("blr_kaundinyAyana").href = `/jyotisha/year-details/?city=${city}&system=SOLSTICE_POST_DARK_10_ADHIKA__CHITRA_AT_180&date=${dateStr}`;
  document.getElementById("blr_common").href = `/jyotisha/year-details/?city=${city}&system=MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180&date=${dateStr}`;
}
setIst();
</script>
