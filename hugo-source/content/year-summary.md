+++
title = "Year Summary"
description = "Whole-year jyotisha calendar table viewer — pick a city, computation system, and Gregorian year (?city=&system=&year=)."
+++

Whole-year calendar table, loaded live from the pre-generated TSV data. Shareable links use GET parameters, e.g. `?city=Mysore&system=MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180&year=1856`.

<style>
#yv-summary-app {
  margin: 1rem 0 2rem;
  font-size: 0.95rem;
}
#yv-summary-app .cl-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  align-items: center;
  margin-bottom: 0.9rem;
}
#yv-summary-app .cl-presets-label {
  font-weight: 600;
  margin-right: 0.2rem;
}
#yv-summary-app .cl-preset-btn,
#yv-summary-app .cl-btn-secondary {
  border: 1px solid rgba(128, 128, 128, 0.45);
  background: rgba(128, 128, 128, 0.08);
  color: inherit;
  border-radius: 4px;
  padding: 0.25rem 0.6rem;
  font-size: 0.85rem;
  cursor: pointer;
}
#yv-summary-app .cl-preset-btn:hover,
#yv-summary-app .cl-btn-secondary:hover {
  background: rgba(128, 128, 128, 0.2);
}
#yv-summary-app .cl-form-card {
  border: 1px solid rgba(128, 128, 128, 0.35);
  border-radius: 6px;
  padding: 1rem;
  background: rgba(128, 128, 128, 0.04);
}
#yv-summary-app .cl-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 0.75rem 1rem;
}
#yv-summary-app .cl-field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
#yv-summary-app .cl-field label {
  font-weight: 600;
  font-size: 0.85rem;
  margin: 0;
}
#yv-summary-app .cl-field input[type="text"],
#yv-summary-app .cl-field input[type="number"],
#yv-summary-app .cl-field select {
  width: 100%;
  padding: 0.38rem 0.5rem;
  border: 1px solid rgba(128, 128, 128, 0.45);
  border-radius: 4px;
  background: var(--bs-body-bg, #fff);
  color: inherit;
  font-size: 0.9rem;
}
#yv-summary-app .cl-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
  align-items: center;
  margin-top: 1rem;
}
#yv-summary-app .cl-btn-primary {
  background: #1f6feb;
  color: #fff;
  border: 1px solid #1f6feb;
  border-radius: 4px;
  padding: 0.45rem 1.15rem;
  font-weight: 600;
  cursor: pointer;
}
#yv-summary-app .cl-btn-primary:hover {
  background: #1758be;
}
#yv-summary-app .cl-status {
  margin: 0.85rem 0 0.5rem;
  font-size: 0.9rem;
}
#yv-summary-app .cl-status.cl-error {
  color: #b42318;
  font-weight: 600;
}
#yv-summary-app .cl-empty {
  padding: 0.75rem;
  border: 1px dashed rgba(128, 128, 128, 0.4);
  border-radius: 4px;
}
</style>

<div id="yv-summary-app">
<div class="cl-presets">
<span class="cl-presets-label">Examples:</span>
<button type="button" class="cl-preset-btn" data-yv-preset="this-year">This year — Bengaluru</button>
<button type="button" class="cl-preset-btn" data-city="Mysore" data-system="MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180" data-year="1856">1856 — Mysore</button>
<button type="button" class="cl-preset-btn" data-city="Hampi" data-system="MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180" data-year="1601">1601 — Hampi (Plava)</button>
</div>
<form id="yv-summary-form" class="cl-form-card">
<div class="cl-grid">
<div class="cl-field">
<label for="yv-sum-city">City / Location</label>
<select id="yv-sum-city" data-yv="city"></select>
</div>
<div class="cl-field">
<label for="yv-sum-system">System</label>
<select id="yv-sum-system" data-yv="system"></select>
</div>
<div class="cl-field">
<label for="yv-sum-year">Year</label>
<input id="yv-sum-year" data-yv="year" type="text" inputmode="numeric" pattern="[0-9]{3,4}" placeholder="e.g. 1856" />
</div>
</div>
<div class="cl-actions">
<button type="submit" class="cl-btn-primary">Show</button>
<button type="button" class="cl-btn-secondary" data-yv-reset>Reset</button>
</div>
</form>
<div id="yv-status" class="cl-status"></div>
<div id="yv-results"></div>
</div>

<script src="../js/year-viewer.js"></script>

## Notes

- Data source: per-year `.tsv` tables on the [`generated-output` branch](https://github.com/jyotisham/jyotisha/tree/generated-output), same files the [lookup page]({{< ref "lookup.md" >}}) searches.
- Every row carries the Southern lunisolar saṃvatsara (`lunar_samvatsara`) plus the exact Northern Bārhaspatya columns (`barhaspatya_samvatsara*`, `barhaspatya_kshaya_expunged`).
- Click a date to open the [day details]({{< ref "day-details.md" >}}) viewer for it.
