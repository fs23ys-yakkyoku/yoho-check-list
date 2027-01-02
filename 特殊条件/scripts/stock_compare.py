"""店舗在庫一覧を前回と比べ、特殊条件の注意一覧（マスタ）の「状態」の変更案を作る。

使い方（詳しくは rules/在庫更新手順.md）：
  python3 scripts/stock_compare.py <最新の店舗在庫一覧.xlsx> --date 2026-12-02          # 変更案を作るだけ
  python3 scripts/stock_compare.py <最新の店舗在庫一覧.xlsx> --date 2026-12-02 --apply  # OK後に反映

決まり（2026-12-02 ユーザー指示）：
- 在庫ゼロの薬は在庫一覧に載らない。一覧から消えただけでは状態を変えない。
- 品目ごとの「最後に在庫一覧に載っていた日」を work/在庫/最終掲載日.csv に記録し、比べるたびに更新する（--apply 時）。
- 新規候補：最終掲載日.csv に一度も載っていない品目（＝前回になく今回ある、で未処理のもの）。
  添付文書と照合して行の下書きを作り「確認待ち」で追加する（special_add.py）。条件がなければ「該当なし」と記録し、次回から新規として出さない。
- 採用外にする案：その行の対象の採用品が、すべて最後に載ってから6か月以上たっているとき（行は消さない）。
- 採用中に戻す案：採用外の行の対象の採用品が、今回の一覧に1つでもあるとき。
- 販売中止は自動で判定しない（ユーザーが手で付ける）。
- マスタを書き換える前に変更案を見せ、OK（--apply）をもらう。書き換え前にバックアップする。
- 比べた在庫一覧は input/在庫一覧/在庫一覧_<日付>.xlsx に保存する（店舗名・店舗コードの列は消してから保存）。
"""
import argparse
import csv
import datetime
import json
import pathlib
import sys

import openpyxl

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import special_master as sm  # noqa: E402

TRACK = ROOT / "work" / "在庫" / "最終掲載日.csv"
STOCK_DIR = ROOT / "input" / "在庫一覧"
FIRST_LIST = ROOT / "input" / "採用薬リスト_作業用.xlsx"  # 店舗の情報の列を除いたもの（2026-12-13）
FIRST_DATE = "2026-11-22"  # 採用薬リスト（最初の在庫一覧）の日付
TH = ["YJコード", "薬品名", "最初に載った日", "最後に載っていた日", "特殊条件"]
KEEP_COLS = ("経", "先後", "薬品名", "メーカー名", "毒", "劇", "覚原", "向１", "向２", "向３", "冷所", "冷蔵", "剤形", "YJコード")  # 採用薬リスト_作業用と同じ列


def read_stock(path):
    ws = openpyxl.load_workbook(path, read_only=True).worksheets[0]
    it = ws.iter_rows(values_only=True)
    head = [str(h).strip() if h is not None else "" for h in next(it)]
    yi = next(i for i, h in enumerate(head) if "YJ" in h)
    ni = next((i for i, h in enumerate(head) if h == "薬品名"), None)
    out = {}
    for r in it:
        yj = str(r[yi] or "").strip()
        if yj:
            out[yj] = str(r[ni]).strip() if ni is not None and r[ni] else ""
    return out


def save_stock_copy(src, date):
    """作業に必要な列（KEEP_COLS）だけを残して、日付付きで保存する。
    このリポジトリは公開なので、店舗名・店舗コード・棚番号・卸・入庫日・在庫数なども残さない（2027-01-01）。"""
    STOCK_DIR.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.load_workbook(src)
    for ws in wb.worksheets:
        head = [c.value for c in ws[1]]
        for i in sorted([i for i, h in enumerate(head, 1) if str(h or "").strip() not in KEEP_COLS], reverse=True):
            ws.delete_cols(i)
    dst = STOCK_DIR / f"在庫一覧_{date}.xlsx"
    wb.save(dst)
    return dst


def load_track():
    if not TRACK.exists():
        return {}
    return {r["YJコード"]: r for r in csv.DictReader(open(TRACK, encoding="utf-8-sig"))}


def save_track(t):
    TRACK.parent.mkdir(parents=True, exist_ok=True)
    with open(TRACK, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.DictWriter(fp, TH)
        w.writeheader()
        for yj in sorted(t):
            w.writerow({k: t[yj].get(k, "") for k in TH})


def init_track():
    """最初の在庫一覧（採用薬リスト）から最終掲載日.csv を作る。既存の採用品は特殊条件＝既存。"""
    if TRACK.exists():
        return load_track()
    t = {yj: {"YJコード": yj, "薬品名": n, "最初に載った日": FIRST_DATE, "最後に載っていた日": FIRST_DATE, "特殊条件": "既存"}
         for yj, n in read_stock(FIRST_LIST).items()}
    save_track(t)
    return t


def mark_none(yjs, value="該当なし"):
    t = init_track()
    for yj in yjs:
        if yj in t:
            t[yj]["特殊条件"] = value
    save_track(t)


def previous_list(date):
    olds = sorted(p for p in STOCK_DIR.glob("在庫一覧_*.xlsx") if p.stem.split("_")[-1] < date) if STOCK_DIR.exists() else []
    return olds[-1] if olds else FIRST_LIST


def months_before(date, n):
    d = datetime.date.fromisoformat(date)
    y, m = d.year, d.month - n
    while m <= 0:
        y, m = y - 1, m + 12
    return datetime.date(y, m, min(d.day, 28)).isoformat()


def row_yjs(r, groups, name2yj, full_names=None):
    """行の対象の採用品（表示名）からYJコードを引く。
    同じ表示名の品目が複数あるとき（例：メーカー違いのクロピドグレル錠５０ｍｇ）は、
    根拠XMLのグループ、または根拠XMLのフォルダ名（＝元の薬品名）で絞る。"""
    names = [s.strip() for s in str(r.get("対象の採用品", "")).split("、") if s.strip()]
    xml = r.get("根拠XMLファイル", "")
    folder = xml.split("/")[0]
    grp = groups.get(xml, [])
    yjs = set()
    for n in names:
        g = [it["YJコード"] for it in grp if it["表示名"] == n]
        if g:
            yjs.update(g)
            continue
        cand = name2yj.get(n, set())
        if isinstance(cand, str):
            cand = {cand}
        if len(cand) > 1 and full_names:
            hit = {y for y in cand if full_names.get(y) == folder}
            if hit:
                cand = hit
        yjs.update(cand)
    return yjs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stock")
    ap.add_argument("--date", required=True, help="在庫一覧の日付（YYYY-MM-DD）")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    display_name = sm.display_name
    track = init_track()
    now = read_stock(a.stock)
    prev_path = previous_list(a.date)
    prev = read_stock(prev_path)
    head, rows = sm.load()
    groups = {g["XMLファイル"]: g["品目"] for g in json.load(open(ROOT / "work/special/グループ.json", encoding="utf-8"))}

    # 掲載日を更新した仮の記録
    t2 = {k: dict(v) for k, v in track.items()}
    new = []
    for yj, n in now.items():
        if yj not in t2:
            t2[yj] = {"YJコード": yj, "薬品名": n, "最初に載った日": a.date, "最後に載っていた日": a.date, "特殊条件": "下書き待ち"}
            new.append(yj)
        else:
            t2[yj]["最後に載っていた日"] = a.date
            if t2[yj]["特殊条件"] == "下書き待ち":
                new.append(yj)
    name2yj = {}
    for k, v in t2.items():
        name2yj.setdefault(display_name(v["薬品名"]), set()).add(k)
    full_names = {k: v["薬品名"] for k, v in t2.items()}
    limit = months_before(a.date, 6)
    to_out, to_back, unknown = [], [], []
    for r in rows:
        yjs = row_yjs(r, groups, name2yj, full_names)
        if not yjs:
            if r["状態"] in ("採用中", "採用外"):
                unknown.append(r)
            continue
        if r["状態"] == "採用中" and all(t2.get(y, {}).get("最後に載っていた日", "") <= limit for y in yjs):
            to_out.append((r, yjs))
        elif r["状態"] == "採用外" and any(y in now for y in yjs):
            to_back.append((r, yjs))
    gone = sorted(set(prev) - set(now))

    # 変更案のファイル
    out = ROOT / "work" / "在庫" / f"変更案_{a.date}.xlsx"
    out.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "新規候補"
    ws.append(["YJコード", "薬品名", "添付文書XML", "次にやること"])
    import special_add as sa
    for yj in new:
        xs = sa.find_xml(yj)
        ws.append([yj, t2[yj]["薬品名"], xs[0].relative_to(sa.XML_DIR).as_posix() if xs else "",
                   "下書きを作る（special_add.py prepare）" if xs else "XML取得待ち（メディナビで取得して input/pmda_xml/ へ）"])
    for title, items, newstate in (("採用外にする案", to_out, "採用外"), ("採用中に戻す案", to_back, "採用中")):
        ws = wb.create_sheet(title)
        ws.append(["成分名", "対象の採用品", "種類", "条件", "今の状態", "変更後", "対象のYJコード", "最後に載っていた日"])
        for r, yjs in items:
            ws.append([r["成分名"], r["対象の採用品"], r["種類"], r["条件"], r["状態"], newstate, "、".join(sorted(yjs)),
                       "、".join(t2.get(y, {}).get("最後に載っていた日", "") for y in sorted(yjs))])
    ws = wb.create_sheet("一覧から消えた品目（参考）")
    ws.append(["YJコード", "薬品名", "最後に載っていた日", "説明"])
    for yj in gone:
        ws.append([yj, prev.get(yj, ""), track.get(yj, {}).get("最後に載っていた日", ""), "在庫ゼロの可能性。状態は変えない"])
    wb.save(out)
    print(f"今回 {len(now)}品目／前回（{prev_path.name}）{len(prev)}品目")
    print(f"新規候補 {len(new)}／採用外にする案 {len(to_out)}行／採用中に戻す案 {len(to_back)}行／一覧から消えた {len(gone)}品目（状態は変えない）")
    if unknown:
        print(f"（参考）対象の採用品とYJコードを結びつけられなかった行：{len(unknown)}行。自動の案から外しています。")
    print(f"変更案：{out.relative_to(ROOT)}")
    if not a.apply:
        print("※ マスタ・最終掲載日・在庫一覧の保存はまだしていません。OKなら --apply を付けて実行します。")
        return
    if to_out or to_back:
        b = sm.backup("_在庫比較前")
        keys = {sm.row_key(r): "採用外" for r, _ in to_out}
        keys.update({sm.row_key(r): "採用中" for r, _ in to_back})
        for r in rows:
            if sm.row_key(r) in keys:
                r["状態"] = keys[sm.row_key(r)]
        sm.save(rows)
        print(f"マスタの状態を変更しました。バックアップ：{b.relative_to(ROOT)}")
    save_track(t2)
    dst = save_stock_copy(a.stock, a.date)
    print(f"最終掲載日.csv を更新し、在庫一覧を {dst.relative_to(ROOT)} に保存しました。")


if __name__ == "__main__":
    main()
