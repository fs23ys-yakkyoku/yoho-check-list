"""ユーザーが記入した承認表から approved.json を作る（第8章③）。あわせて画面用の公開データを作る（第3-2節）。
使い方（リポジトリの直下で）: python 小児散剤/scripts/build_approved.py 承認表1.xlsx [承認表2.xlsx ...]
  承認表は古い順に並べる。同じ商品が2つ以上の承認表にあれば、あとの承認表の行を使う（追加の承認で前の承認を置き換える）。
出力:
  小児散剤/approved/approved.json   ← 承認された entry だけ（承認日・コメント・A/Bのどちらを採ったかつき）
  小児散剤/approved/shouni_data.json ← 画面に出す公開データ（第3-2節の項目だけ。コメント・unclear は入れない）
  画面（資料まとめの「小児用量」タブ）へは webapps/build_apps.py が、この公開データと app/calc.js・app/shouni.js をコピーする。
読み方:
- 承認表の1行は、review_sheet.py と同じ並び（keyed() のキーを sorted）の entry 1つ。行の YJコードと効能名が合わなければ止める。
- 「○」の行の entry だけを入れる。AとBが一致の行はAの entry、片方にしかない行はその側の entry。
- 「区分」列が「成人量（参考）」の行は adult_reference（小児用量のない商品の成人量。2026-12 ユーザー指示）。区分の列がない古い承認表は全部「小児」。
  成人量も「○」の行の entry だけを入れる（AとBで分け方が違うときは、片方の行を×にする）。○の行が1つもなければ成人量は入れない。
  数値の記載なしの1行が「○」なら空の成人量（[]：画面は「成人量も数値の記載なし」と出す）。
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


def approve(e, r, col, side):
    e = json.loads(json.dumps(e))
    e['approval'] = {'date': day(r[col['承認日']]), 'comment': r[col['コメント']] or '', 'from': side}
    return e


def load(d, yj):
    p = os.path.join(W, d, yj + '.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def day(v):
    if isinstance(v, datetime.datetime):
        return v.date().isoformat()
    if isinstance(v, datetime.date):
        return v.isoformat()
    return str(v).strip()[:10] if v else ''


def order_stages(entries):
    """段階（dose_stage）に「2日目」のような初回量・維持量以外の値がある効能だけ、初回量 → その段階 → 維持量 の順に並べ直す。
    承認表の行は keyed() のキーを文字の順に並べるので、「2日目」が「初回量」より前に来てしまうため（ガバペン、2026-12-14）。
    ほかの商品の並びは変えない。"""
    odd = {(e.get('indication') or {}).get('name') for e in entries if e.get('dose_stage') not in (None, '初回量', '維持量')}
    if not odd:
        return entries
    rank = lambda e: 0 if e.get('dose_stage') in (None, '初回量') else 2 if e.get('dose_stage') == '維持量' else 1
    first = {}
    for i, e in enumerate(entries):
        first.setdefault((e.get('indication') or {}).get('name'), i)
    idx = {id(e): i for i, e in enumerate(entries)}
    def key(e):
        n = (e.get('indication') or {}).get('name')
        return (first[n], rank(e) if n in odd else 0, idx[id(e)])
    return sorted(entries, key=key)


def main():
    if len(sys.argv) < 2:
        sys.exit('記入済みの承認表（xlsx）を指定してください（2つ以上なら古い順）。')
    rows, cols = {}, {}
    for sheet in sys.argv[1:]:
        ws = openpyxl.load_workbook(sheet)['承認']
        head = [c.value for c in ws[1]]
        col = {h: i for i, h in enumerate(head)}
        mine = {}
        for r in ws.iter_rows(min_row=2, values_only=True):
            if r[col['YJコード']]:
                mine.setdefault(r[col['YJコード']], []).append(r)
        for yj, rs in mine.items():
            rows[yj], cols[yj] = rs, col
    targets = {t['YJコード']: t for t in csv.DictReader(open(os.path.join(W, 'targets', 'targets.csv'), encoding='utf-8-sig'))}

    products, skipped = [], []
    for yj, rs_all in rows.items():
        col = cols[yj]
        kind = (lambda r: r[col['区分']] or '小児') if '区分' in col else (lambda r: '小児')
        rs = [r for r in rs_all if kind(r) == '小児']
        rad = [r for r in rs_all if kind(r) != '小児']
        a, b = load('extract_a', yj), load('extract_b', yj)
        ea, eb = keyed((a or {}).get('entries')), keyed((b or {}).get('entries'))
        keys = sorted(set(ea) | set(eb), key=str)
        if len(keys) != len(rs):
            sys.exit(f'{yj}：承認表の行数 {len(rs)} と entry の数 {len(keys)} が合わない（承認表を作ったあとに抽出が変わった？）')
        if yj not in targets:
            skipped.append((yj, '対象薬リストにない（販売中止などで消えた）')); continue
        blank = [i for i, r in enumerate(rs_all) if r[col['承認（○／×）']] not in ('○', '×') or not day(r[col['承認日']])]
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
            entries.append(approve(e, r, col, side))
        if not entries:
            skipped.append((yj, '○の行がない')); continue
        entries = order_stages(entries)
        # 成人量（参考）
        adult = None
        if rad:
            ra, rb = keyed((a or {}).get('adult_reference')), keyed((b or {}).get('adult_reference'))
            akeys = sorted(set(ra) | set(rb), key=str)
            if not akeys:
                if len(rad) != 1:
                    sys.exit(f'{yj}：成人量の行の数 {len(rad)} が合わない（成人量の数値の記載なしは1行）')
                adult = [] if rad[0][col['承認（○／×）']] == '○' else None
            else:
                if len(akeys) != len(rad):
                    sys.exit(f'{yj}：成人量の行の数 {len(rad)} と成人量の entry の数 {len(akeys)} が合わない')
                adult = []
                for k, r in zip(akeys, rad):
                    e = ra.get(k) or rb.get(k)
                    if (e.get('indication') or {}).get('name', '') != (r[col['効能']] or ''):
                        sys.exit(f'{yj}：成人量の行の効能「{r[col["効能"]]}」と entry の効能が合わない')
                    if r[col['承認（○／×）']] == '○':
                        adult.append(approve(e, r, col, 'A=B' if k in ra and k in rb else 'A' if k in ra else 'B'))
                if not adult:
                    adult = None
            if adult is None:
                skipped.append((yj, '成人量（参考）は○の行がないため入れない（小児の欄は入れる）'))
        base = a or b
        # 含量がAとBで違うときは、○にした行の側（AだけかBだけ）の含量を使う。AとBの両方から○の行があれば止める
        sv = lambda x: ((x.get('strength') or {}).get('value'), (x.get('strength') or {}).get('unit'))
        if a and b and sv(a) != sv(b):
            sides = {e['approval']['from'] for e in entries + (adult or [])} - {'A=B'}
            if sides == {'B'}:
                base = dict(a, strength=b.get('strength'), strength_basis=b.get('strength_basis'))
            elif 'B' in sides:
                sys.exit(f'{yj}：含量がAとBで違い、○の行からどちらの含量か決まらない')
            # 残りは A だけ、または「AとBが違う」行（○にすると抽出Aの内容が入る）だけのとき：抽出Aの含量のまま
        t = targets[yj]
        products.append({
            'yj_code': yj, 'product_name': base['product_name'], 'ingredient': base.get('ingredient'),
            'strength': base.get('strength'), 'strength_basis': base.get('strength_basis'),
            'adopted': t.get('採用薬') == '○', 'transitional': t.get('経過措置') or None,
            'source': base.get('source'), 'approved_date': max(e['approval']['date'] for e in entries),
            'status': '承認済み', 'entries': entries, **({'adult_reference': adult} if adult is not None else {})})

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
           'review_sheet': [os.path.relpath(x, ROOT) for x in sys.argv[1:]], 'products': products}
    os.makedirs(os.path.join(W, 'approved'), exist_ok=True)
    json.dump(out, open(os.path.join(W, 'approved', 'approved.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # 公開データ（第3-2節の項目だけ）
    pub = {'_説明': '小児散剤の用量計算用。ユーザーが承認した薬だけ。添付文書の記載だけを根拠にする（換算式・推奨量なし）。',
           'products': [{
               'yj_code': x['yj_code'], 'product_name': x['product_name'], 'ingredient': x['ingredient'],
               'strength': x['strength'], 'adopted': x['adopted'], 'transitional': x['transitional'],
               'revision': (x['source'] or {}).get('revision'), 'approved_date': x['approved_date'],
               'entries': [dict({k: e.get(k) for k in PUBLIC_ENTRY_KEYS}, approved_date=e['approval']['date']) for e in x['entries']],
               **({'adult_reference': [dict({k: e.get(k) for k in PUBLIC_ENTRY_KEYS}, approved_date=e['approval']['date']) for e in x['adult_reference']]}
                  if 'adult_reference' in x else {})}
               for x in products]}
    json.dump(pub, open(os.path.join(W, 'approved', 'shouni_data.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f'承認 {len(products)} 品目（entry {sum(len(x["entries"]) for x in products)}）／入れなかった {len(skipped)}')
    for yj, why in skipped:
        print('  -', yj, why)
    print('→ 小児散剤/approved/approved.json, 小児散剤/approved/shouni_data.json')


if __name__ == '__main__':
    main()
