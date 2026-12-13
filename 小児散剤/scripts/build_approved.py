"""ユーザーが記入した承認表から approved.json を作る（第8章③）。あわせて画面用の公開データを作る（第3-2節）。
使い方（リポジトリの直下で）: python 小児散剤/scripts/build_approved.py 小児散剤/review/review_sheet_記入済み_YYYYMMDD.xlsx
出力:
  小児散剤/approved/approved.json   ← 承認された entry だけ（承認日・コメント・A/Bのどちらを採ったかつき）
  docs/shouni_data.json             ← 画面に出す公開データ（第3-2節の項目だけ。コメント・unclear は入れない）
  docs/shouni_calc.js               ← app/calc.js のコピー（画面の計算に使う）
読み方:
- 承認表の1行は、review_sheet.py と同じ並び（keyed() のキーを sorted）の entry 1つ。行の YJコードと効能名が合わなければ止める。
- 「○」の行の entry だけを入れる。AとBが一致の行はAの entry、片方にしかない行はその側の entry。
- 商品の行に空欄（○／×・承認日のどちらか）が1つでもあれば、その商品は入れない。
- 境界値テスト（tests/run_tests.js）を approved.json に対して流し、失敗した商品は入れない（第8章②）。
"""
import datetime, json, os, shutil, subprocess, sys, tempfile
import csv
import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = os.path.join(ROOT, '小児散剤')
sys.path.insert(0, os.path.join(W, 'scripts'))
from diff_report import keyed  # noqa: E402

PUBLIC_ENTRY_KEYS = ['indication', 'dose_type', 'dose_stage', 'dose', 'divisions', 'max_dose', 'age_weight_conditions',
                     'contraindications_peds', 'adjust', 'peds_notes', 'source_quotes']


def load(d, yj):
    p = os.path.join(W, d, yj + '.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def day(v):
    if isinstance(v, datetime.datetime):
        return v.date().isoformat()
    if isinstance(v, datetime.date):
        return v.isoformat()
    return str(v).strip()[:10] if v else ''


def main():
    if len(sys.argv) != 2:
        sys.exit('記入済みの承認表（xlsx）を1つ指定してください。')
    ws = openpyxl.load_workbook(sys.argv[1])['承認']
    head = [c.value for c in ws[1]]
    col = {h: i for i, h in enumerate(head)}
    rows = {}
    for r in ws.iter_rows(min_row=2, values_only=True):
        if r[col['YJコード']]:
            rows.setdefault(r[col['YJコード']], []).append(r)
    targets = {t['YJコード']: t for t in csv.DictReader(open(os.path.join(W, 'targets', 'targets.csv'), encoding='utf-8-sig'))}

    products, skipped = [], []
    for yj, rs in rows.items():
        a, b = load('extract_a', yj), load('extract_b', yj)
        ea, eb = keyed((a or {}).get('entries')), keyed((b or {}).get('entries'))
        keys = sorted(set(ea) | set(eb), key=str)
        if len(keys) != len(rs):
            sys.exit(f'{yj}：承認表の行数 {len(rs)} と entry の数 {len(keys)} が合わない（承認表を作ったあとに抽出が変わった？）')
        if yj not in targets:
            skipped.append((yj, '対象薬リストにない（販売中止などで消えた）')); continue
        blank = [i for i, r in enumerate(rs) if r[col['承認（○／×）']] not in ('○', '×') or not day(r[col['承認日']])]
        if blank:
            skipped.append((yj, f'承認表に空欄の行がある（{len(blank)}行）')); continue
        entries = []
        for k, r in zip(keys, rs):
            e = ea.get(k) or eb.get(k)
            if (e.get('indication') or {}).get('name', '') != (r[col['効能']] or ''):
                sys.exit(f'{yj}：承認表の効能「{r[col["効能"]]}」と entry の効能「{e["indication"]["name"]}」が合わない')
            if r[col['承認（○／×）']] != '○':
                continue
            side = 'A=B' if k in ea and k in eb else 'A' if k in ea else 'B'
            e = json.loads(json.dumps(e))
            e['approval'] = {'date': day(r[col['承認日']]), 'comment': r[col['コメント']] or '', 'from': side}
            entries.append(e)
        if not entries:
            skipped.append((yj, '○の行がない')); continue
        base = a or b
        t = targets[yj]
        products.append({
            'yj_code': yj, 'product_name': base['product_name'], 'ingredient': base.get('ingredient'),
            'strength': base.get('strength'), 'strength_basis': base.get('strength_basis'),
            'adopted': t.get('採用薬') == '○', 'transitional': t.get('経過措置') or None,
            'source': base.get('source'), 'approved_date': max(e['approval']['date'] for e in entries),
            'status': '承認済み', 'entries': entries})

    # 境界値テスト（失敗した商品は入れない）
    tmp = tempfile.mkdtemp()
    p = os.path.join(tmp, 'approved.json')
    json.dump({'products': products}, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    r = subprocess.run(['node', os.path.join(W, 'tests', 'run_tests.js'), p], capture_output=True, text=True)
    print(r.stdout.strip())
    failed = {line.split()[1] for line in r.stdout.splitlines() if line.startswith('✗ ')}
    for yj in sorted(failed):
        skipped.append((yj, '境界値テストに失敗'))
    products = [x for x in products if x['yj_code'] not in failed]
    products.sort(key=lambda x: (not x['adopted'], x['product_name']))

    out = {'_説明': 'ユーザーが承認表で「○」にした entry だけ（第8章③）。build_approved.py で作る。手で直さない。',
           'review_sheet': os.path.relpath(sys.argv[1], ROOT), 'products': products}
    os.makedirs(os.path.join(W, 'approved'), exist_ok=True)
    json.dump(out, open(os.path.join(W, 'approved', 'approved.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # 公開データ（第3-2節の項目だけ）
    pub = {'_説明': '小児散剤の用量計算用。ユーザーが承認した薬だけ。添付文書の記載だけを根拠にする（換算式・推奨量なし）。',
           'products': [{
               'yj_code': x['yj_code'], 'product_name': x['product_name'], 'ingredient': x['ingredient'],
               'strength': x['strength'], 'adopted': x['adopted'], 'transitional': x['transitional'],
               'revision': (x['source'] or {}).get('revision'), 'approved_date': x['approved_date'],
               'entries': [dict({k: e.get(k) for k in PUBLIC_ENTRY_KEYS}, approved_date=e['approval']['date']) for e in x['entries']]}
               for x in products]}
    json.dump(pub, open(os.path.join(ROOT, 'docs', 'shouni_data.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # 計算ロジックは app/calc.js をそのまま画面に置く（画面とテストで同じものを使う）
    shutil.copyfile(os.path.join(W, 'app', 'calc.js'), os.path.join(ROOT, 'docs', 'shouni_calc.js'))
    print(f'承認 {len(products)} 品目（entry {sum(len(x["entries"]) for x in products)}）／入れなかった {len(skipped)}')
    for yj, why in skipped:
        print('  -', yj, why)
    print('→ 小児散剤/approved/approved.json, docs/shouni_data.json')


if __name__ == '__main__':
    main()
