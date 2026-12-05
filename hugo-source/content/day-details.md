+++
title = "Day Details"
aliases = ["/year-details/"]
description = "Single-day jyotisha calendar viewer — pick a city, computation system, and date (?city=&system=&date=YYYY-MM-DD)."
+++

One day's full calendar details, loaded live from the pre-generated data. Shareable links use GET parameters, e.g. `?city=Mysore&system=MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180&date=1856-04-20`.

<style>
#yv-details-app {
  margin: 1rem 0 2rem;
  font-size: 0.95rem;
}
#yv-details-app .cl-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  align-items: center;
  margin-bottom: 0.9rem;
}
#yv-details-app .cl-presets-label {
  font-weight: 600;
  margin-right: 0.2rem;
}
#yv-details-app .cl-preset-btn,
#yv-details-app .cl-btn-secondary {
  border: 1px solid rgba(128, 128, 128, 0.45);
  background: rgba(128, 128, 128, 0.08);
  color: inherit;
  border-radius: 4px;
  padding: 0.25rem 0.6rem;
  font-size: 0.85rem;
  cursor: pointer;
}
#yv-details-app .cl-preset-btn:hover,
#yv-details-app .cl-btn-secondary:hover {
  background: rgba(128, 128, 128, 0.2);
}
#yv-details-app .cl-form-card {
  border: 1px solid rgba(128, 128, 128, 0.35);
  border-radius: 6px;
  padding: 1rem;
  background: rgba(128, 128, 128, 0.04);
}
#yv-details-app .cl-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 0.75rem 1rem;
}
#yv-details-app .cl-field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
#yv-details-app .cl-field label {
  font-weight: 600;
  font-size: 0.85rem;
  margin: 0;
}
#yv-details-app .cl-field input[type="text"],
#yv-details-app .cl-field input[type="number"],
#yv-details-app .cl-field input[type="date"],
#yv-details-app .cl-field select {
  width: 100%;
  padding: 0.38rem 0.5rem;
  border: 1px solid rgba(128, 128, 128, 0.45);
  border-radius: 4px;
  background: var(--bs-body-bg, #fff);
  color: inherit;
  font-size: 0.9rem;
}
#yv-details-app .cl-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
  align-items: center;
  margin-top: 1rem;
}
#yv-details-app .cl-btn-primary {
  background: #1f6feb;
  color: #fff;
  border: 1px solid #1f6feb;
  border-radius: 4px;
  padding: 0.45rem 1.15rem;
  font-weight: 600;
  cursor: pointer;
}
#yv-details-app .cl-btn-primary:hover {
  background: #1758be;
}
#yv-details-app .cl-status {
  margin: 0.85rem 0 0.5rem;
  font-size: 0.9rem;
}
#yv-details-app .cl-status.cl-error {
  color: #b42318;
  font-weight: 600;
}
#yv-details-app .cl-summary-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
  margin: 0.5rem 0;
}
#yv-details-app .cl-table-wrap {
  overflow-x: auto;
  border: 1px solid rgba(128, 128, 128, 0.3);
  border-radius: 5px;
}
#yv-details-app .cl-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
}
#yv-details-app .cl-table th,
#yv-details-app .cl-table td {
  padding: 0.45rem 0.55rem;
  border-bottom: 1px solid rgba(128, 128, 128, 0.22);
  text-align: left;
  vertical-align: top;
}
#yv-details-app .cl-table th {
  background: rgba(128, 128, 128, 0.1);
  white-space: nowrap;
  position: sticky;
  top: 0;
}
#yv-details-app .cl-nowrap {
  white-space: nowrap;
}
#yv-details-app .cl-sub {
  font-size: 0.78rem;
  opacity: 0.78;
}
#yv-details-app .cl-badge {
  display: inline-block;
  padding: 0.12rem 0.4rem;
  border-radius: 3px;
  font-size: 0.76rem;
  background: rgba(31, 111, 235, 0.12);
  border: 1px solid rgba(31, 111, 235, 0.3);
}
#yv-details-app .cl-empty {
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

<div id="yv-details-app">
<div class="cl-presets">
<span class="cl-presets-label">Examples:</span>
<button type="button" class="cl-preset-btn" data-yv-preset="today">Today — Bengaluru</button>
<button type="button" class="cl-preset-btn" data-city="sahakAra-nagar-bengaLUru" data-system="MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180" data-date="2026-01-01">2026-01-01 — Bengaluru</button>
<button type="button" class="cl-preset-btn" data-city="Mysore" data-system="MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180" data-date="1856-04-20">1856-04-20 — Mysore</button>
</div>
<form id="yv-details-form" class="cl-form-card">
<div class="cl-grid">
<div class="cl-field">
<label for="yv-det-loc">Location / System</label>
<select id="yv-det-loc" data-yv="location"></select>
<div class="cl-sub-note">Available years in parentheses — type to filter.</div>
</div>
<div class="cl-field">
<label for="yv-det-date">Date</label>
<input id="yv-det-date" data-yv="date" type="date" />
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

- Data source: per-year `.details.toml.gz` bundles on the [`generated-output` branch](https://github.com/jyotisham/jyotisha/tree/generated-output) (full day text) with a `.tsv` fallback for years without one, same files the [lookup page]({{< ref "lookup.md" >}}) searches.
- The card shows the Southern lunisolar reckoning plus the exact Northern Bārhaspatya columns (auto convention, per-siddhānta variants, kṣaya-expunged name).
