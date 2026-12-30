"""把「申請資料.json」轉成填寫計畫（plan.json），交給 fill_docx.py 套用到範本。

用法：
    python3 scripts/build_plan.py 申請資料.json plan.json

標籤文字以 115-08 版（微型、就保）與 114-06 版（中高齡）範本為準。
範本改版導致 fill_docx.py 回報找不到標籤時，用 inspect_docx.py 看新範本上的實際文字，
直接修改 plan.json 裡對應操作的 anchor／label 即可，不需要改這支程式。

個資：meta.privacy_mode 為 "placeholder"（預設）時，身分證字號、配偶身分證字號、戶籍地址留白，
由申請人自行填寫；為 "full" 時全部填入。
"""
import json
import re
import sys
from datetime import date

from validate import PAID_IN_FULL, age_on, finance_summary, funding_summary

UNEMP = {
    "micro": ["未滿1個月", "1個月以上未滿6個月", "6個月以上未滿1年", "1年以上未滿3年", "3年以上"],
    "ei": ["未滿1個月", "1個月以上未滿6個月", "6個月以上未滿1年", "1年以上未滿3年", "3年以上"],
    "senior": ["未滿1個月", "1個月以上至未滿6個月", "6個月以上至未滿1年", "1年以上至未滿3年", "3年以上"],
}
UNEMP_KEYS = ["<1m", "1-6m", "6-12m", "1-3y", "3y+"]

# 身分別（擇一）：只有微型、中高齡有
IDENTITY = {
    "micro": ["一般身分", "特殊境遇家庭", "家庭暴力被害人", "職災戶", "犯罪被害人", "低收入戶", "災害受災者", "獨力負擔家計者"],
    "senior": ["本國國民", "大陸港澳配偶(居留)", "外籍配偶(居留)"],
}
OTHER_IDENTITY = {
    "micro": ["原住民", "身心障礙者", "更生受保護人", "大陸港澳配偶", "外籍配偶"],
    "ei": ["外籍配偶", "大陸配偶", "原住民", "獨力負擔家計者", "低收入戶", "身心障礙者", "災害受災者",
           "職災戶", "特殊境遇家庭", "家庭暴力被害人", "犯罪被害人", "更生受保護人"],
    "senior": ["原住民", "身心障礙者", "更生受保護人", "大陸港澳配偶", "外籍配偶", "特殊境遇家庭", "家庭暴力被害人",
               "職災戶", "犯罪被害人", "低收入戶", "天然災害受災戶", "獨力負擔家計者", "受貿易自由化影響勞工"],
}
NATIONALITY_TO_SENIOR_ID = {"citizen": "本國國民", "mainland_spouse": "大陸港澳配偶(居留)", "foreign_spouse": "外籍配偶(居留)"}
REG_FORM = {"company": "公司登記；", "business": "商業登記；", "llp": "有限合夥登記；",
            "filing": "立案登記(托嬰中心", "tax_only": "依商業登記法規定得免申請商業登記之小規模商業"}
PLAN_LABELS = [
    ("products", "（一）請說明產品或服務內容、主要用途、功能、特點及售價"),
    ("hours", "（二）請說明營業時間、尖峰時段、人潮特性"),
    ("customers", "（三）現有或潛在客源/訂單"),
    ("partnership", "（四）與他人共同實際經營及具體分工事實之說明(無共同經營者免填)"),
    ("market", "（一）請說明目標市場、產品如何定價、銷售方式、如何擴大客源、競爭優勢"),
    ("outlook", "（二）請說明市場潛力及未來3年展望"),
    ("repayment", "三、償貸計畫：請預估貸款期間第1年之營業利潤，並說明貸款還款來源及是否可按月攤還本貸款之本金及利息"),
    ("autobiography", "四、自傳簡述（含創業動機）"),
]
DEBT_ANCHOR = {
    "企業貸款": ("企業貸款，金額", ["amount", "purpose", "monthly"]),
    "不動產貸款": ("不動產(房屋)貸款，金額", ["amount", "monthly"]),
    "動產貸款": ("動產(汽機車)貸款，金額", ["amount", "monthly"]),
    "一般信用貸款": ("一般信用貸款，金額", ["amount", "purpose", "monthly"]),
    "現金卡貸款": ("現金卡貸款，金額", ["amount", "purpose", "monthly"]),
    "信用卡": ("信用卡未繳清金額", ["amount", "purpose", "monthly"]),
}
DATE_BLANK = r"[ 　]*年[ 　]*月[ 　]*日"


def roc(iso):
    """2025-11-03 → 114年11月3日；2025-11 → 114年11月"""
    if not iso:
        return ""
    parts = [int(x) for x in iso.split("-")]
    s = f"{parts[0] - 1911}年{parts[1]}月"
    return s + (f"{parts[2]}日" if len(parts) > 2 else "")


def roc_ym_slash(ym):
    y, m = map(int, ym.split("-"))
    return f"{y - 1911}/{m:02d}"


def money(n):
    return f"{n:,}"


def addr(a, with_rent=True):
    if not a or not a.get("address"):
        return None
    s = f"{a.get('zip', '')} {a['address']}".strip()
    if with_rent and a.get("rented"):
        s += f"（承租，{a['ping']} 坪，月租金 {money(a['rent'])} 元）"
    elif with_rent and a.get("owner_type"):
        s += f"（{a['owner_type']}）"
    return s


class Plan:
    def __init__(self):
        self.ops = []

    def add(self, op, **kw):
        self.ops.append({"op": op, **kw})


def build(data):
    meta, biz, owner = data["meta"], data["business"], data["owner"]
    kind = meta["loan_type"]
    full = meta.get("privacy_mode", "placeholder") == "full"
    P = Plan()
    fs = funding_summary(data)
    fin = finance_summary(data)
    name, boss = biz["name"], owner["name"]
    reg = biz.get("registration_type")

    # ---------- 檢核表 ----------
    if kind == "senior":
        P.add("replace", anchor="申請人姓名：", pattern=r"[ 　]+", value=f"{boss}　　　")
        P.add("replace", anchor="所營事業名稱：", pattern=r"[ 　]*$", value=name)
    else:
        P.add("replace", anchor="申請事業名稱：", pattern=r"[ 　]+", value=f"{name}　　　")
        P.add("replace", anchor="代表人/負責人姓名：", pattern=r"[ 　]*$", value=boss)

    est, tax = roc(biz.get("established_date")), roc(biz.get("tax_registration_date"))
    if kind == "micro":
        if reg in ("company", "business", "llp"):
            sc = "公司登記、商業登記或有限合夥登記日"
            P.add("check", option="公司登記、商業登記或有限合夥登記及稅籍登記核准證明文件影本")
            P.add("replace", anchor="有限合夥登記日：", pattern=DATE_BLANK, value=est, scope=sc)
            P.add("replace", anchor="稅籍登記日：", pattern=DATE_BLANK, value=tax, scope=sc)
        elif reg == "filing":
            sc = "立案登記日"
            P.add("check", option="立案登記及稅籍登記核准證明文件影本")
            P.add("replace", anchor="立案登記日：", pattern=DATE_BLANK, value=est, scope=sc)
            P.add("replace", anchor="稅籍登記日：", pattern=DATE_BLANK, value=tax, scope=sc)
        else:
            P.add("check", option="稅籍登記證明文件影本")
            P.add("check", option=biz["small_business_kind"])
            P.add("replace", anchor="稅籍登記日：", pattern=DATE_BLANK, value=tax, scope="攤販")
    elif kind == "senior":
        if reg in ("company", "business"):
            sc = "公司/商業設立登記日"
            P.add("check", option="公司或商業設立登記及稅籍登記核准證明文件影本")
            P.add("replace", anchor="公司/商業設立登記日：", pattern=DATE_BLANK, value=est, scope=sc)
            P.add("replace", anchor="稅籍登記日：", pattern=DATE_BLANK, value=tax, scope=sc)
        elif reg == "filing":
            sc = "立案登記日"
            P.add("check", option="立案登記及稅籍登記核准證明文件影本")
            P.add("replace", anchor="立案登記日：", pattern=DATE_BLANK, value=est, scope=sc)
            P.add("replace", anchor="稅籍登記日：", pattern=DATE_BLANK, value=tax, scope=sc)
        else:
            P.add("check", option="稅籍登記證明文件影本")
            P.add("check", option=biz["small_business_kind"])
            P.add("replace", anchor="設立登記日：", pattern=DATE_BLANK, value=tax, scope="攤販")
    else:  # ei：填「登記為代表人／負責人的日期」
        od = roc(biz.get("owner_registered_date"))
        otax = roc(biz.get("owner_tax_registered_date") or biz.get("owner_registered_date"))
        if reg in ("company", "business", "llp"):
            sc = "公司登記、商業登記或有限合夥登記，登記為代表人"
            P.add("check", option="公司登記、商業登記或有限合夥登記及稅籍登記證明文件影本")
            P.add("replace", anchor="有限合夥登記，登記為代表人/負責人日期：", pattern=DATE_BLANK, value=od, scope=sc)
            P.add("replace", anchor="稅籍登記，登記為代表人/負責人日期：", pattern=DATE_BLANK, value=otax, scope=sc)
        elif reg == "filing":
            sc = "立案登記，登記為負責人日期"
            P.add("check", option="立案登記及稅籍登記證明文件影本")
            P.add("replace", anchor="立案登記，登記為負責人日期：", pattern=DATE_BLANK, value=od, scope=sc)
            P.add("replace", anchor="稅籍登記，登記為負責人日期：", pattern=DATE_BLANK, value=otax, scope=sc)
        else:
            P.add("check", option="稅籍登記證明文件影本")
            P.add("check", option=biz["small_business_kind"])
            P.add("replace", anchor="登記為代表人/負責人日期：", pattern=DATE_BLANK, value=od, scope="攤販")

    if kind == "micro":
        age = age_on(date.fromisoformat(owner["birth_date"]), date.fromisoformat(meta["application_date"]))
        age_cat = "45_65" if 45 <= age <= 65 else ("female_u45" if owner.get("sex") == "F" else "island")
        P.add("check", option="申請事業代表人/負責人之國民身分證正反面影本")
        P.add("check", option={"female_u45": "未滿45歲之成年女性。", "45_65": "年滿45歲至65歲者。",
                               "island": "65歲以下，且設籍於離島之成年人。"}[age_cat])
        if owner.get("outlying_island"):
            P.add("check", option="設籍離島者另檢附3個月內戶籍謄本")
    if kind == "senior":
        if owner.get("nationality", "citizen") == "citizen":
            P.add("check", option="1.本國國民：國民身分證正反面影本")
        else:
            P.add("check", option="2.結婚依親居留者")
        P.add("replace", anchor="所營事業員工人數", pattern=r"_+", value=str(biz.get("employees", 0)))

    fr = data.get("finance", {}).get("source", "401")
    if fr in ("401", "403", "405"):
        P.add("check", option="401、403或405報表", scope="其他財務資料")
    else:
        P.add("check", option="其他財務資料：")
        P.add("replace", anchor="其他財務資料：", pattern=r"[ 　]+$", value=fr)

    if meta.get("is_additional_loan"):
        P.add("check", option="增貸案件")
        nth = sum(1 for p in meta.get("prior_loans", []) if p.get("same_business") and p["type"] == kind)
        P.add("check", option=f"本次為第{nth}次增貸")
        P.add("replace", anchor=f"本次為第{nth}次增貸，前已獲貸金額為", pattern=r"[ 　]+(?=元)", value=f" {money(fs['prior'])} ")
    if biz.get("franchise"):
        P.add("check", option="加盟事業", all=True)
        P.add("replace", anchor="加盟總部名稱：", pattern=r"[ 　_]+", value=biz["franchise"]["hq_name"])
    yp = owner.get("youth_partner") if kind == "senior" else None
    if yp:
        P.add("check", option="與29歲以下青年共同創業", all=True)

    # ---------- 申請書：事業資料 ----------
    ad = meta["application_date"]
    P.add("replace", anchor="申請日期:民國", pattern=DATE_BLANK, value=roc(ad).replace("年", " 年 ").replace("月", " 月 ").replace("日", " 日"))
    P.add("replace", anchor="事業名稱(全銜)：", pattern=r"[ 　_]+", value=name)
    P.add("check", option=REG_FORM[reg])
    P.add("replace", anchor="設立日期：", pattern=DATE_BLANK, value=est or tax)
    if kind == "senior":
        P.add("replace", anchor="統一編號或立案編號：", pattern=r"[ 　_]+", value=biz.get("unified_no") or biz.get("filing_no") or "")
    else:
        if biz.get("unified_no"):
            P.add("replace", anchor="（四）統一編號：", pattern=r"[ 　_]+", value=biz["unified_no"])
        if biz.get("filing_no"):
            P.add("replace", anchor="、立案編號：", pattern=r"[ 　_]+", value=biz["filing_no"])
    addrs = biz.get("addresses", {})
    for label, key in (("事業登記地", "registered"), ("營運地/店面", "operating"), ("工廠/倉庫", "warehouse")):
        a = addrs.get(key)
        if a and a.get("address"):
            P.add("cell", label=label, values=[addr(a), None, a.get("phone")])
    emp_label = "四、員工人數（不包括本人）" if kind == "senior" else "四、員工人數（不包括代表人/負責人）"
    P.add("cell", label="三、主要產品(或業務)", values=[biz["main_products"]])
    P.add("cell", label=emp_label, values=[f"{biz.get('employees', 0)} 人"])
    P.add("append_para", label="五、營業項目", target="next", text="\n".join(biz["business_items"]))

    # ---------- 申請書：負責人資料 ----------
    P.add("cell", label="申請人姓名（負責人）" if kind == "senior" else "姓名", values=[boss])
    P.add("cell", label="出生年月日", values=["民國 " + roc(owner["birth_date"]).replace("年", " 年 ").replace("月", " 月 ").replace("日", " 日")])
    if full and owner.get("id_no"):
        P.add("cell", label="國民身分證統一編號", values=[owner["id_no"]])
    P.add("cell", label="聯絡電話", values=[owner.get("phone") or ""])
    P.add("cell", label="手機", values=[owner["mobile"]])
    if owner.get("email"):
        P.add("cell", label="e-mail", values=[owner["email"]])
    if owner.get("fax"):
        P.add("cell", label="傳真", values=[owner["fax"]])
    if owner["marital"] == "single":
        P.add("check", option="單身")
    else:
        P.add("check", option="已婚")
        sp = owner.get("spouse") or {}
        gap = lambda v: f"{v}　" if v else None     # 範本的下一個標籤緊接在空格後面，補一格避免黏在一起
        P.add("fill_blanks", anchor="配偶姓名：", blank=r"_{2,}", values=[gap(sp.get("name")), sp.get("id_no") if full else None])
        P.add("fill_blanks", anchor="（職業：", blank=r"_{2,}", values=[gap(sp.get("job")), gap(sp.get("phone")), sp.get("mobile")])
    if full and owner.get("household_address"):
        P.add("cell", label="戶籍地址", values=[addr(owner["household_address"], False)])
    if owner.get("mailing_address"):
        P.add("cell", label="通訊地址", values=[addr(owner["mailing_address"], False)])
    for i, c in enumerate(owner.get("contacts", [])[:2]):
        P.add("fill_blanks", anchor=f"親友{i + 1}：姓名：", blank=r"_{2,}", values=[c["name"], c["relation"], c["phone"]])
    P.add("check", option=UNEMP[kind][UNEMP_KEYS.index(owner["unemployment_period"])])

    if kind == "micro":
        ident = owner.get("identity", "一般身分")
        P.add("check", option_re=r"\d+\." + re.escape(ident), scope="1.一般身分")
    if kind == "senior":
        P.add("check", option_re=r"\d+\." + re.escape(NATIONALITY_TO_SENIOR_ID[owner.get("nationality", "citizen")]),
              scope="1.本國國民")
        if yp:
            P.add("fill_blanks", anchor="青年姓名：", blank=r"_{2,}", values=[yp["name"], yp["relation"], yp["phone"]])
    others = owner.get("other_identities", [])
    if kind == "ei" and not others:
        P.add("check", option="無", scope="外籍配偶")
    for o in others:
        if o not in OTHER_IDENTITY[kind]:
            raise SystemExit(f"其他身分別「{o}」不在此範本選項中：{OTHER_IDENTITY[kind]}")
        if kind == "ei":
            P.add("check", option=o, scope="更生受保護人")
        else:
            P.add("check", option_re=r"\d+\." + re.escape(o), scope="1.原住民")
    P.add("check", option=owner["education"])
    if owner.get("experience"):
        P.add("rows", header="服務處所名稱", rows=[[e["employer"], e["title"], roc(e["start"]), roc(e["end"])] for e in owner["experience"]])
    if owner.get("training"):
        P.add("rows", header="訓練機構名稱", rows=[[t["org"], t["category"], roc(t["start"]), roc(t["end"]), t.get("proof", "")] for t in owner["training"]])

    # ---------- 財務分析 ----------
    fdat = data["finance"]
    months = fin["rows"]
    est_flag = lambda rs: "（預估）" if all(r.get("estimated") for r in rs) else ("（含預估）" if any(r.get("estimated") for r in rs) else "")
    for anchor, rs in (("第1個月", months[:1]), ("第1-6個月", months[:6]), ("第1-12個月", months[:12])):
        P.add("replace", anchor=anchor, pattern=r"\([ 　]*/[ 　]*-[ 　]*/[ 　]*\)",
              value=f"({roc_ym_slash(rs[0]['month'])}-{roc_ym_slash(rs[-1]['month'])}){est_flag(rs)}")
    per = fin["periods"]
    for label, key in (("①營業收入", "revenue"), ("②銷貨成本", "cost"), ("③營業毛利(①減②)", "gross"),
                       ("④營業費用", "expenses"), ("⑤營業利潤(③減④)", "profit")):
        P.add("cell", label=label, values=[money(per[p][2][key]) for p in ("first", "m1_6", "m1_12")])
    if fdat.get("note"):
        P.add("append_para", label="財務分析：申貸前1年", target="same", text="註：" + fdat["note"])

    # ---------- 創業資金 ----------
    P.add("replace", anchor="合計新臺幣", pattern=r"_+", value=money(fs["plan_total"]))
    fund = data.get("funding", {})
    pairs = [("①自備金額", fs["existing"]), ("②標會金額", fund.get("rosca", 0)), ("③親友借款金額", fund.get("relatives", 0)),
             ("④金融機構貸款金額", fund.get("bank", 0)), ("⑥尚需資金總額", fs["loan_amount"])]
    for lab, v in pairs:
        if v:
            P.add("check", option=lab)
            P.add("replace", anchor=lab, pattern=r"[ 　]+(?=元)", value=f" {money(v)} ")
    if (fund.get("other") or {}).get("amount"):
        P.add("check", option="⑤其他")
        P.add("fill_blanks", anchor="⑤其他", values=[fund["other"]["name"], money(fund["other"]["amount"])])
    pend = fund.get("pending_other_loan")
    if pend:
        P.add("check", option="申請中之其他貸款")
        P.add("fill_blanks", anchor="申請中之其他貸款(貸款名稱/銀行：", values=[pend["name"], money(pend["amount"])])

    debts = data.get("debts", {})
    if debts.get("none"):
        P.add("check", option="無借(貸)款")
    else:
        P.add("check", option="有借(貸)款")
        gov = [i for i in debts.get("items", []) if i["kind"] == "政府貸款"]
        if gov:
            P.add("check", option="政府貸款")
            for n, g in enumerate(gov[:2]):
                P.add("fill_blanks", anchor="貸款名稱：", nth=n, blank=r"[ 　]{2,}",
                      values=[g["name"], money(g["amount"]), g.get("purpose", ""), money(g["monthly"])])
        for it in debts.get("items", []):
            if it["kind"] == "政府貸款":
                continue
            if it["kind"] == "其他":     # 「其他」在範本多處出現，用後面的空格與「金額」辨認借貸這一欄
                P.add("check", option_re=r"其他[ 　]+，金額")
                P.add("fill_blanks", anchor_re=r"■其他(?=[ 　]+，金額)", blank=r"[ 　]{2,}",
                      values=[it["name"], money(it["amount"]), it.get("purpose", ""), money(it["monthly"])])
                continue
            anchor, fields = DEBT_ANCHOR[it["kind"]]
            P.add("check", option=anchor.split("，")[0])
            vals = [money(it[f]) if f in ("amount", "monthly") and it[f] != PAID_IN_FULL else it.get(f, "") for f in fields]
            P.add("fill_blanks", anchor=anchor, blank=r"[ 　]{2,}", values=vals)

    # ---------- 現有設備與尚需資金 ----------
    amt = fs["amt"]

    def item_rows(items, wc=False):
        rows = []
        for i in items:
            unit = f"{money(i['unit_price'])}元"
            desc = f"{i['item']} {i['qty']}{i.get('unit', '')}×{unit}" + (f"×{i['months']}個月" if wc else "")
            rows.append([desc, money(amt(i)), i.get("note", "")])
        return rows

    if data.get("existing_equipment"):
        P.add("rows", header="項目（含數量及單價）", nth=0, rows=item_rows(data["existing_equipment"]))
    P.add("cell", label="現有設備金額小計", values=[money(fs["existing"])])
    if data.get("equipment_to_buy"):
        P.add("rows", header="項目（含數量及單價）", nth=1, rows=item_rows(data["equipment_to_buy"]))
    P.add("cell", label="生財器具或設備金額小計" if kind == "senior" else "①生財器具或設備金額小計", values=[money(fs["equip"])])
    if data.get("working_capital"):
        P.add("rows", header="項目（含數量及單價）", nth=2, rows=item_rows(data["working_capital"], wc=True))
    P.add("cell", label="週轉金金額小計", values=[money(fs["wc"])])
    P.add("cell", label="金額合計＋＝", values=[f"{money(fs['equip'])}＋{money(fs['wc'])}＝{money(fs['need_total'])}"])
    loan = data["loan"]
    P.add("next_para", anchor="(三)請說明貸款用途", value=loan["purpose_text"])
    P.add("replace", anchor="申請貸款金額新臺幣", pattern=r"_+", value=money(fs["loan_amount"]))
    P.add("replace", anchor="貸款期間：", pattern=r"_+", value=str(loan.get("years", 7)))
    P.add("check", option=f"{loan['bank']}：")
    P.add("replace", anchor=f"{loan['bank']}：", pattern=r"_+", value=loan["branch"])

    # ---------- 計畫書 ----------
    plan = data["plan"]
    for key, label in PLAN_LABELS:
        if plan.get(key):
            P.add("lines_below", label=label, text=plan[key])

    # ---------- 切結書 ----------
    if kind == "senior":
        P.add("replace", anchor="具結人　", pattern=r"[ 　]+(?=為申請)", value=f"　{boss}　")
        P.add("replace", anchor="一、本人及所營事業", pattern=r"_+", value=name)
        if full and owner.get("id_no"):
            P.add("replace", anchor_re=r"^\s*身分證統一編號：", pattern=r"[ 　]*$", value=owner["id_no"])
    else:
        P.add("replace", anchor="本事業　", pattern=r"[ 　]+(?=為申請)", value=f"　{name}　")
        P.add("replace", anchor="申請事業：", pattern=r"[ 　]+(?=（蓋章）)", value=f" {name} ")
        if biz.get("unified_no"):
            P.add("replace", anchor_re=r"^\s*統一編號：", pattern=r"[ 　]*$", value=biz["unified_no"])
        if biz.get("filing_no"):
            P.add("replace", anchor_re=r"^\s*立案編號：", pattern=r"[ 　]*$", value=biz["filing_no"])
        if owner.get("public_official"):
            P.add("check", option="本事業負責人係屬公職人員")
    return P.ops


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    with open(sys.argv[1], encoding="utf-8") as f:
        data = json.load(f)
    ops = build(data)
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump({"loan_type": data["meta"]["loan_type"], "ops": ops}, f, ensure_ascii=False, indent=1)
    print(f"已產生 {sys.argv[2]}（{len(ops)} 個操作）")


if __name__ == "__main__":
    main()
