"""特殊な条件の注意の一覧を output/ に書き出す（xlsx と UTF-8 BOM付き CSV）。

入力：work/special/グループ.json と work/special/<ID>.json
出力：output/特殊条件の注意一覧.xlsx / .csv
並び：成分名の五十音順（同じ成分は種類の順）
"""
import csv
import json
import pathlib

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = pathlib.Path(__file__).resolve().parent.parent
SP = ROOT / "work" / "special"
OUT = ROOT / "output"
ORDER = ["切り替え", "併用で用法変更", "併用薬の減量", "服用間隔", "漸増・漸減", "腎機能・肝機能",
         "検査値・症状で休薬等", "その他"]
H = ["成分名", "薬効分類", "対象の採用品", "種類", "小分類", "手術・検査関連", "効果判定", "条件", "注意の要約", "添付文書の原文", "書かれている欄",
     "薬歴に反映済み", "根拠XMLファイル"]


def main():
    """2026-12-02 以降、マスタ（状態列あり）は正本なので作り直さない。現場用だけをマスタから作る。"""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import special_master as sm
    if sm.XLSX.exists():
        head, mrows = sm.load()
        if "状態" in head:
            rows = [[r.get(h, "") for h in H] for r in mrows if r.get("状態") != "販売中止"]
            make_field(rows)
            print("マスタは変更していません（正本）。現場用だけ作り直しました（販売中止は除外）。")
            return
    groups = json.load(open(SP / "グループ.json", encoding="utf-8"))
    rows = []
    for g in groups:
        p = SP / f"{g['ID']}.json"
        if not p.exists():
            continue
        for x in json.load(open(p, encoding="utf-8")):
            rows.append([x.get("成分名", ""), x.get("薬効分類", ""), x.get("対象の採用品", ""), x.get("種類", ""),
                         x.get("小分類", ""), x.get("手術・検査関連", ""), x.get("効果判定", ""), x.get("条件", ""), x.get("注意の要約", ""), x.get("原文", ""), x.get("欄", ""),
                         x.get("薬歴に反映済み", ""), g["XMLファイル"]])
    rows.sort(key=lambda r: (r[0] or "ん", r[2], ORDER.index(r[3]) if r[3] in ORDER else 99))
    OUT.mkdir(exist_ok=True)
    with open(OUT / "特殊条件の注意一覧.csv", "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(H)
        w.writerows(rows)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "特殊条件の注意"
    ws.append(H)
    for r in rows:
        ws.append(r)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDEBF7")
    for i, wdt in enumerate([18, 16, 26, 14, 16, 8, 8, 24, 50, 60, 18, 24, 30], 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = wdt
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(OUT / "特殊条件の注意一覧.xlsx")
    make_field(rows)
    from collections import Counter
    print(len(rows), Counter(r[3] for r in rows))


FH = ["成分名", "対象の採用品", "条件", "注意の要約", "種類", "小分類", "薬効分類", "薬歴に反映済み", "書かれている欄", "添付文書の原文"]
FW = [18, 26, 26, 55, 12, 14, 14, 20, 16, 60]


def make_field(rows):
    """現場用：目的別にシートを分けた一覧（マスタと同じ中身を切り出したもの）。"""
    d = [dict(zip(H, r)) for r in rows]
    sheets = [
        ("全件一覧", lambda x: True),
        ("手術・検査前の休薬", lambda x: x["手術・検査関連"] == "○"),
        ("効果判定の時期", lambda x: x["効果判定"] == "○"),
        ("腎機能・肝機能", lambda x: x["種類"] == "腎機能・肝機能"),
        ("相互作用", lambda x: x["種類"] in ("併用薬の減量", "服用間隔", "併用で用法変更")),
        ("切り替え・漸増漸減", lambda x: x["種類"] in ("切り替え", "漸増・漸減")),
        ("検査値・症状で休薬等", lambda x: x["種類"] == "検査値・症状で休薬等"),
        ("投薬日数・保険給付", lambda x: x["小分類"] == "投薬日数・保険給付"),
        ("その他", lambda x: x["種類"] == "その他" and x["手術・検査関連"] != "○" and x["効果判定"] != "○"
         and x["小分類"] != "投薬日数・保険給付"),
    ]
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, f in sheets:
        ws = wb.create_sheet(name)
        ws.append(FH)
        for x in d:
            if f(x):
                ws.append([x[h] for h in FH])
        for c in ws[1]:
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor="DDEBF7")
        for i, wdt in enumerate(FW, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = wdt
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions
        print(name, ws.max_row - 1)
    wb.save(OUT / "特殊条件の注意_現場用.xlsx")


if __name__ == "__main__":
    main()
