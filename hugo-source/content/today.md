+++
title = "Today"
unicode_script = "devanagari"
+++

## बॆङ्गळूरु-नगरस्य
- <a id="blr_common">साधारण-सौर-नक्षत्र-मूल-मानम् (आज)</a>

<script source="javascript">

function todayStr() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function todayUrl() {
  return `/jyotisha/year-details/?city=sahakAra-nagar-bengaLUru&system=MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180&date=${todayStr()}`;
}

// Take the visitor straight to today's Bengaluru pañcāṅga.
document.getElementById("blr_common").href = todayUrl();
window.location.replace(todayUrl());
</script>
