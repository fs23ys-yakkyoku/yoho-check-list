"""PMDAのHTMLから抜き出した6・7・14項を、メディナビ取得の添付文書XML（同じ版）と照らし合わせる。
  python3 scripts/check_with_xml.py <pmda_xmlフォルダ>
XMLは 特殊条件/input/pmda_xml/（ブランチ claude/great-curie-u4olr0）にある。
"""
import difflib, glob, json, re, sys, unicodedata
from pathlib import Path
from lxml import etree
ROOT = Path(__file__).resolve().parent.parent
NS = {"p": "http://info.pmda.go.jp/namespace/prescription_drugs/package_insert/1.0"}
TAG = {"6": "InfoDoseAdmin", "7": "InfoPrecautionsDosage", "14": "PrecautionsForApplication"}


def norm(s):
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"\[[\d.()]+\]|\d+\.\d+(\.\d+)*", "", s)
    return re.sub(r"[\s,，、。・:()（）\[\]「」〈〉<>]", "", s)


xmls = {re.search(r"(\d+_[0-9A-Z]{12}_\d+_\d+)\.xml$", f).group(1): f
        for f in glob.glob(sys.argv[1] + "/**/*.xml", recursive=True)}
rows, n = [], 0
for p in ["work/extracted.jsonl", "work_gaiyo/extracted.jsonl"]:
    seen = set()
    for l in (ROOT / p).read_text(encoding="utf-8").splitlines():
        r = json.loads(l)
        d = r.get("doc_id")
        if not d or d in seen:
            continue
        seen.add(d)
        if d not in xmls:
            rows.append((p, r["name"], d, "", "XMLなし（同じ版のXMLがない）"))
            continue
        n += 1
        t = etree.parse(xmls[d])
        for k, tag in TAG.items():
            e = t.find(".//p:" + tag, NS)
            xt = norm("".join(e.itertext())) if e is not None else ""
            ht = norm(" ".join(v for kk, v in r["sections"].items() if kk.split(".")[0] == k))
            if not xt and not ht:
                continue
            ratio = difflib.SequenceMatcher(None, xt, ht, autojunk=False).ratio() if xt and ht else 0
            if ratio < 0.95:
                rows.append((p, r["name"], d, k, f"一致度{ratio:.2f}"))
out = ROOT / "work" / "XML照合結果.tsv"
out.write_text("対象\t薬品名\t添付文書ID\t項目\t結果\n" + "\n".join("\t".join(x) for x in rows), encoding="utf-8")
print(f"照合 {n} 文書、差・XMLなし {len(rows)} 件 → {out}")
