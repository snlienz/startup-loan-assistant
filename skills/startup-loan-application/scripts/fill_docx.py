"""把填寫計畫（plan.json）套用到官方範本，輸出新的 .docx。

用法：
    python3 scripts/fill_docx.py 範本.docx plan.json 輸出.docx

plan.json 是操作清單（由 build_plan.py 產生，或手動編修），格式見 docx_ops.py。
任一操作失敗（找不到標籤、命中多處）就不輸出檔案，並列出全部錯誤，
修正 plan.json 後再執行。
"""
import json
import sys

from docx import Document

from docx_ops import apply_ops


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(2)
    template, plan_path, out = sys.argv[1:]
    with open(plan_path, encoding="utf-8") as f:
        plan = json.load(f)
    ops = plan["ops"] if isinstance(plan, dict) else plan
    doc = Document(template)
    errors = apply_ops(doc, ops)
    if errors:
        print(f"填寫失敗，共 {len(errors)} 個錯誤，未輸出檔案：")
        for e in errors:
            print("  -", e)
        print("請用 inspect_docx.py 查看範本上的實際標籤文字，修正 plan.json 後再試。")
        sys.exit(1)
    doc.save(out)
    print(f"已輸出 {out}（共套用 {len(ops)} 個操作）")


if __name__ == "__main__":
    main()
