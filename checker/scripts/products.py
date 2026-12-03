"""採用品一覧（ページで「特殊条件なし／採用品だが未確認／採用品に該当なし」を見分けるため）。

元にするもの（どれも 特殊条件/ の中。在庫一覧の比較 stock_compare.py が更新する）：
  - work/在庫/最終掲載日.csv … 採用品の品名と「特殊条件」の処理状況（既存／該当なし／追加済み／下書き待ち）
  - work/対象一覧.csv        … 品目ごとの添付文書XMLの場所
  - input/pmda_xml/          … 成分名はここからだけ取る（記憶で補わない）
      1) 有効成分に関する理化学的知見 <PhyschemOfActIngredients>/<GeneralName> の日本語名
      2) 1)がないとき、一般的名称 <GenericName>（「〜錠」など剤形が付くことがある）
ページに渡すのは「品名・処理状況・成分名」だけ（在庫数・使用量・薬価などは渡さない）。
"""
import csv
import pathlib
import re
import xml.etree.ElementTree as ET

# 最終掲載日.csv の「特殊条件」の値
CHECKED = ["既存", "該当なし", "追加済み"]   # 添付文書と照合済み（表にない品目は「特殊条件なし」と出してよい）
PENDING = ["下書き待ち"]                     # まだ照合していない（「採用品だが未確認」と出す）
STATUSES = CHECKED + PENDING
JA = re.compile(r"[぀-ヿ一-鿿]")


class ProductsError(Exception):
    pass


def _local(tag):
    return tag.split("}")[-1]


def _ja_names(elem):
    names = []
    for lang in elem.iter():
        if _local(lang.tag) != "Lang":
            continue
        text = "".join(lang.itertext()).strip()
        # 最初の括弧（（JAN）・（L-Carbocisteine）・［JAN］など）より前を名前とする
        head = re.split(r"[（(［\[]", text, maxsplit=1)[0].strip()
        if head and JA.search(head) and head not in names:
            names.append(head)
    return names


def ingredients_from_xml(path):
    """添付文書XMLから成分名を取る。戻り値：(成分名のリスト, 取り出した欄)"""
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return [], "XMLを読めない"
    names = []
    for e in root.iter():
        if _local(e.tag) == "PhyschemOfActIngredients":
            for g in e.iter():
                if _local(g.tag) == "GeneralName":
                    names += [n for n in _ja_names(g) if n not in names]
    if names:
        return names, "理化学的知見"
    for e in root.iter():
        if _local(e.tag) == "GenericName":
            names += [n for n in _ja_names(e) if n not in names]
    return names, ("一般的名称" if names else "記載なし")


def load_products(special_dir):
    """採用品一覧を読む。形がおかしいときは ProductsError。
    戻り値：(ページ用の品目のリスト, 成分名を取れなかった品名のリスト)"""
    special_dir = pathlib.Path(special_dir)
    master_csv = special_dir / "work" / "在庫" / "最終掲載日.csv"
    target_csv = special_dir / "work" / "対象一覧.csv"
    if not master_csv.exists():
        raise ProductsError(f"採用品一覧が見つかりません：{master_csv}")
    with open(master_csv, encoding="utf-8-sig", newline="") as f:
        master = list(csv.DictReader(f))
    need = ["YJコード", "薬品名", "特殊条件"]
    if not master or any(c not in master[0] for c in need):
        raise ProductsError(f"{master_csv.name} に必要な列（{'・'.join(need)}）がありません")
    bad = [f"{r['薬品名']}（{r['特殊条件']}）" for r in master if r["特殊条件"] not in STATUSES]
    if bad:
        raise ProductsError(f"{master_csv.name} の「特殊条件」に決まった値（{'／'.join(STATUSES)}）以外があります：" + "、".join(bad[:10]))
    targets = {}
    if target_csv.exists():
        with open(target_csv, encoding="utf-8-sig", newline="") as f:
            targets = {r["YJコード"]: r.get("XMLファイル", "") for r in csv.DictReader(f)}

    products, no_ing = [], []
    for r in master:
        xml = targets.get(r["YJコード"], "")
        path = special_dir / "input" / "pmda_xml" / xml if xml else None
        ings = ingredients_from_xml(path)[0] if path and path.exists() else []
        if not ings:
            no_ing.append(r["薬品名"])
        products.append({"品名": r["薬品名"], "処理": r["特殊条件"], "成分名": ings})
    return products, no_ing
