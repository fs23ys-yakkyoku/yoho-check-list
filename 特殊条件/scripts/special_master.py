"""特殊条件の注意一覧（マスタ）を読み書きする共通処理。

2026-12-02 以降、マスタの正本は output/特殊条件の注意一覧.xlsx（ユーザーが「状態」を手で変える）。
- 既存の列名・列の順番は変えない。「状態」は最後の列。
- 「状態」は 確認待ち／採用中／採用外／販売中止 の4つ（入力規則でプルダウン）。
- 書き換える前に必ず output/backup/ にバックアップする。CSV（UTF-8 BOM）も同じ中身に保つ。

使い方（初回だけ）：
  python3 scripts/special_master.py --init-status   # 「状態」列を足し、全行を「採用中」にする
"""
import argparse
import csv
import datetime
import hashlib
import pathlib
import shutil

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = pathlib.Path(__file__).resolve().parent.parent
XLSX = ROOT / "output" / "特殊条件の注意一覧.xlsx"
CSV = ROOT / "output" / "特殊条件の注意一覧.csv"
BACKUP = ROOT / "output" / "backup"
COLS = ["成分名", "薬効分類", "対象の採用品", "種類", "小分類", "手術・検査関連", "効果判定", "条件", "注意の要約",
        "添付文書の原文", "書かれている欄", "薬歴に反映済み", "根拠XMLファイル", "状態"]
STATES = ["確認待ち", "採用中", "採用外", "販売中止"]
WIDTHS = [18, 16, 26, 14, 16, 8, 8, 24, 50, 60, 18, 24, 30, 10]


def display_name(name):
    """薬歴・一覧に書く薬品名：採用薬リストの薬品名からメーカー名を外したもの（2026-11-25 ユーザー指示）。
    「」内・先頭の〔〕・先頭のツムラ／クラシエを外す。ヘパリン類似物質ローションの2品目はメーカー名を残す。"""
    import re
    if name in ("ヘパリン類似物質ローション０．３％「ラクール」", "ヘパリン類似物質ローション０．３％「日医工」"):
        return name
    name = re.sub("「[^」]*」", "", name)
    name = re.sub("^〔[^〕]*〕", "", name)
    return re.sub("^(ツムラの生薬|ツムラ|クラシエ)", "", name)


def row_key(r):
    """行を見分けるキー（根拠XML・種類・条件・原文から作る）。"""
    s = "|".join(str(r.get(k, "") or "") for k in ("根拠XMLファイル", "種類", "条件", "添付文書の原文"))
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]


def load():
    ws = openpyxl.load_workbook(XLSX).active
    head = [c.value for c in ws[1]]
    rows = []
    for v in ws.iter_rows(min_row=2, values_only=True):
        if not any(v):
            continue
        rows.append({h: ("" if x is None else x) for h, x in zip(head, v)})
    return head, rows


def backup(tag=""):
    BACKUP.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    dst = BACKUP / f"特殊条件の注意一覧_{stamp}{tag}.xlsx"
    shutil.copy2(XLSX, dst)
    return dst


def save(rows):
    """マスタを書き出す（xlsx と CSV）。呼ぶ前に backup() すること。"""
    bad = [r for r in rows if r.get("状態") not in STATES]
    if bad:
        raise ValueError(f"状態が4つの値以外の行があります：{len(bad)}行")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "特殊条件の注意"
    ws.append(COLS)
    for r in rows:
        ws.append([r.get(c, "") for c in COLS])
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDEBF7")
    for i, w in enumerate(WIDTHS, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    col = openpyxl.utils.get_column_letter(len(COLS))
    dv = DataValidation(type="list", formula1='"' + ",".join(STATES) + '"', allow_blank=False,
                        showErrorMessage=True, errorTitle="状態", error="確認待ち／採用中／採用外／販売中止 から選んでください")
    dv.add(f"{col}2:{col}{max(len(rows) + 1, 2) + 3000}")  # 追加行にも効くよう余分に
    ws.add_data_validation(dv)
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(XLSX)
    with open(CSV, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(COLS)
        for r in rows:
            w.writerow([r.get(c, "") for c in COLS])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--init-status", action="store_true")
    a = ap.parse_args()
    if a.init_status:
        head, rows = load()
        if "状態" in head:
            print("すでに「状態」列があります。何もしません。")
            return
        assert head == COLS[:-1], f"列が想定と違います：{head}"
        b = backup("_状態追加前")
        for r in rows:
            r["状態"] = "採用中"
        save(rows)
        print(f"{len(rows)}行に「状態」=採用中 を付けました。バックアップ：{b.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
