+++
title = "Day Details"
description = "Single-day jyotisha calendar viewer — pick a city, computation system, and date (?city=&system=&date=YYYY-MM-DD)."
+++

One day's full calendar details, loaded live from the pre-generated TSV data. Shareable links use GET parameters, e.g. `?city=Mysore&system=MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180&date=1856-04-20`.

<div id="yv-details-app">
<div id="yv-status" class="yv-status"></div>
<div id="yv-results"></div>
</div>

<style>
#yv-details-app { margin: 1rem 0 2rem; font-size: 0.95rem; }
.yv-status { margin-bottom: 0.8rem; }
.yv-status.yv-error { color: #a00; }
.yv-table { border-collapse: collapse; }
.yv-table.yv-card th, .yv-table.yv-card td { border: 1px solid rgba(128,128,128,0.35); padding: 0.35rem 0.6rem; vertical-align: top; }
.yv-table.yv-card th { text-align: right; white-space: nowrap; width: 12em; }
.yv-sub { font-size: 0.82em; opacity: 0.75; }
.yv-empty { opacity: 0.7; }
.yv-summary-bar { margin: 0.6rem 0; }
</style>

<script src="../js/year-viewer.js"></script>

## Notes

- Data source: per-year `.tsv` tables on the [`generated-output` branch](https://github.com/jyotisham/jyotisha/tree/generated-output), same files the [lookup page]({{< ref "lookup.md" >}}) searches.
- The card shows the Southern lunisolar reckoning plus the exact Northern Bārhaspatya columns (auto convention, per-siddhānta variants, kṣaya-expunged name).
