"""列出 .docx 範本的段落與表格儲存格文字，用來確認範本種類、版本，以及填寫時要用的標籤文字。

用法：
    python3 scripts/inspect_docx.py 範本.docx            # 全部列出
    python3 scripts/inspect_docx.py 範本.docx --kind     # 只判斷貸款種類與版本線索
    python3 scripts/inspect_docx.py 已填好.docx --checked  # 列出已勾選（■）與已填的內容，用於產出後核對
"""
import re
import sys

from docx import Document

from docx_ops import W_P, W_TBL, W_TR, cell_text, para_text, row_cells

KINDS = {
    "micro": "微型創業鳳凰貸款",
    "ei": "就業保險失業者創業",
    "senior": "失業中高齡者及高齡者創業貸款",
}


def walk(el, path, out):
    for child in el:
        if child.tag == W_P:
            t = para_text(child)
            if t.strip():
                out.append((path, t))
        elif child.tag == W_TBL:
            for ri, tr in enumerate(child.findall(W_TR)):
                for ci, tc in enumerate(row_cells(tr)):
                    t = cell_text(tc)
                    out.append((f"{path}表[r{ri}c{ci}]", t))
                    for k, inner in enumerate(tc.findall(W_TBL)):
                        walk_tbl(inner, f"{path}表[r{ri}c{ci}]內表{k}", out)


def walk_tbl(tbl, path, out):
    for ri, tr in enumerate(tbl.findall(W_TR)):
        for ci, tc in enumerate(row_cells(tr)):
            out.append((f"{path}[r{ri}c{ci}]", cell_text(tc)))


def detect_kind(doc):
    """以第一個非空白段落（檢核表標題）判斷；內文會互相提到其他兩種貸款，不能全文搜尋。"""
    head = next((p.text for p in doc.paragraphs if p.text.strip()), "")
    return [k for k, title in KINDS.items() if title in head]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    doc = Document(sys.argv[1])
    flag = sys.argv[2] if len(sys.argv) > 2 else ""
    if flag == "--kind":
        kinds = detect_kind(doc)
        print("貸款種類：", kinds or "無法判斷")
        dates = re.findall(r"\d{2,3}[-./]\d{1,2}[-./]\d{1,2}", sys.argv[1])
        print("檔名中的日期：", dates or "無")
        return
    out = []
    walk(doc.element.body, "", out)
    for path, t in out:
        if flag == "--checked":
            if "■" in t:
                for seg in re.findall(r"■[^□■]{0,24}", t):
                    print(f"{path}  {seg.strip()}")
            continue
        print(f"{path or '段落'}: {t}")


if __name__ == "__main__":
    main()
