# Skills

## startup-loan-application：創業貸款申請書助手

帶創業者判斷適用哪一種勞動部創業貸款（微型創業鳳凰、就業保險失業者、失業中高齡者及高齡者），收集並驗證資料，再把資料填進學員自己上傳的官方 .docx 範本。產出內容如下：

- 填好的申請書
- 送件前待辦清單
- 可中斷續做的 `申請資料.json`

### 安裝到 claude.ai

1. 從 [Releases](https://github.com/snlienz/startup-loan-assistant/releases/latest) 下載 `startup-loan-application.zip`，不用解壓縮。
2. 在 Claude 的設定裡，開啟「程式碼執行」（Code execution and file creation）。
3. 到 [Skills 頁面](https://claude.ai/customize/skills/yours)上傳 zip。組織帳號可由管理員統一安裝。
4. 開新對話，輸入例如「我想申請微型創業鳳凰貸款」即可啟動。

按鈕名稱可能隨 Claude 更新而不同，以[官方說明](https://support.claude.com/en/articles/12512180-use-skills-in-claude)為準。

修改 skill 後要自行打包時：

```bash
mkdir -p dist && cd skills && rm -f ../dist/startup-loan-application.zip && zip -r ../dist/startup-loan-application.zip startup-loan-application -x '*/__pycache__/*' '*.DS_Store'
```

### 目錄

| 路徑 | 內容 |
|---|---|
| `SKILL.md` | 流程與行為規則 |
| `references/rules.md` | 三種貸款的資格、額度、利率、補貼，以及審查實務提醒（附來源與查核日期） |
| `references/laws/` | 三種貸款的法規全文快照與版本清單 `laws.json`（含查核日期、目前利率、申請書版本） |
| `references/plan-guide.md` | 計畫書各欄要問到的重點 |
| `references/data-schema.md` | `申請資料.json` 欄位說明 |
| `scripts/validate.py` | 資格與品質驗證、財務與月還款試算 |
| `scripts/build_plan.py` | 把申請資料轉成填寫計畫 |
| `scripts/fill_docx.py`、`scripts/docx_ops.py` | 依標籤文字填寫 .docx；找不到標籤就不輸出 |
| `scripts/inspect_docx.py` | 判斷範本種類、列出標籤、核對勾選結果 |
| `scripts/checklist.py` | 產生送件前待辦清單 |
| `scripts/laws.py` | 擷取法規全文與利率、比對是否變動 |
| `examples/` | 虛擬測試案例 |

### 測試案例（皆為虛擬資料）

| 檔案 | 預期結果 |
|---|---|
| `case1-dessert-studio-micro.json`（小森手作甜點工作室） | 微型，驗證通過，產出整套文件 |
| `case2-plumbing-micro-ineligible.json`（阿德水電行） | 微型資格不符（40 歲男性），驗證回傳 exit 2 |
| `case2-plumbing-ei.json`（阿德水電行） | 同一人改申請就保（離職 20 天後才登記），驗證通過並產出 |
| `case3-pet-grooming-low-profit.json`（毛孩美容坊） | 平均利潤低於月還款 2 倍，驗證回傳 exit 1，需修正後才產出 |
| `case4-breakfast-senior.json`（安心早餐店） | 中高齡，與 29 歲以下青年共同創業，驗證通過並產出 |

自動測試（案例結果、邊界條件、三種範本實際填寫；需要 `python-docx`，沒有時略過填表測試）：

```bash
python3 skills/tests/test_skill.py
```

手動執行單一案例：

```bash
cd skills/startup-loan-application
python3 scripts/validate.py examples/case1-dessert-studio-micro.json
python3 scripts/build_plan.py examples/case1-dessert-studio-micro.json /tmp/plan.json
python3 scripts/fill_docx.py ../../申請書/微型創業鳳凰貸款申請書\(115-08-03更新\).docx /tmp/plan.json /tmp/out.docx
```

### 規則更新

先跑 `python3 scripts/laws.py snapshot` 檢查法規條文和利率有沒有變動（利率會自動更新），完整步驟見 [references/laws/README.md](startup-loan-application/references/laws/README.md)。

勞動部改版時，需要更新：
- `references/rules.md`
- `scripts/validate.py` 開頭的常數：`MAX_LOAN`、`MAX_EMPLOYEES` 等
- `references/laws/laws.json` 的 `rules_checked`（查核日期只記在這裡，validate.py 會讀它）

範本改版時通常不用改程式。`fill_docx.py` 會指出找不到的標籤，skill 會依新範本修正 `plan.json`。
