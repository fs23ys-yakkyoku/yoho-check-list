"""判定結果(work/decisions.json)から、全件CSV/Excel、早見表HTML/PDF、要確認リストを作る。"""
import csv
import datetime as dt
import html
import json
import re
import unicodedata
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
W = ROOT / "work"
OUT = ROOT / "output"
CACHE = ROOT / "cache"

KINDS = [
    # 種類, 背景色, 文字色
    ("食直前", "#f6c8c8", "#6b1010"),
    ("食前", "#fbd9b0", "#6a3a00"),
    ("空腹時", "#fff0a0", "#5a4a00"),
    ("起床時", "#c9e8c0", "#1d4d12"),
    ("就寝前", "#c6d8f5", "#10306b"),
    ("時間帯", "#dccdf2", "#3d1f6b"),
    ("食直後・食後必須", "#f5cbe3", "#6b1046"),
    ("飲み方", "#cdeaea", "#0f4d4d"),
]
KIND_SET = {k for k, _, _ in KINDS}


def z2h(s):
    return unicodedata.normalize("NFKC", s or "")


def kata2hira(s):
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def hiragana_name(doc_id):
    p = CACHE / "doc" / f"{doc_id}.html"
    if not p.exists():
        return ""
    soup = BeautifulSoup(p.read_text(encoding="utf-8"), "lxml")
    t = soup.get_text("\n")
    m = re.search(r"販売名ひらがな\s*\n\s*(\S+)", t)
    return z2h(m.group(1)) if m else ""


def sort_key(name, doc_id, readings):
    """あいうえお順の並べ替え用キー。先頭の規格(２５ｍｇ など)は無視。漢字始まりは読みを使う。"""
    n = z2h(name)
    n = re.sub(r"^[\d.]+\s*(mg|μg|g)\s*", "", n, flags=re.I)
    n = re.sub(r"^[A-Za-z]-", "", n)  # Ｌ－ケフレックス → ケフレックス
    if name in readings:
        n = readings[name]
    elif re.match(r"[一-鿿]", n):
        h = hiragana_name(doc_id)
        if h:
            n = re.sub(r"^[\d.]+\s*(mg|μg|g)\s*", "", h, flags=re.I)
    n = kata2hira(n).replace("ー", "")
    return n


DEC_COLS = ["key", "include", "kind", "usage", "star", "reason", "source", "basis", "doubt", "note"]


def load_decisions():
    """work/decisions.tsv: key(添付文書ID or YJ)\t載せる(1/0)\t種類\t用法\t★(1/0)\t理由\t資料\t根拠\t迷った点"""
    dec = {}
    for line in (W / "decisions.tsv").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split("\t") + [""] * 10
        d = dict(zip(DEC_COLS, f[:10]))
        d["include"] = d["include"].strip() == "1"
        d["star"] = d["star"].strip() == "1"
        dec[d["key"].strip()] = d
    return dec


def load():
    targets = json.loads((W / "targets.json").read_text(encoding="utf-8"))
    ext = {}
    for l in (W / "extracted.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(l)
        ext[r["yj"]] = r
    dec = load_decisions()
    readings = json.loads((W / "readings.json").read_text(encoding="utf-8")) if (W / "readings.json").exists() else {}
    return targets, ext, dec, readings


def main():
    targets, ext, dec, readings = load()
    OUT.mkdir(exist_ok=True)
    rows, listed, problems = [], [], []
    for t in targets:
        r = ext.get(t["yj"], {})
        did = r.get("doc_id", "")
        d = dec.get(t["yj"]) or dec.get(did)
        base = {
            "薬品名": t["name"], "YJコード": t["yj"], "添付文書ID": did,
            "改訂": r.get("revision", ""), "照合方法": r.get("match", ""),
            "URL": r.get("url", ""),
        }
        if "error" in r or not r:
            base.update({"判定": "取得できず", "根拠": r.get("error", "未取得")})
            problems.append({**base, "区分": "取得できず", "内容": base["根拠"]})
        elif d is None:
            base.update({"判定": "載せない", "根拠": "6・7・8・14・16.2に用法の指定に関する記載なし（キーワード該当なし）"})
        else:
            base.update({
                "判定": "載せる" if d["include"] else "載せない",
                "指定の種類": d.get("kind", ""), "添付文書の用法": d.get("usage", ""),
                "理由の記載": "★" if d.get("star") else "", "理由": d.get("reason", ""),
                "確認した資料": d.get("source", ""), "根拠": d.get("basis", ""), "注記": d.get("note", ""),
            })
            if d.get("doubt"):
                problems.append({**base, "区分": "判定に迷った", "内容": d["doubt"]})
            if d["include"]:
                assert d["kind"] in KIND_SET, (t, d)
                listed.append({**base, "_key": sort_key(t["name"], did, readings)})
        rows.append(base)

    cols = ["薬品名", "YJコード", "判定", "指定の種類", "添付文書の用法", "理由の記載", "理由", "確認した資料",
            "根拠", "注記", "添付文書ID", "改訂", "照合方法", "URL"]
    with (OUT / "判定結果_全件.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    pcols = ["区分", "薬品名", "YJコード", "内容", "判定", "添付文書ID", "URL"]
    with (OUT / "要確認リスト.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, pcols, extrasaction="ignore")
        w.writeheader()
        w.writerows(problems)
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill
        wb = openpyxl.Workbook()
        for title, data, cc in [("判定結果_全件", rows, cols), ("要確認リスト", problems, pcols)]:
            ws = wb.active if title == "判定結果_全件" else wb.create_sheet()
            ws.title = title
            ws.append(cc)
            for c in ws[1]:
                c.font = Font(bold=True)
                c.fill = PatternFill("solid", fgColor="DDDDDD")
            for r in data:
                ws.append([r.get(c, "") for c in cc])
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for i, c in enumerate(cc, 1):
                ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = {"薬品名": 38, "添付文書の用法": 40, "根拠": 50, "内容": 60, "URL": 30}.get(c, 14)
        wb.save(OUT / "判定結果_全件.xlsx")
    except Exception as e:  # noqa
        print("xlsx出力失敗", e)

    listed.sort(key=lambda x: x["_key"])
    write_html(listed)
    print(f"全{len(rows)}品目 / 掲載 {len(listed)} / 要確認 {len(problems)}")


def write_html(listed):
    seen = []
    for r in listed:
        if r.get("注記") and r["注記"] not in seen:
            seen.append(r["注記"])
    footnotes = "".join(f'<p class="fn">{html.escape(n)}</p>' for n in seen)
    today = dt.date.today()
    colors = {k: (bg, fg) for k, bg, fg in KINDS}
    legend = "".join(
        f'<span class="kind" style="background:{bg};color:{fg};border-color:{fg}">{k}</span>' for k, bg, fg in KINDS)
    trs = []
    for r in listed:
        bg, fg = colors[r["指定の種類"]]
        e = html.escape
        trs.append(
            f'<tr><td class="name">{e(r["薬品名"])}</td>'
            f'<td class="k"><span class="kind" style="background:{bg};color:{fg};border-color:{fg}">{e(r["指定の種類"])}</span></td>'
            f'<td class="use">{e(r["添付文書の用法"])}</td>'
            f'<td class="star">{e(r["理由の記載"])}</td>'
            f'<td class="why">{e(r["理由"])}</td>'
            f'<td class="src">{e(r["確認した資料"])}</td></tr>')
    doc = f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>用法指定 採用薬早見表</title>
<style>
@page {{ size: A4 landscape; margin: 9mm 9mm 11mm 9mm; }}
:root {{ --line:#9a9a9a; --zebra:#f1f1f1; --ink:#111; }}
* {{ box-sizing: border-box; }}
html, body {{ background:#fff; color:var(--ink); margin:0; }}
body {{ font-family: "IPAGothic","IPAPGothic","Hiragino Kaku Gothic ProN","Yu Gothic","Meiryo",sans-serif; font-size:9.5pt; }}
.wrap {{ max-width: 279mm; margin: 0 auto; padding: 0; }}
header {{ display:flex; align-items:baseline; gap:4mm; flex-wrap:wrap; margin-bottom:1mm; }}
h1 {{ font-size:14pt; margin:0; }}
.meta {{ font-size:9pt; color:#333; }}
.legend {{ display:flex; flex-wrap:wrap; gap:1.5mm; align-items:center; margin:0 0 2mm; font-size:9pt; }}
.legend b {{ margin-right:1mm; }}
.kind {{ display:inline-block; border:0.6pt solid; border-radius:2px; padding:0 1.2mm; font-weight:bold; font-size:9pt; line-height:1.35; white-space:nowrap; }}
table {{ width:279mm; border-collapse:collapse; table-layout:fixed; }}
thead {{ display: table-header-group; }}
th {{ background:#333; color:#fff; font-weight:bold; font-size:9pt; padding:1mm 1.2mm; text-align:left; border:0.5pt solid #333; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
td {{ padding:0.45mm 1.2mm; border-bottom:0.4pt solid var(--line); white-space:nowrap; overflow:hidden; text-overflow:clip; vertical-align:middle; line-height:1.3; }}
tbody tr:nth-child(even) td {{ background:var(--zebra); }}
tr {{ break-inside: avoid; page-break-inside: avoid; }}
* {{ -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
col.c1 {{ width:85mm; }} col.c2 {{ width:31mm; }} col.c3 {{ width:71mm; }} col.c4 {{ width:7mm; }} col.c5 {{ width:52mm; }} col.c6 {{ width:33mm; }}
td.star {{ text-align:center; font-size:10pt; }}
th.star {{ text-align:center; padding:1mm 0; }}
td.src, td.why {{ font-size:9pt; }}
.fn {{ margin:1mm 0 0; font-size:9pt; white-space:normal; break-inside:avoid; }}
.note {{ margin-top:3mm; font-size:9pt; border-top:0.6pt solid #333; padding-top:1.5mm; break-inside:avoid; }}
@media screen {{
  body {{ padding:16px; }}
  .wrap {{ max-width:1100px; }}
  .scroll {{ overflow-x:auto; }}

}}
</style></head>
<body><div class="wrap">
<header><h1>用法に指定がある採用薬 早見表（内服）</h1>
<span class="meta">作成日 {today:%Y年%-m月%-d日}　掲載 {len(listed)}品目　薬品名のあいうえお順　★＝添付文書に理由の記載あり</span></header>
<div class="legend"><b>指定の種類：</b>{legend}</div>
<div class="scroll"><table>
<colgroup><col class="c1"><col class="c2"><col class="c3"><col class="c4"><col class="c5"><col class="c6"></colgroup>
<thead><tr><th>薬品名</th><th>指定の種類</th><th>添付文書の用法</th><th class="star">理由<br>記載</th><th>理由</th><th>確認した資料</th></tr></thead>
<tbody>
{chr(10).join(trs)}
</tbody></table></div>
<p class="note">漢方薬と、用法が『食後』のみの薬は掲載していません。作成日時点の電子添文に基づきます。</p>
{footnotes}
</div>
<script>
(function(){{
  function fit(){{
    document.querySelectorAll('td').forEach(function(td){{
      td.style.letterSpacing='';
      var ls=0;
      while(td.scrollWidth>td.clientWidth+1 && ls>-0.05){{ ls-=0.01; td.style.letterSpacing=ls.toFixed(2)+'em'; }}
    }});
  }}
  if(document.readyState!=='loading') fit(); else document.addEventListener('DOMContentLoaded',fit);
  window.addEventListener('beforeprint',fit);
}})();
</script></body></html>"""
    (OUT / "早見表.html").write_text(doc, encoding="utf-8")


if __name__ == "__main__":
    main()
