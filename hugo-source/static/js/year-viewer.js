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
      return escHtml(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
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

  // Export pure functions for Node unit tests
  if (typeof module !== "undefined" && module.exports) {
    module.exports = { DATA_BASE, CITIES, tsvUrl, detailsUrl, splitTsvLine, parseSummaryTsv, parseDetailsToml, renderMdSubset, viewerLink };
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

  // Hugo URL slug -> display label.
  const CITY_LABELS = {
    "Ujjain": "Ujjain",
    "Hampi": "Hampi",
    "Pune": "Pune",
    "Mysore": "Mysore",
    "sahakAra-nagar-bengaLUru": "Bengaluru",
    "Chennai": "Chennai",
    "Dallas": "Dallas",
    "Delhi": "Delhi",
  };

  const SYSTEMS = [
    ["MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180", "Amānta"],
    ["MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_PURNIMANTA__CHITRA_AT_180", "Pūrṇimānta"],
    ["MULTI_FULL_MOON_SIDEREAL_MONTH_ADHIKA__CHITRA_AT_180", "Full-moon"],
    ["SOLSTICE_POST_DARK_10_ADHIKA__CHITRA_AT_180", "Kauṇḍinyāyana"],
  ];

  const DEFAULT_CITY = "sahakAra-nagar-bengaLUru";
  const DEFAULT_SYSTEM = "MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180";

  function todayIso() {
    const t = new Date();
    return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
  }

  function setupViewerForm(formId, page, extraField, extraDefault) {
    const form = document.getElementById(formId);
    if (!form) return;
    const q = getParams();
    const citySel = form.querySelector('[data-yv="city"]');
    const sysSel = form.querySelector('[data-yv="system"]');
    if (citySel) {
      citySel.innerHTML = Object.keys(CITIES).map((slug) =>
        `<option value="${escHtml(slug)}">${escHtml(CITY_LABELS[slug] || slug)}</option>`).join("");
      if (q.get("city")) citySel.value = q.get("city");
    }
    if (sysSel) {
      sysSel.innerHTML = SYSTEMS.map(([full, short]) =>
        `<option value="${escHtml(full)}">${escHtml(short)}</option>`).join("");
      if (q.get("system")) sysSel.value = q.get("system");
    }
    const extra = extraField && form.querySelector(`[data-yv="${extraField}"]`);
    if (extra) extra.value = q.get(extraField) || extraDefault || "";
    if (citySel && !citySel.value) citySel.value = q.get("city") || DEFAULT_CITY;
    if (sysSel && !sysSel.value) sysSel.value = q.get("system") || DEFAULT_SYSTEM;
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const params = {
        city: citySel ? citySel.value : "",
        system: sysSel ? sysSel.value : "",
      };
      if (extraField && extra) params[extraField] = extra.value.trim();
      window.location.assign(viewerLink(page, params));
    });
    // Preset buttons (static data-* params or dynamic data-yv-preset).
    const root = form.parentElement;
    if (root) {
      root.querySelectorAll("[data-city][data-system]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const params = { city: btn.dataset.city, system: btn.dataset.system };
          if (btn.dataset.year) params.year = btn.dataset.year;
          if (btn.dataset.date) params.date = btn.dataset.date;
          window.location.assign(viewerLink(page, params));
        });
      });
      root.querySelectorAll("[data-yv-preset]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const t = new Date();
          const iso = `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
          const beng = { city: "sahakAra-nagar-bengaLUru", system: SYSTEMS[0][0] };
          if (page === "day-details" && btn.dataset.yvPreset === "today") {
            window.location.assign(viewerLink(page, { ...beng, date: iso }));
          } else if (page === "year-summary" && btn.dataset.yvPreset === "this-year") {
            window.location.assign(viewerLink(page, { ...beng, year: String(t.getFullYear()) }));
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
    const city = q.get("city") || DEFAULT_CITY;
    const system = q.get("system") || DEFAULT_SYSTEM;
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
    const city = q.get("city") || DEFAULT_CITY;
    const system = q.get("system") || DEFAULT_SYSTEM;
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

  if (document.getElementById("yv-summary-app")) {
    runSummary().catch((err) => setStatus(escHtml(err.message), true));
  } else if (document.getElementById("yv-details-app")) {
    runDetails().catch((err) => setStatus(escHtml(err.message), true));
  }

})(this);
