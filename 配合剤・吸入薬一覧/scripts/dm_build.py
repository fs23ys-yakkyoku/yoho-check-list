import sys, html
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont

OUT, HTML_OUT = sys.argv[1], sys.argv[2]
F = "Meiryo UI"
P = "https://www.pmda.go.jp/PmdaSearch/iyakuDetail/"
CS = "https://clinicalsup.jp/jpoc/drugdetails.aspx?code="

# (グループ, 先発, 後発, [(成分, 含量, 単剤名)], 1日量, 1日回数, タイミング, 採用=先発/後発, 注意, 出典)
GROUPS = [
 ("ビグアナイド系（メトホルミン）を含む", "C0392B", "FDEDEC", [
  ("エクメット配合錠LD", "メホビル配合錠LD「トーワ」", [("ビルダグリプチン", "50mg", "エクア"), ("メトホルミン", "250mg", "メトグルコ")],
   2, 2, "朝・夕", "後発", "1日1回・毎食後（1日3回）は用法外", P + "480235_3969104F1037_1_03"),
  ("エクメット配合錠HD", "メホビル配合錠HD「トーワ」", [("ビルダグリプチン", "50mg", "エクア"), ("メトホルミン", "500mg", "メトグルコ")],
   2, 2, "朝・夕", "後発", "同上", P + "480235_3969104F1037_1_03"),
  ("イニシンク配合錠", "", [("アログリプチン", "25mg", "ネシーナ"), ("メトホルミン", "500mg", "メトグルコ")],
   1, 1, "食直前または食後", "先発", "", CS + "66519"),
  ("メタクト配合錠LD", "", [("ピオグリタゾン", "15mg", "アクトス"), ("メトホルミン", "500mg", "メトグルコ")],
   1, 1, "朝食後", "先発", "", P + "400061_3969100F1020_2_08"),
  ("メタクト配合錠HD", "", [("ピオグリタゾン", "30mg", "アクトス"), ("メトホルミン", "500mg", "メトグルコ")],
   1, 1, "朝食後", "先発", "", P + "400061_3969100F1020_2_08"),
 ]),
 ("DPP-4阻害薬 ＋ SGLT2阻害薬", "1F618D", "EAF2FA", [
  ("カナリア配合錠", "", [("テネリグリプチン", "20mg", "テネリア"), ("カナグリフロジン", "100mg", "カナグル")],
   1, 1, "朝食前または朝食後", "先発", "", P + "400315_3969106F1028_1_20"),
  ("スージャヌ配合錠", "", [("シタグリプチン", "50mg", "ジャヌビア／グラクティブ"), ("イプラグリフロジン", "50mg", "スーグラ")],
   1, 1, "朝食前または朝食後", "先発", "", P + "170050_3969107F1022_1_11"),
  ("トラディアンス配合錠AP", "", [("エンパグリフロジン", "10mg", "ジャディアンス"), ("リナグリプチン", "5mg", "トラゼンタ")],
   1, 1, "朝食前または朝食後", "先発", "", "https://www.info.pmda.go.jp/downfiles/ph/GUI/650168_3969108F1027_1_03G.pdf"),
 ]),
 ("DPP-4阻害薬 ＋ チアゾリジン系（ピオグリタゾン）", "1E8449", "E9F7EF", [
  ("リオベル配合錠LD", "", [("アログリプチン", "25mg", "ネシーナ"), ("ピオグリタゾン", "15mg", "アクトス")],
   1, 1, "朝食前または朝食後", "先発", "", P + "470310_3969103F1024_2_03"),
  ("リオベル配合錠HD", "", [("アログリプチン", "25mg", "ネシーナ"), ("ピオグリタゾン", "30mg", "アクトス")],
   1, 1, "朝食前または朝食後", "先発", "", P + "470310_3969103F1024_2_03"),
 ]),
 ("グリニド系（速効型インスリン分泌促進薬） ＋ α-GI", "7D3C98", "F4ECF8", [
  ("グルベス配合錠", "", [("ミチグリニド", "10mg", "グルファスト"), ("ボグリボース", "0.2mg", "ベイスン")],
   3, 3, "毎食直前", "先発", "食後は用法外（食直前）", CS + "59693"),
 ]),
]

DUP = [
 ("メトホルミン", "エクメット／メホビル・イニシンク・メタクト", "メトホルミンとの併用、配合剤どうしの併用は成分の重複"),
 ("ピオグリタゾン", "メタクト・リオベル", "ピオグリタゾンとの併用は重複"),
 ("ネシーナ®", "イニシンク・リオベル", "ネシーナとの併用は重複"),
 ("DPP-4阻害薬：ジャヌビア®、トラゼンタ®、ビルダグリプチン、テネリア®、ネシーナ®、スイニー®、サキサグリプチン、マリゼブ®",
  "エクメット／メホビル・イニシンク・リオベル・カナリア・スージャヌ・トラディアンス",
  "配合剤と合わせてDPP-4阻害薬が2種類にならないか（同効重複）。マンジャロ・GLP-1受容体作動薬（下の★）とは併用しない"),
 ("★マンジャロ®（GIP/GLP-1）、GLP-1受容体作動薬：オゼンピック®、リベルサス®〈飲み薬〉、トルリシティ®、ソリクア®配合注、ゾルトファイ®配合注",
  "DPP-4阻害薬を含む配合剤：エクメット／メホビル・イニシンク・リオベル・カナリア・スージャヌ・トラディアンス（上のDPP-4阻害薬の単剤とも同じ）",
  "DPP-4阻害薬（単剤・配合剤とも）とは併用しない（どちらもGLP-1受容体を介して効き、併用時の有効性・安全性は確認されていない）"),
 ("SGLT2阻害薬：カナグル®、ジャディアンス®、スーグラ®、ダパグリフロジン、デベルザ®、ルセフィ®",
  "カナリア・スージャヌ・トラディアンス", "配合剤と合わせてSGLT2阻害薬が2種類にならないか（同効重複）"),
 ("ミチグリニド・ボグリボース（同系統：ナテグリニド・ミグリトール）", "グルベス",
  "ミチグリニド・ボグリボースとの併用は重複。ナテグリニド（グリニド）・ミグリトール（α-GI）も同効重複"),
]

def comp_text(cs):
    return " ＋ ".join(f"{n} {d}（{b}）" for n, d, b in cs)

# ---------------- Excel ----------------
wb = Workbook()
ws = wb.active
ws.title = "DM配合剤一覧"
thin = Side(style="thin", color="BFBFBF")
ws["A1"] = "糖尿病 配合剤一覧（自局採用品）"
ws["A1"].font = Font(name=F, size=16, bold=True)
ws["A2"] = "●＝自局採用。1日1回1錠でないもの（エクメット／メホビル・グルベス）は赤字。主成分の（ ）は単剤の商品名＝重複チェック用。"
ws["A2"].font = Font(name=F, size=10, color="C00000")
hdr = ["先発", "後発（自局採用）", "主成分（1錠中）", "1日量（最大）", "1日回数", "タイミング", "注意", "出典"]
widths = [24, 30, 64, 12, 10, 18, 28, 26]
for i, (h, w) in enumerate(zip(hdr, widths), 1):
    c = ws.cell(row=4, column=i, value=h)
    c.font = Font(name=F, size=11, bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1A1A1A")
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws.column_dimensions[c.column_letter].width = w
row = 5
for gname, col, tint, items in GROUPS:
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
    g = ws.cell(row=row, column=1, value=gname)
    g.font = Font(name=F, size=11, bold=True, color="FFFFFF"); g.fill = PatternFill("solid", fgColor=col)
    row += 1
    for sen, kou, cs, dose, freq, tm, adopt, note, src in items:
        odd = freq != 1
        red = "C00000" if odd else "000000"
        sen_t = ("● " if adopt == "先発" else "") + sen
        kou_t = (("● " if adopt == "後発" else "") + kou) if kou else "—"
        comp = CellRichText([x for n, d, b in cs for x in (
            TextBlock(InlineFont(rFont=F, sz=11, b=True), f"{n} {d}"),
            TextBlock(InlineFont(rFont=F, sz=10, color="1F4E9E"), f"（{b}）"),
            TextBlock(InlineFont(rFont=F, sz=11), " ＋ "))][:-1])
        vals = [sen_t, kou_t, comp, f"{dose}錠", f"{freq}回", tm, note, src]
        for i, v in enumerate(vals, 1):
            c = ws.cell(row=row, column=i, value=v)
            c.fill = PatternFill("solid", fgColor=tint)
            c.border = Border(bottom=Side(style="hair", color="BBBBBB"))
            c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center" if i in (4, 5) else "left")
            if i != 3:
                bold = (i in (1, 2) and v.startswith("●")) or i in (4, 5)
                c.font = Font(name=F, size=14 if i in (4, 5) else (11 if i <= 2 else 10), bold=bold,
                              color=red if i in (4, 5) else ("888888" if (i in (1, 2) and not v.startswith("●")) else "000000"))
        lk = ws.cell(row=row, column=8); lk.hyperlink = src; lk.font = Font(name=F, size=8, color="0563C1", underline="single")
        row += 1
row += 1
ws.cell(row=row, column=1, value="成分の重複・併用チェック").font = Font(name=F, size=13, bold=True)
row += 1
for i, h in enumerate(["採用している単剤（先発のみ採用は商品名®、後発は成分名）", "この成分を含む配合剤", "確認すること"], 1):
    c = ws.cell(row=row, column=[1, 3, 7][i - 1], value=h)
    c.font = Font(name=F, size=10, bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E78")
for cc in (2, 4, 5, 6, 8):
    ws.cell(row=row, column=cc).fill = PatternFill("solid", fgColor="1F4E78")
ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)
ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=6)
ws.merge_cells(start_row=row, start_column=7, end_row=row, end_column=8)
row += 1
for a, b, c_ in DUP:
    for col0, col1, v in ((1, 2, a), (3, 6, b), (7, 8, c_)):
        ws.merge_cells(start_row=row, start_column=col0, end_row=row, end_column=col1)
        c = ws.cell(row=row, column=col0, value=v); c.font = Font(name=F, size=10, bold=(col0 == 1 or a.startswith("★")), color="C00000" if a.startswith("★") else "000000")
        if a.startswith("★"):
            for cc in range(col0, col1 + 1):
                ws.cell(row=row, column=cc).fill = PatternFill("solid", fgColor="FDEDEC")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[row].height = 30
    row += 1
row += 1
ws.cell(row=row, column=1, value="成人の通常用量。添付文書で確認（2026年11月）。いずれも1日量＝最大量（増量の規定なし）。").font = Font(name=F, size=9, color="777777")
ws.page_setup.orientation = "landscape"; ws.page_setup.paperSize = ws.PAPERSIZE_A4
ws.sheet_properties.pageSetUpPr.fitToPage = True
ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 1
ws.print_area = f"A1:H{row}"
ws.freeze_panes = "A5"
wb.save(OUT)

# ---------------- HTML (PDF) ----------------
body = []
for gname, col, tint, items in GROUPS:
    body.append(f"<tr class='g'><td colspan='6' style='background:#{col}'>{html.escape(gname)}</td></tr>")
    for sen, kou, cs, dose, freq, tm, adopt, note, src in items:
        odd = freq != 1
        def nm(s, me):
            if not s:
                return "<span class='none'>—</span>"
            return f"<span class='ad'>●</span><b>{html.escape(s)}</b>" if me else f"<span class='na'>{html.escape(s)}</span>"
        comp = "<span class='plus'>＋</span>".join(
            f"<span class='c'><b>{html.escape(n)} {html.escape(d)}</b><span class='br'>（{html.escape(b)}）</span></span>" for n, d, b in cs)
        nt = f"<div class='note'>{html.escape(note)}</div>" if note else ""
        body.append(f"<tr class='{'odd' if odd else ''}' style='background:#{tint}'>"
                    f"<td class='s'>{nm(sen, adopt == '先発')}</td><td class='s'>{nm(kou, adopt == '後発')}</td>"
                    f"<td class='cp'>{comp}</td><td class='num'>{dose}<small>錠</small></td>"
                    f"<td class='num'>{freq}<small>回</small></td><td class='tm'>{html.escape(tm)}{nt}</td></tr>")
import re as _re

def _tail(s):
    # 末尾の（…）を本文と分ける
    m = _re.match(r"^(.*?)（([^（）]*)）$", s)
    return (m.group(1), m.group(2)) if m and m.group(1) else (s, "")

def _items(s, sep):
    parts = [x for x in s.split(sep) if x]
    return f"<span class='sp'>{sep}</span>".join(f"<span class='it'>{html.escape(x)}</span>" for x in parts)

def cell_list(s, sep):
    star = ""
    if s.startswith("★"):
        star, s = "<span class='star'>★</span>", s[1:]
    body, note = _tail(s)
    lines, cur_lab, cur = [], "", []
    for tok in body.split("、"):
        if "：" in tok:
            if cur:
                lines.append((cur_lab, "、".join(cur)))
            cur_lab, t = tok.split("：", 1)
            cur = [t]
        else:
            cur.append(tok)
    if cur:
        lines.append((cur_lab, "、".join(cur)))
    out = []
    for k, (lab, txt) in enumerate(lines):
        labh = f"<span class='lb'>{html.escape(lab)}</span>" if lab else ""
        inner = "<span class='sp'>、</span>".join(_items(x, sep) for x in txt.split("、"))
        out.append(f"<div class='ln'>{star if k == 0 else ''}{labh}{inner}</div>")
    if note:
        out.append(f"<div class='nt'>{html.escape(note)}</div>")
    return "".join(out)

def cell_text(s):
    out = []
    for sent in [x for x in s.split("。") if x]:
        body, note = _tail(sent)
        out.append(f"<div class='ln'>{html.escape(body)}</div>" + (f"<div class='nt'>{html.escape(note)}</div>" if note else ""))
    return "".join(out)

dup = "".join(f"<tr class='{'hot' if a.startswith('★') else ''}'><td class='da'>{cell_list(a, '・')}</td><td class='dm'>{cell_list(b, '・')}</td><td class='dc'>{cell_text(c)}</td></tr>" for a, b, c in DUP)
page = f"""<!doctype html><html lang="ja"><meta charset="utf-8"><style>
@page {{ size: A4 landscape; margin: 8mm 9mm; }}
body {{ font-family: 'Noto Sans CJK JP', sans-serif; margin:0; color:#1a1a1a; }}
header {{ display:flex; align-items:flex-end; justify-content:space-between; border-bottom:3px solid #1a1a1a; padding-bottom:3px; margin-bottom:4px; }}
h1 {{ font-size: 19pt; margin: 0; }}
.lead {{ font-size: 10pt; font-weight:700; color:#fff; background:#c0392b; padding:3px 10px; border-radius:4px; }}
.legend {{ font-size:8.5pt; color:#444; margin:0 0 4px; }}
table.m {{ width:100%; border-collapse:collapse; }}
table.m th {{ background:#1a1a1a; color:#fff; font-size:9.5pt; padding:4px 7px; text-align:left; }}
table.m th.c {{ text-align:center; }}
table.m td {{ padding:4px 7px; border-top:1px solid rgba(0,0,0,.08); vertical-align:middle; }}
tr.g td {{ color:#fff; font-weight:700; font-size:10pt; padding:3px 8px; }}
td.s {{ font-size:11pt; width:17%; }}
td.s .na {{ color:#888; }}
td.s .none {{ color:#bbb; }}
.ad {{ color:#c0392b; margin-right:3px; }}
td.cp {{ font-size:10pt; width:38%; line-height:1.35; }}
.c {{ white-space:nowrap; }}
.br {{ color:#1f4e9e; font-weight:700; }}
.plus {{ margin:0 5px; color:#666; font-weight:700; }}
td.num {{ width:8%; text-align:center; font-size:20pt; font-weight:900; line-height:1; }}
td.num small {{ font-size:9pt; margin-left:1px; }}
td.tm {{ font-size:9.5pt; width:12%; }}
.note {{ font-size:8pt; color:#c0392b; font-weight:700; margin-top:2px; }}
tr.odd td.num {{ color:#c0392b; }}
tr.odd td.s b {{ color:#c0392b; }}
h2 {{ font-size:11.5pt; margin:8px 0 3px; }}
table.d {{ width:100%; border-collapse:collapse; font-size:9pt; }}
table.d th {{ background:#1f4e78; color:#fff; padding:3px 7px; text-align:left; font-size:8.5pt; }}
table.d td {{ padding:4px 8px; border-bottom:1px solid #ddd; vertical-align:middle; line-height:1.4; }}
.it {{ white-space:nowrap; }}
.sp {{ color:#888; }}
.lb {{ display:inline-block; font-size:7.5pt; color:#fff; background:#5d6d7e; border-radius:3px; padding:0 5px; margin-right:5px; font-weight:700; }}
.nt {{ font-size:7.5pt; color:#666; font-weight:400; }}
.ln + .ln {{ margin-top:1px; }}
td.da {{ font-weight:700; width:37%; }}
td.dm {{ width:30%; }}
td.dc {{ color:#c0392b; width:33%; }}
.hot td {{ background:#fdedec; font-weight:700; }}
.hot td.da {{ color:#c0392b; }}
.foot {{ font-size:7.5pt; color:#777; margin-top:4px; }}
</style><body>
<header><h1>糖尿病 配合剤一覧</h1><div class="lead">1日1回1錠 ではない配合剤がある！</div></header>
<p class="legend"><span style="color:#c0392b">●</span>＝自局採用品（灰色は採用なし・名前の照合用）。主成分の<span style="color:#1f4e9e;font-weight:700">（ ）</span>は単剤の商品名。<span style="color:#c0392b;font-weight:700">赤い数字＝1日1回1錠ではない薬</span>。1日量はいずれも最大量。</p>
<table class="m"><thead><tr><th>先発</th><th>後発</th><th>主成分（1錠中）</th><th class="c">1日量<br>（最大）</th><th class="c">1日<br>回数</th><th>タイミング</th></tr></thead><tbody>
{''.join(body)}
</tbody></table>
<h2>成分の重複・併用チェック（採用薬のみ。単剤や他の薬と一緒に出ていないか）</h2>
<table class="d"><thead><tr><th>採用している単剤（先発のみ採用は商品名®、後発は成分名）</th><th>この成分を含む配合剤</th><th>確認すること</th></tr></thead><tbody>{dup}</tbody></table>
<div class="foot">成人の通常用量。各薬の添付文書で確認（2026年11月）。</div>
</body></html>"""
open(HTML_OUT, "w", encoding="utf-8").write(page)
