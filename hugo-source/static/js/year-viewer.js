/* Year summary & day detail viewers for pre-generated jyotisha calendar TSVs.
 *
 * Two regular Hugo pages use this script (GET parameters, shareable links):
 *   year-summary/?city=<slug>&system=<full>&year=<YYYY>  - whole year table
 *   day-details/?city=<slug>&system=<full>&date=<YYYY-MM-DD> - one day card
 *
 * Year TSVs load cross-origin from the generated-output branch
 * (raw.githubusercontent.com serves Access-Control-Allow-Origin: *).
 *
 * Pure helpers are exported via `module.exports` when loaded in Node for testing.
 */
(function (root) {
  "use strict";

  const DATA_BASE = "https://raw.githubusercontent.com/jyotisham/jyotisha/generated-output";

  // Hugo URL slug -> on-disk directory name (must match calendar-lookup.js REGIONS).
  const CITIES = {
    "Ujjain": "Ujjain",
    "Hampi": "Hampi",
    "Pune": "Pune",
    "Mysore": "Mysore",
    "sahakAra-nagar-bengaLUru": "sahakAra nagar, bengaLUru",
    "Chennai": "Chennai",
    "Dallas": "Dallas",
    "Delhi": "Delhi",
  };

  function pad4(n) {
    return String(n).padStart(4, "0");
  }

  function tsvUrl(citySlug, system, year) {
    const cityDir = CITIES[citySlug];
    if (!cityDir) throw new Error(`Unknown city "${citySlug}".`);
    if (!system) throw new Error("Missing computation system.");
    const y = parseInt(year, 10);
    if (!Number.isInteger(y)) throw new Error(`Invalid year "${year}".`);
    const c = String(Math.floor(y / 100)).padStart(2, "0") + "00s";
    const d = String(Math.floor(y / 10)).padStart(3, "0") + "0s";
    return `${DATA_BASE}/${encodeURIComponent(cityDir)}/${system}/gregorian/${c}/${d}/${pad4(y)}.tsv`;
  }

  function splitTsvLine(line) {
    const out = [];
    let cur = "";
    let inQuotes = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (inQuotes) {
        if (ch === '"') {
          if (line[i + 1] === '"') { cur += '"'; i++; }
          else { inQuotes = false; }
        } else {
          cur += ch;
        }
      } else if (ch === '"') {
        inQuotes = true;
      } else if (ch === "\t") {
        out.push(cur);
        cur = "";
      } else {
        cur += ch;
      }
    }
    out.push(cur);
    return out;
  }

  function parseSummaryTsv(text) {
    const rows = [];
    const lines = text.split(/\r?\n/);
    while (lines.length && lines[lines.length - 1].trim() === "") lines.pop();
    if (!lines.length) return rows;
    const header = splitTsvLine(lines[0]);
    for (let i = 1; i < lines.length; i++) {
      if (lines[i].trim() === "") continue;
      const vals = splitTsvLine(lines[i]);
      const row = {};
      for (let k = 0; k < header.length; k++) {
        const raw = k < vals.length ? vals[k] : "";
        row[header[k]] = /^-?\d+$/.test(raw) ? parseInt(raw, 10) : raw;
      }
      if (row.gregorian) rows.push(row);
    }
    return rows;
  }

  async function fetchTsvRows(url) {
    const resp = await fetch(url);
    if (!resp.ok) throw new Error(`HTTP ${resp.status} fetching ${url}`);
    return parseSummaryTsv(await resp.text());
  }

  function detailsUrl(citySlug, system, year) {
    return tsvUrl(citySlug, system, year).replace(/\.tsv$/, ".details.toml.gz");
  }

  async function fetchGunzip(url) {
    const resp = await fetch(url);
    if (!resp.ok) throw new Error(`HTTP ${resp.status} fetching ${url}`);
    const buf = await resp.arrayBuffer();
    if (typeof DecompressionStream === "undefined") {
      throw new Error("This browser lacks DecompressionStream (gzip) support.");
    }
    const stream = new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"));
    return await new Response(stream).text();
  }

  // Minimal TOML reader for exactly what the details generator emits:
  // `[[day]]` tables with `"one-line"` values and `'''multi-line'''` literals.
  function parseDetailsToml(text) {
    const days = [];
    let current = null;
    const lines = text.split("\n");
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (line.trim() === "[[day]]") {
        current = {};
        days.push(current);
        continue;
      }
      if (!current) continue;
      if (line.match(/^[A-Za-z_]+\s*=\s*'''$/)) {
        const key = line.split("=")[0].trim();
        const buf = [];
        i++;
        // Closing delimiter is always on its own line (see generator).
        while (i < lines.length && lines[i] !== "'''") {
          buf.push(lines[i]);
          i++;
        }
        current[key] = buf.join("\n");
        continue;
      }
      const m = line.match(/^([A-Za-z_]+)\s*=\s*("(?:[^"\\]|\\.)*")\s*$/);
      if (m) {
        current[m[1]] = JSON.parse(m[2]);
      }
    }
    return days;
  }

  // Tiny markdown-subset renderer for the generator's day text:
  // ###/#### headers, | tables |, **bold**, ---/___ rules, - lists.
  function renderMdSubset(text) {
    const lines = String(text || "").split("\n");
    let html = "";
    let i = 0;
    function inline(s) {
      return escHtml(s)
        .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
        .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    }
    while (i < lines.length) {
      const line = lines[i];
      const t = line.trim();
      if (t === "") { i++; continue; }
      let m = t.match(/^(#{2,6})\s+(.*)$/);
      if (m) {
        const lvl = Math.min(m[1].length, 6);
        html += `<h${lvl}>${inline(m[2])}</h${lvl}>`;
        i++;
        continue;
      }
      if (/^([-*_])\1{2,}\s*$/.test(t)) {
        html += "<hr>";
        i++;
        continue;
      }
      if (t.startsWith("|")) {
        const rows = [];
        while (i < lines.length && lines[i].trim().startsWith("|")) {
          rows.push(lines[i].trim());
          i++;
        }
        const cells = (r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
        let tHtml = "<table class=\"cl-table\"><tbody>";
        let first = true;
        for (const r of rows) {
          if (/^[\s|:-]+$/.test(r)) continue; // separator row
          const tag = first ? "th" : "td";
          tHtml += `<tr>${cells(r).map((c) => `<${tag}>${inline(c)}</${tag}>`).join("")}</tr>`;
          first = false;
        }
        html += tHtml + "</tbody></table>";
        continue;
      }
      if (t.startsWith("- ")) {
        html += "<ul>";
        while (i < lines.length && lines[i].trim().startsWith("- ")) {
          html += `<li>${inline(lines[i].trim().slice(2))}</li>`;
          i++;
        }
        html += "</ul>";
        continue;
      }
      html += `<p>${inline(t)}</p>`;
      i++;
    }
    return html;
  }

  function escHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function viewerLink(page, params) {
    const q = Object.entries(params)
      .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`)
      .join("&");
    return `../${page}/?${q}`;
  }

  function angaHtml(text) {
    if (!text) return "";
    return escHtml(text)
      .replace(/\*\*तिथिः\*\*\s*—\s*/g, "")
      .replace(/\*\*नक्षत्रम्\*\*\s*—\s*/g, "");
  }

  function eraBadges(row) {
    const eras = [];
    if (row["lunar_year (shaka)"] != null && row["lunar_year (shaka)"] !== "") eras.push(`Śaka ${row["lunar_year (shaka)"]}`);
    if (row["lunar_year (vikrama)"] != null && row["lunar_year (vikrama)"] !== "") eras.push(`Vik ${row["lunar_year (vikrama)"]}`);
    if (row["lunar_year (kali)"] != null && row["lunar_year (kali)"] !== "") eras.push(`Kali ${row["lunar_year (kali)"]}`);
    if (row["lunar_year (maudUdI)"] != null && row["lunar_year (maudUdI)"] !== "") eras.push(`Maulūdī ${row["lunar_year (maudUdI)"]}`);
    return eras;
  }

  function samvatsaraCell(row) {
    const autoVal = row.barhaspatya_samvatsara || "";
    const ksh = row.barhaspatya_kshaya_expunged || "";
    const variants = ["surya", "surya_bija", "arya", "brihatsamhita"]
      .map((s) => row[`barhaspatya_samvatsara_${s}`])
      .filter((v) => v && v !== autoVal);
    const uniq = [...new Set(variants)];
    return `<strong>${escHtml(row.lunar_samvatsara || "")}</strong> <span class="cl-sub">(South)</span>`
      + (autoVal ? `<div class="cl-sub">North auto: ${escHtml(autoVal)}</div>` : "")
      + (uniq.length ? `<div class="cl-sub">also: ${escHtml(uniq.join(", "))}</div>` : "")
      + (ksh ? `<div class="cl-sub">kṣaya: ${escHtml(ksh)} expunged</div>` : "");
  }

  function renderRichDay(day) {
    return `<h2>${escHtml(day.gregorian)}</h2>
      ${day.title ? `<p><strong>${escHtml(day.title)}</strong></p>` : ""}
      ${renderMdSubset(day.details || "")}
      ${day.festivals && day.festivals.trim() ? `<h3>उत्सवाः</h3>${renderMdSubset(day.festivals)}` : ""}`;
  }

  function detailsSourceLine(city, system, year) {
    return `<p class="cl-sub">Source: <a href="${escHtml(detailsUrl(city, system, year))}">${escHtml(pad4(year))}.details.toml.gz</a></p>`;
  }
  function renderDayCard(row, citySlug, system) {
    const eras = eraBadges(row);
    const solar = row.sidereal_solar_month
      ? `${row.sidereal_solar_month} (${row.sidereal_solar})`
      : (row.sidereal_solar || "");
    const tipu = row.lunar_month_tipu
      ? `<div class="cl-sub">Tipu: ${escHtml(row.lunar_month_tipu)}</div>` : "";
    return `<table class="cl-table">
      <tbody>
        <tr><th>Gregorian</th><td><strong>${escHtml(row.gregorian)}</strong>
          ${row.julian ? `<div class="cl-sub">Julian: ${escHtml(row.julian)}</div>` : ""}
          <div class="cl-sub">Indian civil: ${escHtml(row.Indian_civil || "")}</div></td></tr>
        <tr><th>Islamic</th><td>${row.islamic ? `${escHtml(row.islamic)} <span class="cl-sub">${escHtml(row.islamic_month || "")}</span>` : "—"}</td></tr>
        <tr><th>Saṃvatsara &amp; era</th><td>${samvatsaraCell(row)}
          <div class="cl-sub">${escHtml(eras.join(" · "))}</div></td></tr>
        <tr><th>Lunar month</th><td>${escHtml(row.lunar_month || "")} <span class="cl-sub">(${escHtml(row.lunar || "")})</span>${tipu}</td></tr>
        <tr><th>Vāra</th><td>${escHtml(row.vaara || "")}</td></tr>
        <tr><th>Tithis</th><td>${angaHtml(row.tithis)}</td></tr>
        <tr><th>Nakṣatras</th><td>${angaHtml(row.lunar_nakshatras)}</td></tr>
        <tr><th>Solar / tropical</th><td>${escHtml(solar)}
          <div class="cl-sub">${escHtml(row.tropical_month || "")} (${escHtml(row.tropical || "")})</div></td></tr>
        <tr><th>Festivals</th><td>${escHtml(row.festivals || "—")}</td></tr>
      </tbody>
    </table>
    <p class="cl-sub">Source: <a href="${escHtml(tsvUrl(citySlug, system, row.gregorian.slice(0, 4)))}">${escHtml(row.gregorian.slice(0, 4))}.tsv</a>
    · <a href="${escHtml(viewerLink("year-summary", { city: citySlug, system, year: row.gregorian.slice(0, 4) }))}">whole year</a></p>`;
  }

  // (mirrors calendar-lookup.js normalizeForSearch).
  function normalizeForSearch(s) {
    let r = String(s || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/x/g, "ks")
      .replace(/sh/g, "s")
      .replace(/ch/g, "c")
      .replace(/ri/g, "r")
      .replace(/ee/g, "i")
      .replace(/oo/g, "u")
      .replace(/([a-z])\1+/g, "$1");
    if (r.length > 3 && r.endsWith("h")) r = r.slice(0, -1);
    return r;
  }

  // Location catalog mirroring calendar-lookup.js REGIONS segments:
  // one entry per (city, system) series with its covered year range.
  const SYS_AMAANTA = "MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180";
  const SYS_PURNIMANTA = "MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_PURNIMANTA__CHITRA_AT_180";
  const SYS_FULL_MOON = "MULTI_FULL_MOON_SIDEREAL_MONTH_ADHIKA__CHITRA_AT_180";
  const SYS_KAUNDINYAYANA = "SOLSTICE_POST_DARK_10_ADHIKA__CHITRA_AT_180";
  const LOCATIONS = [
    { slug: "Ujjain", label: "Ujjain", system: SYS_AMAANTA, preset: "amaanta", sysShort: "Am\u0101nta", start: 200, end: 1299 },
    { slug: "Hampi", label: "Hampi", system: SYS_AMAANTA, preset: "amaanta", sysShort: "Am\u0101nta", start: 1300, end: 1624 },
    { slug: "Pune", label: "Pune", system: SYS_AMAANTA, preset: "amaanta", sysShort: "Am\u0101nta", start: 1625, end: 1849 },
    { slug: "Mysore", label: "Mysore", system: SYS_AMAANTA, preset: "amaanta", sysShort: "Am\u0101nta", start: 1730, end: 1949 },
    { slug: "sahakAra-nagar-bengaLUru", label: "Bengaluru", system: SYS_AMAANTA, preset: "amaanta", sysShort: "Am\u0101nta", start: 1950, end: 2026 },
    { slug: "sahakAra-nagar-bengaLUru", label: "Bengaluru", system: SYS_KAUNDINYAYANA, preset: "kaundinyayana", sysShort: "Kau\u1e47\u1e0diny\u0101yana", start: 2010, end: 2026 },
    { slug: "Chennai", label: "Chennai", system: SYS_AMAANTA, preset: "amaanta", sysShort: "Am\u0101nta", start: 2023, end: 2026 },
    { slug: "Dallas", label: "Dallas", system: SYS_AMAANTA, preset: "amaanta", sysShort: "Am\u0101nta", start: 2026, end: 2026 },
    { slug: "Ujjain", label: "Ujjain", system: SYS_PURNIMANTA, preset: "purnimanta", sysShort: "P\u016br\u1e47im\u0101nta", start: 200, end: 923 },
    { slug: "Delhi", label: "Delhi", system: SYS_PURNIMANTA, preset: "purnimanta", sysShort: "P\u016br\u1e47im\u0101nta", start: 924, end: 2049 },
    { slug: "Delhi", label: "Delhi", system: SYS_AMAANTA, preset: "amaanta", sysShort: "Am\u0101nta", start: 850, end: 1250 },
    { slug: "Delhi", label: "Delhi", system: SYS_FULL_MOON, preset: "full_moon", sysShort: "Full-moon", start: 850, end: 2099 },
  ];
  const DEFAULT_LOCATION = 4; // Bengaluru Am\u0101nta.

  function locationLabel(loc) {
    return `${loc.label} \u2014 ${loc.sysShort} (${loc.start}\u2013${loc.end})`;
  }

  function findLocation(citySlug, system) {
    return LOCATIONS.findIndex((l) => l.slug === citySlug && l.system === system);
  }

  function resolveLocation(q) {
    const idx = (q.get("city") && q.get("system")) ? findLocation(q.get("city"), q.get("system")) : -1;
    return idx >= 0 ? idx : DEFAULT_LOCATION;
  }

  function todayIso() {
    const t = new Date();
    return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
  }

  // Export pure functions for Node unit tests
  if (typeof module !== "undefined" && module.exports) {
    module.exports = { DATA_BASE, CITIES, LOCATIONS, DEFAULT_LOCATION, locationLabel, findLocation, normalizeForSearch, setupViewerForm, filterFestivalRows, distinctFestivalTitles, tsvUrl, detailsUrl, splitTsvLine, parseSummaryTsv, parseDetailsToml, renderMdSubset, viewerLink };
  }

  // ---- Browser wiring ----
  if (typeof document === "undefined") return;

  function setStatus(html, isError) {
    const el = document.getElementById("yv-status");
    if (!el) return;
    el.innerHTML = html;
    el.className = isError ? "cl-status cl-error" : "cl-status";
  }

  function getParams() {
    return new URLSearchParams(window.location.search);
  }

  // Diacritic- and spelling-insensitive matching for the location combobox

  // ---- Searchable combobox (ported from calendar-lookup.js) ----
  // The native <select> stays the source of truth; a combobox wrapper
  // provides type-to-filter UI. All behavior is wired via document-level
  // delegation (theme scripts can drop directly-attached listeners).
  function comboElements(selectId) {
    const wrap = document.querySelector(`.cl-combo[data-for="${selectId}"]`);
    if (!wrap) return null;
    return {
      wrap,
      input: wrap.querySelector(".cl-combo-input"),
      list: wrap.querySelector(".cl-combo-list"),
      clear: wrap.querySelector(".cl-combo-clear"),
    };
  }

  function selectDisplayLabel(select) {
    const opt = select.options[select.selectedIndex];
    return opt ? opt.textContent : "";
  }

  function syncComboFromSelect(selectId) {
    const sel = document.getElementById(selectId);
    const parts = comboElements(selectId);
    if (!sel || !parts) return;
    parts.input.value = selectDisplayLabel(sel);
    parts.input.dataset.value = sel.value;
  }

  function filterOptionsForQuery(select, query) {
    const q = normalizeForSearch(query.trim());
    const out = [];
    for (const opt of select.options) {
      if (!opt.value) {
        out.push(opt);
        continue;
      }
      if (!q) {
        out.push(opt);
        continue;
      }
      const hay = normalizeForSearch(`${opt.textContent} ${opt.value}`);
      if (hay.includes(q)) out.push(opt);
    }
    return out;
  }

  function renderComboList(selectId, query) {
    const sel = document.getElementById(selectId);
    const parts = comboElements(selectId);
    if (!sel || !parts) return;
    const matches = filterOptionsForQuery(sel, query || "");
    parts.list.innerHTML = "";
    if (!matches.length) {
      const li = document.createElement("li");
      li.className = "cl-combo-empty";
      li.textContent = "No matches \u2014 clear the text to see all options.";
      parts.list.appendChild(li);
    } else {
      for (const opt of matches.slice(0, 200)) {
        const li = document.createElement("li");
        li.className = "cl-combo-item";
        li.setAttribute("role", "option");
        li.dataset.value = opt.value;
        li.textContent = opt.textContent;
        if (opt.value === String(sel.value)) li.setAttribute("aria-selected", "true");
        parts.list.appendChild(li);
      }
      if (matches.length > 200) {
        const more = document.createElement("li");
        more.className = "cl-combo-empty";
        more.textContent = `\u2026 ${matches.length - 200} more \u2014 keep typing to narrow.`;
        parts.list.appendChild(more);
      }
    }
    parts.list.hidden = false;
    parts.input.setAttribute("aria-expanded", "true");
  }

  function closeComboList(selectId) {
    const parts = comboElements(selectId);
    if (!parts) return;
    parts.list.hidden = true;
    parts.input.setAttribute("aria-expanded", "false");
  }

  function pickBestMatch(select, query) {
    const nq = normalizeForSearch(query.trim());
    if (!nq) return null;
    const matches = filterOptionsForQuery(select, query);
    const withValue = matches.filter((o) => o.value);
    if (!withValue.length) return null;
    const exactValue = withValue.find((o) => normalizeForSearch(o.value) === nq);
    if (exactValue) return exactValue;
    const exactLabel = withValue.find((o) => normalizeForSearch(o.textContent.trim()) === nq);
    if (exactLabel) return exactLabel;
    return withValue[0];
  }

  function enhanceSelectToSearchable(select) {
    if (!select || !select.id || !select.parentElement || select.dataset.comboEnhanced === "1") {
      if (select && select.id) syncComboFromSelect(select.id);
      return;
    }
    select.dataset.comboEnhanced = "1";
    select.style.display = "none";
    select.setAttribute("aria-hidden", "true");
    select.tabIndex = -1;

    const selectId = select.id;
    const wrap = document.createElement("div");
    wrap.className = "cl-combo";
    wrap.dataset.for = selectId;

    const input = document.createElement("input");
    input.type = "text";
    input.className = "cl-combo-input";
    input.dataset.for = selectId;
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("autocomplete", "off");
    input.placeholder = "Type to filter\u2026";

    const clear = document.createElement("button");
    clear.type = "button";
    clear.className = "cl-combo-clear";
    clear.dataset.for = selectId;
    clear.title = "Clear selection";
    clear.textContent = "\u00d7";

    const list = document.createElement("ul");
    list.className = "cl-combo-list";
    list.dataset.for = selectId;
    list.setAttribute("role", "listbox");
    list.hidden = true;

    wrap.appendChild(input);
    wrap.appendChild(clear);
    wrap.appendChild(list);
    select.parentElement.insertBefore(wrap, select.nextSibling);
    syncComboFromSelect(selectId);
  }

  let yvComboDelegationWired = false;
  function setupComboDelegation() {
    if (yvComboDelegationWired || typeof document === "undefined") return;
    yvComboDelegationWired = true;
    document.addEventListener("input", (ev) => {
      const t = ev.target;
      if (t && t.classList && t.classList.contains("cl-combo-input") && t.dataset.for) {
        renderComboList(t.dataset.for, t.value);
      }
    });
    document.addEventListener("focusin", (ev) => {
      const t = ev.target;
      if (t && t.classList && t.classList.contains("cl-combo-input") && t.dataset.for) {
        renderComboList(t.dataset.for, t.value);
      }
    });
    document.addEventListener("click", (ev) => {
      const t = ev.target;
      if (!t || !t.closest) return;
      const item = t.closest(".cl-combo-item");
      if (item && item.dataset.value !== undefined) {
        const sel = document.getElementById(item.closest(".cl-combo").dataset.for);
        if (sel) {
          sel.value = item.dataset.value;
          syncComboFromSelect(sel.id);
          closeComboList(sel.id);
        }
        return;
      }
      const clear = t.closest && t.closest(".cl-combo-clear");
      if (clear) {
        const sel = document.getElementById(clear.dataset.for);
        if (sel) {
          sel.selectedIndex = 0;
          syncComboFromSelect(sel.id);
          renderComboList(sel.id, "");
          const parts = comboElements(sel.id);
          if (parts) parts.input.focus();
        }
        return;
      }
      const open = t.closest && t.closest(".cl-combo-input");
      if (!open) {
        document.querySelectorAll(".cl-combo-list").forEach((ul) => { ul.hidden = true; });
      }
    });
    document.addEventListener("keydown", (ev) => {
      const t = ev.target;
      if (!t || !t.classList || !t.classList.contains("cl-combo-input") || !t.dataset.for) return;
      const sel = document.getElementById(t.dataset.for);
      if (!sel) return;
      if (ev.key === "Enter") {
        ev.preventDefault();
        const best = pickBestMatch(sel, t.value);
        if (best) {
          sel.value = best.value;
          syncComboFromSelect(sel.id);
        }
        closeComboList(sel.id);
        const form = sel.closest("form");
        if (form) form.requestSubmit();
      } else if (ev.key === "Escape") {
        closeComboList(t.dataset.for);
      } else if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        renderComboList(t.dataset.for, t.value);
        const parts = comboElements(t.dataset.for);
        const items = parts ? [...parts.list.querySelectorAll(".cl-combo-item")] : [];
        if (items.length) {
          const cur = items.findIndex((li) => li.getAttribute("aria-selected") === "true");
          const nxt = ev.key === "ArrowDown" ? (cur + 1) % items.length : (cur - 1 + items.length) % items.length;
          items.forEach((li) => li.removeAttribute("aria-selected"));
          items[nxt].setAttribute("aria-selected", "true");
          items[nxt].scrollIntoView({ block: "nearest" });
        }
      }
    });
    document.addEventListener("focusout", (ev) => {
      const t = ev.target;
      if (!t || !t.classList || !t.classList.contains("cl-combo-input") || !t.dataset.for) return;
      setTimeout(() => {
        const sel = document.getElementById(t.dataset.for);
        if (!sel) return;
        const best = pickBestMatch(sel, t.value);
        if (best) {
          sel.value = best.value;
          syncComboFromSelect(sel.id);
        } else {
          syncComboFromSelect(sel.id);
        }
        closeComboList(sel.id);
      }, 150);
    });
  }

  function setupViewerForm(formId, page, extraField, extraDefault) {
    const form = document.getElementById(formId);
    if (!form) return;
    const q = getParams();
    const locSel = form.querySelector('[data-yv="location"]');
    if (locSel) {
      locSel.innerHTML = LOCATIONS.map((loc, i) =>
        `<option value="${i}">${escHtml(locationLabel(loc))}</option>`).join("");
      const qi = (q.get("city") && q.get("system")) ? findLocation(q.get("city"), q.get("system")) : -1;
      locSel.value = String(qi >= 0 ? qi : DEFAULT_LOCATION);
    }
    const extra = extraField && form.querySelector(`[data-yv="${extraField}"]`);
    if (extra) extra.value = q.get(extraField) || extraDefault || "";
    if (locSel) enhanceSelectToSearchable(locSel);
    setupComboDelegation();
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const loc = LOCATIONS[parseInt(locSel ? locSel.value : String(DEFAULT_LOCATION), 10)] || LOCATIONS[DEFAULT_LOCATION];
      const params = { city: loc.slug, system: loc.system };
      form.querySelectorAll("[data-yv]").forEach((el) => {
        const k = el.dataset && el.dataset.yv;
        if (!k || k === "location") return;
        const v = (el.value || "").trim();
        if (v) params[k] = v;
      });
      window.location.assign(viewerLink(page, params));
    });
    // Preset buttons (static data-* params or dynamic data-yv-preset).
    const root = form.parentElement;
    if (root) {
      root.querySelectorAll("[data-yv-loc]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const loc = LOCATIONS[parseInt(btn.dataset.yvLoc, 10)] || LOCATIONS[DEFAULT_LOCATION];
          const params = { city: loc.slug, system: loc.system };
          if (btn.dataset.year) params.year = btn.dataset.year;
          if (btn.dataset.date) params.date = btn.dataset.date;
          window.location.assign(viewerLink(page, params));
        });
      });
      root.querySelectorAll("[data-city][data-system]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const params = { city: btn.dataset.city, system: btn.dataset.system };
          if (btn.dataset.year) params.year = btn.dataset.year;
          if (btn.dataset.date) params.date = btn.dataset.date;
          window.location.assign(viewerLink(page, params));
        });
      });
      root.querySelectorAll("[data-yv-fpreset]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const beng = LOCATIONS[DEFAULT_LOCATION];
          window.location.assign(viewerLink(page, {
            city: beng.slug, system: beng.system,
            year: String(new Date().getFullYear()), festival: btn.dataset.yvFpreset,
          }));
        });
      });
      root.querySelectorAll("[data-yv-preset]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const beng = LOCATIONS[DEFAULT_LOCATION];
          const t = new Date();
          if (page === "day-details" && btn.dataset.yvPreset === "today") {
            window.location.assign(viewerLink(page, { city: beng.slug, system: beng.system, date: todayIso() }));
          } else if (page === "year-summary" && btn.dataset.yvPreset === "this-year") {
            window.location.assign(viewerLink(page, { city: beng.slug, system: beng.system, year: String(t.getFullYear()) }));
          } else if (page === "generate" && btn.dataset.yvPreset === "generate-this-year") {
            window.location.assign(viewerLink(page, { city: beng.slug, system: beng.system, year: String(t.getFullYear()) }));
          } else if (page === "generate" && btn.dataset.yvPreset === "generate-next-year") {
            window.location.assign(viewerLink(page, { city: beng.slug, system: beng.system, year: String(t.getFullYear() + 1) }));
          }
        });
      });
      const reset = root.querySelector("[data-yv-reset]");
      if (reset) reset.addEventListener("click", () => {
        window.location.assign(window.location.pathname);
      });
    }
  }


  function whenSpreadsheetsReady(fn) {
    function ready() {
      return typeof module_uiLib !== "undefined" && module_uiLib &&
        module_uiLib.default && module_uiLib.default.spreadsheets;
    }
    let done = false;
    const go = () => { if (!done && ready()) { done = true; fn(); } };
    if (ready()) { done = true; fn(); return; }
    document.addEventListener("sdThemeDone", go, { once: true });
    setTimeout(go, 15000);
  }

  async function runSummary() {
    const app = document.getElementById("yv-summary-app");
    if (!app) return;
    setupViewerForm("yv-summary-form", "year-summary", "year", String(new Date().getFullYear()));
    const q = getParams();
    const locIdx = resolveLocation(q);
    const city = (q.get("city") || LOCATIONS[locIdx].slug);
    const system = (q.get("system") || LOCATIONS[locIdx].system);
    const year = q.get("year") || String(new Date().getFullYear());
    const out = document.getElementById("yv-results");
    let url;
    try {
      url = tsvUrl(city, system, year);
    } catch (err) {
      setStatus(escHtml(err.message), true);
      return;
    }
    const statusHtml = `Loading <strong>${escHtml(year)}</strong> \u2014 ${escHtml(city)} \u00b7 <code>${escHtml(system)}</code>. Raw: <a href="${escHtml(url)}">${escHtml(year)}.tsv</a>`;
    setStatus(statusHtml, false);
    out.innerHTML = "";
    const sheet = document.createElement("div");
    sheet.className = "spreadsheet";
    sheet.setAttribute("src", url);
    sheet.setAttribute("fullHeightWithRowsPerScreen", "30");
    sheet.setAttribute("link-columns", "gregorian");
    sheet.setAttribute("link-template",
      viewerLink("day-details", { city, system, date: "{value}" }).replace("%7Bvalue%7D", "{value}"));
    out.appendChild(sheet);
    whenSpreadsheetsReady(() => {
      try {
        module_uiLib.default.spreadsheets.fillSheets(out);
      } catch (err) {
        setStatus(`Table widget failed to load (${escHtml(err.message)}). Use the raw TSV link above.`, true);
      }
    });
  }

  async function runDetails() {
    const app = document.getElementById("yv-details-app");
    if (!app) return;
    setupViewerForm("yv-details-form", "day-details", "date", todayIso());
    const q = getParams();
    const locIdx = resolveLocation(q);
    const city = (q.get("city") || LOCATIONS[locIdx].slug);
    const system = (q.get("system") || LOCATIONS[locIdx].system);
    const date = q.get("date") || todayIso();
    const out = document.getElementById("yv-results");
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
    if (!m) {
      setStatus(`Invalid date "${escHtml(date)}" — expected <code>YYYY-MM-DD</code>.`, true);
      return;
    }
    const year = parseInt(m[1], 10);
    // Prefer the rich per-day details bundle; fall back to the TSV summary
    // row for years/systems without one (e.g. historical years, Kauṇḍinyāyana).
    let day = null;
    try {
      setStatus(`Loading ${escHtml(date)}…`, false);
      const days = parseDetailsToml(await fetchGunzip(detailsUrl(city, system, year)));
      day = days.find((d) => d.gregorian === date) || null;
    } catch (_) {
      day = null;
    }
    let rows;
    try {
      rows = await fetchTsvRows(tsvUrl(city, system, year));
    } catch (err) {
      if (!day) {
        setStatus(escHtml(err.message), true);
        return;
      }
      rows = [];
    }
    let idx = rows.findIndex((r) => r.gregorian === date);
    if (!day && idx === -1) {
      // Date outside this city's coverage for the year (or a gap): no card.
      setStatus(`No row for ${escHtml(date)} in ${escHtml(city)} / <code>${escHtml(system)}</code> ${year}.`, true);
      return;
    }
    // Neighbour links, crossing year boundaries when needed.
    async function neighbor(delta) {
      const j = idx + delta;
      if (j >= 0 && j < rows.length) return rows[j].gregorian;
      try {
        const other = await fetchTsvRows(tsvUrl(city, system, year + delta));
        if (!other.length) return null;
        return delta < 0 ? other[other.length - 1].gregorian : other[0].gregorian;
      } catch (_) {
        return null;
      }
    }
    const [prev, next] = [await neighbor(-1), await neighbor(1)];
    const nav = `<div class="cl-summary-bar"><span>`
      + (prev ? `<a href="${escHtml(viewerLink("day-details", { city, system, date: prev }))}">← ${escHtml(prev)}</a>` : `<span class="cl-sub">← start</span>`)
      + ` · <a href="${escHtml(viewerLink("year-summary", { city, system, year }))}">${escHtml(String(year))} year</a> · `
      + (next ? `<a href="${escHtml(viewerLink("day-details", { city, system, date: next }))}">${escHtml(next)} →</a>` : `<span class="cl-sub">end →</span>`)
      + `</span></div>`;
    setStatus(`${escHtml(city)} · <code>${escHtml(system)}</code> · <strong>${escHtml(date)}</strong>`, false);
    if (day) {
      out.innerHTML = nav + renderRichDay(day) + detailsSourceLine(city, system, year);
    } else {
      out.innerHTML = nav + renderDayCard(rows[idx], city, system);
    }
  }

  // Festival search over a year's TSV rows (substring on the festivals column,
  // diacritic-insensitive on both sides; empty query matches every festival day).
  function filterFestivalRows(rows, query) {
    const q = normalizeForSearch((query || "").trim());
    return rows.filter((r) => {
      const f = r.festivals || "";
      if (!f.trim()) return false;
      if (!q) return true;
      return normalizeForSearch(f).includes(q);
    });
  }

  // Distinct festival titles in year order (split on ", ").
  function distinctFestivalTitles(rows) {
    const seen = new Set();
    const out = [];
    for (const r of rows) {
      for (const part of String(r.festivals || "").split(",")) {
        const t = part.trim();
        if (t && !seen.has(t)) {
          seen.add(t);
          out.push(t);
        }
      }
    }
    return out;
  }

  async function runFestivals() {
    const app = document.getElementById("yv-festivals-app");
    if (!app) return;
    setupViewerForm("yv-festivals-form", "festival-lookup", "year", String(new Date().getFullYear()));
    const q = getParams();
    const locIdx = resolveLocation(q);
    const city = (q.get("city") || LOCATIONS[locIdx].slug);
    const system = (q.get("system") || LOCATIONS[locIdx].system);
    const year = q.get("year") || String(new Date().getFullYear());
    const out = document.getElementById("yv-results");
    let rows;
    try {
      const url = tsvUrl(city, system, year);
      setStatus(`Loading <strong>${escHtml(year)}</strong> — ${escHtml(city)} …`, false);
      rows = await fetchTsvRows(url);
    } catch (err) {
      setStatus(escHtml(err.message), true);
      return;
    }
    // Festival combobox: distinct titles of the loaded year.
    const festSel = document.querySelector('#yv-festivals-form [data-yv="festival"]');
    const wantRaw = (q.get("festival") || "युगादिः").trim();
    if (festSel && festSel.tagName === "SELECT") {
      const titles = distinctFestivalTitles(rows);
      festSel.innerHTML = `<option value="">(all festival days)</option>` + titles.map((t) =>
        `<option value="${escHtml(t)}">${escHtml(t)}</option>`).join("");
      enhanceSelectToSearchable(festSel);
      setupComboDelegation();
      const exact = wantRaw && titles.find((t) => t === wantRaw);
      // Exact title selected verbatim; otherwise fall back to substring
      // matching so generic queries (e.g. युगादिः) still match all variants.
      festSel.value = exact || "";
      syncComboFromSelect(festSel.id);
      var festQ = exact || wantRaw;
    } else {
      var festQ = wantRaw;
    }
    const hits = filterFestivalRows(rows, festQ);
    const nav = `<div class="cl-summary-bar"><span>Found <strong>${hits.length}</strong> day(s) matching <strong>${escHtml(festQ || "(all festivals)")}</strong> · <a href="${escHtml(viewerLink("year-summary", { city, system, year }))}">${escHtml(year)} year</a></span></div>`;
    if (!hits.length) {
      out.innerHTML = nav + `<p class="cl-empty">No matching festival days found. Try a shorter keyword.</p>`;
      return;
    }
    const body = hits.map((row) =>
      `<tr><td class="cl-nowrap"><a href="${escHtml(viewerLink("day-details", { city, system, date: row.gregorian }))}"><strong>${escHtml(row.gregorian)}</strong></a>`
      + (row.julian ? `<div class="cl-sub">Jul: ${escHtml(row.julian)}</div>` : "") + `</td>`
      + `<td>${escHtml(row.festivals || "")}</td>`
      + `<td class="cl-nowrap">${escHtml(row.lunar_month || "")} <span class="cl-sub">(${escHtml(row.lunar || "")})</span></td>`
      + `<td class="cl-nowrap">${escHtml(row.tithis ? row.tithis.replace(/\*\*तिथिः\*\*\s*—\s*/g, "") : "")}</td>`
      + `<td class="cl-nowrap">${escHtml(row.vaara || "")}</td></tr>`).join("");
    out.innerHTML = nav
      + `<div class="cl-table-wrap"><table class="cl-table"><thead><tr><th>Date</th><th>Festivals</th><th>Lunar month</th><th>Tithis</th><th>Vāra</th></tr></thead><tbody>${body}</tbody></table></div>`;
  }

  async function ghApi(path, token, init) {
    const resp = await fetch(`https://api.github.com/repos/jyotisham/jyotisha${path}`, {
      headers: {
        "Accept": "application/vnd.github+json",
        "Authorization": `Bearer ${token}`,
      },
      ...(init || {}),
    });
    if (!resp.ok) {
      const body = await resp.text().catch(() => "");
      throw new Error(`GitHub API ${resp.status}: ${body.slice(0, 200) || resp.statusText}`);
    }
    if (resp.status === 204) return null;
    return resp.json();
  }

  async function runGenerate() {
    const app = document.getElementById("yv-generate-app");
    if (!app) return;
    const form = document.getElementById("yv-generate-form");
    const q = getParams();
    const locIdx = findLocation(q.get("city"), q.get("system"));
    const out = document.getElementById("yv-results");
    // Location combobox (same component as the other viewer pages).
    const locSel = form.querySelector('[data-yv="location"]');
    if (locSel) {
      locSel.innerHTML = LOCATIONS.map((loc, i) =>
        `<option value="${i}">${escHtml(locationLabel(loc))}</option>`).join("");
      locSel.value = String(locIdx >= 0 ? locIdx : DEFAULT_LOCATION);
      enhanceSelectToSearchable(locSel);
      setupComboDelegation();
    }
    const yearInput = form.querySelector('[data-yv="year"]');
    if (yearInput && !yearInput.value) yearInput.value = q.get("year") || String(new Date().getFullYear());
    const tokenInput = form.querySelector('[data-yv="token"]');
    try {
      if (tokenInput && !tokenInput.value) tokenInput.value = window.localStorage.getItem("jyotisha_gh_token") || "";
    } catch (_) { /* private mode */ }
    const root = form.parentElement;
    if (root) {
      root.querySelectorAll("[data-yv-preset]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const beng = LOCATIONS[DEFAULT_LOCATION];
          const t = new Date();
          const y = btn.dataset.yvPreset === "generate-next-year" ? t.getFullYear() + 1 : t.getFullYear();
          window.location.assign(viewerLink("generate", { city: beng.slug, system: beng.system, year: String(y) }));
        });
      });
      const reset = root.querySelector("[data-yv-reset]");
      if (reset) reset.addEventListener("click", () => {
        window.location.assign(window.location.pathname);
      });
    }
    const statusEl = document.getElementById("yv-status");
    let timer = null;
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      if (timer) { clearInterval(timer); timer = null; }
      const loc = LOCATIONS[parseInt(locSel ? locSel.value : String(DEFAULT_LOCATION), 10)] || LOCATIONS[DEFAULT_LOCATION];
      const year = (yearInput && yearInput.value.trim()) || String(new Date().getFullYear());
      if (!/^\d{3,4}$/.test(year)) {
        setStatus("Year must be 3–4 digits.", true);
        return;
      }
      const token = (tokenInput && tokenInput.value.trim()) || "";
      if (!token) {
        setStatus("Paste a GitHub token first (needs Actions write on jyotisham/jyotisha). It stays in this browser only.", true);
        return;
      }
      try {
        window.localStorage.setItem("jyotisha_gh_token", token);
      } catch (_) { /* private mode */ }
      const fests = form.querySelector('[data-yv="fests"]');
      const overwrite = form.querySelector('[data-yv="overwrite"]');
      const inputs = {
        city: CITIES[loc.slug] || loc.slug,
        system: loc.preset,
        start_year: parseInt(year, 10),
        end_year: parseInt(year, 10),
        no_fests: !(fests && fests.checked),
        overwrite: !!(overwrite && overwrite.checked),
      };
      const cityDir = CITIES[loc.slug] || loc.slug;
      const viewUrl = (y) => viewerLink("year-summary", { city: loc.slug, system: loc.system, year: String(y) });
      const rawTsvUrl = (y) => `${DATA_BASE}/${encodeURIComponent(cityDir)}/${loc.system}/gregorian/${String(Math.floor(y / 100)).padStart(2, "0")}00s/${String(Math.floor(y / 10)).padStart(3, "0")}0s/${String(y).padStart(4, "0")}.tsv`;
      setStatus(`Requesting generation of <strong>${escHtml(year)}</strong> — ${escHtml(locationLabel(loc))} …`, false);
      out.innerHTML = "";
      const t0 = Date.now();
      ghApi("/actions/workflows/generate_historical.yml/dispatches", token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ref: "master", inputs }),
      }).then(async () => {
        setStatus(`Workflow started — watching for the run (this takes a few minutes)…`, false);
        const poll = async () => {
          let runs;
          try {
            const data = await ghApi("/actions/workflows/generate_historical.yml/runs?event=workflow_dispatch&per_page=5", token);
            runs = (data.workflow_runs || []).filter((r) => Date.parse(r.created_at) >= t0 - 60000);
          } catch (err) {
            setStatus(`Started, but status polling failed: ${escHtml(err.message)}. Track it under <a href="https://github.com/jyotisham/jyotisha/actions/workflows/generate_historical.yml">Actions</a>.`, true);
            clearInterval(timer);
            timer = null;
            return;
          }
          if (!runs.length) return; // not listed yet
          const run = runs[0];
          if (run.status !== "completed") {
            setStatus(`Run <a href="${escHtml(run.html_url)}">${escHtml(String(run.id))}</a> ${escHtml(run.status)}… (${Math.round((Date.now() - t0) / 1000)}s)`, false);
            return;
          }
          clearInterval(timer);
          timer = null;
          if (run.conclusion === "success") {
            setStatus(`Done — <a href="${escHtml(run.html_url)}">run ${escHtml(String(run.id))}</a> succeeded.`, false);
            out.innerHTML = `<div class="cl-summary-bar"><span>Fresh table: <a href="${escHtml(viewUrl(year))}">${escHtml(year)} year summary</a> · <a href="${escHtml(rawTsvUrl(year))}">${escHtml(year)}.tsv</a> (raw)</span></div>`;
          } else {
            setStatus(`Run <a href="${escHtml(run.html_url)}">${escHtml(String(run.id))}</a> finished: ${escHtml(run.conclusion || "unknown")}. Check the logs.`, true);
          }
        };
        timer = setInterval(poll, 15000);
        poll();
      }).catch((err) => {
        setStatus(`Dispatch failed: ${escHtml(err.message)} — check the token scope (Actions: write) and workflow name.`, true);
      });
    });
  }

  if (document.getElementById("yv-generate-app")) {
    runGenerate().catch((err) => setStatus(escHtml(err.message), true));
  } else if (document.getElementById("yv-festivals-app")) {
    runFestivals().catch((err) => setStatus(escHtml(err.message), true));
  } else if (document.getElementById("yv-summary-app")) {
    runSummary().catch((err) => setStatus(escHtml(err.message), true));
  } else if (document.getElementById("yv-details-app")) {
    runDetails().catch((err) => setStatus(escHtml(err.message), true));
  }

})(this);
