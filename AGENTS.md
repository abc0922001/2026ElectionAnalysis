# 開發者與 AI 代理協作指南（AGENTS.md）

本文件為 `ElectionAnalysis` 專案的開發與維護規範，供工程師與 AI 代理快速掌握資料架構、解析契約、異常偵測邊界、靜態網站規範與驗證流程。

## 1. 專案結構

- `audit_elections.py`：核心查核腳本（採用 PEP 723 inline metadata），負責掃描、解析、對帳、異常偵測、合成測試、Excel 列號回查與報告匯出。
- `115年*`（共 9 個資料夾）：中選會 115 年九合一選舉原始 `.xls` 檔案。
  - `115年直轄市長/`（6 檔，內層 `直轄市長選舉各投票所明細/`）
  - `115年縣市長/`（16 檔，內層 `縣市長/`）
  - `115年直轄市議員/`（6 檔，內層 `直轄市議員/`）
  - `115年縣市議員/`（16 檔，內層 `縣市議員/`）
  - `115年鄉鎮市長/`（13 檔，內層 `鄉鎮市長/`）
  - `115年直轄市山地原住民區長/`（4 檔，內層 `直轄市山地原住民區長/`）
  - `115年鄉鎮市民代表/`（13 檔，內層 `鄉鎮市民代表/`）
  - `115年直轄市山地原住民區民代表/`（4 檔，內層 `直轄市山地原住民區民代表/`）
  - `115年村里長/`（22 檔，內層 `村里長/`）
- `output/`：產出之查核報告（`summary_report.md`、`reports/<類別>.md`、`all_anomalies.csv`）。
- `docs/`：純靜態、零外部 CDN 依賴的公民科技資訊網站（`index.html`、`styles.css`、`app.js`、`report_data.js`），可直接雙擊 `file://` 開啟，並部署至 GitHub Pages（`https://abc0922001.github.io/2026ElectionAnalysis/`）。

## 2. 開發與驗證命令

所有 Python 執行與套件管理一律透過 `uv`，切勿直接呼叫全域 `python` 或 `pip`：

```powershell
# 1. 執行完整 9 大類 100 檔解析、對帳、合成測試、Excel 回查與報告產出
uv run audit_elections.py

# 2. 本機啟動靜態網站預覽
uv run python -m http.server 8000 -d docs

# 3. 檢查靜態網站是否符合 modern-web-guidance 規範
npx.cmd -y modern-web-guidance@latest legacy-scan docs --json
```

## 3. Excel 解析與強制對帳契約

1. **三種工作表版型**（`ELECTION_CATEGORIES` 定義）：
   - `single_sheet_county`（直轄市長、縣市長）：1 檔 1 工作表，工作表名稱為縣市名。
   - `sheet_per_district`（直轄市／縣市議員、鄉鎮市長、原住民區長）：1 檔多工作表，每張工作表為單一選區。
   - `multi_block_sheet`（鄉鎮市民代表、原住民區民代表、村里長）：1 檔多工作表，每張工作表為一個鄉鎮市區，工作表內上下包含多個「候選人表頭列 → 小計列 → 投開票所明細列」區塊；代表類含 `行政區別` 欄（`has_admin_col=True`），村里長無 `行政區別` 欄（`has_admin_col=False`，直接以工作表名填入 `township`）。
2. **已驗證的邊緣案例**：
   - **空號候選人**：如 `2\n\n`（無姓名無政黨），建為 `CandidateInfo(..., is_vacant=True)`；對帳保留，平手與相對得票分析排除，若出現得票 > 0 則報帳目錯誤。
   - **合併村里續列**：當 `has_admin_col=True` 且 `c0==""`、`c2==""`、`c1!=""`、`v_valid is None` 時，拼接至前一筆 `village`。
   - **選區補零正規化**：`縣表3` 為 `第1選舉區`，`縣表11` 為 `第01選舉區`，統一以 `normalize_district_name()` 正規化後比對。
   - **獨立對帳檔**：各類別資料夾各自擁有獨立的 `縣表11-*.xls` 與 `中表2-*.xls`，對帳時依該類別實際涵蓋縣市篩選；一律略過 `中表5-*`、`中表6-*`、`中表8-*`。
3. **已知官方原始檔案差異（共 3 處）**：
   - 屏東縣潮州鎮第 1 選舉區鄉鎮市民代表（倪建興、陳孟涵各差 -50 票）、南投縣竹山鎮雲林里村長（林桓廷差 -100 票）、高雄市鳳山區國富里村長（陳振沛差 -121 票、陳炎通差 +137 票）。上述 3 處經人工查核原始 `.xls`，`縣表3` 內部小計皆 0 誤差，屬官方 `縣表3` 與 `縣表11`/`中表2` 原始檔本身差額。

## 4. 5 大類異常偵測與防誤報規則

- **極小型所別與同額競選隔離**：總投票數 `< 50` 票（`SMALL_SAMPLE_THRESHOLD = 50`）一律標記 `是否極小型所別=True`，只做帳目核對；同額競選（`is_uncontested=True`）同樣只做帳目核對。
- **帳目算錯**：候選人加總 != 有效票、有效+無效 != 總投票數、總投票數 > 選舉人數、領發結算不符、負數、空號得票 > 0、同選區編號重複。
- **同所前兩大候選人平手**：限制雙方皆 >= 10 票；自然機率預期數以原始兩人票差 `diffs` 計算高斯核密度（不作對稱反射拼接，避免勝負懸殊選區高估預期數）；僅在多行政區選區（`len(tw_counts) > 1`）才判定行政區集中平手。
- **撞票**：區分「3 人以上全體撞票（高度可疑）」與「2 人全體撞票（可留意）」。
- **熱門 0 票與孤立填反／暴跌**：熱門定義為該選區總得票率 >= 15%；填反與暴跌必須檢查同村里／鄰近所別中位數及前後相鄰編號所別，過濾整個聚落同步偏離的正常人口結構。
- **跨選舉核對**：先加總同縣市同所號跨選區（如區域與原住民議員）總投票數再比較；僅缺漏 `村里長` 獨立歸類為 `跨選舉缺漏（可能因停辦或重選）`，不計入明確錯誤。

## 5. 靜態網站規範（`docs/`）

- **零建置與零外部依賴**：資料以經典腳本 `docs/report_data.js`（`window.ELECTION_REPORT_DATA`）提供，確保本機 `file://` 開啟無 CORS 問題。
- **瀏覽器支援策略**：**Allow Newly Available features (`color-scheme`, `light-dark()`, `hidden="until-found"`, `popover`), with graceful degradation or lightweight native-only fallbacks (< 20 lines, zero external polyfills).**
- **實作規範（`modern-web-guidance`）**：
  - 深淺色主題透過 `<meta name="color-scheme" content="light dark">` 搭配 CSS `light-dark()` 與 `:root:has(...)` 連動；當使用者切回與系統相同主題時移除 `localStorage("color-scheme")`。
  - 分頁使用 `[aria-selected="true"]`、roving `tabindex`、方向鍵切換，未選中面板使用 `hidden="until-found"` 與 `beforematch` 同步；`.tab-panel` 不放 padding/border/margin/background。
  - 所有表格含 `<caption>`、`<th scope="col">`、可鍵盤捲動容器（`tabindex="0" role="region"`）；可排序表頭以 `aria-sort` 與 `role="status"` 播報狀態，排序使用預建 `Intl.Collator("zh-Hant", { numeric: true, sensitivity: "base" })`。
  - 全站採用 `<meta name="text-scale" content="scale">` 與 `rem`/`em` 相對單位，不在 `:root` 或 `html` 設定固定 `font-size`。

## 6. 用語與 Git 規範

- **台灣正體中文與白話原則**：所有報告、網站介面與 `docs/report_data.js` 嚴禁出現統計術語（如 `Modified Z-score`、`p-value`、`Chi2` 等）、英文異常代碼，以及 `TERMINOLOGY.md` A 類必換詞，由 `audit_elections.py` 的 `verify_no_jargon()` 自動守門。
- **Git 提交**：提交者固定為 `abc0922001 <abc0922001@hotmail.com>`；Commit Message 與程式碼中不使用 Emoji；未經明確確認不得執行 `commit` 或 `push`。
