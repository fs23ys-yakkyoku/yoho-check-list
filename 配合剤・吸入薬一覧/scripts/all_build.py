import sys, html
sys.path.insert(0, sys.argv[1])
from all_data import DATA as _DATA
from omit import OMIT
from stock import STOCK, STOCK_DATE
MODE = sys.argv[4] if len(sys.argv) > 4 else 'keep'
def _key(it): return it[0] if it[0] else it[2]
def _filt():
    out = []
    for cat, groups in _DATA:
        gs = []
        for gname, col, tint, items in groups:
            if MODE == 'keep':
                its = [it for it in items if _key(it) not in OMIT]
            else:
                its = [it[:7] + ((OMIT[_key(it)] + ('／' + it[7] if it[7] else '')),) for it in items if _key(it) in OMIT]
            if its: gs.append((gname, col, tint, its))
        if gs: out.append((cat, gs))
    return out
DATA = _filt()

# 目薬と外用は同じページ・同じシートに、別々の表で並べる（目薬を上に）
_ord = {"内服": 0, "目薬": 1, "外用": 2}
DATA = sorted(DATA, key=lambda x: _ord.get(x[0], 9))
SHARED = {"目薬": "目薬・外用", "外用": "目薬・外用"}
TITLE = '店舗採用 配合剤一覧' if MODE == 'keep' else '店舗採用 配合剤一覧（省いたもの）'
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont

OUT, HTML_OUT = sys.argv[2], sys.argv[3]
F = "Meiryo UI"
CAT_COL = {"内服": "1A1A1A", "外用": "1A1A1A", "目薬": "1A1A1A"}

def odd(cat, dose, freq):
    return cat == "内服" and not (dose == "1錠" and freq == "1回")

def count():
    n = 0
    for cat, groups in DATA:
        for g in groups:
            n += len(g[3])
    return n

wb = Workbook()
wb.remove(wb.active)
hdr = ["先発", "後発", "主成分", "1日量", "1日回数", "タイミング・注意" if MODE == "keep" else "省いた理由／タイミング・注意"]
widths = [30, 32, 66, 18, 12, 34]
for cat, groups in DATA:
    sname = SHARED.get(cat, cat)
    first = sname not in wb.sheetnames
    ws = wb.create_sheet(sname) if first else wb[sname]
    base = 1 if first else ws.max_row + 3
    ws.cell(row=base, column=1, value=f"{TITLE}（{cat}）").font = Font(name=F, size=16, bold=True)
    note = f"●＝自局採用（灰色は採用なし・名前の照合用）。主成分の（ ）は単剤の商品名＝重複チェック用。主成分の●＝その成分の単剤（同じ使い方）を店舗に在庫（{STOCK_DATE}）。ビタミンは同じビタミン（B1・B6・B12）の単剤でも●。"
    if cat == "内服":
        note += "赤字＝1日1回1錠ではない薬。含量は1錠（顆粒は1g）中。"
    elif cat == "外用":
        note += "吸入薬は「吸入薬 用法早見表」を参照。"
    ws.cell(row=base + 1, column=1, value=note).font = Font(name=F, size=10, color="C00000")
    for i, (h, w) in enumerate(zip(hdr, widths), 1):
        c = ws.cell(row=base + 3, column=i, value=h)
        c.font = Font(name=F, size=11, bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1A1A1A")
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[c.column_letter].width = w
    row = base + 4
    for gname, col, tint, items in groups:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
        g = ws.cell(row=row, column=1, value=gname)
        g.font = Font(name=F, size=11, bold=True, color="FFFFFF"); g.fill = PatternFill("solid", fgColor=col)
        for cc in range(2, 7):
            ws.cell(row=row, column=cc).fill = PatternFill("solid", fgColor=col)
        row += 1
        for sen, sa, kou, ka, cs, dose, freq, tm in items:
            od = odd(cat, dose, freq)
            def nm(s, a):
                return "—" if not s else (("● " if a else "") + s)
            comp = CellRichText([x for n, b in cs for x in (
                ([TextBlock(InlineFont(rFont=F, sz=10, b=True, color="C00000"), "●")] if (cat, n) in STOCK else [])
                + [TextBlock(InlineFont(rFont=F, sz=10, b=True), n)]
                + ([TextBlock(InlineFont(rFont=F, sz=9, b=True, color="1F4E9E"), f"（{b}）")] if b else [])
                + [TextBlock(InlineFont(rFont=F, sz=10, color="666666"), " ＋ ")])][:-1])
            vals = [nm(sen, sa), nm(kou, ka), comp, dose, freq, tm]
            for i, v in enumerate(vals, 1):
                c = ws.cell(row=row, column=i, value=v)
                c.fill = PatternFill("solid", fgColor=tint)
                c.border = Border(bottom=Side(style="hair", color="BBBBBB"))
                c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center" if i in (4, 5) else "left")
                if i == 3:
                    continue
                if i in (1, 2):
                    adopted = isinstance(v, str) and v.startswith("●")
                    c.font = Font(name=F, size=11, bold=adopted, color=("C00000" if (adopted and od) else ("000000" if adopted else "999999")))
                elif i in (4, 5):
                    c.font = Font(name=F, size=13 if len(v) <= 4 else 10, bold=True, color="C00000" if od else "000000")
                else:
                    c.font = Font(name=F, size=9, color="C00000" if ("外" in v or "★" in v or "不可" in v) else "333333")
            row += 1
    if sname == cat or cat == "外用":
        row += 1
        ws.cell(row=row, column=1, value="成人の通常用量。各薬の添付文書で確認（2026年11月）。詳しい用法は「1日2錠以上の配合剤一覧」「糖尿病 配合剤一覧」「吸入薬 用法早見表」も参照。").font = Font(name=F, size=9, color="777777")
    if first:
        ws.page_setup.orientation = "landscape"; ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
        if sname == cat:
            ws.freeze_panes = "A5"
            ws.print_title_rows = "4:4"

ws = wb.create_sheet("作成条件・対象外")
notes = [
 ("対象", "店舗の採用薬リスト（1,109行）に含まれる配合剤。内服・外用・目薬。"),
 ("抽出方法", "薬品名の「配合」と、YJコード（配合剤の分類番号）の両方で抽出し、名前に「配合」がない配合剤（リンデロン-VG、ロコアテープ、ピロリ除菌パック等）も含めた。"),
 ("省いたもの", "主成分のどれもが、単剤の医療用医薬品として存在しない配合剤（同じ投与経路で判断）は、単剤との重複・取り違えが起きないため別ファイルに分けた。調剤用の原料（ハッカ油・カンフル等）は単剤に数えていない。"),
 ("吸入薬", "吸入薬（配合剤を含む）は「吸入薬 用法早見表」に別にまとめているため、この一覧には入れていない。"),
 ("対象外", "注射剤：ソリクア配合注、ゾルトファイ配合注、ヴィアレブ配合持続皮下注。単一成分のもの：ヘパリン類似物質（ヒルドイド等）。"),
 ("用法・用量", "成人の通常用量。各薬の添付文書（PMDA・今日の臨床サポート掲載）で2026年11月に確認。"),
 ("更新", "採用薬の追加・削除時に該当シートへ1行追加・削除する。"),
]
for j, (a, b) in enumerate(notes, 1):
    ws.cell(row=j, column=1, value=a).font = Font(name=F, size=10, bold=True)
    c = ws.cell(row=j, column=2, value=b); c.font = Font(name=F, size=10); c.alignment = Alignment(wrap_text=True)
ws.column_dimensions["A"].width = 14; ws.column_dimensions["B"].width = 120
wb.save(OUT)

# ---------- HTML ----------
MARK = "<span class='ad'>●</span>"
def seg(s):
    """「／」で区切った名前は、区切りの位置で改行する（語の途中で切れないように）。"""
    ps = s.split("／")
    return "／<wbr>".join(f"<span class='nw'>{html.escape(x)}</span>" for x in ps) if len(ps) > 1 else html.escape(s)

sections = []
for cat, groups in DATA:
    n = sum(len(g[3]) for g in groups)
    parts = [f"<h2 class='cat'>{cat}<span>{n}項目</span></h2>",
             f"<table class='m'><thead><tr><th>先発</th><th>後発</th><th>主成分</th><th class='c'>1日量</th><th class='c'>1日回数</th><th>{'タイミング・注意' if MODE == 'keep' else '省いた理由／タイミング・注意'}</th></tr></thead>"]
    for gname, col, tint, items in groups:
        parts.append(f"<tbody class='grp'><tr class='g'><td colspan='6' style='background:#{col}'>{html.escape(gname)}</td></tr>")
        for sen, sa, kou, ka, cs, dose, freq, tm in items:
            od = odd(cat, dose, freq)
            def nm(s, a):
                if not s:
                    return "<span class='none'>—</span>"
                return f"<span class='ad'>●</span><b>{seg(s)}</b>" if a else f"<span class='na'>{seg(s)}</span>"
            comp = "<span class='pl'>＋</span>".join(
                f"<span class='ci'>{MARK if (cat, n) in STOCK else ''}{html.escape(n)}" + (f"<span class='br'>（{html.escape(b)}）</span>" if b else "") + "</span>" for n, b in cs)
            dcls = "num" if len(dose) <= 4 else "nums"
            fcls = "num" if len(freq) <= 4 else "nums"
            warn = " warn" if MODE == "keep" and ("外" in tm or "★" in tm or "不可" in tm or "超えない" in tm) else ""
            parts.append(f"<tr class='{'odd' if od else ''}' style='background:#{tint}'><td class='s'>{nm(sen, sa)}</td><td class='s'>{nm(kou, ka)}</td>"
                         f"<td class='cp'>{comp}</td><td class='{dcls}'>{html.escape(dose)}</td><td class='{fcls}'>{html.escape(freq)}</td>"
                         f"<td class='tm{warn}'>{html.escape(tm)}</td></tr>")
        parts.append("</tbody>")
    parts.append("</table>")
    # 目薬は新しいページから、外用は目薬に続けて載せる（目薬の見出しだけが前のページに残らないように。2026-12-17）
    cont = " class='cont'" if (cat == "外用" and sections) else ""
    sections.append(f"<section{cont}>{''.join(parts)}</section>")

page = f"""<!doctype html><html lang="ja"><meta charset="utf-8"><style>
@page {{ size: A4 landscape; margin: 8mm 9mm; }}
body {{ font-family: 'Noto Sans CJK JP', sans-serif; margin:0; color:#1a1a1a; }}
header {{ display:flex; align-items:flex-end; justify-content:space-between; border-bottom:3px solid #1a1a1a; padding-bottom:3px; margin-bottom:4px; }}
h1 {{ font-size: 19pt; margin: 0; }}
.lead {{ font-size: 9.5pt; font-weight:700; color:#fff; background:#c0392b; padding:3px 10px; border-radius:4px; }}
.legend {{ font-size:8.5pt; color:#444; margin:0 0 4px; }}
section + section {{ break-before: page; }}
section.cont {{ break-before: auto; margin-top: 12px; }}
h2.cat {{ font-size:15pt; margin:4px 0 4px; padding:2px 10px; border-left:8px solid #1a1a1a; background:#f2f2f2; }}
h2.cat span {{ font-size:9pt; color:#666; margin-left:10px; font-weight:400; }}
table.m {{ width:100%; border-collapse:collapse; }}
thead {{ display: table-header-group; }}
tbody.grp {{ break-inside: avoid; }}
table.m th {{ background:#1a1a1a; color:#fff; font-size:9pt; padding:3px 6px; text-align:left; }}
table.m th.c {{ text-align:center; }}
table.m td {{ padding:3px 6px; border-top:1px solid rgba(0,0,0,.08); vertical-align:middle; }}
tr.g td {{ color:#fff; font-weight:700; font-size:9.5pt; padding:2px 8px; }}
td.s {{ font-size:9.5pt; width:17%; }}
td.s .na {{ color:#999; }}
.nw {{ white-space:nowrap; }}
td.s .none {{ color:#bbb; }}
.ad {{ color:#c0392b; margin-right:2px; }}
td.cp {{ font-size:8.5pt; width:34%; line-height:1.3; }}
.ci {{ font-weight:600; }}
.br {{ color:#1f4e9e; font-weight:700; }}
.pl {{ margin:0 3px; color:#888; font-weight:700; }}
td.num {{ width:8%; text-align:center; font-size:13pt; font-weight:900; }}
td.nums {{ width:8%; text-align:center; font-size:8pt; font-weight:700; }}
td.tm {{ font-size:8pt; width:16%; color:#333; }}
td.tm.warn {{ color:#c0392b; font-weight:700; }}
tr.odd td.num, tr.odd td.nums {{ color:#c0392b; }}
tr.odd td.s b {{ color:#c0392b; }}
.foot {{ font-size:7.5pt; color:#777; margin-top:4px; }}
</style><body>
<header><h1>{TITLE}</h1><div class="lead">全{count()}項目（内服・外用・目薬）※吸入薬は別表</div></header>
<p class="legend"><span style="color:#c0392b">●</span>＝自局採用品（灰色は採用なし・名前の照合用）。主成分の<span style="color:#1f4e9e;font-weight:700">（ ）</span>は単剤の商品名＝重複チェック用。主成分の<span style="color:#c0392b">●</span>＝その成分の単剤（同じ使い方）を店舗に在庫（{STOCK_DATE}）。ビタミンは同じビタミン（B1・B6・B12）の単剤でも●。内服の<span style="color:#c0392b;font-weight:700">赤字＝1日1回1錠ではない薬</span>。成人の通常用量（添付文書で確認、2026年11月）。</p>
{''.join(sections)}
</body></html>"""
open(HTML_OUT, "w", encoding="utf-8").write(page)
