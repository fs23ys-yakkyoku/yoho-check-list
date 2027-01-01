"""加算対象薬リスト（Googleスプレッドシート）を xlsx で書き出したものから kasan_list.json を作る。

使い方：python 加算対象薬/make_kasan_json.py <加算対象薬リスト.xlsx>
- 使うシート：ハイリスク薬（加算1）・RMP（加算3イ）・減薬候補（調整支援料1）・自家製剤チェック（粉砕）。
- 公開リポジトリなので、店舗の情報にあたる「最終調剤日」の列は入れない。
"""
import datetime, json, os, sys
import openpyxl

SHEETS = {
    'h': ('ハイリスク薬（加算1）', {'区分': 'cat', '薬品名': 'n', '判定': 'j', '○ 算定できる適応': 'ok',
                                   '△ 要確認（病名・使い方次第）': 'chk', '× 算定できない使い方': 'ng',
                                   '確認のポイント': 'pt', 'YJコード': 'yj'}),
    'r': ('RMP（加算3イ）', {'判定': 'j', '薬品名': 'n', '患者向け資材（RMPの追加のリスク最小化活動）': 'mat', '対象・注意': 'pt'}),
    'g': ('減薬候補（調整支援料1）', {'カテゴリ': 'cat', '薬品名': 'n', '狙い目の理由': 'why', '提案の切り口': 'how', '根拠': 'src'}),
    'j': ('自家製剤チェック（粉砕）', {'判定': 'j', '薬品名（在庫の錠剤・カプセル）': 'n', '粉砕できない理由': 'why',
                                    '同じ成分の散剤・細粒・顆粒・DS・原末（薬価収載）': 'pow', '同じ成分の液剤・シロップ': 'liq',
                                    '成分名': 'ing', '注意': 'pt'}),
}

def cell(v):
    if v is None: return ''
    return str(v).strip()

def main(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    out = {'source': '加算対象薬リスト（自店舗採用薬）', 'converted': datetime.date.today().isoformat()}
    for key, (title, cols) in SHEETS.items():
        ws = wb[title]
        rows = list(ws.iter_rows(values_only=True))
        head = [cell(c) for c in rows[0]]
        miss = [c for c in cols if c not in head]
        if miss: sys.exit(f'{title}: 列が見つからない {miss}')
        idx = {cols[c]: head.index(c) for c in cols}
        items = []
        for r in rows[1:]:
            o = {k: cell(r[i]) if i < len(r) else '' for k, i in idx.items()}
            if not o['n']: continue
            items.append({k: v for k, v in o.items() if v})
        out[key] = items
        print(title, len(items))
    # 使い方シートの「算定ルールの要点」も残す（画面の説明に使う）
    ws = wb['使い方']; notes = []; on = False
    for r in ws.iter_rows(values_only=True):
        a, b = cell(r[0]), cell(r[1] if len(r) > 1 else '')
        if a == '算定ルールの要点': on = True; continue
        if on and a and b: notes.append([a, b])
    out['rules'] = notes
    dst = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kasan_list.json')
    # 有害事象防止の見本例（y）はこのスクリプトでは読まないので、今あるものを残す
    if os.path.exists(dst):
        old = json.load(open(dst, encoding='utf-8'))
        if old.get('y'): out['y'] = old['y']
    json.dump(out, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('→', dst)

if __name__ == '__main__':
    main(sys.argv[1])
