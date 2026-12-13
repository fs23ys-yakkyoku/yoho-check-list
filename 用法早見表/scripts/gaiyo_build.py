"""外用剤版：work_gaiyo/decisions.tsv から全件CSV/Excel、剤形別の早見表HTML、要確認リストを作る。"""
import csv, datetime as dt, html, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as B
from gaiyo_std import std_usage

ROOT = B.ROOT
W = ROOT / "work_gaiyo"
OUT = ROOT / "output_gaiyo"
GROUPS = ["貼付剤", "眼科用（点眼・眼軟膏）", "塗布剤（軟膏・クリーム・ローション等）", "点鼻・点耳",
          "坐剤・腟剤・浣腸", "口腔・咽頭用"]
KINDS = [
    ("時間・間隔", "#c6d8f5", "#10306b"),
    ("部位", "#c9e8c0", "#1d4d12"),
    ("量の上限", "#f6c8c8", "#6b1010"),
    ("使い方", "#cdeaea", "#0f4d4d"),
]
KIND_SET = {k for k, _, _ in KINDS}


def load_decisions():
    dec = {}
    for line in (W / "decisions.tsv").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split("\t") + [""] * 10
        d = dict(zip(B.DEC_COLS, f[:10]))
        d["include"] = d["include"].strip() == "1"
        d["star"] = d["star"].strip() == "1"
        dec[d["key"].strip()] = d
    return dec


def main():
    targets = json.loads((W / "targets.json").read_text(encoding="utf-8"))
    ext = {}
    for l in (W / "extracted.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(l)
        ext[r["yj"]] = r
    dec = load_decisions()
    OUT.mkdir(exist_ok=True)
    rows, listed, problems = [], [], []
    for t in targets:
        r = ext.get(t["yj"], {})
        did = r.get("doc_id", "")
        d = dec.get(t["yj"]) or dec.get(did)
        base = {"剤形": t["group"], "薬品名": t["name"], "YJコード": t["yj"], "添付文書ID": did,
                "標準用法（添付文書6項）": (r.get("sections") or {}).get("6", ""),
                "改訂": r.get("revision", ""), "照合方法": r.get("match", ""), "URL": r.get("url", "")}
        if not r or "error" in r:
            base.update({"判定": "取得できず", "根拠": r.get("error", "未取得")})
            problems.append({**base, "区分": "取得できず", "内容": base["根拠"]})
        elif d is None:
            base.update({"判定": "未判定", "根拠": ""})
            problems.append({**base, "区分": "未判定", "内容": ""})
        else:
            base.update({"判定": "載せる" if d["include"] else "載せない", "指定の種類": d["kind"],
                         "添付文書の用法": d["usage"], "理由の記載": "★" if d["star"] else "", "理由": d["reason"],
                         "確認した資料": d["source"], "根拠": d["basis"], "注記": d["note"]})
            if d["doubt"]:
                problems.append({**base, "区分": "判定に迷った", "内容": d["doubt"]})
            if d["include"]:
                for k in d["kind"].split("+"):
                    assert k in KIND_SET, (t, d)
                listed.append({**base, "_key": B.sort_key(t["name"], did, {})})
        rows.append(base)
    cols = ["剤形", "薬品名", "YJコード", "判定", "標準用法（添付文書6項）", "指定の種類", "添付文書の用法", "理由の記載", "理由", "確認した資料",
            "根拠", "注記", "添付文書ID", "改訂", "照合方法", "URL"]
    pcols = ["区分", "剤形", "薬品名", "YJコード", "内容", "判定", "添付文書ID", "URL"]
    with (OUT / "外用_判定結果_全件.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    with (OUT / "外用_要確認リスト.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, pcols, extrasaction="ignore"); w.writeheader(); w.writerows(problems)
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    for title, data, cc in [("判定結果_全件", rows, cols), ("要確認リスト", problems, pcols)]:
        ws = wb.active if title == "判定結果_全件" else wb.create_sheet()
        ws.title = title
        ws.append(cc)
        for c in ws[1]:
            c.font = Font(bold=True); c.fill = PatternFill("solid", fgColor="DDDDDD")
        for r in data:
            ws.append([r.get(c, "") for c in cc])
        ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
        for i, c in enumerate(cc, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = {"薬品名": 38, "標準用法（添付文書6項）": 60, "添付文書の用法": 40, "根拠": 50, "内容": 60, "URL": 30, "剤形": 22}.get(c, 14)
    wb.save(OUT / "外用_判定結果_全件.xlsx")
    listed.sort(key=lambda x: (GROUPS.index(x["剤形"]), x["_key"]))
    write_html(listed)
    print(f"全{len(rows)}品目 / 掲載 {len(listed)} / 要確認 {len(problems)}")


def chips(kind):
    colors = {k: (bg, fg) for k, bg, fg in KINDS}
    return "".join(f'<span class="kind" style="background:{colors[k][0]};color:{colors[k][1]};border-color:{colors[k][1]}">{html.escape(k)}</span>'
                   for k in kind.split("+"))


def write_html(listed):
    e = html.escape
    today = dt.date.today()
    legend = "".join(chips(k) for k, _, _ in KINDS)
    notes = []
    for r in listed:
        if r.get("注記") and r["注記"] not in notes:
            notes.append(r["注記"])
    sections = []
    for i, g in enumerate(GROUPS):
        rs = [r for r in listed if r["剤形"] == g]
        if not rs:
            continue
        trs = "\n".join(
            f'<tr><td class="name">{e(r["薬品名"])}</td><td class="std">{e(std_usage(r["薬品名"], r["標準用法（添付文書6項）"]))}</td><td class="k">{chips(r["指定の種類"])}</td>'
            f'<td class="use">{e(r["添付文書の用法"])}</td><td class="star">{e(r["理由の記載"])}</td>'
            f'<td class="why">{e(r["理由"])}</td><td class="src">{e(r["確認した資料"])}</td></tr>' for r in rs)
        sections.append(f"""<section class="grp">
<header><h1>用法に指定がある採用薬 早見表（外用）― {e(g)}</h1>
<span class="meta">作成日 {today:%Y年%-m月%-d日}　{len(rs)}品目　あいうえお順　★＝添付文書に理由の記載あり</span></header>
<div class="legend"><b>指定の種類：</b>{legend}</div>
<div class="scroll"><table>
<colgroup><col class="c1"><col class="c7"><col class="c2"><col class="c3"><col class="c4"><col class="c5"><col class="c6"></colgroup>
<thead><tr><th>薬品名</th><th>標準用法（1回量・回数）</th><th>指定の種類</th><th>添付文書の用法・使い方</th><th class="star">理由<br>記載</th><th>理由</th><th>確認した資料</th></tr></thead>
<tbody>
{trs}
</tbody></table></div></section>""")
    fn = "".join(f'<p class="fn">{e(n)}</p>' for n in notes)
    src = (OUT.parent / "output" / "早見表.html").read_text(encoding="utf-8")
    style = src[src.index("<style>"):src.index("</style>") + 8]
    style = style.replace("col.c1 { width:85mm; } col.c2 { width:31mm; } col.c3 { width:71mm; } col.c4 { width:7mm; } col.c5 { width:52mm; } col.c6 { width:33mm; }", "col.c1 { width:62mm; } col.c7 { width:52mm; } col.c2 { width:41mm; } col.c3 { width:54mm; } col.c4 { width:7mm; } col.c5 { width:34mm; } col.c6 { width:23mm; }\ntd.std { white-space:normal; }\ntd.use, td.why { white-space:normal; }\ntd.src { white-space:normal; font-size:8pt; }")
    style = style.replace(".kind {", ".kind + .kind { margin-left:0.8mm; }\n.kind {")
    style = style.replace("</style>", ".grp { break-before: page; } .grp:first-child { break-before: auto; }\n</style>")
    script = src[src.index("<script>"):src.index("</script>") + 9]
    script = script.replace("ls>-0.05){ ls-=0.01; td.style.letterSpacing=ls.toFixed(2)+'em'; }", "ls>-0.05){ ls-=0.01; td.style.letterSpacing=ls.toFixed(2)+'em'; }\n      if(td.scrollWidth>td.clientWidth+1 && td.classList.contains('name')){ td.style.whiteSpace='normal'; }")
    doc = f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>外用剤 用法早見表</title>
{style}</head>
<body><div class="wrap">
{chr(10).join(sections)}
<p class="note">吸入薬は掲載していません（吸入薬の用法早見表を参照）。使用回数（1日数回塗布など）だけの指定の薬、点眼剤に共通の注意（他の点眼と5分以上あける・涙嚢部圧迫・コンタクトレンズ）とステロイド外用剤の定型の注意は掲載していません。作成日時点の電子添文に基づきます。</p>
{fn}
</div>
{script}</body></html>"""
    (OUT / "外用_早見表.html").write_text(doc, encoding="utf-8")


if __name__ == "__main__":
    main()
