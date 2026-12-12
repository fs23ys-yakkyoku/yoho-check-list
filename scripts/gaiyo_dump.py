"""外用版：未判定の添付文書を判定用に短く表示する。 usage: gaiyo_dump.py [件数]"""
import json, re, sys
from pathlib import Path
W = Path(__file__).resolve().parent.parent / "work_gaiyo"
done = set()
p = W / "decisions.tsv"
if p.exists():
    done = {l.split("\t")[0] for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")}
BOIL = re.compile(r"PTP|眼科用にのみ|点眼のみに使用|容器の先端|汚染を防止|眼以外|内服しないこと|誤って内服|小児の手の届かない|直射日光|保管")
KW8 = re.compile(r"部位|貼付|貼り|塗布|点眼|使用|入浴|密封|加温|日光|コンタクト|振|間隔|枚|g|うがい|挿入|就寝|朝")
n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
seen, c = set(), 0
groups = {json.loads(l)["yj"]: json.loads(l)["group"] for l in [json.dumps(x) for x in json.load(open(W / "targets.json"))]}
for l in (W / "extracted.jsonl").read_text(encoding="utf-8").splitlines():
    r = json.loads(l)
    if "error" in r or r["doc_id"] in done or r["doc_id"] in seen:
        continue
    seen.add(r["doc_id"])
    c += 1
    if c > n:
        continue
    names = [json.loads(x)["name"] for x in (W / "extracted.jsonl").read_text(encoding="utf-8").splitlines() if json.loads(x).get("doc_id") == r["doc_id"]]
    print(f"## {r['doc_id']} | {groups.get(r['yj'])} | {' / '.join(names)}")
    for k, v in r["sections"].items():
        top = k.split(".")[0]
        if top == "6":
            print(f"  6: {v[:450]}")
        elif top == "7":
            print(f"  7: {v[:450]}")
        elif top == "14":
            parts = [x for x in re.split(r"(?<=。)\s*", v) if x.strip() and not BOIL.search(x)]
            t = " ".join(parts)
            if t:
                print(f"  14: {t[:650]}")
        elif top == "8":
            items = [x for x in re.split(r"(?=\[8\.\d+\])", v) if KW8.search(x)]
            for x in items:
                print(f"  8: {x[:250]}")
print(f"(未判定 残り {c} 件)", file=sys.stderr)
