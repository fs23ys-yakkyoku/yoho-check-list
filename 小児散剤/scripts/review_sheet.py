"""承認用の表（第8章③）を作る。
使い方（リポジトリの直下で）: python 小児散剤/scripts/review_sheet.py YJコード [YJコード ...]
出力: 小児散剤/review/review_sheet.xlsx
- 抽出A・抽出Bの内容を entry ごとに並べ、①の不一致（diff_report と同じ比べ方）と②の境界値テストの結果を表示する。
- 添付文書の原文（xml_text の用法及び用量・関連する注意・小児等・禁忌）を同じ行に並べる。
- 「承認」「承認日」「コメント」の列はユーザーが記入する。承認された薬だけを approved.json に入れる（別のスクリプト）。
"""
import json, os, re, subprocess, sys, tempfile, shutil
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = os.path.join(ROOT, '小児散剤')
sys.path.insert(0, os.path.join(W, 'scripts'))
from diff_report import compare, keyed, entry_title  # noqa: E402

SECTIONS = ['用法及び用量', '用法及び用量に関連する注意', '禁忌', '小児等']


def load(d, yj):
    p = os.path.join(W, d, yj + '.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def section_text(yj):
    p = os.path.join(W, 'xml_text', yj + '.txt')
    if not os.path.exists(p):
        return '（xml_text なし。PDFの品目は元のPDFを見てください）'
    t = open(p, encoding='utf-8').read()
    out = []
    for h in SECTIONS:
        m = re.search(rf'^## {re.escape(h)}\n(.*?)(?=^## |\Z)', t, re.S | re.M)
        if m:
            out.append(f'【{h}】\n' + re.sub(r'[ \t]+', ' ', m.group(1)).strip())
    return '\n\n'.join(out)


def run_tests(src_dir, yjs):
    tmp = tempfile.mkdtemp()
    try:
        for yj in yjs:
            p = os.path.join(src_dir, yj + '.json')
            if os.path.exists(p):
                shutil.copy(p, tmp)
        r = subprocess.run(['node', os.path.join(W, 'tests', 'run_tests.js'), tmp], capture_output=True, text=True)
    finally:
        shutil.rmtree(tmp)
    res, cur = {}, None
    for line in r.stdout.splitlines():
        m = re.match(r'^([○✗]) (\S+) .*合格 (\d+) / 失敗 (\d+)', line)
        if m:
            cur = m.group(2); res[cur] = {'ok': m.group(1) == '○', 'pass': int(m.group(3)), 'fail': int(m.group(4)), 'msgs': []}
        elif line.startswith('    - ') and cur:
            res[cur]['msgs'].append(line[6:])
    return res


def dose_text(e):
    if not e:
        return '（この entry なし）'
    d = e.get('dose') or {}
    parts = [f"型：{e.get('dose_type')}" + (f"（{e['dose_stage']}）" if e.get('dose_stage') else '')]
    if d.get('bands'):
        for b in d['bands']:
            rng = next((b[k] for k in ('age', 'weight', 'bsa') if k in b), {})
            parts.append(f"  {rng.get('label') or ''} {rng.get('min')}～{rng.get('max')}：{b.get('min')}～{b.get('max')} {b.get('unit') or ''}／{'1日' if b.get('per') == 'day' else '1回' if b.get('per') == 'dose' else b.get('per')}（{b.get('basis')}）")
    elif d:
        parts.append(f"量：{d.get('min')}～{d.get('max')} {d.get('unit') or ''}／{'1日' if d.get('per') == 'day' else '1回' if d.get('per') == 'dose' else d.get('per')}（{d.get('basis')}）")
    dv = e.get('divisions') or {}
    if dv.get('min') or dv.get('text'):
        n = f"{dv.get('min')}～{dv.get('max')}回 " if dv.get('min') or dv.get('max') else ''
        parts.append(f"回数：{n}{dv.get('text') or ''}")
    m = {k: v for k, v in (e.get('max_dose') or {}).items() if v not in (None, False, '') and k != 'text'}
    if m:
        parts.append('上限：' + json.dumps(m, ensure_ascii=False))
    for c in e.get('age_weight_conditions') or []:
        rng = f"{c.get('min') if c.get('min') is not None else ''}{'(含む)' if c.get('min_inclusive') else ''}～{c.get('max') if c.get('max') is not None else ''}{'(含む)' if c.get('max_inclusive') else ''}" if c.get('min') is not None or c.get('max') is not None else '区切りの数値なし'
        parts.append(f"条件：{ {'age': '年齢（か月）', 'weight': '体重（kg）', 'bsa': '体表面積（m2）'}.get(c.get('kind'), c.get('kind'))} {rng} {c.get('label') or ''}")
    for c in e.get('contraindications_peds') or []:
        parts.append(f"投与しない条件：{c}")
    if e.get('adjust'):
        parts.append(f"増減：{e['adjust']}")
    return '\n'.join(parts)


def main():
    yjs = sys.argv[1:]
    if not yjs:
        sys.exit('YJコードを指定してください。')
    tA = run_tests(os.path.join(W, 'extract_a'), yjs)
    tB = run_tests(os.path.join(W, 'extract_b'), yjs)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = '承認'
    head = ['YJコード', '商品名', '含量（A）', '含量（B）', '効能', '抽出A', '抽出B', 'AとBの不一致', '境界値テスト（A）', '境界値テスト（B）',
            'unclear（A）', 'unclear（B）', '添付文書の原文', '承認（○／×）', '承認日', 'コメント']
    ws.append(head)
    for yj in yjs:
        a, b = load('extract_a', yj), load('extract_b', yj)
        nm = (a or b or {}).get('product_name', '')
        diffs = compare(a, b) if a and b else [('', 'AかBの片方しかない', '', '')]
        ea, eb = keyed((a or {}).get('entries')), keyed((b or {}).get('entries'))
        keys = sorted(set(ea) | set(eb), key=str) or [('', '', '', '')]
        st = lambda x: json.dumps((x or {}).get('strength'), ensure_ascii=False)
        tx = lambda t: ('合格' if t['ok'] else '失敗') + f"（合格{t['pass']}・失敗{t['fail']}）" + ''.join('\n- ' + m for m in t['msgs']) if t else '（テストなし）'
        src = section_text(yj)
        for i, k in enumerate(keys):
            name = entry_title(ea.get(k) or eb.get(k), k) if (ea.get(k) or eb.get(k)) else ''
            dk = [f"{f}：A={json.dumps(va, ensure_ascii=False)} B={json.dumps(vb, ensure_ascii=False)}" for ent, f, va, vb in diffs if ent in (name, '商品', 'entries')]
            ws.append([yj, nm, st(a), st(b), (ea.get(k) or eb.get(k) or {}).get('indication', {}).get('name', ''),
                       dose_text(ea.get(k)), dose_text(eb.get(k)), '\n'.join(dk) or '一致',
                       tx(tA.get(yj)) if i == 0 else '', tx(tB.get(yj)) if i == 0 else '',
                       '\n'.join((a or {}).get('unclear') or []) if i == 0 else '', '\n'.join((b or {}).get('unclear') or []) if i == 0 else '',
                       src if i == 0 else '', '', '', ''])
    for c in ws[1]:
        c.font = Font(bold=True); c.fill = PatternFill('solid', fgColor='DDDDDD')
    for col, wdt in zip('ABCDEFGHIJKLMNOP', (13, 24, 22, 22, 28, 45, 45, 40, 35, 35, 40, 40, 80, 10, 12, 30)):
        ws.column_dimensions[col].width = wdt
    red = PatternFill('solid', fgColor='FCE4E4')
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical='top')
        if row[7].value and row[7].value != '一致':
            row[7].fill = red
        for j in (8, 9):
            if str(row[j].value).startswith('失敗'):
                row[j].fill = red
    ws.freeze_panes = 'C2'
    os.makedirs(os.path.join(W, 'review'), exist_ok=True)
    out = os.path.join(W, 'review', 'review_sheet.xlsx')
    wb.save(out)
    print('→', os.path.relpath(out, ROOT))


if __name__ == '__main__':
    main()
