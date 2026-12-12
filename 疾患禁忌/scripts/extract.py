"""添付文書XMLから、8つの疾患の「禁忌」「特定の背景を有する患者に関する注意」の項目と、
禁忌の全文を抜き出す。根拠は 特殊条件/input/pmda_xml/ のXMLだけ（読むだけで書き換えない）。

使い方（疾患禁忌/ フォルダで実行）:
  python3 scripts/extract.py

出力:
  work/候補.csv      … 8疾患に当たりそうな項目（1項目1行）。照合で 判定 を付ける。
  work/品目.json     … 品目ごとの販売名・一般名・薬効分類・剤形・効能効果・禁忌全文
"""
import csv
import json
import pathlib
import re
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
XML_DIR = ROOT.parent / "特殊条件" / "input" / "pmda_xml"
WORK = ROOT / "work"
NS = "{http://info.pmda.go.jp/namespace/prescription_drugs/package_insert/1.0}"

DISEASES = [
    ("緑内障", r"緑内障|眼圧|隅角"),
    ("前立腺肥大", r"前立腺|排尿障害|排尿困難|尿閉|尿路.{0,6}閉塞|尿貯留|膀胱頸部"),
    ("喘息・COPD", r"喘息|慢性閉塞性肺疾患|COPD|ＣＯＰＤ|気管支痙攣|気管支攣縮|肺気腫|慢性気管支炎"),
    ("パーキンソン病", r"パーキンソン"),
    ("QT延長", r"QT|ＱＴ|低カリウム|torsade|トルサード"),
    ("心不全", r"心不全|心機能"),
    ("てんかん", r"てんかん|(?<!気管支)(?<!冠動脈)(?<!冠)痙攣(?!性便秘)|けいれん"),
    ("消化性潰瘍", r"消化性潰瘍|胃潰瘍|十二指腸潰瘍|消化管潰瘍|胃・十二指腸潰瘍"),
]
REASON = re.compile(r"［[^］]*］|〔[^〕]*〕|\[[^\]]*\]")


def tag(e):
    return e.tag.replace(NS, "")


def text(e):
    return "".join(e.itertext()).replace("\n", " ").strip() if e is not None else ""


def leaf_items(sec):
    """入れ子の一番内側の Item を返す（見出しだけの Item は除く）。"""
    parent = {c: p for p in sec.iter() for c in p}
    out = []
    for it in sec.iter(NS + "Item"):
        if any(True for _ in it.iter(NS + "Item") if _ is not it):
            continue
        # 理由［…］だけの入れ子の項目は、親の項目（条件の文）ごと使う
        if not REASON.sub("", text(it)).strip(" ,、"):
            p = parent.get(it)
            while p is not None and tag(p) != "Item":
                p = parent.get(p)
            if p is not None:
                it = p
        if it not in out:
            out.append(it)
    return out


def route(name):
    rules = [("点眼", r"点眼|眼軟膏|眼・耳"), ("吸入", r"吸入|エリプタ|レスピマット|タービュヘイラー|エアゾール|インヘラー|ディスカス|スイングヘラー"),
             ("貼付", r"テープ|パッチ|パップ|プラスター|ＴＴＳ|シップ"), ("点鼻", r"点鼻"), ("舌下", r"舌下"), ("外用", r"軟膏|クリーム|ゲル|ローション|外用|スプレー|液\d|フォーム|シャンプー|爪"),
             ("坐剤", r"坐剤|注腸"), ("注射", r"注|ペン|キット")]
    for k, p in rules:
        if re.search(p, name):
            return k
    return "内服"


def main():
    WORK.mkdir(exist_ok=True)
    rows, items = [], {}
    for d in sorted(XML_DIR.iterdir()):
        xmls = sorted(d.glob("*.xml"))
        if not xmls:
            continue
        f = xmls[0]
        rel = f.relative_to(XML_DIR).as_posix()
        r = ET.parse(f).getroot()
        names = [text(b) for b in r.iter(NS + "ApprovalBrandName")]
        yjs = sorted({y.text for y in r.iter(NS + "YJCode") if y.text})
        ci_all = []
        ci = r.find(".//" + NS + "ContraIndications")
        if ci is not None:
            for it in leaf_items(ci):
                full = text(it)
                ci_all.append(full)
                cond = REASON.sub("", full)
                for dz, p in DISEASES:
                    if re.search(p, cond):
                        lv = "注" if re.search(r"投与中|併用", cond) else "禁"
                        rows.append([d.name, rel, "2.禁忌", lv, dz, cond, full])
        sp = r.find(".//" + NS + "UseInSpecificPopulations")
        if sp is not None:
            for it in leaf_items(sp):
                h = it.find(NS + "Header")
                head = text(h) if h is not None else REASON.sub("", text(it))[:80]
                full = text(it)
                for dz, p in DISEASES:
                    if re.search(p, head):
                        lv = "禁" if "投与しないこと" in full else "慎"
                        rows.append([d.name, rel, "9.特定の背景", lv, dz, head, full])
        items[d.name] = {
            "販売名": names or [d.name], "YJ": yjs, "根拠XML": rel,
            "一般名": text(r.find(NS + "GenericName")),
            "薬効分類": text(r.find(NS + "TherapeuticClassification")),
            "剤形": route(d.name),
            "効能効果": text(r.find(".//" + NS + "IndicationsOrEfficacy"))[:600],
            "禁忌": ci_all,
        }
    with open(WORK / "候補.csv", "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.writer(fp)
        w.writerow(["品目", "根拠XML", "項", "仮判定", "疾患", "条件", "原文"])
        w.writerows(rows)
    (WORK / "品目.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"品目 {len(items)} / 候補 {len(rows)}")


if __name__ == "__main__":
    main()
