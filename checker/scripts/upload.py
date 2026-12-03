"""特殊条件の注意一覧（Excel）と採用品一覧を Cloud Firestore に丸ごと入れ替えるスクリプト。

原本：特殊条件/output/特殊条件の注意一覧.xlsx（checker/CLAUDE.md 第11章）
採用品一覧：特殊条件/work/在庫/最終掲載日.csv ＋ 添付文書XMLの成分名（scripts/products.py）
- Excel や採用品一覧の形がおかしい（必須の列がない・状態が4つ以外など）ときは、アップロードせずに止める。
- 販売中止の行は入れない（確認待ち・採用中・採用外を入れる）。
- 採用品一覧は「品名・処理状況・成分名」だけを入れる（在庫数・使用量・薬価などは入れない）。
- 新しいデータを全部書いてから、最後に meta の版番号を切り替える（途中で失敗してもページに中途半端なデータが出ない）。
- 鍵ファイル（サービスアカウントの JSON）はリポジトリの外に置き、--key で場所を指定する。

使い方（Windows、checker フォルダで）：
  py scripts\\upload.py --check                         # 形の確認と行数の表示だけ（アップロードしない）
  py scripts\\upload.py --key C:\\firebase-keys\\checker-key.json   # アップロード
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import sys

import openpyxl

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import products as P  # noqa: E402  採用品一覧（同じフォルダの products.py）

CHECKER = HERE.parent
REPO = CHECKER.parent
SPECIAL = REPO / "特殊条件"
DEFAULT_XLSX = SPECIAL / "output" / "特殊条件の注意一覧.xlsx"
SHEET = "特殊条件の注意"

REQUIRED = ["成分名", "薬効分類", "対象の採用品", "種類", "小分類", "手術・検査関連", "効果判定", "条件",
            "注意の要約", "添付文書の原文", "書かれている欄", "薬歴に反映済み", "根拠XMLファイル", "状態"]
STATES = ["確認待ち", "採用中", "採用外", "販売中止"]
UPLOAD_STATES = ["確認待ち", "採用中", "採用外"]
KINDS = ["その他", "漸増・漸減", "腎機能・肝機能", "併用薬の減量", "切り替え", "検査値・症状で休薬等", "併用で用法変更", "服用間隔"]

COLLECTION = "checker"          # Firestore のコレクション名（firestore.rules と同じ）
CHUNK_BYTES = 450_000           # 1文書あたりの目安（上限は 1MiB）
JST = datetime.timezone(datetime.timedelta(hours=9))


class FormatError(Exception):
    pass


def cell(v):
    if v is None:
        return ""
    return str(v).strip()


def parse_ep(text):
    """「薬歴に反映済み」を、区分とEP（患者さんへの説明文）に分ける。
    例：「区分：〇〇、EP：〜」「EP（4mgのみ）：〜」「EP：〜（区分：〇〇）／EP：〜」
    戻り値：[{"区分": str, "見出し": str, "EP": str}, ...]（EPのない項目は "EP" が空）"""
    items = []
    for part in [p.strip() for p in text.split("／") if p.strip()]:
        kubun = ""
        m = re.search(r"（区分：([^）]*)）", part)
        if m:
            kubun = m.group(1).strip()
            part = (part[:m.start()] + part[m.end():]).strip()
        label, ep = "", ""
        m = re.search(r"(EP(?:（[^）]*）)?)：", part)
        if m:
            label = m.group(1)
            ep = part[m.end():].strip()
            head = part[:m.start()].rstrip("、 ")
        else:
            head = part
        if head.startswith("区分："):
            kubun = head[len("区分："):].strip()
        elif head:
            # 決まった形に当てはまらない部分は、そのまま説明文として残す（捨てない）
            ep = (head + ("　" + ep if ep else "")).strip()
            label = label or "EP"
        items.append({"区分": kubun, "見出し": label, "EP": ep})
    return items


def load_rows(xlsx):
    """Excel を読み、形を確かめて、ページ用の行（販売中止を含む全行）を返す。"""
    if not xlsx.exists():
        raise FormatError(f"Excel が見つかりません：{xlsx}")
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    if SHEET not in wb.sheetnames:
        raise FormatError(f"シート「{SHEET}」がありません（あるシート：{'、'.join(wb.sheetnames)}）")
    ws = wb[SHEET]
    it = ws.iter_rows(values_only=True)
    head = [cell(h) for h in next(it)]
    missing = [c for c in REQUIRED if c not in head]
    if missing:
        raise FormatError(f"必須の列がありません：{'、'.join(missing)}")
    idx = {c: head.index(c) for c in REQUIRED}

    rows, errors = [], []
    for n, v in enumerate(it, start=2):
        if not any(x not in (None, "") for x in v):
            continue
        r = {c: cell(v[idx[c]]) if idx[c] < len(v) else "" for c in REQUIRED}
        if r["状態"] not in STATES:
            errors.append(f"{n}行目：状態「{r['状態']}」は使えません（{'／'.join(STATES)} のどれか）")
        if r["種類"] not in KINDS:
            errors.append(f"{n}行目：種類「{r['種類']}」は決まった8つにありません")
        if not r["対象の採用品"]:
            errors.append(f"{n}行目：対象の採用品が空です")
        r["_行"] = n
        rows.append(r)
    if errors:
        more = f"\n  …ほか {len(errors) - 30} 件" if len(errors) > 30 else ""
        raise FormatError("Excel の中身に問題があります：\n  " + "\n  ".join(errors[:30]) + more)
    if not rows:
        raise FormatError("データの行が1行もありません")
    return rows


def to_page_row(r):
    """ページに渡す形にする。根拠XMLファイル名はページに出さないので入れない（原本からは消さない）。"""
    return {
        "成分名": r["成分名"],
        "薬効分類": r["薬効分類"],
        "採用品": [p.strip() for p in r["対象の採用品"].split("、") if p.strip()],
        "種類": r["種類"],
        "小分類": r["小分類"],
        "手術・検査関連": r["手術・検査関連"],
        "効果判定": r["効果判定"],
        "条件": r["条件"],
        "要約": r["注意の要約"],
        "原文": r["添付文書の原文"],
        "欄": r["書かれている欄"],
        "EP": parse_ep(r["薬歴に反映済み"]) if r["薬歴に反映済み"] else [],
        "状態": r["状態"],
    }


def summarize(rows):
    counts = {s: 0 for s in STATES}
    for r in rows:
        counts[r["状態"]] += 1
    up = sum(counts[s] for s in UPLOAD_STATES)
    print("状態ごとの行数：")
    for s in STATES:
        note = "（ページに出さない）" if s not in UPLOAD_STATES else ""
        print(f"  {s}：{counts[s]:>5} 行{note}")
    print(f"  合計　：{len(rows):>5} 行")
    print(f"アップロードする行：{up} 行（確認待ち＋採用中＋採用外）")
    return counts, up


def chunk(page_rows):
    """数百行ずつの文書に分ける（1行1文書にしない：読み取り回数を抑えるため）。"""
    chunks, cur, size = [], [], 0
    for r in page_rows:
        b = len(json.dumps(r, ensure_ascii=False).encode("utf-8"))
        if cur and size + b > CHUNK_BYTES:
            chunks.append(cur)
            cur, size = [], 0
        cur.append(r)
        size += b
    if cur:
        chunks.append(cur)
    return chunks


def summarize_products(products, no_ing):
    c = {s: 0 for s in P.STATUSES}
    for p in products:
        c[p["処理"]] += 1
    print(f"採用品一覧：{len(products)} 品目（" + "・".join(f"{s} {n}" for s, n in c.items()) + "）")
    if no_ing:
        print(f"  成分名を添付文書XMLから取れなかった品目（品名だけで引ける）：{len(no_ing)} 品目")
        for n in no_ing:
            print(f"    - {n}")


def upload(key, page_rows, counts, products):
    if os.environ.get("FIRESTORE_EMULATOR_HOST") and os.environ.get("CHECKER_EMULATOR_PROJECT"):
        # 動作確認用：Firestore エミュレーターに入れる（鍵ファイルは使わない）
        import firebase_admin
        from firebase_admin import firestore
        from google.auth.credentials import AnonymousCredentials

        class _Anon(firebase_admin.credentials.Base):
            def get_credential(self):
                return AnonymousCredentials()

        firebase_admin.initialize_app(_Anon(), {"projectId": os.environ["CHECKER_EMULATOR_PROJECT"]})
        return _write(firestore.client(), page_rows, counts, products)

    key = pathlib.Path(key).expanduser().resolve()
    if key.is_relative_to(REPO):
        sys.exit("鍵ファイルがリポジトリの中にあります。リポジトリの外（例：C:\\firebase-keys\\）に移してから実行してください。")
    if not key.exists():
        sys.exit(f"鍵ファイルが見つかりません：{key}")
    try:
        import firebase_admin
        from firebase_admin import credentials, firestore
    except ImportError:
        sys.exit("firebase-admin が入っていません。先に  py -m pip install firebase-admin openpyxl  を実行してください。")

    firebase_admin.initialize_app(credentials.Certificate(str(key)))
    _write(firestore.client(), page_rows, counts, products)


def _write(db, page_rows, counts, products):
    col = db.collection(COLLECTION)
    meta_ref = col.document("meta")
    old = meta_ref.get()
    old_version = old.to_dict().get("version", 0) if old.exists else 0
    version = old_version + 1

    parts = chunk(page_rows)
    # 1) 新しい版のデータを全部書く（この時点ではページは古い版を見ている）
    for i, part in enumerate(parts):
        col.document(f"data_v{version}_{i}").set({
            "version": version, "index": i, "rows": json.dumps(part, ensure_ascii=False)})
        print(f"  書き込み {i + 1}/{len(parts)}（{len(part)} 行）")
    pparts = chunk(products)
    for i, part in enumerate(pparts):
        col.document(f"products_v{version}_{i}").set({
            "version": version, "index": i, "products": json.dumps(part, ensure_ascii=False)})
        print(f"  採用品一覧 {i + 1}/{len(pparts)}（{len(part)} 品目）")
    # 2) 最後に meta を切り替える（注意の表と採用品一覧は同じ版で切り替わる）
    now = datetime.datetime.now(JST)
    meta_ref.set({
        "version": version,
        "chunks": len(parts),
        "rowCount": len(page_rows),
        "counts": {s: counts[s] for s in UPLOAD_STATES},
        "productChunks": len(pparts),
        "productCount": len(products),
        "updatedAt": now.strftime("%Y-%m-%d %H:%M"),
    })
    print(f"meta を版 {version} に切り替えました（更新日 {now:%Y-%m-%d %H:%M}）")
    # 3) 古い版の文書を消す（ちょうど読み込み中のPCのために、1つ前の版は次回まで残す）
    removed = 0
    for doc in col.stream():
        m = re.match(r"(?:data|products)_v(\d+)_", doc.id)
        if m and int(m.group(1)) < version - 1:
            doc.reference.delete()
            removed += 1
    if removed:
        print(f"古い版の文書を {removed} 個消しました")


def main():
    ap = argparse.ArgumentParser(description="特殊条件の注意一覧を Firestore にアップロードする")
    ap.add_argument("--xlsx", default=str(DEFAULT_XLSX), help="原本のExcel（省略時は 特殊条件/output/特殊条件の注意一覧.xlsx）")
    ap.add_argument("--key", default=os.environ.get("CHECKER_FIREBASE_KEY"), help="サービスアカウントの鍵ファイル（リポジトリの外）")
    ap.add_argument("--check", action="store_true", help="形の確認と行数の表示だけ（アップロードしない）")
    ap.add_argument("--special", default=str(SPECIAL), help="採用品一覧のある 特殊条件 フォルダ（省略時はリポジトリの 特殊条件/）")
    ap.add_argument("--export", help="ページ用のJSONをこのファイルに書き出す（動作確認用。アップロードしない）")
    ap.add_argument("--export-products", help="ページ用の採用品一覧JSONをこのファイルに書き出す（動作確認用）")
    a = ap.parse_args()

    print(f"原本：{a.xlsx}")
    try:
        rows = load_rows(pathlib.Path(a.xlsx))
        products, no_ing = P.load_products(a.special)
    except (FormatError, P.ProductsError) as e:
        print(f"\n【中止】{e}\nアップロードしていません。直してからもう一度実行してください。")
        sys.exit(1)
    counts, _ = summarize(rows)
    summarize_products(products, no_ing)
    page_rows = [to_page_row(r) for r in rows if r["状態"] in UPLOAD_STATES]

    if a.export:
        pathlib.Path(a.export).write_text(json.dumps(page_rows, ensure_ascii=False), encoding="utf-8")
        print(f"書き出しました：{a.export}")
    if a.export_products:
        pathlib.Path(a.export_products).write_text(json.dumps(products, ensure_ascii=False), encoding="utf-8")
        print(f"書き出しました：{a.export_products}")
    if a.check or a.export or a.export_products:
        return
    if not a.key and not os.environ.get("CHECKER_EMULATOR_PROJECT"):
        sys.exit("--key で鍵ファイルの場所を指定してください（例：--key C:\\firebase-keys\\checker-key.json）")
    upload(a.key, page_rows, counts, products)
    print("完了。各PCでページを開き直すと新しい内容になります。")


if __name__ == "__main__":
    main()
