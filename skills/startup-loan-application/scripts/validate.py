"""驗證「申請資料.json」：資格（硬性）、品質（要先修正）、財務計算。

用法：
    python3 scripts/validate.py 申請資料.json            # 驗證並列出所有問題
    python3 scripts/validate.py 申請資料.json --finance  # 只印財務分析與月還款試算

結束代碼：0＝全部通過；1＝有品質問題（陪學員修正後重跑）；2＝資格不符（不能申請這種貸款）。
日期一律用西元 YYYY-MM-DD（月份用 YYYY-MM），產出文件時才轉民國年。
規則依據 references/rules.md，查核日期見 references/laws/laws.json 的 rules_checked。
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

# 查核日期與利率統一記在版本清單 references/laws/laws.json，不要在這裡寫死
_MANIFEST = json.loads(
    (Path(__file__).resolve().parent.parent / "references" / "laws" / "laws.json").read_text(encoding="utf-8")
)
RULES_CHECKED = _MANIFEST["rules_checked"]
DEFAULT_RATE = _MANIFEST["rate"]["annual"]      # 年利率，機動，使用前請學員確認
RATE_AS_OF = _MANIFEST["rate"]["as_of"]
MAX_LOAN = {"normal": 2_000_000, "tax_only": 500_000}
MAX_EMPLOYEES = 4
LOAN_NAMES = {"micro": "微型創業鳳凰貸款", "ei": "就業保險失業者創業貸款", "senior": "失業中高齡者及高齡者創業貸款"}
BANKS = ["臺灣銀行", "臺灣土地銀行", "臺灣中小企業銀行", "合作金庫商業銀行", "第一商業銀行", "彰化商業銀行", "華南商業銀行"]
# 前後文排除「營運費用」「教學費用」「每月費用」這類剛好含有禁用字的詞；廣告招牌、看板是看得到的實物，可以列
BANNED_USE = re.compile(r"(?<!營)運費|(?<!教)學費|廣告(?!招牌|看板|燈箱|立牌)|(?<!每)月費|(?<!每)年費|記帳|登記費|還款|清償")
DEBT_KINDS = ["企業貸款", "政府貸款", "不動產貸款", "動產貸款", "一般信用貸款", "現金卡貸款", "信用卡", "其他"]
PAID_IN_FULL = "當月繳清"        # 信用卡每月全額繳清時，monthly 填這四個字
PLACEHOLDER = "【待補"


def d(s):
    return date.fromisoformat(s) if s else None


def age_on(birth, on):
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


def years_between(a, b):
    """a 到 b 經過幾年（含小數，用來判斷是否超過 5 年）。"""
    return (b - a).days / 365.2425


def add_months(ym, k):
    y, m = map(int, ym.split("-"))
    m += k
    return f"{y + (m - 1) // 12:04d}-{(m - 1) % 12 + 1:02d}"


def monthly_payment(principal, annual_rate, years):
    r, n = annual_rate / 12, years * 12
    if principal <= 0:
        return 0
    return round(principal * r / (1 - (1 + r) ** -n)) if r else round(principal / n)


# ---------- 計算 ----------

def finance_summary(data):
    fin = data["finance"]
    months = fin["months"]
    rows = []
    for m in months:
        gross = m["revenue"] - m["cost"]
        rows.append({**m, "gross": gross, "profit": gross - m["expenses"]})

    def total(rs):
        keys = ["revenue", "cost", "gross", "expenses", "profit"]
        return {k: sum(r[k] for r in rs) for k in keys}

    periods = {
        "first": (rows[0]["month"], rows[0]["month"], total(rows[:1])),
        "m1_6": (rows[0]["month"], rows[5]["month"], total(rows[:6])) if len(rows) >= 6 else None,
        "m1_12": (rows[0]["month"], rows[11]["month"], total(rows[:12])) if len(rows) >= 12 else None,
    }
    loan = data.get("loan", {})
    amount = loan.get("amount") or 0
    rate = data["meta"].get("interest_rate", DEFAULT_RATE)
    pay = monthly_payment(amount, rate, loan.get("years", 7))
    avg_profit = round(sum(r["profit"] for r in rows) / len(rows)) if rows else 0
    # 既有借貸的月還款；信用卡當月繳清屬生活開支，不算
    debt_pay = sum(i["monthly"] for i in data.get("debts", {}).get("items", [])
                   if i.get("kind") != "信用卡" and isinstance(i.get("monthly"), int))
    return {"rows": rows, "periods": periods, "monthly_payment": pay, "rate": rate,
            "debt_payment": debt_pay, "avg_monthly_profit": avg_profit, "ratio": (avg_profit / pay) if pay else None}


def funding_summary(data):
    def amt(i):
        return i["qty"] * i["unit_price"] * i.get("months", 1)

    existing = sum(amt(i) for i in data.get("existing_equipment", []))
    equip = sum(amt(i) for i in data.get("equipment_to_buy", []))
    wc = sum(amt(i) for i in data.get("working_capital", []))
    biz = data["business"]
    cap = MAX_LOAN["tax_only" if biz.get("registration_type") == "tax_only" else "normal"]
    prior = sum(p["amount"] for p in data["meta"].get("prior_loans", []) if p.get("same_business"))
    allowed = cap - prior
    others = data.get("funding", {})
    other_total = sum(others.get(k, 0) for k in ("rosca", "relatives", "bank")) + (others.get("other") or {}).get("amount", 0)
    need = min(equip + wc, allowed)
    return {"existing": existing, "equip": equip, "wc": wc, "need_total": equip + wc,
            "cap": cap, "prior": prior, "allowed": allowed, "loan_amount": need,
            "others": other_total, "plan_total": existing + other_total + need, "amt": amt}


# ---------- 驗證 ----------

class Report:
    def __init__(self):
        self.elig, self.quality = [], []

    def no(self, msg):        # 資格不符
        self.elig.append(msg)

    def fix(self, msg):       # 品質問題
        self.quality.append(msg)


def check_eligibility(data, rep):
    meta, owner, biz = data["meta"], data["owner"], data["business"]
    kind = meta["loan_type"]
    today = d(meta["application_date"])
    birth = d(owner.get("birth_date"))
    age = age_on(birth, today) if birth else None
    ins = owner.get("insurance", {})

    if kind == "micro":
        if age is None:
            rep.fix("缺出生日期，無法判斷年齡資格，請補上")
        else:
            ok = (owner.get("sex") == "F" and 18 <= age < 45) or (45 <= age <= 65) \
                 or (owner.get("outlying_island") and 18 <= age <= 65)
            if not ok:
                rep.no(f"微型創業鳳凰限：未滿 45 歲成年女性、45–65 歲者、或 65 歲以下設籍離島者；"
                       f"申請人 {age} 歲、性別 {owner.get('sex')}、離島設籍 {bool(owner.get('outlying_island'))}，不符")
        if owner.get("nationality", "citizen") != "citizen":
            rep.no("微型創業鳳凰限本國國民")
    if kind == "senior":
        if age is None:
            rep.fix("缺出生日期，無法判斷年齡資格，請補上")
        elif age < 45:
            rep.no(f"失業中高齡者及高齡者創業貸款限年滿 45 歲（申請人 {age} 歲）")
        if owner.get("nationality", "citizen") not in ("citizen", "mainland_spouse", "foreign_spouse"):
            rep.no("國籍或居留身分不符")
        if ins.get("insured_at_registration") is None:
            rep.fix("缺「登記為負責人時是否仍有勞保投保紀錄」（owner.insurance.insured_at_registration），無法判斷失業條件，請依投保明細填寫")
        elif ins["insured_at_registration"]:
            rep.no("登記為負責人前仍有勞保投保紀錄（有工作事實），不符；若只是職訓投保、裁減續保或職災續保，請改填 false 並準備證明")
        yp = owner.get("youth_partner")
        if yp:
            ya = age_on(d(yp["birth_date"]), today)
            if ya > 29:
                rep.no(f"共同創業青年須 29 歲以下（目前 {ya} 歲），不能享 3 年補貼，請取消共同創業勾選")
            if yp.get("is_relative"):
                rep.no("共同創業青年不可是配偶或規定範圍內的親屬")
    if kind == "ei":
        if owner.get("nationality", "citizen") != "citizen":
            rep.no("就業保險失業者創業貸款限本國國民")
        if not ins.get("ever_employment_insurance"):
            rep.no("必須曾參加就業保險")
        reg = d(biz.get("owner_registered_date"))
        end = d(ins.get("last_insured_end"))
        if not reg:
            rep.fix("缺「登記為負責人的日期」，無法判斷 14 日條件，請補上")
        elif not end:
            if not meta.get("is_additional_loan"):
                rep.fix("缺最後投保日（owner.insurance.last_insured_end），無法判斷 14 日條件；請依投保明細填寫，投保在公司行號或職業工會都算")
        elif (reg - end).days < 15 and not ins.get("no_work_proof"):
            rep.no(f"登記為負責人（{reg}）前 14 日內仍有投保紀錄（最後投保日 {end}），不符；"
                   "若那段投保只是職訓或裁減續保，請準備證明並把 no_work_proof 設為 true")

    if kind in ("micro", "senior"):
        est = d(biz.get("established_date"))
        if not est:
            rep.fix("缺設立登記日期（政府核准公文發文日），無法判斷是否未超過 5 年，請補上")
        elif years_between(est, today) > 5:
            rep.no(f"事業設立已超過 5 年（設立日 {est}）")
        if biz.get("employees", 0) > MAX_EMPLOYEES:
            rep.no(f"員工數（不含負責人）須未滿 5 人，目前 {biz.get('employees')} 人")

    c = owner.get("course", {})
    if not meta.get("is_additional_loan"):
        if c.get("hours") is None:
            rep.fix("缺創業研習課程時數，請補上（需滿 18 小時）")
        elif c["hours"] < 18:
            rep.no(f"創業研習課程需滿 18 小時（目前 {c['hours']} 小時）")
        elif not c.get("completed_date"):
            rep.fix("缺創業課程完成日，無法判斷是否在 3 年內，請補上")
        elif years_between(d(c["completed_date"]), today) > 3:
            rep.no("創業課程已超過 3 年，需重新上課")
    if owner.get("other_business_roles"):
        rep.no("負責人同時擔任其他事業的負責人／合夥人／董監事，不符")

    others = {"micro": ("ei", "senior"), "ei": ("micro", "senior"), "senior": ("micro", "ei")}[kind]
    for p in meta.get("prior_loans", []):
        if p["type"] in others and not p.get("repaid"):
            rep.no(f"曾獲「{LOAN_NAMES[p['type']]}」且尚未清償，不得申請")
        elif p["type"] == kind and kind in ("micro", "ei") and not p.get("same_business") and not p.get("repaid"):
            rep.no(f"負責人曾以其他事業獲得「{LOAN_NAMES[kind]}」且尚未清償，不得申請（若其實是同一事業增貸，請把 same_business 設為 true）")
    adds = [p for p in meta.get("prior_loans", []) if p.get("same_business") and p["type"] == kind]
    if meta.get("is_additional_loan") and len(adds) >= 3:
        rep.no("增貸以 2 次為限，已用完")

    issues = data.get("debts", {}).get("credit_issues")
    if issues is None:
        rep.fix("還沒確認信用狀況：請問事業與負責人有無退票或拒絕往來、債務逾期、信用卡遭強制停卡；都沒有時把 debts.credit_issues 設為 []")
    elif issues:
        rep.no(f"有法規列為不予核貸的信用狀況：{'、'.join(issues)}；需先處理完畢，並請向分署確認後再申請")


def blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def check_quality(data, rep):
    meta, owner, biz = data["meta"], data["owner"], data["business"]
    full = meta.get("privacy_mode", "placeholder") == "full"
    today = d(meta["application_date"])

    # 必填
    required = [("business.name", biz.get("name")), ("business.main_products", biz.get("main_products")),
                ("owner.name", owner.get("name")), ("owner.mobile", owner.get("mobile")),
                ("owner.unemployment_period", owner.get("unemployment_period")),
                ("owner.education", owner.get("education")), ("owner.marital", owner.get("marital"))]
    if full:
        required += [("owner.id_no", owner.get("id_no")), ("owner.household_address", owner.get("household_address")),
                     ("owner.mailing_address", owner.get("mailing_address"))]
    for k, v in required:
        if blank(v):
            rep.fix(f"{k} 不可空白")
    if not biz.get("business_items"):
        rep.fix("營業項目不可空白（照登記核准文件，或用營業項目代碼檢索系統查詢，記得加 ZZ99999）")
    if len(owner.get("contacts", [])) < 1 or any(blank(c.get("name")) or blank(c.get("phone")) for c in owner.get("contacts", [])):
        rep.fix("聯絡親友至少 1 位，姓名與電話不可空白")
    if owner.get("marital") == "married" and full and blank((owner.get("spouse") or {}).get("name")):
        rep.fix("已婚需填配偶資料（分居也算已婚）")
    op = (biz.get("addresses") or {}).get("operating") or {}
    if blank(op.get("address")):
        rep.fix("營運地／店面地址不可空白（與登記地相同也要填）")
    for key, a in (biz.get("addresses") or {}).items():
        if a and a.get("rented") and (not a.get("ping") or not a.get("rent")):
            rep.fix(f"{key} 為承租，需註明坪數與月租金")
    if meta["loan_type"] == "micro" and owner.get("identity", "一般身分") != "一般身分" and not owner.get("identity_proof"):
        rep.fix(f"身分別「{owner.get('identity')}」需附證明文件（家暴被害人要法院判決）")

    if owner.get("other_identities") and blank(owner.get("other_identity_proof")):
        rep.fix(f"其他身分別勾了「{'、'.join(owner['other_identities'])}」，需附證明文件（填在 owner.other_identity_proof）；沒有證明就不要勾")
    for t in owner.get("training", []):
        if blank(t.get("proof")):
            rep.fix(f"職業訓練「{t.get('category')}」需註明證明文件（結訓證書、技術士證或學習紀錄）")
    permits = [i for i in biz.get("business_items", []) if re.match(r"[A-Z]{1,2}\d{4,5}1(?!\d)", i)]
    if permits and not biz.get("permits"):
        rep.fix(f"營業項目「{'、'.join(permits)}」代碼尾碼為 1，多屬許可業務；請確認已取得許可並填在 business.permits（文件名稱清單）")

    # 租金一致：週轉金的租金要和營業場所月租金相同
    rents = {a.get("rent") for a in (biz.get("addresses") or {}).values() if a and a.get("rented")}
    for i in data.get("working_capital", []):
        if i.get("category") == "rent" and rents and i["unit_price"] not in rents:
            rep.fix(f"週轉金租金每月 {i['unit_price']:,} 元，和營業場所月租金 {'／'.join(f'{r:,}' for r in rents)} 元不一致，請以租約為準")

    # 勞保投保資料：用來確認是否其實更適合申請就保（補貼 3 年）
    if not owner.get("insurance"):
        rep.fix("缺勞保投保資料（最後投保日、是否曾參加就業保險）；請提供，用來確認是否可改申請補貼較長的貸款")

    # 員工人數一致
    staff = sum(i["qty"] for i in data.get("working_capital", []) if i.get("category") == "salary" and not i.get("owner_salary"))
    emp = biz.get("employees", 0)
    hires = biz.get("planned_hires", 0)
    if staff > emp + hires:
        rep.fix(f"週轉金薪資人數 {staff} 人 > 現有員工 {emp} + 預計招聘 {hires}，前後不一致")
    if emp + hires > MAX_EMPLOYEES:
        rep.fix(f"現有員工加預計招聘共 {emp + hires} 人，超過 4 人上限")

    # 財務分析
    fin = data.get("finance", {})
    months = fin.get("months", [])
    if len(months) != 12:
        rep.fix(f"財務分析需要連續 12 個月的明細（目前 {len(months)} 個月）")
    else:
        for i, m in enumerate(months):
            if not re.fullmatch(r"\d{4}-\d{2}", m.get("month", "")):
                rep.fix(f"第 {i + 1} 個月的月份格式要是 YYYY-MM（完整月份）")
            elif i and m["month"] != add_months(months[0]["month"], i):
                rep.fix("財務分析月份須連續")
                break
            for k in ("revenue", "cost", "expenses"):
                if not isinstance(m.get(k), int):
                    rep.fix(f"{m.get('month')} 的 {k} 必須是到「元」的整數")
        est = [m for m in months if m.get("estimated")]
        if len(est) >= 6 and len({m["revenue"] for m in est}) == 1:
            rep.fix("預估月份的營收全部相同（等於首月×N），請依行銷計畫呈現合理成長")
        if fin.get("owner_salary_included") is not True:
            rep.fix("營業費用需包含負責人自己的合理薪資，請確認後把 finance.owner_salary_included 設為 true")
        if fin.get("first_month_note_needed") and blank(fin.get("note")):
            rep.fix("首月不是事業設立當月，需加註說明（例：前 N 個月為籌備期）")

    # 資金
    fs = funding_summary(data)
    if fs["need_total"] <= 0:
        rep.fix("尚需資金用途（生財設備＋週轉金）不可為 0")
    if fs["allowed"] <= 0:
        rep.fix("已獲貸金額已達上限，無法再申請")
    loan = data.get("loan", {})
    if loan.get("amount") != fs["loan_amount"]:
        rep.fix(f"申請貸款金額應為 {fs['loan_amount']:,} 元（設備 {fs['equip']:,} + 週轉金 {fs['wc']:,}，上限 {fs['allowed']:,}），目前填 {loan.get('amount')}")
    if not 1 <= loan.get("years", 0) <= 7:
        rep.fix("貸款期間須為 1–7 年")
    if loan.get("bank") not in BANKS or blank(loan.get("branch")):
        rep.fix(f"承貸銀行須為 7 家之一並填分行：{'、'.join(BANKS)}")
    if blank(loan.get("purpose_text")):
        rep.fix("「貸款用途及預計實質提升效益」不可空白")
    if meta.get("is_additional_loan") and "前次" not in (loan.get("purpose_text") or ""):
        rep.fix("增貸需在貸款用途中說明與前次申請的差異（前次貸款成效、這次為何需要）")

    names = {biz.get("name"), owner.get("name")}
    for i in data.get("equipment_to_buy", []):
        q = i.get("quote") or {}
        if not q:
            rep.fix(f"「{i['item']}」沒有估價單")
            continue
        if q.get("title") not in names:
            rep.fix(f"「{i['item']}」估價單抬頭「{q.get('title')}」須為事業名稱或負責人本人")
        if q.get("online") and blank(q.get("url")):
            rep.fix(f"「{i['item']}」為網購，需附含完整網址的整頁截圖")
    for group in ("existing_equipment", "equipment_to_buy", "working_capital"):
        for i in data.get(group, []):
            if BANNED_USE.search(i["item"]):
                rep.fix(f"「{i['item']}」不能列入資金用途或設備（運費、學費、廣告、月費、記帳、清償債務等）")
    for i in data.get("working_capital", []):
        mo = i.get("months", 1)
        if mo > 6:
            rep.fix(f"週轉金「{i['item']}」超過 6 個月")
        elif mo > 3 and blank(i.get("reason")):
            rep.fix(f"週轉金「{i['item']}」為 {mo} 個月，超過 3 個月需說明理由")
        if blank(i.get("proof")):
            rep.fix(f"週轉金「{i['item']}」需註明單據（租約、轉帳證明、繳費單、進貨單據）")

    # 聯徵與借貸
    debts = data.get("debts", {})
    crd = d(debts.get("credit_report_date"))
    if not crd:
        rep.fix("需先申請聯徵報告（事業＋負責人各 1 份），借貸情況要依報告填寫")
    elif (today - crd).days > 90:
        rep.fix(f"聯徵報告（{crd}）已超過 3 個月，請重新申請")
    if not debts.get("none") and not debts.get("items"):
        rep.fix("借貸情況請勾「無借貸」或依聯徵逐項填寫")
    kinds = [it.get("kind") for it in debts.get("items", [])]
    for it in debts.get("items", []):
        kind_ok = it.get("kind") in DEBT_KINDS
        if not kind_ok:
            rep.fix(f"借貸種類「{it.get('kind')}」不在申請書選項中，請改用：{'、'.join(DEBT_KINDS)}")
        full_pay = it.get("kind") == "信用卡" and it.get("monthly") == PAID_IN_FULL
        if not isinstance(it.get("amount"), int) or not (isinstance(it.get("monthly"), int) or full_pay):
            rep.fix(f"借貸「{it.get('kind')}」金額與月還需填到元（信用卡每月全額繳清時，月還可填「{PAID_IN_FULL}」）")
        if it.get("kind") in ("政府貸款", "其他") and blank(it.get("name")):
            rep.fix(f"借貸「{it['kind']}」需填貸款名稱")
    for k in DEBT_KINDS:
        most = 2 if k == "政府貸款" else 1
        if kinds.count(k) > most:
            rep.fix(f"「{k}」有 {kinds.count(k)} 筆，申請書只有 {most} 欄，請合併成 {most} 筆（金額與月還相加，用途寫清楚）")

    # 計畫書
    plan = data.get("plan", {})
    need = ["products", "hours", "customers", "market", "outlook", "repayment", "autobiography"]
    if meta["loan_type"] == "senior" and owner.get("youth_partner"):
        need.append("partnership")
    for k in need:
        v = plan.get(k)
        if blank(v):
            rep.fix(f"計畫書 plan.{k} 不可空白")
        elif PLACEHOLDER in v:
            rep.fix(f"計畫書 plan.{k} 還有【待補】內容")
    if not blank(plan.get("products")) and not re.search(r"\d+\s*元", plan["products"]):
        rep.fix("計畫書「產品或服務」需寫出售價（品項多可寫區間）")

    # 還款能力
    if len(months) == 12:
        f = finance_summary(data)
        if f["monthly_payment"] and f["avg_monthly_profit"] < 2 * f["monthly_payment"]:
            rep.fix(f"平均每月營業利潤 {f['avg_monthly_profit']:,} 元，低於月還款 {f['monthly_payment']:,} 元的 2 倍，"
                    "還款能力不足（可檢視費用、調整負責人薪資、降低貸款金額，或重新估算營收）")
        elif f["avg_monthly_profit"] < f["monthly_payment"] + f["debt_payment"] and blank(debts.get("repayment_source")):
            rep.fix(f"平均每月營業利潤 {f['avg_monthly_profit']:,} 元，不夠同時負擔本貸款月還 {f['monthly_payment']:,} 元與既有借貸月還 {f['debt_payment']:,} 元；"
                    "請確認既有借貸由什麼收入償還（例：負責人薪資、配偶收入），填在 debts.repayment_source，並寫進償貸計畫")


def print_finance(data):
    f = finance_summary(data)
    print("月份      營業收入   銷貨成本   營業毛利   營業費用   營業利潤")
    for r in f["rows"]:
        tag = "（預估）" if r.get("estimated") else ""
        print(f"{r['month']}  {r['revenue']:>9,} {r['cost']:>9,} {r['gross']:>9,} {r['expenses']:>9,} {r['profit']:>9,} {tag}")
    for k, label in (("first", "第1個月"), ("m1_6", "第1-6個月"), ("m1_12", "第1-12個月")):
        p = f["periods"][k]
        if p:
            t = p[2]
            print(f"{label}（{p[0]}～{p[1]}）：收入 {t['revenue']:,}／成本 {t['cost']:,}／毛利 {t['gross']:,}／費用 {t['expenses']:,}／利潤 {t['profit']:,}")
    fs = funding_summary(data)
    print(f"\n現有設備（自備金額）{fs['existing']:,}；生財設備 {fs['equip']:,}；週轉金 {fs['wc']:,}；"
          f"申請貸款 {fs['loan_amount']:,}（上限 {fs['allowed']:,}）；本計畫資金總額 {fs['plan_total']:,}")
    print(f"月還款（{f['rate'] * 100:.3f}%、{data.get('loan', {}).get('years', 7)} 年本息平均攤還）約 {f['monthly_payment']:,} 元；"
          f"平均每月營業利潤 {f['avg_monthly_profit']:,} 元" + (f"，為月還款的 {f['ratio']:.1f} 倍" if f["ratio"] else ""))
    if f["debt_payment"]:
        print(f"既有借貸月還 {f['debt_payment']:,} 元；加上本貸款，每月共還 {f['debt_payment'] + f['monthly_payment']:,} 元")
    if f["rate"] != DEFAULT_RATE:
        print(f"※ 資料中的利率 {f['rate'] * 100:.3f}% 和官網範例 {DEFAULT_RATE * 100:.3f}%（{RATE_AS_OF}）不同，請確認最新利率")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    with open(sys.argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
    if "--finance" in sys.argv:
        print_finance(data)
        return
    rep = Report()
    check_eligibility(data, rep)
    kind = data["meta"]["loan_type"]
    print(f"貸款種類：{LOAN_NAMES[kind]}（規則查核日期 {RULES_CHECKED}）")
    if rep.elig:
        print("\n【資格不符】不能申請這種貸款：")
        for m in rep.elig:
            print("  ✗", m)
        sys.exit(2)
    check_quality(data, rep)
    if rep.quality:
        print(f"\n【需修正】共 {len(rep.quality)} 項，修正後重新驗證：")
        for m in rep.quality:
            print("  •", m)
        sys.exit(1)
    print("\n✓ 資格與填寫品質全部通過")
    print_finance(data)


if __name__ == "__main__":
    main()
