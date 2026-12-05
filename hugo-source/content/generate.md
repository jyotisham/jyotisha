+++
title = "Generate Calendar"
description = "Trigger server-side generation of a pre-generated calendar year (?city=&system=&year=) — runs the Python pipeline on GitHub Actions."
+++

Generate a whole year's calendar tables on demand. This page triggers the repository's generation workflow (the same Python code that built every table here); when the run finishes, the fresh `.tsv` appears on the [`generated-output` branch](https://github.com/jyotisham/jyotisha/tree/generated-output) and in the [year summary]({{< ref "year-summary.md" >}}) viewer. Shareable links use GET parameters, e.g. `?city=sahakAra-nagar-bengaLUru&system=MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180&year=2027`.

<style>
#yv-generate-app {
  margin: 1rem 0 2rem;
  font-size: 0.95rem;
}
#yv-generate-app .cl-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  align-items: center;
  margin-bottom: 0.9rem;
}
#yv-generate-app .cl-presets-label {
  font-weight: 600;
  margin-right: 0.2rem;
}
#yv-generate-app .cl-preset-btn,
#yv-generate-app .cl-btn-secondary {
  border: 1px solid rgba(128, 128, 128, 0.45);
  background: rgba(128, 128, 128, 0.08);
  color: inherit;
  border-radius: 4px;
  padding: 0.25rem 0.6rem;
  font-size: 0.85rem;
  cursor: pointer;
}
#yv-generate-app .cl-preset-btn:hover,
#yv-generate-app .cl-btn-secondary:hover {
  background: rgba(128, 128, 128, 0.2);
}
#yv-generate-app .cl-form-card {
  border: 1px solid rgba(128, 128, 128, 0.35);
  border-radius: 6px;
  padding: 1rem;
  background: rgba(128, 128, 128, 0.04);
}
#yv-generate-app .cl-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 0.75rem 1rem;
}
#yv-generate-app .cl-field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
#yv-generate-app .cl-field label {
  font-weight: 600;
  font-size: 0.85rem;
  margin: 0;
}
#yv-generate-app .cl-field input[type="text"],
#yv-generate-app .cl-field input[type="number"],
#yv-generate-app .cl-field input[type="password"],
#yv-generate-app .cl-field select {
  width: 100%;
  padding: 0.38rem 0.5rem;
  border: 1px solid rgba(128, 128, 128, 0.45);
  border-radius: 4px;
  background: var(--bs-body-bg, #fff);
  color: inherit;
  font-size: 0.9rem;
}
#yv-generate-app .cl-check {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.82rem;
  font-weight: 400;
  margin-top: 0.2rem;
}
#yv-generate-app .cl-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
  align-items: center;
  margin-top: 1rem;
}
#yv-generate-app .cl-btn-primary {
  background: #1f6feb;
  color: #fff;
  border: 1px solid #1f6feb;
  border-radius: 4px;
  padding: 0.45rem 1.15rem;
  font-weight: 600;
  cursor: pointer;
}
#yv-generate-app .cl-btn-primary:hover {
  background: #1758be;
}
#yv-generate-app .cl-status {
  margin: 0.85rem 0 0.5rem;
  font-size: 0.9rem;
}
#yv-generate-app .cl-status.cl-error {
  color: #b42318;
  font-weight: 600;
}
#yv-generate-app .cl-summary-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
  margin: 0.5rem 0;
}
#yv-generate-app .cl-sub {
  font-size: 0.78rem;
  opacity: 0.78;
}
#yv-generate-app .cl-sub-note {
  font-size: 0.78rem;
  opacity: 0.78;
  margin-top: 0.2rem;
}
#yv-generate-app .cl-combo {
  position: relative;
  width: 100%;
}
#yv-generate-app .cl-combo-input {
  width: 100%;
  padding: 0.38rem 1.6rem 0.38rem 0.5rem;
  border: 1px solid rgba(128, 128, 128, 0.45);
  border-radius: 4px;
  background: var(--bs-body-bg, #fff);
  color: inherit;
  font-size: 0.9rem;
}
#yv-generate-app .cl-combo-clear {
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
#yv-generate-app .cl-combo-clear:hover {
  opacity: 1;
}
#yv-generate-app .cl-combo-list {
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
#yv-generate-app .cl-combo-item {
  padding: 0.3rem 0.45rem;
  border-radius: 3px;
  font-size: 0.85rem;
  cursor: pointer;
}
#yv-generate-app .cl-combo-item:hover,
#yv-generate-app .cl-combo-item.active {
  background: rgba(31, 111, 235, 0.15);
}
#yv-generate-app .cl-combo-item[aria-selected="true"] {
  font-weight: 600;
}
#yv-generate-app .cl-combo-empty {
  padding: 0.3rem 0.45rem;
  font-size: 0.82rem;
  opacity: 0.7;
}
</style>

<div id="yv-generate-app">
<div class="cl-presets">
<span class="cl-presets-label">Examples:</span>
<button type="button" class="cl-preset-btn" data-yv-preset="generate-this-year">This year — Bengaluru</button>
<button type="button" class="cl-preset-btn" data-yv-preset="generate-next-year">Next year — Bengaluru</button>
</div>
<form id="yv-generate-form" class="cl-form-card">
<div class="cl-grid">
<div class="cl-field">
<label for="yv-gen-loc">Location / System</label>
<select id="yv-gen-loc" data-yv="location"></select>
<div class="cl-sub-note">Available years in parentheses — type to filter.</div>
</div>
<div class="cl-field">
<label for="yv-gen-year">Year</label>
<input id="yv-gen-year" data-yv="year" type="text" inputmode="numeric" pattern="[0-9]{3,4}" placeholder="e.g. 2027" />
</div>
<div class="cl-field">
<label for="yv-gen-token">GitHub token</label>
<input id="yv-gen-token" data-yv="token" type="password" autocomplete="off" placeholder="Needs Actions: write on jyotisham/jyotisha" />
<div class="cl-sub-note">Stored only in this browser. Never committed anywhere.</div>
</div>
</div>
<div class="cl-grid">
<div class="cl-field">
<label class="cl-check"><input data-yv="fests" type="checkbox" /> Include festivals (slower)</label>
<label class="cl-check"><input data-yv="overwrite" type="checkbox" /> Overwrite existing tables</label>
</div>
</div>
<div class="cl-actions">
<button type="submit" class="cl-btn-primary">Generate</button>
<button type="button" class="cl-btn-secondary" data-yv-reset>Reset</button>
</div>
</form>
<div id="yv-status" class="cl-status"></div>
<div id="yv-results"></div>
</div>

<script src="../js/year-viewer.js"></script>

## Notes

- This triggers the repository's `generate_historical` GitHub Actions workflow with your inputs — the same Python pipeline (`python -m jyotisha.panchaanga.writer.generation_project.summary`) that built every table here. Progress is polled from the Actions API; on success the fresh table links straight into the [year summary]({{< ref "year-summary.md" >}}) viewer.
- The token needs **Actions: write** on `jyotisham/jyotisha` (classic `repo` scope also works). It is kept in this browser's `localStorage` only — the page sends it solely to `api.github.com`.
