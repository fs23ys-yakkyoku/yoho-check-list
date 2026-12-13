"""2つのWebアプリ（処方チェック・資料まとめ）に共通の元データを作る。docs/build_data.py を移したもの（docs/ は転送ページにした後は使わない）。
元は：鑑査用 資料まとめ（docs/）のデータ data.json を作る。
各資料を直したら、リポジトリの直下で  python docs/build_data.py  を実行して、docs/ をコミットする。
公開ページなので、採用薬リストの使用量は入れない（作業用の採用薬リストには「使用あり」の○だけがある）。"""
import csv, json, re, os, glob, unicodedata, openpyxl
from html.parser import HTMLParser

SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
c = lambda v: '' if v is None else str(v).strip()
def nk(s):  # 照合用：全角→半角、空白除去
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', c(s)))
def core(s):  # メーカー名「」と先頭の●を外す
    s = nk(s).lstrip('●')
    s = re.sub(r'「[^」]*」', '', s)
    return s

def build():
    """元データ（data.json と同じ形）を dict で返す。"""
    P = {}  # key -> product
    def prod(name):
        k = nk(name)
        if k not in P:
            P[k] = {'n': c(name), 'use': 0}
        return P[k]

    # 採用薬リスト（作業用：品名・メーカー名・使用あり・YJコード。店舗の情報の列は除いてある）
    # 「使用あり（○）」は、同じ成分の名前をまとめるときにどれを残すかにだけ使う（画面には出さない）
    f = f'{SRC}/用法早見表/input/採用薬リスト_2026-11-08_作業用.xlsx'
    _h, *_rows = list(openpyxl.load_workbook(f, read_only=True, data_only=True).worksheets[0].iter_rows(values_only=True))
    _h = [c(x) for x in _h]
    _ni, _ui, _yi = _h.index('薬品名'), _h.index('使用あり'), _h.index('YJコード')
    for r in _rows:
        if r[_ni]:
            p = prod(r[_ni]); p['yj'] = c(r[_yi])
            p['use'] = 1 if c(r[_ui]) == '○' else 0

    # ---- 用法早見表：判定結果（全件）と、早見表HTMLの表示用の行
    class TP(HTMLParser):
        def __init__(s):
            super().__init__(); s.rows = []; s.cur = None; s.cell = None; s.h1 = None; s.in_h1 = False; s.group = ''; s.ks = None
        def handle_starttag(s, t, a):
            a = dict(a)
            if t == 'h1': s.in_h1 = True; s.h1 = ''
            if t == 'tr': s.cur = {'_g': s.group}
            if t == 'td' and s.cur is not None: s.cls = a.get('class', ''); s.cell = ''; s.kinds = []
            if t == 'span' and s.cell is not None and 'kind' in a.get('class', ''): s.ks = ''
        def handle_endtag(s, t):
            if t == 'h1':
                s.in_h1 = False; m = re.search(r'―\s*(.+)$', s.h1); s.group = m.group(1).strip() if m else ''
            if t == 'span' and s.ks is not None: s.kinds.append(s.ks.strip()); s.ks = None
            if t == 'td' and s.cell is not None:
                s.cur[s.cls] = s.kinds if s.cls == 'k' else s.cell.strip(); s.cell = None
            if t == 'tr' and s.cur is not None:
                if 'name' in s.cur: s.rows.append(s.cur)
                s.cur = None
        def handle_data(s, d):
            if s.in_h1: s.h1 += d
            if s.ks is not None: s.ks += d
            elif s.cell is not None: s.cell += d

    def hay(path):
        p = TP(); p.feed(open(path, encoding='utf-8').read())
        return {nk(r['name']): {'g': r['_g'], 'std': r.get('std', ''), 'k': r.get('k', []), 'u': r.get('use', ''),
                's': r.get('star', ''), 'w': r.get('why', ''), 'src': r.get('src', '')} for r in p.rows}

    YH = {'内服': hay(f'{SRC}/用法早見表/output/早見表.html'), '外用': hay(f'{SRC}/用法早見表/output_gaiyo/外用_早見表.html')}
    for kind, fn in [('内服', '用法早見表/output/判定結果_全件.csv'), ('外用', '用法早見表/output_gaiyo/外用_判定結果_全件.csv')]:
        for r in csv.DictReader(open(f'{SRC}/{fn}', encoding='utf-8-sig')):
            p = prod(r['薬品名']); p['yj'] = p.get('yj') or r['YJコード']
            if r.get('URL', '').startswith('https://'): p['url'] = r['URL']
            p['f'] = kind
            if r.get('剤形'): p['form'] = r['剤形']
            h = YH[kind].get(nk(r['薬品名']))
            if r['判定'] == '載せる' and h:
                p['y'] = h
            else:
                p['y0'] = r['根拠'] or r['判定']  # 載せなかった理由（例：6: 回数のみ）
            if kind == '外用' and r.get('標準用法（添付文書6項）'): p['std6'] = r['標準用法（添付文書6項）']

    # ---- 特殊条件（正本、採用中のみ）。対象の採用品ごとに紐づけ
    TOK = []
    for r in csv.DictReader(open(f'{SRC}/特殊条件/output/特殊条件の注意一覧.csv', encoding='utf-8-sig')):
        if r['状態'] != '採用中': continue
        i = len(TOK)
        TOK.append({'g': r['成分名'], 'p': r['対象の採用品'], 't': r['種類'], 'st': r['小分類'], 'c': r['条件'], 'sm': r['注意の要約'],
                    'o': r['添付文書の原文'], 'f': r['書かれている欄'], 'k': r['薬効分類'], 'op': 1 if r['手術・検査関連'] else 0, 'ef': 1 if r['効果判定'] else 0})
        for nm in re.split(r'[、,]', r['対象の採用品']):
            if nm.strip():
                p = prod(nm.strip()); p.setdefault('tk', []).append(i)
                p.setdefault('gn', r['成分名']); p.setdefault('cls', r['薬効分類'])

    # ---- 疾患禁忌
    s = open(f'{SRC}/疾患禁忌/output/画面版.html', encoding='utf-8').read()
    i = s.find('const R=') + 8; R, _ = json.JSONDecoder().raw_decode(s[i:])
    j = s.find('const H=', i) + 8; H, _ = json.JSONDecoder().raw_decode(s[j:])
    for r in R:
        p = prod(r['n'])
        p['kc'] = r['c']; p['ci'] = r['ci']; p['rt'] = r['r']
        p['kgn'] = re.sub(r'\s{2,}', '・', r['g']); p['cls'] = re.sub(r'\s{2,}', '／', r['k'])

    for p in P.values():
        if 'kgn' in p:
            g = p.pop('kgn'); p.setdefault('gn', g)

    # ---- 配合剤（店舗採用）・吸入薬・糖尿病
    def variants(cell):
        t = nk(cell).lstrip('●')
        t = re.sub(r'\([^)]*採用[^)]*\)', '', t)
        t = re.sub(r'「[^」]*」', '', t)
        if not t or t in ('—', '-', '―'): return []
        parts = t.split('/')
        first = parts[0]; out = [first]
        base = re.sub(r'[A-Za-z0-9.%]+$', '', first)
        for o in parts[1:]:
            if re.match(r'^[A-Za-z0-9.%]+$', o): out.append(base + o)
            else:
                b2 = re.sub(r'(軟膏|クリーム|ゲル|フォーム|ローション|散|OD錠|錠|顆粒)[A-Za-z0-9.%]*$', '', first)
                out.append(b2 + o)
        return out

    prods_by_core = {}
    for k, p in P.items(): prods_by_core.setdefault(core(p['n']), []).append(p)
    def match_names(cells):
        hit = []
        for cell in cells:
            for v in variants(cell):
                for cc, ps in prods_by_core.items():
                    if cc == v or (cc.startswith(v) and not re.match(r'^[A-Za-z0-9]', cc[len(v):] or '')):
                        hit += ps
        return {id(p): p for p in hit}.values()

    def grouped(ws, hdr_row):
        rows = list(ws.iter_rows(values_only=True)); hdr = [c(x) for x in rows[hdr_row]]
        out = []; g = ''
        for r in rows[hdr_row + 1:]:
            v = [c(x) for x in r]
            if not any(v): break
            if v[0] and not any(v[1:]): g = v[0]; continue
            out.append({'g': g, **{hdr[k]: v[k] for k in range(len(hdr)) if hdr[k]}})
        return out

    D = f'{SRC}/配合剤・吸入薬一覧/output'
    wb = openpyxl.load_workbook(f'{D}/店舗採用_配合剤一覧.xlsx', data_only=True)
    ws = wb['目薬・外用']; rows = list(ws.iter_rows(values_only=True))
    k = [i for i, r in enumerate(rows) if r[0] and '（外用）' in str(r[0])][0]
    HAI = [dict(r, sec='内服') for r in grouped(wb['内服'], 3)] + [dict(r, sec='目薬') for r in grouped(ws, 3)] + [dict(r, sec='外用') for r in grouped(ws, k + 3)]
    unmatched = []
    for i, r in enumerate(HAI):
        ms = list(match_names([r['先発'], r['後発']]))
        for p in ms: p.setdefault('hk', []).append(i)
        if not ms and ('●' in r['先発'] or '●' in r['後発']): unmatched.append(('配合剤', r['先発'], r['後発']))

    wb = openpyxl.load_workbook(f'{D}/吸入薬_用法早見表.xlsx', data_only=True)
    comp = {}
    for r in list(wb['掲示用'].iter_rows(values_only=True))[4:]:
        if r[1] and r[2]: comp[nk(c(r[1]).lstrip('★ '))] = c(r[2])
    INH = []
    for r in list(wb['詳細表'].iter_rows(values_only=True))[1:]:
        v = [c(x) for x in r]
        if not v[1]: continue
        i = len(INH)
        INH.append({'g': v[0], 'n': v[1], 'u': v[2], 'day': v[3], 'per': v[4], 'ind': v[5], 'cls': v[6], 'pt': v[7], 'st': v[8], 'url': v[9],
                    'cmp': comp.get(nk(v[1]), ''), 'star': 1 if '★事故薬' in v[7] else 0})
        ms = [p for kk, p in P.items() if core(p['n']) == core(v[1])]
        if not ms: ms = [prod(v[1])]
        for p in ms: p['ih'] = i

    wb = openpyxl.load_workbook(f'{D}/糖尿病_配合剤一覧.xlsx', data_only=True)
    ws = wb['DM配合剤一覧']; DM = grouped(ws, 3)
    rows = list(ws.iter_rows(values_only=True))
    k = [i for i, r in enumerate(rows) if r[0] == '成分の重複・併用チェック'][0]
    DUP = []
    for r in rows[k + 2:]:
        v = [c(x) for x in r]
        if not v[0]: break
        DUP.append({'a': v[0], 'b': v[2], 'c': v[6]})
    for i, r in enumerate(DM):
        ms = list(match_names([r['先発'], r['後発（自局採用）']]))
        for p in ms: p['dm'] = i
        if not ms: unmatched.append(('糖尿病', r['先発'], r['後発（自局採用）']))

    # ---- 同じ薬の別表記（メーカー名なし・(2)付き）を、採用品の行にまとめる
    def ck(n): return re.sub(r'^(ツムラ|クラシエ|\[[^]]*\]|〔[^〕]*〕)', '', re.sub(r'(\(\d+\)|\(医療用\))$', '', core(n)))
    byc = {}
    for k2, p in P.items(): byc.setdefault(ck(p['n']), []).append(k2)
    merged = 0
    for cc, keys in byc.items():
        if len(keys) < 2: continue
        full = [k2 for k2 in keys if P[k2].get('use')] or [k2 for k2 in keys if '「' in P[k2]['n'] and not re.search(r'\(\d+\)$', nk(P[k2]['n']))]
        if not full: full = [max(keys, key=lambda k2: len(P[k2]))]
        for k2 in keys:
            if k2 in full: continue
            src = P.pop(k2); merged += 1
            for kf in full:
                t = P[kf]
                for f2, v in src.items():
                    if f2 in ('n', 'use', 'yj'): continue
                    if isinstance(v, list) and f2 in ('tk', 'hk'): t[f2] = sorted(set(t.get(f2, []) + v))
                    elif f2 not in t: t[f2] = v


    # ---- まとめ
    plist = sorted(P.values(), key=lambda p: nk(p['n']))
    for p in plist:
        p.pop('use', None)  # 公開ページなので使用量は出さない
    data = {'H': H, 'P': plist, 'TOK': TOK, 'HAI': HAI, 'INH': INH, 'DM': DM, 'DUP': DUP,
            'KC': {}}

    return data, unmatched
