"""未判定でキーワード該当がある添付文書を、判定用に短く表示する。 usage: review_dump.py [件数]"""
import json, sys, re
from pathlib import Path
W = Path(__file__).resolve().parent.parent / "work"
done = set()
p = W / "decisions.tsv"
if p.exists():
    for l in p.read_text(encoding="utf-8").splitlines():
        if l.strip() and not l.startswith("#"):
            done.add(l.split("\t")[0].strip())
n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
c = 0
for l in (W / "screen.jsonl").read_text(encoding="utf-8").splitlines():
    g = json.loads(l)
    if not g["hits"] or g["doc_id"] in done:
        continue
    c += 1
    if c > n:
        continue
    print(f"## {g['doc_id']} | {' / '.join(g['names'])}")
    for k, v in g["hits"].items():
        for s in dict.fromkeys(v):
            s = re.sub(r"\s+", " ", s)
            print(f"  {k}: {s[:420]}")
print(f"(未判定 残り {c} 件)", file=sys.stderr)
