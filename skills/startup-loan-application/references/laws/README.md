# 法規版本控管

這個資料夾存三種創業貸款的法規全文快照，以及一份版本清單。目的是在法規修正時，能看出改了哪幾條，並知道 `rules.md` 和 `validate.py` 有哪些地方要跟著改。

| 檔案 | 內容 |
|---|---|
| `laws.json` | 版本清單：`rules_checked`（查核日期）、各法規的來源網址、最新修正日期、條文 hash、擷取日期，以及各申請書範本的版本 |
| `micro.md` | 微型創業鳳凰貸款要點 |
| `ei.md` | 就業保險失業者創業協助辦法 |
| `senior.md` | 失業中高齡者及高齡者創業貸款及利息補貼要點 |

`*.md` 由 `scripts/laws.py snapshot` 產生，不要手改。檔名固定，法規修正時直接覆寫，修正內容交給 git 歷史保存。

## 欄位說明

- `rules_checked`：`rules.md` 最後一次依法規全文核對的日期（民國年）。`validate.py`、`checklist.py` 和對使用者說明的查核日期都讀這個欄位。**只有實際核對過 rules.md 才更新它**，單純重新擷取法規不算。
- `rate`：官網貸款介紹頁範例的年利率與日期，由 `laws.py snapshot` 自動更新。`validate.py` 的預設利率讀這個欄位。利率是機動的，送件前要再確認。
- `laws[].amended`：程式從沿革最後一筆自動取出的修正日期。
- `laws[].effective`：生效日，手動填寫（各法規寫法不一，就保辦法的施行日寫在最後一條）。
- `laws[].sha256`：去掉所有空白後，沿革加上全文的 SHA-256。用來判斷條文有沒有變動，不看網頁的「更新日期」。
- `forms[]`：官網申請書範本的版本，手動維護。

## 定期檢查

```bash
cd skills/startup-loan-application
python3 scripts/laws.py snapshot
```

- 結束代碼 0：條文與利率都沒有變動。
- 結束代碼 1：有變動。只有利率變動時，`laws.json` 已自動更新，不用改其他檔案；條文變動時，已覆寫對應的 `.md`，照下一節處理。
- 結束代碼 2：擷取失敗，可能是網路問題，或 beboss 網站改了版型，要修 `laws.py` 的 `parse()`。

## 法規修正時的步驟

1. 執行 `python3 scripts/laws.py snapshot`，再用 `git diff references/laws/` 看改了哪幾條。
2. 依變動的條文更新 `rules.md`。目前只有「額度說明」標了條號，其他規則請用關鍵字（例如「十八小時」「五人」）在 rules.md 裡找對應段落，順手補上條號。
3. 如果額度、員工數等數字改了，同步更新 `scripts/validate.py` 開頭的常數，並跑一次 skills/README.md 的自動測試。
4. 更新 `laws.json`：
   - 填入新的 `effective`。
   - 把 `rules_checked` 改成今天的民國日期。
5. 到官網下載專區確認申請書範本有沒有換版，有的話更新 `forms[]`，並把新範本放進 repo 根目錄的 `申請書/`。
6. 把以上變動放在同一個 commit，訊息寫明法規名稱和修正日期。

## 新舊法規過渡

新法生效前已送件的案子，可能仍適用舊規則。目前 `validate.py` 只套用最新規則；遇到這種案子時，請使用者向分署確認，必要時再加上依送件日期選用規則版本的功能。
