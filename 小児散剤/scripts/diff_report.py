"""2つの独立した抽出（extract_a/ と extract_b/）を項目ごとに突き合わせる（第8章①）。
使い方（リポジトリの直下で）: python 小児散剤/scripts/diff_report.py [YJコード ...]（省くと extract_b にある全商品）
出力: 小児散剤/review/diff_report.xlsx（不一致の一覧と、商品ごとの件数）
- 数値・区分の項目（含量、用量の型、用量、分割回数、上限、年齢・体重の条件の数値、禁忌の有無など）は、1つでも違えば「要確認」。
- 文章の項目（原文の引用、注意の要約、unclear）は書き方が違って当然なので比べない（承認用の表に両方出す）。
- 一致しても正しいとは限らない。第8章③の承認は省略しない。
"""
import json, os, glob
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = os.path.join(ROOT, '小児散剤')
TEXT_KEYS = {'source_quotes', 'peds_notes', 'unclear', 'text', 'original_text', 'source_text', 'adult_dose_text',
             'source', 'adjust', 'product_name', 'name', 'strength_basis', 'contraindications_peds', 'label'}
# label（「乳、幼児」「5kg」などの書き方）と効能名は文章として扱い、比べない。entry は中身（型・段階・条件の数値・量）で組にする。


def entry_key(e):
    """entry を組にするための見出し：型・段階・条件の数値・量。効能名は書き方が違うので使わない。"""
    conds = sorted(f"{c.get('kind')}:{c.get('min')}-{c.get('max')}" for c in e.get('age_weight_conditions') or [])
    d = e.get('dose') or {}
    if d.get('bands'):
        amt = ';'.join(f"{b.get('min')}-{b.get('max')}{b.get('unit') or ''}" for b in d['bands'])
    else:
        amt = f"{d.get('min')}-{d.get('max')}{d.get('unit') or ''}/{d.get('per') or ''}"
    dv = e.get('divisions') or {}
    div = f"{dv.get('min')}-{dv.get('max')}回" if dv.get('min') or dv.get('max') else ''
    return (e.get('dose_type') or '', e.get('dose_stage') or '', '|'.join(conds), amt, div)


def keyed(entries):
    """{見出し: entry}。中身が同じ entry が2つ以上ある（効能だけが違う）ときは、出てきた順に #2, #3 を付ける。"""
    out = {}
    for e in entries or []:
        k = entry_key(e)
        n = 1
        while (k + (f'#{n}',) if n > 1 else k) in out:
            n += 1
        out[k + (f'#{n}',) if n > 1 else k] = e
    return out


def entry_title(e, k):
    ind = ((e.get('indication') or {}).get('name') or '')[:30]
    return ' / '.join(x for x in (ind,) + k if x)


def flat(x, pre=''):
    """数値・区分の項目だけを {項目名: 値} にする。"""
    out = {}
    if isinstance(x, dict):
        for k, v in x.items():
            if k in TEXT_KEYS:
                continue
            out.update(flat(v, f'{pre}.{k}' if pre else k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            out.update(flat(v, f'{pre}[{i}]'))
    else:
        out[pre] = x
    return out


def same(a, b):
    if a in (None, False) and b in (None, False):  # 「書いていない」と「なし」は同じとみなす
        return True
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(a - b) <= 1e-9 * max(1, abs(b))
    return a == b


def norm(e):
    """条件の並び順（年齢が先か体重が先か）は比べない。kind・数値の順に並べ替えてから比べる。"""
    e = dict(e)
    if e.get('age_weight_conditions'):
        e['age_weight_conditions'] = sorted(e['age_weight_conditions'], key=lambda c: (str(c.get('kind')), str(c.get('min')), str(c.get('max'))))
    return e


def compare_entries(la, lb, pre=''):
    rows = []
    ea, eb = keyed(la), keyed(lb)
    for k in sorted(set(ea) | set(eb), key=str):
        name = pre + entry_title(ea.get(k) or eb.get(k), k)
        if k not in ea or k not in eb:
            rows.append((name, 'entry がAかBの片方にしかない', 'あり' if k in ea else 'なし', 'あり' if k in eb else 'なし'))
            continue
        ga, gb = flat(norm(ea[k])), flat(norm(eb[k]))
        for f in sorted(set(ga) | set(gb)):
            if not same(ga.get(f), gb.get(f)):
                rows.append((name, f, ga.get(f), gb.get(f)))
        ca, cb = ea[k].get('contraindications_peds') or [], eb[k].get('contraindications_peds') or []
        if bool(ca) != bool(cb):
            rows.append((name, 'contraindications_peds（投与しない条件の有無）', len(ca), len(cb)))
    return rows


def compare(a, b):
    rows = []
    skip = ('entries', 'adult_reference')
    fa, fb = flat({k: v for k, v in a.items() if k not in skip}), flat({k: v for k, v in b.items() if k not in skip})
    for k in sorted(set(fa) | set(fb)):
        if not same(fa.get(k), fb.get(k)):
            rows.append(('商品', k, fa.get(k), fb.get(k)))
    rows += compare_entries(a.get('entries'), b.get('entries'))
    # 成人量（参考）（2026-12-14 ユーザー指示「成人量も載せる」）：小児用量のない商品だけ。片方にしかなければ要確認
    ha, hb = 'adult_reference' in a, 'adult_reference' in b
    if ha != hb:
        rows.append(('成人量（参考）', 'adult_reference の有無', ha, hb))
    elif ha:
        if bool(a['adult_reference']) != bool(b['adult_reference']):
            rows.append(('成人量（参考）', 'adult_reference が空か', not a['adult_reference'], not b['adult_reference']))
        rows += compare_entries(a['adult_reference'], b['adult_reference'], '成人量（参考）：')
    return rows


def main():
    import sys
    A = {os.path.basename(p)[:-5]: p for p in glob.glob(os.path.join(W, 'extract_a', '*.json'))}
    B = {os.path.basename(p)[:-5]: p for p in glob.glob(os.path.join(W, 'extract_b', '*.json'))}
    want = set(sys.argv[1:]) or set(B)
    A = {k: v for k, v in A.items() if k in want}
    B = {k: v for k, v in B.items() if k in want}
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = '不一致'
    ws.append(['YJコード', '商品名', 'entry', '項目', '抽出A', '抽出B'])
    sm = wb.create_sheet('商品ごと')
    sm.append(['YJコード', '商品名', '不一致の件数', '結果'])
    total = 0
    for yj in sorted(set(A) | set(B)):
        if yj not in A or yj not in B:
            sm.append([yj, '', '', 'AかBの片方しかない → 要確認']); total += 1
            continue
        a, b = json.load(open(A[yj], encoding='utf-8')), json.load(open(B[yj], encoding='utf-8'))
        rows = compare(a, b)
        nm = a.get('product_name') or b.get('product_name') or ''
        for ent, f, va, vb in rows:
            ws.append([yj, nm, ent, f, json.dumps(va, ensure_ascii=False), json.dumps(vb, ensure_ascii=False)])
        sm.append([yj, nm, len(rows), '要確認' if rows else '一致（承認は別に必要）'])
        total += len(rows)
        print(f"{yj} {nm}: 不一致 {len(rows)}")
    for s in (ws, sm):
        for c in s[1]:
            c.font = Font(bold=True); c.fill = PatternFill('solid', fgColor='DDDDDD')
        for col, wdt in zip('ABCDEF', (14, 30, 40, 50, 30, 30)):
            s.column_dimensions[col].width = wdt
        for row in s.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical='top')
    os.makedirs(os.path.join(W, 'review'), exist_ok=True)
    out = os.path.join(W, 'review', 'diff_report.xlsx')
    wb.save(out)
    print(f'不一致 合計 {total} 件 → {os.path.relpath(out, ROOT)}')


if __name__ == '__main__':
    main()
