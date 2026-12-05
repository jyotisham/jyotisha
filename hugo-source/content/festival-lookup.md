+++
title = "Festival Lookup"
description = "Find when a festival falls in a year — pick a festival keyword, location, and Gregorian year (?festival=&city=&system=&year=)."
+++

Find which days carry a festival in a given year, from the pre-generated TSV data. Shareable links use GET parameters, e.g. `?festival=युगादिः&city=sahakAra-nagar-bengaLUru&system=MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180&year=2026`.

<style>
#yv-festivals-app {
  margin: 1rem 0 2rem;
  font-size: 0.95rem;
}
#yv-festivals-app .cl-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  align-items: center;
  margin-bottom: 0.9rem;
}
#yv-festivals-app .cl-presets-label {
  font-weight: 600;
  margin-right: 0.2rem;
}
#yv-festivals-app .cl-preset-btn,
#yv-festivals-app .cl-btn-secondary {
  border: 1px solid rgba(128, 128, 128, 0.45);
  background: rgba(128, 128, 128, 0.08);
  color: inherit;
  border-radius: 4px;
  padding: 0.25rem 0.6rem;
  font-size: 0.85rem;
  cursor: pointer;
}
#yv-festivals-app .cl-preset-btn:hover,
#yv-festivals-app .cl-btn-secondary:hover {
  background: rgba(128, 128, 128, 0.2);
}
#yv-festivals-app .cl-form-card {
  border: 1px solid rgba(128, 128, 128, 0.35);
  border-radius: 6px;
  padding: 1rem;
  background: rgba(128, 128, 128, 0.04);
}
#yv-festivals-app .cl-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 0.75rem 1rem;
}
#yv-festivals-app .cl-field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
#yv-festivals-app .cl-field label {
  font-weight: 600;
  font-size: 0.85rem;
  margin: 0;
}
#yv-festivals-app .cl-field input[type="text"],
#yv-festivals-app .cl-field input[type="number"],
#yv-festivals-app .cl-field select {
  width: 100%;
  padding: 0.38rem 0.5rem;
  border: 1px solid rgba(128, 128, 128, 0.45);
  border-radius: 4px;
  background: var(--bs-body-bg, #fff);
  color: inherit;
  font-size: 0.9rem;
}
#yv-festivals-app .cl-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
  align-items: center;
  margin-top: 1rem;
}
#yv-festivals-app .cl-btn-primary {
  background: #1f6feb;
  color: #fff;
  border: 1px solid #1f6feb;
  border-radius: 4px;
  padding: 0.45rem 1.15rem;
  font-weight: 600;
  cursor: pointer;
}
#yv-festivals-app .cl-btn-primary:hover {
  background: #1758be;
}
#yv-festivals-app .cl-status {
  margin: 0.85rem 0 0.5rem;
  font-size: 0.9rem;
}
#yv-festivals-app .cl-status.cl-error {
  color: #b42318;
  font-weight: 600;
}
#yv-festivals-app .cl-summary-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
  margin: 0.5rem 0;
}
#yv-festivals-app .cl-table-wrap {
  overflow-x: auto;
  border: 1px solid rgba(128, 128, 128, 0.3);
  border-radius: 5px;
}
#yv-festivals-app .cl-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
}
#yv-festivals-app .cl-table th,
#yv-festivals-app .cl-table td {
  padding: 0.45rem 0.55rem;
  border-bottom: 1px solid rgba(128, 128, 128, 0.22);
  text-align: left;
  vertical-align: top;
}
#yv-festivals-app .cl-table th {
  background: rgba(128, 128, 128, 0.1);
  white-space: nowrap;
  position: sticky;
  top: 0;
}
#yv-festivals-app .cl-nowrap {
  white-space: nowrap;
}
#yv-festivals-app .cl-sub {
  font-size: 0.78rem;
  opacity: 0.78;
}
#yv-festivals-app .cl-sub-note {
  font-size: 0.78rem;
  opacity: 0.78;
  margin-top: 0.2rem;
}
#yv-festivals-app .cl-empty {
  padding: 0.75rem;
  border: 1px dashed rgba(128, 128, 128, 0.4);
  border-radius: 4px;
}
#yv-festivals-app .cl-combo {
  position: relative;
  width: 100%;
}
#yv-festivals-app .cl-combo-input {
  width: 100%;
  padding: 0.38rem 1.6rem 0.38rem 0.5rem;
  border: 1px solid rgba(128, 128, 128, 0.45);
  border-radius: 4px;
  background: var(--bs-body-bg, #fff);
  color: inherit;
  font-size: 0.9rem;
}
#yv-festivals-app .cl-combo-clear {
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
#yv-festivals-app .cl-combo-clear:hover {
  opacity: 1;
}
#yv-festivals-app .cl-combo-list {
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
#yv-festivals-app .cl-combo-item {
  padding: 0.3rem 0.45rem;
  border-radius: 3px;
  font-size: 0.85rem;
  cursor: pointer;
}
#yv-festivals-app .cl-combo-item:hover,
#yv-festivals-app .cl-combo-item.active {
  background: rgba(31, 111, 235, 0.15);
}
#yv-festivals-app .cl-combo-item[aria-selected="true"] {
  font-weight: 600;
}
#yv-festivals-app .cl-combo-empty {
  padding: 0.3rem 0.45rem;
  font-size: 0.82rem;
  opacity: 0.7;
}
</style>

<div id="yv-festivals-app">
<div class="cl-presets">
<span class="cl-presets-label">Examples:</span>
<button type="button" class="cl-preset-btn" data-yv-fpreset="युगादिः">Yugadi — this year</button>
<button type="button" class="cl-preset-btn" data-yv-fpreset="दीपावली">Dīpāvalī — this year</button>
<button type="button" class="cl-preset-btn" data-yv-fpreset="विनायक">Vināyaka — this year</button>
<button type="button" class="cl-preset-btn" data-yv-fpreset="शिवरात्रिः">Śivarātri — this year</button>
</div>
<form id="yv-festivals-form" class="cl-form-card">
<div class="cl-grid">
<div class="cl-field">
<label for="yv-fes-name">Festival (blank lists all festival days)</label>
<select id="yv-fes-name" data-yv="festival"></select>
<div class="cl-sub-note">Titles from this year — type to filter.</div>
</div>
<div class="cl-field">
<label for="yv-fes-loc">Location / System</label>
<select id="yv-fes-loc" data-yv="location"></select>
<div class="cl-sub-note">Available years in parentheses — type to filter.</div>
</div>
<div class="cl-field">
<label for="yv-fes-year">Year</label>
<input id="yv-fes-year" data-yv="year" type="text" inputmode="numeric" pattern="[0-9]{3,4}" placeholder="e.g. 2026" />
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

- Data source: per-year `.tsv` tables on the [`generated-output` branch](https://github.com/jyotisham/jyotisha/tree/generated-output) — the `festivals` column of each day row, same files the [lookup page]({{< ref "lookup.md" >}}) searches.
- The festival dropdown lists every distinct festival title of the chosen year (type to filter); matching is a case-insensitive substring on the festival text.
- Click a date to open the [day details]({{< ref "day-details.md" >}}) viewer for it.
