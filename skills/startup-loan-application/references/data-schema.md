# 申請資料.json 欄位說明

完整範例見 `examples/case1-dessert-studio-micro.json`。

格式規則：
- **日期一律用西元**：日期寫 `YYYY-MM-DD`，月份寫 `YYYY-MM`。產出文件時腳本會自動轉成民國年。
- **金額一律用整數（元）**，不加逗號、不寫「萬」。
- 不知道的欄位填 `null`，不要猜。
- 計畫書文字中還沒定的內容寫成 `【待補：…】`，驗證時會被擋下。

## meta

| 欄位 | 說明 |
|---|---|
| `loan_type` | `micro`（微型創業鳳凰）、`ei`（就業保險失業者）、`senior`（失業中高齡者及高齡者） |
| `application_date` | 預計送件日 |
| `privacy_mode` | `placeholder`（預設：身分證字號、配偶身分證字號、戶籍地址留白給申請人手寫）或 `full` |
| `is_additional_loan` | 是否為增貸 |
| `prior_loans` | 過去獲貸紀錄，每筆為 `{type, amount, repaid, same_business}`；增貸時本事業前次貸款填 `same_business: true`，負責人用其他事業借的填 `false` |
| `interest_rate` | 年利率小數，例 `0.0242`。省略時用 `references/laws/laws.json` 的 `rate`；學員查到較新的利率才填 |

## business

| 欄位 | 說明 |
|---|---|
| `name` | 事業名稱全銜，要和登記文件完全一致 |
| `registration_type` | `company`、`business`（商業登記）、`llp`（有限合夥；senior 沒有這個選項）、`filing`（立案）、`tax_only`（依商業登記法第五條得免申請商業登記的小規模商業，例如攤販、家庭手工業、民宿；只有稅籍登記；額度上限 50 萬） |
| `small_business_kind` | 只用於 `tax_only`，填範本上的原文：攤販、家庭農林漁牧業者、家庭手工業者、民宿經營者、每月銷售額未達營業稅起徵點者 |
| `established_date` | 設立登記日：**政府核准公文的發文日期** |
| `tax_registration_date` | 稅籍登記日 |
| `owner_registered_date` | 登記為負責人的日期（ei 必填；也用來判斷 14 日條件） |
| `owner_tax_registered_date` | 稅籍上登記為負責人的日期（ei 用） |
| `unified_no`、`filing_no` | 統一編號、立案編號 |
| `franchise` | 加盟事業填 `{hq_name}`，否則 `null` |
| `addresses.registered`／`operating`／`warehouse` | 每筆為 `{zip, address, phone, rented, ping, rent}`；承租時 `rented: true`，並要填坪數與月租金。自有或借用時可填 `owner_type`，例「自有」「父母無償提供」 |
| `main_products` | 主要產品或業務，一句話 |
| `employees` | 全職員工數，不含負責人 |
| `planned_hires` | 預計招聘人數 |
| `business_items` | 營業項目清單，每項為「代碼 名稱」，要包含 ZZ99999 |
| `permits` | 營業項目含許可業務（代碼尾碼多為 1）時，填已取得的許可文件名稱清單 |

## owner

| 欄位 | 說明 |
|---|---|
| `name`、`sex`（`F`／`M`）、`birth_date` | 姓名、性別、生日 |
| `nationality` | `citizen`、`mainland_spouse`、`foreign_spouse` |
| `outlying_island` | 是否設籍離島 |
| `id_no`、`household_address` | 只在 `privacy_mode: full` 時填寫 |
| `phone`、`mobile`、`email`、`fax` | 手機必填 |
| `marital`、`spouse` | `marital` 填 `single` 或 `married`（分居算已婚，離婚算單身）。已婚時 `spouse` 填 `{name, id_no, job, phone, mobile}` |
| `mailing_address` | `{zip, address}` |
| `contacts` | 聯絡親友 1–2 位，每位為 `{name, relation, phone}` |
| `unemployment_period` | 最近一次失業週期：`<1m`、`1-6m`、`6-12m`、`1-3y`、`3y+` |
| `identity` | 只有 micro 使用：一般身分、特殊境遇家庭、家庭暴力被害人、職災戶、犯罪被害人、低收入戶、災害受災者、獨力負擔家計者 |
| `identity_proof` | 非一般身分時，填證明文件名稱 |
| `other_identities` | 選項依範本而定，見 `scripts/build_plan.py` 的 `OTHER_IDENTITY` |
| `other_identity_proof` | 有填 `other_identities` 時，填證明文件名稱 |
| `education` | 國小及以下、國中、高中職、專科、大學、碩士及以上 |
| `experience` | 經歷，每筆為 `{employer, title, start, end}`，時間近的在前 |
| `training` | 職業訓練，每筆為 `{org, category, start, end, proof}`；`proof` 必填 |
| `course` | 創業課程，`{hours, completed_date}` |
| `insurance` | `{ever_employment_insurance, last_insured_end, insured_at_registration, no_work_proof}`，依勞保投保明細填寫。`last_insured_end` 是登記為負責人前最後一次投保的結束日，投保在公司行號或職業工會都算；仍在投保時填登記前一天 |
| `other_business_roles` | 是否同時擔任其他事業的負責人、合夥人或董監事 |
| `public_official` | 是否為公職人員或其關係人 |
| `youth_partner` | 只用於 senior：與 29 歲以下青年共同創業時填 `{name, relation, phone, birth_date, is_relative}` |

## finance

| 欄位 | 說明 |
|---|---|
| `source` | `401`、`403`、`405`、`內帳及存摺` 或 `預估` |
| `owner_salary_included` | 營業費用是否已含負責人自己的薪資（必須為 `true`） |
| `note` | 首月不是設立當月、有籌備期，或部分月份是預估時的說明 |
| `first_month_note_needed` | 首月不是設立當月時設為 `true` |
| `months` | **連續 12 個月**，每月為 `{month, revenue, cost, expenses, estimated}`。401 表兩個月申報一次，金額要除以 2 拆成單月 |

## funding、debts

| 欄位 | 說明 |
|---|---|
| `funding` | `{rosca, relatives, bank, other: {name, amount} 或 null, pending_other_loan: {name, amount} 或 null}`。自備金額會自動取「現有設備小計」，尚需資金會自動取「申請貸款金額」 |
| `debts.credit_report_date` | 聯徵報告日期 |
| `debts.none` | 沒有借貸時為 `true` |
| `debts.items` | 每筆為 `{kind, name, amount, purpose, monthly}`，**依聯徵上的現有餘額填寫**；不動產貸款另依建物登記謄本核對。每種只有 1 欄（政府貸款 2 欄），筆數較多時合併。信用卡每月繳清時，`monthly` 填 `"當月繳清"`。政府貸款與其他要填 `name`。`kind` 可以是：企業貸款、政府貸款、不動產貸款、動產貸款、一般信用貸款、現金卡貸款、信用卡、其他 |
| `debts.credit_issues` | 法規列為不予核貸的信用狀況清單（退票或拒絕往來、債務逾期、信用卡強制停卡）；**問過且都沒有時填 `[]`**，還沒問時省略 |
| `debts.repayment_source` | 營業利潤不夠同時負擔本貸款與既有借貸時，說明既有借貸由什麼收入償還 |

## 設備與週轉金

每筆都是 `{item, qty, unit, unit_price, note}`。

| 欄位 | 說明 |
|---|---|
| `existing_equipment` | 已買、看得到的東西，小計就是自備金額 |
| `equipment_to_buy` | 另加 `quote: {title, online, url}`。抬頭須為事業名稱或負責人；網購填 `online: true` 並附網址 |
| `working_capital` | 另加 `category`（`salary`、`rent`、`utility`、`purchase`、`other`）、`months`（預設 3）、`proof`（單據名稱）；超過 3 個月要加 `reason`。負責人自己的薪資列入時加 `owner_salary: true`，不計入員工人數 |

## loan、plan

| 欄位 | 說明 |
|---|---|
| `loan` | `{amount, years, bank, branch, purpose_text}`。`amount` 必須等於「設備＋週轉金」，超過上限時寫上限金額。增貸時 `purpose_text` 要寫出「前次」的成效與這次的差異 |
| `plan.products` | 產品或服務內容與售價，要有「元」 |
| `plan.hours` | 營業時間、尖峰時段、人潮特性 |
| `plan.customers` | 現有或潛在客源、訂單 |
| `plan.partnership` | 共同經營與分工；沒有共同經營者時留空（senior 與青年共同創業時必填） |
| `plan.market` | 目標市場、定價、銷售方式、競爭優勢 |
| `plan.outlook` | 市場潛力與未來 3 年展望 |
| `plan.repayment` | 償貸計畫：第 1 年營業利潤、還款來源、是否能按月攤還 |
| `plan.autobiography` | 自傳簡述（含創業動機），由申請人自己寫 |

各欄要寫到哪些重點，見 [plan-guide.md](plan-guide.md)。

多行文字用 `\n` 分行。
