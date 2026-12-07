(function () {
  "use strict";

  var DATA = window.ELECTION_STORIES_DATA;
  if (!DATA) {
    var lead = document.getElementById("hero-lead");
    if (lead) {
      lead.textContent = "無法載入 stories_data.js，請確認該檔案與 stories.html 位於同一資料夾。";
    }
    return;
  }

  var SVG_NS = "http://www.w3.org/2000/svg";
  var collator = new Intl.Collator("zh-Hant", { numeric: true, sensitivity: "base" });
  var reduceMotionMql = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  var citeIdSeq = 0;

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
    if (children != null) {
      var list = Array.isArray(children) ? children : [children];
      list.forEach(function (ch) {
        if (ch == null) return;
        if (typeof ch === "string" || typeof ch === "number") {
          node.appendChild(document.createTextNode(String(ch)));
        } else {
          node.appendChild(ch);
        }
      });
    }
    return node;
  }

  function svgEl(tag, attrs, children) {
    var node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (attrs[k] != null) node.setAttribute(k, String(attrs[k]));
      });
    }
    if (children != null) {
      var list = Array.isArray(children) ? children : [children];
      list.forEach(function (ch) {
        if (ch == null) return;
        if (typeof ch === "string" || typeof ch === "number") {
          node.appendChild(document.createTextNode(String(ch)));
        } else {
          node.appendChild(ch);
        }
      });
    }
    return node;
  }

  function fmtNum(n) {
    return Number(n || 0).toLocaleString("zh-Hant-TW");
  }

  function renderNameWithPua(text, puaCodes) {
    var frag = document.createDocumentFragment();
    frag.appendChild(document.createTextNode(String(text || "")));
    if (Array.isArray(puaCodes) && puaCodes.length > 0) {
      frag.appendChild(
        el("span", {
          className: "pua-badge",
          textContent: "原檔造字 " + puaCodes.join("、")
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
  // Theme Sync & Responsive Nav (mirrors docs/app.js)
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

  // -------------------------------------------------------------------------
  // Scroll Progress, Sticky Header & Back-to-Top Fallbacks
  // -------------------------------------------------------------------------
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

  // -------------------------------------------------------------------------
  // Modal Dialog Fallbacks (commandfor + closedby)
  // -------------------------------------------------------------------------
  function setupDialogFallbacks() {
    var dialog = document.getElementById("methodology-dialog");
    if (!dialog) return;

    dialog.addEventListener("close", function () {
      dialog.returnValue = "";
    });

    if (!("commandForElement" in HTMLButtonElement.prototype)) {
      var openBtn = document.getElementById("open-methodology-btn");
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

  // -------------------------------------------------------------------------
  // Copy Button Engine (Invoker Commands + Fallback + VoiceOver Dedupe)
  // -------------------------------------------------------------------------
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
  // Sortable Table Engine (moveBefore + View Transitions + aria-sort)
  // -------------------------------------------------------------------------
  function wireSortableTable(tableEl) {
    if (!tableEl) return;
    var tbody = tableEl.tBodies[0];
    var statusEl = document.getElementById("sort-status");
    if (!tbody || !tableEl.tHead || !tableEl.tHead.rows[0]) return;

    function reorderRows(orderedRows) {
      var useMoveBefore = "moveBefore" in Element.prototype;
      for (var i = 0; i < orderedRows.length; i += 1) {
        if (useMoveBefore) {
          tbody.moveBefore(orderedRows[i], null);
        } else {
          tbody.appendChild(orderedRows[i]);
        }
      }
    }

    function reorderWithTransition(orderedRows) {
      var reduced = reduceMotionMql && reduceMotionMql.matches;
      if (reduced || orderedRows.length > 120) {
        reorderRows(orderedRows);
        return;
      }
      if (typeof tableEl.startViewTransition === "function") {
        tableEl.startViewTransition(function () {
          reorderRows(orderedRows);
        });
      } else if (typeof document.startViewTransition === "function") {
        document.startViewTransition(function () {
          reorderRows(orderedRows);
        });
      } else {
        reorderRows(orderedRows);
      }
    }

    function sortByButton(button) {
      var th = button.closest("th");
      if (!th) return;
      var direction = th.getAttribute("aria-sort") === "ascending" ? "descending" : "ascending";
      var headers = tableEl.tHead.rows[0].cells;
      for (var i = 0; i < headers.length; i += 1) {
        headers[i].removeAttribute("aria-sort");
      }
      th.setAttribute("aria-sort", direction);

      var colIndex = th.cellIndex;
      var colType = th.dataset.type || "text";
      var factor = direction === "ascending" ? 1 : -1;
      var rows = Array.prototype.slice.call(tbody.rows);

      var keyed = rows.map(function (row, idx) {
        var cell = row.cells[colIndex];
        var raw = cell && cell.dataset.value != null ? cell.dataset.value : (cell ? cell.textContent.trim() : "");
        return {
          row: row,
          idx: idx,
          val: colType === "number" ? Number(raw) : raw
        };
      });

      keyed.sort(function (a, b) {
        var cmp = colType === "number"
          ? a.val - b.val
          : collator.compare(a.val, b.val);
        return cmp !== 0 ? factor * cmp : a.idx - b.idx;
      });

      reorderWithTransition(keyed.map(function (k) { return k.row; }));
      if (statusEl) {
        var dirLabel = direction === "ascending" ? "遞增" : "遞減";
        statusEl.textContent =
          "已依「" + button.textContent.trim() + "」" + dirLabel + "排序，共 " + keyed.length + " 筆";
      }
    }

    tableEl.addEventListener("command", function (event) {
      if (event.command === "--sort") {
        sortByButton(event.source);
      }
    });

    if (!("commandForElement" in HTMLButtonElement.prototype)) {
      var btns = tableEl.tHead.querySelectorAll('button[command="--sort"]');
      btns.forEach(function (button) {
        button.addEventListener("click", function () {
          sortByButton(button);
        });
      });
    }
  }

  // -------------------------------------------------------------------------
  // Accessible Tabs Controller (roving tabindex + hidden="until-found")
  // -------------------------------------------------------------------------
  function setupTabs(rootId) {
    var root = document.getElementById(rootId);
    if (!root) return;
    var tabList = root.querySelector('[role="tablist"]');
    var tabButtons = Array.prototype.slice.call(root.querySelectorAll('[role="tab"]'));
    var panels = Array.prototype.slice.call(root.querySelectorAll('[role="tabpanel"]'));

    function activateTab(tabKey, moveFocus) {
      tabButtons.forEach(function (btn) {
        var active = btn.dataset.tab === tabKey;
        btn.setAttribute("aria-selected", active ? "true" : "false");
        btn.setAttribute("tabindex", active ? "0" : "-1");
        if (active && moveFocus) {
          btn.focus();
          if (btn.scrollIntoView) {
            btn.scrollIntoView({ block: "nearest", inline: "nearest", container: "nearest" });
          }
        }
      });

      panels.forEach(function (panel) {
        var active = panel.id.endsWith("-" + tabKey);
        if (active) {
          panel.removeAttribute("hidden");
          panel.setAttribute("tabindex", "0");
        } else {
          panel.setAttribute("hidden", "until-found");
          panel.removeAttribute("tabindex");
        }
      });
    }

    tabButtons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        activateTab(btn.dataset.tab, false);
      });
    });

    if (tabList) {
      tabList.addEventListener("keydown", function (e) {
        var idx = tabButtons.indexOf(document.activeElement);
        if (idx === -1) return;
        var next = null;
        if (e.key === "ArrowRight") next = (idx + 1) % tabButtons.length;
        else if (e.key === "ArrowLeft") next = (idx - 1 + tabButtons.length) % tabButtons.length;
        else if (e.key === "Home") next = 0;
        else if (e.key === "End") next = tabButtons.length - 1;
        if (next !== null) {
          e.preventDefault();
          activateTab(tabButtons[next].dataset.tab, true);
        }
      });
    }

    panels.forEach(function (panel) {
      panel.addEventListener("beforematch", function () {
        var parts = panel.id.split("-");
        activateTab(parts[parts.length - 1], false);
      });
    });
  }

  // -------------------------------------------------------------------------
  // Render Overview & Headlines
  // -------------------------------------------------------------------------
  function renderOverview() {
    var meta = DATA.meta;
    var heroMeta = document.getElementById("hero-meta");
    if (heroMeta) {
      heroMeta.textContent =
        "資料基準：" + meta.generated_at + "｜掃描 " + meta.total_categories + " 大類 " + meta.total_files + " 檔・" + fmtNum(meta.total_stations) + " 個投開票所";
    }
    var footerMeta = document.getElementById("footer-meta");
    if (footerMeta) {
      footerMeta.textContent = "資料產出時間：" + meta.generated_at + "｜所有個案皆附原始 Excel 列號";
    }

    var grid = document.getElementById("headlines-grid");
    if (!grid) return;
    grid.replaceChildren();
    DATA.headlines.forEach(function (h) {
      grid.appendChild(
        el("article", { className: "bento-card" }, [
          el("div", { className: "bento-kicker", textContent: h.kicker }),
          el("div", { className: "bento-stat tabular", textContent: h.stat }),
          el("h2", { className: "bento-title" }, [
            el("a", { className: "card-link", href: h.anchor, textContent: h.title })
          ]),
          el("p", { className: "bento-summary", textContent: h.summary })
        ])
      );
    });
  }

  // -------------------------------------------------------------------------
  // Topic 1: Bellwether & Contrarians
  // -------------------------------------------------------------------------
  function renderTopic1() {
    var t1 = DATA.topic1_bellwether;
    var ty = t1.tianyu;
    var tyRec = ty.record;
    var topV = t1.national_top10_villages[0];

    var spotGrid = document.getElementById("topic1-spotlight-grid");
    if (spotGrid) {
      spotGrid.replaceChildren(
        el("article", { className: "spotlight-card spotlight-card-warn" }, [
          el("div", { className: "spotlight-head" }, [
            el("h3", { className: "spotlight-title", textContent: "傳統指標：臺北市士林區天玉里" }),
            el("span", { className: "badge badge-warn tabular", textContent: "全市第 " + ty.rank + " / " + ty.total_villages + " 名" })
          ]),
          el("div", { className: "spotlight-metric tabular", textContent: "平均誤差 " + tyRec.avg_err.toFixed(2) + " 百分點" }),
          el("p", {
            className: "spotlight-meta",
            textContent:
              tyRec.c1_name + " " + tyRec.p1.toFixed(2) + "% / " + tyRec.c2_name + " " + tyRec.p2.toFixed(2) + "%（全市 " +
              tyRec.p1_city.toFixed(2) + "% / " + tyRec.p2_city.toFixed(2) + "%）｜涵蓋 " + tyRec.station_span
          }),
          makeCitationCell(tyRec.citation, "天玉里")
        ]),
        el("article", { className: "spotlight-card spotlight-card-accent" }, [
          el("div", { className: "spotlight-head" }, [
            el("h3", { className: "spotlight-title", textContent: "本屆全國最準：" + topV.county + topV.township + topV.village }),
            el("span", { className: "badge badge-ok tabular", textContent: "全國第 1 名" })
          ]),
          el("div", { className: "spotlight-metric tabular", textContent: "平均誤差 " + topV.avg_err.toFixed(2) + " 百分點" }),
          el("p", {
            className: "spotlight-meta",
            textContent:
              topV.c1_name + " " + topV.p1.toFixed(2) + "% / " + topV.c2_name + " " + topV.p2.toFixed(2) + "%（全縣 " +
              topV.p1_city.toFixed(2) + "% / " + topV.p2_city.toFixed(2) + "%）｜涵蓋 " + topV.station_span
          }),
          makeCitationCell(topV.citation, topV.county + topV.village)
        ])
      );
    }

    var sel = document.getElementById("county-select");
    if (sel) {
      sel.replaceChildren();
      t1.counties_order.forEach(function (c) {
        sel.appendChild(el("option", { value: c, textContent: c }));
      });
      sel.value = "臺北市";
      sel.addEventListener("change", function () {
        renderCountyBellwether(sel.value);
      });
      renderCountyBellwether("臺北市");
    }

    // National Top 10 inside expandable panel
    var natVBody = document.getElementById("t1-nat-v-tbody");
    if (natVBody) {
      natVBody.replaceChildren();
      t1.national_top10_villages.forEach(function (r, idx) {
        natVBody.appendChild(
          el("tr", null, [
            el("td", { className: "num", textContent: String(idx + 1) }),
            el("td", null, [
              el("strong", { textContent: r.county + r.township + r.village }),
              el("span", { className: "sub-meta", textContent: r.station_span + "｜" + r.p1.toFixed(2) + "% / " + r.p2.toFixed(2) + "%" })
            ]),
            el("td", { className: "num", textContent: r.avg_err.toFixed(2) + " 百分點" }),
            el("td", null, makeCitationCell(r.citation, r.county + r.village))
          ])
        );
      });
    }

    var natSBody = document.getElementById("t1-nat-s-tbody");
    if (natSBody) {
      natSBody.replaceChildren();
      t1.national_top10_stations.forEach(function (r, idx) {
        natSBody.appendChild(
          el("tr", null, [
            el("td", { className: "num", textContent: String(idx + 1) }),
            el("td", null, [
              el("strong", { textContent: r.county + r.township + r.village + " " + r.station_id + " 號" }),
              el("span", { className: "sub-meta", textContent: "總票 " + fmtNum(r.total_votes) + "｜" + r.p1.toFixed(2) + "% / " + r.p2.toFixed(2) + "%" })
            ]),
            el("td", { className: "num", textContent: r.avg_err.toFixed(2) + " 百分點" }),
            el("td", null, makeCitationCell(r.citation, r.county + r.station_id + "號"))
          ])
        );
      });
    }

    var expandBtn = document.getElementById("toggle-national-top10");
    var expandPanel = document.getElementById("national-top10-panel");
    if (expandBtn && expandPanel) {
      expandBtn.addEventListener("click", function () {
        var nextOpen = expandBtn.getAttribute("aria-expanded") !== "true";
        expandBtn.setAttribute("aria-expanded", nextOpen ? "true" : "false");
        expandBtn.textContent = nextOpen ? "收合全國最準村里／單所 Top 10" : "展開全國最準村里／單所 Top 10";
        expandPanel.classList.toggle("is-open", nextOpen);
      });
    }
  }

  function renderCountyBellwether(county) {
    var cData = DATA.topic1_bellwether.by_county[county];
    if (!cData) return;

    var desc = document.getElementById("county-chapter-desc");
    if (desc) {
      desc.textContent =
        county + "最終結果：" + cData.c1_name + " " + cData.p1_city.toFixed(2) + "% vs " +
        cData.c2_name + " " + cData.p2_city.toFixed(2) + "%（篩選總投票數 >= 200 票）。";
    }

    var vBody = document.getElementById("t1-village-tbody");
    if (vBody) {
      vBody.replaceChildren();
      cData.village_top3.forEach(function (r, idx) {
        vBody.appendChild(
          el("tr", null, [
            el("td", { textContent: "第 " + (idx + 1) + " 名" }),
            el("td", null, [
              el("strong", { textContent: r.township + r.village }),
              el("span", { className: "sub-meta", textContent: r.station_span + "｜" + r.p1.toFixed(2) + "% / " + r.p2.toFixed(2) + "%" })
            ]),
            el("td", { className: "num", textContent: fmtNum(r.total_votes) }),
            el("td", { className: "num", textContent: r.avg_err.toFixed(2) + " 百分點" }),
            el("td", null, makeCitationCell(r.citation, county + r.village))
          ])
        );
      });
    }

    var sBody = document.getElementById("t1-station-tbody");
    if (sBody) {
      sBody.replaceChildren();
      cData.station_top3.forEach(function (r, idx) {
        sBody.appendChild(
          el("tr", null, [
            el("td", { textContent: "第 " + (idx + 1) + " 名" }),
            el("td", null, [
              el("strong", { textContent: r.township + r.village + " " + r.station_id + " 號" }),
              el("span", { className: "sub-meta", textContent: r.p1.toFixed(2) + "% / " + r.p2.toFixed(2) + "%" })
            ]),
            el("td", { className: "num", textContent: fmtNum(r.total_votes) }),
            el("td", { className: "num", textContent: r.avg_err.toFixed(2) + " 百分點" }),
            el("td", null, makeCitationCell(r.citation, county + r.station_id + "號"))
          ])
        );
      });
    }

    var contraWrap = document.getElementById("t1-contrarian-wrap");
    var contraChart = document.getElementById("t1-contrarian-chart");
    var contraTitle = document.getElementById("t1-contrarian-title");
    if (!contraWrap || !contraChart) return;

    if (!cData.is_six_city || !cData.contrarian_top3.length) {
      contraWrap.hidden = true;
      return;
    }
    contraWrap.hidden = false;
    if (contraTitle) {
      contraTitle.textContent = county + "最強反指標里前 3 名（全市勝者為 " + cData.c1_name + "，該里反由 " + cData.c2_name + " 領先）";
    }
    contraChart.replaceChildren();

    var rows = cData.contrarian_top3;
    var w = 780;
    var rowH = 54;
    var h = 42 + rows.length * rowH;
    var leftX = 200;
    var barMaxW = 360;
    var maxMargin = Math.max.apply(null, rows.map(function (r) { return r.reverse_margin; }).concat([10]));

    var svg = svgEl("svg", {
      viewBox: "0 0 " + w + " " + h,
      width: "100%",
      role: "img",
      "aria-label": county + "最強反指標里前 3 名逆轉幅度橫條圖"
    });

    rows.forEach(function (r, idx) {
      var y = 20 + idx * rowH;
      var bw = Math.max(8, (r.reverse_margin / maxMargin) * barMaxW);
      svg.appendChild(svgEl("text", {
        x: 8, y: y + 18,
        fill: "var(--ink)",
        "font-size": "13",
        "font-weight": "700"
      }, (idx + 1) + ". " + r.township + r.village));
      svg.appendChild(svgEl("text", {
        x: 8, y: y + 35,
        fill: "var(--ink-muted)",
        "font-size": "11"
      }, r.station_span + "｜" + r.row_span));
      svg.appendChild(svgEl("rect", {
        x: leftX, y: y + 8, width: barMaxW, height: 18, rx: 4,
        fill: "var(--surface-muted)"
      }));
      svg.appendChild(svgEl("rect", {
        x: leftX, y: y + 8, width: bw.toFixed(1), height: 18, rx: 4,
        fill: "var(--highlight-warm)"
      }));
      svg.appendChild(svgEl("text", {
        x: leftX + barMaxW + 12, y: y + 21,
        fill: "var(--ink)",
        "font-size": "12",
        "font-weight": "700"
      }, "+" + r.reverse_margin.toFixed(2) + " 百分點（" + r.p2.toFixed(1) + "% vs " + r.p1.toFixed(1) + "%）"));
    });

    contraChart.appendChild(svg);
  }

  // -------------------------------------------------------------------------
  // Topic 2: Zero Invalid vs Uncontested Protest
  // -------------------------------------------------------------------------
  function renderTopic2() {
    var t2 = DATA.topic2_invalid;
    var desc = document.getElementById("t2-desc");
    if (desc) {
      desc.textContent =
        "全國直轄市長與縣市長共有 " + fmtNum(t2.total_zero_invalid_mayor_stations) + " 個投開票所開出 0 張無效票；" +
        "相對地，全國 " + fmtNum(t2.uncontested_total) + " 個鄉鎮市長與村里長同額競選選區中，最高無效票率飆至 " + t2.top10_protest[0].invalid_rate.toFixed(2) + "%。";
    }

    // SVG Contrast Bar
    var chartWrap = document.getElementById("t2-contrast-chart");
    if (chartWrap) {
      chartWrap.replaceChildren();
      var items = [
        { label: "0 廢票冠軍：" + t2.top10_zero_invalid[0].county + t2.top10_zero_invalid[0].township + " " + t2.top10_zero_invalid[0].station_id + " 號（938 票）", val: 0, color: "var(--ok-fg)", tag: "0.00%" },
        { label: "抗議王第 1：" + t2.top10_protest[0].county + t2.top10_protest[0].township + t2.top10_protest[0].district_or_village, val: t2.top10_protest[0].invalid_rate, color: "var(--err-fg)", tag: t2.top10_protest[0].invalid_rate.toFixed(2) + "%（422 廢票）" },
        { label: "全鄉同額王：" + t2.top10_protest[3].county + t2.top10_protest[3].township + "（全鄉 32 所）", val: t2.top10_protest[3].invalid_rate, color: "var(--highlight-warm)", tag: t2.top10_protest[3].invalid_rate.toFixed(2) + "%（5,650 廢票）" }
      ];
      var svg = svgEl("svg", {
        viewBox: "0 0 780 124",
        width: "100%",
        role: "img",
        "aria-label": "0 廢票模範生與同額競選高無效票率選區對比圖"
      });
      items.forEach(function (it, idx) {
        var y = 16 + idx * 36;
        var bw = Math.max(4, (it.val / 45) * 320);
        svg.appendChild(svgEl("text", { x: 8, y: y + 16, fill: "var(--ink)", "font-size": "12.5", "font-weight": "700" }, it.label));
        svg.appendChild(svgEl("rect", { x: 310, y: y + 4, width: 320, height: 16, rx: 4, fill: "var(--surface-muted)" }));
        svg.appendChild(svgEl("rect", { x: 310, y: y + 4, width: bw.toFixed(1), height: 16, rx: 4, fill: it.color }));
        svg.appendChild(svgEl("text", { x: 640, y: y + 16, fill: "var(--ink)", "font-size": "12", "font-weight": "700" }, it.tag));
      });
      chartWrap.appendChild(svg);
    }

    var zBody = document.getElementById("t2-zero-tbody");
    if (zBody) {
      zBody.replaceChildren();
      t2.top10_zero_invalid.forEach(function (r, idx) {
        zBody.appendChild(
          el("tr", null, [
            el("td", { className: "num", dataset: { value: idx + 1 }, textContent: String(idx + 1) }),
            el("td", null, [
              el("strong", { textContent: r.county + r.township + r.village }),
              el("span", { className: "sub-meta", textContent: r.category })
            ]),
            el("td", { className: "num", dataset: { value: r.station_id }, textContent: r.station_id }),
            el("td", { className: "num", dataset: { value: r.total_votes }, textContent: fmtNum(r.total_votes) + " 票" }),
            el("td", null, makeCitationCell(r.citation, r.county + r.station_id + "號"))
          ])
        );
      });
    }

    var pBody = document.getElementById("t2-protest-tbody");
    if (pBody) {
      pBody.replaceChildren();
      t2.top10_protest.forEach(function (r, idx) {
        pBody.appendChild(
          el("tr", null, [
            el("td", { className: "num", dataset: { value: idx + 1 }, textContent: String(idx + 1) }),
            el("td", null, [
              el("strong", { textContent: r.county + r.township + " " + r.district_or_village }),
              el("span", { className: "sub-meta", textContent: r.category + "｜" + r.station_span })
            ]),
            el("td", null, [
              renderNameWithPua(r.cand_name + "（" + r.cand_party + "）", r.pua_codes)
            ]),
            el("td", { className: "num", dataset: { value: r.invalid_votes }, textContent: fmtNum(r.invalid_votes) + " / " + fmtNum(r.total_votes) }),
            el("td", { className: "num", dataset: { value: r.invalid_rate } }, [
              el("span", { className: "badge badge-warn", textContent: r.invalid_rate.toFixed(2) + "%" })
            ]),
            el("td", null, makeCitationCell(r.citation, r.county + r.district_or_village))
          ])
        );
      });
    }

    setupTabs("t2-tabs-root");
    wireSortableTable(document.getElementById("t2-zero-table"));
    wireSortableTable(document.getElementById("t2-protest-table"));
  }

  // -------------------------------------------------------------------------
  // Topic 3: Issued Not Cast
  // -------------------------------------------------------------------------
  function renderTopic3() {
    var t3 = DATA.topic3_not_cast;
    var chartWrap = document.getElementById("t3-category-chart");
    if (chartWrap) {
      chartWrap.replaceChildren();
      var sorted = t3.category_stats.toSorted(function (a, b) {
        return b.issued_not_cast_sum - a.issued_not_cast_sum;
      });
      var maxSum = Math.max.apply(null, sorted.map(function (r) { return r.issued_not_cast_sum; }).concat([1]));
      var rowH = 30;
      var h = 24 + sorted.length * rowH;
      var svg = svgEl("svg", {
        viewBox: "0 0 780 " + h,
        width: "100%",
        role: "img",
        "aria-label": "全國 9 大類選舉已領未投票數分布橫條圖"
      });
      sorted.forEach(function (r, idx) {
        var y = 12 + idx * rowH;
        var bw = Math.max(3, (r.issued_not_cast_sum / maxSum) * 380);
        var isVillage = r.category === "村里長";
        svg.appendChild(svgEl("text", {
          x: 8, y: y + 16, fill: "var(--ink)", "font-size": "12.5",
          "font-weight": isVillage ? "800" : "600"
        }, r.category));
        svg.appendChild(svgEl("rect", { x: 205, y: y + 4, width: 380, height: 16, rx: 4, fill: "var(--surface-muted)" }));
        svg.appendChild(svgEl("rect", {
          x: 205, y: y + 4, width: bw.toFixed(1), height: 16, rx: 4,
          fill: isVillage ? "var(--accent)" : "var(--chart-actual)"
        }));
        svg.appendChild(svgEl("text", {
          x: 596, y: y + 16, fill: "var(--ink)", "font-size": "12",
          "font-weight": isVillage ? "800" : "600"
        }, fmtNum(r.issued_not_cast_sum) + " 張（" + r.share_pct.toFixed(2) + "%）"));
      });
      chartWrap.appendChild(svg);
    }

    var tbody = document.getElementById("t3-top10-tbody");
    if (tbody) {
      tbody.replaceChildren();
      t3.top10.forEach(function (r, idx) {
        tbody.appendChild(
          el("tr", null, [
            el("td", { className: "num", dataset: { value: idx + 1 }, textContent: String(idx + 1) }),
            el("td", { textContent: r.category }),
            el("td", null, [
              el("strong", { textContent: r.county + r.township + r.village }),
              el("span", { className: "sub-meta", textContent: r.district })
            ]),
            el("td", { className: "num", dataset: { value: r.station_id }, textContent: r.station_id }),
            el("td", { className: "num", dataset: { value: r.issued_not_cast } }, [
              el("strong", { textContent: fmtNum(r.issued_not_cast) + " 張" })
            ]),
            el("td", { className: "num", dataset: { value: r.total_votes }, textContent: fmtNum(r.total_votes) }),
            el("td", null, makeCitationCell(r.citation, r.county + r.station_id + "號"))
          ])
        );
      });
    }
    wireSortableTable(document.getElementById("t3-top10-table"));
  }

  // -------------------------------------------------------------------------
  // Topic 4: Close Races
  // -------------------------------------------------------------------------
  function renderTopic4() {
    var t4 = DATA.topic4_close_races;
    var desc = document.getElementById("t4-desc");
    if (desc) {
      desc.textContent =
        "全國 9 大類選舉共有 " + t4.exact_tie_count + " 個選區總票數完全平手須抽籤，另有 " +
        t4.diff_1_3_count + " 個選區差距僅 1 至 3 票。以下列出最具張力的前 15 場戰役。";
    }

    var tbody = document.getElementById("t4-tbody");
    var filterPills = document.getElementById("t4-filter-pills");
    var table = document.getElementById("t4-table");

    function paintRows(filterKey) {
      if (!tbody) return;
      tbody.replaceChildren();
      t4.top15.forEach(function (r, idx) {
        if (filterKey !== "all" && r.margin_group !== filterKey) return;
        var marginBadge = r.margin === 0
          ? el("span", { className: "badge badge-err", textContent: "0 票（抽籤）" })
          : el("span", { className: "badge badge-warn", textContent: r.margin + " 票" });

        tbody.appendChild(
          el("tr", null, [
            el("td", { className: "num", dataset: { value: idx + 1 }, textContent: String(idx + 1) }),
            el("td", { textContent: r.category }),
            el("td", { textContent: r.county + " " + r.district_label }),
            el("td", { className: "num", dataset: { value: r.margin } }, marginBadge),
            el("td", null, renderNameWithPua(r.matchup, r.pua_codes)),
            el("td", null, makeCitationCell(r.citation, r.county + r.district_label))
          ])
        );
      });
    }

    paintRows("all");
    if (filterPills) {
      filterPills.addEventListener("click", function (e) {
        var btn = e.target.closest("button[data-t4-filter]");
        if (!btn) return;
        filterPills.querySelectorAll("button").forEach(function (b) {
          b.classList.toggle("is-active", b === btn);
        });
        paintRows(btn.dataset.t4Filter);
      });
    }
    wireSortableTable(table);
  }

  // -------------------------------------------------------------------------
  // Topic 5: Cross-Election Double Ties
  // -------------------------------------------------------------------------
  function renderTopic5() {
    var grid = document.getElementById("t5-miracles-grid");
    if (!grid) return;
    grid.replaceChildren();
    DATA.topic5_cross_ties.miracles.forEach(function (m) {
      var evBoxes = m.events.map(function (ev) {
        return el("div", { className: "miracle-event-box" }, [
          el("div", { className: "miracle-event-cat", textContent: ev.category + "（" + ev.district + "）" }),
          el("div", { textContent: ev.c1_name + " vs " + ev.c2_name + "｜同為 " + fmtNum(ev.tie_votes) + " 票（該所總票 " + fmtNum(ev.total_votes) + "）" })
        ]);
      });

      grid.appendChild(
        el("article", { className: "miracle-card" }, [
          el("div", { className: "miracle-head" }, [
            el("h3", { className: "miracle-place", textContent: m.county + m.township + m.village + " 第 " + m.station_id + " 號所" }),
            el("span", { className: "badge badge-ok", textContent: m.cat_count + " 種選舉同時平手" })
          ]),
          el("div", { className: "miracle-events" }, evBoxes),
          makeCitationCell(m.citation, m.county + m.station_id + "號雙重平手")
        ])
      );
    });
  }

  // -------------------------------------------------------------------------
  // Topic 6: Split-Ticket Stations (Dumbbell SVG + Table)
  // -------------------------------------------------------------------------
  function renderTopic6() {
    var t6 = DATA.topic6_split_ticket;
    var desc = document.getElementById("t6-desc");
    if (desc) {
      desc.textContent =
        "在六都符合雙黨參選且藍綠合計佔議員有效票 40% 以上的 " + fmtNum(t6.qualified_count) +
        " 個投票所中，市長與區域議員藍營佔比反差最劇烈的前 10 名如下。";
    }

    var chartWrap = document.getElementById("t6-split-chart");
    if (chartWrap) {
      chartWrap.replaceChildren();
      var rows = t6.top10;
      var rowH = 38;
      var h = 44 + rows.length * rowH;
      var leftX = 240;
      var trackW = 400;
      var svg = svgEl("svg", {
        viewBox: "0 0 780 " + h,
        width: "100%",
        role: "img",
        "aria-label": "六都前 10 大極端分裂投票所市長與議員藍營佔比雙軌對比圖"
      });

      [0, 25, 50, 75, 100].forEach(function (tick) {
        var tx = leftX + (tick / 100) * trackW;
        svg.appendChild(svgEl("line", { x1: tx, y1: 18, x2: tx, y2: h - 18, stroke: "var(--border)", "stroke-dasharray": "3 3" }));
        svg.appendChild(svgEl("text", { x: tx, y: 12, "text-anchor": "middle", fill: "var(--ink-muted)", "font-size": "11" }, tick + "%"));
      });

      rows.forEach(function (r, idx) {
        var y = 34 + idx * rowH;
        var mx = leftX + (r.m_blue_share / 100) * trackW;
        var cx = leftX + (r.c_blue_share / 100) * trackW;
        svg.appendChild(svgEl("text", { x: 8, y: y + 4, fill: "var(--ink)", "font-size": "12", "font-weight": "700" }, (idx + 1) + ". " + r.county + r.township + r.village + " " + r.station_id + " 號"));
        svg.appendChild(svgEl("line", { x1: mx.toFixed(1), y1: y, x2: cx.toFixed(1), y2: y, stroke: "var(--ink-muted)", "stroke-width": "3" }));
        svg.appendChild(svgEl("circle", { cx: cx.toFixed(1), cy: y, r: 5.5, fill: "var(--dpp-color)" }));
        svg.appendChild(svgEl("circle", { cx: mx.toFixed(1), cy: y, r: 5.5, fill: "var(--kmt-color)" }));
        svg.appendChild(svgEl("text", { x: leftX + trackW + 14, y: y + 4, fill: "var(--ink)", "font-size": "12", "font-weight": "700" }, "差 " + r.split_gap.toFixed(2) + " 百分點"));
      });
      chartWrap.appendChild(svg);
    }

    var tbody = document.getElementById("t6-tbody");
    if (tbody) {
      tbody.replaceChildren();
      t6.top10.forEach(function (r, idx) {
        tbody.appendChild(
          el("tr", null, [
            el("td", { className: "num", dataset: { value: idx + 1 }, textContent: String(idx + 1) }),
            el("td", null, [
              el("strong", { textContent: r.county + r.township + r.village }),
              el("span", { className: "sub-meta", textContent: r.counc_district + "｜" + r.direction })
            ]),
            el("td", { className: "num", dataset: { value: r.station_id }, textContent: r.station_id }),
            el("td", { className: "num", dataset: { value: r.m_blue_share } }, [
              el("span", { textContent: r.m_blue_share.toFixed(2) + "%" }),
              el("span", { className: "sub-meta", textContent: "藍 " + fmtNum(r.m_kmt) + " / 綠 " + fmtNum(r.m_dpp) })
            ]),
            el("td", { className: "num", dataset: { value: r.c_blue_share } }, [
              el("span", { textContent: r.c_blue_share.toFixed(2) + "%" }),
              el("span", { className: "sub-meta", textContent: "藍 " + fmtNum(r.c_kmt) + " / 綠 " + fmtNum(r.c_dpp) })
            ]),
            el("td", { className: "num", dataset: { value: r.split_gap } }, [
              el("strong", { textContent: r.split_gap.toFixed(2) })
            ]),
            el("td", null, makeCitationCell(r.citation, r.county + r.station_id + "號"))
          ])
        );
      });
    }
    wireSortableTable(document.getElementById("t6-table"));
  }

  // -------------------------------------------------------------------------
  // Topic 7: Completion Time Extremes (16:00–00:15 Timeline SVG + Tabs)
  // -------------------------------------------------------------------------
  function renderTopic7() {
    var t7 = DATA.topic7_times;
    var chartWrap = document.getElementById("t7-timeline-chart");
    if (chartWrap) {
      chartWrap.replaceChildren();
      var totalMins = 495; // 16:00 to 00:15 next day
      var leftX = 110;
      var trackW = 630;
      var svg = svgEl("svg", {
        viewBox: "0 0 780 184",
        width: "100%",
        role: "img",
        "aria-label": "16 時至凌晨 0 時 15 分開票完成時間軸"
      });

      var ticks = [
        { m: 0, lbl: "16:00" },
        { m: 60, lbl: "17:00" },
        { m: 120, lbl: "18:00" },
        { m: 240, lbl: "20:00" },
        { m: 360, lbl: "22:00" },
        { m: 480, lbl: "00:00" }
      ];
      ticks.forEach(function (tk) {
        var tx = leftX + (tk.m / totalMins) * trackW;
        svg.appendChild(svgEl("line", { x1: tx.toFixed(1), y1: 22, x2: tx.toFixed(1), y2: 166, stroke: "var(--border)", "stroke-dasharray": "3 3" }));
        svg.appendChild(svgEl("text", { x: tx.toFixed(1), y: 14, "text-anchor": "middle", fill: "var(--ink-muted)", "font-size": "11" }, tk.lbl));
      });

      var tracks = [
        { name: "最早 5 所", y: 50, color: "var(--time-early)", list: t7.earliest5 },
        { name: "千票最快 5 所", y: 98, color: "var(--time-fast)", list: t7.fast1000_5 },
        { name: "最晚 5 所", y: 146, color: "var(--time-late)", list: t7.latest5 }
      ];

      tracks.forEach(function (tr) {
        svg.appendChild(svgEl("text", { x: 8, y: tr.y + 4, fill: "var(--ink)", "font-size": "12", "font-weight": "700" }, tr.name));
        svg.appendChild(svgEl("line", { x1: leftX, y1: tr.y, x2: leftX + trackW, y2: tr.y, stroke: "var(--border)", "stroke-width": "2" }));
        tr.list.forEach(function (pt, idx) {
          var px = leftX + (pt.minutes_from_1600 / totalMins) * trackW;
          svg.appendChild(svgEl("circle", { cx: px.toFixed(1), cy: tr.y, r: 5.5, fill: tr.color, stroke: "var(--surface)", "stroke-width": "1.5" }));
          if (idx === 0 || idx === tr.list.length - 1) {
            var timeOnly = pt.finish_time_str.split(" ")[1] || pt.finish_time_str;
            svg.appendChild(svgEl("text", {
              x: px.toFixed(1),
              y: idx === 0 ? tr.y - 11 : tr.y + 18,
              "text-anchor": "middle",
              fill: "var(--ink-muted)",
              "font-size": "10.5",
              "font-weight": "700"
            }, pt.county.slice(0, 2) + " " + timeOnly.slice(0, 5)));
          }
        });
      });

      chartWrap.appendChild(svg);
    }

    function fillTimeTable(tbodyId, tableId, list) {
      var tbody = document.getElementById(tbodyId);
      if (!tbody) return;
      tbody.replaceChildren();
      list.forEach(function (r, idx) {
        tbody.appendChild(
          el("tr", null, [
            el("td", { className: "num", dataset: { value: idx + 1 }, textContent: String(idx + 1) }),
            el("td", null, [
              el("strong", { textContent: r.county + r.township + r.village }),
              el("span", { className: "sub-meta", textContent: r.category })
            ]),
            el("td", { className: "num", dataset: { value: r.station_id }, textContent: r.station_id }),
            el("td", { className: "num", dataset: { value: r.minutes_from_1600 }, textContent: r.finish_time_str }),
            el("td", { className: "num", dataset: { value: r.total_votes }, textContent: fmtNum(r.total_votes) + " 票（" + r.turnout_pct.toFixed(2) + "%）" }),
            el("td", null, makeCitationCell(r.citation, r.county + r.station_id + "號完成時間"))
          ])
        );
      });
      wireSortableTable(document.getElementById(tableId));
    }

    fillTimeTable("t7-earliest-tbody", "t7-earliest-table", t7.earliest5);
    fillTimeTable("t7-fast1000-tbody", "t7-fast1000-table", t7.fast1000_5);
    fillTimeTable("t7-latest-tbody", "t7-latest-table", t7.latest5);
    setupTabs("t7-tabs-root");
  }

  // -------------------------------------------------------------------------
  // Topic 8: Meme Numbers (Filter + IME-Safe Search + Sort)
  // -------------------------------------------------------------------------
  function renderTopic8() {
    var t8 = DATA.topic8_memes;
    var sc = t8.summary_counts;
    var desc = document.getElementById("t8-desc");
    if (desc) {
      desc.textContent =
        "全選區總得票數共出現 " + sc.meme_hits_total + " 次梗圖數字與 " + sc.round_k_total +
        " 次精準整千票；六都直轄市長單所另有 " + sc.hundred_pairs_total + " 所雙整百票、" +
        sc.exact_turnout_total + " 所零誤差整數投票率與 " + sc.station_meme_total + " 所次單所 520／666／777／888。";
    }

    var state = { filter: "all", query: "" };
    var tbody = document.getElementById("t8-tbody");
    var countEl = document.getElementById("meme-count");
    var pills = document.getElementById("t8-filter-pills");
    var form = document.getElementById("meme-search-form");
    var input = document.getElementById("meme-search-input");
    var resetBtn = document.getElementById("meme-reset-btn");

    function renderRows() {
      if (!tbody) return;
      var q = state.query.trim().toLowerCase();
      var matched = t8.items.filter(function (r) {
        if (state.filter !== "all" && r.tag_key !== state.filter) return false;
        if (!q) return true;
        var hay = [r.tag_label, r.category, r.county, r.location, r.subject, r.highlight, r.detail, r.source_file].join(" ").toLowerCase();
        return hay.indexOf(q) !== -1;
      });

      tbody.replaceChildren();
      matched.forEach(function (r) {
        tbody.appendChild(
          el("tr", null, [
            el("td", { dataset: { value: r.tag_label } }, [
              el("span", { className: "badge badge-note", textContent: r.tag_label })
            ]),
            el("td", { dataset: { value: r.county + r.location } }, [
              el("strong", { textContent: r.county + " " + r.location }),
              el("span", { className: "sub-meta", textContent: r.category })
            ]),
            el("td", { dataset: { value: r.subject } }, [
              renderNameWithPua(r.subject, r.pua_codes)
            ]),
            el("td", { className: "num", dataset: { value: r.value_num } }, [
              el("strong", { textContent: r.highlight })
            ]),
            el("td", { textContent: r.detail }),
            el("td", null, makeCitationCell(r.citation, r.county + r.subject))
          ])
        );
      });
      if (countEl) {
        countEl.textContent = "顯示 " + matched.length + " 筆";
      }
    }

    if (pills) {
      pills.addEventListener("click", function (e) {
        var btn = e.target.closest("button[data-t8-filter]");
        if (!btn) return;
        pills.querySelectorAll("button").forEach(function (b) {
          b.classList.toggle("is-active", b === btn);
        });
        state.filter = btn.dataset.t8Filter;
        renderRows();
      });
    }

    if (input) {
      input.addEventListener("keydown", function (event) {
        if (event.key === "Enter") {
          event.preventDefault();
          if (event.isComposing || event.keyCode === 229) return;
          if (form && form.requestSubmit) form.requestSubmit();
        }
      });
      input.addEventListener("input", function () {
        state.query = input.value;
        renderRows();
      });
    }

    if (form) {
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        state.query = input ? input.value : "";
        renderRows();
      });
    }

    if (resetBtn) {
      resetBtn.addEventListener("click", function () {
        state.filter = "all";
        state.query = "";
        if (input) input.value = "";
        if (pills) {
          pills.querySelectorAll("button").forEach(function (b) {
            b.classList.toggle("is-active", b.dataset.t8Filter === "all");
          });
        }
        renderRows();
      });
    }

    renderRows();
    wireSortableTable(document.getElementById("t8-table"));
  }

  // -------------------------------------------------------------------------
  // Init
  // -------------------------------------------------------------------------
  setupThemeToggle();
  setupResponsiveNav();
  setupScrollEnhancements();
  setupDialogFallbacks();
  setupCopyEngine();

  renderOverview();
  renderTopic1();
  renderTopic2();
  renderTopic3();
  renderTopic4();
  renderTopic5();
  renderTopic6();
  renderTopic7();
  renderTopic8();
})();
