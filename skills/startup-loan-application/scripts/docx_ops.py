"""依「標籤文字」定位並填寫官方 .docx 範本的共用函式。

設計原則：
- 不依固定表格或儲存格位置，改用欄位標籤文字定位，範本改版時只要標籤不變就能照常填寫。
- 每個操作都必須剛好命中一處（或明確指定 nth／all）；找不到或命中多處就丟出錯誤，
  由呼叫端決定整份不存檔，避免填錯位置。
- 只改文字、勾選 □→■，不新增或刪除版面元素；唯一例外是明細列不足時複製一列空白列。
"""
import copy
import re

from docx.oxml.ns import qn

W_P, W_R, W_T, W_TC, W_TR, W_TBL = (qn("w:p"), qn("w:r"), qn("w:t"), qn("w:tc"), qn("w:tr"), qn("w:tbl"))
CHECKED = "■"


class FillError(Exception):
    pass


# ---------- 讀取 ----------

def para_runs(p):
    """段落內直接或包在 hyperlink／ins 內的 run。"""
    return [r for r in p.iter(W_R)]


def run_text(r):
    out = []
    for child in r:
        if child.tag == W_T:
            out.append(child.text or "")
        elif child.tag == qn("w:tab"):
            out.append("\t")
        elif child.tag in (qn("w:br"), qn("w:cr")):
            out.append("\n")
    return "".join(out)


def para_text(p):
    return "".join(run_text(r) for r in para_runs(p))


def norm(s):
    return re.sub(r"\s+", "", s or "")


def cell_paras(tc):
    """儲存格直屬段落（不含巢狀表格內的段落）。"""
    return tc.findall(W_P)


def cell_text(tc):
    return "".join(para_text(p) for p in cell_paras(tc))


def all_paragraphs(body):
    return list(body.iter(W_P))


def all_rows(body):
    return list(body.iter(W_TR))


def row_cells(tr):
    return tr.findall(W_TC)


# ---------- 寫入 ----------

def _set_run_text(r, text):
    for child in list(r):
        if child.tag in (W_T, qn("w:tab"), qn("w:br"), qn("w:cr")):
            r.remove(child)
    parts = text.split("\n")
    for i, part in enumerate(parts):
        if i:
            r.append(r.makeelement(qn("w:br"), {}))
        t = r.makeelement(W_T, {})
        t.text = part
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        r.append(t)


def _new_run_like(p):
    """建立新 run，沿用段落中前一個有字 run 的格式；沒有時才用段落標記的格式（pPr/rPr）。"""
    r = p.makeelement(W_R, {})
    prev = next((x for x in reversed(para_runs(p)) if run_text(x).strip()), None)
    src = prev.find(qn("w:rPr")) if prev is not None else None
    if src is None:
        ppr = p.find(qn("w:pPr"))
        src = ppr.find(qn("w:rPr")) if ppr is not None else None
    if src is not None:
        r.append(copy.deepcopy(src))
    p.append(r)
    return r


def _drop_format(r, *tags):
    """移除 run 上指定的格式標籤，例如 w:color。"""
    rpr = r.find(qn("w:rPr"))
    for tag in tags:
        el = None if rpr is None else rpr.find(qn(tag))
        if el is not None:
            rpr.remove(el)


def _ensure_readable(p, min_half_pt=20, size="22"):
    """範本用來留間距的空白段落字級可能只有 6pt；填入文字後小於 10pt 的改成 11pt（w:sz 單位是半點）。"""
    for r in para_runs(p):
        rpr = r.find(qn("w:rPr"))
        for tag in ("w:sz", "w:szCs"):
            el = None if rpr is None else rpr.find(qn(tag))
            if el is not None and int(el.get(qn("w:val"))) < min_half_pt:
                el.set(qn("w:val"), size)


def replace_span(p, start, end, new_text):
    """把段落文字 [start, end) 換成 new_text，保留起點所在 run 的格式。"""
    runs = para_runs(p)
    pos = 0
    first = None
    for r in runs:
        t = run_text(r)
        a, b = pos, pos + len(t)
        pos = b
        if b <= start or a >= end:
            continue
        s0, s1 = max(start, a) - a, min(end, b) - a
        if first is None:
            first = r
            _set_run_text(r, t[:s0] + new_text + t[s1:])
        else:
            _set_run_text(r, t[:s0] + t[s1:])
    if first is None:
        r = _new_run_like(p)
        _set_run_text(r, new_text)
        _drop_format(r, "w:color", "w:highlight")
        return
    if new_text.strip():
        _drop_format(first, "w:color", "w:highlight")      # 官方範本有些空格藏了紅字或黃色螢光，填入的內容要用一般黑字
    _match_prev_size(runs, first)


def _match_prev_size(runs, r):
    """空格常被設成較大字級；填入的文字改用前一個有字的 run 的字級，保留底線等其他格式。"""
    i = runs.index(r)
    prev = next((x for x in reversed(runs[:i]) if run_text(x).strip()), None)
    if prev is None:
        return
    def size_el(run, tag):
        rpr = run.find(qn("w:rPr"))
        return None if rpr is None else rpr.find(qn(tag))
    for tag in ("w:sz", "w:szCs"):
        src = size_el(prev, tag)
        if src is None:
            # 前一個 run 沿用段落預設字級，填入的文字也移除自己的字級設定
            dst = size_el(r, tag)
            if dst is not None:
                dst.getparent().remove(dst)
            continue
        rpr = r.find(qn("w:rPr"))
        if rpr is None:
            rpr = r.makeelement(qn("w:rPr"), {})
            r.insert(0, rpr)
        dst = rpr.find(qn(tag))
        if dst is not None:
            dst.addprevious(copy.deepcopy(src))   # 原位替換，維持 rPr 子元素順序
            rpr.remove(dst)
        else:
            rpr.append(copy.deepcopy(src))


def set_para_text(p, text):
    runs = para_runs(p)
    if runs:
        replace_span(p, 0, len(para_text(p)), text)
    else:
        r = _new_run_like(p)
        _set_run_text(r, text)
        _drop_format(r, "w:color", "w:highlight")


def set_cell_text(tc, text):
    """把整個儲存格換成 text（多行用 \\n），保留第一段的格式，多餘段落清空。"""
    paras = cell_paras(tc)
    if not paras:
        raise FillError("儲存格沒有段落")
    set_para_text(paras[0], text)
    for p in paras[1:]:
        if para_runs(p):
            set_para_text(p, "")


def _is_blank_cell(tc):
    t = norm(cell_text(tc))
    return t == "" or re.fullmatch(r"(年月)?", t) is not None or t in ("年月", "年月日")


# ---------- 定位 ----------

def _pick(matches, op, what):
    nth = op.get("nth")
    if op.get("all"):
        if not matches:
            raise FillError(f"找不到{what}")
        return matches
    if nth is not None:
        if nth >= len(matches):
            raise FillError(f"{what}只有 {len(matches)} 處，沒有第 {nth} 處")
        return [matches[nth]]
    if len(matches) != 1:
        raise FillError(f"{what}命中 {len(matches)} 處（需剛好 1 處，可加 nth 指定）")
    return matches


def find_cells(body, label):
    """回傳 (tr, index) 清單：儲存格文字（去空白）等於 label。"""
    key = norm(label)
    out = []
    for tr in all_rows(body):
        for i, tc in enumerate(row_cells(tr)):
            if norm(cell_text(tc)) == key:
                out.append((tr, i))
    return out


def find_cells_containing(body, label):
    """退而求其次：儲存格文字包含 label（例如大標題與小題寫在同一格）。"""
    key = norm(label)
    out = []
    for tr in all_rows(body):
        for i, tc in enumerate(row_cells(tr)):
            if key in norm(cell_text(tc)) and not tc.findall(".//" + W_TBL):
                out.append((tr, i))
    return out


# ---------- 操作 ----------

def op_cell(body, op):
    """{"op":"cell","label":"姓名","values":["王小明"]}：填 label 右邊的儲存格；null 表示略過。"""
    for tr, i in _pick(find_cells(body, op["label"]), op, f"儲存格「{op['label']}」"):
        cells = row_cells(tr)
        vals = op["values"]
        if i + len(vals) >= len(cells) + 1:
            raise FillError(f"「{op['label']}」右邊只有 {len(cells) - i - 1} 格，放不下 {len(vals)} 個值")
        for k, v in enumerate(vals):
            if v is not None:
                set_cell_text(cells[i + 1 + k], str(v))


def op_rows(body, op):
    """{"op":"rows","header":"服務處所名稱","rows":[[...],...]}
    找到含 header 的標題列，從 header 所在欄起，往下逐列填入空白列；空白列不夠就複製最後一列。"""
    tr, col = _pick(find_cells(body, op["header"]), op, f"明細表頭「{op['header']}」")[0]
    data = op["rows"]
    if not data:
        return
    rows = []
    nxt = tr.getnext()
    while nxt is not None and nxt.tag == W_TR:
        cells = row_cells(nxt)
        if len(cells) <= col or not all(_is_blank_cell(c) for c in cells[col:col + len(data[0])]):
            break
        rows.append(nxt)
        nxt = nxt.getnext()
    if not rows:
        raise FillError(f"「{op['header']}」下方沒有空白列可填")
    while len(rows) < len(data):
        clone = copy.deepcopy(rows[-1])
        rows[-1].addnext(clone)
        rows.append(clone)
    for row, vals in zip(rows, data):
        cells = row_cells(row)
        for k, v in enumerate(vals):
            if v is not None:
                set_cell_text(cells[col + k], str(v))


def _owner_cell(p):
    """段落所屬最近一層儲存格；不在表格內回傳 None。"""
    el = p.getparent()
    while el is not None and el.tag != W_TC:
        el = el.getparent()
    return el


def scoped_paragraphs(body, op):
    """全部段落；有 scope 時只留「所在儲存格文字（或段落本身）含 scope」的段落。"""
    paras = all_paragraphs(body)
    scope = op.get("scope")
    if not scope:
        return paras
    out = []
    for p in paras:
        tc = _owner_cell(p)
        text = cell_text(tc) if tc is not None else para_text(p)
        if norm(scope) in norm(text):
            out.append(p)
    return out


def _anchor_hits(body, op):
    """回傳 [(段落, anchor 結束位置)]。anchor 為一般文字，anchor_re 為正規表示式。"""
    if op.get("anchor_re"):
        rx = re.compile(op["anchor_re"])
        what = f"樣式「{op['anchor_re']}」"
    else:
        rx = re.compile(re.escape(op["anchor"]))
        what = f"文字「{op['anchor']}」"
    hits = []
    for p in scoped_paragraphs(body, op):
        hits.extend((p, m.start(), m.end()) for m in rx.finditer(para_text(p)))
    return _pick(hits, op, what + (f"（範圍：{op['scope']}）" if op.get("scope") else ""))


def op_replace(body, op):
    """{"op":"replace","anchor":"事業名稱(全銜)：","pattern":"[ 　_]+","value":"..."}
    在含 anchor 的段落中，anchor 之後第一個符合 pattern 的片段換成 value。
    沒有 pattern 時直接把 anchor 本身換掉。該段落找不到 pattern 時，往後續 3 段找。
    可加 scope（限定所在儲存格含某段文字）、anchor_re（anchor 改用正規表示式）、nth/all。"""
    for p, a0, a1 in _anchor_hits(body, op):
        pattern = op.get("pattern")
        if not pattern:
            replace_span(p, a0, a1, op["value"])
            continue
        rx = re.compile(pattern)
        m = rx.search(para_text(p), a1)
        if m:
            replace_span(p, m.start(), m.end(), op["value"])
            continue
        q, done = p.getnext(), False
        for _ in range(3):
            if q is None or q.tag != W_P:
                break
            m = rx.search(para_text(q))
            if m:
                replace_span(q, m.start(), m.end(), op["value"])
                done = True
                break
            q = q.getnext()
        if not done:
            raise FillError(f"「{op.get('anchor') or op.get('anchor_re')}」之後找不到可填的空格（{pattern}）")


def op_fill_blanks(body, op):
    """{"op":"fill_blanks","anchor":"親友1：姓名：","values":["王大明","兄弟","0912..."]}
    anchor 之後同一段落中的空格（預設為連續底線或連續空白）依序填入；null 表示保留該空格。"""
    blank = re.compile(op.get("blank", r"_{2,}|[ 　]{2,}"))
    for p, a0, a1 in _anchor_hits(body, op):
        t = para_text(p)
        spans = [m.span() for m in blank.finditer(t, a1)]
        vals = op["values"]
        if len(spans) < len(vals):
            raise FillError(f"「{op.get('anchor')}」之後只有 {len(spans)} 個空格，放不下 {len(vals)} 個值")
        for (s0, s1), v in reversed(list(zip(spans, vals))):
            if v is not None and str(v).strip():   # 空值保留原本的底線，讓申請人手寫
                replace_span(p, s0, s1, str(v))


def op_check(body, op):
    """{"op":"check","option":"大學"}：把緊接在 option 前面的 □ 改成 ■。
    option_re 可用正規表示式（例：\\d+\\.原住民）；可加 scope、nth、all。"""
    rx = re.compile("□" + (op["option_re"] if op.get("option_re") else re.escape(op["option"])))
    targets = []
    for p in scoped_paragraphs(body, op):
        targets.extend((p, m.start()) for m in rx.finditer(para_text(p)))
    label = op.get("option") or op.get("option_re")
    for p, at in _pick(targets, op, f"勾選項「□{label}」" + (f"（範圍：{op['scope']}）" if op.get("scope") else "")):
        replace_span(p, at, at + 1, CHECKED)


def op_append_para(body, op):
    """{"op":"append_para","label":"五、營業項目","target":"next","text":"..."}
    在 label 儲存格（target=same）或其右邊儲存格（target=next）最後加一段文字；
    若該儲存格有空白段落，優先填進第一個空白段落。label 以「包含」比對。"""
    key = norm(op["label"])
    hits = []
    for tr in all_rows(body):
        cells = row_cells(tr)
        for i, tc in enumerate(cells):
            direct = "".join(para_text(p) for p in cell_paras(tc))
            if key in norm(direct):
                hits.append((cells, i))
    cells, i = _pick(hits, op, f"儲存格「{op['label']}」")[0]
    tc = cells[i + 1] if op.get("target", "same") == "next" else cells[i]
    lines = op["text"].split("\n")
    empties = [p for p in cell_paras(tc) if not para_text(p).strip()]
    for line in lines:
        if empties:
            target = empties.pop(0)
            set_para_text(target, line)
            _ensure_readable(target)
        else:
            last = cell_paras(tc)[-1]
            newp = copy.deepcopy(last)
            for r in list(newp.iter(W_R)):
                r.getparent().remove(r)
            tc.append(newp)
            set_para_text(newp, line)


def op_lines_below(body, op):
    """{"op":"lines_below","label":"（一）請說明產品…","text":"多行文字"}
    填入 label 這一列下方的空白列；行數多於空白列時，剩餘內容併入最後一列。"""
    hits = find_cells(body, op["label"]) or find_cells_containing(body, op["label"])
    tr, col = _pick(hits, op, f"標題列「{op['label']}」")[0]
    lines = [ln for ln in op["text"].split("\n")]
    rows = []
    nxt = tr.getnext()
    while nxt is not None and nxt.tag == W_TR and all(_is_blank_cell(c) for c in row_cells(nxt)):
        rows.append(nxt)
        nxt = nxt.getnext()
    if not rows:
        raise FillError(f"「{op['label']}」下方沒有空白列")
    chunks = lines[:len(rows) - 1] + ["\n".join(lines[len(rows) - 1:])] if len(lines) > len(rows) else lines
    for row, text in zip(rows, chunks):
        cell = row_cells(row)[0]
        set_cell_text(cell, text)
        for r in cell.iter(W_R):        # 各欄格式一致：部分欄位的空白列帶底線，內文不需要
            _drop_format(r, "w:u")


def op_next_para(body, op):
    """{"op":"next_para","anchor":"(三)請說明貸款用途","value":"..."}：整段換掉 anchor 段落的下一段（例如底線填寫區）。"""
    hits = [p for p in all_paragraphs(body) if op["anchor"] in para_text(p)]
    for p in _pick(hits, op, f"段落「{op['anchor']}」"):
        q = p.getnext()
        while q is not None and q.tag == W_P and not para_text(q).strip():
            q = q.getnext()
        if q is None or q.tag != W_P:
            raise FillError(f"「{op['anchor']}」後面沒有段落")
        set_para_text(q, op["value"])


OPS = {
    "cell": op_cell,
    "rows": op_rows,
    "replace": op_replace,
    "fill_blanks": op_fill_blanks,
    "check": op_check,
    "append_para": op_append_para,
    "lines_below": op_lines_below,
    "next_para": op_next_para,
}


def apply_ops(document, ops):
    """依序執行全部操作；回傳錯誤清單（空清單代表全部成功）。"""
    body = document.element.body
    errors = []
    for i, op in enumerate(ops):
        fn = OPS.get(op.get("op"))
        if fn is None:
            errors.append(f"#{i} 未知操作 {op.get('op')}")
            continue
        try:
            fn(body, op)
        except FillError as e:
            errors.append(f"#{i} {op.get('op')}：{e}")
    return errors
