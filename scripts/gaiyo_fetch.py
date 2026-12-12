"""外用剤（吸入薬を除く）の電子添文をPMDAから取得し、6・7・8・14を抜き出す。
  python3 scripts/gaiyo_fetch.py --list / --all
取得HTMLは内服版と同じ cache/ に保存（取得済みは再取得しない）。出力は work_gaiyo/。
"""
import argparse, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_pmda as F
import openpyxl

OUT = F.ROOT / "work_gaiyo"
INHALER = re.compile(r"吸入|インヘラー|エリプタ|ヘラー|ヘイラー|レスピマット|エアロスフィア|ディスカス")


def group(name, yj):
    n = F.z2h(name)
    if re.search(r"点眼|眼軟膏|眼瞼|眼・耳|眼耳", n):
        return "眼科用（点眼・眼軟膏）"
    if re.search(r"点鼻|耳科|点耳", n):
        return "点鼻・点耳"
    if yj[7] == "S" or re.search(r"テープ|パッチ|パップ|プラスター|シップ|TTS|膏M", n):
        return "貼付剤"
    if yj[7] in "JHK" or re.search(r"坐剤|腟|膣|浣腸|注腸|グリセリン", n):
        return "坐剤・腟剤・浣腸"
    if re.search(r"トローチ|うがい|ガーグル|口腔|サリベート", n):
        return "口腔・咽頭用"
    return "塗布剤（軟膏・クリーム・ローション等）"


def load_targets():
    ws = openpyxl.load_workbook(F.INPUT, read_only=True, data_only=True)["Sheet1"]
    rows = list(ws.iter_rows(values_only=True))
    h = rows[0]
    iname, iyj = h.index("薬品名"), h.index("YJコード")
    items, excl = [], []
    for r in rows[1:]:
        name, yj = (r[iname] or "").strip(), str(r[iyj] or "").strip()
        if not F.YJ_RE.match(yj) or F.route(yj) != "外用":
            continue
        if yj[7] == "G" or INHALER.search(F.z2h(name)):
            excl.append((name, yj, "吸入薬"))
            continue
        items.append({"name": name, "yj": yj, "group": group(name, yj)})
    return items, excl


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    items, excl = load_targets()
    OUT.mkdir(exist_ok=True)
    (OUT / "targets.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "excluded_pre.json").write_text(json.dumps(excl, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    print(f"対象 {len(items)} 品目 / 吸入薬除外 {len(excl)}", Counter(i["group"] for i in items), file=sys.stderr)
    if a.list:
        return
    store = OUT / "extracted.jsonl"
    done = set()
    if store.exists():
        done = {json.loads(l)["yj"] for l in store.read_text(encoding="utf-8").splitlines() if "error" not in json.loads(l)}
    with store.open("a", encoding="utf-8") as f:
        for n, it in enumerate(items, 1):
            if it["yj"] in done:
                continue
            rec = F.process(it)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{n}/{len(items)}] {it['name']} {rec.get('error', rec.get('doc_id'))}", file=sys.stderr)


if __name__ == "__main__":
    main()
