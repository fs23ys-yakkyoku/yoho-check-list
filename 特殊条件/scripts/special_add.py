"""新しく入った薬の行を、特殊条件の注意一覧（マスタ）に足す。1品目ずつでも使える。

手順（詳しくは rules/在庫更新手順.md）：
 1. 添付文書XMLを input/pmda_xml/ に置く（メディナビで取得。PMDAに大量アクセスしない）。
 2. python3 scripts/special_add.py prepare <YJコード> [...]
      → XMLをYJコードで探し、抜き出しテキストを work/xml_text/<YJ>.txt に作る。
        見つからなければ「XML取得待ち」と表示する。
 3. 下書きを作る（作成担当）：rules/特殊条件手順.md に従い、work/special/追加/<YJ>.json に
    項目の配列を書く（条件がなければ []）。根拠は添付文書XMLだけ。
 4. 作成とは別の担当が、rules/特殊条件照合手順.md に従って照合する。
 5. python3 scripts/special_add.py add work/special/追加/<YJ>.json [...]        （変更の一覧を表示するだけ）
    python3 scripts/special_add.py add work/special/追加/<YJ>.json [...] --apply （バックアップしてから追加）
    → 状態は必ず「確認待ち」。根拠XMLファイルが空・存在しない行は追加しない。
      原文がXMLに見つからない行は警告する（表をテキスト化したものは目で確認）。
      条件が [] の品目は work/在庫/最終掲載日.csv の「特殊条件」を「該当なし」にする。
"""
import argparse
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import special_master as sm  # noqa: E402

XML_DIR = ROOT / "input" / "pmda_xml"
NS = "{http://info.pmda.go.jp/namespace/prescription_drugs/package_insert/1.0}"
REQUIRED = ["成分名", "対象の採用品", "種類", "条件", "注意の要約", "原文", "欄", "根拠XMLファイル"]
KINDS = ["切り替え", "併用で用法変更", "併用薬の減量", "服用間隔", "漸増・漸減", "腎機能・肝機能", "検査値・症状で休薬等", "その他"]


def find_xml(yj):
    """YJコードが入っているXMLを探す。複数あれば改訂年月が新しいものを先に返す。"""
    hits = []
    for f in XML_DIR.rglob("*.xml"):
        if yj not in f.name and yj not in f.read_text(encoding="utf-8", errors="ignore"):
            continue
        try:
            root = ET.parse(f).getroot()
        except ET.ParseError:
            continue
        if any(y.text == yj for y in root.iter(NS + "YJCode")):
            ym = root.find(f".//{NS}PreparationOrRevision/{NS}YearMonth")
            hits.append((ym.text if ym is not None else "", f))
    hits.sort(key=lambda x: x[0], reverse=True)
    seen, out = set(), []
    for _, f in hits:
        if f.name not in seen:
            seen.add(f.name)
            out.append(f)
    return out


def norm(s):
    s = re.sub(r"【[^】]*】|（中略）|（後略）", "", str(s))
    return re.sub(r"[\s　,，、・]", "", s)


def prepare(yjs):
    import extract_xml_text as ex
    out = ROOT / "work" / "xml_text"
    for yj in yjs:
        xs = find_xml(yj)
        if not xs:
            print(f"{yj}: XML取得待ち（input/pmda_xml/ に見つかりません）")
            continue
        (out / f"{yj}.txt").write_text(ex.render(xs[0], yj), encoding="utf-8")
        note = f"（候補{len(xs)}件。改訂年月が最新のものを使用）" if len(xs) > 1 else ""
        print(f"{yj}: {xs[0].relative_to(XML_DIR).as_posix()} → work/xml_text/{yj}.txt {note}")


def add(files, apply):
    head, rows = sm.load()
    keys = {sm.row_key(r) for r in rows}
    new, none_yj, errs, added_yj = [], [], [], set()
    for f in files:
        p = pathlib.Path(f)
        items = json.load(open(p, encoding="utf-8"))
        yj = p.stem
        if not items:
            none_yj.append(yj)
            continue
        for i, x in enumerate(items):
            miss = [k for k in REQUIRED if not str(x.get(k, "")).strip()]
            xmlp = XML_DIR / str(x.get("根拠XMLファイル", ""))
            if miss:
                errs.append(f"{p.name}[{i}]：空の欄 {miss}")
                continue
            if not xmlp.is_file():
                errs.append(f"{p.name}[{i}]：根拠XMLファイルが見つかりません {x['根拠XMLファイル']}")
                continue
            if x["種類"] not in KINDS:
                errs.append(f"{p.name}[{i}]：種類が決まった値ではありません「{x['種類']}」")
                continue
            r = {c: x.get(c, "") for c in sm.COLS}
            r["添付文書の原文"] = x["原文"]
            r["書かれている欄"] = x["欄"]
            r["状態"] = "確認待ち"
            text = norm("".join(ET.parse(xmlp).getroot().itertext()))
            parts = [norm(re.sub(r"^[（(][^）)]*[）)]|^\d+[）)]", "", q)) for q in re.split(r"。|\d+[）)]", str(x["原文"]))]
            missing = [q for q in parts if len(q) >= 8 and q not in text]
            warn = "" if not missing else "（原文の一部がXMLにそのまま見つかりません。表などは目で確認）"
            if sm.row_key(r) in keys:
                errs.append(f"{p.name}[{i}]：同じ行がすでにあります（追加しない）")
                continue
            new.append((r, warn))
            added_yj.add(yj)
    print(f"追加する行：{len(new)}（状態はすべて「確認待ち」）")
    for r, w in new:
        print(f"  ＋ {r['対象の採用品']}｜{r['種類']}｜{r['条件']}｜{r['注意の要約'][:40]}…{w}")
    if none_yj:
        print(f"条件なし（該当なしとして記録）：{', '.join(none_yj)}")
    for e in errs:
        print("  × " + e)
    if not apply:
        print("※ 変更の一覧だけを表示しました。OKなら --apply を付けて実行します。")
        return
    if new:
        b = sm.backup("_行追加前")
        sm.save(rows + [r for r, _ in new])
        print(f"マスタに追加しました。バックアップ：{b.relative_to(ROOT)}")
        import stock_compare as st
        st.mark_none(sorted(added_yj), "追加済み")
    if none_yj:
        import stock_compare as st
        st.mark_none(none_yj)
        print("最終掲載日.csv に「該当なし」を記録しました。")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("prepare")
    p1.add_argument("yj", nargs="+")
    p2 = sub.add_parser("add")
    p2.add_argument("files", nargs="+")
    p2.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    if a.cmd == "prepare":
        prepare(a.yj)
    else:
        add(a.files, a.apply)


if __name__ == "__main__":
    main()
