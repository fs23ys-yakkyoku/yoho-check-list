import sys, html, re, unicodedata
sys.path.insert(0, sys.argv[1])
from inh_data import ROWS, RECON, G1, G2, GV, GT
from inh_comp import COMP, CLS
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont

OUT, HTML_OUT = sys.argv[2], sys.argv[3]
F = "Meiryo UI"
GROUPS = [G1, G2, GV, GT]
GCOL = {G1: ("1E8449", "E9F7EF"), G2: ("1F618D", "EAF2FA"), GV: ("CA6F1E", "FDF2E6"), GT: ("7D3C98", "F4ECF8")}
GSUB = {G1: "", G2: "", GV: "処方ごとに<br>確認", GT: ""}
GBR = {G1: "1日<br>1回", G2: "1日<br>2回", GV: "用量が<br>変わる", GT: "頓用<br>単回"}
thin = Side(style="thin", color="BFBFBF")
border = Border(left=thin, right=thin, top=thin, bottom=thin)
wrap = Alignment(wrap_text=True, vertical="top")
head_fill = PatternFill("solid", fgColor="1A1A1A")

def skey(n):
    return unicodedata.normalize("NFD", n).replace("゙", "").replace("゚", "")

# 後発品は先発品のすぐ下に並べる（後発の名前の頭 → 先発の名前の頭）
FOLLOW = {"ブデホル": "シムビコート"}

def grouped():
    out = []
    for g in GROUPS:
        items = sorted([r for r in ROWS if r[0] == g], key=lambda r: skey(r[1]))
        for gen, orig in FOLLOW.items():
            gi = [r for r in items if r[1].startswith(gen)]
            if gi and any(r[1].startswith(orig) for r in items):
                items = [r for r in items if not r[1].startswith(gen)]
                j = max(k for k, r in enumerate(items) if r[1].startswith(orig))
                items[j + 1:j + 1] = gi
        out.append((g, items))
    return out

def fmt_days(x):
    return f"{x:g}日"

def days_text(r):
    g, name, use, pd, tot, unit, *_ = r
    quick = r[10]
    if unit == "カプセル":
        return "1カプセル＝1日分"
    if unit == "容器":
        return "—"
    if quick:
        return "\n".join(f"{p.split('（')[0]} → {fmt_days(tot / d)}" for p, d in quick)
    return fmt_days(tot / pd)

NUM = re.compile(r"(1回\d+(?:〜\d+)?(?:吸入|カプセル)|1日\d+回|\d+(?:〜\d+)?吸入)")

def rich(u, base=11):
    blocks = []
    for p in NUM.split(u):
        if not p:
            continue
        if NUM.fullmatch(p):
            color = "1F4E9E" if p.endswith("回") else "C00000"
            blocks.append(TextBlock(InlineFont(rFont=F, sz=base + 1, b=True, color=color), p))
        else:
            blocks.append(TextBlock(InlineFont(rFont=F, sz=base, color="000000"), p))
    return CellRichText(blocks)

def _hl(e):
    e = re.sub(r"(1回\d+(?:〜\d+)?(?:吸入|カプセル))", r"<b class='t'>\1</b>", e)
    e = re.sub(r"(1日\d+回)", r"<b class='f'>\1</b>", e)
    return e

AL = re.compile(r"^(.*?)(1回\d+(?:〜\d+)?(?:吸入|カプセル))\s*×\s*(.*)$")

def _al(text):
    m = AL.match(text)
    if m and not m.group(1).strip():
        _, left, right = m.groups()
        return (f"<span class='l'>{_hl(html.escape(left))}</span><span class='x'>×</span>"
                f"<span class='r'>{_hl(html.escape(right))}</span>")
    return f"<span class='w'>{_hl(html.escape(text))}</span>"

def hrich(u):
    out = []
    for line in u.split("\n"):
        lab, body = (line.split("｜", 1) if "｜" in line else ("", line))
        out.append(f"<div class='al'><span class='lab'>{html.escape(lab)}</span>{_al(body)}</div>")
    return "".join(out)

def xl(u):
    return "\n".join(("　　" + l[1:]) if l.startswith("｜") else l.replace("｜", "：") for l in u.split("\n"))

DEV = ("タービュヘイラー", "エアロスフィア", "エアゾール", "インヘラー", "ディスカス", "エリプタ", "レスピマット",
       "吸入用カプセル", "吸入粉末剤", "エアー", "スイングヘラー")

def pname(n):
    for d in DEV:
        if d in n:
            i = n.index(d)
            if n[:i]:
                rest = re.sub(r"(\D)(\d+吸入)", r"\1 \2", n[i:])
                return n[:i], rest
    return n, ""

wb = Workbook()

# ---------- 1. 掲示用 ----------
ws = wb.active
ws.title = "掲示用"
ws["A1"] = "吸入薬 用法早見表（成人の標準用法）"
ws["A1"].font = Font(name=F, size=16, bold=True)
ws["A2"] = "新規・用法変更は必ずこの表と照合。継続処方も処方日数・本数が合うか、鑑査・投薬時に毎回計算して確認する。"
ws["A2"].font = Font(name=F, size=10, bold=True, color="C00000")
hdr = ["区分", "採用名", "主成分（薬効）", "標準用法（成人）", "適応"]
for i, h in enumerate(hdr, 1):
    c = ws.cell(row=4, column=i, value=h)
    c.font = Font(name=F, size=11, bold=True, color="FFFFFF"); c.fill = head_fill
    c.alignment = Alignment(horizontal="center", vertical="center")
row = 5
for g, items in grouped():
    col, tint = GCOL[g]
    gstart = row
    for k, r in enumerate(items):
        top = Side(style="medium", color=col) if k == 0 else Side(style="hair", color="BBBBBB")
        b = Border(top=top, bottom=Side(style="hair", color="BBBBBB"))
        kc = ws.cell(row=row, column=1, value=g if k == 0 else None)
        kc.fill = PatternFill("solid", fgColor=col); kc.font = Font(name=F, size=13, bold=True, color="FFFFFF")
        kc.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        accident = "★" in r[8]
        name = ("★ " if accident else "") + r[1]
        cr = CellRichText([x for cn, cl in COMP[r[1]] for x in (
            TextBlock(InlineFont(rFont=F, sz=10, b=True), cn),
            TextBlock(InlineFont(rFont=F, sz=9, b=True, color=CLS[cl][1]), f"（{CLS[cl][0]}）"),
            TextBlock(InlineFont(rFont=F, sz=10, color="888888"), "\n"))][:-1])
        vals = [name, cr, rich(xl(r[2])), r[6]]
        for i, v in enumerate(vals, 2):
            c = ws.cell(row=row, column=i, value=v)
            c.fill = PatternFill("solid", fgColor="FFE5E5" if accident else tint); c.border = b; c.alignment = wrap
            if i not in (3, 4):
                c.font = Font(name=F, size={2: 13, 5: 10}[i], bold=(i == 2),
                              color={2: "C00000" if accident else "000000", 5: "555555"}[i])
        row += 1
    if row - 1 > gstart:
        ws.merge_cells(start_row=gstart, start_column=1, end_row=row - 1, end_column=1)
ws.cell(row=row + 1, column=2, value="★＝過去に用法誤りの見逃しがあった薬（レルベア：1日2回・1回2吸入を4回スルー）").font = Font(name=F, size=9, color="C00000")
for L, w in zip("ABCDE", [10, 36, 46, 64, 20]):
    ws.column_dimensions[L].width = w
ws.page_setup.orientation = "landscape"; ws.page_setup.paperSize = ws.PAPERSIZE_A4
ws.sheet_properties.pageSetUpPr.fitToPage = True
ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
ws.print_title_rows = "4:4"; ws.freeze_panes = "A5"

# ---------- 2. 詳細表 ----------
ws2 = wb.create_sheet("詳細表")
cols = ["区分", "採用名", "標準用法（成人）", "1日吸入数", "1本の吸入数", "適応", "薬効区分", "監査ポイント", "採用状況", "出典（添付文書）"]
widths = [12, 34, 50, 10, 10, 18, 16, 50, 18, 28]
for i, (h, w) in enumerate(zip(cols, widths), 1):
    c = ws2.cell(row=1, column=i, value=h)
    c.font = Font(name=F, size=10, bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E78")
    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True); c.border = border
    ws2.column_dimensions[c.column_letter].width = w
rr = 2
for g, items in grouped():
    col, tint = GCOL[g]
    for r in items:
        pd = r[3] if r[3] is not None else ("1" if r[5] == "カプセル" else "処方による")
        tot = r[4] if r[4] is not None else ("—")
        vals = [g, r[1], xl(r[2]), pd if not isinstance(pd, str) or pd != "1" else 1, tot, r[6], r[7], r[8], r[11], r[9]]
        for i, v in enumerate(vals, 1):
            c = ws2.cell(row=rr, column=i, value=v)
            c.font = Font(name=F, size=10, bold=(i == 2)); c.alignment = wrap; c.border = border
        ws2.cell(row=rr, column=1).fill = PatternFill("solid", fgColor=tint)
        ws2.cell(row=rr, column=8).fill = PatternFill("solid", fgColor="FFF2CC")
        if "★" in r[8]:
            for i in (2, 8):
                ws2.cell(row=rr, column=i).font = Font(name=F, size=10, bold=True, color="C00000")
        lk = ws2.cell(row=rr, column=10); lk.hyperlink = r[9]; lk.font = Font(name=F, size=8, color="0563C1", underline="single")
        rr += 1
t = Table(displayName="吸入薬詳細", ref=f"A1:J{rr - 1}")
t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=False)
ws2.add_table(t)
ws2.freeze_panes = "C2"
ws2.page_setup.orientation = "landscape"; ws2.page_setup.paperSize = ws2.PAPERSIZE_A4
ws2.sheet_properties.pageSetUpPr.fitToPage = True
ws2.page_setup.fitToWidth = 1; ws2.page_setup.fitToHeight = 0
ws2.print_title_rows = "1:1"

yellow = PatternFill("solid", fgColor="FFFF00")

# ---------- 4. 採用薬との照合 ----------
ws4 = wb.create_sheet("採用薬との照合")
for i, (h, w) in enumerate(zip(["区分", "内容"], [40, 110]), 1):
    c = ws4.cell(row=1, column=i, value=h)
    c.font = Font(name=F, size=10, bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E78"); c.border = border
    ws4.column_dimensions[c.column_letter].width = w
for j, (a, b) in enumerate(RECON, 2):
    for i, v in enumerate((a, b), 1):
        c = ws4.cell(row=j, column=i, value=v); c.font = Font(name=F, size=10, bold=(i == 1)); c.alignment = wrap; c.border = border

# ---------- 5. 使い方・確認欄 ----------
ws5 = wb.create_sheet("使い方・確認欄")
notes = [
 ("① 新規・用法変更", "吸入薬の新規処方・用法変更は、調剤前に必ず「標準用法」と照合し、逸脱があれば疑義照会する。"),
 ("② 継続処方", "鑑査・投薬時に毎回、1本の吸入数と1日の吸入数から何日もつかを自分で計算し、処方日数・本数と合うか確認する（例：レルベア30吸入を1日4吸入なら7.5日でなくなる→30日処方1本は矛盾）。"),
 ("③ 用量が変わる薬", "シムビコート・ブデホル・パルミコート・オルベスコ・フルティフォームは処方ごとに用量が範囲内か確認する。"),
 ("④ 頓用", "メプチンは再処方の間隔が短い場合、使いすぎ（喘息コントロール不良）のサインとして確認する。"),
 ("⑤ 対象", "成人の標準用法。小児用量・適応（喘息／COPD）の違いに注意。"),
 ("出典", "各薬の添付文書（PMDA・今日の臨床サポート掲載）を2026年11月に確認。改訂時は「詳細表」の出典リンクで再確認する。"),
]
for j, (a, b) in enumerate(notes, 1):
    ws5.cell(row=j, column=1, value=a).font = Font(name=F, size=10, bold=True)
    c = ws5.cell(row=j, column=2, value=b); c.font = Font(name=F, size=10); c.alignment = wrap
j = len(notes) + 2
for k, lab in enumerate(["作成日", "添付文書照合日", "確認者"]):
    ws5.cell(row=j + k, column=1, value=lab).font = Font(name=F, size=10, bold=True)
    c = ws5.cell(row=j + k, column=2); c.fill = yellow; c.border = border
ws5.cell(row=j + 3, column=2, value="↑ 黄色のセルに記入する").font = Font(name=F, size=9, color="555555")
ws5.column_dimensions["A"].width = 18; ws5.column_dimensions["B"].width = 110

wb.save(OUT)

# ---------- 掲示用 HTML ----------
def hcomp(name):
    out = []
    for cn, cl in COMP[name]:
        lab, col = CLS[cl]
        out.append(f"<div class='cr'><span class='chip' style='background:#{col}'>{html.escape(lab)}</span>{html.escape(cn)}</div>")
    return "".join(out)

body = []
for g, items in grouped():
    col, tint = GCOL[g]
    for k, r in enumerate(items):
        acc = "★" in r[8]
        if k == 0 and body:
            body.append("</tbody><tbody class='grp'>")
        kana = (f"<td class='k' rowspan='{len(items)}' style='background:#{col}'><span>{GBR[g]}</span>"
                + (f"<small>{GSUB[g]}</small>" if GSUB[g] else "") + "</td>") if k == 0 else ""
        _m, _s = pname(r[1])
        _st = "<span class='star'>★</span>" if acc else ""
        nm = f"<span class='nm'>{_st}{html.escape(_m)}</span>" + (f"<span class='ns'>{html.escape(_s)}</span>" if _s else "")
        if r[10]:
            def sh(p):
                p = p.split("（")[0].replace("1回", "").replace("1日", "")
                return p
            days = " ／ ".join(f"<span class='nw'>{html.escape(sh(p))}→{fmt_days(r[4] / d)}</span>" for p, d in r[10])
        else:
            days = html.escape(days_text(r)).replace("\n", "<br>")
        body.append(f"<tr class='{'first' if k == 0 else ''} {'acc' if acc else ''}' style='--c:#{col};background:#{tint}'>{kana}"
                    f"<td class='n'>{nm}</td><td class='cp'>{hcomp(r[1])}</td><td class='u'>{hrich(r[2])}</td>"
                    f"<td class='i'>{html.escape(r[6])}</td></tr>")
page = f"""<!doctype html><html lang="ja"><meta charset="utf-8"><style>
@page {{ size: A4 landscape; margin: 8mm 9mm; }}
body {{ font-family: 'Noto Sans CJK JP', sans-serif; margin:0; color:#1a1a1a; }}
header {{ display:flex; align-items:flex-end; justify-content:space-between; border-bottom:3px solid #1a1a1a; padding-bottom:3px; margin-bottom:4px; }}
h1 {{ font-size: 18pt; margin: 0; }}
.lead {{ font-size: 10pt; font-weight:700; color:#fff; background:#c0392b; padding:3px 10px; border-radius:4px; }}
.legend {{ font-size:8.5pt; color:#444; margin: 0 0 4px; }}
table {{ width:100%; border-collapse: collapse; }}
th {{ background:#1a1a1a; color:#fff; font-size:9pt; padding:3px 7px; text-align:left; font-weight:600; }}
td {{ padding: 2.5px 7px; vertical-align: middle; line-height:1.3; border-top:1px solid rgba(0,0,0,.08); }}
tr.first td {{ border-top: 2.5px solid var(--c); }}
td.k {{ width: 52px; min-width:52px; text-align:center; color:#fff; vertical-align:middle; border-top:2.5px solid #fff !important; padding:4px 2px; }}
td.k span {{ display:block; font-size:12pt; font-weight:900; line-height:1.15; }}
td.k small {{ display:block; font-size:7pt; margin-top: 4px; line-height:1.2; }}
td.n {{ font-size: 11.5pt; font-weight: 700; width: 19%; line-height:1.2; }}
.nm {{ display:block; white-space:nowrap; }}
.ns {{ display:block; font-size:8.5pt; font-weight:600; color:#1a1a1a; white-space:nowrap; }}
td.cp {{ font-size: 8.5pt; width: 27%; line-height:1.25; }}
.cr {{ white-space:nowrap; margin:1px 0; }}
.chip {{ display:inline-block; color:#fff; font-size:7pt; font-weight:700; border-radius:3px; padding:0 4px; margin-right:4px; min-width:78px; text-align:center; }}
td.u {{ font-size: 9.5pt; width: 40%; }}
.lab {{ display:inline-block; width:6.6em; flex:none; font-size:7.5pt; color:#666; font-weight:700; }}
.w {{ white-space:normal; }}
td.d {{ font-size: 8.5pt; width: 16%; color:#1e8449; font-weight:700; }}
td.i {{ font-size: 8.5pt; color:#555; width: 14%; }}
tr.acc td:not(.k) {{ background:#ffe5e5; }}
tr.acc td.n {{ color:#c00000; }}
.star {{ color:#c00000; margin-right:3px; }}
b.t {{ color:#c00000; font-size:10.5pt; }}
b.f {{ color:#1f4e9e; font-size:10.5pt; }}
tbody.grp {{ break-inside: avoid; }}
thead {{ display: table-header-group; }}
.al {{ display:flex; align-items:baseline; white-space:nowrap; }}
.al .l {{ display:inline-block; width:8.6em; text-align:right; flex:none; }}
.al .x {{ display:inline-block; width:1.4em; text-align:center; flex:none; color:#555; }}
.al .r {{ white-space:normal; }}
.al + .al {{ margin-top:1px; }}
.nl {{ padding-left:0; }}
.nw {{ white-space:nowrap; }}
.foot {{ font-size:7.5pt; color:#777; margin-top:4px; display:flex; justify-content:space-between; }}
</style><body>
<header><h1>吸入薬 用法早見表</h1><div class="lead">新規・用法変更は必ずこの表と照合！</div></header>
<p class="legend">成人の標準用法・自局採用品。<b class='t'>赤＝1回の吸入数</b>　<b class='f'>青＝1日回数</b>　<span style='color:#c00000;font-weight:700'>★＝過去に用法誤りを見逃した薬</span><br>薬効：<span class='chip' style='background:#D35400'>吸入ステロイド</span><span class='chip' style='background:#1F618D'>β2刺激薬・長時間</span><span class='chip' style='background:#1E8449'>抗コリン薬・長時間</span><span class='chip' style='background:#C0392B'>β2刺激薬・短時間（発作時）</span>　含量は1吸入（カプセル）あたり</p>
<table><thead><tr><th style='min-width:52px'>区分</th><th>採用名</th><th>主成分（薬効）</th><th>標準用法（成人）</th><th>適応</th></tr></thead><tbody class='grp'>
{''.join(body)}
</tbody></table>
<div class="foot"><span>添付文書で確認（2026年11月）。最大量・監査ポイントはExcel「詳細表」を参照。</span><span>照合日：　　　　　確認者：　　　　　</span></div>
</body></html>"""
open(HTML_OUT, "w", encoding="utf-8").write(page)
