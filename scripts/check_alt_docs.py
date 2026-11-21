"""同じYJに添付文書が複数ある品目について、全候補を取得し、用法関係の項目に差がないか確かめる。"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import fetch_pmda as F
W = F.OUT
out = []
seen = set()
for l in (W / "extracted.jsonl").read_text(encoding="utf-8").splitlines():
    r = json.loads(l)
    ids = r.get("doc_ids", [])
    if len(ids) < 2 or r["yj"] in seen:
        continue
    seen.add(r["yj"])
    base = None
    res = {"name": r["name"], "yj": r["yj"], "used": r["doc_id"], "docs": {}}
    for d in ids:
        html = F.cached(f"doc/{d}.html", F.BASE + d)
        secs = F.extract_sections(html)
        key = {k: v for k, v in secs.items() if k.split(".")[0] in ("6", "7", "14") or k.startswith("16.2")}
        # 販売名がその文書に載っているか
        res["docs"][d] = {"has_yj": r["yj"] in html, "same_as_used": None, "secs": key}
    used = res["docs"][r["doc_id"]]["secs"]
    for d, v in res["docs"].items():
        v["same_as_used"] = v["secs"] == used
        del v["secs"]
    out.append(res)
    diff = [d for d, v in res["docs"].items() if not v["same_as_used"]]
    print(r["name"], "差あり:" + ",".join(diff) if diff else "同じ", file=sys.stderr)
(W / "alt_docs.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
