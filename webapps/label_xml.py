
"""電子添文XML（特殊条件/input/pmda_xml/）から、処方チェックに使う項目を読み出す。

- 警告・禁忌・効能・用法及び用量・用法及び用量に関連する注意・9.1〜9.3・9.5・9.6・組成（1単位あたりの含量）を、行のリストにする。
- 用法及び用量は効能ごと（〈 〉の見出し）に分け、成人の文から 1回量・1日量・1日の回数・上限・適宜増減 を読む（dose_rule）。
  読めた数字だけを使い、確信が持てない書き方は rule を None にして「照合しない（文を出す）」にする。数字を推測で補わない。
build_apps.py から使う。単体で  python webapps/label_xml.py YJコード  と打つと、その薬の読み取り結果を表示する。
"""
import glob, os, re, sys, unicodedata, xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XML_DIR = os.path.join(ROOT, '特殊条件', 'input', 'pmda_xml')
NS = '{http://info.pmda.go.jp/namespace/prescription_drugs/package_insert/1.0}'
XL = '{http://www.w3.org/XML/1998/namespace}lang'
tag = lambda e: e.tag.replace(NS, '') if isinstance(e.tag, str) else '?'


def norm(s):
    """数字の照合用：全角→半角、桁区切りのカンマを外す、～を ~ に。"""
    s = unicodedata.normalize('NFKC', s or '')
    s = re.sub(r'(?<=\d),(?=\d{3})', '', s)
    s = s.replace('〜', '~').replace('～', '~').replace('－', '-')
    return s


def text(e):
    out = [e.text or '']
    for c in e:
        if c.tag is ET.PI:
            out.append('\n' if 'enter' in (c.text or '') else '')
        elif tag(c) == 'InlineGraphic':
            out.append('［図］')
        elif tag(c) == 'Sup':
            out.append(''.join(c.itertext()))
        elif tag(c) == 'Sub':
            out.append(''.join(c.itertext()))
        else:
            out.append(text(c))
        out.append(c.tail or '')
    return ''.join(out)


def lines(e, depth=0, out=None):
    """要素を [深さ, 文] の行にする。表は ['|', [セル...]] の行にする。"""
    if out is None: out = []
    if e is None: return out
    t = tag(e)
    if t == 'SimpTblRow':
        cells = [' '.join(text(l).strip() for l in cell.iter(f'{NS}Lang')).replace('\n', ' ') for cell in e.findall(f'{NS}SimpTblCell')]
        out.append([depth, '|', cells]); return out
    if t == 'Lang':
        if e.get(XL, 'ja') == 'ja':
            s = re.sub(r'[,\s]+$', '', text(e).strip()).replace('\n', ' ')
            s = re.sub(r'\s{2,}', ' ', s)
            if s: out.append([depth, s])
        return out
    for c in e:
        if c.tag is ET.PI: continue
        lines(c, depth + (1 if t in ('Item',) else 0), out)
    return out


def find(r, path):
    return r.find(NS + path.replace('/', '/' + NS))


# ---------- 用法及び用量の読み取り
UNIT = r'(mg|μg|µg|g|mL|錠|カプセル|包|滴|単位|個|枚|本)'
NUM = r'(\d+(?:\.\d+)?)'
RNG = NUM + r'(?:\s*' + UNIT + r'?\s*~\s*' + NUM + r')?\s*' + UNIT
KID = re.compile(r'小児|幼児|乳児|新生児|体重1\s*kg|/kg|mg/kg|kgあたり|歳未満|歳以上の小児|歳の小児')


def _num(x):
    v = float(x)
    return int(v) if v == int(v) else v


def _unit(u):
    return {'µg': 'μg'}.get(u, u)


def adult_text(block):
    """効能1つ分の文から、成人に当てはまる文だけをつなぐ。小児の見出し（「小児：」「〔小児〕」「体重15kg以上…の患者」）の下は外す。"""
    kid = False
    keep = []
    for raw in norm(block).split('\n'):
        ln = raw.strip()
        if not ln: continue
        head = re.match(r'^[〔\[(（<]?\s*(成人|小児|幼児|乳児|新生児)[^〕\])）>:：]{0,12}[〕\])）>:：]', ln)
        if head:
            kid = head.group(1) != '成人'
            ln = ln[head.end():].strip()
            if not ln: continue
        elif '。' not in ln and len(ln) < 50 and not re.search(r'\d\s*(mg|g|mL|錠|カプセル|μg)', ln):
            kid = bool(KID.search(ln) or re.search(r'体重|小児期', ln)); continue
        if kid: continue
        for x in re.split(r'[。]|／', ln):
            x = x.strip()
            if not x: continue
            if '成人' in x or not KID.search(x): keep.append(x)
    return '。'.join(keep)


def dose_rule(block):
    """1つの効能の用法及び用量の文から照合の規則を作る。読めなければ None。
    返す形：{u: 単位, base: 'ing'(成分量)/'prod'(製剤量), per:[下,上]|None, day:[下,上]|None, max: 1日の上限|None, pmax: 1回の上限|None,
             times:[1日の回数...]|None, ingn: 「〇〇として」の名前, adj: 適宜増減, ton: 頓用}
    同じ効能の中の開始量・維持量・増量後の量はすべて範囲に含める（範囲の下端〜上端）。"""
    a = adult_text(block)
    if not a: return None
    a = re.sub(r'第\d+日目?', '', a)
    pers, days, times, maxes, permax, ext = [], [], set(), [], [], []
    rng = lambda m, i: (_num(m.group(i)), _num(m.group(i + 2) or m.group(i)), _unit(m.group(i + 3)))
    # 1日の上限
    for pat in (r'1日(?:の)?(?:最高|最大)(?:投与)?量?(?:は|を|として|が)?[^0-9。]{0,20}?' + NUM + r'\s*' + UNIT,
                r'(?:最高|最大)(?:投与)?量?(?:は|を)?1日(?:量)?(?:は|として)?' + NUM + r'\s*' + UNIT,
                r'(?:最高|最大)1日量(?:は|として)?' + NUM + r'\s*' + UNIT,
                r'1日(?:総量|量|投与量)?(?:として|は)?[^0-9。]{0,20}?' + NUM + r'\s*' + UNIT + r'(?:を限度|まで(?:とする)|を超えない|を上限)'):
        for m in re.finditer(pat, a): maxes.append((_num(m.group(1)), _unit(m.group(2))))
    for m in re.finditer(r'1回(?:の)?(?:最高|最大)(?:投与)?量?(?:は|を|として)?[^0-9。]{0,20}?' + NUM + r'\s*' + UNIT, a):
        permax.append((_num(m.group(1)), _unit(m.group(2))))
    # 1日X回 Y mg（1日1回5mg）
    for m in re.finditer(r'1日' + NUM + r'(?:~' + NUM + r')?回[、,]?(?:[^0-9。]{0,12}?)(?<![日\d])' + RNG + r'(?!/)', a):
        if re.match(r'\s*(を限度|を超えない|まで)', a[m.end():]): continue
        pers.append(rng(m, 3))
        times.update(range(int(float(m.group(1))), int(float(m.group(2) or m.group(1))) + 1))
    # Y mg を1日X回（75mgを1日1回、500mgの1日1回）
    for m in re.finditer(RNG + r'(?:を|の)?1日' + NUM + r'(?:~' + NUM + r')?回', a):
        pre = a[max(0, m.start() - 7):m.start()]
        if re.search(r'1日(量|総量|投与量)?(として|は)?\s*$', pre) or re.search(r'1回(量)?(として)?\s*$', pre): 
            times.update(range(int(float(m.group(5))), int(float(m.group(6) or m.group(5))) + 1)); continue
        pers.append(rng(m, 1))
        times.update(range(int(float(m.group(5))), int(float(m.group(6) or m.group(5))) + 1))
    # 1回量
    for m in re.finditer(r'1回(?:量)?(?:として|あたり)?[^0-9。回]{0,20}?' + RNG + r'(?!/)', a):
        if re.search(r'最高|最大', a[m.start():m.end()]): continue
        if re.match(r'\s*(を限度|を超えない|以下)', a[m.end():]): continue
        pers.append(rng(m, 1))
    # 1日量
    for m in re.finditer(r'1日(?:量)?(?:として)?(?![0-9.]+\s*(?:~\s*[0-9.]+\s*)?回)(?![目])(?:[^0-9。回]{0,20}?)' + RNG + r'(?!/)', a):
        ctx = a[max(0, m.start() - 8):m.end()]
        if re.search(r'最高|最大|総量|限度', ctx): continue
        if re.match(r'\s*(を限度|を超えない|を上限|まで(?:とする)|以下)', a[m.end():]): continue
        days.append(rng(m, 1))
    # 「100mgまで増量できる」：上端を広げる（1回か1日かは前の文に合わせる）
    for m in re.finditer(NUM + r'\s*' + UNIT + r'(?:まで|に)増量', a):
        ext.append((_num(m.group(1)), _unit(m.group(2))))
    for m in re.finditer(r'1日' + NUM + r'(?:\s*~\s*' + NUM + r')?回', a):
        times.update(range(int(float(m.group(1))), int(float(m.group(2) or m.group(1))) + 1))
    for m in re.finditer(r'(\d)(?:\s*~\s*(\d))?回に分(?:割|け)', a):
        times.update(range(int(m.group(1)), int(m.group(2) or m.group(1)) + 1))
    if re.search(r'朝夕', a) and not times: times.add(2)
    if re.search(r'毎食(後|前|直前|直後)', a) and not times: times.add(3)
    ton = bool(re.search(r'頓用|頓服|発作時|疼痛時|必要時|服用は1回', a))
    if not (pers or days): return None
    us = {x[-1] for x in pers + days} | {x[1] for x in maxes + permax + ext}
    if len(us) != 1: return {'unread': '単位が混ざっている'}
    u = us.pop()
    if u in ('錠', 'カプセル', '包', '滴', '個', '枚', '本'): base = 'prod'
    elif re.search(r'本剤|製剤として', a) and not re.search(r'(?<!本剤)(?<!製剤)として', a): base = 'prod'
    elif 'として' in a: base = 'ing'
    else: base = 'prod' if u in ('g', 'mL') else 'ing'
    per = [min(x[0] for x in pers), max(x[1] for x in pers)] if pers else None
    day = [min(x[0] for x in days), max(x[1] for x in days)] if days else None
    if ext:
        e = max(x[0] for x in ext)
        if day and (not per or e > per[1] * max(times or [1])): day[1] = max(day[1], e)
        elif per: per[1] = max(per[1], e)
        elif day: day[1] = max(day[1], e)
    mx = max(x[0] for x in maxes) if maxes else None
    pmx = max(x[0] for x in permax) if permax else None
    mi = re.search(r'([^\s\d、。,()（）]{2,40}?)として', a)
    ingn = ''
    if mi and not re.search(r'本剤|製剤', mi.group(1)):
        ingn = re.sub(r'^.*(?:成人には|成人に対し|成人に|成人は|成人|通常|には|に対し)', '', mi.group(1))
        ingn = _clean_name(re.sub(r'^(は|に|、)', '', ingn))
    return {'u': u, 'base': base, 'per': per, 'day': day, 'max': mx, 'pmax': pmx, 'times': sorted(times) or None,
            'ingn': ingn, 'adj': bool(re.search(r'適宜(増減|増量)', a)), 'ton': ton}


def blocks(dose_lines, ind_lines):
    """用法及び用量の行を効能ごとに分ける。[(効能名, 文)]
    〈 〉・＜ ＞・【 】の見出しで分ける。「効能又は効果 | 用法及び用量」の表は行ごとに分ける。"""
    out, cur, name = [], [], None
    tbl = False
    for ln in dose_lines:
        if ln[1] == '|':
            cells = ln[2]
            if len(cells) == 2 and re.search(r'効能', cells[0]) and re.search(r'用法', cells[1]):
                tbl = True; continue
            if tbl and len(cells) == 2 and cells[0] and cells[1]:
                if cur or name: out.append((name, '\n'.join(cur)))
                name, cur = cells[0][:80], [cells[1]]
                continue
            cur.append(' | '.join(cells)); continue
        tbl = False
        s = ln[1]
        m = re.match(r'^[〈<＜【]([^〉>＞】]+)[〉>＞】]$', unicodedata.normalize('NFKC', s.strip()))
        if m and not re.match(r'^(成人|小児|\d+mg錠|OD錠)', m.group(1)) or (m and len(out) + len(cur) > 0 and name is not None and False):
            if cur or name: out.append((name, '\n'.join(cur)))
            name, cur = m.group(1), []
        else:
            cur.append(s)
    if cur or name: out.append((name, '\n'.join(cur)))
    out = [(n, t) for n, t in out if t.strip() or n]
    if len(out) >= 1 and out[0][0] is None and not out[0][1].strip(): out = out[1:]
    if len(out) == 1 and out[0][0] is None:
        inds = [l[1] for l in ind_lines if l[1] != '|' and l[0] == 0]
        nm = inds[0] if len(inds) == 1 else ('効能共通' if inds else '用法・用量')
        out = [(nm, out[0][1])]
    return [(n or '効能共通', t) for n, t in out]


def _clean_name(n):
    n = re.sub(r'1\s*(錠|カプセル|包|g|mL|丸|枚|個|本|管|瓶|袋)\s*(中|あたり|当たり)[、:：に]?', '', norm(n or '').strip())
    n = re.sub(r'[(（]\s*日局\s*[)）]', '', n)
    n = re.sub(r'^(日本薬局方|日局|局)\s*', '', n.strip())
    n = re.sub(r'[…\s]+$', '', n)
    return re.sub(r'\s+', '', n)


def strength(r, brand_id):
    """その商品の組成：表示用の文 t、1単位（per：錠・g・mL など）、成分ごとの量 a=[{n:成分名, v:量, u:単位}]。
    「〇〇として N mg」は〇〇の名前で別に持つ（用法の「〇〇として」と名前で合わせる）。"""
    comp = None
    for c in r.iter(NS + 'CompositionForBrand'):
        if c.get('ref') == brand_id: comp = c; break
    if comp is None: return None
    parts = []
    for e in comp.iter(NS + 'ContainedAmount'):
        ls = [text(x).strip().replace('\n', ' ') for x in e.iter(NS + 'Lang') if x.get(XL, 'ja') == 'ja']
        ls = [x for x in ls if x]
        if not ls: continue
        # 名前の要素と量の要素に分ける（量の文字で始まる要素からを量の側に）
        k = next((i for i, x in enumerate(ls) if re.match(r'^[\d.,]+\s*(mg|μg|µg|g|単位)', norm(x))), len(ls))
        parts.append((' '.join(ls[:k]), ' '.join(ls[k:])))
    parts = [p for p in parts if p[0] or p[1]]
    if not parts: return None
    t = ' ／ '.join(re.sub(r'\s{2,}', ' ', (a + ' ' + b).strip()) for a, b in parts)
    out = {'t': t[:240]}
    j = norm(' '.join(a + ' ' + b for a, b in parts))
    m = re.search(r'1\s*(錠|カプセル|包|g|mL|丸|枚|個|本|管|瓶|袋)\s*(?:中|あたり|当たり)', j)
    if m: out['per'] = m.group(1)
    am = []
    for nm, va in parts:
        x = norm(nm + ' ' + va)
        x = re.sub(r'1\s*(錠|カプセル|包|g|mL|丸|枚|個|本|管|瓶|袋)\s*(?:中|あたり|当たり)[、:：に]?', ' ', x)
        for mm in re.finditer(r'([^\s\d（）()／:：、。]+?)?\s*として\s*(\d+(?:\.\d+)?)\s*(mg|μg|µg|g|単位)', x):
            am.append({'n': _clean_name(mm.group(1) or ''), 'v': _num(mm.group(2)), 'u': _unit(mm.group(3)), 'as': 1})
        x2 = re.sub(r'([^\s\d（）()／:：、。]+?)?\s*として\s*\d+(?:\.\d+)?\s*(mg|μg|µg|g|単位)', ' ', x)
        for mm in re.finditer(r'([^\d（）()／:：、。]*?)\s*(\d+(?:\.\d+)?)\s*(mg|μg|µg|g|単位)(?!\s*/)', x2):
            nmx = _clean_name(re.sub(r'(を含有する|を含む|含有)', '', mm.group(1) or '')) or _clean_name(nm)
            am.append({'n': nmx, 'v': _num(mm.group(2)), 'u': _unit(mm.group(3))})
    am = [a for a in am if a['n'] or len(am) == 1]
    if am: out['a'] = am[:6]
    return out


FORM_UNIT = [(r'カプセル', 'カプセル'), (r'錠', '錠'), (r'丸', '丸'), (r'(散|顆粒|細粒|ドライシロップ|DS|末)', 'g'),
             (r'(シロップ|内用液|液|エリキシル)', 'mL'), (r'ゼリー', '個')]


def rx_unit(name, s):
    """処方で数える単位（錠・カプセル・g・mL…）。組成の「1錠中」を優先し、なければ薬品名から。"""
    if s and s.get('per') in ('錠', 'カプセル', 'g', 'mL', '丸', '包', '個'): return s['per']
    n = norm(name)
    for pat, u in FORM_UNIT:
        if re.search(pat, n): return u
    return None


def factor(rule, s, name):
    """処方の1単位（1錠・1g…）が、添付文書の単位でいくつに当たるか。分からなければ (None, 理由)。"""
    ru = rx_unit(name, s)
    if not rule or not ru: return None, '処方の単位が分からない'
    u = rule['u']
    if rule['base'] == 'prod' or (u == ru and ru not in ('g', 'mL')):
        if u == ru: return 1, ''
        return None, f'添付文書は{u}、処方は{ru}'
    # 成分量で書かれた g・mL（例：セファレキシンとして1日1g）は、製剤の g・mL とは違うので組成から求める
    am = (s or {}).get('a') or []
    if (s or {}).get('per') and s['per'] != ru: return None, '組成の単位が処方と違う'
    cand = am
    if rule.get('ingn'):
        k = rule['ingn']
        cand = [a for a in am if a['n'] == k] or [a for a in am if a['n'] and (a['n'] in k or k in a['n'])]
        if not cand:
            base = re.sub(r'(塩酸塩|水和物|ナトリウム|カルシウム|カリウム|マレイン酸塩|メシル酸塩|酒石酸塩|臭化物|ベシル酸塩|硫酸塩|酢酸エステル|エステル)+$', '', k)
            cand = [a for a in am if a['n'] and base and (base in a['n'] or a['n'] in base)]
    if len({(a['v'], a['u']) for a in cand}) > 1:
        asx = [a for a in cand if a.get('as')]
        if len({(a['v'], a['u']) for a in asx}) == 1: cand = asx
    vs = {(a['v'], a['u']) for a in cand}
    if len(vs) != 1: return None, '含量を1つに決められない'
    v, vu = vs.pop()
    conv = {('mg', 'mg'): 1, ('g', 'mg'): 1000, ('μg', 'mg'): 0.001, ('mg', 'g'): 0.001, ('g', 'g'): 1, ('μg', 'μg'): 1, ('mg', 'μg'): 1000, ('単位', '単位'): 1}
    c = conv.get((vu, u))
    if c is None: return None, f'含量の単位{vu}と用量の単位{u}が合わない'
    return v * c, ''


SEC = [('w', 'Warnings'), ('ci', 'ContraIndications'), ('ind', 'IndicationsOrEfficacy'), ('dose', 'InfoDoseAdmin'),
       ('p7', 'InfoPrecautionsDosage'), ('p91', 'UseInSpecificPopulations/UseInPatientsWithComplicationsOrHistoryOfDiseasesEtc'),
       ('p92', 'UseInSpecificPopulations/PatientsWithRenalImpairment'), ('p93', 'UseInSpecificPopulations/PatientsWithHepaticImpairment'),
       ('p95', 'UseInSpecificPopulations/UseInPregnant'), ('p96', 'UseInSpecificPopulations/UseInNursing'),
       ('p14', 'PrecautionsForApplication')]


def combos(r, tag='ContraIndicatedCombinations'):
    """併用禁忌（10.1）・併用注意（10.2）の表：[{n: 薬剤名等, s: 臨床症状・措置方法, m: 機序・危険因子}]"""
    out = []
    sec = r.find(f'.//{NS}{tag}')
    if sec is None: return out
    def tx(e):
        if e is None: return ''
        ls = [text(x).strip() for x in e.iter(NS + 'Lang') if x.get(XL, 'ja') == 'ja']
        t = '\n'.join(x for x in ls if x)
        t = re.sub(r'[ \t\u3000]+', ' ', t)
        return re.sub(r'\n{2,}', '\n', t).strip()
    for d in sec.iter(NS + 'Drug'):
        n = tx(d.find(NS + 'DrugName'))
        if not n: continue
        out.append({'n': n[:1500], 's': tx(d.find(NS + 'ClinSymptomsAndMeasures'))[:400], 'm': tx(d.find(NS + 'MechanismAndRiskFactors'))[:300]})
    return out


def read_all():
    """YJコード -> 読み取り結果"""
    res = {}
    for f in sorted(glob.glob(os.path.join(XML_DIR, '*', '*.xml'))):
        r = ET.parse(f, parser=ET.XMLParser(target=ET.TreeBuilder(insert_pis=True))).getroot()
        rev = r.findtext(f'{NS}DateOfPreparationOrRevision/{NS}PreparationOrRevision[@id="今回"]/{NS}YearMonth') or ''
        sec = {k: lines(find(r, p)) for k, p in SEC}
        dose_blocks = blocks(sec['dose'], sec['ind'])
        inds = [{'n': n, 't': t, 'r': dose_rule(t)} for n, t in dose_blocks]
        common = {k: v for k, v in sec.items() if k not in ('dose', 'ind') and v}
        cc = combos(r)
        if cc: common['cc'] = cc
        ca = combos(r, 'PrecautionsForCombinations')
        if ca: common['ca'] = ca
        rel = os.path.relpath(f, ROOT)
        for b in r.iter(NS + 'DetailBrandName'):
            yj = b.findtext(f'{NS}BrandCode/{NS}YJCode')
            if not yj or yj in res: continue
            res[yj] = {'rev': rev, 'xml': rel, 'inds': inds, 's': strength(r, b.get('id')), **common}
    return res


if __name__ == '__main__':
    import json
    R = read_all()
    for yj in sys.argv[1:]:
        print(json.dumps(R.get(yj), ensure_ascii=False, indent=1))
