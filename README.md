# 創業貸款申請助手

一個 Claude skill，協助台灣創業者申請勞動部的三種創業貸款：

- 微型創業鳳凰貸款
- 就業保險失業者創業貸款
- 失業中高齡者及高齡者創業貸款

它會先判斷申請人符合哪一種貸款，再收集並驗證資料，最後把資料填進官方的 .docx 申請書。完成後交給申請人三樣東西：

- 填好的申請書
- 送件前的待辦清單
- 可以中斷後接著做的 `申請資料.json`

> 本工具不是勞動部的官方工具。能不能貸到款，由審查會議和承貸銀行決定。

## 目錄

| 路徑 | 內容 |
|---|---|
| [`skills/startup-loan-application/`](skills/startup-loan-application/) | skill 本體：流程規則、法規快照、驗證與填寫程式、測試案例 |
| [`申請書/`](申請書/) | 官網下載的三種申請書 .docx，以及三份申請書的比對筆記 |
| [`範本/`](範本/) | 105 年版申請書的書寫範例 PDF，只當歷史參考 |
| [`影片/`](影片/) | 教學影片的旁白稿、分鏡與說明欄文字 |

## 開始使用

1. 下載 [startup-loan-application.zip](https://github.com/snlienz/startup-loan-assistant/releases/latest/download/startup-loan-application.zip)，不用解壓縮。
2. 在 Claude 的設定裡，開啟「程式碼執行」（Code execution and file creation）。
3. 到 [Skills 頁面](https://claude.ai/customize/skills/yours)上傳這個 zip。免費方案也可以用。
4. 到[官網下載專區](https://beboss.wda.gov.tw/News.aspx?n=141&sms=9113)下載最新版的申請書。
5. 開一個新對話，輸入「我想申請微型創業鳳凰貸款」。

自行打包、執行測試案例、規則更新步驟，寫在 [skills/README.md](skills/README.md)。
