import sys, html
sys.path.insert(0, sys.argv[1])
from data import ROWS, EXCLUDED
from comp import COMP
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.worksheet.table import Table, TableStyleInfo

OUT = sys.argv[2]
F = "Meiryo UI"
import re, unicodedata
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont

GROWS = [("あ", "アイウエオ"), ("か", "カキクケコ"), ("さ", "サシスセソ"), ("た", "タチツテト"),
         ("な", "ナニヌネノ"), ("は", "ハヒフヘホ"), ("ま", "マミムメモ"), ("や", "ヤユヨ"),
         ("ら", "ラリルレロ"), ("わ", "ワヲン")]
GCOL = {"あ": ("D9534F", "FDEDEC"), "か": ("E67E22", "FDF2E6"), "さ": ("C9A100", "FBF6DD"),
        "た": ("27AE60", "E9F7EF"), "な": ("16A085", "E6F6F3"), "は": ("2E86C1", "EAF2FA"),
        "ま": ("8E44AD", "F4ECF8"), "や": ("C2185B", "FBE9F0"), "ら": ("5D6D7E", "EEF0F2"), "わ": ("5D6D7E", "EEF0F2")}
GLABEL = {g: g for g, _ in GROWS}

def kana_group(name):
    ch = unicodedata.normalize("NFD", name[0])[0]
    ch = chr(ord(ch) + 0x60) if "ぁ" <= ch <= "ゖ" else ch
    for g, chars in GROWS:
        if ch in chars:
            return g
    return "わ"

def sort_key(name):
    return unicodedata.normalize("NFD", name).replace("゙", "").replace("゚", "")

def grouped():
    short = {"メホビル配合錠LD「トーワ」\nメホビル配合錠HD「トーワ」": "メホビル配合錠LD／HD「トーワ」",
             "スタレボ配合錠L100\nスタレボ配合錠L50": "スタレボ配合錠L100／L50"}
    pu = {"マドパー配合錠L100": "未服用：開始 1日1〜3錠 → 維持 1日3〜6錠\n既服用：レボドパ量の約1/5から（1〜3回に分割）",
          "マドパー配合錠L50": "未服用：開始 1日2〜6錠 → 維持 1日6〜12錠\n既服用：レボドパ量の約1/5から（1〜3回に分割）",
          "ドパコール配合錠L100": "未服用：開始 1日1〜3錠 → 標準維持 2錠×1日3回\n既服用：レボドパ量の約1/5から（1日3回に分割）",
          "ドパコール配合錠L50": "未服用：開始 1日2〜6錠 → 標準維持 4〜5錠×1日3回\n既服用：レボドパ量の約1/5から（1日3回に分割）"}
    rs = sorted([(short.get(r[1], r[1]), pu.get(r[1], r[3]), r[4], r[7], COMP[r[1]]) for r in ROWS], key=lambda x: sort_key(x[0]))
    out = []
    for g, _ in GROWS:
        items = [x for x in rs if kana_group(x[0]) == g]
        if items:
            out.append((g, items))
    return out

NUM = re.compile(r"(\d+(?:〜\d+)?(?:錠|カプセル)|1日\d+(?:〜\d+)?回|1日\d+回まで)")

def rich_usage(u):
    parts = NUM.split(u)
    blocks = []
    for p in parts:
        if not p:
            continue
        if NUM.fullmatch(p):
            color = "C00000" if ("錠" in p or "カプセル" in p) else "1F4E9E"
            blocks.append(TextBlock(InlineFont(rFont=F, sz=12, b=True, color=color), p))
        else:
            blocks.append(TextBlock(InlineFont(rFont=F, sz=11, color="000000"), p))
    return CellRichText(blocks)

def html_usage(u):
    out = []
    for line in u.split("\n"):
        e = html.escape(line)
        e = re.sub(r"(\d+(?:〜\d+)?(?:錠|カプセル))", r"<b class='t'>\1</b>", e)
        e = re.sub(r"(1日\d+(?:〜\d+)?回(?:まで)?)", r"<b class='f'>\1</b>", e)
        out.append(f"<div>{e}</div>")
    return "".join(out)

thin = Side(style="thin", color="BFBFBF")
border = Border(left=thin, right=thin, top=thin, bottom=thin)
head_fill = PatternFill("solid", fgColor="1F4E78")
warn_fill = PatternFill("solid", fgColor="FFF2CC")
wrap = Alignment(wrap_text=True, vertical="top")


wb = Workbook()

# ---- 1. 掲示用 ----
ws = wb.active
ws.title = "掲示用"
ws["A1"] = "1日2錠以上 服用する配合剤（自局採用品）"
ws["A1"].font = Font(name=F, size=16, bold=True)
ws["A2"] = "「配合剤＝1日1回1錠」とは限らない。回数・1回量・タイミングが添付文書どおりか確認する。中身の（ ）は単剤の商品名＝重複チェック用。詳細は「詳細表」シート。"
ws["A2"].font = Font(name=F, size=10, color="C00000")
hdr = ["", "自局採用名", "中身（1錠中）", "1回量 × 1日回数", "タイミング", "先発名（参考）"]
for i, h in enumerate(hdr, 1):
    c = ws.cell(row=4, column=i, value=h)
    c.font = Font(name=F, size=11, bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="333333")
    c.alignment = Alignment(horizontal="center", vertical="center")
row = 5
for g, items in grouped():
    col, tint = GCOL[g]
    gstart = row
    for k, (n, u, t, s, cp) in enumerate(items):
        top = Side(style="medium", color=col) if k == 0 else Side(style="hair", color="BBBBBB")
        b = Border(top=top, bottom=Side(style="hair", color="BBBBBB"))
        kc = ws.cell(row=row, column=1, value=GLABEL[g] if k == 0 else None)
        kc.fill = PatternFill("solid", fgColor=col); kc.font = Font(name=F, size=16, bold=True, color="FFFFFF")
        kc.alignment = Alignment(horizontal="center", vertical="top")
        cpr = CellRichText([x for nm_, br in cp for x in (
            [TextBlock(InlineFont(rFont=F, sz=10, b=True), nm_)]
            + ([TextBlock(InlineFont(rFont=F, sz=9, b=True, color="1F4E9E"), f"（{br}）")] if br else [])
            + [TextBlock(InlineFont(rFont=F, sz=10, color="666666"), " ＋ ")])][:-1])
        vals = [n, cpr, rich_usage(u), t if t != "規定なし" else "", s]
        for i, v in enumerate(vals, 2):
            c = ws.cell(row=row, column=i, value=v)
            c.fill = PatternFill("solid", fgColor=tint); c.border = b; c.alignment = wrap
            if i == 3:
                continue
            c.font = Font(name=F, size={2: 13, 4: 11, 5: 10, 6: 9}[i], bold=(i in (2, 5)),
                          color={2: "000000", 4: "000000", 5: "B7410E", 6: "8C8C8C"}[i])
        row += 1
    if row - 1 > gstart:
        ws.merge_cells(start_row=gstart, start_column=1, end_row=row - 1, end_column=1)
for L, w in zip("ABCDEF", [6, 32, 52, 50, 16, 26]):
    ws.column_dimensions[L].width = w
ws.page_setup.orientation = "landscape"; ws.page_setup.paperSize = ws.PAPERSIZE_A4
ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
ws.sheet_properties.pageSetUpPr.fitToPage = True
ws.print_title_rows = "4:4"
ws.freeze_panes = "A5"

# ---- 2. 詳細表 ----
ws2 = wb.create_sheet("詳細表")
cols = ["自局採用名", "配合成分・含量（1錠中）", "薬効分類", "1回量 × 1日回数", "服用タイミング", "1日最大量", "監査ポイント", "先発名・規格（参考）", "出典（添付文書）"]
widths = [28, 40, 28, 38, 16, 22, 52, 26, 30]
for i, (h, w) in enumerate(zip(cols, widths), 1):
    c = ws2.cell(row=1, column=i, value=h)
    c.font = Font(name=F, size=10, bold=True, color="FFFFFF"); c.fill = head_fill
    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True); c.border = border
    ws2.column_dimensions[c.column_letter].width = w
for j, r in enumerate(ROWS, 2):
    vals = [r[1], r[2], r[0], r[3], r[4], r[5], r[6], r[7], r[8]]
    for i, v in enumerate(vals, 1):
        c = ws2.cell(row=j, column=i, value=v)
        c.font = Font(name=F, size=10, bold=(i == 1))
        c.alignment = wrap; c.border = border
        if i == 7: c.fill = warn_fill
        if i == 9:
            c.hyperlink = v; c.font = Font(name=F, size=8, color="0563C1", underline="single")
tab = Table(displayName="配合剤詳細", ref=f"A1:I{len(ROWS)+1}")
tab.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=False)
ws2.add_table(tab)
ws2.freeze_panes = "B2"
ws2.page_setup.orientation = "landscape"; ws2.page_setup.paperSize = ws2.PAPERSIZE_A4
ws2.sheet_properties.pageSetUpPr.fitToPage = True
ws2.page_setup.fitToWidth = 1; ws2.page_setup.fitToHeight = 0
ws2.print_title_rows = "1:1"

# ---- 3. 対象外 ----
ws3 = wb.create_sheet("対象外（確認済み）")
for i, (h, w) in enumerate(zip(["理由", "区分", "採用品"], [30, 22, 110]), 1):
    c = ws3.cell(row=1, column=i, value=h)
    c.font = Font(name=F, size=10, bold=True, color="FFFFFF"); c.fill = head_fill; c.border = border
    ws3.column_dimensions[c.column_letter].width = w
for j, r in enumerate(EXCLUDED, 2):
    for i, v in enumerate(r, 1):
        c = ws3.cell(row=j, column=i, value=v); c.font = Font(name=F, size=10); c.alignment = wrap; c.border = border

# ---- 4. 注記 ----
ws4 = wb.create_sheet("作成条件・注記")
notes = [
 ("目的", "調剤・監査での用法ミス防止（例：メホビル配合錠LD 3錠/毎食後のスルー）"),
 ("対象", "1日合計2錠以上になり得る内服の配合剤（錠剤・カプセル）。用量に幅があり最小量では1日1錠となる薬も含む。"),
 ("採用品の範囲", "サエラ薬局倉敷2号店の採用薬リスト（1,109行）から抽出。名前に「配合」がない配合剤もYJコードで確認済み（該当なし）。"),
 ("用法・用量", "各薬の添付文書（PMDA、今日の臨床サポート掲載）で確認。2026年11月時点。改訂時は「出典」列のリンクで再確認。"),
 ("更新方法", "採用薬が増えたら「詳細表」に1行追加し、掲示用にも反映する。"),
 ("注意", "成人の通常用量を記載。小児・腎機能低下時などの用量は添付文書で確認すること。"),
]
for j, (k, v) in enumerate(notes, 1):
    a = ws4.cell(row=j, column=1, value=k); a.font = Font(name=F, size=10, bold=True)
    b = ws4.cell(row=j, column=2, value=v); b.font = Font(name=F, size=10); b.alignment = wrap
ws4.column_dimensions["A"].width = 16; ws4.column_dimensions["B"].width = 110

wb.save(OUT)

# ---- 掲示用 HTML (PDF化用) ----
def html_comp(cp):
    parts = []
    for nm_, br in cp:
        b_ = f"<span class='br'>（{html.escape(br)}）</span>" if br else ""
        parts.append(f"<span class='ci'>{html.escape(nm_)}{b_}</span>")
    return "<span class='pl'>＋</span>".join(parts)

body = []
for g, items in grouped():
    col, tint = GCOL[g]
    for k, (n, u, t, src, cp) in enumerate(items):
        cls = "first" if k == 0 else ""
        if k == 0 and body:
            body.append("</tbody><tbody class='grp'>")
        kana = f"<td class='k' rowspan='{len(items)}' style='background:#{col}'>{g}</td>" if k == 0 else ""
        tim = f"<span class='tm' style='border-color:#{col};color:#{col}'>{html.escape(t)}</span>" if t != "規定なし" else ""
        body.append(f"<tr class='{cls}' style='--c:#{col};background:#{tint}'>{kana}"
                    f"<td class='n'>{html.escape(n).replace(chr(10), '<br>')}</td>"
                    f"<td class='cp'>{html_comp(cp)}</td>"
                    f"<td class='u'>{html_usage(u)}</td><td class='tc'>{tim}</td>"
                    f"<td class='s'>{html.escape(src)}</td></tr>")
trs = "\n".join(body)
page = f"""<!doctype html><html lang="ja"><meta charset="utf-8"><style>
@page {{ size: A4 landscape; margin: 8mm 9mm; }}
body {{ font-family: 'Noto Sans CJK JP', sans-serif; margin:0; color:#1a1a1a; }}
header {{ display:flex; align-items:flex-end; justify-content:space-between; border-bottom:3px solid #1a1a1a; padding-bottom:3px; margin-bottom:5px; }}
h1 {{ font-size: 18pt; margin: 0; letter-spacing:.02em; }}
.lead {{ font-size: 10pt; font-weight:700; color:#fff; background:#c0392b; padding:3px 10px; border-radius:4px; }}
.legend {{ font-size:8.5pt; color:#444; margin: 0 0 4px; }}
.legend b.t, .legend b.f {{ font-size:9pt; }}
table {{ width:100%; border-collapse: collapse; }}
th {{ background:#1a1a1a; color:#fff; font-size:9pt; padding:3px 7px; text-align:left; font-weight:600; }}
td {{ padding: 2.5px 7px; vertical-align: middle; line-height:1.3; border-top:1px solid rgba(0,0,0,.08); }}
tr.first td {{ border-top: 2.5px solid var(--c); }}
td.k {{ width: 30px; text-align:center; color:#fff; font-size:20pt; font-weight:900; vertical-align:top; padding-top:4px; border-top:2.5px solid #fff !important; }}
td.n {{ font-size: 11.5pt; font-weight: 700; width: 20%; }}
td.cp {{ font-size: 8.5pt; width: 29%; line-height:1.3; }}
.ci {{ font-weight:600; }}
.br {{ color:#1f4e9e; font-weight:700; }}
.pl {{ color:#888; margin:0 3px; font-weight:700; }}
td.u {{ font-size: 9.5pt; width: 31%; }}
td.tc {{ width: 9%; }}
td.s {{ font-size: 7pt; color:#8a8a8a; width: 11%; }}
b.t {{ color:#c00000; font-size:11pt; }}
b.f {{ color:#1f4e9e; font-size:10.5pt; }}
.tm {{ display:inline-block; font-size:8.5pt; font-weight:700; border:1.5px solid; border-radius:10px; padding:0 7px; background:#fff; white-space:nowrap; }}
tbody.grp {{ break-inside: avoid; }}
thead {{ display: table-header-group; }}
.foot {{ font-size:7.5pt; color:#777; margin-top:4px; }}
</style><body>
<header><h1>1日2錠以上 服用する配合剤</h1><div class="lead">配合剤＝1日1回1錠 とは限らない！</div></header>
<p class="legend">自局採用品・五十音順。<b class='t'>赤＝錠数</b>　<b class='f'>青＝1日回数</b>　枠囲み＝服用タイミングの指定。中身の<span class='br'>（ ）</span>は単剤の商品名（重複チェック用）。回数・1回量・タイミングが添付文書どおりか確認する。</p>
<table><thead><tr><th></th><th>自局採用名</th><th>中身（1錠中）</th><th>1回量 × 1日回数</th><th>タイミング</th><th>先発名（参考）</th></tr></thead><tbody class='grp'>
{trs}
</tbody></table>
<div class="foot">成人の通常用量（添付文書で確認、2026年11月）。1日最大量・監査ポイントはExcel「詳細表」を参照。</div>
</body></html>"""
open(sys.argv[3], "w", encoding="utf-8").write(page)
