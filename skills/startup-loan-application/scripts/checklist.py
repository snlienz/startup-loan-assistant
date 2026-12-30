"""依「申請資料.json」產生「送件前待辦清單.md」：skill 無法代勞、需要申請人親自完成的事。

用法：
    python3 scripts/checklist.py 申請資料.json 送件前待辦清單.md
"""
import json
import sys
from datetime import date, timedelta

from validate import LOAN_NAMES, RULES_CHECKED, funding_summary


def roc(d):
    return f"{d.year - 1911} 年 {d.month} 月 {d.day} 日"


def build(data):
    meta, biz, owner = data["meta"], data["business"], data["owner"]
    kind = meta["loan_type"]
    full = meta.get("privacy_mode", "placeholder") == "full"
    fs = funding_summary(data)
    L = []
    add = L.append
    add(f"# 送件前待辦清單：{biz['name']}")
    add("")
    add(f"- 申請貸款：{LOAN_NAMES[kind]}，申請金額 {fs['loan_amount']:,} 元")
    add(f"- 規則查核日期 {RULES_CHECKED}。本清單由非官方工具產生，核貸結果以勞動部審查會議與承貸銀行為準。")
    add("")

    add("## 1. 親自填寫與用印")
    if not full:
        add("- [ ] 手寫：負責人身分證字號、戶籍地址" + ("、配偶身分證字號" if owner.get("marital") == "married" else ""))
    add("- [ ] 申請書末頁：蓋**事業大小章**（設立登記的印鑑章），負責人**簽名＋蓋章**")
    add("- [ ] 切結書：親自勾選「已詳閱、瞭解並同意上述各款事項」，簽名蓋章，填日期")
    if kind == "senior":
        add("- [ ] 檢核表：「申請人檢核」欄逐項自行勾選，並在表尾簽名或蓋章")
    add("- [ ] 任何修正處都要加蓋負責人小章")
    if owner.get("public_official"):
        add("- [ ] 填寫「公職人員及關係人身分關係揭露表」")
    add("")

    add("## 2. 要附的文件（A4 影本，依檢核表順序夾好，檢核表放最上面）")
    docs = ["申請書、創業貸款計畫書、切結書正本",
            "事業登記核准文件、稅籍登記證明影本",
            "負責人身分證正反面影本",
            "聯徵**綜合信用報告**：事業 1 份＋負責人 1 份（可到郵局臨櫃申請，帶雙證件與事業登記核准函；申請時確認報告名稱符合檢核表）",
            "創業研習課程 18 小時證明" + ("（增貸且未換負責人可免附）" if meta.get("is_additional_loan") else ""),
            "營業場所租約影本，或自有、具使用權的證明",
            f"財務資料：{data.get('finance', {}).get('source', '401')}",
            "每一項要購買設備的估價單（抬頭為事業名稱或負責人本人；網購附含網址的整頁截圖）",
            "週轉金各項單據：" + "、".join(sorted({i.get('proof', '') for i in data.get('working_capital', []) if i.get('proof')}))]
    if any(i.get("kind") == "不動產貸款" for i in data.get("debts", {}).get("items", [])):
        docs.append("建物登記謄本（核對申請書上的不動產貸款）")
    if biz.get("permits"):
        docs.append("許可業務證明：" + "、".join(biz["permits"]))
    if owner.get("other_identities"):
        docs.append(f"其他身分別證明（{'、'.join(owner['other_identities'])}）：{owner.get('other_identity_proof', '')}")
    if owner.get("training"):
        docs.append("職業訓練證明：" + "、".join(t.get("proof", "") for t in owner["training"]))
    if biz.get("small_business_kind") == "每月銷售額未達營業稅起徵點者":
        docs.append("每月銷售額未達營業稅起徵點的證明文件")
    if kind == "micro" and owner.get("outlying_island"):
        docs.append("3 個月內戶籍謄本（設籍離島）")
    if kind == "micro" and owner.get("identity", "一般身分") != "一般身分":
        docs.append(f"身分證明文件：{owner['identity']}")
    if kind == "ei":
        docs.append("勞保（就業保險）投保明細" + ("，以及 14 日內投保期間確實沒有工作的證明" if owner.get("insurance", {}).get("no_work_proof") else ""))
    if kind == "senior":
        docs.append("勞工保險被保險人投保資料")
        if owner.get("nationality", "citizen") != "citizen":
            docs.append("6 個月以上有效居留證，以及 3 個月內的依親戶籍謄本")
        if owner.get("youth_partner"):
            docs.append("共同創業青年的身分證正反面影本，以及雙方不是規定範圍內親屬的證明")
    if biz.get("franchise"):
        docs.append("加盟契約影本（簽約人須為負責人）")
    if any(p["type"] != kind or not p.get("same_business") for p in meta.get("prior_loans", [])):
        docs.append("曾獲創業貸款且已還清者：清償證明")
    for x in docs:
        add(f"- [ ] {x}")
    add("")

    add("## 3. 期限")
    crd = data.get("debts", {}).get("credit_report_date")
    if crd:
        exp = date.fromisoformat(crd) + timedelta(days=90)
        add(f"- [ ] 聯徵報告日期 {crd}，請在 **{exp.isoformat()}（民國 {roc(exp)}）前送件**，逾期要重新申請")
    add("- [ ] 送件前到官網「下載專區」確認範本仍是最新版：https://beboss.wda.gov.tw/News.aspx?n=141&sms=9113")
    add("- [ ] 確認目前利率與補貼規定沒有變動：https://beboss.wda.gov.tw/")
    add("")

    add("## 4. 送件前後")
    loan = data.get("loan", {})
    add(f"- [ ] 先到{loan.get('bank', '承貸銀行')}{loan.get('branch', '')}分行，找創業貸款承辦人認識、詢問所需文件")
    add("- [ ] 準備好接受顧問或銀行**實地訪查**：現有設備、存貨、營業場所都要能實際看到")
    add("- [ ] 計畫書內容自己能清楚說明：產品、售價、客源、還款來源")
    add("- [ ] 審查通過後，**收到通知書起 3 個月內**到銀行辦理貸款；來不及時，要在期限前申請展延（最多 3 個月，限 1 次）")
    return "\n".join(L) + "\n"


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    with open(sys.argv[1], encoding="utf-8") as f:
        data = json.load(f)
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(build(data))
    print(f"已輸出 {sys.argv[2]}")


if __name__ == "__main__":
    main()
