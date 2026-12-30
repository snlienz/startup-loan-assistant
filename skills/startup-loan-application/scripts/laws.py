"""從勞動力發展署「微型創業鳳凰」網站（beboss）擷取三種創業貸款的法規全文，存成 Markdown，並更新版本清單。

用法：
    python3 scripts/laws.py snapshot            # 擷取全部法規與官網公布的利率，覆寫 references/laws/*.md，更新 laws.json
    python3 scripts/laws.py snapshot micro ei   # 只擷取指定的貸款種類
    python3 scripts/laws.py show                # 列出清單裡的版本資訊，不連網

結束代碼：0＝條文、利率與清單記錄相同；1＝有條文或利率變動（已更新檔案，請用 git diff 檢視；條文變動要更新 rules.md）；2＝擷取失敗。

條文變動以「去掉所有空白後的全文 SHA-256」判斷，不看網頁上的更新日期（那個日期常常變動，條文卻沒改）。
法規修正後的處理步驟見 references/laws/README.md。
"""
import hashlib
import html
import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

LAWS_DIR = Path(__file__).resolve().parent.parent / "references" / "laws"
MANIFEST = LAWS_DIR / "laws.json"
CN_DIGITS = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def cn2int(s):
    """把「一百十五」「一百零三」「九十八」「三十」這類中文數字轉成整數。"""
    total, num = 0, 0
    for ch in s:
        if ch in CN_DIGITS:
            num = CN_DIGITS[ch]
        elif ch == "百":
            total += (num or 1) * 100
            num = 0
        elif ch == "十":
            total += (num or 1) * 10
            num = 0
        else:
            raise ValueError(f"無法解析的中文數字：{s}")
    return total + num


def roc_date(text):
    """從「中華民國一百十五年七月三十日…」取出 115-07-30；找不到就回傳 None。"""
    m = re.search(r"([零一二三四五六七八九十百]+)年([零一二三四五六七八九十]+)月([零一二三四五六七八九十]+)日", text)
    if not m:
        return None
    y, mo, d = (cn2int(g) for g in m.groups())
    return f"{y}-{mo:02d}-{d:02d}"


def roc_today():
    t = date.today()
    return f"{t.year - 1911}-{t.month:02d}-{t.day:02d}"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8-sig")


def clean(fragment):
    """HTML 片段轉純文字：<br>、<p> 換行，去標籤，每行去頭尾空白，去空行。"""
    s = re.sub(r"<br\s*/?>|</?p[^>]*>", "\n", fragment)
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    lines = [ln.strip().strip("\u3000") for ln in s.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def parse(page):
    """回傳 (沿革清單, [(條號, 條文), ...])。頁面格式是 beboss 法規介紹頁的 provision_list / provision_ct。"""
    i = page.find('<div class="provision_list">')
    if i < 0:
        raise ValueError("頁面找不到 provision_list，網站版型可能改了")
    body = page[i:]
    end = body.find("</dl>")
    body = body[: end if end > 0 else len(body)]
    history = [clean(li) for li in re.findall(r"<li>(.*?)</li>", body, re.S)]
    articles = [(clean(dt), clean(dd)) for dt, dd in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", body, re.S)]
    if not history or not articles:
        raise ValueError("沿革或條文是空的，網站版型可能改了")
    return history, articles


def parse_rate(page):
    """從貸款介紹頁的範例取出 (年利率小數, 民國日期)，例：「115年12月23日郵政儲金…計為年息2.42％」→ (0.0242, "115-12-23")。"""
    text = re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", page)))
    m = re.search(r"(\d+)年(\d+)月(\d+)日郵政儲金2年期定期儲金機動利率為.{0,60}?計為年息([\d.]+)[％%]", text)
    if not m:
        raise ValueError("頁面找不到利率範例，網站文字可能改了")
    y, mo, d = (int(g) for g in m.groups()[:3])
    return round(float(m.group(4)) / 100, 6), f"{y}-{mo:02d}-{d:02d}"


def digest(history, articles):
    text = "".join(history) + "".join(no + art for no, art in articles)
    return hashlib.sha256(re.sub(r"\s+", "", text).encode("utf-8")).hexdigest()


def render(law, history, articles, snapshot):
    out = [
        f"# {law['name']}",
        "",
        f"- 來源：[勞動力發展署 微型創業鳳凰網站 法規介紹]({law['url']})",
        f"- 最新修正：{law['amended']}；生效：{law.get('effective') or '見沿革'}",
        f"- 擷取日期：{snapshot}",
        "",
        "> 本檔由 `scripts/laws.py snapshot` 產生，請勿手改。條文以官方公告為準。",
        "",
        "## 沿革",
        "",
        *[f"{k}. {h}" for k, h in enumerate(history, 1)],
        "",
        "## 條文",
        "",
    ]
    for no, art in articles:
        out += [f"### {no.rstrip('、')}", "", *[f"{ln}  " for ln in art.splitlines()], ""]
    out[-1:] = [""]
    return "\n".join(out).rstrip() + "\n"


def snapshot(ids):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    today = roc_today()
    changed, failed = [], []
    for law in manifest["laws"]:
        if ids and law["id"] not in ids:
            continue
        try:
            history, articles = parse(fetch(law["url"]))
        except Exception as e:  # 網路或版型問題都算擷取失敗
            failed.append(law["id"])
            print(f"✗ {law['id']}：擷取失敗（{e}）")
            continue
        h = digest(history, articles)
        old = law.get("sha256")
        law["amended"] = roc_date(history[-1]) or law.get("amended")
        law["latest_history"] = history[-1]
        law["articles"] = len(articles)
        law["sha256"] = h
        law["snapshot"] = today
        (LAWS_DIR / law["file"]).write_text(render(law, history, articles, today), encoding="utf-8")
        if old and old != h:
            changed.append(law["id"])
            print(f"△ {law['id']}：條文有變動（最新修正 {law['amended']}），請 git diff references/laws/{law['file']}")
        else:
            print(f"✓ {law['id']}：{'首次擷取' if not old else '條文未變動'}（最新修正 {law['amended']}，{len(articles)} 條／點）")
    rate = manifest["rate"]
    rate_changed = False
    try:
        annual, as_of = parse_rate(fetch(rate["source"]))
        rate_changed = annual != rate["annual"]
        print(f"{'△' if rate_changed else '✓'} 利率：{annual * 100:.3f}%（{as_of}）" + (f"，原為 {rate['annual'] * 100:.3f}%" if rate_changed else "，未變動"))
        rate["annual"], rate["as_of"] = annual, as_of
    except Exception as e:
        failed.append("rate")
        print(f"✗ 利率：擷取失敗（{e}）")
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if failed:
        return 2
    if changed:
        print("\n有法規變動：依 references/laws/README.md 的步驟更新 rules.md、validate.py，再更新 laws.json 的 rules_checked。")
        return 1
    return 1 if rate_changed else 0


def show():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    print(f"rules.md 最後依條文核對：{manifest['rules_checked']}")
    print(f"年利率：{manifest['rate']['annual'] * 100:.3f}%（{manifest['rate']['as_of']} 官網範例，機動利率）")
    for law in manifest["laws"]:
        print(f"- {law['id']}：{law['name']}，最新修正 {law.get('amended')}，擷取 {law.get('snapshot')}")
    for form in manifest["forms"]:
        print(f"- 申請書 {form['id']}：{form['version']}（{form['source']}）")
    return 0


def load_manifest():
    """給其他程式讀清單用。"""
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["snapshot"]:
        sys.exit(snapshot(set(args[1:])))
    if args[:1] == ["show"]:
        sys.exit(show())
    print(__doc__)
    sys.exit(2)
