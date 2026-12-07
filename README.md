# 求職工作流 Skill

你提供自己的求職範圍和履歷，Codex 批量讀取職位、篩選並保存，再為你選中的職位準備定向履歷。

把整個 `job-search-workflow` 資料夾放進 Codex 的技能目錄。在新的對話中用 `$job-search-workflow` 加上你要做的事。可從以下任一入口開始。

- 「查香港近三日的教育營運職位，先按完整 JD 核實必須條件，把新職位和待核實清單存到我指定的資料夾。」
- 「匯入這份 Excel 職位表，按我上次的設定篩選，保留我已填的備註。」
- 「把這幾份履歷整理成總履歷，標記衝突的日期和職銜。」
- 「按我標記想投的職位改英文履歷，給我可編輯版本和逐項匹配。」

瀏覽器採集使用宿主可用的瀏覽器工具。已下載的 Excel 或 CSV 也可以直接交給 Skill。Python 3 用於保存批次、總表及續跑進度。把你的求職工作目錄留在分享包之外。

## 試跑

用虛構資料驗證歸檔。在 Skill 資料夾執行，把 `./sample-workspace` 換成分享包之外的測試資料夾。

```sh
python3 scripts/archive.py apply ../sample-workspace assets/batch.json
python3 scripts/archive.py report ../sample-workspace
```

範例預計出現一筆課程營運推薦，可用 Excel 開啟 `jobs.csv` 並在 `interest` 欄填「想投」。把職位及 [虛構的總履歷證據](assets/resume-evidence.md) 交給 Skill 做匹配及定向改稿。也可用 [虛構 CSV](assets/jobs.csv) 從匯入流程開始。
