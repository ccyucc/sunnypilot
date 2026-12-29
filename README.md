# sunnypilot 繁體中文版（comma 3X）

- `release-tizi`：可安裝的中文版。內容等於官方 `release-tizi`，換掉繁中翻譯檔與中文字型，並修改幾個介面程式檔，讓漏翻的文字走翻譯、放大設定頁和左側選單的字（見 `zh/patches.json`，只影響顯示）。
- `zh-tools`（本分支）：翻譯、字型與自動同步程式。

每天 03:37 和 12:23（台灣時間）自動檢查官方 `release-tizi`。有新版就套用中文、檢查並發布，C3X 照常從「軟體」頁更新。

| 情況 | 結果 |
| --- | --- |
| 新增或改寫的文字還沒翻譯 | 照常發布，該文字顯示英文，並開 issue 列出 |
| 官方改了那些介面檔，修正套不上 | 照常發布，略過該項，並開 issue 列出 |
| 翻譯檔、字型或程式結構改變，檢查不通過 | 不發布，Actions 顯示失敗，C3X 留在上一版 |

- 補翻譯：編輯 `zh/translations.json` 後推送到 `zh-tools`，會自動重新發布。
- 立即同步：Actions > 同步官方版本並套用繁體中文 > Run workflow。
- 切回官方：在 C3X 執行 `zh/switch.sh restore`。

行車警示的中文在 `zh/translations.json` 的 `alerts` 和 `alert_patterns`（帶數字的句子）。只在畫面顯示前轉換，不修改警示的觸發、聲音或駕駛控制；沒有翻譯的警示照樣顯示英文。

字級在 `zh/patches.json` 裡 `why` 以「字放大」開頭的項目，改數字後推送即可。
