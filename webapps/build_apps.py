
"""2つのWebアプリ（処方チェック・資料まとめ）を1回のビルドで作る。データは同じ元から出すので、2つの中身はずれない。

使い方（リポジトリの直下で）:
    python webapps/build_apps.py
出力:
    webapps/dist/syohou-check-list/   … https://fs23ys-yakkyoku.github.io/syohou-check-list/ に出すもの一式
    webapps/dist/shiryo-matome/       … https://fs23ys-yakkyoku.github.io/shiryo-matome/ に出すもの一式
出力したフォルダの中身を、それぞれ同じ名前のリポジトリにそのまま入れて push する（webapps/README.md）。

元にするもの：
- base_data.py：用法早見表・特殊条件・疾患禁忌・配合剤・吸入薬・糖尿病（docs/build_data.py と同じ）
- label_xml.py：電子添文XML（特殊条件/input/pmda_xml/）の警告・禁忌・用法及び用量・9.1〜9.6
- 小児散剤/approved/shouni_data.json（承認済みの薬だけの公開データ。build_approved.py で作る）と 小児散剤/app/calc.js・shouni.js：
  資料まとめの「小児用量」タブ（なければ外部サイトの案内のまま）。approved.json そのもの（コメントなど）は入れない。
"""
import datetime, json, os, re, shutil, subprocess, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import base_data, label_xml as LX, dup_groups as DG

DIST = os.path.join(HERE, 'dist')
APPS = os.path.join(HERE, 'apps')


SALT = r'(塩酸塩|硫酸塩|フマル酸塩|マレイン酸塩|酒石酸塩|メシル酸塩|ベシル酸塩|クエン酸塩|リン酸塩|臭化水素酸塩|臭化物|コハク酸塩|乳酸塩|酢酸塩|トシル酸塩|シュウ酸塩|ナトリウム|カリウム|カルシウム|マグネシウム|水和物|エステル)$'
LONE = {'ナトリウム', 'カリウム', 'カルシウム', 'マグネシウム', '水和物', 'エステル'}
FORMW = r'(OD錠|口腔内崩壊錠|錠|カプセル|散|細粒|顆粒|ドライシロップ|シロップ|内用液|液|テープ|パップ|軟膏|クリーム|ゲル|ローション|点眼|点鼻|吸入|坐剤|注|エアゾール|ディスカス|エリプタ|パッチ|配合|\d)'


def combo_keys(p, s):
    """併用禁忌の照合に使う名前：成分名（塩・水和物を外した形も）と商品名の頭"""
    names = set()
    for x in ([p.get('gn')] + [a.get('n') for a in (s or {}).get('a', [])]):
        x = nfkc(x or '').replace('【般】', '')
        x = re.sub(r'[（(][^）)]*[）)]', '', x).strip()
        for part in re.split(r'[・、/／]', x):
            part = part.strip()
            if not part: continue
            names.add(part)
            b = part
            for _ in range(3):
                b2 = re.sub(SALT, '', b).strip()
                if b2 == b or len(b2) < 3: break
                b = b2
                names.add(b)
    n = nfkc(p['n'])
    n = re.sub(r'「[^」]*」', '', n)
    m = re.match(r'^(.+?)' + FORMW, n)
    stem = (m.group(1) if m else n).strip()
    if len(stem) >= 3: names.add(stem)
    return sorted(k for k in names if len(k) >= 3 and k not in LONE)

def nfkc(s): return unicodedata.normalize('NFKC', s or '')


def name_strength(n):
    m = re.findall(r'(\d+(?:\.\d+)?)\s*(mg|μg|µg|g)(?![/a-zA-Z])', nfkc(n))
    return m


def per_qty(comp, ru):
    """組成の「1g中」「100mL中」「1包（1g）中」から、含量が製剤の何g（何mL）あたりかを返す。読めなければ None。"""
    t = nfkc(comp).replace(',', '')
    m = re.search(r'(\d+(?:\.\d+)?)\s*(g|mg|mL)\s*\)?\s*中', t)
    if not m: return None
    v, u = float(m.group(1)), m.group(2)
    if u == 'mg': v, u = v / 1000, 'g'
    if u != ru or v <= 0: return None
    return v


def compact_lines(ls, limit=None):
    """[[深さ, 文] / [深さ, '|', セル]] を JSON 用に短くする：文は '  '*深さ+文、表の行は ['|', セル...]"""
    out = []
    for l in ls:
        if l[1] == '|': out.append(['|'] + [c for c in l[2]])
        else: out.append(('　' * min(l[0], 3)) + l[1])
    return out[:limit] if limit else out


def main():
    base, unmatched = base_data.build()
    LXR = LX.read_all()
    built = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M')
    try:
        commit = subprocess.check_output(['git', '-C', ROOT, 'rev-parse', '--short', 'HEAD'], text=True).strip()
    except Exception:
        commit = ''

    # ---------- 処方チェック用：薬ごとの添付文書
    SP = []
    stats = {'products': 0, 'xml': 0, 'rule': 0, 'checkable': 0}
    for p in base['P']:
        stats['products'] += 1
        q = {k: p[k] for k in ('n', 'yj', 'gn', 'cls', 'f', 'form', 'url', 'tk', 'kc', 'hk', 'ih', 'dm') if k in p}
        if 'y' in p: q['y'] = {kk: p['y'][kk] for kk in ('k', 'u', 'w', 'src', 'std') if p['y'].get(kk)}
        L = LXR.get(p.get('yj', ''))
        if L:
            stats['xml'] += 1
            q['rev'] = L['rev']
            if L.get('s'): q['comp'] = L['s'].get('t', '')
            ru = LX.rx_unit(p['n'], L.get('s'))
            if ru: q['ru'] = ru
            inds = []
            for ind in L['inds']:
                o = {'n': ind['n'], 't': ind['t']}
                r = ind['r']
                if r and 'unread' not in r:
                    stats['rule'] += 1
                    k, why = LX.factor(r, L.get('s'), p['n'])
                    # 薬品名の含量と、組成から読んだ含量が食い違うときは照合しない（読み違いを避ける）
                    ns = name_strength(p['n'])
                    if k is not None and r['base'] == 'ing' and len(ns) == 1 and LX._unit(ns[0][1]) == r['u'] and abs(float(ns[0][0]) - k) > 1e-9:
                        k, why = None, f'薬品名の含量（{ns[0][0]}{ns[0][1]}）と組成の含量が違う'
                    if '分包' in nfkc(p['n']) and ru == 'mL': k, why = None, '分包の液剤'
                    if k is not None and r['base'] == 'ing' and ru in ('g', 'mL'):
                        pq = per_qty(L.get('s', {}).get('t', ''), ru)
                        if pq is None: k, why = None, f'製剤{ru}あたりの含量が読めない'
                        else: k = round(k / pq, 6)
                    if k is not None and p.get('f') != '内服': k, why = None, '内服薬だけを照合する'
                    if k is not None:
                        o['r'] = {kk: v for kk, v in r.items() if v not in (None, False, '', [])}
                        o['r']['k'] = k
                        stats['checkable'] += 1 if ind is L['inds'][0] else 0
                    else:
                        o['why'] = why
                inds.append(o)
            q['inds'] = inds
            for key in ('w', 'ci', 'p7', 'p91', 'p92', 'p93', 'p95', 'p96'):
                if L.get(key): q[key] = compact_lines(L[key])
            if L.get('cc'): q['cc'] = L['cc']
            if L.get('ca'): q['ca'] = L['ca']
            ks = combo_keys(p, L.get('s'))
            if ks: q['ck'] = ks
            # 外用だけ：適用上の注意（部位の照合に使う）
            if p.get('f') != '内服' and L.get('p14'): q['p14'] = compact_lines(L['p14'])
        # 重複の判定に使う成分名と同効薬グループ（dup_groups.py）
        du = DG.dup_info(q)
        if du['k'] or du['g']: q['dup'] = du
        SP.append(q)

    syohou = {'built': built, 'commit': commit, 'H': base['H'], 'TOK': base['TOK'], 'P': SP,
              'HAI': base['HAI'], 'INH': base['INH'], 'DM': base['DM'],
              'DUP': {'g': {g[0]: g[1] for g in DG.GROUPS}, 'x': [[c[1], c[2]] for c in DG.CROSS]}}

    # ---------- 資料まとめ用：今の docs/data.json と同じ形＋小児散剤の承認データ
    shiryo = dict(base)
    shiryo['built'] = built; shiryo['commit'] = commit
    # 小児散剤：公開データ（第3-2節の項目だけ）は別ファイルのまま置き、タブを開いたときだけ読む。data.json には品目数と、採用薬に当たる YJ コードだけ入れる。
    W = os.path.join(ROOT, '小児散剤')
    PEDS_FILES = [(os.path.join(W, 'approved', 'shouni_data.json'), 'shouni_data.json'),
                  (os.path.join(W, 'app', 'calc.js'), 'shouni_calc.js'),
                  (os.path.join(W, 'app', 'shouni.js'), 'shouni.js')]
    peds = None
    if all(os.path.exists(s) for s, _ in PEDS_FILES):
        try:
            pr = json.load(open(PEDS_FILES[0][0], encoding='utf-8'))['products']
            # 「薬から引く」の1枚に小児用量の計算を出すため、採用薬（P）にある YJ コードだけを入れる
            pyj = {q.get('yj') for q in shiryo['P']}
            peds = {'products': len(pr), 'yj': sorted({x['yj_code'] for x in pr if x.get('yj_code') in pyj})}
        except Exception as e:
            print('小児散剤 shouni_data.json を読めない：', e)
    shiryo['PEDS'] = peds

    # AG（オーソライズドジェネリック）一覧：AG一覧/ag_list.json。採用しているAGは、採用薬の名前で「薬から引く」の1枚につなぐ。
    agp = os.path.join(ROOT, 'AG一覧', 'ag_list.json')
    if os.path.exists(agp):
        ag = json.load(open(agp, encoding='utf-8'))
        byname = {nfkc(q['n']): k for k, q in enumerate(shiryo['P'])}
        AG, miss = [], []
        for it in ag['items']:
            o = {k: it[k] for k in ('ag', 'ya', 'sen', 'head', 'adopted', 'sen_adopted', 'new', 'note') if k in it}
            pi = [byname[nfkc(n)] for n in it.get('adopted_names', []) if nfkc(n) in byname]
            if pi: o['pi'] = pi
            elif it.get('adopted'): miss.append(it['ag'])
            AG.append(o)
        shiryo['AG'] = {'asof': ag['asof'], 'items': AG}
        print(f'AG一覧 {len(AG)} 品目（採用 {sum(1 for x in AG if x["adopted"])}）', '採用薬につながらないもの:', miss)

    # 加算対象薬リスト：加算対象薬/kasan_list.json（元はGoogleスプレッドシート。make_kasan_json.py で作る）。
    # 加算1（h）・加算3イ（r）・減薬候補（g）・自家製剤（j）を、採用薬の名前（加算1はYJコードも）で「薬から引く」の1枚につなぐ。
    # 「アルプラゾラム、ロラゼパム… 等」「ヘパリン類似物質（全規格）」のようなまとめ書きの行は、成分名で当たる薬にもつなぐ。
    kap = os.path.join(ROOT, '加算対象薬', 'kasan_list.json')
    if os.path.exists(kap):
        ka = json.load(open(kap, encoding='utf-8'))
        byname = {nfkc(q['n']): k for k, q in enumerate(shiryo['P'])}
        byyj = {}
        for k, q in enumerate(shiryo['P']):
            if q.get('yj'): byyj.setdefault(q['yj'], []).append(k)
        KA = {'converted': ka.get('converted', ''), 'rules': ka.get('rules', [])}
        for key in ('h', 'r', 'g', 'j'):
            items, miss, groups = [], [], []
            for it in ka[key]:
                o = {k: v for k, v in it.items() if k != 'yj'}
                k0 = byname.get(nfkc(it['n']))
                pi = [k0] if k0 is not None else list(byyj.get(it.get('yj'), []))
                if pi: o['pi'] = pi
                elif '、' in it['n'] or '全規格' in it['n']: groups.append(o)
                else: miss.append(it['n'])
                items.append(o)
            took = {i for o in items for i in o.get('pi', [])}
            for o in groups:
                toks = [re.sub(r'（.*?）|等', '', t).strip() for t in re.split('、', o['n'])]
                pi = [k for k, q in enumerate(shiryo['P']) if k not in took and any(t and (nfkc(q['n']).startswith(nfkc(t)) or nfkc(t) in nfkc(q.get('gn', ''))) for t in toks)]
                if pi: o['pi'] = pi
                else: miss.append(o['n'])
            KA[key] = items
            print(f'加算対象薬 {key}: {len(items)} 行', 'つながらないもの:', miss)
        KA['y'] = ka.get('y', [])  # 薬学的有害事象等防止加算の見本例（薬ごとの表ではないのでつながない）
        shiryo['KA'] = KA

    # 腎機能低下時の投与量一覧：腎機能/renal_list.json（学会の一覧 第39版・薬剤性腎障害GL2016 付表2 から採用薬分を書き写したもの）。
    # 当たった採用薬は、名前で「薬から引く」の1枚につなぐ。
    rnp = os.path.join(ROOT, '腎機能', 'renal_list.json')
    if os.path.exists(rnp):
        rn = json.load(open(rnp, encoding='utf-8'))
        byname = {nfkc(q['n']): k for k, q in enumerate(shiryo['P'])}
        RN, miss = [], []
        for it in rn['items']:
            o = {k: v for k, v in it.items() if k != 'adopted_names'}
            o['pi'] = [byname[nfkc(n)] for n in it['adopted_names'] if nfkc(n) in byname]
            miss += [n for n in it['adopted_names'] if nfkc(n) not in byname]
            if o['pi']: RN.append(o)
        shiryo['RN'] = {'sources': rn['sources'], 'items': RN}
        print(f'腎機能 {len(RN)} 行', '採用薬につながらないもの:', sorted(set(miss)))

    # 一包化・粉砕の可否：一包化粉砕/ippoka_list.json（採用薬の内服分。電子添文XMLの記載から区分したもの）。
    # 名前で「薬から引く」の1枚につなぐ。
    ipp = os.path.join(ROOT, '一包化粉砕', 'ippoka_list.json')
    if os.path.exists(ipp):
        ipl = json.load(open(ipp, encoding='utf-8'))
        byname = {nfkc(q['n']): k for k, q in enumerate(shiryo['P'])}
        IP, miss = [], []
        for it in ipl['items']:
            o = {k: v for k, v in it.items() if k not in ('adopted_names', 'n', 'yj')}
            o['pi'] = [byname[nfkc(n)] for n in it['adopted_names'] if nfkc(n) in byname]
            miss += [n for n in it['adopted_names'] if nfkc(n) not in byname]
            if o['pi']: IP.append(o)
        shiryo['IP'] = {'made': ipl.get('made', ''), 'note': ipl.get('note', ''), 'items': IP}
        print(f'一包化・粉砕 {len(IP)} 品目', '採用薬につながらないもの:', sorted(set(miss)))

    # ---------- 出力
    for app, data in (('syohou-check-list', syohou), ('shiryo-matome', shiryo)):
        out = os.path.join(DIST, app)
        if os.path.isdir(out): shutil.rmtree(out)
        shutil.copytree(os.path.join(APPS, app), out)
        shutil.copy(os.path.join(APPS, 'shared', 'common.css'), os.path.join(out, 'common.css'))
        shutil.copy(os.path.join(APPS, 'shared', 'common.js'), os.path.join(out, 'common.js'))
        if app == 'syohou-check-list':
            # 併用注意（10.2）は量が多いので ca.json に分け、画面が開いてから読む（app.js が P[].ca に戻す）
            ca = {q['yj']: q.pop('ca') for q in data['P'] if q.get('ca') and q.get('yj')}
            with open(os.path.join(out, 'ca.json'), 'w', encoding='utf-8') as f:
                json.dump(ca, f, ensure_ascii=False, separators=(',', ':'))
        with open(os.path.join(out, 'data.json'), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
        # 古いファイルが残って食い違わないよう、読み込むファイルに版を付ける
        v = (commit or built).replace(' ', '').replace(':', '')
        for fn in ('index.html', 'app.js'):
            fp = os.path.join(out, fn)
            if not os.path.exists(fp): continue
            t = open(fp, encoding='utf-8').read()
            for a in ('common.css', 'common.js', 'app.js', 'calendar.css', 'calendar.js', 'ca.json', 'shouni_calc.js', 'shouni.js'):
                t = t.replace(f'"{a}"', f'"{a}?v={v}"')
            t = t.replace('fetch("data.json")', f'fetch("data.json?v={v}")')
            open(fp, 'w', encoding='utf-8').write(t)
        if app == 'shiryo-matome' and peds:
            for s, d in PEDS_FILES:
                shutil.copy(s, os.path.join(out, d))
            # 添付文書ボタンのリンク：資料まとめがすでに使っている各品目の URL（用法早見表の判定結果 CSV の URL 列。
            # PMDA の医薬品詳細ページ）を YJコードで付ける。ビルド中に外部サイトへアクセスはしない。
            sdp = os.path.join(out, 'shouni_data.json')
            sd = json.load(open(sdp, encoding='utf-8'))
            urls = {q.get('yj'): q.get('url') for q in shiryo['P'] if q.get('yj') and q.get('url')}
            nurl = 0
            for sp_ in sd['products']:
                u = urls.get(sp_['yj_code'])
                if u and re.fullmatch(r'https://www\.pmda\.go\.jp/PmdaSearch/iyakuDetail/[0-9A-Za-z_]+', u):
                    sp_['url'] = u; nurl += 1
            with open(sdp, 'w', encoding='utf-8') as f_:
                json.dump(sd, f_, ensure_ascii=False, separators=(',', ':'))
            print(f'小児散剤 添付文書リンク {nurl}/{len(sd["products"])} 品目')
            sp = os.path.join(out, 'shouni.js')
            st = open(sp, encoding='utf-8').read()
            assert "fetch('shouni_data.json'" in st
            open(sp, 'w', encoding='utf-8').write(st.replace("fetch('shouni_data.json'", f"fetch('shouni_data.json?v={v}'"))
        open(os.path.join(out, '.nojekyll'), 'w').close()
        if app == 'shiryo-matome':  # 検索エンジンに載せない（小児散剤/CLAUDE.md 第3-2節。ページの meta noindex と両方）
            open(os.path.join(out, 'robots.txt'), 'w').write('User-agent: *\nDisallow: /\n')
        print(app, 'data.json', round(os.path.getsize(os.path.join(out, 'data.json')) / 1e6, 2), 'MB')
    print('stats', stats, 'unmatched', unmatched, '小児散剤', f"{peds['products']} 品目" if peds else 'なし')


if __name__ == '__main__':
    main()
