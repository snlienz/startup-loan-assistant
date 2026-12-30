"""startup-loan-application 的自動測試。

用法（從 repo 任何位置都可以）：
    python3 skills/tests/test_skill.py

填表測試需要 python-docx 和 repo 根目錄 申請書/ 裡的官方範本，缺少時自動略過。
"""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills" / "startup-loan-application"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SKILL / "scripts"))

import build_plan  # noqa: E402
import checklist  # noqa: E402
import laws  # noqa: E402
import validate as v  # noqa: E402

try:
    from docx import Document
    from docx.oxml.ns import qn
    from docx_ops import W_P, W_R, apply_ops, para_text, run_text
except ImportError:
    Document = None

MICRO, EI, SENIOR = "case1-dessert-studio-micro", "case2-plumbing-ei", "case4-breakfast-senior"


def load(name):
    return json.loads((SKILL / "examples" / f"{name}.json").read_text(encoding="utf-8"))


def check(data):
    """回傳 (資格不符清單, 需修正清單)，順序和 validate.py 的 main 相同。"""
    rep = v.Report()
    v.check_eligibility(data, rep)
    if not rep.elig:
        v.check_quality(data, rep)
    return rep.elig, rep.quality


class Base(unittest.TestCase):
    def ineligible(self, data, text):
        elig, _ = check(data)
        self.assertTrue(any(text in m for m in elig), elig)

    def needs_fix(self, data, text):
        elig, quality = check(data)
        self.assertEqual(elig, [])
        self.assertTrue(any(text in m for m in quality), quality)

    def passes(self, data):
        self.assertEqual(check(data), ([], []))


class Examples(Base):
    def test_passing_cases(self):
        for name in (MICRO, EI, SENIOR):
            with self.subTest(name):
                self.passes(load(name))

    def test_ineligible_case(self):
        self.ineligible(load("case2-plumbing-micro-ineligible"), "不符")

    def test_low_profit_case(self):
        self.needs_fix(load("case3-pet-grooming-low-profit"), "2 倍")


class Eligibility(Base):
    def test_unpaid_same_loan_from_other_business(self):
        for name, kind in ((MICRO, "micro"), (EI, "ei")):
            with self.subTest(kind):
                d = load(name)
                d["meta"]["prior_loans"] = [{"type": kind, "amount": 500000, "repaid": False, "same_business": False}]
                self.ineligible(d, "其他事業")
                d["meta"]["prior_loans"][0]["repaid"] = True
                self.passes(d)

    def test_missing_data_is_a_question_not_a_pass(self):
        d = load(EI)
        d["owner"]["insurance"]["last_insured_end"] = None
        self.needs_fix(d, "最後投保日")
        d = load(MICRO)
        d["owner"]["course"] = {"hours": 18}
        self.needs_fix(d, "課程完成日")
        d["owner"]["course"] = {"hours": None}
        self.needs_fix(d, "課程時數")
        d = load(MICRO)
        d["owner"]["birth_date"] = None
        self.needs_fix(d, "出生日期")
        d = load(SENIOR)
        del d["owner"]["insurance"]["insured_at_registration"]
        self.needs_fix(d, "勞保投保紀錄")

    def test_ei_fourteen_day_boundary(self):
        d = load(EI)
        d["business"]["owner_registered_date"] = "2026-07-15"
        d["owner"]["insurance"]["last_insured_end"] = "2026-07-01"
        self.ineligible(d, "14 日內")
        d["owner"]["insurance"]["last_insured_end"] = "2026-06-30"
        self.assertEqual(check(d)[0], [])

    def test_credit_issues(self):
        d = load(MICRO)
        del d["debts"]["credit_issues"]
        self.needs_fix(d, "信用狀況")
        d["debts"]["credit_issues"] = ["信用卡強制停卡"]
        self.ineligible(d, "強制停卡")


class Quality(Base):
    def test_existing_debt_counts_toward_repayment(self):
        d = load(MICRO)
        d["debts"]["items"] = [{"kind": "不動產貸款", "amount": 8000000, "monthly": 65000}]
        self.needs_fix(d, "既有借貸")
        d["debts"]["repayment_source"] = "配偶薪資"
        self.passes(d)

    def test_debt_kinds(self):
        d = load(MICRO)
        d["debts"]["items"] = [{"kind": "信用卡", "amount": 50000, "purpose": "家庭開支", "monthly": "當月繳清"}]
        self.passes(d)
        d["debts"]["items"] = [{"kind": "一般信用貸款", "amount": 1000, "monthly": "當月繳清"}]
        self.needs_fix(d, "填到元")
        d["debts"]["items"] = [{"kind": "地下錢莊", "amount": 1000, "monthly": 100}]
        self.needs_fix(d, "不在申請書選項")
        d["debts"]["items"] = [{"kind": "動產貸款", "amount": 1000, "monthly": 100}] * 2
        self.needs_fix(d, "請合併")

    def test_banned_use_words(self):
        for item in ("廣告招牌", "營運費用設備", "教學費用書櫃", "每月費用紀錄機"):
            self.assertIsNone(v.BANNED_USE.search(item), item)
        for item in ("冰箱運費", "廣告費", "課程學費", "軟體月費", "平台年費", "記帳費", "商業登記費", "清償車貸"):
            self.assertIsNotNone(v.BANNED_USE.search(item), item)

    def test_proofs_and_permits(self):
        d = load(MICRO)
        d["owner"]["training"][0]["proof"] = ""
        self.needs_fix(d, "職業訓練")
        d = load(MICRO)
        d["owner"]["other_identities"] = ["原住民"]
        self.needs_fix(d, "其他身分別")
        d = load(MICRO)
        d["business"]["business_items"].append("F401171 酒類輸入業")
        self.needs_fix(d, "許可業務")
        d["business"]["permits"] = ["酒類進口業許可執照"]
        self.passes(d)


class Numbers(Base):
    def test_monthly_payment(self):
        self.assertEqual(v.monthly_payment(1_000_000, 0.02295, 7), 12898)
        self.assertEqual(v.monthly_payment(1_000_000, 0.0242, 7), 12954)

    def test_parse_rate(self):
        page = "<p>（例如：115年12月23日郵政儲金2年期定期儲金機動利率為1.845&nbsp;%，加0.575％，計為年息2.42％）</p>"
        self.assertEqual(laws.parse_rate(page), (0.0242, "115-12-23"))


@unittest.skipIf(Document is None, "沒有安裝 python-docx")
class FillForms(Base):
    def fill(self, data, keyword):
        found = [p for p in (ROOT / "申請書").glob("*.docx") if keyword in p.name]
        if not found:
            self.skipTest("找不到範本")
        doc = Document(str(found[0]))
        self.assertEqual(apply_ops(doc, build_plan.build(data)), [])
        for r in doc.element.body.iter(W_R):
            if run_text(r).startswith("註：1") or run_text(r).startswith("註：事業"):
                size = r.find(qn("w:rPr") + "/" + qn("w:sz"))
                self.assertTrue(size is None or int(size.get(qn("w:val"))) >= 20, "財務分析的註解字級太小")
            if run_text(r).strip():
                self.assertIsNone(r.find(qn("w:rPr") + "/" + qn("w:highlight")), f"填入的字有螢光標示：{run_text(r)[:20]}")
            color = r.find(qn("w:rPr") + "/" + qn("w:color"))
            if run_text(r).strip() and color is not None:
                self.assertNotEqual(color.get(qn("w:val")), "FF0000", f"填入的字是紅色：{run_text(r)[:20]}")
        return "\n".join(para_text(p) for p in doc.element.body.iter(W_P))

    def test_all_forms_with_other_debt(self):
        for name, keyword in ((MICRO, "微型"), (EI, "就業保險"), (SENIOR, "中高齡")):
            with self.subTest(name):
                d = copy.deepcopy(load(name))
                d["debts"]["items"] = [
                    {"kind": "信用卡", "amount": 50000, "purpose": "家庭開支", "monthly": "當月繳清"},
                    {"kind": "其他", "name": "機車分期", "amount": 36000, "purpose": "外送用", "monthly": 3000}]
                self.passes(d)
                text = self.fill(d, keyword)
                self.assertIn("■其他機車分期，金額36,000元，用途外送用，月還3,000元", text)
                self.assertIn("月還當月繳清元", text)
                self.assertIn("■信用卡未繳清金額50,000元", text)

    def test_spouse_line_is_spaced(self):
        text = self.fill(load(EI), "就業保險")
        self.assertIn("配偶姓名：陳小美　國民身分證統一編號", text)
        self.assertIn("職業：會計　聯絡電話", text)

    def test_checklist(self):
        for name in (MICRO, EI, SENIOR):
            self.assertIn("綜合信用報告", checklist.build(load(name)))


if __name__ == "__main__":
    unittest.main()
