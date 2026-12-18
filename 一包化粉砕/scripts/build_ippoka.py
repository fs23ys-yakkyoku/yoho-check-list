"""採用薬（内服）の一包化・粉砕の可否を、電子添文XMLの記載だけで判定して ippoka_list.json に書く。

使い方（リポジトリの直下で）:
  python 一包化粉砕/scripts/extract.py 一包化粉砕/work/extract.json
  python 一包化粉砕/scripts/build_ippoka.py 一包化粉砕/work/extract.json 一包化粉砕/ippoka_list.json

決まり
- 根拠は添付文書XMLの記載だけ。薬剤名の語感や記憶で埋めない。インタビューフォーム（無包装での安定性・苦味など）は見ていない。
- 判定には、必ずその根拠になった原文（欄の名前つき）を付ける。
- 「PTP包装の薬剤はPTPシートから取り出して服用するよう指導すること…誤飲…」の定型文は、一包化の判断に使わない。
- 剤形（徐放・腸溶・舌下・軟カプセル）は、販売名・一般的名称・薬効分類名・性状の記載から拾う。
  「CR」「LA」などの略号だけでは判定しない。
"""
import json, os, re, sys, unicodedata

# ---------- 文の下ごしらえ
BOILER = re.compile(r'PTPシートから取り出して服用|誤飲|縦隔洞炎')


def sentences(line):
    return [s + '。' for s in re.split(r'。', line) if s.strip()]


def clean(line, name=''):
    """定型文（PTPの誤飲）の文と、別の剤形を主語にした文を外した残り"""
    return ''.join(s for s in sentences(line) if not BOILER.search(s) and sentence_applies(s, name)).strip()


def strip_maker(n):
    return re.sub(r'「[^」]*」', '', n)


# ---------- 剤形・規格ごとの見出し（〈錠〉〈細粒〉〈錠4mg〉など）と、「細粒は…」で始まる文の振り分け
FORMS = ['粒状錠', 'OD錠', '徐放錠', '舌下錠', '錠剤', '錠', 'ドライシロップ', 'シロップ', '内用懸濁液', '内用液', 'エリキシル',
         '細粒', '顆粒', '散剤', '散', '末', '硬カプセル', '軟カプセル', 'カプセル', 'ゼリー']
SPECIAL_TAB = ['粒状錠', 'OD錠', '徐放錠', '舌下錠']


def nz(s):
    return unicodedata.normalize('NFKC', s or '').replace(' ', '')


def part_applies(part, name):
    """見出しの1項目（例：「錠4mg」「OD錠」「ワーファリン顆粒」）が、採用品（name）に当たるか。分からないときは当たるとする。"""
    part = nz(part)
    if '共通' in part and not re.search(r'錠|散|粒|カプセル|シロップ|液', part.replace('共通', '')): return True
    nm = nz(strip_maker(name))
    form = next((f for f in FORMS if f in part), None)
    ok = True
    if form:
        f = {'錠剤': '錠', '散剤': '散', '硬カプセル': 'カプセル', '軟カプセル': 'カプセル'}.get(form, form)
        if f not in nm: ok = False
        elif form == '錠' and any(t in nm for t in SPECIAL_TAB) and not any(t in part for t in SPECIAL_TAB): ok = False
        elif f == 'シロップ' and 'ドライシロップ' in nm and 'ドライ' not in part: ok = False
        elif f == '内用液' and '内用懸濁液' in nm: ok = False
    for num in re.findall(r'\d+(?:\.\d+)?(?:mg|μg|%|g|mL)', part):
        if not re.search(r'(?<![\d.])' + re.escape(num), nm): ok = False
    return ok


def head_applies(head, name):
    m = re.search(r'[〈＜<](.+?)[〉＞>]', head)
    if not m: return True
    parts = re.split(r'[、,]|及び', m.group(1))
    return any(part_applies(p, name) for p in parts if p.strip())


def sentence_applies(s, name):
    """「細粒は…」「錠PTPシートは…」のように剤形を主語にした文は、その剤形の採用品にだけ当てる"""
    m = re.match(r'\s*(' + '|'.join(FORMS) + r')(剤)?(は|の|PTP|バラ|、)', nz(s))
    return True if not m else part_applies(m.group(1), name)


# ---------- 一包化
IP_COMBO = re.compile(r'(と|との)(一包化|調剤（一包化）|配合)|配合(は|を)避け|と配合しない')
IP_NG = re.compile(r'一包化調剤を避け|一包化(は|を)避け|一包化に適さない|分包しない|分包を避け|分包から取り出して調剤しない')
IP_SHEET = re.compile(r'(PTP|シート|包装)[^。]{0,6}(のまま|の状態で)(保存|調剤)|SP包装のまま調剤')
IP_COND = re.compile(r'分包(後|した場合|する場合|の場合|品を|して(投与|投薬))|無包装(状態|又は分包)|自動分包機|取り出(して|した後|し後)[^。]*(保存|避け)|取り出しの?後|からの取り出し後|一包化が必要な場合|取り出し無包装')
REF = re.compile(r'湿|光|遮光|高温|冷所')


def ippo(lines, name):
    """lines: [(欄名, 原文)] → (判定, 理由, 根拠の原文, 参考の原文)"""
    ng, sheet, cond, combo, ref = [], [], [], [], []
    for sec, raw in lines:
        t = clean(raw, name)
        if not t: continue
        if '一包化' in t or '分包' in t or '配合' in t:
            if IP_COMBO.search(t) and re.search(r'避け|しない|ないこと|注意すること', t):
                combo.append((sec, raw)); continue
            if '一包化に適さない' in t and 'ただし' in t:
                cond.append((sec, raw)); continue
            if IP_NG.search(t):
                ng.append((sec, raw)); continue
        if '直前' in t and '取り出' in t and re.search(r'PTP|シート|ブリスター|容器', t):
            sheet.append((sec, raw)); continue
        if IP_SHEET.search(t):
            sheet.append((sec, raw)); continue
        if IP_COND.search(t):
            cond.append((sec, raw)); continue
        if REF.search(t) and re.search(r'保存|保管|避け|開封|開栓|開缶|変色|着色|吸湿', t):
            ref.append((sec, raw))
    if ng:
        return '不可', '一包化（分包）を避けるよう記載', ng + sheet + cond + combo, ref
    if sheet:
        just = any('直前' in r for _, r in sheet)
        return '不可', '服用直前までシート（包装）から出さないよう記載' if just else 'シート（包装）のまま保存するよう記載', sheet + cond + combo, ref
    if cond:
        return '条件つき', '分包した後の保存などに条件の記載', cond + combo, ref
    if combo:
        return '条件つき', '特定の薬との一包化・配合（混合）を避けるよう記載', combo, ref
    return '記載なし', '一包化を制限する記載なし', [], ref


# ---------- 粉砕
CHEW = re.compile(r'[噛嚙か]み砕|[噛嚙か]ま(ず|ない)|[噛嚙]んだり|かんだり|なめずに')
CRUSH = re.compile(r'粉砕|すりつぶ|乳鉢|砕いたり|砕かず|砕かない|つぶす|つぶさ|潰さ|潰して|カプセルを開け|内容物を取り出して調剤しない|脱カプセル|割ったり')
NEG = re.compile(r'ない|ず|避け|ことなく')
POWDER = re.compile(r'散|顆粒|細粒|ＤＳ|ドライシロップ|シロップ|液|末|ゼリー|内用|ゾル|原末')
FORM_TOK = [('徐放', '徐放'), ('腸溶', '腸溶'), ('舌下', '舌下錠'), ('軟カプセル', '軟カプセル'), ('ソフトカプセル', '軟カプセル')]
WHY_TOK = [('徐放', '徐放'), ('腸溶', '腸溶'), ('苦', '苦味'), ('刺激', '刺激'), ('しびれ', '刺激'), ('マスキング', '刺激'),
           ('光', '光'), ('コーティング', 'コーティング'), ('溶出', '溶出')]


def funsai(n, x, lines):
    name = n
    """→ (判定, 理由, 根拠の原文)"""
    exp, cnd, chew = [], [], []
    for sec, raw in lines:
        t = clean(raw, name)
        if not t: continue
        t2 = re.sub(r'舌で軽くつぶし', '', t)
        t3 = re.sub(r'[噛嚙か]み砕', 'かみ', t2)  # 「かみ砕く」は「かむ」の扱い
        if CRUSH.search(t3) and NEG.search(t3):
            if re.search(r'以外は|配合時', t3): cnd.append((sec, raw))
            else: exp.append((sec, raw))
        elif CHEW.search(t2) and NEG.search(t2) and not re.search(r'かみ砕くか|咀嚼', t2):
            chew.append((sec, raw))
    # 剤形
    fields = [('販売名（採用名）', strip_maker(n)), ('販売名（添付文書）', x.get('brand', '')), ('一般的名称', x.get('gname', '')),
              ('性状（剤形）', '、'.join(x.get('form', []))), ('薬効分類名', x.get('cls', ''))]
    unit = '、'.join(x.get('unit', []))
    # 製剤の性状は文書内の全規格の分で、規格との対応がXMLにない。販売名が1つの文書か、カプセルだけの文書（錠の記載がない）のときだけ使う。
    if x.get('nb') == 1 or ('カプセル' in name and 'カプセル' in unit and '錠' not in unit):
        fields.append(('製剤の性状', unit))
    form, fq = [], []
    for sec, val in fields:
        for tok, lab in FORM_TOK:
            if tok in val and lab not in form:
                form.append(lab)
                m = re.search(r'[^、,，]*' + tok + r'[^、,，]*', val)
                fq.append((sec, m.group(0) if m else val))
    # かまないよう書いた文が、理由に「徐放」「腸溶」を挙げているときは、その製剤の記載として扱う
    for sec, raw in chew:
        for tok, lab in FORM_TOK[:2]:
            if tok in raw and lab not in form:
                form.append(lab); fq.append((sec, raw))
    whys = []
    for _, raw in exp + cnd:
        for tok, lab in WHY_TOK:
            if tok in raw and lab not in whys: whys.append(lab)
    if '腸溶' in whys and 'コーティング' in whys: whys.remove('コーティング')
    if exp:
        return '不可', '砕かないよう記載' + (f'（{"・".join(whys)}）' if whys else ''), exp + cnd + chew + fq, form
    if cnd:
        return '条件つき', '条件つきで砕かないよう記載' + (f'（{"・".join(whys)}）' if whys else ''), cnd + chew + fq, form
    if form:
        return '剤形', f'{"・".join(form)}の製剤（粉砕の記載はなし）', fq + [c for c in chew if c not in fq], form
    if chew:
        return '注意', 'かまずに服用するよう記載（粉砕の記載はなし）', chew, form
    if POWDER.search(strip_maker(n)) and not re.search(r'錠|カプセル', strip_maker(n)):
        return '散剤など', '散・顆粒・液などで粉砕は不要', [], form
    return '記載なし', '粉砕を制限する記載なし', [], form


def main(src, out):
    data = json.load(open(src, encoding='utf-8'))
    items = []
    for x in data:
        n = x['n']
        o = {'n': n, 'yj': x.get('yj'), 'adopted_names': [n]}
        if not x.get('xml'):
            o.update({'ip': {'lv': 'XMLなし', 'why': '添付文書XMLが見つからない', 'q': []}, 'fn': {'lv': 'XMLなし', 'why': '添付文書XMLが見つからない', 'q': []}})
            items.append(o); continue
        lines = []
        for key, base in (('p14', '14. 適用上の注意'), ('p20', '20. 取扱い上の注意')):
            sec, form_ok, parent = base, True, ''
            for l in x.get(key, []):
                if l.startswith('■'):
                    h = l[1:]
                    if re.search(r'[〈＜<]', h):
                        form_ok = head_applies(h, n)
                        sec = base + '（' + (parent + ' ' if parent else '') + h + '）'
                    else:
                        form_ok, parent = True, h
                        sec = base + '（' + h + '）'
                    continue
                if form_ok: lines.append((sec, l))
        lv, why, q, ref = ippo(lines, n)
        st = x.get('storage', '')
        if REF.search(st) and re.search(r'遮光|冷所|冷蔵|湿', st): ref = [('貯法', st)] + ref
        flv, fwhy, fq, form = funsai(n, x, lines)
        o['x'] = os.path.basename(x['xml'])
        o['rev'] = x.get('rev', '')
        o['ip'] = {'lv': lv, 'why': why, 'q': [list(t) for t in q]}
        o['fn'] = {'lv': flv, 'why': fwhy, 'q': [list(t) for t in fq]}
        if ref: o['ref'] = [list(t) for t in ref]
        tg = []
        if (x.get('yj') or '').startswith('42') or re.search(r'抗悪性腫瘍|抗腫瘍', x.get('cls', '')): tg.append('腫瘍用薬')
        if form: tg += [f for f in form if f not in tg]
        if tg: o['tg'] = tg
        items.append(o)
    from collections import Counter
    res = {'made': '2026-12-18', 'note': '電子添文XML（PMDA）の記載だけで判定。インタビューフォームは未確認。', 'items': items}
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('品目', len(items))
    print('一包化', Counter(o['ip']['lv'] for o in items))
    print('粉砕', Counter(o['fn']['lv'] for o in items))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
