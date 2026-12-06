(function () {
  "use strict";

  var DATA = window.ELECTION_REPORT_DATA;
  if (!DATA) {
    document.getElementById("hero-lead").textContent =
      "無法載入 report_data.js，請確認該檔案與 index.html 位於同一資料夾。";
    return;
  }

  var RISK_ORDER = {
    "明確錯誤": 0,
    "高度可疑": 1,
    "可留意（跨選舉落差）": 2,
    "跨選舉缺漏（可能因停辦或重選）": 3,
    "可留意（可能是巧合）": 4
  };

  var RISK_BADGE_MAP = {
    "明確錯誤": "badge-err",
    "高度可疑": "badge-warn",
    "可留意（跨選舉落差）": "badge-note",
    "跨選舉缺漏（可能因停辦或重選）": "badge-note",
    "可留意（可能是巧合）": "badge-ok"
  };

  var VERDICT_BADGE_MAP = {
    error: "badge-err",
    warn: "badge-warn",
    ok: "badge-ok"
  };

  var SORT_LABEL_MAP = {
    category: "選舉類別",
    county: "縣市",
    station_id: "所號",
    risk_level: "風險等級",
    anomaly_type: "異常類型"
  };

  var SIX_CITIES = { "臺北市": 1, "新北市": 1, "桃園市": 1, "臺中市": 1, "臺南市": 1, "高雄市": 1 };
  var collator = new Intl.Collator("zh-Hant", { numeric: true, sensitivity: "base" });

  var state = {
    scope: "all",
    selectedCounty: "ALL_TIES",
    activeTab: "recon",
    search: "",
    category: "",
    county: "",
    risk: "",
    anomalyType: "",
    sortKey: "risk_level",
    sortDir: "asc",
    page: 1,
    pageSize: 20
  };

  function escapeHtml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtNum(n) {
    return Number(n || 0).toLocaleString("zh-Hant-TW");
  }

  function renderThemeToggle() {
    var meta = document.querySelector('meta[name="color-scheme"]');
    var btn = document.getElementById("theme-toggle");
    var lbl = document.getElementById("theme-label");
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

    if (mql.addEventListener) {
      mql.addEventListener("change", syncNavMode);
    }
    syncNavMode();
  }

  function renderOverview() {
    var m = DATA.meta;
    document.getElementById("hero-meta").textContent =
      "資料範圍：115 年九合一選舉 · " + m.total_categories + " 大類 · " + m.total_files + " 個中選會原始明細檔";
    document.getElementById("hero-lead").textContent =
      "全面核對全國 " + fmtNum(m.total_station_records) + " 所次開票紀錄，已排除 " +
      fmtNum(m.small_sample_records) + " 所次未滿 50 票的極小型投開票所，彙整 " +
      fmtNum(m.normal_anomaly_count) + " 筆供人工抽查項目。";
    document.getElementById("footer-generated").textContent = "資料產出時間：" + m.generated_at;

    document.getElementById("kpi-stations").textContent = fmtNum(m.total_station_records);
    document.getElementById("kpi-acct").textContent = fmtNum(m.accounting_error_count) + " 筆";
    document.getElementById("kpi-recon").textContent = fmtNum(m.recon_diff_district_count) + " 處";
    document.getElementById("kpi-recon-sub").textContent =
      "共 " + fmtNum(m.recon_diff_item_count) + " 項明細與官方總表差額";
    document.getElementById("kpi-ties").textContent = fmtNum(m.mayor_tie_total) + " 所";

    var tbody = document.getElementById("health-tbody");
    tbody.innerHTML = DATA.health_summary.map(function (row) {
      var badgeCls = VERDICT_BADGE_MAP[row.verdict_level] || "badge-note";
      var reconCls = row.recon_issue_count > 0 ? "badge-warn" : "badge-ok";
      return (
        "<tr>" +
        "<td><strong>" + escapeHtml(row.category) + "</strong></td>" +
        "<td class=\"num\">" + fmtNum(row.files) + "</td>" +
        "<td class=\"num\">" + fmtNum(row.stations) + "</td>" +
        "<td><span class=\"badge " + reconCls + "\">" + escapeHtml(row.recon_status) + "</span></td>" +
        "<td class=\"num\">" + fmtNum(row.accounting_errors) + "</td>" +
        "<td class=\"num\">" + fmtNum(row.major_zero_votes) + "</td>" +
        "<td class=\"num\">" + fmtNum(row.dup3_count) + "</td>" +
        "<td class=\"num\">" + fmtNum(row.tie_count) + "</td>" +
        "<td><span class=\"badge " + badgeCls + "\">" + escapeHtml(row.verdict) + "</span></td>" +
        "</tr>"
      );
    }).join("");
  }

  function getScopedMayorRows() {
    var all = DATA.mayor_ties_summary;
    if (state.scope === "six") {
      return all.filter(function (r) { return Boolean(SIX_CITIES[r.county]); });
    }
    if (state.scope === "sixteen") {
      return all.filter(function (r) { return !SIX_CITIES[r.county]; });
    }
    return all;
  }

  function renderMayorSection() {
    var rows = getScopedMayorRows();
    var abnormalCount = rows.filter(function (r) {
      return r.verdict !== "無平手" && r.verdict !== "符合正常巧合";
    }).length;
    var sumText = abnormalCount === 0
      ? "目前檢視範圍內各縣市的實際平手所數，全數落在自然機率巧合範圍內（無明顯偏高縣市）。"
      : "目前檢視範圍內有 " + abnormalCount + " 個縣市的平手所數略高於自然機率預期，可點選下方長條圖列檢視明細。";
    document.getElementById("mayor-ties-summary-text").textContent = sumText;

    var maxVal = rows.reduce(function (acc, r) {
      return Math.max(acc, r.actual_ties, r.expected_ties);
    }, 1);
    var axisMax = Math.max(4, Math.ceil(maxVal * 1.18));

    var leftPad = 86;
    var rightPad = 155;
    var topPad = 24;
    var rowH = 32;
    var chartW = 760;
    var plotW = chartW - leftPad - rightPad;
    var chartH = topPad + rows.length * rowH + 22;

    var ticks = [0, Math.round(axisMax / 2), axisMax];
    var gridSvg = ticks.map(function (t) {
      var x = leftPad + (t / axisMax) * plotW;
      return (
        "<line x1=\"" + x + "\" y1=\"" + (topPad - 6) + "\" x2=\"" + x + "\" y2=\"" + (chartH - 18) + "\" stroke=\"var(--border)\" stroke-dasharray=\"3 3\" />" +
        "<text x=\"" + x + "\" y=\"14\" text-anchor=\"middle\" fill=\"var(--ink-muted)\" font-size=\"11\">" + t + " 所</text>"
      );
    }).join("");

    var rowsSvg = rows.map(function (r, idx) {
      var y = topPad + idx * rowH;
      var wAct = Math.max(r.actual_ties > 0 ? 3 : 0, (r.actual_ties / axisMax) * plotW);
      var wExp = Math.max(r.expected_ties > 0 ? 2 : 0, (r.expected_ties / axisMax) * plotW);
      var isSel = state.selectedCounty === r.county;
      var verdictShort = r.verdict === "無平手" ? "無平手" : r.verdict;
      return (
        "<g class=\"chart-row" + (isSel ? " is-selected" : "") + "\" data-county=\"" + escapeHtml(r.county) + "\" tabindex=\"0\" role=\"button\" aria-pressed=\"" + (isSel ? "true" : "false") + "\" aria-label=\"" + escapeHtml(r.county + " 實際 " + r.actual_ties + " 所，預期 " + r.expected_ties.toFixed(1) + " 所，" + verdictShort) + "\">" +
        "<rect class=\"chart-row-bg\" x=\"0\" y=\"" + y + "\" width=\"" + chartW + "\" height=\"" + (rowH - 2) + "\" rx=\"5\" fill=\"transparent\" />" +
        "<text x=\"" + (leftPad - 10) + "\" y=\"" + (y + 18) + "\" text-anchor=\"end\" fill=\"var(--ink)\" font-size=\"12.5\" font-weight=\"600\">" + escapeHtml(r.county) + "</text>" +
        "<rect x=\"" + leftPad + "\" y=\"" + (y + 4) + "\" width=\"" + wAct.toFixed(1) + "\" height=\"10\" rx=\"2\" fill=\"var(--chart-actual)\" />" +
        "<rect x=\"" + leftPad + "\" y=\"" + (y + 16) + "\" width=\"" + wExp.toFixed(1) + "\" height=\"8\" rx=\"2\" fill=\"var(--chart-expected)\" />" +
        "<text x=\"" + (leftPad + Math.max(wAct, wExp) + 8) + "\" y=\"" + (y + 18) + "\" fill=\"var(--ink-muted)\" font-size=\"11.5\">實際 " + r.actual_ties + " / 預期 " + r.expected_ties.toFixed(1) + " · " + escapeHtml(verdictShort) + "</text>" +
        "</g>"
      );
    }).join("");

    var chartWrap = document.getElementById("mayor-chart-wrap");
    chartWrap.innerHTML =
      "<svg viewBox=\"0 0 " + chartW + " " + chartH + "\" width=\"100%\" style=\"min-width:560px;height:auto;display:block;\" role=\"group\" aria-label=\"22縣市長實際平手所數與自然預期平手數互動長條圖\">" +
      gridSvg + rowsSvg + "</svg>";

    chartWrap.querySelectorAll(".chart-row").forEach(function (g) {
      function selectFn() {
        state.selectedCounty = g.getAttribute("data-county");
        renderMayorSection();
      }
      g.addEventListener("click", selectFn);
      g.addEventListener("keydown", function (e) {
        if (e.key === "Enter") {
          selectFn();
        } else if (e.key === " ") {
          e.preventDefault();
        }
      });
      g.addEventListener("keyup", function (e) {
        if (e.key === " ") {
          selectFn();
        }
      });
    });

    var withTies = rows.filter(function (r) { return r.actual_ties > 0; });
    var pillsEl = document.getElementById("county-pills");
    var pillsHtml =
      "<button type=\"button\" class=\"pill-btn" + (state.selectedCounty === "ALL_TIES" ? " is-active" : "") + "\" data-county=\"ALL_TIES\">全部有平手縣市 (" + withTies.length + ")</button>" +
      withTies.map(function (r) {
        return "<button type=\"button\" class=\"pill-btn" + (state.selectedCounty === r.county ? " is-active" : "") + "\" data-county=\"" + escapeHtml(r.county) + "\">" + escapeHtml(r.county) + " (" + r.actual_ties + ")</button>";
      }).join("");
    pillsEl.innerHTML = pillsHtml;

    pillsEl.querySelectorAll(".pill-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.selectedCounty = btn.getAttribute("data-county");
        renderMayorSection();
      });
    });

    var scopedSet = {};
    rows.forEach(function (r) { scopedSet[r.county] = true; });
    var details = DATA.mayor_ties_details.filter(function (d) {
      if (!scopedSet[d.county]) return false;
      if (state.selectedCounty === "ALL_TIES") return true;
      return d.county === state.selectedCounty;
    });

    var sub = document.getElementById("mayor-detail-subtitle");
    sub.textContent = (state.selectedCounty === "ALL_TIES" ? "顯示目前範圍全部平手個案" : state.selectedCounty + " 平手個案") + "，共 " + details.length + " 所。";

    var detailTbody = document.getElementById("mayor-detail-tbody");
    if (!details.length) {
      detailTbody.innerHTML = "<tr><td colspan=\"8\">此篩選條件下無同所平手投開票所。</td></tr>";
      return;
    }
    detailTbody.innerHTML = details.map(function (d) {
      return (
        "<tr>" +
        "<td><strong>" + escapeHtml(d.county) + "</strong></td>" +
        "<td>" + escapeHtml(d.township) + "</td>" +
        "<td>" + escapeHtml(d.village) + "</td>" +
        "<td class=\"num\">" + escapeHtml(d.station_id) + "</td>" +
        "<td>" + escapeHtml(d.actual_val) + "</td>" +
        "<td><span class=\"mono-tag\">" + escapeHtml(d.source_file) + "</span><span class=\"sub-meta\">工作表：" + escapeHtml(d.sheet_name) + "</span></td>" +
        "<td class=\"num\"><span class=\"mono-tag\">" + escapeHtml(d.excel_row) + "</span></td>" +
        "<td>" + escapeHtml(d.plain_desc) + "</td>" +
        "</tr>"
      );
    }).join("");
  }

  function renderHighlights() {
    var recon = DATA.recon_discrepancies;
    var gaps = DATA.cross_election_gaps;
    var missing = DATA.cross_election_missing;
    var top15 = DATA.top15;

    document.getElementById("badge-recon").textContent = String(recon.length);
    document.getElementById("badge-cross").textContent = String(gaps.length + missing.length);
    document.getElementById("badge-top15").textContent = String(top15.length);

    document.getElementById("recon-tbody").innerHTML = recon.length
      ? recon.map(function (r) {
          var diffStr = (r.diff > 0 ? "+" : "") + fmtNum(r.diff);
          return (
            "<tr>" +
            "<td>" + escapeHtml(r.category) + "</td>" +
            "<td><strong>" + escapeHtml(r.county) + "</strong></td>" +
            "<td>" + escapeHtml(r.district) + "</td>" +
            "<td>" + escapeHtml(r.candidate_or_item) + "</td>" +
            "<td class=\"num\">" + fmtNum(r.parsed_votes) + "</td>" +
            "<td class=\"num\">" + fmtNum(r.official_votes) + "</td>" +
            "<td class=\"num\"><strong>" + escapeHtml(diffStr) + "</strong></td>" +
            "<td><span class=\"mono-tag\">" + escapeHtml(r.ref_source) + "</span><span class=\"sub-meta\">明細：" + escapeHtml(r.source_file) + "</span></td>" +
            "</tr>"
          );
        }).join("")
      : "<tr><td colspan=\"8\">所有類別 100% 吻合，無官方清冊差異。</td></tr>";

    document.getElementById("cross-gap-tbody").innerHTML = gaps.length
      ? gaps.map(function (r) {
          return (
            "<tr>" +
            "<td><strong>" + escapeHtml(r.county) + "</strong></td>" +
            "<td>" + escapeHtml(r.township) + "</td>" +
            "<td>" + escapeHtml(r.village) + "</td>" +
            "<td class=\"num\">" + escapeHtml(r.station_id) + "</td>" +
            "<td>" + escapeHtml(r.actual_val) + "</td>" +
            "<td>" + escapeHtml(r.baseline_val) + "</td>" +
            "<td><span class=\"mono-tag\">" + escapeHtml(r.source_file) + "</span><span class=\"sub-meta\">" + escapeHtml(r.sheet_name) + " · 列 " + escapeHtml(r.excel_row) + "</span></td>" +
            "<td>" + escapeHtml(r.plain_desc) + "</td>" +
            "</tr>"
          );
        }).join("")
      : "<tr><td colspan=\"8\">無跨選舉投票數落差過大之個案。</td></tr>";

    document.getElementById("cross-missing-tbody").innerHTML = missing.length
      ? missing.map(function (r) {
          return (
            "<tr>" +
            "<td><strong>" + escapeHtml(r.county) + "</strong></td>" +
            "<td>" + escapeHtml(r.township) + "</td>" +
            "<td>" + escapeHtml(r.village) + "</td>" +
            "<td class=\"num\">" + escapeHtml(r.station_id) + "</td>" +
            "<td><span class=\"badge badge-note\">" + escapeHtml(r.actual_val) + "</span></td>" +
            "<td>" + escapeHtml(r.baseline_val) + "</td>" +
            "<td><span class=\"mono-tag\">" + escapeHtml(r.source_file) + "</span><span class=\"sub-meta\">" + escapeHtml(r.sheet_name) + " · 列 " + escapeHtml(r.excel_row) + "</span></td>" +
            "<td>" + escapeHtml(r.plain_desc) + "</td>" +
            "</tr>"
          );
        }).join("")
      : "<tr><td colspan=\"8\">無跨選舉缺漏個案。</td></tr>";

    document.getElementById("top15-tbody").innerHTML = top15.map(function (r) {
      var badgeCls = RISK_BADGE_MAP[r.risk_level] || "badge-note";
      return (
        "<tr>" +
        "<td>" + escapeHtml(r.category) + "</td>" +
        "<td><strong>" + escapeHtml(r.county) + "</strong></td>" +
        "<td>" + escapeHtml(r.township) + "</td>" +
        "<td>" + escapeHtml(r.village) + "</td>" +
        "<td class=\"num\">" + escapeHtml(r.station_id) + "</td>" +
        "<td><span class=\"badge " + badgeCls + "\">" + escapeHtml(r.anomaly_type) + "</span></td>" +
        "<td><span class=\"mono-tag\">" + escapeHtml(r.source_file) + "</span><span class=\"sub-meta\">工作表：" + escapeHtml(r.sheet_name) + "</span></td>" +
        "<td class=\"num\"><span class=\"mono-tag\">" + escapeHtml(r.excel_row) + "</span></td>" +
        "<td>" + escapeHtml(r.plain_desc) + "</td>" +
        "</tr>"
      );
    }).join("");
  }

  function switchTab(tabName, shouldFocus) {
    state.activeTab = tabName;
    var tabs = Array.prototype.slice.call(document.querySelectorAll(".tab-btn"));
    tabs.forEach(function (btn) {
      var active = btn.getAttribute("data-tab") === tabName;
      btn.setAttribute("aria-selected", active ? "true" : "false");
      btn.setAttribute("tabindex", active ? "0" : "-1");
      if (active) {
        if (btn.scrollIntoView) {
          btn.scrollIntoView({ block: "nearest", inline: "nearest" });
        }
        if (shouldFocus) {
          btn.focus();
        }
      }
    });
    document.querySelectorAll(".tab-panel").forEach(function (panel) {
      var active = panel.id === "panel-" + tabName;
      if (active) {
        panel.removeAttribute("hidden");
        panel.setAttribute("tabindex", "0");
      } else {
        panel.setAttribute("hidden", "until-found");
        panel.removeAttribute("tabindex");
      }
    });
  }

  function populateSelectOptions() {
    var opts = DATA.filter_options;
    function fill(id, items, defaultLabel) {
      var sel = document.getElementById(id);
      sel.innerHTML = "<option value=\"\">" + defaultLabel + "</option>" +
        items.map(function (item) {
          return "<option value=\"" + escapeHtml(item) + "\">" + escapeHtml(item) + "</option>";
        }).join("");
    }
    fill("filter-category", opts.categories, "全部選舉類別");
    fill("filter-county", opts.counties, "全部縣市");
    fill("filter-risk", opts.risk_levels, "全部風險等級");
    fill("filter-type", opts.anomaly_types, "全部異常類型");
  }

  function getFilteredAnomalies() {
    var q = state.search.trim().toLowerCase();
    var filtered = DATA.all_anomalies.filter(function (r) {
      if (state.category && r.category !== state.category) return false;
      if (state.county && r.county !== state.county) return false;
      if (state.risk && r.risk_level !== state.risk) return false;
      if (state.anomalyType && r.anomaly_type !== state.anomalyType) return false;
      if (q) {
        var hay = (
          r.category + " " + r.county + " " + r.township + " " + r.village + " " +
          r.district + " " + r.station_id + " " + r.actual_val + " " +
          r.source_file + " " + r.plain_desc
        ).toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });

    var key = state.sortKey;
    var dir = state.sortDir === "desc" ? -1 : 1;
    filtered.sort(function (a, b) {
      var cmp = 0;
      if (key === "risk_level") {
        cmp = (RISK_ORDER[a.risk_level] ?? 99) - (RISK_ORDER[b.risk_level] ?? 99);
      } else if (key === "station_id" || key === "excel_row") {
        var na = Number(a[key]);
        var nb = Number(b[key]);
        cmp = (!isNaN(na) && !isNaN(nb)) ? (na - nb) : collator.compare(String(a[key]), String(b[key]));
      } else {
        cmp = collator.compare(String(a[key] || ""), String(b[key] || ""));
      }
      if (cmp !== 0) return cmp * dir;
      return collator.compare(String(a.county || ""), String(b.county || ""));
    });

    return filtered;
  }

  function renderExplorer(announceSort) {
    var filtered = getFilteredAnomalies();
    var total = filtered.length;
    var totalPages = Math.max(1, Math.ceil(total / state.pageSize));
    if (state.page > totalPages) state.page = totalPages;

    var start = (state.page - 1) * state.pageSize;
    var slice = filtered.slice(start, start + state.pageSize);

    document.getElementById("explorer-count").textContent = "符合條件共 " + fmtNum(total) + " 筆";
    document.getElementById("page-info").textContent = "第 " + state.page + " / " + totalPages + " 頁";
    document.getElementById("prev-page").disabled = state.page <= 1;
    document.getElementById("next-page").disabled = state.page >= totalPages;

    var explorerTable = document.getElementById("explorer-table");
    explorerTable.querySelectorAll("thead th").forEach(function (th) {
      th.removeAttribute("aria-sort");
    });
    document.querySelectorAll(".sort-btn").forEach(function (btn) {
      var k = btn.getAttribute("data-sort");
      var ind = btn.querySelector(".sort-ind");
      if (k === state.sortKey) {
        ind.textContent = state.sortDir === "asc" ? "▲" : "▼";
        var parentTh = btn.closest("th");
        if (parentTh) {
          parentTh.setAttribute("aria-sort", state.sortDir === "asc" ? "ascending" : "descending");
        }
      } else {
        ind.textContent = "";
      }
    });

    if (announceSort) {
      var statusEl = document.getElementById("explorer-status");
      var dirLabel = state.sortDir === "asc" ? "遞增" : "遞減";
      statusEl.textContent = "已依" + (SORT_LABEL_MAP[state.sortKey] || state.sortKey) + dirLabel + "排序，共 " + fmtNum(total) + " 筆";
    }

    var tbody = document.getElementById("explorer-tbody");
    if (!slice.length) {
      tbody.innerHTML = "<tr><td colspan=\"8\">沒有符合目前篩選條件的資料，請嘗試放寬關鍵字或重設篩選。</td></tr>";
      return;
    }

    tbody.innerHTML = slice.map(function (r) {
      var badgeCls = RISK_BADGE_MAP[r.risk_level] || "badge-note";
      var place = [r.township, r.village].filter(Boolean).join(" · ") || r.district;
      return (
        "<tr>" +
        "<td>" + escapeHtml(r.category) + "<span class=\"sub-meta\">" + escapeHtml(r.district) + "</span></td>" +
        "<td><strong>" + escapeHtml(r.county) + "</strong></td>" +
        "<td>" + escapeHtml(place) + "</td>" +
        "<td class=\"num\">" + escapeHtml(r.station_id) + "</td>" +
        "<td><span class=\"badge " + badgeCls + "\">" + escapeHtml(r.risk_level) + "</span></td>" +
        "<td>" + escapeHtml(r.anomaly_type) + "<span class=\"sub-meta\">" + escapeHtml(r.actual_val) + "</span></td>" +
        "<td><span class=\"mono-tag\">" + escapeHtml(r.source_file) + "</span><span class=\"sub-meta\">" + escapeHtml(r.sheet_name) + " · 列 " + escapeHtml(r.excel_row) + "</span></td>" +
        "<td>" + escapeHtml(r.plain_desc) + "</td>" +
        "</tr>"
      );
    }).join("");
  }

  function exportFilteredCsv() {
    var rows = getFilteredAnomalies();
    var headers = ["選舉類別", "縣市", "鄉鎮市區", "村里別", "選區", "投開票所編號", "風險等級", "異常類型", "原始檔名", "工作表名", "Excel列號", "實際情況", "參考基準", "白話說明"];
    var keys = ["category", "county", "township", "village", "district", "station_id", "risk_level", "anomaly_type", "source_file", "sheet_name", "excel_row", "actual_val", "baseline_val", "plain_desc"];
    function escCsv(val) {
      var s = String(val == null ? "" : val).replace(/"/g, "\"\"");
      return "\"" + s + "\"";
    }
    var lines = [headers.map(escCsv).join(",")];
    rows.forEach(function (r) {
      lines.push(keys.map(function (k) { return escCsv(r[k]); }).join(","));
    });
    var blob = new Blob(["\uFEFF" + lines.join("\r\n")], { type: "text/csv;charset=utf-8;" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "115選舉異常篩選結果.csv";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  function bindEvents() {
    document.querySelectorAll(".seg-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.scope = btn.getAttribute("data-scope");
        state.selectedCounty = "ALL_TIES";
        document.querySelectorAll(".seg-btn").forEach(function (b) {
          b.classList.toggle("is-active", b === btn);
        });
        renderMayorSection();
      });
    });

    var tabButtons = Array.prototype.slice.call(document.querySelectorAll(".tab-btn"));
    tabButtons.forEach(function (btn, idx) {
      btn.addEventListener("click", function () {
        switchTab(btn.getAttribute("data-tab"), false);
      });
      btn.addEventListener("keydown", function (e) {
        var nextIdx = -1;
        if (e.key === "ArrowRight") nextIdx = (idx + 1) % tabButtons.length;
        else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + tabButtons.length) % tabButtons.length;
        else if (e.key === "Home") nextIdx = 0;
        else if (e.key === "End") nextIdx = tabButtons.length - 1;
        if (nextIdx !== -1) {
          e.preventDefault();
          switchTab(tabButtons[nextIdx].getAttribute("data-tab"), true);
        }
      });
    });

    var tabsRoot = document.getElementById("highlights-tabs-root");
    if (tabsRoot) {
      tabsRoot.addEventListener("beforematch", function (e) {
        var panel = e.target.closest ? e.target.closest(".tab-panel") : null;
        if (panel && panel.id && panel.id.indexOf("panel-") === 0) {
          switchTab(panel.id.slice("panel-".length), false);
        }
      });
    }

    document.querySelectorAll("[data-jump-tab]").forEach(function (el) {
      el.addEventListener("click", function () {
        switchTab(el.getAttribute("data-jump-tab"), false);
      });
    });

    var searchTimer = null;
    document.getElementById("search-input").addEventListener("input", function (e) {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(function () {
        state.search = e.target.value;
        state.page = 1;
        renderExplorer(false);
      }, 150);
    });

    [
      ["filter-category", "category"],
      ["filter-county", "county"],
      ["filter-risk", "risk"],
      ["filter-type", "anomalyType"]
    ].forEach(function (pair) {
      document.getElementById(pair[0]).addEventListener("change", function (e) {
        state[pair[1]] = e.target.value;
        state.page = 1;
        renderExplorer(false);
      });
    });

    document.getElementById("reset-filters-btn").addEventListener("click", function () {
      state.search = "";
      state.category = "";
      state.county = "";
      state.risk = "";
      state.anomalyType = "";
      state.page = 1;
      document.getElementById("search-input").value = "";
      document.getElementById("filter-category").value = "";
      document.getElementById("filter-county").value = "";
      document.getElementById("filter-risk").value = "";
      document.getElementById("filter-type").value = "";
      renderExplorer(false);
    });

    document.getElementById("export-csv-btn").addEventListener("click", exportFilteredCsv);

    document.querySelectorAll(".sort-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var key = btn.getAttribute("data-sort");
        if (state.sortKey === key) {
          state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
        } else {
          state.sortKey = key;
          state.sortDir = "asc";
        }
        state.page = 1;
        renderExplorer(true);
      });
    });

    document.getElementById("page-size").addEventListener("change", function (e) {
      state.pageSize = Number(e.target.value) || 20;
      state.page = 1;
      renderExplorer(false);
    });

    document.getElementById("prev-page").addEventListener("click", function () {
      if (state.page > 1) {
        state.page -= 1;
        renderExplorer(false);
      }
    });

    document.getElementById("next-page").addEventListener("click", function () {
      state.page += 1;
      renderExplorer(false);
    });
  }

  renderThemeToggle();
  setupResponsiveNav();
  renderOverview();
  renderMayorSection();
  renderHighlights();
  populateSelectOptions();
  renderExplorer(false);
  bindEvents();
})();
