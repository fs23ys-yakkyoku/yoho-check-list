"""添付文書XMLから、薬歴作成に使う項目だけを読みやすいテキストにして書き出す。

作成エージェントも照合エージェントも、このテキスト（とXML原本）だけを根拠にする。

使い方:
  python3 scripts/extract_xml_text.py <YJコード> [<YJコード> ...] --out <出力フォルダ>
  python3 scripts/extract_xml_text.py --list pilot/pilot_items.csv --out pilot/xml_text

出力: <出力フォルダ>/<YJコード>.txt
"""
import argparse
import csv
import pathlib
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
XML_DIR = ROOT / "input" / "pmda_xml"
TARGETS = ROOT / "work" / "対象一覧.csv"
NS = "{http://info.pmda.go.jp/namespace/prescription_drugs/package_insert/1.0}"

# (見出し, タグ名) の順で出力する
SECTIONS = [
    ("警告", "Warnings"),
    ("禁忌", "ContraIndications"),
    ("効能又は効果", "IndicationsOrEfficacy"),
    ("効能又は効果に関連する注意", "EfficacyRelatedPrecautions"),
    ("用法及び用量", "InfoDoseAdmin"),
    ("用法及び用量に関連する注意", "InfoPrecautionsDosage"),
    ("重要な基本的注意", "ImportantPrecautions"),
    ("特定の背景を有する患者に関する注意（妊婦・授乳婦・小児・高齢者など）", "UseInSpecificPopulations"),
    ("相互作用", "Interactions"),
    ("副作用", "AdverseEvents"),
    ("適用上の注意", "PrecautionsForApplication"),
    ("薬効薬理", "EfficacyPharmacology"),
    ("取扱い上の注意", "PrecautionsForHandling"),
    ("保険給付上の注意", "AttentionOfInsurance"),
]


def tag(e):
    return e.tag.replace(NS, "")


def lines_of(e, depth=0):
    """要素の中の文章を、見出し・項目ごとに1行ずつ返す。"""
    out = []
    t = tag(e)
    if t == "Lang":
        txt = "".join(e.itertext()).strip()
        if txt:
            out.append(txt)
        return out
    if t in ("WidthDefinition", "Col"):
        return out
    for c in e:
        ct = tag(c)
        sub = lines_of(c, depth + 1)
        if not sub:
            continue
        if ct == "Header":
            out.append("【" + " ".join(sub) + "】")
        elif ct == "Item":
            out.append("・" + sub[0])
            out.extend("  " + s for s in sub[1:])
        else:
            out.extend(sub)
    return out


def other_adverse(e):
    """その他の副作用の表を、頻度区分ごとに「頻度：器官別：項目」で返す。"""
    out = []
    blocks = list(e.iter(NS + "OtherAdverseEvent")) or [e]
    for blk in blocks:
        ins = blk.find(NS + "Instructions")
        if ins is not None:
            out.append("《" + " ".join(lines_of(ins)).lstrip("・") + "》")
        out.extend(_other_table(blk))
    return out


def _other_table(e):
    out = []
    for oa in e.iter(NS + "OtherAdverse"):
        cats = {c.get("id"): " ".join(lines_of(c)) for c in oa.iter(NS + "Category")}
        freqs = [(f.get("id"), " ".join(lines_of(f))) for f in oa.iter(NS + "Frequency")]
        rows = list(oa.iter(NS + "AdverseReactionDescription"))
        for fid, fname in freqs:
            for r in rows:
                if r.get("frequencyRef") == fid:
                    out.append(f"［{fname}］{cats.get(r.get('categoryRef'), '')}：{' '.join(lines_of(r))}")
        # 頻度区分のない行
        for r in rows:
            if not r.get("frequencyRef"):
                out.append(f"［頻度区分なし］{cats.get(r.get('categoryRef'), '')}：{' '.join(lines_of(r))}")
    return out


def render(xml_path, yj):
    root = ET.parse(xml_path).getroot()
    o = [f"# 根拠XML: {xml_path.relative_to(XML_DIR).as_posix()}"]
    rev = root.find(f".//{NS}PreparationOrRevision/{NS}YearMonth")
    o.append(f"# 改訂年月: {rev.text if rev is not None else ''}")
    tc = root.find(NS + "TherapeuticClassification")
    gn = root.find(NS + "GenericName")
    o.append(f"\n== 薬効分類名 ==\n" + " ".join(lines_of(tc)) if tc is not None else "\n== 薬効分類名 ==\n（記載なし）")
    o.append(f"\n== 一般名 ==\n" + " ".join(lines_of(gn)) if gn is not None else "\n== 一般名 ==\n（記載なし）")
    o.append("\n== 販売名（このXMLに含まれる品目） ==")
    for d in root.iter(NS + "DetailBrandName"):
        y = d.find(f".//{NS}YJCode")
        b = d.find(f".//{NS}ApprovalBrandName/{NS}Lang")
        st = d.find(NS + "Storage")
        mark = " ←対象" if y is not None and y.text == yj else ""
        o.append(f"・{b.text if b is not None else ''}（YJ {y.text if y is not None else ''}）"
                 f" 貯法等：{' '.join(lines_of(st)) if st is not None else ''}{mark}")
    comp = root.find(NS + "CompositionAndProperty")
    if comp is not None:
        o.append("\n== 組成 ==")
        for c in comp.iter(NS + "CompositionForBrand"):
            o.append(" ".join(lines_of(c))[:400])
    for title, t in SECTIONS:
        e = root.find(NS + t)
        if e is None:
            continue
        o.append(f"\n== {title} ==")
        if t == "AdverseEvents":
            for sec, name in (("CommonPrecautionsForAdverse", None), ("SeriousAdverseEvents", "重大な副作用"),
                              ("OtherAdverseEvents", "その他の副作用")):
                s = e.find(NS + sec)
                if s is None:
                    continue
                if name:
                    o.append(f"-- {name} --")
                o.extend(other_adverse(s) if sec == "OtherAdverseEvents" else lines_of(s))
            continue
        if t == "EfficacyPharmacology":
            o.extend(lines_of(e)[:40])
            continue
        o.extend(lines_of(e))
    return "\n".join(o) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("yj", nargs="*")
    ap.add_argument("--list")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    yjs = list(a.yj)
    if a.list:
        yjs += [r["YJコード"] for r in csv.DictReader(open(a.list, encoding="utf-8-sig"))]
    tgt = {r["YJコード"]: r for r in csv.DictReader(open(TARGETS, encoding="utf-8-sig"))}
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for yj in yjs:
        f = tgt[yj]["XMLファイル"]
        if not f:
            print(f"{yj}: XMLなし")
            continue
        (out / f"{yj}.txt").write_text(render(XML_DIR / f, yj), encoding="utf-8")
        print(f"{yj}: {tgt[yj]['薬品名']} -> {out / (yj + '.txt')}")


if __name__ == "__main__":
    main()
