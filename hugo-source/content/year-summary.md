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
#yv-summary-app .cl-sub-note,
#yv-details-app .cl-sub-note {
  font-size: 0.78rem;
  opacity: 0.78;
  margin-top: 0.2rem;
}
#yv-summary-app .cl-combo,
#yv-details-app .cl-combo {
  position: relative;
  width: 100%;
}
#yv-summary-app .cl-combo-input,
#yv-details-app .cl-combo-input {
  width: 100%;
  padding: 0.38rem 1.6rem 0.38rem 0.5rem;
  border: 1px solid rgba(128, 128, 128, 0.45);
  border-radius: 4px;
  background: var(--bs-body-bg, #fff);
  color: inherit;
  font-size: 0.9rem;
}
#yv-summary-app .cl-combo-clear,
#yv-details-app .cl-combo-clear {
  position: absolute;
  right: 0.3rem;
  top: 50%;
  transform: translateY(-50%);
  border: none;
  background: transparent;
  color: inherit;
  opacity: 0.55;
  font-size: 1rem;
  line-height: 1;
  cursor: pointer;
  padding: 0 0.2rem;
}
#yv-summary-app .cl-combo-clear:hover,
#yv-details-app .cl-combo-clear:hover {
  opacity: 1;
}
#yv-summary-app .cl-combo-list,
#yv-details-app .cl-combo-list {
  position: absolute;
  left: 0;
  right: 0;
  top: calc(100% + 2px);
  max-height: 240px;
  overflow-y: auto;
  margin: 0;
  padding: 0.25rem;
  list-style: none;
  background: var(--bs-body-bg, #fff);
  border: 1px solid rgba(128, 128, 128, 0.55);
  border-radius: 4px;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.18);
  z-index: 50;
}
#yv-summary-app .cl-combo-item,
#yv-details-app .cl-combo-item {
  padding: 0.3rem 0.45rem;
  border-radius: 3px;
  font-size: 0.85rem;
  cursor: pointer;
}
#yv-summary-app .cl-combo-item:hover,
#yv-summary-app .cl-combo-item.active,
#yv-details-app .cl-combo-item:hover,
#yv-details-app .cl-combo-item.active {
  background: rgba(31, 111, 235, 0.15);
}
#yv-summary-app .cl-combo-item[aria-selected="true"],
#yv-details-app .cl-combo-item[aria-selected="true"] {
  font-weight: 600;
}
#yv-summary-app .cl-combo-empty,
#yv-details-app .cl-combo-empty {
  padding: 0.3rem 0.45rem;
  font-size: 0.82rem;
  opacity: 0.7;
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
<label for="yv-sum-loc">Location / System</label>
<select id="yv-sum-loc" data-yv="location"></select>
<div class="cl-sub-note">Available years in parentheses — type to filter.</div>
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
