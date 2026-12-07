(function () {
  "use strict";

  var DATA = window.ELECTION_STRONGHOLDS_DATA;
  if (!DATA) {
    var lead = document.getElementById("hero-lead");
    if (lead) {
      lead.textContent = "無法載入 strongholds_data.js，請確認該檔案與 strongholds.html 位於同一資料夾。";
    }
    return;
  }

  var SVG_NS = "http://www.w3.org/2000/svg";
  var collator = new Intl.Collator("zh-Hant", { numeric: true, sensitivity: "base" });
  var reduceMotionMql = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  var citeIdSeq = 0;
  var PAGE_SIZE = 50;

  var PARTY_COLOR_MAP = {
    "中國國民黨": { color: "var(--party-kmt)", soft: "color-mix(in oklab, var(--party-kmt) 14%, transparent)" },
    "民主進步黨": { color: "var(--party-dpp)", soft: "color-mix(in oklab, var(--party-dpp) 14%, transparent)" },
    "台灣民眾黨": { color: "var(--party-tpp)", soft: "color-mix(in oklab, var(--party-tpp) 14%, transparent)" },
    "無黨籍": { color: "var(--party-ind)", soft: "color-mix(in oklab, var(--party-ind) 14%, transparent)" },
    "時代力量": { color: "var(--party-npp)", soft: "color-mix(in oklab, var(--party-npp) 14%, transparent)" },
    "台灣基進": { color: "var(--party-tsp)", soft: "color-mix(in oklab, var(--party-tsp) 14%, transparent)" },
    "社會民主黨": { color: "var(--party-sdp)", soft: "color-mix(in oklab, var(--party-sdp) 14%, transparent)" },
    "小民參政歐巴桑聯盟": { color: "var(--party-obasan)", soft: "color-mix(in oklab, var(--party-obasan) 14%, transparent)" }
  };

  var PRESETS = {
    iron: {
      id: "iron",
      label: "鐵票倉",
      minShare: 65,
      minDiff: 10,
      minValid: 200,
      diffType: "excess",
      diffLabel: "最低高於縣市平均（超額百分點）",
      diffHint: "村里得票率扣除該政黨全縣市平均得票率。",
      ruleNote: "目前條件：須同時滿足最低得票率、超額百分點與最低有效票數。",
      defaultSort: { key: "share", dir: "descending" }
    },
    strong: {
      id: "strong",
      label: "優勢票倉",
      minShare: 55,
      minDiff: 15,
      minValid: 200,
      diffType: "lead",
      diffLabel: "最低領先第 2 名幅度（領先百分點）",
      diffHint: "該政黨得票率減去同村里第 2 高政黨（若為第 1 名）或第 1 名得票率。",
      ruleNote: "目前條件：須同時滿足最低得票率、領先第 2 名幅度與最低有效票數。",
      defaultSort: { key: "lead_votes", dir: "descending" }
    },
    relative: {
      id: "relative",
      label: "相對高地／小黨聚落",
      minShare: 0,
      minDiff: 15,
      minValid: 50,
      diffType: "excess",
      diffLabel: "最低高於縣市平均（或達縣市平均 1.8 倍）",
      diffHint: "只要高於縣市平均達設定值，或達縣市平均 1.8 倍且該黨至少 50 票即入選。",
      ruleNote: "相對高地模式：滿足最低得票率與有效票後，高於縣市平均或達 1.8 倍（且該黨 ≥ 50 票）即符合。",
      defaultSort: { key: "excess", dir: "descending" }
    },
    mega: {
      id: "mega",
      label: "巨無霸大票倉",
      minShare: 0,
      minDiff: 0,
      minValid: 500,
      diffType: "lead",
      diffLabel: "最低領先第 2 名幅度（領先百分點，且須為第 1 名）",
      diffHint: "僅納入該政黨在該村里排名第 1（淨勝票 > 0）的大型村里。",
      ruleNote: "巨無霸模式：限定該政黨在該村里為第 1 名（淨勝票 > 0），依淨勝票數排行。",
      defaultSort: { key: "lead_votes", dir: "descending" }
    }
  };

  function getPartyStyle(name) {
    return PARTY_COLOR_MAP[name] || {
      color: "var(--party-other)",
      soft: "color-mix(in oklab, var(--party-other) 14%, transparent)"
    };
  }

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v == null) return;
        if (k === "className") {
          node.className = v;
        } else if (k === "textContent") {
          node.textContent = v;
        } else if (k === "dataset") {
          Object.keys(v).forEach(function (dk) {
            node.dataset[dk] = String(v[dk]);
          });
        } else {
          node.setAttribute(k, String(v));
        }
      });
    }
    function appendChildren(parent, items) {
      if (items == null) return;
      if (Array.isArray(items)) {
        items.forEach(function (ch) { appendChildren(parent, ch); });
        return;
      }
      if (typeof items === "string" || typeof items === "number") {
        parent.appendChild(document.createTextNode(String(items)));
      } else {
        parent.appendChild(items);
      }
    }
    appendChildren(node, children);
    return node;
  }

  function svgEl(tag, attrs, children) {
    var node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (attrs[k] != null) node.setAttribute(k, String(attrs[k]));
      });
    }
    function appendChildren(parent, items) {
      if (items == null) return;
      if (Array.isArray(items)) {
        items.forEach(function (ch) { appendChildren(parent, ch); });
        return;
      }
      if (typeof items === "string" || typeof items === "number") {
        parent.appendChild(document.createTextNode(String(items)));
      } else {
        parent.appendChild(items);
      }
    }
    appendChildren(node, children);
    return node;
  }

  function fmtNum(n) {
    return Number(n || 0).toLocaleString("zh-Hant-TW");
  }

  function fmtSignedNum(n) {
    var num = Number(n || 0);
    return (num > 0 ? "+" : "") + num.toLocaleString("zh-Hant-TW");
  }

  function fmtPct(n, digits) {
    var d = digits == null ? 2 : digits;
    return Number(n || 0).toFixed(d) + "%";
  }

  function fmtSignedPct(n, digits) {
    var d = digits == null ? 2 : digits;
    var num = Number(n || 0);
    return (num > 0 ? "+" : "") + num.toFixed(d) + "%";
  }

  function detectPuaCodes(text) {
    var codes = [];
    var s = String(text || "");
    for (var i = 0; i < s.length; i += 1) {
      var cp = s.charCodeAt(i);
      if (cp >= 0xE000 && cp <= 0xF8FF) {
        var hex = "U+" + cp.toString(16).toUpperCase();
        if (codes.indexOf(hex) === -1) codes.push(hex);
      }
    }
    return codes;
  }

  function renderNameWithPua(text) {
    var frag = document.createDocumentFragment();
    frag.appendChild(document.createTextNode(String(text || "")));
    var pua = detectPuaCodes(text);
    if (pua.length > 0) {
      frag.appendChild(
        el("span", {
          className: "pua-badge",
          textContent: "原檔造字 " + pua.join("、")
        })
      );
    }
    return frag;
  }

  function makeCitationCell(citationText, labelText) {
    citeIdSeq += 1;
    var cid = "cite-text-" + citeIdSeq;
    return el("span", { className: "copy-wrap" }, [
      el("span", { id: cid, className: "cite-text", textContent: citationText }),
      el("button", {
        type: "button",
        className: "copy-btn",
        command: "--copy",
        commandfor: cid,
        "aria-label": "複製 " + labelText + " 出處",
        textContent: "複製出處"
      }),
      el("span", { className: "copy-tip", role: "status" })
    ]);
  }

  // -------------------------------------------------------------------------
  // Theme Sync, Responsive Nav, Scroll & Dialog Fallbacks
  // -------------------------------------------------------------------------
  function setupThemeToggle() {
    var meta = document.querySelector('meta[name="color-scheme"]');
    var btn = document.getElementById("theme-toggle");
    var lbl = document.getElementById("theme-label");
    if (!btn || !lbl) return;
    var mql = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

    function getSystemScheme() {
      return mql && mql.matches ? "dark" : "light";
    }

    function getEffectiveScheme() {
      var c = meta ? meta.content : "light dark";
      if (c === "light" || c === "dark") return c;
      return getSystemScheme();
    }

    function syncLabel() {
      var cur = getEffectiveScheme();
      lbl.textContent = cur === "dark" ? "淺色模式" : "深色模式";
      btn.setAttribute("aria-label", cur === "dark" ? "切換至淺色模式" : "切換至深色模式");
    }

    syncLabel();

    btn.addEventListener("click", function () {
      var sys = getSystemScheme();
      var target = getEffectiveScheme() === "dark" ? "light" : "dark";
      try {
        if (target === sys) {
          localStorage.removeItem("color-scheme");
          if (meta) meta.content = "light dark";
        } else {
          localStorage.setItem("color-scheme", target);
          if (meta) meta.content = target;
        }
      } catch (e) {
        if (meta) meta.content = target === sys ? "light dark" : target;
      }
      syncLabel();
    });

    window.addEventListener("storage", function (e) {
      if (e.key === "color-scheme" && meta) {
        meta.content = (e.newValue === "light" || e.newValue === "dark") ? e.newValue : "light dark";
        syncLabel();
      }
    });

    if (mql && mql.addEventListener) {
      mql.addEventListener("change", syncLabel);
    }
  }

  function setupResponsiveNav() {
    var btn = document.getElementById("nav-toggle-btn");
    var menu = document.getElementById("site-menu");
    if (!btn || !menu) return;
    var mql = window.matchMedia("(max-width: 48em)");
    var supportsPopover = Object.hasOwn(HTMLElement.prototype, "popover");

    function syncNavMode() {
      if (mql.matches) {
        if (supportsPopover) {
          menu.setAttribute("popover", "auto");
        }
        menu.hidden = !supportsPopover;
      } else {
        menu.removeAttribute("popover");
        menu.hidden = false;
        btn.setAttribute("aria-expanded", "false");
      }
    }

    if (supportsPopover) {
      menu.addEventListener("toggle", function (e) {
        btn.setAttribute("aria-expanded", e.newState === "open" ? "true" : "false");
      });
    } else {
      btn.addEventListener("click", function () {
        var nextHidden = !menu.hidden;
        menu.hidden = nextHidden;
        btn.setAttribute("aria-expanded", nextHidden ? "false" : "true");
      });
    }

    menu.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", function () {
        if (mql.matches && supportsPopover && menu.matches(":popover-open")) {
          menu.hidePopover();
        } else if (mql.matches && !supportsPopover) {
          menu.hidden = true;
          btn.setAttribute("aria-expanded", "false");
        }
      });
    });

    syncNavMode();
    if (mql.addEventListener) mql.addEventListener("change", syncNavMode);
  }

  function setupScrollEnhancements() {
    var progress = document.getElementById("reading-progress");
    if (progress && !CSS.supports("animation-timeline", "scroll()")) {
      var updateProgress = function () {
        var scrollable = document.documentElement.scrollHeight - window.innerHeight;
        var ratio = scrollable > 0 ? Math.min(1, Math.max(0, window.scrollY / scrollable)) : 0;
        progress.style.transform = "scaleX(" + ratio.toFixed(4) + ")";
      };
      window.addEventListener("scroll", updateProgress, { passive: true });
      updateProgress();
    }

    var sentinel = document.getElementById("scroll-sentinel");
    var stickyWrap = document.getElementById("site-header-sticky");
    if (sentinel && !CSS.supports("container-type", "scroll-state")) {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          var scrolled = !entry.isIntersecting;
          document.documentElement.classList.toggle("is-scrolled", scrolled);
          if (stickyWrap) stickyWrap.classList.toggle("is-stuck", scrolled);
        });
      });
      io.observe(sentinel);
    }

    var backBtn = document.getElementById("back-to-top");
    var mainHeading = document.getElementById("main-heading");
    if (backBtn && mainHeading) {
      backBtn.addEventListener("focusout", function (e) {
        if (!e.relatedTarget && getComputedStyle(backBtn).visibility === "hidden") {
          mainHeading.focus({ preventScroll: true });
        }
      });
    }
  }

  function setupDialogFallbacks() {
    var dialog = document.getElementById("stronghold-guide");
    if (!dialog) return;

    dialog.addEventListener("close", function () {
      dialog.returnValue = "";
    });

    if (!("commandForElement" in HTMLButtonElement.prototype)) {
      var openBtn = document.getElementById("open-guide-btn");
      if (openBtn) {
        openBtn.addEventListener("click", function () {
          dialog.showModal();
        });
      }
    }

    if (!("closedBy" in HTMLDialogElement.prototype)) {
      var pressedOutside = false;
      var isOutside = function (e) {
        var r = dialog.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      dialog.addEventListener("pointerdown", function (e) {
        pressedOutside = isOutside(e);
      });
      dialog.addEventListener("pointerup", function (e) {
        if (pressedOutside && isOutside(e)) dialog.close();
      });
    }
  }

  function setupCopyEngine() {
    var timers = new WeakMap();
    var lastMessage = "";

    function legacyCopy(text) {
      var prevFocus = document.activeElement;
      var field = document.createElement("textarea");
      field.value = text;
      field.setAttribute("readonly", "");
      field.style.cssText = "position:fixed;inset-block-start:0;opacity:0";
      document.body.append(field);
      field.select();
      try {
        return document.execCommand("copy");
      } finally {
        field.remove();
        if (prevFocus && typeof prevFocus.focus === "function") {
          prevFocus.focus({ preventScroll: true });
        }
      }
    }

    function reportCopy(button, ok) {
      var tip = button.nextElementSibling;
      clearTimeout(timers.get(button));
      button.removeAttribute("data-copied");
      button.removeAttribute("data-failed");

      var message = ok ? "已複製" : "複製失敗";
      if (message === lastMessage) message += "\u00A0";
      lastMessage = message;

      if (tip) tip.textContent = "";
      void button.offsetWidth;
      button.setAttribute(ok ? "data-copied" : "data-failed", "");
      requestAnimationFrame(function () {
        if (tip) tip.textContent = message;
      });
      timers.set(
        button,
        setTimeout(function () {
          button.removeAttribute("data-copied");
          button.removeAttribute("data-failed");
          if (tip) tip.textContent = "";
        }, 2000)
      );
    }

    async function copyFromTarget(button, target) {
      if (!target) return;
      var text = target.matches("input, textarea") ? target.value : target.innerText.trim();
      if (!text) return;
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(text);
          reportCopy(button, true);
        } else if (legacyCopy(text)) {
          reportCopy(button, true);
        } else {
          reportCopy(button, false);
        }
      } catch (err) {
        if (legacyCopy(text)) {
          reportCopy(button, true);
        } else {
          reportCopy(button, false);
        }
      }
    }

    document.addEventListener(
      "command",
      function (event) {
        if (event.command && event.command.startsWith("--copy")) {
          copyFromTarget(event.source, event.target);
        }
      },
      true
    );

    if (!("CommandEvent" in window)) {
      document.addEventListener("click", function (event) {
        if (event.defaultPrevented) return;
        var button = event.target.closest('button[command^="--copy"]');
        if (!button) return;
        var target = document.getElementById(button.getAttribute("commandfor"));
        if (target) copyFromTarget(button, target);
      });
    }
  }

  // -------------------------------------------------------------------------
  // Data Hydration & Fast Metric Cache
  // -------------------------------------------------------------------------
  var counties = DATA.counties;
  var townships = DATA.townships;
  var parties = DATA.parties;
  var files = DATA.files;
  var sheets = DATA.sheets;
  var villages = DATA.villages;

  var townshipsByCounty = counties.map(function () { return []; });
  var townshipSeen = counties.map(function () { return Object.create(null); });
  villages.forEach(function (v) {
    var ci = v[0];
    var ti = v[1];
    if (!townshipSeen[ci][ti]) {
      townshipSeen[ci][ti] = true;
      townshipsByCounty[ci].push(ti);
    }
  });
  townshipsByCounty.forEach(function (list) {
    list.sort(function (a, b) { return collator.compare(townships[a], townships[b]); });
  });

  function buildCitation(trackKey, row) {
    if (trackKey === "mayor") {
      return files[row[1]] + "｜" + sheets[row[2]] + "｜" + row[3];
    }
    var sheetParts = row[2].map(function (pair) {
      return sheets[pair[0]] + "（" + pair[1] + "）";
    });
    return files[row[1]] + "｜" + sheetParts.join("；");
  }

  var trackMetaCache = {};
  function getTrackLookup(trackKey) {
    if (trackMetaCache[trackKey]) return trackMetaCache[trackKey];
    var track = DATA.tracks[trackKey];
    var countyAvgMap = counties.map(function (_c, ci) {
      var map = Object.create(null);
      var denom = track.county_valid[ci] || 0;
      var items = track.county_party_votes[String(ci)] || [];
      items.forEach(function (pair) {
        map[pair[0]] = denom > 0 ? (pair[1] * 100) / denom : 0;
      });
      return map;
    });
    var partyTotalMap = Object.create(null);
    track.party_totals.forEach(function (item) {
      partyTotalMap[item[0]] = { votes: item[1], counties: item[2] };
    });
    var res = { countyAvgMap: countyAvgMap, partyTotalMap: partyTotalMap };
    trackMetaCache[trackKey] = res;
    return res;
  }

  var metricCache = Object.create(null);
  function getPartyMetrics(trackKey, partyIdx) {
    var cacheKey = trackKey + ":" + partyIdx;
    if (metricCache[cacheKey]) return metricCache[cacheKey];

    var track = DATA.tracks[trackKey];
    var lookup = getTrackLookup(trackKey);
    var rows = track.rows;
    var list = new Array(rows.length);

    for (var vi = 0; vi < rows.length; vi += 1) {
      var r = rows[vi];
      var valid = r[0];
      var pflat = trackKey === "mayor" ? r[4] : r[3];

      var pVotes = 0;
      var top1Votes = 0;
      var top1Party = -1;
      var top2Votes = 0;

      for (var j = 0; j < pflat.length; j += 2) {
        var pid = pflat[j];
        var pv = pflat[j + 1];
        if (pid === partyIdx) pVotes = pv;
        if (pv > top1Votes) {
          top2Votes = top1Votes;
          top1Votes = pv;
          top1Party = pid;
        } else if (pv > top2Votes) {
          top2Votes = pv;
        }
      }

      var ci = villages[vi][0];
      var countyAvg = lookup.countyAvgMap[ci][partyIdx] || 0;
      var share = valid > 0 ? (pVotes * 100) / valid : 0;
      var runnerUpOrWinner = top1Party === partyIdx ? top2Votes : top1Votes;
      var leadVotes = pVotes - runnerUpOrWinner;
      var leadPp = valid > 0 ? (leadVotes * 100) / valid : 0;
      var excessPp = share - countyAvg;
      var ratio = countyAvg > 0 ? share / countyAvg : null;

      list[vi] = {
        vi: vi,
        ci: ci,
        ti: villages[vi][1],
        valid: valid,
        votes: pVotes,
        share: share,
        countyAvg: countyAvg,
        excessPp: excessPp,
        leadVotes: leadVotes,
        leadPp: leadPp,
        ratio: ratio,
        isNominatedInCounty: countyAvg > 0
      };
    }

    metricCache[cacheKey] = list;
    return list;
  }

  // -------------------------------------------------------------------------
  // State
  // -------------------------------------------------------------------------
  var state = {
    track: "mayor",
    partyIdx: DATA.tracks.mayor.major_parties[0] || 0,
    presetId: "iron",
    isCustom: false,
    minShare: 65,
    minDiff: 10,
    minValid: 200,
    countyFilter: -1,
    townshipFilter: -1,
    searchQuery: "",
    sortKey: "share",
    sortDir: "descending",
    page: 1,
    selectedPointVi: -1,
    inspectedVi: -1,
    filteredItems: []
  };

  // DOM Refs
  var mainEl = document.getElementById("strongholds-main");
  var heroMetaEl = document.getElementById("hero-meta");
  var trackMayorBtn = document.getElementById("track-mayor");
  var trackCouncilorBtn = document.getElementById("track-councilor");
  var partyPillsEl = document.getElementById("party-pills");
  var otherPartyWrap = document.getElementById("other-party-wrap");
  var otherPartySelect = document.getElementById("other-party-select");
  var presetGridEl = document.getElementById("preset-grid");
  var sliderShare = document.getElementById("slider-min-share");
  var sliderDiff = document.getElementById("slider-min-diff");
  var sliderValid = document.getElementById("slider-min-valid");
  var outShare = document.getElementById("out-min-share");
  var outDiff = document.getElementById("out-min-diff");
  var outValid = document.getElementById("out-min-valid");
  var sliderDiffLabel = document.getElementById("slider-diff-label");
  var sliderDiffHint = document.getElementById("slider-diff-hint");
  var thresholdBadgeEl = document.getElementById("threshold-summary-badge");
  var thresholdRuleNoteEl = document.getElementById("threshold-rule-note");
  var resetPresetBtn = document.getElementById("reset-preset-btn");
  var unnominatedBanner = document.getElementById("unnominated-banner");

  var kpiCountEl = document.getElementById("kpi-count");
  var kpiCountSubEl = document.getElementById("kpi-count-sub");
  var kpiVotesEl = document.getElementById("kpi-votes");
  var kpiVotesSubEl = document.getElementById("kpi-votes-sub");
  var kpiTopShareEl = document.getElementById("kpi-top-share");
  var kpiTopShareSubEl = document.getElementById("kpi-top-share-sub");
  var kpiTopLeadEl = document.getElementById("kpi-top-lead");
  var kpiTopLeadSubEl = document.getElementById("kpi-top-lead-sub");

  var quadrantTitleEl = document.getElementById("quadrant-title");
  var quadrantDescEl = document.getElementById("quadrant-desc");
  var quadrantChartEl = document.getElementById("quadrant-chart");
  var quadrantDetailEl = document.getElementById("quadrant-detail");
  var countyBarTitleEl = document.getElementById("county-bar-title");
  var countyBarChartEl = document.getElementById("county-bar-chart");

  var lookupForm = document.getElementById("village-lookup-form");
  var countyFilterEl = document.getElementById("county-filter");
  var townshipFilterEl = document.getElementById("township-filter");
  var villageSearchEl = document.getElementById("village-search");
  var clearSearchBtn = document.getElementById("clear-search-btn");
  var villageSpotlightEl = document.getElementById("village-spotlight");

  var tableCountSummaryEl = document.getElementById("table-count-summary");
  var activeFilterChipEl = document.getElementById("active-filter-chip");
  var exportCsvBtn = document.getElementById("export-csv-btn");
  var prevPageBtn = document.getElementById("prev-page-btn");
  var nextPageBtn = document.getElementById("next-page-btn");
  var pageIndicatorEl = document.getElementById("page-indicator");
  var tableEl = document.getElementById("strongholds-table");
  var tbodyEl = document.getElementById("strongholds-tbody");
  var sortStatusEl = document.getElementById("sort-status");
  var filterStatusEl = document.getElementById("filter-status");

  // -------------------------------------------------------------------------
  // Threshold Evaluation & Preset Rules
  // -------------------------------------------------------------------------
  function passesStrongholdRule(m, presetId, minShare, minDiff, minValid) {
    if (!m.isNominatedInCounty || m.votes <= 0) return false;
    if (m.valid < minValid) return false;
    if (m.share < minShare) return false;

    if (presetId === "iron") {
      return m.excessPp >= minDiff;
    }
    if (presetId === "strong") {
      return m.leadPp >= minDiff;
    }
    if (presetId === "relative") {
      if (m.votes < 50) return false;
      var byRatio = m.ratio !== null && m.ratio >= 1.8;
      var byExcess = m.excessPp >= minDiff;
      return byRatio || byExcess;
    }
    // mode 4: mega — strictly require lead_votes > 0 (party must be #1 in the village)
    return m.leadVotes > 0 && m.leadPp >= minDiff;
  }

  function syncSliderVisual(slider, outputEl, text, ariaText) {
    if (!slider) return;
    slider.style.setProperty("--attr-min", slider.min || 0);
    slider.style.setProperty("--attr-max", slider.max || 100);
    slider.style.setProperty("--control-value", slider.value);
    slider.setAttribute("aria-valuetext", ariaText || text);
    if (outputEl) outputEl.textContent = text;
  }

  function syncAllSlidersUI() {
    var preset = PRESETS[state.presetId];
    sliderShare.value = String(state.minShare);
    sliderDiff.value = String(state.minDiff);
    sliderValid.value = String(state.minValid);

    sliderDiffLabel.textContent = preset.diffLabel;
    sliderDiffHint.textContent = preset.diffHint;
    thresholdRuleNoteEl.textContent = preset.ruleNote;

    syncSliderVisual(sliderShare, outShare, state.minShare + "%", "最低得票率 " + state.minShare + "%");
    var diffPrefix = state.minDiff > 0 ? "+" : "";
    syncSliderVisual(
      sliderDiff,
      outDiff,
      diffPrefix + state.minDiff + "%",
      preset.diffType === "lead" ? "最低領先第 2 名 " + diffPrefix + state.minDiff + "%" : "最低高於縣市平均 " + diffPrefix + state.minDiff + "%"
    );
    syncSliderVisual(sliderValid, outValid, fmtNum(state.minValid) + " 票", "最低有效票 " + fmtNum(state.minValid) + " 票");

    thresholdBadgeEl.textContent = state.isCustom
      ? "自訂門檻（基於 " + preset.label + "）"
      : "套用預設：" + preset.label;
  }

  function updateActivePartyTheme() {
    var partyName = parties[state.partyIdx] || "";
    var st = getPartyStyle(partyName);
    if (mainEl) {
      mainEl.style.setProperty("--active-party-color", st.color);
      mainEl.style.setProperty("--active-party-soft", st.soft);
    }
  }

  function renderTrackControls() {
    trackMayorBtn.setAttribute("aria-pressed", state.track === "mayor" ? "true" : "false");
    trackCouncilorBtn.setAttribute("aria-pressed", state.track === "councilor" ? "true" : "false");
  }

  function renderPartyControls() {
    var track = DATA.tracks[state.track];
    var lookup = getTrackLookup(state.track);
    var majorSet = Object.create(null);
    track.major_parties.forEach(function (pid) { majorSet[pid] = true; });

    var validPartyIds = track.party_totals.map(function (item) { return item[0]; });
    if (validPartyIds.indexOf(state.partyIdx) === -1) {
      state.partyIdx = track.major_parties[0] != null ? track.major_parties[0] : validPartyIds[0];
    }

    partyPillsEl.replaceChildren();
    track.major_parties.forEach(function (pid) {
      var pname = parties[pid];
      var st = getPartyStyle(pname);
      var tot = lookup.partyTotalMap[pid] || { votes: 0, counties: 0 };
      var btn = el("button", {
        type: "button",
        className: "mode-pill party-pill",
        "aria-pressed": state.partyIdx === pid ? "true" : "false",
        style: "--pill-color: " + st.color + "; --pill-soft: " + st.soft + ";",
        dataset: { partyIdx: pid }
      }, [
        el("span", { className: "party-swatch", "aria-hidden": "true" }),
        el("span", { textContent: pname }),
        el("span", { className: "party-pill-count tabular", textContent: "(" + tot.counties + " 縣市)" })
      ]);
      btn.addEventListener("click", function () {
        state.partyIdx = pid;
        state.selectedPointVi = -1;
        state.page = 1;
        renderPartyControls();
        refreshAll();
      });
      partyPillsEl.appendChild(btn);
    });

    var tailParties = validPartyIds.filter(function (pid) { return !majorSet[pid]; });
    otherPartySelect.replaceChildren();
    if (tailParties.length > 0) {
      otherPartyWrap.hidden = false;
      otherPartySelect.appendChild(el("option", { value: "", textContent: "請選擇其他政黨（" + tailParties.length + " 黨）" }));
      tailParties.forEach(function (pid) {
        var tot = lookup.partyTotalMap[pid] || { votes: 0, counties: 0 };
        otherPartySelect.appendChild(
          el("option", {
            value: String(pid),
            textContent: parties[pid] + "（" + fmtNum(tot.votes) + " 票 / " + tot.counties + " 縣市）"
          })
        );
      });
      otherPartySelect.value = majorSet[state.partyIdx] ? "" : String(state.partyIdx);
    } else {
      otherPartyWrap.hidden = true;
    }

    updateActivePartyTheme();
  }

  function applyPreset(presetId, updateSort) {
    var preset = PRESETS[presetId];
    if (!preset) return;
    state.presetId = presetId;
    state.isCustom = false;
    state.minShare = preset.minShare;
    state.minDiff = preset.minDiff;
    state.minValid = preset.minValid;
    if (updateSort !== false) {
      state.sortKey = preset.defaultSort.key;
      state.sortDir = preset.defaultSort.dir;
    }
    state.page = 1;
    state.selectedPointVi = -1;

    presetGridEl.querySelectorAll(".preset-card").forEach(function (btn) {
      btn.setAttribute("aria-pressed", btn.dataset.preset === presetId ? "true" : "false");
    });

    syncAllSlidersUI();
    syncSortHeaders();
  }

  // -------------------------------------------------------------------------
  // Filtering, Sorting & KPIs
  // -------------------------------------------------------------------------
  function sortItems(items, key, dir) {
    var factor = dir === "ascending" ? 1 : -1;
    return items.toSorted(function (a, b) {
      if (key === "location") {
        if (a.ci !== b.ci) return factor * (a.ci - b.ci);
        var tCmp = collator.compare(townships[a.ti], townships[b.ti]);
        if (tCmp !== 0) return factor * tCmp;
        return factor * collator.compare(villages[a.vi][2], villages[b.vi][2]);
      }
      var va = 0;
      var vb = 0;
      if (key === "share") {
        va = a.share;
        vb = b.share;
      } else if (key === "excess") {
        va = a.excessPp;
        vb = b.excessPp;
      } else if (key === "lead_votes") {
        va = a.leadVotes;
        vb = b.leadVotes;
      } else if (key === "valid") {
        va = a.valid;
        vb = b.valid;
      }
      if (va !== vb) return factor * (va - vb);
      return b.votes - a.votes;
    });
  }

  function syncSortHeaders() {
    if (!tableEl || !tableEl.tHead || !tableEl.tHead.rows[0]) return;
    var cells = tableEl.tHead.rows[0].cells;
    for (var i = 0; i < cells.length; i += 1) {
      var th = cells[i];
      if (th.dataset.key === state.sortKey) {
        th.setAttribute("aria-sort", state.sortDir);
      } else {
        th.removeAttribute("aria-sort");
      }
    }
  }

  function computeFiltered() {
    var metrics = getPartyMetrics(state.track, state.partyIdx);
    var q = state.searchQuery.trim().toLowerCase();
    var allMatching = [];
    var countyCounts = counties.map(function () { return 0; });

    for (var i = 0; i < metrics.length; i += 1) {
      var m = metrics[i];
      if (!passesStrongholdRule(m, state.presetId, state.minShare, state.minDiff, state.minValid)) {
        continue;
      }
      countyCounts[m.ci] += 1;
      if (state.countyFilter >= 0 && m.ci !== state.countyFilter) continue;
      if (state.townshipFilter >= 0 && m.ti !== state.townshipFilter) continue;
      if (q) {
        var fullName = (counties[m.ci] + townships[m.ti] + villages[m.vi][2]).toLowerCase();
        if (fullName.indexOf(q) === -1) continue;
      }
      allMatching.push(m);
    }

    var sorted = sortItems(allMatching, state.sortKey, state.sortDir);
    state.filteredItems = sorted;
    return { sorted: sorted, countyCounts: countyCounts, metrics: metrics };
  }

  function updateUnnominatedNotice(metrics) {
    if (state.countyFilter < 0) {
      unnominatedBanner.hidden = true;
      unnominatedBanner.textContent = "";
      return;
    }
    var lookup = getTrackLookup(state.track);
    var avg = lookup.countyAvgMap[state.countyFilter][state.partyIdx] || 0;
    if (avg <= 0) {
      unnominatedBanner.hidden = false;
      unnominatedBanner.textContent =
        "本縣市未提名：「" + parties[state.partyIdx] + "」於" + counties[state.countyFilter] +
        "（" + DATA.tracks[state.track].label + "）無候選人參選，全縣市平均得票率為 0%，因此不計入相對倍率與票倉。";
    } else {
      unnominatedBanner.hidden = true;
      unnominatedBanner.textContent = "";
    }
  }

  function updateKpis(sorted) {
    var lookup = getTrackLookup(state.track);
    var partyTot = lookup.partyTotalMap[state.partyIdx] || { votes: 0, counties: 0 };
    var partyName = parties[state.partyIdx];

    kpiCountEl.textContent = fmtNum(sorted.length) + " 里";
    var denom = state.countyFilter >= 0
      ? villages.filter(function (v) { return v[0] === state.countyFilter; }).length
      : villages.length;
    var pctOfScope = denom > 0 ? (sorted.length * 100) / denom : 0;
    kpiCountSubEl.textContent = (state.countyFilter >= 0 ? counties[state.countyFilter] : "全國 7,770 村里") +
      " 中佔 " + pctOfScope.toFixed(1) + "%（" + partyName + "）";

    var sumVotes = 0;
    var topShareItem = null;
    var topLeadItem = null;
    for (var i = 0; i < sorted.length; i += 1) {
      var item = sorted[i];
      sumVotes += item.votes;
      if (!topShareItem || item.share > topShareItem.share) topShareItem = item;
      if (!topLeadItem || item.leadVotes > topLeadItem.leadVotes) topLeadItem = item;
    }

    kpiVotesEl.textContent = fmtNum(sumVotes) + " 票";
    var shareOfParty = partyTot.votes > 0 ? (sumVotes * 100) / partyTot.votes : 0;
    kpiVotesSubEl.textContent = "佔" + partyName + "總得票 " + shareOfParty.toFixed(1) + "%";

    if (topShareItem) {
      kpiTopShareEl.textContent = fmtPct(topShareItem.share);
      kpiTopShareSubEl.textContent = counties[topShareItem.ci] + " " + townships[topShareItem.ti] + " " + villages[topShareItem.vi][2];
    } else {
      kpiTopShareEl.textContent = "—";
      kpiTopShareSubEl.textContent = "目前門檻無符合村里";
    }

    if (topLeadItem) {
      kpiTopLeadEl.textContent = fmtSignedNum(topLeadItem.leadVotes) + " 票";
      kpiTopLeadSubEl.textContent = counties[topLeadItem.ci] + " " + townships[topLeadItem.ti] + " " + villages[topLeadItem.vi][2];
    } else {
      kpiTopLeadEl.textContent = "—";
      kpiTopLeadSubEl.textContent = "目前門檻無符合村里";
    }
  }

  // -------------------------------------------------------------------------
  // SVG Quadrant Distribution Chart & County Horizontal Bar Chart
  // -------------------------------------------------------------------------
  function showPointDetail(m) {
    state.selectedPointVi = m.vi;
    var track = DATA.tracks[state.track];
    var row = track.rows[m.vi];
    var cite = buildCitation(state.track, row);
    var vinfo = villages[m.vi];
    var cands = (state.track === "mayor" && track.county_party_cands && track.county_party_cands[String(m.ci)])
      ? track.county_party_cands[String(m.ci)][String(state.partyIdx)]
      : null;

    quadrantDetailEl.replaceChildren(
      el("div", { className: "detail-head" }, [
        el("strong", null, [
          counties[m.ci] + " " + townships[m.ti] + " ",
          renderNameWithPua(vinfo[2]),
          "（" + vinfo[3] + " 所）"
        ]),
        el("button", {
          type: "button",
          className: "row-inspect-btn",
          textContent: "展開該里政黨體檢",
          onclick: null
        })
      ]),
      el("div", { className: "tabular" }, [
        parties[state.partyIdx] +
          (cands && cands.length ? "（" + cands.join("、") + "）" : "") +
          "：得票 " + fmtNum(m.votes) + " / " + fmtNum(m.valid) + " 票（" + fmtPct(m.share) + "）｜" +
          "縣市平均 " + fmtPct(m.countyAvg) + "（超額 " + fmtSignedPct(m.excessPp) + "）｜" +
          "淨勝第 2 名 " + fmtSignedNum(m.leadVotes) + " 票（" + fmtSignedPct(m.leadPp) + "）"
      ]),
      el("div", { style: "margin-top:0.375rem;" }, makeCitationCell(cite, villages[m.vi][2]))
    );
    var inspectBtn = quadrantDetailEl.querySelector(".row-inspect-btn");
    if (inspectBtn) {
      inspectBtn.addEventListener("click", function () {
        inspectVillage(m.vi, true);
      });
    }
  }

  function renderQuadrantChart(metrics, sorted) {
    quadrantChartEl.replaceChildren();
    var partyName = parties[state.partyIdx];
    var st = getPartyStyle(partyName);

    var points = [];
    if (state.countyFilter >= 0) {
      for (var i = 0; i < metrics.length; i += 1) {
        if (metrics[i].ci === state.countyFilter && metrics[i].votes > 0) {
          points.push(metrics[i]);
        }
      }
      quadrantTitleEl.textContent = counties[state.countyFilter] + "「" + partyName + "」票倉象限分布圖";
      quadrantDescEl.textContent = "顯示該縣市全部 " + fmtNum(points.length) + " 個有得票村里；虛線為目前設定之門檻。";
    } else {
      var nominated = metrics.filter(function (m) { return m.isNominatedInCounty && m.votes > 0; });
      nominated.sort(function (a, b) {
        if (state.presetId === "mega") return b.leadVotes - a.leadVotes;
        if (state.presetId === "relative") return b.excessPp - a.excessPp;
        return b.share - a.share;
      });
      points = nominated.slice(0, 200);
      quadrantTitleEl.textContent = "全國「" + partyName + "」代表村里票倉象限分布圖（前 200 名）";
      quadrantDescEl.textContent = "呈現依目前模式排序之前 200 名村里；點擊右側縣市長條可切換單一縣市完整村里。";
    }

    if (points.length === 0) {
      quadrantChartEl.appendChild(
        el("p", {
          className: "panel-note",
          textContent: state.countyFilter >= 0
            ? "本縣市未提名「" + partyName + "」或無任何得票紀錄。"
            : "目前軌道無「" + partyName + "」得票紀錄。"
        })
      );
      return;
    }

    var matchSet = Object.create(null);
    sorted.forEach(function (item) { matchSet[item.vi] = true; });

    var W = 620;
    var H = 340;
    var padL = 52;
    var padR = 20;
    var padT = 18;
    var padB = 42;
    var innerW = W - padL - padR;
    var innerH = H - padT - padB;

    var maxValid = Math.max(state.minValid + 200, 1000);
    for (var j = 0; j < points.length; j += 1) {
      if (points[j].valid > maxValid) maxValid = points[j].valid;
    }
    maxValid = Math.ceil(maxValid / 500) * 500;

    function xScale(v) { return padL + (Math.min(v, maxValid) / maxValid) * innerW; }
    function yScale(s) { return padT + innerH - (Math.min(100, Math.max(0, s)) / 100) * innerH; }

    var threshX = xScale(state.minValid);
    var threshY = yScale(state.minShare);

    var svg = svgEl("svg", {
      viewBox: "0 0 " + W + " " + H,
      role: "img",
      "aria-label": partyName + " 票倉象限分布圖"
    });

    // Quadrant highlight region (valid >= minValid && share >= minShare)
    svg.appendChild(
      svgEl("rect", {
        x: threshX.toFixed(1),
        y: padT,
        width: Math.max(0, padL + innerW - threshX).toFixed(1),
        height: Math.max(0, threshY - padT).toFixed(1),
        fill: st.soft
      })
    );

    // Y gridlines (0, 25, 50, 75, 100%)
    [0, 25, 50, 75, 100].forEach(function (pct) {
      var gy = yScale(pct);
      svg.appendChild(
        svgEl("line", {
          x1: padL,
          y1: gy.toFixed(1),
          x2: padL + innerW,
          y2: gy.toFixed(1),
          stroke: "var(--border)",
          "stroke-width": 1
        })
      );
      svg.appendChild(
        svgEl("text", {
          x: padL - 8,
          y: (gy + 4).toFixed(1),
          "text-anchor": "end",
          fill: "var(--ink-muted)",
          "font-size": 11
        }, pct + "%")
      );
    });

    // X ticks
    [0, 0.25, 0.5, 0.75, 1].forEach(function (ratio) {
      var xv = Math.round(maxValid * ratio);
      var gx = xScale(xv);
      svg.appendChild(
        svgEl("line", {
          x1: gx.toFixed(1),
          y1: padT,
          x2: gx.toFixed(1),
          y2: padT + innerH,
          stroke: "var(--border)",
          "stroke-width": 1,
          "stroke-opacity": 0.45
        })
      );
      svg.appendChild(
        svgEl("text", {
          x: gx.toFixed(1),
          y: padT + innerH + 18,
          "text-anchor": "middle",
          fill: "var(--ink-muted)",
          "font-size": 11
        }, fmtNum(xv))
      );
    });

    // Threshold dashed crosshairs
    svg.appendChild(
      svgEl("line", {
        x1: threshX.toFixed(1),
        y1: padT,
        x2: threshX.toFixed(1),
        y2: padT + innerH,
        stroke: st.color,
        "stroke-width": 1.75,
        "stroke-dasharray": "5 4"
      })
    );
    svg.appendChild(
      svgEl("line", {
        x1: padL,
        y1: threshY.toFixed(1),
        x2: padL + innerW,
        y2: threshY.toFixed(1),
        stroke: st.color,
        "stroke-width": 1.75,
        "stroke-dasharray": "5 4"
      })
    );

    // Axis titles
    svg.appendChild(
      svgEl("text", {
        x: padL + innerW / 2,
        y: H - 5,
        "text-anchor": "middle",
        fill: "var(--ink-muted)",
        "font-size": 11
      }, "村里總有效票數（票）")
    );

    // Render non-matching points first, matching points on top
    var orderedPts = points.toSorted(function (a, b) {
      var am = matchSet[a.vi] ? 1 : 0;
      var bm = matchSet[b.vi] ? 1 : 0;
      return am - bm;
    });

    orderedPts.forEach(function (m) {
      var isHit = Boolean(matchSet[m.vi]);
      var isSel = m.vi === state.selectedPointVi;
      var cx = xScale(m.valid).toFixed(1);
      var cy = yScale(m.share).toFixed(1);
      var label = counties[m.ci] + townships[m.ti] + villages[m.vi][2] +
        " 得票率 " + m.share.toFixed(1) + "% 有效票 " + fmtNum(m.valid);
      var dot = svgEl("circle", {
        cx: cx,
        cy: cy,
        r: isSel ? 6.5 : isHit ? 4.5 : 3.2,
        fill: isHit ? st.color : "var(--ink-muted)",
        "fill-opacity": isHit ? 0.9 : 0.25,
        stroke: isSel ? "var(--ink)" : isHit ? "var(--surface)" : "none",
        "stroke-width": isSel ? 2 : 1,
        class: "svg-dot",
        tabindex: "0",
        role: "button",
        "aria-label": label
      }, [
        svgEl("title", null, label)
      ]);
      dot.addEventListener("click", function () {
        showPointDetail(m);
        renderQuadrantChart(metrics, sorted);
      });
      dot.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          showPointDetail(m);
          renderQuadrantChart(metrics, sorted);
        }
      });
      svg.appendChild(dot);
    });

    quadrantChartEl.appendChild(svg);
  }

  function renderCountyBarChart(countyCounts) {
    countyBarChartEl.replaceChildren();
    var partyName = parties[state.partyIdx];
    var st = getPartyStyle(partyName);
    var lookup = getTrackLookup(state.track);
    countyBarTitleEl.textContent = "各縣市符合「" + partyName + "」票倉村里數";

    var rows = counties.map(function (c, ci) {
      return {
        ci: ci,
        county: c,
        count: countyCounts[ci],
        nominated: (lookup.countyAvgMap[ci][state.partyIdx] || 0) > 0
      };
    }).filter(function (r) { return r.count > 0 || r.nominated; });

    rows.sort(function (a, b) {
      if (b.count !== a.count) return b.count - a.count;
      return a.ci - b.ci;
    });

    if (rows.length === 0) {
      countyBarChartEl.appendChild(el("p", { className: "panel-note", textContent: "目前無縣市符合條件。" }));
      return;
    }

    var shown = rows.slice(0, 22);
    var maxCount = Math.max(1, shown[0].count);
    var rowH = 22;
    var W = 440;
    var H = shown.length * rowH + 14;
    var labelW = 62;
    var barMaxW = W - labelW - 64;

    var svg = svgEl("svg", {
      viewBox: "0 0 " + W + " " + H,
      role: "img",
      "aria-label": "各縣市符合票倉村里數分布"
    });

    shown.forEach(function (item, idx) {
      var y = idx * rowH + 4;
      var bw = item.count > 0 ? Math.max(3, (item.count / maxCount) * barMaxW) : 0;
      var isSelected = state.countyFilter === item.ci;

      var g = svgEl("g", {
        class: "county-bar-btn",
        tabindex: "0",
        role: "button",
        "aria-pressed": isSelected ? "true" : "false",
        "aria-label": item.county + " " + fmtNum(item.count) + " 個村里"
      });

      g.appendChild(
        svgEl("rect", {
          x: 0,
          y: y,
          width: W,
          height: rowH - 2,
          rx: 4,
          fill: isSelected ? st.soft : "transparent",
          class: "bar-bg"
        })
      );
      g.appendChild(
        svgEl("text", {
          x: labelW - 6,
          y: y + 14,
          "text-anchor": "end",
          fill: isSelected ? "var(--ink)" : "var(--ink-muted)",
          "font-size": 12,
          "font-weight": isSelected ? 700 : 500
        }, item.county)
      );
      g.appendChild(
        svgEl("rect", {
          x: labelW,
          y: y + 3,
          width: barMaxW,
          height: 13,
          rx: 4,
          fill: "var(--surface-muted)"
        })
      );
      if (bw > 0) {
        g.appendChild(
          svgEl("rect", {
            x: labelW,
            y: y + 3,
            width: bw.toFixed(1),
            height: 13,
            rx: 4,
            fill: st.color,
            "fill-opacity": state.countyFilter < 0 || isSelected ? 0.92 : 0.35
          })
        );
      }
      g.appendChild(
        svgEl("text", {
          x: labelW + barMaxW + 8,
          y: y + 14,
          fill: "var(--ink)",
          "font-size": 11.5,
          "font-weight": 700
        }, fmtNum(item.count))
      );

      var toggleCounty = function () {
        state.countyFilter = state.countyFilter === item.ci ? -1 : item.ci;
        state.townshipFilter = -1;
        state.selectedPointVi = -1;
        state.page = 1;
        syncLocationFilters();
        refreshAll();
      };
      g.addEventListener("click", toggleCounty);
      g.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          toggleCounty();
        }
      });
      svg.appendChild(g);
    });

    countyBarChartEl.appendChild(svg);
  }

  // -------------------------------------------------------------------------
  // Village Lookup ("查我家是不是票倉")
  // -------------------------------------------------------------------------
  function populateCountyFilter() {
    countyFilterEl.replaceChildren();
    countyFilterEl.appendChild(el("option", { value: "-1", textContent: "全國 22 縣市" }));
    counties.forEach(function (c, ci) {
      countyFilterEl.appendChild(el("option", { value: String(ci), textContent: c }));
    });
  }

  function syncTownshipFilter() {
    townshipFilterEl.replaceChildren();
    townshipFilterEl.appendChild(el("option", { value: "-1", textContent: "全部行政區" }));
    if (state.countyFilter >= 0) {
      townshipsByCounty[state.countyFilter].forEach(function (ti) {
        townshipFilterEl.appendChild(el("option", { value: String(ti), textContent: townships[ti] }));
      });
      townshipFilterEl.disabled = false;
    } else {
      townshipFilterEl.disabled = true;
    }
    townshipFilterEl.value = String(state.townshipFilter);
  }

  function syncLocationFilters() {
    countyFilterEl.value = String(state.countyFilter);
    syncTownshipFilter();
  }

  function inspectVillage(vi, scrollToSpotlight) {
    state.inspectedVi = vi;
    if (vi < 0 || vi >= villages.length) {
      villageSpotlightEl.hidden = true;
      return;
    }

    var vinfo = villages[vi];
    var ci = vinfo[0];
    var ti = vinfo[1];
    var vname = vinfo[2];
    var track = DATA.tracks[state.track];
    var row = track.rows[vi];
    var valid = row[0];
    var pflat = state.track === "mayor" ? row[4] : row[3];
    var lookup = getTrackLookup(state.track);
    var cite = buildCitation(state.track, row);

    var breakdown = [];
    for (var j = 0; j < pflat.length; j += 2) {
      var pid = pflat[j];
      var pv = pflat[j + 1];
      var share = valid > 0 ? (pv * 100) / valid : 0;
      var cAvg = lookup.countyAvgMap[ci][pid] || 0;
      var excess = share - cAvg;
      var ratio = cAvg > 0 ? share / cAvg : null;
      breakdown.push({ pid: pid, name: parties[pid], votes: pv, share: share, cAvg: cAvg, excess: excess, ratio: ratio });
    }
    breakdown.sort(function (a, b) { return b.votes - a.votes; });

    // Check all 4 presets across all parties in this village
    var hitBadges = [];
    breakdown.forEach(function (b) {
      var m = getPartyMetrics(state.track, b.pid)[vi];
      ["iron", "strong", "relative", "mega"].forEach(function (pidKey) {
        var pr = PRESETS[pidKey];
        if (passesStrongholdRule(m, pidKey, pr.minShare, pr.minDiff, pr.minValid)) {
          hitBadges.push(b.name + "｜" + pr.label);
        }
      });
    });

    // Check current active party + custom sliders
    var activeM = getPartyMetrics(state.track, state.partyIdx)[vi];
    var activePass = passesStrongholdRule(activeM, state.presetId, state.minShare, state.minDiff, state.minValid);

    // Stacked party SVG bar
    var barSvg = svgEl("svg", {
      viewBox: "0 0 600 22",
      role: "img",
      "aria-label": vname + " 各政黨得票比例條"
    });
    var accX = 0;
    breakdown.forEach(function (b) {
      if (valid <= 0 || b.votes <= 0) return;
      var w = (b.votes / valid) * 600;
      var st = getPartyStyle(b.name);
      barSvg.appendChild(
        svgEl("rect", {
          x: accX.toFixed(1),
          y: 2,
          width: Math.max(1.5, w).toFixed(1),
          height: 18,
          fill: st.color
        }, svgEl("title", null, b.name + " " + fmtNum(b.votes) + " 票 (" + fmtPct(b.share) + ")"))
      );
      accX += w;
    });

    var bdRows = breakdown.map(function (b) {
      var st = getPartyStyle(b.name);
      var ratioText = b.ratio !== null ? b.ratio.toFixed(2) + " 倍" : "本縣市未提名";
      return el("tr", null, [
        el("td", null, [
          el("span", {
            className: "party-swatch",
            style: "display:inline-block;margin-inline-end:0.375rem;--pill-color:" + st.color + ";",
            "aria-hidden": "true"
          }),
          b.name
        ]),
        el("td", { className: "num tabular", textContent: fmtNum(b.votes) + " 票" }),
        el("td", { className: "num tabular", textContent: fmtPct(b.share) }),
        el("td", { className: "num tabular", textContent: b.cAvg > 0 ? fmtPct(b.cAvg) : "本縣市未提名" }),
        el("td", { className: "num tabular", textContent: b.cAvg > 0 ? fmtSignedPct(b.excess) : "—" }),
        el("td", { className: "num tabular", textContent: ratioText })
      ]);
    });

    villageSpotlightEl.hidden = false;
    villageSpotlightEl.replaceChildren(
      el("div", { className: "spotlight-top" }, [
        el("h3", { className: "spotlight-name" }, [
          "村里體檢：",
          counties[ci] + " " + townships[ti] + " ",
          renderNameWithPua(vname),
          "（" + track.label + "・總有效票 " + fmtNum(valid) + " 票）"
        ]),
        makeCitationCell(cite, vname)
      ]),
      el("div", { className: "badge-list" }, [
        el("span", {
          className: "verdict-badge" + (activePass ? " verdict-badge-hit" : ""),
          textContent: activePass
            ? "符合目前門檻：" + parties[state.partyIdx] + "（" + PRESETS[state.presetId].label + "）"
            : "未達目前門檻：" + parties[state.partyIdx] + (activeM.isNominatedInCounty ? "" : "（本縣市未提名）")
        }),
        hitBadges.length > 0
          ? hitBadges.map(function (txt) {
              return el("span", { className: "verdict-badge verdict-badge-hit", textContent: "票倉命中：" + txt });
            })
          : el("span", { className: "verdict-badge", textContent: "未命中任一政黨四大票倉標準（屬搖擺或一般村里）" })
      ]),
      el("div", { className: "svg-chart-wrap" }, barSvg),
      el("div", { className: "table-wrap", tabindex: "0", role: "region", "aria-label": vname + " 各政黨得票明細" }, [
        el("table", { className: "data-table" }, [
          el("thead", null, el("tr", null, [
            el("th", { scope: "col", textContent: "政黨" }),
            el("th", { scope: "col", className: "num", textContent: "得票數" }),
            el("th", { scope: "col", className: "num", textContent: "該里得票率" }),
            el("th", { scope: "col", className: "num", textContent: "全縣市平均" }),
            el("th", { scope: "col", className: "num", textContent: "超額百分點" }),
            el("th", { scope: "col", className: "num", textContent: "相對倍率" })
          ])),
          el("tbody", null, bdRows)
        ])
      ])
    );

    if (scrollToSpotlight) {
      villageSpotlightEl.scrollIntoView({ behavior: reduceMotionMql && reduceMotionMql.matches ? "auto" : "smooth", block: "nearest" });
    }
  }

  function findSearchCandidateVillages() {
    var q = state.searchQuery.trim().toLowerCase();
    if (!q) return [];
    var hits = [];
    for (var vi = 0; vi < villages.length; vi += 1) {
      var v = villages[vi];
      if (state.countyFilter >= 0 && v[0] !== state.countyFilter) continue;
      if (state.townshipFilter >= 0 && v[1] !== state.townshipFilter) continue;
      var full = (counties[v[0]] + townships[v[1]] + v[2]).toLowerCase();
      if (full.indexOf(q) !== -1) {
        hits.push(vi);
        if (hits.length >= 12) break;
      }
    }
    return hits;
  }

  function updateSpotlightFromQuery(autoOpenFirst) {
    var hits = findSearchCandidateVillages();
    if (hits.length === 0) {
      if (state.searchQuery.trim()) {
        villageSpotlightEl.hidden = false;
        villageSpotlightEl.replaceChildren(
          el("p", { className: "panel-note", textContent: "找不到符合「" + state.searchQuery.trim() + "」的村里，請檢查縣市篩選或關鍵字。" })
        );
      } else if (state.inspectedVi < 0) {
        villageSpotlightEl.hidden = true;
      }
      return;
    }

    if (autoOpenFirst || hits.length === 1) {
      inspectVillage(hits[0], false);
      if (hits.length > 1) {
        var pickerBar = el("div", { className: "spotlight-matches" }, [
          el("span", { className: "select-label", textContent: "其他同名／相近村里：" }),
          hits.slice(0, 8).map(function (vi) {
            var v = villages[vi];
            return el("button", {
              type: "button",
              className: "mini-pick-btn",
              "aria-pressed": state.inspectedVi === vi ? "true" : "false",
              textContent: counties[v[0]] + townships[v[1]] + v[2],
              onclick: function () { inspectVillage(vi, false); }
            });
          })
        ]);
        villageSpotlightEl.appendChild(pickerBar);
      }
    }
  }

  // -------------------------------------------------------------------------
  // Table Rendering & In-Place Sortable Table Engine
  // -------------------------------------------------------------------------
  function buildTableRow(m, rankNum) {
    var vinfo = villages[m.vi];
    var track = DATA.tracks[state.track];
    var cite = buildCitation(state.track, track.rows[m.vi]);
    var locDisplay = counties[m.ci] + " " + townships[m.ti] + " " + vinfo[2];

    var tr = el("tr", { dataset: { vi: m.vi } }, [
      el("td", { className: "tabular", textContent: String(rankNum) }),
      el("td", { dataset: { value: locDisplay } }, [
        el("span", null, [
          counties[m.ci] + " " + townships[m.ti] + " ",
          el("strong", null, renderNameWithPua(vinfo[2]))
        ]),
        el("button", {
          type: "button",
          className: "row-inspect-btn",
          textContent: "看結構",
          onclick: function () { inspectVillage(m.vi, true); }
        })
      ]),
      el("td", { className: "num tabular", dataset: { value: m.share.toFixed(6) } }, [
        el("strong", null, fmtPct(m.share)),
        "（" + fmtNum(m.votes) + " 票）"
      ]),
      el("td", {
        className: "num tabular",
        dataset: { value: m.excessPp.toFixed(6) },
        textContent: fmtSignedPct(m.excessPp)
      }),
      el("td", {
        className: "num tabular",
        dataset: { value: m.leadVotes },
        textContent: fmtSignedNum(m.leadVotes) + " 票"
      }),
      el("td", {
        className: "num tabular",
        dataset: { value: m.valid },
        textContent: fmtNum(m.valid)
      }),
      el("td", null, makeCitationCell(cite, vinfo[2]))
    ]);
    return tr;
  }

  function renderTablePage(sorted) {
    var total = sorted.length;
    var totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (state.page > totalPages) state.page = totalPages;
    if (state.page < 1) state.page = 1;

    var start = (state.page - 1) * PAGE_SIZE;
    var pageItems = sorted.slice(start, start + PAGE_SIZE);

    tableCountSummaryEl.textContent = "共 " + fmtNum(total) + " 個符合村里（顯示第 " +
      (total === 0 ? 0 : start + 1) + "–" + (start + pageItems.length) + " 筆）";

    if (state.countyFilter >= 0) {
      activeFilterChipEl.hidden = false;
      activeFilterChipEl.textContent = "已篩選：" + counties[state.countyFilter] +
        (state.townshipFilter >= 0 ? " " + townships[state.townshipFilter] : "");
    } else {
      activeFilterChipEl.hidden = true;
    }

    pageIndicatorEl.textContent = "第 " + state.page + " / " + totalPages + " 頁";
    prevPageBtn.disabled = state.page <= 1;
    nextPageBtn.disabled = state.page >= totalPages;

    tbodyEl.replaceChildren();
    if (pageItems.length === 0) {
      tbodyEl.appendChild(
        el("tr", null, el("td", {
          colSpan: 7,
          className: "panel-note",
          textContent: "目前門檻條件下沒有符合的村里，可嘗試調低得票率或有效票門檻。"
        }))
      );
      return;
    }

    var frag = document.createDocumentFragment();
    pageItems.forEach(function (m, idx) {
      frag.appendChild(buildTableRow(m, start + idx + 1));
    });
    tbodyEl.appendChild(frag);
  }

  function reorderRowsInPlace(orderedRows) {
    var useMoveBefore = "moveBefore" in Element.prototype;
    for (var i = 0; i < orderedRows.length; i += 1) {
      if (useMoveBefore) {
        tbodyEl.moveBefore(orderedRows[i], null);
      } else {
        tbodyEl.append(orderedRows[i]);
      }
      if (orderedRows[i].cells[0]) {
        orderedRows[i].cells[0].textContent = String(i + 1);
      }
    }
  }

  function handleSortCommand(button) {
    var th = button.closest("th");
    if (!th || !th.dataset.key) return;
    var key = th.dataset.key;
    var nextDir = (state.sortKey === key && state.sortDir === "descending") ? "ascending" :
      (state.sortKey === key && state.sortDir === "ascending") ? "descending" :
      (th.dataset.type === "text" ? "ascending" : "descending");

    state.sortKey = key;
    state.sortDir = nextDir;
    syncSortHeaders();

    if (state.filteredItems.length <= PAGE_SIZE && tbodyEl.rows.length === state.filteredItems.length && tbodyEl.rows.length > 0) {
      // Single-page fast path: reorder existing DOM rows directly with moveBefore
      var factor = nextDir === "ascending" ? 1 : -1;
      var colIdx = th.cellIndex;
      var colType = th.dataset.type;
      var currentRows = Array.from(tbodyEl.rows);
      var orderedRows = currentRows.toSorted(function (a, b) {
        var va = a.cells[colIdx].dataset.value || a.cells[colIdx].textContent.trim();
        var vb = b.cells[colIdx].dataset.value || b.cells[colIdx].textContent.trim();
        return factor * (colType === "number" ? Number(va) - Number(vb) : collator.compare(va, vb));
      });
      reorderRowsInPlace(orderedRows);
    } else {
      state.filteredItems = sortItems(state.filteredItems, state.sortKey, state.sortDir);
      state.page = 1;
      renderTablePage(state.filteredItems);
    }

    if (sortStatusEl) {
      sortStatusEl.textContent = "已依「" + button.textContent.trim() + "」" +
        (nextDir === "ascending" ? "由小到大" : "由大到小") + "排序，共 " + fmtNum(state.filteredItems.length) + " 筆。";
    }
  }

  function setupSortableTable() {
    tableEl.addEventListener("command", function (event) {
      if (event.command === "--sort") {
        handleSortCommand(event.source);
      }
    });

    if (!("commandForElement" in HTMLButtonElement.prototype)) {
      tableEl.tHead.querySelectorAll('button[command="--sort"]').forEach(function (btn) {
        btn.addEventListener("click", function () {
          handleSortCommand(btn);
        });
      });
    }
  }

  // -------------------------------------------------------------------------
  // CSV Export (UTF-8 BOM)
  // -------------------------------------------------------------------------
  function csvCell(val) {
    var s = String(val == null ? "" : val);
    if (/[",\r\n]/.test(s)) {
      return '"' + s.replace(/"/g, '""') + '"';
    }
    return s;
  }

  function exportFilteredCsv() {
    var rows = state.filteredItems;
    if (!rows.length) return;
    var track = DATA.tracks[state.track];
    var partyName = parties[state.partyIdx];
    var header = ["名次", "軌道", "政黨", "縣市", "行政區", "村里", "得票數", "村里總有效票", "得票率(%)", "全縣市平均(%)", "超額百分點(%)", "淨勝第2名票數", "領先百分點(%)", "出處"];
    var lines = [header.map(csvCell).join(",")];

    rows.forEach(function (m, idx) {
      var v = villages[m.vi];
      var cite = buildCitation(state.track, track.rows[m.vi]);
      lines.push([
        idx + 1,
        track.label,
        partyName,
        counties[m.ci],
        townships[m.ti],
        v[2],
        m.votes,
        m.valid,
        m.share.toFixed(2),
        m.countyAvg.toFixed(2),
        m.excessPp.toFixed(2),
        m.leadVotes,
        m.leadPp.toFixed(2),
        cite
      ].map(csvCell).join(","));
    });

    var blob = new Blob(["\uFEFF" + lines.join("\r\n")], { type: "text/csv;charset=utf-8;" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "115選舉票倉_" + track.label + "_" + partyName + "_" + PRESETS[state.presetId].label + ".csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  // -------------------------------------------------------------------------
  // Refresh Pipeline & Event Wiring
  // -------------------------------------------------------------------------
  var rafPending = false;
  function scheduleRefresh() {
    if (rafPending) return;
    rafPending = true;
    requestAnimationFrame(function () {
      rafPending = false;
      refreshAll();
    });
  }

  function refreshAll() {
    var res = computeFiltered();
    updateUnnominatedNotice(res.metrics);
    updateKpis(res.sorted);
    renderQuadrantChart(res.metrics, res.sorted);
    renderCountyBarChart(res.countyCounts);
    renderTablePage(res.sorted);
    if (state.inspectedVi >= 0) {
      inspectVillage(state.inspectedVi, false);
    }
    if (filterStatusEl) {
      filterStatusEl.textContent = "目前顯示 " + fmtNum(res.sorted.length) + " 個符合條件村里。";
    }
  }

  function wireEvents() {
    trackMayorBtn.addEventListener("click", function () {
      if (state.track === "mayor") return;
      state.track = "mayor";
      state.selectedPointVi = -1;
      state.page = 1;
      renderTrackControls();
      renderPartyControls();
      refreshAll();
    });

    trackCouncilorBtn.addEventListener("click", function () {
      if (state.track === "councilor") return;
      state.track = "councilor";
      state.selectedPointVi = -1;
      state.page = 1;
      renderTrackControls();
      renderPartyControls();
      refreshAll();
    });

    otherPartySelect.addEventListener("change", function () {
      if (!otherPartySelect.value) return;
      state.partyIdx = Number(otherPartySelect.value);
      state.selectedPointVi = -1;
      state.page = 1;
      renderPartyControls();
      refreshAll();
    });

    presetGridEl.querySelectorAll(".preset-card").forEach(function (btn) {
      btn.addEventListener("click", function () {
        applyPreset(btn.dataset.preset, true);
        refreshAll();
      });
    });

    function onSliderInput() {
      state.isCustom = true;
      state.minShare = Number(sliderShare.value);
      state.minDiff = Number(sliderDiff.value);
      state.minValid = Number(sliderValid.value);
      state.page = 1;
      syncAllSlidersUI();
      scheduleRefresh();
    }

    sliderShare.addEventListener("input", onSliderInput);
    sliderDiff.addEventListener("input", onSliderInput);
    sliderValid.addEventListener("input", onSliderInput);

    resetPresetBtn.addEventListener("click", function () {
      applyPreset(state.presetId, true);
      refreshAll();
    });

    countyFilterEl.addEventListener("change", function () {
      state.countyFilter = Number(countyFilterEl.value);
      state.townshipFilter = -1;
      state.selectedPointVi = -1;
      state.page = 1;
      syncTownshipFilter();
      refreshAll();
    });

    townshipFilterEl.addEventListener("change", function () {
      state.townshipFilter = Number(townshipFilterEl.value);
      state.page = 1;
      refreshAll();
    });

    villageSearchEl.addEventListener("keydown", function (event) {
      if (event.key === "Enter") {
        event.preventDefault();
        if (event.isComposing || event.keyCode === 229) return;
        state.searchQuery = villageSearchEl.value;
        state.page = 1;
        refreshAll();
        updateSpotlightFromQuery(true);
      }
    });

    lookupForm.addEventListener("submit", function (event) {
      event.preventDefault();
      state.searchQuery = villageSearchEl.value;
      state.page = 1;
      refreshAll();
      updateSpotlightFromQuery(true);
    });

    clearSearchBtn.addEventListener("click", function () {
      state.countyFilter = -1;
      state.townshipFilter = -1;
      state.searchQuery = "";
      state.inspectedVi = -1;
      state.selectedPointVi = -1;
      state.page = 1;
      villageSearchEl.value = "";
      villageSpotlightEl.hidden = true;
      syncLocationFilters();
      refreshAll();
    });

    prevPageBtn.addEventListener("click", function () {
      if (state.page > 1) {
        state.page -= 1;
        renderTablePage(state.filteredItems);
      }
    });

    nextPageBtn.addEventListener("click", function () {
      var totalPages = Math.max(1, Math.ceil(state.filteredItems.length / PAGE_SIZE));
      if (state.page < totalPages) {
        state.page += 1;
        renderTablePage(state.filteredItems);
      }
    });

    exportCsvBtn.addEventListener("click", exportFilteredCsv);
  }

  function init() {
    if (heroMetaEl && DATA.meta) {
      heroMetaEl.textContent = "資料基準：" + DATA.meta.generated_at + "｜涵蓋 " +
        fmtNum(DATA.meta.village_count) + " 村里、" + fmtNum(DATA.meta.station_count) +
        " 投開票所、" + DATA.meta.file_count + " 檔（xlrd 回查 " +
        fmtNum(DATA.meta.verified_rows) + " 筆 100% 吻合）";
    }

    setupThemeToggle();
    setupResponsiveNav();
    setupScrollEnhancements();
    setupDialogFallbacks();
    setupCopyEngine();
    setupSortableTable();

    populateCountyFilter();
    syncLocationFilters();
    renderTrackControls();
    renderPartyControls();
    applyPreset("iron", true);
    wireEvents();
    refreshAll();
  }

  init();
})();
