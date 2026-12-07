# 115 年全國九合一選舉投開票所公開資料查核

本專案自動掃描並核對中選會公開的 **115 年九合一選舉全部 9 大類、100 個縣市投開票所明細檔**（共 **101,946 所次**開票紀錄），產出一般人也能一眼看懂的白話查核報告與互動式查詢網站。

- **線上互動式查核報告**：[https://abc0922001.github.io/2026ElectionAnalysis/](https://abc0922001.github.io/2026ElectionAnalysis/)
- **選舉奇聞誌（8 大資料新聞真實紀錄）**：[https://abc0922001.github.io/2026ElectionAnalysis/stories.html](https://abc0922001.github.io/2026ElectionAnalysis/stories.html)
- **全台各政黨村里票倉圖鑑（22 縣市雙軌道互動探索）**：[https://abc0922001.github.io/2026ElectionAnalysis/strongholds.html](https://abc0922001.github.io/2026ElectionAnalysis/strongholds.html)
- **六都直轄市長數學巧合圖鑑**：[https://abc0922001.github.io/2026ElectionAnalysis/coincidences.html](https://abc0922001.github.io/2026ElectionAnalysis/coincidences.html)

> **中立聲明**：本專案僅供公開選舉資料的邏輯核對與統計檢視，不構成任何舞弊指控。所有列出的異常個案皆附上原始檔名、工作表名稱與 Excel 列號，歡迎任何人下載中選會原始檔案自行覆核。

## 核心查核結論（30 秒看懂）

已先排除總投票數未滿 50 票的極小型投開票所（共 34,717 所次，避免少數選票波動造成誤判），以下為一般投開票所的查核摘要：

| 查核項目 | 結果 | 白話說明 |
| :--- | :---: | :--- |
| 核對投開票所總所次 | 101,946 所次 | 涵蓋直轄市長／議員、縣市長／議員、鄉鎮市長／代表、山地原住民區長／代表與村里長 |
| 帳目算錯 | 0 筆 | 所有檔案內「候選人加總 = 有效票」、「有效 + 無效 = 投票數」、「選票領發結算」全數正確 |
| 官方清冊對帳差異 | 3 處（12 項差額） | 7 大類 0 誤差；屏東潮州鎮代表、南投竹山鎮雲林里、高雄鳳山區國富里為官方原始檔案之間本身差額 |
| 22 縣市長同所平手 | 67 所 | 六都 48 所、16 縣市 19 所，全部落在各縣市自然得票差距下的正常巧合範圍內 |
| 跨選舉投票數落差 | 18 筆 | 同日同所不同層級選舉總投票數相差超過 15% 且超過 100 票，供確認是否為選民結構或漏登 |
| 村里長清冊缺漏 | 9 筆 | 縣市長有紀錄但村里長清冊無該所，多與該村里停辦、延期或另行補選有關 |

## 怎麼看查核結果（免安裝軟體）

### 方式一：開啟互動式網頁報告（推薦）

1. **線上直接瀏覽**：開啟 [https://abc0922001.github.io/2026ElectionAnalysis/](https://abc0922001.github.io/2026ElectionAnalysis/)。
2. **本機離線開啟**：直接以瀏覽器雙擊開啟 [docs/index.html](docs/index.html)（無須架設伺服器）。
3. 網站提供五大區塊：
   - **核心結論與 9 大類健康度總表**：一眼看清各類選舉的檔案數、對帳結果與紅黃綠燈總評。
   - **22 縣市長「同所平手」查核**：以長條圖對照「實際平手所數 vs. 自然機率預期數」，點選任一縣市即可展開平手投開票所明細。
   - **重點發現分頁**：清楚區分「官方清冊對帳差異」、「跨選舉投票數落差」與「精選前 15 大抽查個案」。
   - **完整異常互動查詢表**：可搜尋候選人姓名、村里、所號或檔名，支援多條件篩選、欄位排序與一鍵匯出 CSV。
   - **白話查核方法與常見疑問**：解釋為何排除極小型所別、如何過濾正常聚落結構等設計邏輯。
4. 延伸互動專題（線上與本機雙擊皆可開啟）：
   - **選舉奇聞誌（[docs/stories.html](docs/stories.html)）**：整理 9 大類選舉 8 大高話題度真實紀錄（22 縣市章魚哥與六都反指標、0 廢票模範生與同額廢票王、已領未投統計、12 場平手抽籤與 1–3 票生死戰、跨選舉雙重平手、六都極端分裂投票所、開票時間極限紀錄、梗圖與整數得票），支援純 SVG 圖表、篩選排序、一鍵複製出處與深淺色跨頁同步。
   - **全台各政黨村里票倉圖鑑（[docs/strongholds.html](docs/strongholds.html)）**：彙整全國 22 縣市、7,770 個標準村里在「22 縣市長」與「縣市議員（政黨加總）」的真實得票結構，提供 4 種預設票倉模式與即時門檻滑桿、純 SVG 象限與縣市分布圖、「查我家是不是票倉」村里體檢、可排序明細表、UTF-8 BOM CSV 匯出與一鍵複製出處。
   - **六都直轄市長數學巧合圖鑑（[docs/coincidences.html](docs/coincidences.html)）**：分析六都 11,629 個投開票所的 8 大類趣味數學巧合，並以 20 次純隨機模擬區間破梗說明巧合的真實機率分布。

### 方式二：閱讀 Markdown 報告或 Excel CSV

- 白話總覽主報告：[output/summary_report.md](output/summary_report.md)
- 完整異常總表（Excel 直接開啟不亂碼）：[output/all_anomalies.csv](output/all_anomalies.csv)
- 9 大類選舉獨立明細報告：[output/reports/](output/reports/)
- 選舉奇聞誌選題與紀錄清單：[output/story_candidates.md](output/story_candidates.md)
- 六都直轄市長數學巧合科普報告：[output/math_coincidences.md](output/math_coincidences.md)

## 如何自己打開中選會原始 Excel 驗證

每筆查核紀錄都附有精確定位資訊，只要三步驟即可在原始檔案核對：

1. **找檔案**：依「原始檔名」開啟對應類別資料夾內的 `縣表3-*.xls`（選舉奇聞誌亦回查 `縣表11-*.xls` 當選註記與 `全國投開票所完成時間.xls`）。
2. **切分頁**：切換至紀錄中標示的「工作表名」（開票時間表為 `LogrKeyinTime`）。
3. **看列號**：捲動到對應的「Excel 列號（1 起算）」，即可核對各候選人得票與投票總數；互動網頁每筆紀錄皆支援一鍵複製「檔名｜工作表｜Excel 列號」查證字串。

## 如何自行重跑驗證程式

若想在本機重新執行全部 100 檔解析、官方對帳、資料新聞挖掘、村里政黨票倉彙整與數學巧合模擬，只需安裝 [uv](https://docs.astral.sh/uv/) 後執行：

```powershell
# 1. 完整 9 大類查核、對帳、合成測試（更新 output/ 與 docs/report_data.js）
uv run audit_elections.py

# 2. 挖掘 8 大資料新聞題材（更新 output/story_candidates.md 與 docs/stories_data.js）
uv run mine_stories.py

# 3. 六都直轄市長數學巧合與 20 次純隨機模擬（更新 output/math_coincidences.md 與 docs/coincidences_data.js）
uv run fun_coincidences.py

# 4. 彙整全台 22 縣市雙軌道村里政黨票倉（更新 docs/strongholds_data.js）
uv run mine_strongholds.py
```

四支程式皆會自動執行原始 Excel 列號 100% 實檔回查與台灣正體白話用語檢查，並同步更新對應的 Markdown 報告與靜態網站資料檔。

> 開發者與 AI 代理若需修改程式或網站架構，請參閱 [AGENTS.md](AGENTS.md)。
