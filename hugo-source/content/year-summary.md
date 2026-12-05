+++
title = "Year Summary"
description = "Whole-year jyotisha calendar table viewer — pick a city, computation system, and Gregorian year (?city=&system=&year=)."
+++

Whole-year calendar table, loaded live from the pre-generated TSV data. Shareable links use GET parameters, e.g. `?city=Mysore&system=MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180&year=1856`.

<div id="yv-summary-app">
<div id="yv-status" class="yv-status"></div>
<div id="yv-results"></div>
</div>

<style>
#yv-summary-app { margin: 1rem 0 2rem; font-size: 0.9rem; }
.yv-status { margin-bottom: 0.8rem; }
.yv-status.yv-error { color: #a00; }
.yv-table-wrap { overflow-x: auto; }
.yv-table { border-collapse: collapse; width: 100%; font-size: 0.82rem; }
.yv-table th, .yv-table td { border: 1px solid rgba(128,128,128,0.35); padding: 0.2rem 0.4rem; vertical-align: top; }
.yv-table thead th { position: sticky; top: 0; background: var(--body-bg, #fff); }
.yv-nowrap { white-space: nowrap; }
.yv-sub { font-size: 0.78em; opacity: 0.75; }
.yv-empty { opacity: 0.7; }
.yv-summary-bar { margin: 0.6rem 0; }
</style>

<script src="../js/year-viewer.js"></script>

## Notes

- Data source: per-year `.tsv` tables on the [`generated-output` branch](https://github.com/jyotisham/jyotisha/tree/generated-output), same files the [lookup page]({{< ref "lookup.md" >}}) searches.
- Every row carries the Southern lunisolar saṃvatsara (`lunar_samvatsara`) plus the exact Northern Bārhaspatya columns (`barhaspatya_samvatsara*`, `barhaspatya_kshaya_expunged`).
- Click a date to open the [day details]({{< ref "year-details.md" >}}) viewer for it.
