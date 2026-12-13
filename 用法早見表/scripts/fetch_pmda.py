"""採用薬（内服）の電子添文をPMDAから取得し、服用方法に関係する項目を抜き出す。

使い方:
  python3 scripts/fetch_pmda.py --list              # 対象品目の一覧を作るだけ
  python3 scripts/fetch_pmda.py --yj 1149019F1595 ... # 指定YJのみ取得
  python3 scripts/fetch_pmda.py --all               # 全件取得

- 取得したHTMLは cache/ に保存し、2回目以降は再取得しない
- PMDAへのアクセスは最低 DELAY 秒あける
"""
import argparse
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import openpyxl
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / "input" / "採用薬リスト_2026-11-08_作業用.xlsx"  # 店舗の情報の列を除いたもの（2026-12-13）
CACHE = ROOT / "cache"
OUT = ROOT / "work"
BASE = "https://www.pmda.go.jp/PmdaSearch/iyakuDetail/"
DELAY = 1.5
_last = [0.0]
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (pharmacy reference table builder)"

YJ_RE = re.compile(r"^\d{4}[0-9A-Z]{3}[A-Z]\d{3}[0-9A-Z]$")
KAMPO_WORDS = ["ツムラ", "クラシエ", "〔東洋〕", "（東洋）", "コタロー", "ブシ末", "コウジン末", "オースギ", "ＪＰＳ", "太虎"]


def z2h(s):
    return unicodedata.normalize("NFKC", s or "")


def route(yj):
    """薬価基準コード5-7桁目: 001-399 内用 / 400-699 注射 / 700-999 外用。
    配合剤など英字を含む場合は先頭が数字かで判断(英字=内用の配合剤コード)。"""
    seg = yj[4:7]
    if not seg.isdigit():
        return "内用"
    n = int(seg)
    return "内用" if n < 400 else "注射" if n < 700 else "外用"


def load_targets():
    ws = openpyxl.load_workbook(INPUT, read_only=True, data_only=True)["Sheet1"]
    rows = list(ws.iter_rows(values_only=True))
    head = rows[0]
    iname, iyj = head.index("薬品名"), head.index("YJコード")
    items, excluded = [], []
    for r in rows[1:]:
        name, yj = (r[iname] or "").strip(), str(r[iyj] or "").strip()
        if not YJ_RE.match(yj):
            excluded.append((name, yj, "YJコードが医薬品の形式でない"))
            continue
        if route(yj) != "内用":
            continue
        if yj[:2] in ("51", "52") or any(w in name for w in KAMPO_WORDS):
            excluded.append((name, yj, "漢方薬・生薬"))
            continue
        items.append({"name": name, "yj": yj})
    return items, excluded


def get(url):
    wait = DELAY - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    for attempt in range(4):
        try:
            r = S.get(url, timeout=60)
            _last[0] = time.time()
            if r.status_code == 200:
                r.encoding = "utf-8"
                return r.text
        except requests.RequestException:
            pass
        time.sleep(DELAY * (attempt + 2))
    raise RuntimeError(f"取得失敗: {url}")


def cached(key, url):
    p = CACHE / key
    if p.exists():
        return p.read_text(encoding="utf-8")
    txt = get(url)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt, encoding="utf-8")
    return txt


def norm_name(s):
    s = z2h(s)
    s = re.sub(r"[\s　]", "", s)
    s = re.sub(r"[‐‑‒–—―−ｰー-]", "-", s)  # ハイフン・マイナス記号の違いを無視
    return s.replace("〈", "<").replace("〉", ">").replace("「", "\"").replace("」", "\"").lower()


def list_rows(html):
    """GeneralListの各行 → (添付文書ID, [販売名...])"""
    out = []
    for m in re.finditer(r"<!--START:(\d+_[0-9A-Z]{12}_\d+_\d+)-->(.*?)</tr>", html, re.S):
        body = m.group(2)
        first = re.search(r"<td>(.*?)</td>", body, re.S)
        cell = first.group(1) if first else ""
        pop = re.search(r'popUp\("([^"]*)"\)', cell)
        txt = pop.group(1) if pop else re.sub(r"<[^>]+>", "", cell)
        out.append((m.group(1), [n.strip() for n in re.split(r"[／/]", z2h(txt)) if n.strip()]))
    return out


def find_doc_id(yj, name):
    """GeneralList(YJ上9桁 → 7桁)から、その品目自身の添付文書IDを探す。
    1) YJ12桁が一致する行  2) 販売名が一致する行（複数規格を1文書にまとめている場合）"""
    target = norm_name(name)
    for key in (yj[:9], yj[:7]):
        html = cached(f"list/{key}.html", BASE + "GeneralList/" + key)
        rows = list_rows(html)
        ids = [i for i, _ in rows if i.split("_")[1] == yj]
        if ids:
            return sorted(set(ids)), "YJ一致"
        ids = [i for i, ns in rows if any(norm_name(n) == target for n in ns)]
        if ids:
            return sorted(set(ids)), "販売名一致"
    return [], ""


WANT_RE = re.compile(r"^(6|7|8|14|16\.2)(\s|\.?\s|$)")


def clean(el):
    for t in el.select("sup.ReferenceBookRef, span.revisionThis-editor, a.HeaderRef, script, style"):
        t.decompose()
    for sub in el.select("span.section_header"):
        sub.replace_with(" [" + sub.get_text(strip=True) + "] ")
    for br in el.find_all(["br", "p", "li", "tr"]):
        br.insert_before(" ")
    txt = z2h(el.get_text(" "))
    return re.sub(r"\s+", " ", txt).strip()


def extract_sections(html):
    """新記載要領の電子添文HTMLから 6/7/8/14/16.2 の本文を取り出す。"""
    soup = BeautifulSoup(html, "lxml")
    out = {}
    for h in soup.select("h3.section_header"):
        head = z2h(h.get_text(" ", strip=True))
        m = re.match(r"^(\d+(?:\.\d+)*)\.?\s*(.*)$", head)
        if not m or not WANT_RE.match(m.group(1) + " "):
            continue
        sec = h.parent
        h.extract()
        out[m.group(1)] = clean(sec)
    if not out:
        # 旧記載要領（【用法・用量】など）の場合の簡易抽出
        text = z2h(soup.get_text("\n"))
        for key, pat in [("6", r"【用法・?用量】"), ("7", r"用法・?用量に関連する使用上の注意"),
                         ("14", r"適用上の注意"), ("16.2", r"食事の影響")]:
            mm = re.search(pat + r"(.{0,800})", text, re.S)
            if mm:
                out[key + "(旧)"] = re.sub(r"\s+", " ", mm.group(1)).strip()
    return out


def process(item):
    yj = item["yj"]
    rec = dict(item)
    try:
        ids, how = find_doc_id(yj, item["name"])
    except Exception as e:  # noqa
        rec["error"] = str(e)
        return rec
    if not ids:
        rec["error"] = "PMDAでこのYJコード・販売名の添付文書が見つからない"
        return rec
    rec["doc_ids"] = ids
    rec["match"] = how
    did = ids[-1]
    html = cached(f"doc/{did}.html", BASE + did)
    rec["yj_in_doc"] = yj in html
    soup = BeautifulSoup(html, "lxml")
    rv = soup.find(id="HDR_DateOfPreparationOrRevision")
    title = re.sub(r"\s+", " ", z2h(rv.get_text(" "))).replace("作成又は改訂年月", "").strip() if rv else ""
    rec["doc_id"] = did
    rec["revision"] = title
    rec["url"] = BASE + did
    rec["sections"] = extract_sections(html)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--yj", nargs="*")
    a = ap.parse_args()
    items, excluded = load_targets()
    OUT.mkdir(exist_ok=True)
    (OUT / "targets.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "excluded_pre.json").write_text(json.dumps(excluded, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"対象(内服・漢方除く): {len(items)}  事前除外: {len(excluded)}", file=sys.stderr)
    if a.list:
        return
    sel = items if a.all else [x for x in items if x["yj"] in set(a.yj or [])]
    store = OUT / "extracted.jsonl"
    done = set()
    if store.exists():
        for l in store.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            if "error" not in r:
                done.add(r["yj"])
    with store.open("a", encoding="utf-8") as f:
        for n, it in enumerate(sel, 1):
            if it["yj"] in done:
                continue
            rec = process(it)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{n}/{len(sel)}] {it['name']} {rec.get('error', rec.get('doc_id'))}", file=sys.stderr)


if __name__ == "__main__":
    main()
