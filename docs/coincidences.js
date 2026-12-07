(function () {
  "use strict";

  var DATA = window.MATH_COINCIDENCES_DATA;
  if (!DATA) {
    document.getElementById("hero-lead").textContent =
      "無法載入 coincidences_data.js，請確認該檔案與 coincidences.html 位於同一資料夾。";
    return;
  }

  var SIX_CITIES = ["臺北市", "新北市", "桃園市", "臺中市", "臺南市", "高雄市"];
  var collator = new Intl.Collator("zh-Hant", { numeric: true, sensitivity: "base" });

  var SORT_LABELS = {
    county_display: "縣市",
    subtype: "子類型",
    station_sort_key: "投開票所編號",
    excel_row: "Excel 列號"
  };

  var state = {
    mirrorCounty: "臺中市",
    mirrorExpanded: false,
    activeCategory: "mirror",
    filterCounty: "",
    search: "",
    sortKey: "excel_row",
    sortDir: "asc",
    page: 1,
    pageSize: 15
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
      "資料範圍：115 年直轄市長 · " + m.total_files + " 個直轄市原始檔 · 模擬 " + m.simulation_runs + " 次完整六都開票";
    document.getElementById("footer-generated").textContent = "資料產出時間：" + m.generated_at;

    document.getElementById("kpi-stations").textContent = fmtNum(m.total_stations) + " 所";
    document.getElementById("kpi-total-hits").textContent = fmtNum(m.total_coincidences) + " 筆";
    document.getElementById("kpi-taichung-mirror").textContent = fmtNum(m.taichung_mirror_combos) + " 組";
    document.getElementById("kpi-taichung-sub").textContent =
      "純隨機模擬平均 " + m.taichung_mirror_sim_avg + " 組（" + m.taichung_mirror_sim_min + "～" + m.taichung_mirror_sim_max + "）";

    var tbody = document.getElementById("sim-summary-tbody");
    tbody.innerHTML = DATA.summary_comparison.map(function (row) {
      return (
        "<tr>" +
        "<td><strong>" + escapeHtml(row.label) + "</strong></td>" +
        "<td class=\"num\"><strong>" + fmtNum(row.actual) + " " + escapeHtml(row.unit) + "</strong></td>" +
        "<td class=\"num\">" + row.sim_avg.toFixed(1) + " 次（" + row.sim_min + "～" + row.sim_max + "）</td>" +
        "<td>" + escapeHtml(row.plain_explain) + "</td>" +
        "</tr>"
      );
    }).join("");
  }

  function renderRangeChart() {
    var rows = DATA.summary_comparison.filter(function (r) { return r.in_chart; });
    var chartW = 780;
    var leftPad = 148;
    var rightPad = 210;
    var topPad = 18;
    var rowH = 38;
    var plotW = chartW - leftPad - rightPad;
    var chartH = topPad + rows.length * rowH + 12;

    var rowsSvg = rows.map(function (r, idx) {
      var y = topPad + idx * rowH;
      var cy = y + 18;
      var upper = Math.max(4, Math.ceil(Math.max(r.actual, r.sim_max) * 1.15));
      var xMin = leftPad + (r.sim_min / upper) * plotW;
      var xMax = leftPad + (r.sim_max / upper) * plotW;
      var xAvg = leftPad + (r.sim_avg / upper) * plotW;
      var xAct = leftPad + (r.actual / upper) * plotW;
      var bandW = Math.max(4, xMax - xMin);
      var labelText =
        "實際 " + r.actual + r.unit + " / 模擬 " + r.sim_avg.toFixed(1) + " (" + r.sim_min + "～" + r.sim_max + ")";

      return (
        "<g aria-label=\"" + escapeHtml(r.short_label + "：" + labelText) + "\">" +
        "<text x=\"" + (leftPad - 12) + "\" y=\"" + (cy + 4) + "\" text-anchor=\"end\" fill=\"var(--ink)\" font-size=\"12.5\" font-weight=\"600\">" + escapeHtml(r.short_label) + "</text>" +
        "<line x1=\"" + leftPad + "\" y1=\"" + cy + "\" x2=\"" + (leftPad + plotW) + "\" y2=\"" + cy + "\" stroke=\"var(--border)\" stroke-width=\"2\" />" +
        "<rect x=\"" + xMin.toFixed(1) + "\" y=\"" + (cy - 5) + "\" width=\"" + bandW.toFixed(1) + "\" height=\"10\" rx=\"5\" fill=\"var(--chart-expected)\" />" +
        "<circle cx=\"" + xAvg.toFixed(1) + "\" cy=\"" + cy + "\" r=\"5\" fill=\"var(--surface)\" stroke=\"var(--ink-muted)\" stroke-width=\"2\" />" +
        "<circle cx=\"" + xAct.toFixed(1) + "\" cy=\"" + cy + "\" r=\"6\" fill=\"var(--accent)\" />" +
        "<text x=\"" + (leftPad + plotW + 14) + "\" y=\"" + (cy + 4) + "\" fill=\"var(--ink-muted)\" font-size=\"11.5\">" + escapeHtml(labelText) + "</text>" +
        "</g>"
      );
    }).join("");

    var wrap = document.getElementById("range-chart-wrap");
    wrap.innerHTML =
      "<svg viewBox=\"0 0 " + chartW + " " + chartH + "\" width=\"100%\" style=\"min-width:560px;height:auto;display:block;\" role=\"img\" aria-label=\"純隨機模擬區間與真實開票次數對照圖\">" +
      rowsSvg + "</svg>";
  }

  function renderMirrorSpotlight() {
    var pillsEl = document.getElementById("mirror-city-pills");
    pillsEl.innerHTML = DATA.mirror_by_county.map(function (c) {
      var active = c.county === state.mirrorCounty;
      return (
        "<button type=\"button\" class=\"pill-btn" + (active ? " is-active" : "") + "\" data-mirror-city=\"" + escapeHtml(c.county) + "\">" +
        escapeHtml(c.county) + " (" + c.actual_combos + " 組)" +
        "</button>"
      );
    }).join("");

    pillsEl.querySelectorAll(".pill-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.mirrorCounty = btn.getAttribute("data-mirror-city");
        state.mirrorExpanded = false;
        renderMirrorSpotlight();
      });
    });

    var cityObj = DATA.mirror_by_county.find(function (c) { return c.county === state.mirrorCounty; }) || DATA.mirror_by_county[0];
    var banner = document.getElementById("mirror-banner");
    banner.innerHTML =
      "<div class=\"mirror-banner-stats\">" +
      "<span><strong>" + escapeHtml(cityObj.county) + "</strong>（" + fmtNum(cityObj.station_count) + " 個投開票所）</span>" +
      "<span>實際發現 <strong>" + cityObj.actual_combos + " 組</strong>（" + cityObj.distinct_xy + " 種票數對）</span>" +
      "<span>純隨機模擬平均 <strong>" + cityObj.sim_avg.toFixed(1) + " 組</strong>（區間 " + cityObj.sim_min + "～" + cityObj.sim_max + "）</span>" +
      "</div>" +
      "<span class=\"badge badge-ok\">A + B 兩所淨增票數差 = 0 票</span>";

    var limit = state.mirrorExpanded ? cityObj.pairs.length : 12;
    var visiblePairs = cityObj.pairs.slice(0, limit);
    var grid = document.getElementById("mirror-cards-grid");

    grid.innerHTML = visiblePairs.map(function (p) {
      var a = p.a;
      var b = p.b;
      var diffSum = Math.abs(a.valid_votes - b.valid_votes);
      return (
        "<article class=\"mirror-card\">" +
        "<div class=\"mirror-card-head\">" +
        "<strong>#" + p.pair_no + " · 票數對調 (" + p.x + ", " + p.y + ")</strong>" +
        "<span>有效票相差 " + fmtNum(diffSum) + " 票</span>" +
        "</div>" +
        "<div class=\"mirror-pair-layout\">" +
        "<div class=\"mirror-station-box\">" +
        "<div class=\"mirror-station-title\">A 所：" + escapeHtml(a.township + " " + a.village) + " 第 " + escapeHtml(a.station_id) + " 所</div>" +
        "<div class=\"mirror-votes-line tabular\">" + escapeHtml(a.c1_name) + " <strong>" + fmtNum(a.v1) + "</strong> / " + escapeHtml(a.c2_name) + " <strong>" + fmtNum(a.v2) + "</strong></div>" +
        "<div class=\"mirror-context-line\">" + escapeHtml(a.other_label) + " · 無效 " + a.invalid_votes + " · 有效 " + fmtNum(a.valid_votes) + "</div>" +
        "</div>" +
        "<div class=\"mirror-connector\" aria-hidden=\"true\">" +
        "<svg width=\"56\" height=\"32\" viewBox=\"0 0 56 32\">" +
        "<path d=\"M 4 7 C 24 7, 32 25, 52 25\" fill=\"none\" stroke=\"var(--accent)\" stroke-width=\"2\" />" +
        "<path d=\"M 4 25 C 24 25, 32 7, 52 7\" fill=\"none\" stroke=\"var(--ink-muted)\" stroke-width=\"1.75\" stroke-dasharray=\"3 2\" />" +
        "</svg>" +
        "<span class=\"mirror-connector-label\">對調</span>" +
        "</div>" +
        "<div class=\"mirror-station-box\">" +
        "<div class=\"mirror-station-title\">B 所：" + escapeHtml(b.township + " " + b.village) + " 第 " + escapeHtml(b.station_id) + " 所</div>" +
        "<div class=\"mirror-votes-line tabular\">" + escapeHtml(b.c1_name) + " <strong>" + fmtNum(b.v1) + "</strong> / " + escapeHtml(b.c2_name) + " <strong>" + fmtNum(b.v2) + "</strong></div>" +
        "<div class=\"mirror-context-line\">" + escapeHtml(b.other_label) + " · 無效 " + b.invalid_votes + " · 有效 " + fmtNum(b.valid_votes) + "</div>" +
        "</div>" +
        "</div>" +
        "<div class=\"mirror-card-foot\">" +
        "<span>A 所來源：<span class=\"mono-tag\">" + escapeHtml(a.source_file) + "</span> 列 <span class=\"mono-tag\">" + a.excel_row + "</span></span>" +
        "<span>B 所來源：<span class=\"mono-tag\">" + escapeHtml(b.source_file) + "</span> 列 <span class=\"mono-tag\">" + b.excel_row + "</span></span>" +
        "</div>" +
        "</article>"
      );
    }).join("");

    var moreWrap = document.getElementById("mirror-more-wrap");
    if (cityObj.pairs.length > 12) {
      moreWrap.innerHTML =
        "<button type=\"button\" class=\"btn btn-secondary\" id=\"mirror-toggle-all\">" +
        (state.mirrorExpanded ? "收合僅顯示前 12 組" : "展開全部 " + cityObj.pairs.length + " 組配對卡") +
        "</button>";
      document.getElementById("mirror-toggle-all").addEventListener("click", function () {
        state.mirrorExpanded = !state.mirrorExpanded;
        renderMirrorSpotlight();
      });
    } else {
      moreWrap.replaceChildren();
    }
  }

  function renderTabs() {
    var tabsEl = document.getElementById("coincidence-tabs");
    tabsEl.innerHTML = DATA.categories.map(function (cat) {
      var active = cat.key === state.activeCategory;
      return (
        "<button type=\"button\" class=\"tab-btn\" role=\"tab\" id=\"tab-" + escapeHtml(cat.key) + "\" " +
        "data-cat=\"" + escapeHtml(cat.key) + "\" aria-selected=\"" + (active ? "true" : "false") + "\" " +
        "tabindex=\"" + (active ? "0" : "-1") + "\">" +
        escapeHtml(cat.label) + " <span class=\"tab-count\">" + cat.count + "</span>" +
        "</button>"
      );
    }).join("");

    var buttons = Array.prototype.slice.call(tabsEl.querySelectorAll(".tab-btn"));
    buttons.forEach(function (btn, idx) {
      btn.addEventListener("click", function () {
        switchCategory(btn.getAttribute("data-cat"), false);
      });
      btn.addEventListener("keydown", function (e) {
        var nextIdx = -1;
        if (e.key === "ArrowRight") nextIdx = (idx + 1) % buttons.length;
        else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + buttons.length) % buttons.length;
        else if (e.key === "Home") nextIdx = 0;
        else if (e.key === "End") nextIdx = buttons.length - 1;
        if (nextIdx !== -1) {
          e.preventDefault();
          switchCategory(buttons[nextIdx].getAttribute("data-cat"), true);
        }
      });
    });

    var cityPills = document.getElementById("explorer-city-pills");
    cityPills.innerHTML =
      "<button type=\"button\" class=\"pill-btn" + (state.filterCounty === "" ? " is-active" : "") + "\" data-city=\"\">全部六都</button>" +
      SIX_CITIES.map(function (c) {
        return "<button type=\"button\" class=\"pill-btn" + (state.filterCounty === c ? " is-active" : "") + "\" data-city=\"" + escapeHtml(c) + "\">" + escapeHtml(c) + "</button>";
      }).join("");

    cityPills.querySelectorAll(".pill-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.filterCounty = btn.getAttribute("data-city");
        state.page = 1;
        cityPills.querySelectorAll(".pill-btn").forEach(function (b) {
          b.classList.toggle("is-active", b === btn);
        });
        renderExplorerTable(false);
      });
    });
  }

  function switchCategory(catKey, shouldFocus) {
    state.activeCategory = catKey;
    state.page = 1;
    var panel = document.getElementById("coincidence-panel");
    panel.setAttribute("aria-labelledby", "tab-" + catKey);

    document.querySelectorAll("#coincidence-tabs .tab-btn").forEach(function (btn) {
      var active = btn.getAttribute("data-cat") === catKey;
      btn.setAttribute("aria-selected", active ? "true" : "false");
      btn.setAttribute("tabindex", active ? "0" : "-1");
      if (active) {
        if (btn.scrollIntoView) {
          btn.scrollIntoView({ block: "nearest", inline: "nearest" });
        }
        if (shouldFocus) btn.focus();
      }
    });

    renderCategoryContext();
    renderExplorerTable(false);
  }

  function renderCategoryContext() {
    var cat = DATA.categories.find(function (c) { return c.key === state.activeCategory; }) || DATA.categories[0];
    document.getElementById("myth-text").textContent = cat.conspiracy;
    document.getElementById("truth-text").textContent = cat.truth;

    var strip = document.getElementById("category-helper-strip");
    if (cat.key === "special" && cat.single_egg_ranking) {
      strip.hidden = false;
      strip.innerHTML =
        "<p class=\"helper-strip-title\">單一趣味彩蛋出現次數排行榜（六都全部 11,629 所）</p>" +
        "<div class=\"egg-chip-list\">" +
        cat.single_egg_ranking.slice(0, 12).map(function (e) {
          return "<span class=\"egg-chip\"><strong>" + e.number + "</strong>（" + escapeHtml(e.types.join("／")) + "）· " + e.count + " 次</span>";
        }).join("") +
        "</div>";
    } else if (cat.key === "number_theory" && cat.fib_near_misses) {
      strip.hidden = false;
      strip.innerHTML =
        "<p class=\"helper-strip-title\">費氏數列雙命中：0 所（單一候選人命中 " + fmtNum(cat.fib_single_count) + " 次）；最接近雙命中的 5 個殘念所別：</p>" +
        "<div class=\"egg-chip-list\">" +
        cat.fib_near_misses.map(function (f) {
          return "<span class=\"egg-chip\">" + escapeHtml(f.location) + " · " + escapeHtml(f.votes) + "（最接近 " + escapeHtml(f.nearest_fib) + " 差 " + f.total_dist + " 票，列 " + f.excel_row + "）</span>";
        }).join("") +
        "</div>";
    } else {
      strip.hidden = true;
      strip.replaceChildren();
    }
  }

  function getFilteredRecords() {
    var q = state.search.trim().toLowerCase();
    var filtered = DATA.records.filter(function (r) {
      if (r.category_key !== state.activeCategory) return false;
      if (state.filterCounty && r.counties.indexOf(state.filterCounty) === -1) return false;
      if (q && r.search_text.indexOf(q) === -1) return false;
      return true;
    });

    var key = state.sortKey;
    var dir = state.sortDir === "desc" ? -1 : 1;
    filtered.sort(function (a, b) {
      var cmp = 0;
      if (key === "station_sort_key" || key === "excel_row") {
        cmp = Number(a[key]) - Number(b[key]);
      } else {
        cmp = collator.compare(String(a[key] || ""), String(b[key] || ""));
      }
      if (cmp !== 0) return cmp * dir;
      return a.id - b.id;
    });

    return filtered;
  }

  function renderExplorerTable(announceSort) {
    var filtered = getFilteredRecords();
    var total = filtered.length;
    var totalPages = Math.max(1, Math.ceil(total / state.pageSize));
    if (state.page > totalPages) state.page = totalPages;

    var start = (state.page - 1) * state.pageSize;
    var slice = filtered.slice(start, start + state.pageSize);

    document.getElementById("coin-result-count").textContent = "符合條件共 " + fmtNum(total) + " 筆";
    document.getElementById("coin-page-info").textContent = "第 " + state.page + " / " + totalPages + " 頁";
    document.getElementById("coin-prev-page").disabled = state.page <= 1;
    document.getElementById("coin-next-page").disabled = state.page >= totalPages;

    var tableEl = document.getElementById("coin-table");
    tableEl.querySelectorAll("thead th").forEach(function (th) {
      th.removeAttribute("aria-sort");
    });
    tableEl.querySelectorAll(".sort-btn").forEach(function (btn) {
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
      var statusEl = document.getElementById("coin-status");
      var dirLabel = state.sortDir === "asc" ? "遞增" : "遞減";
      statusEl.textContent = "已依" + (SORT_LABELS[state.sortKey] || state.sortKey) + dirLabel + "排序，共 " + fmtNum(total) + " 筆";
    }

    var tbody = document.getElementById("coin-tbody");
    if (!slice.length) {
      tbody.innerHTML = "<tr><td colspan=\"6\">此分類與篩選條件下無符合資料，請嘗試切換城市或清除搜尋關鍵字。</td></tr>";
      return;
    }

    tbody.innerHTML = slice.map(function (r) {
      return (
        "<tr>" +
        "<td><strong>" + escapeHtml(r.county_display) + "</strong></td>" +
        "<td><span class=\"badge badge-note\">" + escapeHtml(r.subtype) + "</span></td>" +
        "<td>" + escapeHtml(r.location_display) + "</td>" +
        "<td class=\"tabular\"><strong>" + escapeHtml(r.votes_display) + "</strong></td>" +
        "<td>" + escapeHtml(r.context_display) + "</td>" +
        "<td><span class=\"mono-tag\">" + escapeHtml(r.excel_ref_display) + "</span></td>" +
        "</tr>"
      );
    }).join("");
  }

  function bindEvents() {
    var searchTimer = null;
    document.getElementById("coin-search-input").addEventListener("input", function (e) {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(function () {
        state.search = e.target.value;
        state.page = 1;
        renderExplorerTable(false);
      }, 150);
    });

    document.getElementById("coin-reset-btn").addEventListener("click", function () {
      state.filterCounty = "";
      state.search = "";
      state.page = 1;
      document.getElementById("coin-search-input").value = "";
      document.querySelectorAll("#explorer-city-pills .pill-btn").forEach(function (b) {
        b.classList.toggle("is-active", b.getAttribute("data-city") === "");
      });
      renderExplorerTable(false);
    });

    document.querySelectorAll("#coin-table .sort-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var key = btn.getAttribute("data-sort");
        if (state.sortKey === key) {
          state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
        } else {
          state.sortKey = key;
          state.sortDir = "asc";
        }
        state.page = 1;
        renderExplorerTable(true);
      });
    });

    document.getElementById("coin-page-size").addEventListener("change", function (e) {
      state.pageSize = Number(e.target.value) || 15;
      state.page = 1;
      renderExplorerTable(false);
    });

    document.getElementById("coin-prev-page").addEventListener("click", function () {
      if (state.page > 1) {
        state.page -= 1;
        renderExplorerTable(false);
      }
    });

    document.getElementById("coin-next-page").addEventListener("click", function () {
      state.page += 1;
      renderExplorerTable(false);
    });
  }

  renderThemeToggle();
  setupResponsiveNav();
  renderOverview();
  renderRangeChart();
  renderMirrorSpotlight();
  renderTabs();
  renderCategoryContext();
  renderExplorerTable(false);
  bindEvents();
})();
