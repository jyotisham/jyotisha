+++
title = "Calendar Lookup"
description = "Interactive browser lookup for current and historical Indian pañcāṅga calendars (200–2099 CE) by saṃvatsara, lunar month, tithi, vāra, nakṣatra, century, region, or Gregorian/Julian/Hijri date."
+++

Look up historical and current Indian pañcāṅga dates directly in your browser from our pre-generated calendar tables (200–2099 CE, with Ujjain covering 200–1299 CE) — narrow down which year in a century corresponds to a **saṃvatsara**, match partial inscription/chronicle clues (**māsa, tithi, vāra, nakṣatra, era year**), or inspect any **Gregorian / Julian / Hijri** date.

<style>
#cal-lookup-app {
  margin: 1rem 0 2rem;
  font-size: 0.95rem;
}
#cal-lookup-app .cl-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  align-items: center;
  margin-bottom: 0.9rem;
}
#cal-lookup-app .cl-presets-label {
  font-weight: 600;
  margin-right: 0.2rem;
}
#cal-lookup-app .cl-preset-btn,
#cal-lookup-app .cl-btn-secondary {
  border: 1px solid rgba(128, 128, 128, 0.45);
  background: rgba(128, 128, 128, 0.08);
  color: inherit;
  border-radius: 4px;
  padding: 0.25rem 0.6rem;
  font-size: 0.85rem;
  cursor: pointer;
}
#cal-lookup-app .cl-preset-btn:hover,
#cal-lookup-app .cl-btn-secondary:hover {
  background: rgba(128, 128, 128, 0.2);
}
#cal-lookup-app .cl-form-card {
  border: 1px solid rgba(128, 128, 128, 0.35);
  border-radius: 6px;
  padding: 1rem;
  background: rgba(128, 128, 128, 0.04);
}
#cal-lookup-app .cl-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 0.75rem 1rem;
}
#cal-lookup-app .cl-field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
#cal-lookup-app .cl-field.cl-wide {
  grid-column: 1 / -1;
}
#cal-lookup-app .cl-field label {
  font-weight: 600;
  font-size: 0.85rem;
  margin: 0;
}
#cal-lookup-app .cl-field input[type="text"],
#cal-lookup-app .cl-field input[type="number"],
#cal-lookup-app .cl-field select {
  width: 100%;
  padding: 0.38rem 0.5rem;
  border: 1px solid rgba(128, 128, 128, 0.45);
  border-radius: 4px;
  background: var(--bs-body-bg, #fff);
  color: inherit;
  font-size: 0.9rem;
}
#cal-lookup-app .cl-inline {
  display: flex;
  gap: 0.4rem;
  align-items: center;
}
#cal-lookup-app .cl-inline > * {
  flex: 1 1 auto;
}
#cal-lookup-app .cl-inline > select.cl-compact {
  flex: 0 0 auto;
  width: auto;
}
#cal-lookup-app .cl-check {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.82rem;
  font-weight: 400;
  margin-top: 0.2rem;
}
#cal-lookup-app .cl-sub-note {
  font-size: 0.78rem;
  opacity: 0.78;
  margin-top: 0.2rem;
}
#cal-lookup-app .cl-combo {
  position: relative;
  width: 100%;
}
#cal-lookup-app .cl-combo-input {
  width: 100%;
  padding: 0.38rem 1.6rem 0.38rem 0.5rem;
  border: 1px solid rgba(128, 128, 128, 0.45);
  border-radius: 4px;
  background: var(--bs-body-bg, #fff);
  color: inherit;
  font-size: 0.9rem;
}
#cal-lookup-app .cl-combo-clear {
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
#cal-lookup-app .cl-combo-clear:hover {
  opacity: 1;
}
#cal-lookup-app .cl-combo-list {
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
#cal-lookup-app .cl-combo-item {
  padding: 0.3rem 0.45rem;
  border-radius: 3px;
  font-size: 0.85rem;
  cursor: pointer;
}
#cal-lookup-app .cl-combo-item:hover,
#cal-lookup-app .cl-combo-item.active {
  background: rgba(31, 111, 235, 0.15);
}
#cal-lookup-app .cl-combo-item[aria-selected="true"] {
  font-weight: 600;
}
#cal-lookup-app .cl-combo-empty {
  padding: 0.3rem 0.45rem;
  font-size: 0.82rem;
  opacity: 0.7;
}
#cal-lookup-app .cl-north-note {
  border: 1px solid rgba(180, 120, 20, 0.55);
  background: rgba(180, 120, 20, 0.08);
  border-radius: 4px;
  padding: 0.5rem 0.65rem;
  font-size: 0.85rem;
  margin: 0.6rem 0;
}
#cal-lookup-app .cl-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
  align-items: center;
  margin-top: 1rem;
}
#cal-lookup-app .cl-btn-primary {
  background: #1f6feb;
  color: #fff;
  border: 1px solid #1f6feb;
  border-radius: 4px;
  padding: 0.45rem 1.15rem;
  font-weight: 600;
  cursor: pointer;
}
#cal-lookup-app .cl-btn-primary:hover {
  background: #1758be;
}
#cal-lookup-app .cl-status {
  margin: 0.85rem 0 0.5rem;
  font-size: 0.9rem;
}
#cal-lookup-app .cl-status.cl-error {
  color: #b42318;
  font-weight: 600;
}
#cal-lookup-app .cl-summary-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
  margin: 0.5rem 0;
}
#cal-lookup-app .cl-table-wrap {
  overflow-x: auto;
  border: 1px solid rgba(128, 128, 128, 0.3);
  border-radius: 5px;
}
#cal-lookup-app .cl-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
}
#cal-lookup-app .cl-table th,
#cal-lookup-app .cl-table td {
  padding: 0.45rem 0.55rem;
  border-bottom: 1px solid rgba(128, 128, 128, 0.22);
  text-align: left;
  vertical-align: top;
}
#cal-lookup-app .cl-table th {
  background: rgba(128, 128, 128, 0.1);
  white-space: nowrap;
  position: sticky;
  top: 0;
}
#cal-lookup-app .cl-nowrap {
  white-space: nowrap;
}
#cal-lookup-app .cl-sub {
  font-size: 0.78rem;
  opacity: 0.78;
}
#cal-lookup-app .cl-badge {
  display: inline-block;
  padding: 0.12rem 0.4rem;
  border-radius: 3px;
  font-size: 0.76rem;
  background: rgba(31, 111, 235, 0.12);
  border: 1px solid rgba(31, 111, 235, 0.3);
}
#cal-lookup-app .cl-fests {
  min-width: 180px;
  max-width: 340px;
  font-size: 0.8rem;
}
#cal-lookup-app .cl-empty {
  padding: 0.75rem;
  border: 1px dashed rgba(128, 128, 128, 0.4);
  border-radius: 4px;
}
</style>

<div id="cal-lookup-app">
<div class="cl-presets">
<span class="cl-presets-label">Examples:</span>
<button type="button" class="cl-preset-btn" data-cl-preset="plava-1600s">Plava in 1600s (South India)</button>
<button type="button" class="cl-preset-btn" data-cl-preset="date-1667">2-9-1667 (South India, Greg + Jul)</button>
<button type="button" class="cl-preset-btn" data-cl-preset="plava-vaishakha-sat">Plava · Vaiśākha Śukla 3 · Saturday (1600s)</button>
<button type="button" class="cl-preset-btn" data-cl-preset="adhika-2010s">Adhika Jyeṣṭha in 2010s (Bengaluru)</button>
<button type="button" class="cl-preset-btn" data-cl-preset="north-raudra-2020s">Northern Raudra in 2020s (≈ South Parābhava)</button>
</div>
<form id="cl-form" class="cl-form-card">
<div class="cl-grid">
<div class="cl-field cl-wide">
<label for="cl-region">Region / Calendar System</label>
<select id="cl-region"></select>
</div>
<div class="cl-field">
<label for="cl-years">Years / Century</label>
<div class="cl-inline">
<input id="cl-years" type="text" placeholder="e.g. 1600s, 1660-1670, 1667" value="1600s" />
<select id="cl-century-quick" class="cl-compact" title="Quick century fill">
<option value="">Century…</option>
<option value="200s">0200s</option>
<option value="300s">0300s</option>
<option value="400s">0400s</option>
<option value="500s">0500s</option>
<option value="600s">0600s</option>
<option value="700s">0700s</option>
<option value="800s">0800s</option>
<option value="900s">0900s</option>
<option value="1000s">1000s</option>
<option value="1100s">1100s</option>
<option value="1200s">1200s</option>
<option value="1300s">1300s</option>
<option value="1400s">1400s</option>
<option value="1500s">1500s</option>
<option value="1600s">1600s</option>
<option value="1700s">1700s</option>
<option value="1800s">1800s</option>
<option value="1900s">1900s</option>
<option value="2000s">2000s</option>
</select>
</div>
</div>
<div class="cl-field">
<label for="cl-samvatsara">Saṃvatsara (संवत्सरः)</label>
<select id="cl-samvatsara"></select>
</div>
<div class="cl-field">
<label for="cl-samvatsara-system">Saṃvatsara system</label>
<select id="cl-samvatsara-system">
<option value="southern">Southern lunisolar — tables' values (no kṣaya)</option>
<option value="northern">Northern Bārhaspatya — Jupiter-based (with kṣaya)</option>
</select>
<div class="cl-sub-note" id="cl-samvatsara-system-note">Tables store Southern names. Northern Bārhaspatya names run ≈ +13–14 years ahead today (2026: North Raudra = South Parābhava).</div>
</div>
<div class="cl-field">
<label for="cl-masa">Lunar Month (चन्द्रमासः)</label>
<div class="cl-inline">
<select id="cl-masa"></select>
<select id="cl-adhika" class="cl-compact" title="Adhika month filter">
<option value="any">Any</option>
<option value="nija">Nija only</option>
<option value="only">Adhika only</option>
</select>
</div>
</div>
<div class="cl-field">
<label for="cl-tithi">Tithi (तिथिः)</label>
<select id="cl-tithi"></select>
<label class="cl-check">
<input id="cl-sunrise-tithi" type="checkbox" />
Sunrise tithi only (default matches any tithi touched that day)
</label>
</div>
<div class="cl-field">
<label for="cl-vaara">Vāra / Weekday (वासरः)</label>
<select id="cl-vaara"></select>
</div>
<div class="cl-field">
<label for="cl-nakshatra">Nakṣatra (नक्षत्रम्)</label>
<select id="cl-nakshatra"></select>
</div>
<div class="cl-field">
<label for="cl-era-year">Era Year (optional)</label>
<div class="cl-inline">
<select id="cl-era-type" class="cl-compact">
<option value="shaka">Śaka</option>
<option value="vikrama">Vikrama</option>
<option value="kali">Kali</option>
<option value="mauludi">Maulūdī (Tipu)</option>
</select>
<input id="cl-era-year" type="number" placeholder="e.g. 1589" />
</div>
</div>
<div class="cl-field">
<label for="cl-date">Exact Civil / Hijri Date (optional)</label>
<div class="cl-inline">
<input id="cl-date" type="text" placeholder="2-9-1667 or 1667-09-02" />
<select id="cl-date-cal" class="cl-compact" title="Calendar interpretation">
<option value="auto">Auto (Greg+Jul ≤1800, D-M-Y)</option>
<option value="gregorian">Gregorian (D-M-Y / Y-M-D)</option>
<option value="julian">Julian (D-M-Y / Y-M-D)</option>
<option value="mdy">Auto (M-D-Y)</option>
<option value="islamic">Islamic / Hijri prefix</option>
</select>
</div>
</div>
<div class="cl-field">
<label for="cl-festival">Festival keyword (optional)</label>
<input id="cl-festival" type="text" placeholder="e.g. एकादशी, सङ्क्रमण, विनायक" />
</div>
</div>
<div class="cl-actions">
<button type="submit" class="cl-btn-primary">Lookup</button>
<button type="button" id="cl-reset" class="cl-btn-secondary">Reset</button>
<button type="button" id="cl-cancel" class="cl-btn-secondary" style="display:none;">Cancel</button>
</div>
</form>
<div id="cl-status" class="cl-status"></div>
<div id="cl-results"></div>
</div>

<script src="../js/calendar-lookup.js"></script>

## Notes for historical dating

- **Amānta vs. Pūrṇimānta:** South India, Maharashtra, Gujarat, Karnataka, Andhra, and Tamil regions generally use **amānta** months (ending on amāvāsyā), whereas North India generally uses **pūrṇimānta** months (ending on paurṇamāsī). During *kṛṣṇa pakṣa*, the two conventions differ by one month name — pick **Both Amānta & Pūrṇimānta** when unsure.
- **Gregorian vs. Julian:** Catholic Europe switched to Gregorian in October 1582, while Britain and East India Company records in India used the Julian calendar until September 1752 (10 days behind Gregorian in the 1600s, 11 days in 1700–1752). For years ≤ 1800, **Auto** checks both columns.
- **Saṃvatsara cycle — Southern vs. Northern:** pre-generated tables store the **Southern 60-year lunisolar Prabhavādi** names (`1987 = प्रभवः`, no skipped saṃvatsaras — expunction neglected in the South since Śaka 828/831, i.e. ≈ 905–908 CE) in `lunar_samvatsara`. Every row also carries exact **Northern Bārhaspatya** columns — `barhaspatya_samvatsara` (auto = Sewell Table I convention: Sūrya-siddhānta without bīja ≤ Śaka 1422, with bīja after), `barhaspatya_samvatsara_surya/_surya_bija/_arya/_brihatsamhita`, and `barhaspatya_kshaya_expunged` (name or empty). **Northern Bārhaspatya** almanacs follow mean Jupiter with a **kṣaya (expunged) samvatsara roughly every 85–86 years**, so northern names run ahead of southern ones (≈ +13 in 1971, ≈ +14 in 2026; e.g. 2026 North **Raudra** = South **Parābhava**, Vikrama 2083 / Śaka 1948). Use the **Saṃvatsara system** dropdown to choose: *Southern* matches `lunar_samvatsara` exactly, while *Northern* matches your query exactly against all five Bārhaspatya columns (so siddhānta variants that agree on a name all match), and names expunged by kṣaya are listed in a separate expunction report since they label no year. Pre-≈906 CE table names are a proleptic Southern back-projection, not contemporary historical names.
- **Tithi matching:** By default, a tithi filter matches any day on which that tithi occurs at any time between sunrise and the next sunrise (`tithis` column). Check **Sunrise tithi only** to restrict to the tithi prevailing at sunrise.
- **Shareable links:** Each lookup updates the URL `#...` hash so you can bookmark or share exact queries directly. Day links open the [day details]({{< ref "year-details.md" >}}) viewer; span links open the [year summary]({{< ref "year-summary.md" >}}) viewer.
- **Data source:** Year tables (`.tsv`, one header row + tab-separated rows) load from the [`generated-output` branch](https://github.com/jyotisham/jyotisha/tree/generated-output) (`raw.githubusercontent.com`, CORS-enabled) rather than from this site's own pages, since the full 200–2099 CE table set exceeds GitHub Pages' 1 GB site limit. Per-day `.ics` calendars live on the same branch.
