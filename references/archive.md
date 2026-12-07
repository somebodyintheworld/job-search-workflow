# 本地總表和續跑

在使用者指定位置建工作目錄，保存篩選設定（如 `profile.md`）、職位總表和進度。以下工具使用 Python 3 標準庫，從 Skill 目錄執行：

```sh
python3 scripts/archive.py apply /path/to/job-workspace /path/to/batch.json
python3 scripts/archive.py status /path/to/job-workspace
python3 scripts/archive.py report /path/to/job-workspace
python3 scripts/archive.py delivered /path/to/job-workspace JOB_KEY
```

`apply` 讀本地 CSV 內的人工欄位，再合併證據與批次進度並輸出 `jobs.csv`。CSV 可用 Excel 編輯。使用者要求 .xlsx 時，用宿主試算表工具另匯出相同欄位，回寫人工欄位前先把更新按 `key` 合併進 CSV。維護歷史時沿用同一工作目錄。一輪應由同一執行者寫入，關閉或儲存試算表後更新。識別值請由工具產生。

## 批次 JSON

參見 [虛構批次](../assets/batch.json)。每批有 `run` 和 `jobs`。同一輪各批共用 `run.id`，並記錄累計 `pages`、已處理 `ids`、執行狀態（`partial` 或 `complete`）、`scope`、`pending`、`cursor` 及原因。續一輪先看 status，從已存的 cursor 或 pending 項恢復。取到候選詳情後提交相同職位與新增證據。

每列至少有 `source`、`title`。可帶 `id`、`url`、`company`、`location`、`category`、`posted`、`captured_at`、`salary`、`headcount`、`application_volume`、`jd`、`tags`、`reason`、`priority`。判斷 `decision` 用 `lead`、`pending`、`excluded`、`recommended`。完整 JD 用 `jd_complete: true`，已核實必須條件用 `requirements_verified: true`。缺任一證據時使用待核實狀態。缺 ID 和網址的 Excel／CSV 用相同 `source` 與固定 `import_fields`（原始欄位的對照物件）再匯入。後續補資料可用總表 `key` 定位。

`report` 顯示新推薦及已推薦後的職責更新。核對本輪要給使用者的記錄，交付的 key 用 `delivered` 持久化。依 ID、網址、JD 和條件證據核對是否同一職位，疑似重刊請先人工確認。已發現和已交付是不同事件。

`jobs.csv` 的 `interest`、`notes`、`application`、`application_date` 為人工欄位。可用 `想投`、`已備稿`、`已投遞`、`面試` 及實際結果。編輯後用 `apply` 保存下一批，或執行 `python3 scripts/archive.py sync /path/to/job-workspace` 合併。只有使用者回報或可核對證據才寫投遞狀態。每輪備註可提煉待確認偏好，再按使用者確認更新設定。
