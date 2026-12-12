/* Client-side historical & current Jyotisha calendar lookup engine.
 *
 * Fetches pre-generated annual `<YYYY>.tsv` tables cross-origin from the
 * generated-output branch, mathematically prunes candidate years when
 * saṃvatsara / era year / civil date / Hijri year is supplied, and renders
 * either saṃvatsara year-span summaries or matched day details. Day and span
 * links open the day-details / year-summary viewer pages.
 *
 * Pure helpers are exported via `module.exports` when loaded in Node for testing.
 */
(function (root) {
  "use strict";

  const SYS_AMAANTA = "MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_AMAANTA__CHITRA_AT_180";
  const SYS_PURNIMANTA = "MULTI_NEW_MOON_SIDEREAL_MONTH_ADHIKA_PURNIMANTA__CHITRA_AT_180";
  const SYS_FULL_MOON = "MULTI_FULL_MOON_SIDEREAL_MONTH_ADHIKA__CHITRA_AT_180";
  const SYS_KAUNDINYAYANA = "SOLSTICE_POST_DARK_10_ADHIKA__CHITRA_AT_180";

  // 1-indexed canonical jyotisha Devanagari names paired with IAST/common labels.
  const SAMVATSARAS = [
    ["प्रभवः", "Prabhava"], ["विभवः", "Vibhava"], ["शुक्लः", "Śukla"], ["प्रमोदः", "Pramoda / Pramodūta"],
    ["प्रजापतिः", "Prajāpati"], ["अङ्गिराः", "Aṅgirāḥ"], ["श्रीमुखः", "Śrīmukha"], ["भावः", "Bhāva"],
    ["युवा", "Yuvā"], ["धाता", "Dhātā"], ["ईश्वरः", "Īśvara"], ["बहुधान्यः", "Bahudhānya"],
    ["प्रमाथी", "Pramāthī"], ["विक्रमः", "Vikrama"], ["वृषः", "Vṛṣa"], ["चित्रभानुः", "Citrabhānu"],
    ["सुभानुः", "Subhānu / Svabhānu"], ["तारणः", "Tāraṇa"], ["पार्थिवः", "Pārthiva"], ["व्ययः", "Vyaya"],
    ["सर्वजित्", "Sarvajit"], ["सर्वधारी", "Sarvadhārī"], ["विरोधी", "Virodhī"], ["विकृतिः", "Vikṛti"],
    ["खरः", "Khara"], ["नन्दनः", "Nandana"], ["विजयः", "Vijaya"], ["जयः", "Jaya"],
    ["मन्मथः", "Manmatha"], ["दुर्मुखः", "Durmukha"], ["हेमलम्बः", "Hemalamba / Hevilambi"], ["विलम्बः", "Vilamba / Vilambi"],
    ["विकारी", "Vikārī"], ["शार्वरी", "Śārvarī"], ["प्लवः", "Plava"], ["शुभकृत्", "Śubhakṛt"],
    ["शोभनः", "Śobhana / Śobhakṛt"], ["क्रोधी", "Krodhī"], ["विश्वावसुः", "Viśvāvasu"], ["पराभवः", "Parābhava"],
    ["प्लवङ्गः", "Plavaṅga"], ["कीलकः", "Kīlaka"], ["सौम्यः", "Saumya"], ["साधारणः", "Sādhāraṇa"],
    ["विरोधिकृत्", "Virodhikṛt"], ["परितापी", "Paritāpī"], ["प्रमादी", "Pramādī"], ["आनन्दः", "Ānanda"],
    ["राक्षसः", "Rākṣasa"], ["नलः", "Nala / Anala"], ["पिङ्गलः", "Piṅgala"], ["कालयुक्तिः", "Kālayukti"],
    ["सिद्धार्थी", "Siddhārthī"], ["रौद्रः", "Raudra / Raudrī"], ["दुर्मतिः", "Durmati"], ["दुन्दुभिः", "Dundubhi"],
    ["रुधिरोद्गारी", "Rudhirodgārī"], ["रक्ताक्षः", "Raktākṣa / Raktākṣī"], ["क्रोधनः", "Krodhana"], ["क्षयः", "Kṣaya"],
  ];

  const SAMVATSARA_SYSTEMS = [
    ["southern", "Southern lunisolar — tables' values (no kṣaya, 1987 = Prabhava)"],
    ["northern", "Northern Bārhaspatya — Jupiter-based (with kṣaya, ≈ +14 in 2020s)"],
  ];

  function samvatsaraIndex(dev) {
    return SAMVATSARAS.findIndex(([d]) => d === dev) + 1; // 1..60, 0 if unknown
  }

  // Exact Bārhaspatya (Jupiter-cycle) rules (Sewell & Dikshit, Art. 59).
  // Mirrors jyotisha.panchaanga.temporal.barhaspatya (same constants).
  const BARHASPATYA_RULES = {
    surya: { base: "kali", mult: 211, add: -108, div: 18000 },
    surya_bija: { base: "kali", mult: 117, add: -60, div: 10000 },
    arya: { base: "kali", mult: 22, add: -11, div: 1875 },
    brihatsamhita: { base: "saka", mult: 44, add: 8589, div: 3750 },
  };
  const BARHASPATYA_SIDDHANTAS = ["surya", "surya_bija", "arya", "brihatsamhita"];
  const BARHASPATYA_COLUMNS = [
    "barhaspatya_samvatsara",
    "barhaspatya_samvatsara_surya",
    "barhaspatya_samvatsara_surya_bija",
    "barhaspatya_samvatsara_arya",
    "barhaspatya_samvatsara_brihatsamhita",
  ];
  const BARHASPATYA_KSHAYA_COLUMN = "barhaspatya_kshaya_expunged";
  const BIJA_CUTOFF_SAKA = 1423;

  function resolveBarhaspatyaSiddhanta(siddhanta, expiredSaka) {
    if (!siddhanta || siddhanta === "auto") {
      return expiredSaka >= BIJA_CUTOFF_SAKA ? "surya_bija" : "surya";
    }
    if (!BARHASPATYA_RULES[siddhanta]) throw new Error(`Unknown siddhanta "${siddhanta}".`);
    return siddhanta;
  }

  function barhaspatyaQuotient(expiredSaka, rule) {
    const yearNo = rule.base === "kali" ? expiredSaka + 3179 : expiredSaka;
    const raw = yearNo * rule.mult + rule.add;
    const q = Math.floor(raw / rule.div);
    return [q, raw - q * rule.div, yearNo];
  }

  function barhaspatyaIndex(expiredSaka, siddhanta) {
    const sys = resolveBarhaspatyaSiddhanta(siddhanta, expiredSaka);
    const rule = BARHASPATYA_RULES[sys];
    const [q, , yearNo] = barhaspatyaQuotient(expiredSaka, rule);
    const total = q + yearNo + (rule.base === "kali" ? 27 : 1);
    const idx = ((total % 60) + 60) % 60;
    return idx === 0 ? 60 : idx;
  }

  function barhaspatyaKshaya(expiredSaka, siddhanta) {
    const idx = barhaspatyaIndex(expiredSaka, siddhanta);
    const nextIdx = barhaspatyaIndex(expiredSaka + 1, siddhanta);
    if (((nextIdx - idx) % 60 + 60) % 60 === 2) {
      return (idx % 60) + 1;
    }
    return 0;
  }

  // Gregorian file years whose rows can carry a northern saṃvatsara label.
  // A row in Gregorian year Y belongs to solar year S in {Y - 79, Y - 78}.
  function northernCandidateGregorianYears(northernDev, startYear, endYear, includeKshaya) {
    const nIdx = samvatsaraIndex(northernDev);
    if (nIdx <= 0) return [];
    const out = new Set();
    for (let y = startYear; y <= endYear; y++) {
      for (const s of [y - 79, y - 78]) {
        const siddhantas = ["auto", ...BARHASPATYA_SIDDHANTAS];
        let hit = false;
        for (const sid of siddhantas) {
          if (barhaspatyaIndex(s, sid) === nIdx) { hit = true; break; }
          if (includeKshaya && barhaspatyaKshaya(s, sid) === nIdx) { hit = true; break; }
        }
        if (hit) { out.add(y); break; }
      }
    }
    return [...out].sort((a, b) => a - b);
  }

  // Diacritic- and spelling-insensitive substring matching so typing
  // "shukla"/"plava"/"krishna" matches "Śukla"/"Plava"/"Kṛṣṇa" labels.
  // Mirrors jyotisha.panchaanga.writer.generation_project.lookup.normalize_key.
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

  const MASAS = [
    ["चैत्रः", "Caitra (1)"], ["वैशाखः", "Vaiśākha (2)"], ["ज्यैष्ठः", "Jyeṣṭha (3)"],
    ["आषाढः", "Āṣāḍha (4)"], ["श्रावणः", "Śrāvaṇa (5)"], ["भाद्रपदः", "Bhādrapada (6)"],
    ["आश्वयुजः", "Āśvayuja / Āśvina (7)"], ["कार्त्तिकः", "Kārttika (8)"], ["मार्गशीर्षः", "Mārgaśīrṣa (9)"],
    ["पौषः", "Pauṣa (10)"], ["माघः", "Māgha (11)"], ["फाल्गुनः", "Phālguna (12)"],
  ];

  const TITHIS = [
    ["शुक्ल-प्रथमा", "Śukla 1 (Pratipadā)"], ["शुक्ल-द्वितीया", "Śukla 2 (Dvitīyā)"],
    ["शुक्ल-तृतीया", "Śukla 3 (Tṛtīyā)"], ["शुक्ल-चतुर्थी", "Śukla 4 (Caturthī)"],
    ["शुक्ल-पञ्चमी", "Śukla 5 (Pañcamī)"], ["शुक्ल-षष्ठी", "Śukla 6 (Ṣaṣṭhī)"],
    ["शुक्ल-सप्तमी", "Śukla 7 (Saptamī)"], ["शुक्ल-अष्टमी", "Śukla 8 (Aṣṭamī)"],
    ["शुक्ल-नवमी", "Śukla 9 (Navamī)"], ["शुक्ल-दशमी", "Śukla 10 (Daśamī)"],
    ["शुक्ल-एकादशी", "Śukla 11 (Ekādaśī)"], ["शुक्ल-द्वादशी", "Śukla 12 (Dvādaśī)"],
    ["शुक्ल-त्रयोदशी", "Śukla 13 (Trayodaśī)"], ["शुक्ल-चतुर्दशी", "Śukla 14 (Caturdaśī)"],
    ["पौर्णमासी", "Śukla 15 (Pūrṇimā / Paurṇamāsī)"],
    ["कृष्ण-प्रथमा", "Kṛṣṇa 1 (Pratipadā)"], ["कृष्ण-द्वितीया", "Kṛṣṇa 2 (Dvitīyā)"],
    ["कृष्ण-तृतीया", "Kṛṣṇa 3 (Tṛtīyā)"], ["कृष्ण-चतुर्थी", "Kṛṣṇa 4 (Caturthī)"],
    ["कृष्ण-पञ्चमी", "Kṛṣṇa 5 (Pañcamī)"], ["कृष्ण-षष्ठी", "Kṛṣṇa 6 (Ṣaṣṭhī)"],
    ["कृष्ण-सप्तमी", "Kṛṣṇa 7 (Saptamī)"], ["कृष्ण-अष्टमी", "Kṛṣṇa 8 (Aṣṭamī)"],
    ["कृष्ण-नवमी", "Kṛṣṇa 9 (Navamī)"], ["कृष्ण-दशमी", "Kṛṣṇa 10 (Daśamī)"],
    ["कृष्ण-एकादशी", "Kṛṣṇa 11 (Ekādaśī)"], ["कृष्ण-द्वादशी", "Kṛṣṇa 12 (Dvādaśī)"],
    ["कृष्ण-त्रयोदशी", "Kṛṣṇa 13 (Trayodaśī)"], ["कृष्ण-चतुर्दशी", "Kṛṣṇa 14 (Caturdaśī)"],
    ["अमावास्या", "Kṛṣṇa 30 (Amāvāsyā)"],
  ];

  const VAARAS = [
    ["भानुः", "Sunday (Bhānu / Ravi)"], ["सोमः", "Monday (Soma)"],
    ["मङ्गलः", "Tuesday (Maṅgala / Bhauma)"], ["बुधः", "Wednesday (Budha)"],
    ["गुरुः", "Thursday (Guru / Bṛhaspati)"], ["शुक्रः", "Friday (Śukra)"],
    ["शनिः", "Saturday (Śani)"],
  ];

  const NAKSHATRAS = [
    ["अश्विनी", "Aśvinī"], ["अपभरणी", "Apabharaṇī / Bharaṇī"], ["कृत्तिका", "Kṛttikā"],
    ["रोहिणी", "Rohiṇī"], ["मृगशीर्षम्", "Mṛgaśīrṣa"], ["आर्द्रा", "Ārdrā"],
    ["पुनर्वसुः", "Punarvasu"], ["पुष्यः", "Puṣya"], ["आश्रेषा", "Āśreṣā / Āśleṣā"],
    ["मघा", "Maghā"], ["पूर्वफल्गुनी", "Pūrvaphalgunī"], ["उत्तरफल्गुनी", "Uttaraphalgunī"],
    ["हस्तः", "Hasta"], ["चित्रा", "Citrā"], ["स्वाती", "Svātī"],
    ["विशाखा", "Viśākhā"], ["अनूराधा", "Anūrādhā"], ["ज्येष्ठा", "Jyeṣṭhā"],
    ["मूला", "Mūlā"], ["पूर्वाषाढा", "Pūrvāṣāḍhā"], ["उत्तराषाढा", "Uttarāṣāḍhā"],
    ["श्रवणः", "Śravaṇa"], ["श्रविष्ठा", "Śraviṣṭhā / Dhaniṣṭhā"], ["शतभिषक्", "Śatabhiṣak"],
    ["पूर्वप्रोष्ठपदा", "Pūrvaproṣṭhapadā / Pūrvabhādrapadā"],
    ["उत्तरप्रोष्ठपदा", "Uttaraproṣṭhapadā / Uttarabhādrapadā"],
    ["रेवती", "Revatī"],
  ];

  // Yearly TSVs are too big for the 1 GB-limited gh-pages site, so they load
  // cross-origin from the generated-output branch (raw.githubusercontent.com
  // serves Access-Control-Allow-Origin: *). `cityDir` is the real on-disk
  // directory name (URL-encoded when fetching); `citySlug` is the Hugo URL
  // slug used for on-site year-summary links.
  const DATA_BASE = "https://raw.githubusercontent.com/jyotisham/jyotisha/generated-output";

  // Pre-generated output series catalog (exact Hugo URL slugs and year bounds).
  const REGIONS = {
    "south-amaanta": {
      label: "South / Central India — Amānta (auto: Ujjain → Hampi → Pune → Mysore → Bengaluru, 200–2026)",
      segments: [
        { cityLabel: "Ujjain", citySlug: "Ujjain", cityDir: "Ujjain", system: SYS_AMAANTA, sysShort: "amānta", start: 200, end: 1299, missing: [] },
        { cityLabel: "Hampi", citySlug: "Hampi", cityDir: "Hampi", system: SYS_AMAANTA, sysShort: "amānta", start: 1300, end: 1624, missing: [] },
        { cityLabel: "Pune", citySlug: "Pune", cityDir: "Pune", system: SYS_AMAANTA, sysShort: "amānta", start: 1625, end: 1849, missing: [] },
        { cityLabel: "Mysore", citySlug: "Mysore", cityDir: "Mysore", system: SYS_AMAANTA, sysShort: "amānta", start: 1850, end: 1949, missing: [] },
        { cityLabel: "Bengaluru", citySlug: "sahakAra-nagar-bengaLUru", cityDir: "sahakAra nagar, bengaLUru", system: SYS_AMAANTA, sysShort: "amānta", start: 1950, end: 2026, missing: [] },
      ],
    },
    "north-purnimanta": {
      label: "North / Central India — Pūrṇimānta (auto: Ujjain → Delhi, 200–2049)",
      segments: [
        { cityLabel: "Ujjain", citySlug: "Ujjain", cityDir: "Ujjain", system: SYS_PURNIMANTA, sysShort: "pūrṇimānta", start: 200, end: 923, missing: [] },
        { cityLabel: "Delhi", citySlug: "Delhi", cityDir: "Delhi", system: SYS_PURNIMANTA, sysShort: "pūrṇimānta", start: 924, end: 2049, missing: [] },
      ],
    },
    "both": {
      label: "Both Amānta (South/Central) & Pūrṇimānta (North/Central), 200–2049",
      segments: [
        { cityLabel: "Ujjain", citySlug: "Ujjain", cityDir: "Ujjain", system: SYS_AMAANTA, sysShort: "amānta", start: 200, end: 1299, missing: [] },
        { cityLabel: "Hampi", citySlug: "Hampi", cityDir: "Hampi", system: SYS_AMAANTA, sysShort: "amānta", start: 1300, end: 1624, missing: [] },
        { cityLabel: "Pune", citySlug: "Pune", cityDir: "Pune", system: SYS_AMAANTA, sysShort: "amānta", start: 1625, end: 1849, missing: [] },
        { cityLabel: "Mysore", citySlug: "Mysore", cityDir: "Mysore", system: SYS_AMAANTA, sysShort: "amānta", start: 1850, end: 1949, missing: [] },
        { cityLabel: "Bengaluru", citySlug: "sahakAra-nagar-bengaLUru", cityDir: "sahakAra nagar, bengaLUru", system: SYS_AMAANTA, sysShort: "amānta", start: 1950, end: 2026, missing: [] },
        { cityLabel: "Ujjain", citySlug: "Ujjain", cityDir: "Ujjain", system: SYS_PURNIMANTA, sysShort: "pūrṇimānta", start: 200, end: 923, missing: [] },
        { cityLabel: "Delhi", citySlug: "Delhi", cityDir: "Delhi", system: SYS_PURNIMANTA, sysShort: "pūrṇimānta", start: 924, end: 2049, missing: [] },
      ],
    },
    "north-fullmoon": {
      label: "North India — Full-Moon Adhika (Delhi, 850–2099)",
      segments: [
        { cityLabel: "Delhi", citySlug: "Delhi", cityDir: "Delhi", system: SYS_FULL_MOON, sysShort: "full-moon", start: 850, end: 2099, missing: [] },
      ],
    },
    "ujjain-amaanta": {
      label: "Ujjain — Amānta (200–1299)",
      segments: [{ cityLabel: "Ujjain", citySlug: "Ujjain", cityDir: "Ujjain", system: SYS_AMAANTA, sysShort: "amānta", start: 200, end: 1299, missing: [] }],
    },
    "ujjain-purnimanta": {
      label: "Ujjain — Pūrṇimānta (200–923)",
      segments: [{ cityLabel: "Ujjain", citySlug: "Ujjain", cityDir: "Ujjain", system: SYS_PURNIMANTA, sysShort: "pūrṇimānta", start: 200, end: 923, missing: [] }],
    },
    "hampi": {
      label: "Hampi — Amānta (1300–1624)",
      segments: [{ cityLabel: "Hampi", citySlug: "Hampi", cityDir: "Hampi", system: SYS_AMAANTA, sysShort: "amānta", start: 1300, end: 1624, missing: [] }],
    },
    "pune": {
      label: "Pune — Amānta (1625–1849)",
      segments: [{ cityLabel: "Pune", citySlug: "Pune", cityDir: "Pune", system: SYS_AMAANTA, sysShort: "amānta", start: 1625, end: 1849, missing: [] }],
    },
    "mysore": {
      label: "Mysore — Amānta + Tipu Maulūdī (1730–1949)",
      segments: [{ cityLabel: "Mysore", citySlug: "Mysore", cityDir: "Mysore", system: SYS_AMAANTA, sysShort: "amānta", start: 1730, end: 1949, missing: [] }],
    },
    "bengaluru": {
      label: "Bengaluru — Amānta (1950–2026)",
      segments: [{ cityLabel: "Bengaluru", citySlug: "sahakAra-nagar-bengaLUru", cityDir: "sahakAra nagar, bengaLUru", system: SYS_AMAANTA, sysShort: "amānta", start: 1950, end: 2026, missing: [] }],
    },
    "bengaluru-kaund": {
      label: "Bengaluru — Kauṇḍinyāyana / Ārtava-cāndra (2010–2026)",
      segments: [{ cityLabel: "Bengaluru", citySlug: "sahakAra-nagar-bengaLUru", cityDir: "sahakAra nagar, bengaLUru", system: SYS_KAUNDINYAYANA, sysShort: "kauṇḍinyāyana", start: 2010, end: 2026, missing: [] }],
    },
    "chennai": {
      label: "Chennai — Amānta (2023–2026)",
      segments: [{ cityLabel: "Chennai", citySlug: "Chennai", cityDir: "Chennai", system: SYS_AMAANTA, sysShort: "amānta", start: 2023, end: 2026, missing: [] }],
    },
    "dallas": {
      label: "Dallas — Amānta (2026)",
      segments: [{ cityLabel: "Dallas", citySlug: "Dallas", cityDir: "Dallas", system: SYS_AMAANTA, sysShort: "amānta", start: 2026, end: 2026, missing: [] }],
    },
    "delhi-amaanta": {
      label: "Delhi — Amānta (850–1250)",
      segments: [{ cityLabel: "Delhi", citySlug: "Delhi", cityDir: "Delhi", system: SYS_AMAANTA, sysShort: "amānta", start: 850, end: 1250, missing: [1149] }],
    },
  };

  function pad4(n) {
    return String(n).padStart(4, "0");
  }

  function pad2(n) {
    return String(n).padStart(2, "0");
  }

  function viewerLink(page, params) {
    const q = Object.entries(params)
      .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`)
      .join("&");
    return `../${page}/?${q}`;
  }

  function buildYearUrls(segment, year, outputBase) {
    // Year tables load cross-origin from the generated-output branch (see
    // DATA_BASE); only the on-site year-summary links stay relative.
    const base = outputBase || DATA_BASE;
    const cityDir = encodeURIComponent(segment.cityDir || segment.citySlug);
    const c = pad2(Math.floor(year / 100)) + "00s";
    const d = String(Math.floor(year / 10)).padStart(3, "0") + "0s";
    const y = pad4(year);
    const dir = `${base}/${cityDir}/${segment.system}/gregorian/${c}/${d}`;
    // The year-summary viewer is a site page (not branch data): its links stay
    // site-relative. Only the TSV fetch honors a caller-provided outputBase.
    const summaryDir = `../year-summary/?city=${encodeURIComponent(segment.citySlug)}&system=${encodeURIComponent(segment.system)}&year=${y}`;
    return {
      tsvUrl: `${dir}/${y}.tsv`,
      summaryUrl: summaryDir,
    };
  }

  /**
   * Parse year range specs: "1600s", "1660s", "1600-1699", "1600..1699", "1667", or "" -> [start, end] | null.
   */
  function parseYearRange(spec) {
    if (!spec || !spec.trim()) return null;
    const s = spec.trim().toLowerCase();
    let m = s.match(/^(\d{3,4})s$/);
    if (m) {
      const base = parseInt(m[1], 10);
      if (base % 100 === 0) return [base, base + 99];
      if (base % 10 === 0) return [base, base + 9];
      return [base, base];
    }
    m = s.match(/^(\d{3,4})\s*(?:-|\.\.|:)\s*(\d{3,4})$/);
    if (m) {
      const a = parseInt(m[1], 10);
      const b = parseInt(m[2], 10);
      return a <= b ? [a, b] : [b, a];
    }
    m = s.match(/^(\d{3,4})$/);
    if (m) {
      const y = parseInt(m[1], 10);
      return [y, y];
    }
    throw new Error(`Cannot parse year range "${spec}". Use e.g. 1600s, 1660s, 1600-1699, or 1667.`);
  }

  /**
   * Parse civil date "YYYY-MM-DD", "D-M-YYYY", "D/M/YYYY" (or M-D-YYYY when mdy=true).
   */
  function parseCivilDate(dateStr, mdy) {
    const s = (dateStr || "").trim();
    if (!s) return null;
    let m = s.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/);
    if (m) {
      const y = parseInt(m[1], 10), mo = parseInt(m[2], 10), d = parseInt(m[3], 10);
      if (mo < 1 || mo > 12 || d < 1 || d > 31) throw new Error(`Invalid date "${dateStr}".`);
      return { year: y, month: mo, day: d, iso: `${pad4(y)}-${pad2(mo)}-${pad2(d)}` };
    }
    m = s.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{3,4})$/);
    if (m) {
      const a = parseInt(m[1], 10), b = parseInt(m[2], 10), y = parseInt(m[3], 10);
      const mo = mdy ? a : b;
      const d = mdy ? b : a;
      if (mo < 1 || mo > 12 || d < 1 || d > 31) throw new Error(`Invalid date "${dateStr}".`);
      return { year: y, month: mo, day: d, iso: `${pad4(y)}-${pad2(mo)}-${pad2(d)}` };
    }
    throw new Error(`Cannot parse date "${dateStr}". Expected YYYY-MM-DD or D-M-YYYY.`);
  }

  /**
   * Fast, zero-dependency parser for jyotisha summary TSV (header + tab-separated rows).
   * Handles RFC-4180-style double-quoted fields; bare integers become numbers.
   */
  function parseSummaryTsv(text) {
    const rows = [];
    const lines = text.split(/\r?\n/);
    // Drop trailing empty lines but keep the header.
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

  // Back-compat alias (historic name from the TOML era).
  const parseSummaryToml = parseSummaryTsv;

  /**
   * Compute mathematically narrowed candidate Gregorian years for a criteria object.
   * Returns a Set<number> when pruning applies, or null when all years in range must be scanned.
   */
  function computePrunedYearSet(criteria, rangeStart, rangeEnd) {
    let candidates = null;

    function intersect(yearList) {
      const s = new Set(yearList);
      if (candidates === null) {
        candidates = s;
      } else {
        candidates = new Set([...candidates].filter((y) => s.has(y)));
      }
    }

    // 1. Exact civil date (Gregorian / Julian)
    if (criteria.date && criteria.dateCal !== "islamic") {
      const parsed = parseCivilDate(criteria.date, criteria.dateCal === "mdy");
      const cal = criteria.dateCal;
      if (cal === "gregorian") {
        intersect([parsed.year]);
      } else {
        intersect([parsed.year - 1, parsed.year, parsed.year + 1]);
      }
    }

    // 2. Islamic (Hijri) year prefix e.g. "1078" or "1078-03"
    if (criteria.date && criteria.dateCal === "islamic") {
      const hm = criteria.date.trim().match(/^(\d{3,4})/);
      if (hm) {
        const hYear = parseInt(hm[1], 10);
        const approxGreg = Math.round(hYear * (354.367 / 365.2425) + 622);
        intersect([approxGreg - 2, approxGreg - 1, approxGreg, approxGreg + 1, approxGreg + 2]);
      }
    }

    // 3. Era year (Śaka / Vikrama / Kali / Tipu Maulūdī)
    if (criteria.eraYear !== null && criteria.eraYear !== undefined && !Number.isNaN(criteria.eraYear)) {
      const n = criteria.eraYear;
      const offsets = { shaka: 78, vikrama: -57, kali: -3101, mauludi: 572 };
      const off = offsets[criteria.eraType];
      if (off !== undefined) {
        // Year N begins in Mar/Apr of (N + off) and runs into Mar/Apr of (N + off + 1).
        intersect([n + off, n + off + 1]);
      }
    }

    // 4. Saṃvatsara pruning.
    // Southern: Prabhavādi 60-year cycle, 1987 = index 1 = प्रभवः, no kṣaya.
    // Northern: exact Bārhaspatya table columns (incl. kṣaya years), using the
    // same siddhantic rules that generated the tables.
    if (criteria.samvatsara) {
      if (criteria.samvatsaraSystem === "northern") {
        intersect(northernCandidateGregorianYears(criteria.samvatsara, rangeStart - 1, rangeEnd + 1, true));
      } else {
        const idx = SAMVATSARAS.findIndex(([dev]) => dev === criteria.samvatsara) + 1;
        if (idx > 0) {
          const samYears = [];
          for (let y = rangeStart - 1; y <= rangeEnd + 1; y++) {
            const offset = (((y - 1987) % 60) + 60) % 60;
            if (offset + 1 === idx) {
              samYears.push(y, y + 1);
            }
          }
          intersect(samYears);
        }
      }
    }

    return candidates;
  }

  /**
   * Build the ordered list of `{ segment, year, tsvUrl, summaryUrl }` tasks to fetch.
   */
  function planFetchTasks(criteria, outputBase) {
    const region = REGIONS[criteria.region] || REGIONS["south-amaanta"];
    const segments = region.segments;
    const minAvail = Math.min(...segments.map((s) => s.start));
    const maxAvail = Math.max(...segments.map((s) => s.end));

    let range = parseYearRange(criteria.years);
    const hasSpecificNarrower = Boolean(
      criteria.date ||
      criteria.samvatsara ||
      (criteria.eraYear !== null && criteria.eraYear !== undefined && !Number.isNaN(criteria.eraYear))
    );

    if (!range) {
      range = [minAvail, maxAvail];
    }

    let [rangeStart, rangeEnd] = range;
    // Extend end by +1 when querying a saṃvatsara range so a year starting in the final year shows its full end date.
    const fetchEnd = criteria.samvatsara && !criteria.date ? Math.min(maxAvail, rangeEnd + 1) : rangeEnd;
    const pruned = computePrunedYearSet(criteria, rangeStart, rangeEnd);

    const tasks = [];
    for (const seg of segments) {
      const lo = Math.max(seg.start, pruned ? Math.min(...pruned) : rangeStart);
      const hi = Math.min(seg.end, pruned ? Math.max(...pruned) : fetchEnd);
      if (lo > hi) continue;
      const missingSet = new Set(seg.missing || []);
      for (let y = lo; y <= hi; y++) {
        if (missingSet.has(y)) continue;
        if (pruned && !pruned.has(y)) continue;
        if (!pruned && (y < rangeStart || y > fetchEnd)) continue;
        const urls = buildYearUrls(seg, y, outputBase);
        tasks.push({
          segment: seg,
          year: y,
          tsvUrl: urls.tsvUrl,
          summaryUrl: urls.summaryUrl,
        });
      }
    }
    return { tasks, rangeStart, rangeEnd, wasPruned: pruned !== null, hasSpecificNarrower };
  }

  /**
   * Check whether a single TSV summary row matches all active criteria.
   */
  function matchesRow(row, criteria) {
    if (criteria.samvatsara) {
      if (criteria.samvatsaraSystem === "northern") {
        // Exact match against the pre-generated Bārhaspatya columns; rows
        // whose year expunged the queried name match as kṣaya ("kshaya").
        let hit = false;
        for (const col of BARHASPATYA_COLUMNS) {
          if (row[col] && row[col] === criteria.samvatsara) { hit = true; break; }
        }
        if (!hit) {
          if (row[BARHASPATYA_KSHAYA_COLUMN] === criteria.samvatsara) return "kshaya";
          return null;
        }
      } else if (row.lunar_samvatsara !== criteria.samvatsara) {
        return null;
      }
    }
    if (criteria.masa) {
      const rm = row.lunar_month || "";
      if (!rm.startsWith(criteria.masa)) return null;
      const isAdhika = rm.includes("अधिक");
      if (criteria.adhika === "only" && !isAdhika) return null;
      if (criteria.adhika === "nija" && isAdhika) return null;
    } else if (criteria.adhika === "only") {
      if (!(row.lunar_month || "").includes("अधिक")) return null;
    } else if (criteria.adhika === "nija") {
      if ((row.lunar_month || "").includes("अधिक")) return null;
    }

    if (criteria.vaara && row.vaara !== criteria.vaara) {
      return null;
    }

    if (criteria.tithi) {
      if (criteria.sunriseTithiOnly) {
        const tithiIdx = TITHIS.findIndex(([dev]) => dev === criteria.tithi) + 1;
        const parts = (row.lunar || "").split("-");
        if (parts.length !== 2 || parseInt(parts[1], 10) !== tithiIdx) return null;
      } else {
        if (!(row.tithis || "").includes(criteria.tithi)) return null;
      }
    }

    if (criteria.nakshatra && !(row.lunar_nakshatras || "").includes(criteria.nakshatra)) {
      return null;
    }

    if (criteria.eraYear !== null && criteria.eraYear !== undefined && !Number.isNaN(criteria.eraYear)) {
      const fieldMap = {
        shaka: "lunar_year (shaka)",
        vikrama: "lunar_year (vikrama)",
        kali: "lunar_year (kali)",
        mauludi: "lunar_year (maudUdI)",
      };
      const field = fieldMap[criteria.eraType];
      if (field && row[field] !== criteria.eraYear) return null;
    }

    if (criteria.festival) {
      if (!(row.festivals || "").toLowerCase().includes(criteria.festival.toLowerCase())) {
        return null;
      }
    }

    let matchedAs = "";
    if (criteria.date) {
      if (criteria.dateCal === "islamic") {
        if (!(row.islamic || "").startsWith(criteria.date.trim())) return null;
        matchedAs = "islamic";
      } else {
        const parsed = parseCivilDate(criteria.date, criteria.dateCal === "mdy");
        const cal = criteria.dateCal === "auto" || criteria.dateCal === "mdy"
          ? (parsed.year <= 1800 ? "both" : "gregorian")
          : criteria.dateCal;
        const hitGreg = (cal === "gregorian" || cal === "both") && row.gregorian === parsed.iso;
        const hitJul = (cal === "julian" || cal === "both") && row.julian === parsed.iso;
        if (!hitGreg && !hitJul) return null;
        matchedAs = hitGreg && hitJul ? "gregorian+julian" : (hitGreg ? "gregorian" : "julian");
      }
    }

    return matchedAs || "match";
  }

  /**
   * Group matched rows of a saṃvatsara-only search into contiguous spans.
   * Returns `{ spans, kshayaSpans }`. Southern spans carry the table's
   * `lunar_samvatsara`; northern label spans carry the queried name plus the
   * table's southern name, all five Bārhaspatya label columns, and any
   * expunged names inside the span. Kṣaya spans (names expunged in that
   * solar year, labelling no row) are reported separately via `kshayaOf`.
   */
  function groupSamvatsaraSpans(matchedItems, rangeStart, rangeEnd, criteria) {
    const northern = Boolean(criteria && criteria.samvatsaraSystem === "northern" && criteria.samvatsara);
    const labelItems = northern ? matchedItems.filter((it) => it.matchedAs !== "kshaya") : matchedItems;
    const kshayaItems = northern ? matchedItems.filter((it) => it.matchedAs === "kshaya") : [];

    function groupRuns(items) {
      const bySys = new Map();
      for (const item of items) {
        const key = item.task.segment.system;
        if (!bySys.has(key)) bySys.set(key, []);
        bySys.get(key).push(item);
      }
      const out = [];
      for (const [sys, sysItems] of bySys.entries()) {
        sysItems.sort((a, b) => (a.row.gregorian < b.row.gregorian ? -1 : a.row.gregorian > b.row.gregorian ? 1 : 0));
        const runs = [];
        let cur = [];
        let prevYear = null;
        for (const it of sysItems) {
          const yr = parseInt(it.row.gregorian.slice(0, 4), 10);
          if (prevYear !== null && yr - prevYear > 2) {
            runs.push(cur);
            cur = [];
          }
          cur.push(it);
          prevYear = yr;
        }
        if (cur.length) runs.push(cur);
        for (const run of runs) {
          const first = run[0];
          const last = run[run.length - 1];
          const firstYr = parseInt(first.row.gregorian.slice(0, 4), 10);
          const lastYr = parseInt(last.row.gregorian.slice(0, 4), 10);
          if (rangeStart && lastYr < rangeStart) continue;
          if (rangeEnd && firstYr > rangeEnd) continue;
          out.push({ sys, run, first, last });
        }
      }
      return out;
    }

    function baseSpan(g) {
      const cities = [...new Set(g.run.map((x) => x.task.segment.cityLabel))];
      return {
        samvatsara: g.first.row.lunar_samvatsara,
        system: g.sys,
        sysShort: g.first.task.segment.sysShort,
        cities,
        gregorianStart: g.first.row.gregorian,
        gregorianEnd: g.last.row.gregorian,
        julianStart: g.first.row.julian || "",
        julianEnd: g.last.row.julian || "",
        shaka: g.first.row["lunar_year (shaka)"],
        vikrama: g.first.row["lunar_year (vikrama)"],
        kali: g.first.row["lunar_year (kali)"],
        days: g.run.length,
        summaryUrl: g.first.task.summaryUrl,
        endSummaryUrl: g.last.task.summaryUrl,
        northAutoStart: g.first.row.barhaspatya_samvatsara || "",
        northAutoEnd: g.last.row.barhaspatya_samvatsara || "",
      };
    }

    const spans = groupRuns(labelItems).map((g) => {
      const span = baseSpan(g);
      if (northern) {
        span.querySamvatsara = criteria.samvatsara;
        span.samvatsaraSystem = "northern";
        span.samvatsara = criteria.samvatsara;
        span.southern = g.first.row.lunar_samvatsara;
        span.barhaspatya = {};
        for (const col of BARHASPATYA_COLUMNS) span.barhaspatya[col] = g.first.row[col] || "";
        const ksh = [...new Set(g.run.map((x) => x.row[BARHASPATYA_KSHAYA_COLUMN]).filter(Boolean))];
        span.kshayaInSpan = ksh;
      }
      return span;
    });

    const kshayaSpans = groupRuns(kshayaItems).map((g) => {
      const span = baseSpan(g);
      span.querySamvatsara = criteria.samvatsara;
      span.samvatsaraSystem = "northern";
      span.samvatsara = criteria.samvatsara;
      span.kshayaOf = criteria.samvatsara;
      span.southern = g.first.row.lunar_samvatsara;
      return span;
    });

    return { spans, kshayaSpans };
  }

  function isSamvatsaraSummaryOnly(criteria) {
    return Boolean(
      criteria.samvatsara &&
      !criteria.masa &&
      criteria.adhika === "any" &&
      !criteria.tithi &&
      !criteria.vaara &&
      !criteria.nakshatra &&
      !criteria.date &&
      !criteria.festival &&
      (criteria.eraYear === null || criteria.eraYear === undefined || Number.isNaN(criteria.eraYear))
    );
  }

  // Export pure functions for Node unit tests
  if (typeof module !== "undefined" && module.exports) {
    module.exports = {
      SAMVATSARAS, SAMVATSARA_SYSTEMS, MASAS, TITHIS, VAARAS, NAKSHATRAS, REGIONS,
      DATA_BASE, BARHASPATYA_COLUMNS, BARHASPATYA_KSHAYA_COLUMN, BARHASPATYA_SIDDHANTAS,
      BIJA_CUTOFF_SAKA,
      samvatsaraIndex,
      resolveBarhaspatyaSiddhanta, barhaspatyaQuotient, barhaspatyaIndex, barhaspatyaKshaya,
      northernCandidateGregorianYears,
      normalizeForSearch,
      parseYearRange, parseCivilDate, parseSummaryTsv, parseSummaryToml,
      computePrunedYearSet, planFetchTasks, matchesRow,
      groupSamvatsaraSpans, isSamvatsaraSummaryOnly, buildYearUrls, viewerLink,
    };
  }

  // ---- Browser UI wiring ----
  if (typeof document === "undefined") return;

  const tableCache = new Map();
  let activeController = null;
  let lastMatchedItems = [];
  let lastCriteria = null;
  let lastRange = [null, null];

  function escHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatAngaHtml(text) {
    if (!text) return "";
    return escHtml(text)
      .replace(/\*\*तिथिः\*\*\s*—\s*/g, "")
      .replace(/\*\*नक्षत्रम्\*\*\s*—\s*/g, "");
  }

  // ---- Searchable dropdowns (type to filter, then choose) ----
  // Applied to every criterion dropdown with more than 3 options. The native
  // <select> stays the source of truth (criteria readers/writers are unchanged
  // in behavior); a combobox wrapper provides the type-to-filter UI.
  //
  // NOTE: all combobox behavior is wired via document-level delegation (see
  // the existing submit/click/change handlers below), because theme scripts
  // can drop directly-attached listeners during DOM post-processing.
  const SEARCHABLE_SELECT_IDS = new Set([
    "cl-region", "cl-samvatsara", "cl-masa", "cl-tithi", "cl-vaara",
    "cl-nakshatra", "cl-era-type", "cl-date-cal", "cl-century-quick",
  ]);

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

  function syncAllCombos() {
    for (const id of SEARCHABLE_SELECT_IDS) {
      syncComboFromSelect(id);
    }
  }

  function setSelectValue(selectId, value) {
    const sel = document.getElementById(selectId);
    if (!sel) return;
    sel.value = value == null ? "" : String(value);
    syncComboFromSelect(selectId);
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
      li.textContent = "No matches — clear the text to see all options.";
      parts.list.appendChild(li);
    } else {
      for (const opt of matches.slice(0, 200)) {
        const li = document.createElement("li");
        li.className = "cl-combo-item";
        li.setAttribute("role", "option");
        li.dataset.value = opt.value;
        li.dataset.for = selectId;
        li.textContent = opt.textContent;
        if (opt.value === sel.value) li.setAttribute("aria-selected", "true");
        parts.list.appendChild(li);
      }
      if (matches.length > 200) {
        const more = document.createElement("li");
        more.className = "cl-combo-empty";
        more.textContent = `… ${matches.length - 200} more — keep typing to narrow.`;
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

  function closeAllComboLists(exceptSelectId) {
    for (const id of SEARCHABLE_SELECT_IDS) {
      if (id !== exceptSelectId) closeComboList(id);
    }
  }

  // Best-match pick for Enter/blur: exact value → exact label → exact alias
  // in "(...)" → single remaining option → first valued option.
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
    const aliasExact = withValue.find((o) => {
      const m = o.textContent.match(/\(([^)]+)\)/);
      if (!m) return false;
      return m[1].split("/").some((tok) => normalizeForSearch(tok.trim()) === nq);
    });
    if (aliasExact) return aliasExact;
    return withValue[0];
  }

  function comboInputForSelect(selectId) {
    const parts = comboElements(selectId);
    return parts ? parts.input : null;
  }

  function enhanceSelectToSearchable(selectId) {
    const sel = document.getElementById(selectId);
    if (!sel || !SEARCHABLE_SELECT_IDS.has(selectId)) return;
    // A wrapper may already exist (e.g. theme post-processing re-serialized
    // the DOM, which preserves elements but drops listeners and selected
    // state); in that case just re-sync its display.
    if (comboElements(selectId)) {
      syncComboFromSelect(selectId);
      return;
    }
    if (sel.dataset.comboEnhanced === "1") {
      syncComboFromSelect(selectId);
      return;
    }
    sel.dataset.comboEnhanced = "1";
    sel.style.display = "none";
    sel.setAttribute("aria-hidden", "true");
    sel.tabIndex = -1;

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
    input.placeholder = "Type to filter…";

    const clear = document.createElement("button");
    clear.type = "button";
    clear.className = "cl-combo-clear";
    clear.dataset.for = selectId;
    clear.title = "Clear selection";
    clear.textContent = "×";

    const list = document.createElement("ul");
    list.className = "cl-combo-list";
    list.dataset.for = selectId;
    list.setAttribute("role", "listbox");
    list.hidden = true;

    wrap.appendChild(input);
    wrap.appendChild(clear);
    wrap.appendChild(list);
    sel.insertAdjacentElement("afterend", wrap);

    syncComboFromSelect(selectId);
  }

  function enhanceAllSearchableSelects() {
    for (const id of SEARCHABLE_SELECT_IDS) {
      enhanceSelectToSearchable(id);
    }
    syncAllCombos();
  }

  // Delegated combobox interactions (survive theme DOM post-processing).
  function setupComboDelegation() {
    if (document.__clComboDelegated === true) return;
    document.__clComboDelegated = true;

    document.addEventListener("focusin", (ev) => {
      const t = ev.target;
      if (t && t.classList && t.classList.contains("cl-combo-input") && t.dataset.for) {
        const sel = document.getElementById(t.dataset.for);
        closeAllComboLists(t.dataset.for);
        renderComboList(t.dataset.for, t.value === (sel ? selectDisplayLabel(sel) : "") ? "" : t.value);
      }
    });

    document.addEventListener("input", (ev) => {
      const t = ev.target;
      if (t && t.classList && t.classList.contains("cl-combo-input") && t.dataset.for) {
        renderComboList(t.dataset.for, t.value);
      }
    });

    document.addEventListener("keydown", (ev) => {
      const t = ev.target;
      if (!t || !t.classList || !t.classList.contains("cl-combo-input") || !t.dataset.for) return;
      const parts = comboElements(t.dataset.for);
      if (!parts || parts.list.hidden) return;
      const items = [...parts.list.querySelectorAll(".cl-combo-item")];
      const idx = items.findIndex((el) => el.classList.contains("active"));
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        const next = idx + 1 < items.length ? idx + 1 : 0;
        items.forEach((el) => el.classList.remove("active"));
        if (items[next]) {
          items[next].classList.add("active");
          items[next].scrollIntoView({ block: "nearest" });
        }
      } else if (ev.key === "ArrowUp") {
        ev.preventDefault();
        const prev = idx - 1 >= 0 ? idx - 1 : items.length - 1;
        items.forEach((el) => el.classList.remove("active"));
        if (items[prev]) {
          items[prev].classList.add("active");
          items[prev].scrollIntoView({ block: "nearest" });
        }
      } else if (ev.key === "Enter") {
        const sel = document.getElementById(t.dataset.for);
        const best = sel ? pickBestMatch(sel, t.value) : null;
        const bestEl = best ? parts.list.querySelector(`.cl-combo-item[data-value="${CSS.escape(best.value)}"]`) : null;
        const active = parts.list.querySelector(".cl-combo-item.active") || bestEl || items[0];
        if (active) {
          ev.preventDefault();
          setSelectValue(t.dataset.for, active.dataset.value);
          closeComboList(t.dataset.for);
          if (sel) sel.dispatchEvent(new Event("change", { bubbles: true }));
        }
      } else if (ev.key === "Escape") {
        closeComboList(t.dataset.for);
        syncComboFromSelect(t.dataset.for);
      }
    });

    // mousedown (before focusout) so option choice wins over blur-reconcile.
    document.addEventListener("mousedown", (ev) => {
      const item = ev.target && ev.target.closest ? ev.target.closest(".cl-combo-item") : null;
      if (item && item.dataset.for) {
        ev.preventDefault();
        const sel = document.getElementById(item.dataset.for);
        setSelectValue(item.dataset.for, item.dataset.value);
        closeComboList(item.dataset.for);
        if (sel) sel.dispatchEvent(new Event("change", { bubbles: true }));
      }
    });

    document.addEventListener("click", (ev) => {
      const t = ev.target;
      const clearBtn = t && t.closest ? t.closest(".cl-combo-clear") : null;
      if (clearBtn && clearBtn.dataset.for) {
        const sel = document.getElementById(clearBtn.dataset.for);
        const input = comboInputForSelect(clearBtn.dataset.for);
        setSelectValue(clearBtn.dataset.for, "");
        if (input) {
          input.value = "";
          input.focus();
          renderComboList(clearBtn.dataset.for, "");
        }
        if (sel) sel.dispatchEvent(new Event("change", { bubbles: true }));
        return;
      }
      // Close lists whose wrap does not contain the click.
      for (const id of SEARCHABLE_SELECT_IDS) {
        const parts = comboElements(id);
        if (parts && !parts.list.hidden && !(t && parts.wrap.contains(t))) {
          closeComboList(id);
        }
      }
    });

    document.addEventListener("focusout", (ev) => {
      const t = ev.target;
      if (!t || !t.classList || !t.classList.contains("cl-combo-input") || !t.dataset.for) return;
      const selectId = t.dataset.for;
      // If focus moves into the same wrap (option list), let mousedown handle it.
      if (ev.relatedTarget && ev.relatedTarget.closest &&
          ev.relatedTarget.closest(`.cl-combo[data-for="${selectId}"]`)) {
        return;
      }
      setTimeout(() => {
        const sel = document.getElementById(selectId);
        const parts = comboElements(selectId);
        if (!sel || !parts || document.activeElement === parts.input) return;
        const q = parts.input.value.trim();
        if (!q) {
          setSelectValue(selectId, "");
          closeComboList(selectId);
          return;
        }
        const best = pickBestMatch(sel, q);
        if (best) {
          setSelectValue(selectId, best.value);
        } else {
          syncComboFromSelect(selectId);
        }
        closeComboList(selectId);
      }, 150);
    });
  }

  function fillSelect(id, options, placeholder) {
    const el = document.getElementById(id);
    if (!el || el.dataset.populated === "1") return;
    const frag = document.createDocumentFragment();
    if (placeholder !== null) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = placeholder;
      frag.appendChild(opt);
    }
    for (const [val, label] of options) {
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = label;
      frag.appendChild(opt);
    }
    el.innerHTML = "";
    el.appendChild(frag);
    el.dataset.populated = "1";
    syncComboFromSelect(id);
  }

  function populateDropdowns() {
    fillSelect(
      "cl-region",
      Object.entries(REGIONS).map(([k, v]) => [k, v.label]),
      null
    );
    fillSelect(
      "cl-samvatsara",
      SAMVATSARAS.map(([dev, en], i) => [dev, `${i + 1}. ${dev} (${en})`]),
      "— Any saṃvatsara —"
    );
    fillSelect(
      "cl-masa",
      MASAS.map(([dev, en]) => [dev, `${dev} — ${en}`]),
      "— Any lunar month —"
    );
    fillSelect(
      "cl-tithi",
      TITHIS.map(([dev, en]) => [dev, `${dev} — ${en}`]),
      "— Any tithi —"
    );
    fillSelect(
      "cl-vaara",
      VAARAS.map(([dev, en]) => [dev, `${dev} — ${en}`]),
      "— Any weekday —"
    );
    fillSelect(
      "cl-nakshatra",
      NAKSHATRAS.map(([dev, en], i) => [dev, `${i + 1}. ${dev} (${en})`]),
      "— Any nakṣatra —"
    );
    enhanceAllSearchableSelects();
  }

  function readCriteriaFromForm() {
    const val = (id) => {
      const el = document.getElementById(id);
      return el ? el.value.trim() : "";
    };
    const checked = (id) => {
      const el = document.getElementById(id);
      return Boolean(el && el.checked);
    };
    const eraYearRaw = val("cl-era-year");
    return {
      region: val("cl-region") || "south-amaanta",
      years: val("cl-years"),
      samvatsara: val("cl-samvatsara"),
      samvatsaraSystem: val("cl-samvatsara-system") || "southern",
      masa: val("cl-masa"),
      adhika: val("cl-adhika") || "any",
      tithi: val("cl-tithi"),
      sunriseTithiOnly: checked("cl-sunrise-tithi"),
      vaara: val("cl-vaara"),
      nakshatra: val("cl-nakshatra"),
      eraType: val("cl-era-type") || "shaka",
      eraYear: eraYearRaw ? parseInt(eraYearRaw, 10) : null,
      date: val("cl-date"),
      dateCal: val("cl-date-cal") || "auto",
      festival: val("cl-festival"),
    };
  }

  function writeCriteriaToForm(c) {
    const setVal = (id, v) => {
      const sel = document.getElementById(id);
      if (!sel) return;
      if (SEARCHABLE_SELECT_IDS.has(id)) {
        setSelectValue(id, v == null ? "" : String(v));
      } else {
        sel.value = v == null ? "" : String(v);
      }
    };
    const setChk = (id, v) => {
      const el = document.getElementById(id);
      if (el) el.checked = Boolean(v);
    };
    setVal("cl-region", c.region || "south-amaanta");
    setVal("cl-years", c.years || "");
    setVal("cl-samvatsara", c.samvatsara || "");
    setVal("cl-samvatsara-system", c.samvatsaraSystem || "southern");
    setVal("cl-masa", c.masa || "");
    setVal("cl-adhika", c.adhika || "any");
    setVal("cl-tithi", c.tithi || "");
    setChk("cl-sunrise-tithi", c.sunriseTithiOnly);
    setVal("cl-vaara", c.vaara || "");
    setVal("cl-nakshatra", c.nakshatra || "");
    setVal("cl-era-type", c.eraType || "shaka");
    setVal("cl-era-year", c.eraYear != null ? c.eraYear : "");
    setVal("cl-date", c.date || "");
    setVal("cl-date-cal", c.dateCal || "auto");
    setVal("cl-festival", c.festival || "");
  }

  function syncHashFromCriteria(c) {
    const params = new URLSearchParams();
    if (c.region && c.region !== "south-amaanta") params.set("region", c.region);
    if (c.years) params.set("years", c.years);
    if (c.samvatsara) params.set("samvatsara", c.samvatsara);
    if (c.samvatsaraSystem && c.samvatsaraSystem !== "southern") params.set("samSys", c.samvatsaraSystem);
    if (c.masa) params.set("masa", c.masa);
    if (c.adhika && c.adhika !== "any") params.set("adhika", c.adhika);
    if (c.tithi) params.set("tithi", c.tithi);
    if (c.sunriseTithiOnly) params.set("sunrise", "1");
    if (c.vaara) params.set("vaara", c.vaara);
    if (c.nakshatra) params.set("nakshatra", c.nakshatra);
    if (c.eraYear != null && !Number.isNaN(c.eraYear)) {
      params.set("era", c.eraType);
      params.set("eraYear", String(c.eraYear));
    }
    if (c.date) {
      params.set("date", c.date);
      if (c.dateCal && c.dateCal !== "auto") params.set("dateCal", c.dateCal);
    }
    if (c.festival) params.set("festival", c.festival);
    const hash = params.toString();
    try {
      window.history.replaceState(null, "", hash ? `#${hash}` : window.location.pathname);
    } catch (_) {
      // ignore in restricted file:// contexts
    }
  }

  function readCriteriaFromHash() {
    const raw = (window.location.hash || "").replace(/^#/, "");
    if (!raw) return null;
    const p = new URLSearchParams(raw);
    if ([...p.keys()].length === 0) return null;
    return {
      region: p.get("region") || "south-amaanta",
      years: p.get("years") || "",
      samvatsara: p.get("samvatsara") || "",
      samvatsaraSystem: p.get("samSys") || "southern",
      masa: p.get("masa") || "",
      adhika: p.get("adhika") || "any",
      tithi: p.get("tithi") || "",
      sunriseTithiOnly: p.get("sunrise") === "1",
      vaara: p.get("vaara") || "",
      nakshatra: p.get("nakshatra") || "",
      eraType: p.get("era") || "shaka",
      eraYear: p.get("eraYear") ? parseInt(p.get("eraYear"), 10) : null,
      date: p.get("date") || "",
      dateCal: p.get("dateCal") || "auto",
      festival: p.get("festival") || "",
    };
  }

  async function fetchTableRows(url, signal) {
    if (tableCache.has(url)) {
      return tableCache.get(url);
    }
    const resp = await fetch(url, { signal });
    if (!resp.ok) {
      if (resp.status === 404) {
        tableCache.set(url, []);
        return [];
      }
      throw new Error(`HTTP ${resp.status} fetching ${url}`);
    }
    const text = await resp.text();
    const rows = parseSummaryTsv(text);
    tableCache.set(url, rows);
    return rows;
  }

  function setStatus(html, isError) {
    const el = document.getElementById("cl-status");
    if (!el) return;
    el.innerHTML = html;
    el.className = isError ? "cl-status cl-error" : "cl-status";
  }

  function renderSpansTable(spans, kshayaSpans) {
    const out = document.getElementById("cl-results");
    if (!out) return;
    kshayaSpans = kshayaSpans || [];
    if (!spans.length && !kshayaSpans.length) {
      out.innerHTML = `<p class="cl-empty">No matching saṃvatsara occurrences found in the selected range.</p>`;
      return;
    }
    const isNorthern = lastCriteria && lastCriteria.samvatsaraSystem === "northern";
    const northBanner = isNorthern
      ? `<div class="cl-north-note"><strong>Northern Bārhaspatya query (exact):</strong>
        “${escHtml(lastCriteria.samvatsara)}” was matched exactly against the pre-generated
        Bārhaspatya columns (auto = Table I convention; per-siddhānta variants shown below).
        Names expunged by kṣaya label no year and are listed separately.</div>`
      : "";
    const rowsHtml = spans.map((sp) => {
      const eras = [];
      if (sp.shaka != null) eras.push(`Śaka ${sp.shaka}`);
      if (sp.vikrama != null) eras.push(`Vikrama ${sp.vikrama}`);
      if (sp.kali != null) eras.push(`Kali ${sp.kali}`);
      const julStr = sp.julianStart ? `${escHtml(sp.julianStart)} → ${escHtml(sp.julianEnd)}` : "—";
      let samCell = `<strong>${escHtml(sp.samvatsara)}</strong> <span class="cl-sub">(South)</span>`;
      if (sp.northAutoStart) {
        samCell += (sp.northAutoEnd && sp.northAutoEnd !== sp.northAutoStart)
          ? `<br><span class="cl-sub">North: ${escHtml(sp.northAutoStart)} → ${escHtml(sp.northAutoEnd)}</span>`
          : `<br><span class="cl-sub">North: ${escHtml(sp.northAutoStart)}</span>`;
      }
      if (isNorthern && sp.querySamvatsara) {
        const bara = sp.barhaspatya || {};
        const autoVal = bara.barhaspatya_samvatsara || "";
        const variants = Object.keys(bara).sort()
          .filter((k) => k !== "barhaspatya_samvatsara" && bara[k] && bara[k] !== autoVal)
          .map((k) => `${escHtml(k.replace("barhaspatya_samvatsara_", ""))}:${escHtml(bara[k])}`)
          .join(", ");
        samCell = `<strong>${escHtml(sp.querySamvatsara)}</strong> <span class="cl-sub">(North)</span><br>
           <span class="cl-sub">table auto: ${escHtml(autoVal)}</span>`
          + (sp.southern ? `<br><span class="cl-sub">southern: ${escHtml(sp.southern)}</span>` : "")
          + (variants ? `<br><span class="cl-sub">also: ${variants}</span>` : "")
          + ((sp.kshayaInSpan && sp.kshayaInSpan.length)
            ? `<br><span class="cl-sub">kṣaya in span: ${escHtml(sp.kshayaInSpan.join(", "))} expunged</span>` : "");
      }
      return `<tr>
        <td>${samCell}</td>
        <td><span class="cl-badge">${escHtml(sp.cities.join(" + "))} · ${escHtml(sp.sysShort)}</span></td>
        <td><a href="${escHtml(sp.summaryUrl)}">${escHtml(sp.gregorianStart)}</a> → <a href="${escHtml(sp.endSummaryUrl)}">${escHtml(sp.gregorianEnd)}</a></td>
        <td>${julStr}</td>
        <td>${escHtml(eras.join(", "))}</td>
        <td>${sp.days}</td>
      </tr>`;
    }).join("");
    const kshayaHtml = kshayaSpans.map((sp) => {
      const julStr = sp.julianStart ? `${escHtml(sp.julianStart)} → ${escHtml(sp.julianEnd)}` : "—";
      return `<tr>
        <td><strong>${escHtml(sp.kshayaOf)}</strong> <span class="cl-sub">(kṣaya — expunged, labels no year)</span><br>
          <span class="cl-sub">southern then: ${escHtml(sp.southern || "")}</span></td>
        <td><span class="cl-badge">${escHtml(sp.cities.join(" + "))} · ${escHtml(sp.sysShort)}</span></td>
        <td><a href="${escHtml(sp.summaryUrl)}">${escHtml(sp.gregorianStart)}</a> → <a href="${escHtml(sp.endSummaryUrl)}">${escHtml(sp.gregorianEnd)}</a></td>
        <td>${julStr}</td>
        <td>—</td>
        <td>${sp.days}</td>
      </tr>`;
    }).join("");

    out.innerHTML = `
      ${northBanner}
      <div class="cl-summary-bar">
        <span>Found <strong>${spans.length}</strong> saṃvatsara span(s)${kshayaSpans.length ? ` + <strong>${kshayaSpans.length}</strong> kṣaya span(s)` : ""} (${lastMatchedItems.length} total days).</span>
        <button type="button" id="cl-show-all-days" class="cl-btn-secondary">Show individual days</button>
      </div>
      <div class="cl-table-wrap">
        <table class="cl-table">
          <thead>
            <tr>
              <th>Saṃvatsara</th>
              <th>Region / System</th>
              <th>Gregorian Span</th>
              <th>Julian Span</th>
              <th>Era Years</th>
              <th>Days</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}${kshayaHtml}</tbody>
        </table>
      </div>`;
  }

  function renderDaysTable(items, maxRows) {
    const out = document.getElementById("cl-results");
    if (!out) return;
    if (!items.length) {
      out.innerHTML = `<p class="cl-empty">No matching dates found. Try widening the year range, switching Amānta/Pūrṇimānta, or unchecking "Sunrise tithi only".</p>`;
      return;
    }
    const isNorthern = lastCriteria && lastCriteria.samvatsaraSystem === "northern" && lastCriteria.samvatsara;
    const northBanner = isNorthern
      ? `<div class="cl-north-note"><strong>Northern Bārhaspatya query (exact):</strong>
        “${escHtml(lastCriteria.samvatsara)}” was matched exactly against the pre-generated
        Bārhaspatya columns. Rows whose solar year expunged the name are tagged
        <em>matched: kshaya</em>.</div>`
      : "";
    const limit = maxRows || 250;
    const shown = items.slice(0, limit);
    const rowsHtml = shown.map(({ task, row, matchedAs }) => {
      const eras = [];
      if (row["lunar_year (shaka)"] != null) eras.push(`Śaka ${row["lunar_year (shaka)"]}`);
      if (row["lunar_year (vikrama)"] != null) eras.push(`Vik ${row["lunar_year (vikrama)"]}`);
      if (row["lunar_year (kali)"] != null) eras.push(`Kali ${row["lunar_year (kali)"]}`);
      if (row["lunar_year (maudUdI)"] != null) eras.push(`Maulūdī ${row["lunar_year (maudUdI)"]}`);
      const solar = row.sidereal_solar_month
        ? `${row.sidereal_solar_month} (${row.sidereal_solar})`
        : (row.sidereal_solar || "");
      const matchTag = matchedAs && matchedAs !== "match"
        ? `<div class="cl-sub">matched: ${escHtml(matchedAs)}</div>`
        : "";
      const tipuTag = row.lunar_month_tipu
        ? `<div class="cl-sub">Tipu: ${escHtml(row.lunar_month_tipu)}</div>`
        : "";
      const rowYear = parseInt((row.gregorian || "").slice(0, 4), 10);
      let samCell;
      if (isNorthern) {
        const autoVal = row.barhaspatya_samvatsara || "";
        const ksh = row[BARHASPATYA_KSHAYA_COLUMN] || "";
        const kv = ["surya", "surya_bija", "arya", "brihatsamhita"]
          .map((s) => row[`barhaspatya_samvatsara_${s}`])
          .filter((v) => v && v !== autoVal);
        const uniqVariants = [...new Set(kv)];
        samCell = `<strong>${escHtml(autoVal || row.lunar_samvatsara || "")}</strong>
           <div class="cl-sub">North auto: ${escHtml(autoVal)}</div>`
          + (uniqVariants.length ? `<div class="cl-sub">also: ${escHtml(uniqVariants.join(", "))}</div>` : "")
          + (ksh ? `<div class="cl-sub">kṣaya: ${escHtml(ksh)} expunged</div>` : "")
          + `<div class="cl-sub">southern: ${escHtml(row.lunar_samvatsara || "")}</div>
           <div class="cl-sub">${escHtml(eras.join(" · "))}</div>`;
      } else {
        // Southern label primary; Northern auto always shown too —
        // every row carries the exact Bārhaspatya columns.
        const northAuto = row.barhaspatya_samvatsara || "";
        const northKsh = row[BARHASPATYA_KSHAYA_COLUMN] || "";
        samCell = `<strong>${escHtml(row.lunar_samvatsara || "")}</strong> <span class="cl-sub">(South)</span>`
          + (northAuto ? `<div class="cl-sub">North: ${escHtml(northAuto)}${northKsh ? ` (kṣaya: ${escHtml(northKsh)} expunged)` : ""}</div>` : "")
          + `<div class="cl-sub">${escHtml(eras.join(" · "))}</div>`;
      }
      return `<tr>
        <td class="cl-nowrap">
          <a href="${escHtml(viewerLink("day-details", { city: task.segment.citySlug, system: task.segment.system, date: row.gregorian }))}"><strong>${escHtml(row.gregorian)}</strong></a>
          ${row.julian ? `<div class="cl-sub">Jul: ${escHtml(row.julian)}</div>` : ""}
          ${matchTag}
        </td>
        <td class="cl-nowrap"><span class="cl-badge">${escHtml(task.segment.cityLabel)} · ${escHtml(task.segment.sysShort)}</span></td>
        <td class="cl-nowrap">
          ${samCell}
        </td>
        <td class="cl-nowrap">
          ${escHtml(row.lunar_month || "")} <span class="cl-sub">(${escHtml(row.lunar || "")})</span>
          ${tipuTag}
        </td>
        <td class="cl-nowrap">${escHtml(row.vaara || "")}</td>
        <td>${formatAngaHtml(row.tithis)}</td>
        <td>${formatAngaHtml(row.lunar_nakshatras)}</td>
        <td class="cl-nowrap">
          ${escHtml(solar)}
          <div class="cl-sub">${escHtml(row.tropical_month || "")} (${escHtml(row.tropical || "")})</div>
        </td>
        <td class="cl-nowrap">
          ${row.islamic ? `${escHtml(row.islamic)}<div class="cl-sub">${escHtml(row.islamic_month || "")}</div>` : "—"}
        </td>
        <td class="cl-fests">${escHtml(row.festivals || "")}</td>
      </tr>`;
    }).join("");

    const truncatedNote = items.length > limit
      ? `<button type="button" id="cl-show-more-days" class="cl-btn-secondary">Show all ${items.length} rows</button>`
      : "";

    out.innerHTML = `
      ${northBanner}
      <div class="cl-summary-bar">
        <span>Showing <strong>${shown.length}</strong> of <strong>${items.length}</strong> matching day(s).</span>
        ${truncatedNote}
      </div>
      <div class="cl-table-wrap">
        <table class="cl-table">
          <thead>
            <tr>
              <th>Gregorian / Julian</th>
              <th>Region / System</th>
              <th>Saṃvatsara &amp; Era</th>
              <th>Lunar Month</th>
              <th>Vāra</th>
              <th>Tithis</th>
              <th>Nakṣatras</th>
              <th>Solar / Tropical</th>
              <th>Islamic (Hijri)</th>
              <th>Festivals</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>`;
  }

  async function runSearch() {
    if (activeController) {
      activeController.abort();
      activeController = null;
    }

    const out = document.getElementById("cl-results");
    if (out) out.innerHTML = "";

    let criteria;
    let plan;
    try {
      criteria = readCriteriaFromForm();
      if (
        !criteria.years &&
        !criteria.samvatsara &&
        !criteria.masa &&
        criteria.adhika === "any" &&
        !criteria.tithi &&
        !criteria.vaara &&
        !criteria.nakshatra &&
        criteria.eraYear == null &&
        !criteria.date &&
        !criteria.festival
      ) {
        setStatus("Enter at least one criterion (e.g., a century + saṃvatsara, a civil date, or a month/tithi/vāra).", true);
        return;
      }
      plan = planFetchTasks(criteria);
    } catch (err) {
      setStatus(escHtml(err.message), true);
      return;
    }

    syncHashFromCriteria(criteria);

    if (!plan.tasks.length) {
      setStatus("No pre-generated calendar tables cover those years for the selected region. Try widening the year range or changing the region.", true);
      return;
    }

    if (plan.tasks.length > 150 && !plan.wasPruned) {
      setStatus(
        `This query would scan <strong>${plan.tasks.length}</strong> annual TSV files. Please narrow the <em>Years / Century</em> range (e.g. <code>1600s</code> or <code>1650-1699</code>) or pick a Saṃvatsara / Era year / Date.`,
        true
      );
      return;
    }

    const controller = new AbortController();
    activeController = controller;
    const cancelBtn = document.getElementById("cl-cancel");
    if (cancelBtn) cancelBtn.style.display = "inline-block";

    const total = plan.tasks.length;
    let done = 0;
    const matched = [];
    const concurrency = 8;
    let cursor = 0;
    const t0 = performance.now();

    const pruneNote = plan.wasPruned ? " (pruned mathematically)" : "";
    setStatus(`Scanning <strong>0 / ${total}</strong> year table(s)${pruneNote}…`, false);

    async function worker() {
      while (cursor < total && !controller.signal.aborted) {
        const task = plan.tasks[cursor++];
        try {
          const rows = await fetchTableRows(task.tsvUrl, controller.signal);
          for (let i = 0; i < rows.length; i++) {
            const matchedAs = matchesRow(rows[i], criteria);
            if (matchedAs) {
              matched.push({ task, row: rows[i], matchedAs });
            }
          }
        } catch (err) {
          if (err && err.name === "AbortError") return;
          throw err;
        }
        done++;
        setStatus(`Scanning <strong>${done} / ${total}</strong> year table(s)${pruneNote} — ${matched.length} match(es) so far…`, false);
      }
    }

    try {
      const workers = Array.from({ length: Math.min(concurrency, total) }, () => worker());
      await Promise.all(workers);
    } catch (err) {
      if (err && err.name === "AbortError") {
        setStatus("Search cancelled.", false);
        return;
      }
      setStatus(`Error loading calendar data: ${escHtml(err.message)}`, true);
      return;
    } finally {
      if (activeController === controller) activeController = null;
      if (cancelBtn) cancelBtn.style.display = "none";
    }

    if (controller.signal.aborted) {
      setStatus("Search cancelled.", false);
      return;
    }

    matched.sort((a, b) => {
      if (a.row.gregorian !== b.row.gregorian) return a.row.gregorian < b.row.gregorian ? -1 : 1;
      return a.task.segment.sysShort < b.task.segment.sysShort ? -1 : 1;
    });

    lastMatchedItems = matched;
    lastCriteria = criteria;
    lastRange = [plan.rangeStart, plan.rangeEnd];

    const elapsed = ((performance.now() - t0) / 1000).toFixed(2);
    setStatus(`Scanned <strong>${total}</strong> year table(s)${pruneNote} in ${elapsed}s.`, false);

    if (isSamvatsaraSummaryOnly(criteria)) {
      const grouped = groupSamvatsaraSpans(matched, plan.rangeStart, plan.rangeEnd, criteria);
      renderSpansTable(grouped.spans, grouped.kshayaSpans);
    } else {
      renderDaysTable(matched, 250);
    }
  }

  const PRESETS = {
    "plava-1600s": {
      region: "south-amaanta", years: "1600s", samvatsara: "प्लवः", samvatsaraSystem: "southern",
      masa: "", adhika: "any", tithi: "", sunriseTithiOnly: false,
      vaara: "", nakshatra: "", eraType: "shaka", eraYear: null, date: "", dateCal: "auto", festival: "",
    },
    "date-1667": {
      region: "south-amaanta", years: "", samvatsara: "", samvatsaraSystem: "southern",
      masa: "", adhika: "any", tithi: "", sunriseTithiOnly: false,
      vaara: "", nakshatra: "", eraType: "shaka", eraYear: null, date: "2-9-1667", dateCal: "auto", festival: "",
    },
    "plava-vaishakha-sat": {
      region: "both", years: "1600s", samvatsara: "प्लवः", samvatsaraSystem: "southern",
      masa: "वैशाखः", adhika: "any", tithi: "शुक्ल-तृतीया", sunriseTithiOnly: false,
      vaara: "शनिः", nakshatra: "", eraType: "shaka", eraYear: null, date: "", dateCal: "auto", festival: "",
    },
    "adhika-2010s": {
      region: "bengaluru", years: "2010s", samvatsara: "", samvatsaraSystem: "southern",
      masa: "ज्यैष्ठः", adhika: "only", tithi: "शुक्ल-प्रथमा", sunriseTithiOnly: true,
      vaara: "", nakshatra: "", eraType: "shaka", eraYear: null, date: "", dateCal: "auto", festival: "",
    },
    "north-raudra-2020s": {
      region: "south-amaanta", years: "2020s", samvatsara: "रौद्रः", samvatsaraSystem: "northern",
      masa: "", adhika: "any", tithi: "", sunriseTithiOnly: false,
      vaara: "", nakshatra: "", eraType: "shaka", eraYear: null, date: "", dateCal: "auto", festival: "",
    },
  };

  // Last criteria committed to the form (hash load, preset, submit, reset).
  // Every hydrate re-applies these: theme post-processing can replace form
  // nodes with serialized copies, and the selected state (a property, not an
  // attribute) does not survive serialization.
  let lastCommittedCriteria = null;
  let lastCommittedSelNode = null;

  function commitCriteriaToForm(c) {
    lastCommittedCriteria = { ...c };
    writeCriteriaToForm(c);
    lastCommittedSelNode = document.getElementById("cl-samvatsara");
  }

  function hydrate() {
    if (!document.getElementById("cal-lookup-app")) return;
    setupComboDelegation();
    populateDropdowns();
    syncAllCombos();
    const fromHash = readCriteriaFromHash();
    if (fromHash && !document.getElementById("cal-lookup-app").dataset.hashLoaded) {
      document.getElementById("cal-lookup-app").dataset.hashLoaded = "1";
      commitCriteriaToForm(fromHash);
      runSearch();
    } else if (
      lastCommittedCriteria &&
      document.getElementById("cl-samvatsara") !== lastCommittedSelNode
    ) {
      // Form nodes were replaced after the last commit — restore values.
      writeCriteriaToForm(lastCommittedCriteria);
      lastCommittedSelNode = document.getElementById("cl-samvatsara");
    }
  }

  // Event delegation on `document` so DOM rewrites by theme scripts cannot drop listeners.
  document.addEventListener("submit", function (ev) {
    if (ev.target && ev.target.id === "cl-form") {
      ev.preventDefault();
      commitCriteriaToForm(readCriteriaFromForm());
      runSearch();
    }
  });

  document.addEventListener("click", function (ev) {
    const target = ev.target;
    if (!target) return;
    const presetBtn = target.closest && target.closest("[data-cl-preset]");
    if (presetBtn) {
      const preset = PRESETS[presetBtn.dataset.clPreset];
      if (preset) {
        commitCriteriaToForm(preset);
        runSearch();
      }
      return;
    }
    if (target.id === "cl-reset") {
      commitCriteriaToForm({ region: "south-amaanta", samvatsaraSystem: "southern", adhika: "any", eraType: "shaka", dateCal: "auto" });
      setStatus("", false);
      const out = document.getElementById("cl-results");
      if (out) out.innerHTML = "";
      try { window.history.replaceState(null, "", window.location.pathname); } catch (_) {}
      return;
    }
    if (target.id === "cl-cancel" && activeController) {
      activeController.abort();
      return;
    }
    if (target.id === "cl-show-all-days") {
      renderDaysTable(lastMatchedItems, 400);
      return;
    }
    if (target.id === "cl-show-more-days") {
      renderDaysTable(lastMatchedItems, lastMatchedItems.length);
      return;
    }
  });

  document.addEventListener("change", function (ev) {
    if (ev.target && ev.target.id === "cl-century-quick") {
      const yEl = document.getElementById("cl-years");
      if (yEl && ev.target.value) {
        yEl.value = ev.target.value;
      }
    }
  });

  document.addEventListener("DOMContentLoaded", hydrate);
  document.addEventListener("sdThemeDone", hydrate);
  if (document.readyState !== "loading") {
    hydrate();
  }
})(typeof window !== "undefined" ? window : globalThis);
