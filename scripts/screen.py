"""抽出結果(work/extracted.jsonl)から、用法の指定に関係する文だけを拾い出す。

出力: work/screen.jsonl  … 1添付文書ごとに {doc_id, names, yjs, hits:{項目: [文...]}}
      hits が空の品目は「該当する記載なし」として自動で「載せない」にする。
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
W = ROOT / "work"

KW = re.compile(
    r"食直前|食前|食間|空腹|起床|就寝|寝る前|眠前|朝|昼|夕|食後|食直後|食事|絶食|飲食|摂食|高脂肪食|"
    r"舌下|コップ|水\s*\d|\d+\s*mL.*水|十分量の水|多めの水|水とともに|横にな|臥位|上体を起こ|座って|"
    r"同時に服用|同時服用|同時に投与|時間以上(あけ|空け|間隔)|間隔を(あけ|空け)|牛乳|うがい|口に含|"
    r"服用時刻|時刻|毎日同じ時間|一定の時間"
)
# 判定に関係しない定型文
NOISE = re.compile(
    r"PTP|ブリスター|シートから取り出|水なしで服用|唾液のみで服用|唾液で崩壊|舌の上にのせ|"
    r"噛まずに|かまずに|噛み砕|かみ砕|砕いたり|粉砕|分割|割ったり|自動分包|吸湿"
)
SENT = re.compile(r"(?<=[。])\s*")


def sentences(text):
    return [s.strip() for s in SENT.split(text) if s.strip()]


def hits_for(secs):
    out = {}
    for k, v in secs.items():
        top = k.split(".")[0].split("(")[0]
        if k.startswith("16.2"):
            # 食事の影響の小項目だけ
            parts = [x for x in re.split(r"(?=\[16\.2\.\d+\])", v) if re.search(r"食事|食後|空腹|絶食", x)]
            if parts:
                out[k] = [x[:700] for x in parts]
            continue
        if top not in ("6", "7", "8", "14"):
            continue
        # 理由が隣の文にあることが多いので、該当する小項目([7.1]など)を丸ごと出す
        items = [x.strip() for x in re.split(r"(?=\[\d+\.\d+(?:\.\d+)?\])", v) if x.strip()]
        ss = []
        for it in items:
            hit = [s for s in sentences(it) if KW.search(s) and not (NOISE.search(s) and not re.search(r"食|空腹|就寝|起床|舌下保持|横にな", s))]
            if hit:
                ss.append(it if top in ("7", "14") else " ".join(hit))
        if ss:
            out[k] = ss
    return out


def main():
    recs = [json.loads(l) for l in (W / "extracted.jsonl").read_text(encoding="utf-8").splitlines()]
    latest = {}
    for r in recs:
        latest[r["yj"]] = r  # 後勝ち(再取得分を優先)
    groups = {}
    errors = []
    for r in latest.values():
        if "error" in r:
            errors.append(r)
            continue
        g = groups.setdefault(r["doc_id"], {"doc_id": r["doc_id"], "names": [], "yjs": [], "revision": r.get("revision", ""),
                                             "match": [], "sections_keys": sorted(r["sections"].keys())})
        g["names"].append(r["name"])
        g["yjs"].append(r["yj"])
        g["match"].append(r.get("match", ""))
        g["hits"] = hits_for(r["sections"])
        g["has6"] = any(k.split(".")[0] == "6" for k in r["sections"])
    with (W / "screen.jsonl").open("w", encoding="utf-8") as f:
        for g in sorted(groups.values(), key=lambda x: x["names"][0]):
            f.write(json.dumps(g, ensure_ascii=False) + "\n")
    (W / "fetch_errors.json").write_text(json.dumps(errors, ensure_ascii=False, indent=1), encoding="utf-8")
    n_hit = sum(1 for g in groups.values() if g["hits"])
    print(f"添付文書 {len(groups)} 件 (品目 {sum(len(g['yjs']) for g in groups.values())})、"
          f"キーワード該当 {n_hit} 件、取得エラー {len(errors)} 品目")


if __name__ == "__main__":
    main()
