"""小児散剤アプリの対象薬リストを作る（フェーズ0 ステップ0-2）。外部サイトにはアクセスしない。
使い方（リポジトリの直下で）:  python 小児散剤/scripts/make_targets.py
入力: 小児散剤/input/薬価基準_内用薬.xlsx（ユーザー配置）、用法早見表/input/採用薬リスト_2026-11-08_作業用.xlsx、
      特殊条件/input/pmda_xml/（採用薬）と 小児散剤/input/pmda_xml/（採用していない薬）
出力: 小児散剤/targets/ の targets.csv、判定保留.csv、対象外_件数.csv、mylist_import.csv、xml照合.csv

判定のしかた
- YJコード（薬価基準収載医薬品コード）8文字目の剤形と、品名の剤形語の「両方」が合うものだけを対象にする。
  文字と剤形語の組み合わせは、薬価基準（内用薬7175品目）を集計して確かめたもの。
- 品名の「」〈〉内（メーカー略号。例：ＤＳＥＰ）は剤形語の判定に使わない。
- 漢方エキス製剤（YJコードが 52 で始まる）は対象外（CLAUDE.md 第2章の決定9）。
- 片方だけ合うもの・迷うものは 判定保留.csv に理由付きで出す。
"""
import collections, csv, datetime, glob, os, re, sys, unicodedata, xml.etree.ElementTree as ET
import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = os.path.join(ROOT, '小児散剤')
OUT = os.path.join(W, 'targets')
YAKKA = os.path.join(W, 'input', '薬価基準_内用薬.xlsx')
ADOPT = os.path.join(ROOT, '用法早見表', 'input', '採用薬リスト_2026-11-08_作業用.xlsx')  # 店舗の情報の列を除いたもの
# 採用薬は共通の置き場、採用していない薬は 小児散剤/input/pmda_xml/（CLAUDE.md 第2-2節・案A）
XMLDIRS = [os.path.join(ROOT, '特殊条件', 'input', 'pmda_xml'), os.path.join(W, 'input', 'pmda_xml')]
NS = '{http://info.pmda.go.jp/namespace/prescription_drugs/package_insert/1.0}'

# 8文字目 → (剤形名, 品名にあるべき剤形語の正規表現)
LETTER = {
    'B': ('散剤', r'散'),
    'C': ('細粒', r'細粒'),
    'D': ('顆粒', r'顆粒'),
    'E': ('顆粒', r'顆粒'),
    'R': ('ドライシロップ', r'ドライシロップ|ＤＳ|DS|シロップ用'),  # DS（半角）はXMLの販売名の書き方
    'Q': ('シロップ・内用液', r'シロップ|内用液|液'),
    'S': ('内用液', r'内用液|内服液|経口液|シロップ|液'),
}
OUT_OF_SCOPE_WORDS = r'ゼリー'  # 対象の剤形ではない（Q・Sの中にある）
POWDER_WORDS = r'散|細粒|顆粒|ドライシロップ|ＤＳ|DS|シロップ|内用液|内服液|経口液|原末|微粒|内用剤'

# 判定保留のうち、ユーザーが対象に含めると決めたもの（2026-12-13。採用薬）
USER_INCLUDE = {
    '6132002E2030': '顆粒', '8114005S1024': '内用液', '2190016S1027': '内用液',
    '2359110B1037': '散剤', '2359110B2025': '散剤', '3259103B1036': '散剤',
    '2316014B1030': '散剤', '2115003X1170': '原末', '2312001X1260': '原末', '7111001X1302': '原末',
}
NOT_IN_YAKKA = '採用薬リストのみ（薬価基準では統一名収載）'
# 判定保留をユーザーが品目ごとに決めた結果（2026-12-13）。生薬の末（51で始まる）はまとめて外す（①）。
DECIDED = os.path.join(OUT, '判定保留_品目別.csv')
def decided():
    d = {}
    if os.path.exists(DECIDED):
        for r in csv.DictReader(open(DECIDED, encoding='utf-8-sig')):
            if r['決定'].startswith('入れる'): d[r['YJコード']] = ('target', None)
            elif r['決定'].startswith('外す'): d[r['YJコード']] = ('out', '判定保留→外す：' + r['提案の理由'])
    return d
DECISIONS = decided()

def form_by_name(code, name):
    """判定保留から「入れる」になった品目の剤形の表示名（品名から）。"""
    b = body(name)
    for pat, f in [(r'エリキシル|ビスカス|滴|チンキ|リキッド|エンシュア', '内用液'), (r'ＤＳ|DS', 'ドライシロップ'), (r'細粒', '細粒'),
                   (r'顆粒|粉末|ミニ', '顆粒'), (r'原末', '原末'), (r'散|末|内用剤|ノスカピン', '散剤')]:
        if re.search(pat, b): return f
    return LETTER.get(code[7], ('その他',))[0]

def body(name):
    return re.sub(r'「[^」]*」|〈[^〉]*〉', '', name or '')

def classify(code, name):
    """('target', 剤形) / ('hold', 理由) / ('out', 区分)"""
    if code in USER_INCLUDE:
        return 'target', USER_INCLUDE[code]
    if code.startswith('52'):
        return 'out', '漢方エキス製剤（決定9）'
    if code in DECISIONS:
        k, v = DECISIONS[code]
        return (k, form_by_name(code, name)) if k == 'target' else (k, v)
    if code[7] == 'A' and code.startswith('51'):
        return 'out', '生薬の末（判定保留①→外す）'
    letter, b = code[7], body(name)
    if letter in LETTER:
        form, pat = LETTER[letter]
        if re.search(OUT_OF_SCOPE_WORDS, b):
            return 'out', 'ゼリー剤'
        if re.search(pat, b):
            return 'target', form
        return 'hold', f'YJコード8文字目「{letter}」（{form}）だが、品名に剤形語がない'
    if letter == 'A' and code.startswith('51'):
        return 'hold', 'YJコード8文字目「A」（末剤）で、生薬の末（51で始まる）。対象に含めるか確認が必要'
    if letter == 'A':
        return 'hold', 'YJコード8文字目「A」（末剤）。対象の剤形に含めるか確認が必要'
    if re.search(POWDER_WORDS, b):
        return 'hold', f'品名に散剤・液剤などの語があるが、YJコード8文字目が「{letter}」'
    return 'out', {'F': '錠剤', 'G': '錠剤', 'H': '錠剤', 'K': '錠剤', 'M': 'カプセル', 'N': 'カプセル', 'P': 'カプセル',
                   'L': '丸剤', 'X': 'その他（原末・一般名など）', 'T': 'その他'}.get(letter, f'その他（{letter}）')

def xml_index():
    """2か所のXMLを、フォルダの中まで（「(2)」「(3)」付きのフォルダも）探して、YJコードごとに集める。
    戻り値: (YJコード → [{path, rev, no, hash}], SGMLなどXML以外のファイル, 読めなかったXML)"""
    import hashlib
    idx, other, bad = {}, [], []
    for d in XMLDIRS:
        for f in glob.glob(os.path.join(d, '**', '*'), recursive=True):
            if os.path.isdir(f) or os.path.basename(f) == '.gitkeep':
                continue
            rel = os.path.relpath(f, ROOT)
            if not f.lower().endswith('.xml'):
                other.append(rel); continue
            data = open(f, 'rb').read()
            try:
                t = ET.fromstring(data)
            except ET.ParseError as e:
                bad.append((rel, str(e))); continue
            rev = t.findtext(f'{NS}DateOfPreparationOrRevision/{NS}PreparationOrRevision[@id="今回"]/{NS}YearMonth') or ''
            no = t.findtext(f'{NS}PackageInsertNo') or ''
            cur = t.find(f'{NS}DateOfPreparationOrRevision/{NS}PreparationOrRevision[@id="今回"]')
            m = re.search(r'第\s*(\d+)\s*版', ''.join(cur.itertext()) if cur is not None else '')
            ed = int(m.group(1)) if m else None  # 今回の版（第N版）。書いていなければ None
            mk = t.find(f'{NS}NameAddressManufact/{NS}Manufacturer/{NS}Name/{NS}Lang')
            maker = (mk.text or '').strip() if mk is not None else ''
            body = unicodedata.normalize('NFKC', ''.join(t.itertext())).replace(' ', '').replace('\u3000', '')
            h = hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest()  # 改行コード（CRLF/LF）だけの違いは同じ中身とみなす
            for d in t.iter(f'{NS}DetailBrandName'):  # 位置：ApprovalEtc/DetailBrandName/BrandCode/YJCode（実ファイルで確認）
                y = d.findtext(f'{NS}BrandCode/{NS}YJCode')
                if not y:
                    continue
                brand = (d.findtext(f'{NS}ApprovalBrandName/{NS}Lang') or '').strip()
                idx.setdefault(y.strip(), []).append({'path': rel, 'rev': rev, 'no': no, 'ed': ed, 'hash': h,
                                                      'brand': brand, 'maker': maker, 'body': body})
    return idx, other, bad

# 改訂年月が同じで中身の違うXMLがあり、YJコードで区別できなかった品目のうち、ユーザーが「_1_（添付文書番号の2つ目が1）を使う」と
# 決めたもの（2026-12-13）。どれも用量に関わる節（組成・効能・用法用量・注意・禁忌・小児等）は同じだった。
USE_FIRST_DOC = {'1139010R1080', '2242001B2327', '2359110B1037', '2359110B2025', '1139006C1030'}
# 2回目のダウンロードで区別できなかった12品目（2026-12-13 ユーザー決定）：_1_ を使う。ただし版（第N版）が違うものは新しい版を使う。
# マグミット細粒83%は _4_、クラリチンドライシロップ1%は _3_（_1_ の文書がないため。2026-12-13 ユーザー決定）
USE_DOC = {'2344009C1055': '2344009C1055_4_04', '4490027R1029': '4490027R1029_3_04'}
# ユーザーが添付文書PDFを送った7品目（2026-12-13 ユーザー決定。CLAUDE.md 第12章）。
# XMLが複数あって選べなかった4品目は、送られたPDFと同じ名前のXMLを使う。
PDF_SAME_NAME = {'1249351B1192': '530090_1249351B1192_1_07.pdf', '2242002B2291': '480199_2242002B2291_1_01.pdf',
                 '2339106B1097': '270108_2339106B1097_1_10.pdf', '4490026C1080': '530213_4490026C1080_1_04.pdf'}
# XMLがない3品目は、PDFだけを根拠にする（XMLではない）。値は（PDFのパス、PDFの改訂年月）。
PDF_ONLY = {'3229003S1039': ('小児散剤/input/pdf/340053_3229003S1039_1_01.pdf', '2009-05'),
            '4490002R1193': ('小児散剤/input/pdf/450064_4490002M1439_2_07.pdf', '2024-09'),
            '6132015C1049': ('小児散剤/input/pdf/450064_6132015C1049_2_11.pdf', '2024-09'),
            '2142004B2163': ('小児散剤/input/pdf/480866_2142004B2163_1_10.pdf', '2024-07'),
            '2333005B1104': ('小児散剤/input/pdf/730869_2333005B1104_3_05.pdf', '2025-07'),
            '2222001A1020': ('小児散剤/input/pdf/270108_2222001A1020_8_01.pdf', '2012-04'),
            '2143006B2046': ('小児散剤/input/pdf/430574_2143006B2046_2_05.pdf', '2009-06'),
            # PDFは文字を取り出せない。本文はユーザーが貼った同じ名前の .txt。改訂年月は貼られた本文になく、不明。
            '3140001B3026': ('小児散剤/input/pdf/730119_3140001B3026_1_07.pdf', '不明（本文は同名の.txt。改訂年月の記載なし）')}
# 統一名収載で、手元のXMLに銘柄がなく、ユーザーがPDFを送った銘柄（2026-12-13）。
# 薬価基準コード → [(YJコード, 販売名, 製造販売元, PDFの組成で確かめた含量)]。YJコードはPDFのファイル名、販売名・含量はPDFの本文で確認。
# 統一名収載で銘柄が見つからず、ユーザーが外すと決めたもの（2026-12-13）。
UNIFIED_EXCLUDE = {'2333004Q1013': '外す：トウヒチンキと同じ矯味剤の扱い（2026-12-13 ユーザー指示）',
                   '3121001B5015': '外す：1%の製品はない。0.1%「日新」はすでに対象（2026-12-13 ユーザー指示）'}
UNIFIED_PDF = {'2142004B2015': [('2142004B2163', '10%アプレゾリン散「SUN」', 'サンファーマ株式会社', '1g中ヒドララジン塩酸塩100mg')],
               '2333005B1015': [('2333005B1104', 'ホミカエキス散「ホエイ」', 'ヴィアトリス製薬合同会社', '1g中ホミカエキス100mg')],
               '2222001A1012': [('2222001A1020', '「純生」ノスカピン', '小堺製薬株式会社', '1g中ノスカピン1g')],
               '2143006B2011': [('2143006B2046', 'アポプロン散0.1%', '第一三共株式会社', '散1g中レセルピン1.0mg')],
               '3140001B3018': [('3140001B3026', 'アスコルビン酸散「マルイシ」20%', '丸石製薬株式会社', '100g中アスコルビン酸20g')]}
# 統一名収載の銘柄で、薬価基準では判定できないが、ユーザーが確かめたメーカーの販売中止の情報で消すもの（第9章の4。2026-12-13）。
USER_DISCONTINUED = {'2142004B2163': 'メーカー（サンファーマ）の販売中止の通知。経過措置は2025年3月末まで（2026-12-13 ユーザー確認）',
                     '2222001A1020': 'メーカー（小堺製薬）の販売中止の通知。経過措置は2020年3月31日まで（2026-12-13 ユーザー確認）',
                     '3140001B3026': '販売中止。経過措置は2018年3月31日まで（2026-12-13 ユーザー確認）'}
USE_FIRST_OR_NEWER_ED = {'1139015R1066', '1180107D1115', '1180107D1158', '2190029D1041', '2190029D2048', '2221003B2199',
                         '2242001B2343', '2242002B2305', '2344009C1055', '4490003Q1176', '4490027R1029', '6132002R2032'}

UNIFIED = '統一名収載（メーカー名なし）'

def norm(x):
    return unicodedata.normalize('NFKC', x or '').replace(' ', '').replace('\u3000', '')

def spec_check(spec, brand, body):
    """薬価基準の規格（例：１０％１ｇ、１００ｍｇ１ｇ、０．０００５％１ｍＬ）と、商品名・XML本文の含量が合うか。
    戻り値：一致 / 不一致 / 規格の数値なし（例：１ｇ だけ）"""
    sp = norm(spec)
    m = re.match(r'([\d.]+)(%|mg|μg)(\d*)(g|mL|包)$', sp)
    if not m:
        return '規格の数値なし'
    v, u, n, per = float(m.group(1)), m.group(2), float(m.group(3) or 1), m.group(4)
    if per == '包':
        return '一致' if re.search(rf'(?<![\d.]){m.group(1)}{u}', norm(brand)) else '不一致'
    mg = v * 10 if u == '%' else v / n if u == 'mg' else v / 1000 / n  # 1gまたは1mLあたりのmg
    b = norm(brand)
    vals = [float(x) * 10 for x in re.findall(r'([\d.]+)%', b)]
    vals += [float(x) for x in re.findall(r'([\d.]+)mg(?!/)', b)]  # 「100mg」は1gあたり（小児用細粒100mgなど）
    vals += [float(x) / 1000 for x in re.findall(r'([\d.]+)μg/mL', b)] + [float(x) for x in re.findall(r'([\d.]+)mg/mL', b)]
    if not vals:  # 商品名に含量がない（例：アヘン散「タケダ」）→ 本文に「1g中 ○mg」などがあるか
        return '一致（本文で確認）' if any(abs(float(x) - mg) < 1e-9 for x in re.findall(r'(?:1g|1mL)中[^\d]{0,30}?([\d.]+)mg', body)) else '確認できない'
    return '一致' if any(abs(x - mg) < 1e-9 for x in vals) else '不一致'

def parse_limit(x):
    """「経過措置による使用期限」（例：R9.3.31まで）→ date。空なら None、読めなければ False。"""
    if x in (None, ''):
        return None
    m = re.fullmatch(r'\s*R(\d+)\.(\d+)\.(\d+)まで\s*', str(x))
    if not m:
        return False
    return datetime.date(2018 + int(m.group(1)), int(m.group(2)), int(m.group(3)))

def pick_xml(hits, yj=None):
    """同じYJコードに複数のXMLがあるときの選び方（2026-12-13 ユーザー指示）：
    中身が同じなら1つにまとめる。違うなら改訂年月の新しいほう。新しいものが複数あって中身も違えば、区別できない（選ばない）。
    戻り値: (選んだもの or None, 理由)"""
    if not hits:
        return None, 'XMLなし'
    uniq = {}
    for h in hits:
        uniq.setdefault(h['hash'], h)  # 中身が同じものは最初の1つ（XMLDIRS の順：特殊条件 → 小児散剤）
    u = list(uniq.values())
    if len(u) == 1:
        return u[0], 'XMLは1つ' if len(hits) == 1 else f'同じ中身のXMLが{len(hits)}か所'
    if any(not h['rev'] for h in u):
        return None, '区別できない：改訂年月が読めないXMLがある'
    top = max(h['rev'] for h in u)
    newest = [h for h in u if h['rev'] == top]
    if len(newest) == 1:
        return newest[0], f'中身の違うXMLが{len(u)}つ。改訂年月の新しいもの（{top}）を使う'
    if yj in USE_DOC:
        pick = [h for h in newest if h['no'] == USE_DOC[yj]]
        if len(pick) == 1:
            return pick[0], (f'区別できない（改訂年月が同じ{top}で中身の違うXMLが{len(newest)}つ、_1_ の文書なし）→ '
                             f'ユーザー決定（2026-12-13）で {pick[0]["no"]} を使う')
    if yj in USE_FIRST_OR_NEWER_ED:
        eds = [h['ed'] for h in newest]
        if None not in eds and len(set(eds)) > 1:
            best = [h for h in newest if h['ed'] == max(eds)]
            if len(best) == 1:
                return best[0], (f'区別できない（改訂年月が同じ{top}で中身の違うXMLが{len(newest)}つ）→ '
                                 f'ユーザー決定（2026-12-13）で版の新しい第{best[0]["ed"]}版の {best[0]["no"]} を使う')
        else:
            first = [h for h in newest if h['no'].split('_')[1:2] == ['1']]
            if len(first) == 1:
                return first[0], (f'区別できない（改訂年月が同じ{top}で中身の違うXMLが{len(newest)}つ、版も同じ）→ '
                                  f'ユーザー決定（2026-12-13）で _1_ の {first[0]["no"]} を使う')
    if yj in USE_FIRST_DOC:
        first = [h for h in newest if h['no'].split('_')[1:2] == ['1']]
        if len(first) == 1:
            return first[0], (f'区別できない（改訂年月が同じ{top}で中身の違うXMLが{len(newest)}つ）→ '
                              f'ユーザー決定（2026-12-13）で _1_ の {first[0]["no"]} を使う')
    return None, f'区別できない：改訂年月が同じ（{top}）で中身の違うXMLが{len(newest)}つ'

def main():
    ws = openpyxl.load_workbook(YAKKA, read_only=True, data_only=True).worksheets[0]
    hdr, *rows = list(ws.iter_rows(values_only=True))
    assert hdr[1] == '薬価基準収載医薬品コード' and hdr[7] == '品名', hdr
    yakka = [r for r in rows if r[1]]
    codes = {str(r[1]).strip() for r in yakka}
    assert hdr[13] == '経過措置による使用期限', hdr
    yrow = {str(r[1]).strip(): r for r in yakka}

    aw = openpyxl.load_workbook(ADOPT, read_only=True, data_only=True).worksheets[0]
    ah, *arows = list(aw.iter_rows(values_only=True))
    ni, yi = list(ah).index('薬品名'), list(ah).index('YJコード')  # 列は見出しで探す
    adopt = {str(r[yi]).strip(): str(r[ni]).strip() for r in arows if r[ni] and r[yi]}

    idx, other_files, bad_xml = xml_index()
    targets, hold, out = [], [], collections.Counter()
    dup = []

    def add(code, name, ingr, spec, maker, src):
        k, v = classify(code, name)
        if k == 'out':
            out[v] += 1; return
        rec = {'YJコード': code, '品名': name, '成分名': ingr, '規格': spec, 'メーカー': maker,
               '採用薬': '○' if code in adopt else '', '収載': src}
        if k == 'hold':
            hold.append({**rec, '理由': v}); return
        hits = idx.get(code, [])
        ch, why = pick_xml(hits, code)
        status = None
        if code in PDF_SAME_NAME:
            pdf = PDF_SAME_NAME[code]
            same = [h for h in hits if os.path.basename(h['path']) == pdf[:-4] + '.xml']
            if len(same) == 1:
                ch, why, status = same[0], f'ユーザーが送った添付文書PDF（{pdf}、2026-12-13）と同じ名前のXMLを使う', 'PDFで決定'
        if code in PDF_ONLY and not hits:
            path, rev = PDF_ONLY[code]
            ch, why, status = {'path': path, 'rev': rev}, 'XMLなし。ユーザーが送った添付文書PDF（2026-12-13）を根拠にする（XMLではない）', 'PDF'
        if not hits and not status:
            why = ('XMLなし → 要確認（統一名収載）。アプリの対象から外す（2026-12-13 ユーザー決定）' if src == '統一名収載（メーカー名なし）'
                   else 'XMLなし → ユーザーがPMDAで探して追加する。見つからなければ外す（2026-12-13 ユーザー決定）')
        rec.update({'剤形': v, '添付文書XML': ch['path'] if ch else '', '改訂年月': ch['rev'] if ch else '',
                    'XML': status or ('あり' if ch else ('なし' if not hits else '区別できない')), 'XMLの選び方': why})
        if len(hits) > 1:
            dup.append({'YJコード': code, '品名': name, '採用薬': rec['採用薬'], 'XMLの数': len(hits),
                        '候補': ' / '.join(f"{h['path']}（{h['rev']}・{h['no']}）" for h in hits),
                        '使うXML': ch['path'] if ch else '（選べない）', '理由': why})
        targets.append(rec)

    for r in yakka:
        code, name = str(r[1]).strip(), str(r[7] or r[2] or '').strip()
        add(code, name, r[2] or '', r[3] or '', r[8] or '', '統一名収載（メーカー名なし）' if not r[8] else '銘柄別')
    # 薬価基準にコードがない採用薬（統一名収載の銘柄）は、採用薬リストのYJコードで加える。
    # 採用薬リストには外用・注射も入っているので、先頭8文字（成分＋剤形）が内用薬の薬価基準にあるものだけ。
    oral8 = {c[:8] for c in codes}
    for code, name in adopt.items():
        if code not in codes and len(code) == 12 and code[:7].isdigit() and code[:8] in oral8:
            add(code, name, '', '', '', NOT_IN_YAKKA)

    # 統一名収載（メーカー名なし）の品目は、各メーカーの商品に別々のYJコードが付いている（2026-12-13 ユーザー指示）。
    # XMLに「薬価基準収載医薬品コード」の欄はない（全XMLで確認）ので、YJコードの先頭9文字（成分・剤形・規格）が同じで、
    # 一般名と規格も合う商品のXMLを探し、メーカーごとの商品を別々の品目として対象に加える。
    tyj0 = {t['YJコード'] for t in targets}
    unified, unified_rows = [t for t in targets if t['収載'] == UNIFIED], []
    targets[:] = [t for t in targets if t['収載'] != UNIFIED]
    for u in unified:
        cands = sorted(y for y in idx if y[:9] == u['YJコード'][:9] and y != u['YJコード'] and y not in codes and y not in tyj0)
        found, ng = [], []
        for y in cands:
            h0 = idx[y][0]
            ok_name = norm(u['成分名']) in h0['body']
            ok_spec = spec_check(u['規格'], h0['brand'], h0['body'])
            (found if ok_name and ok_spec != '不一致' else ng).append((y, h0, ok_name, ok_spec))
        for y, h0, _, ok_spec in found:
            add(y, h0['brand'], u['成分名'], u['規格'], h0['maker'], f"統一名収載の銘柄（薬価基準 {u['YJコード']}）")
        for y, brand, maker, comp in UNIFIED_PDF.get(u['YJコード'], []):
            add(y, brand, u['成分名'], u['規格'], maker, f"統一名収載の銘柄（薬価基準 {u['YJコード']}）")
            found.append((y, {'brand': brand, 'maker': maker}, True, f'一致（PDFの組成「{comp}」で確認）'))
        already = [t for t in targets if t['YJコード'][:9] == u['YJコード'][:9] and t['収載'] != f"統一名収載の銘柄（薬価基準 {u['YJコード']}）"]
        unified_rows.append({'薬価基準コード': u['YJコード'], '品名': u['品名'], '成分名': u['成分名'], '規格': u['規格'],
                             '見つかった銘柄数': len(found),
                             '同じ規格ですでに対象の品目': ' / '.join(f"{t['YJコード']} {t['品名']}（{t['収載']}）" for t in already),
                             '銘柄': ' / '.join(f"{y} {h0['brand']}（{h0['maker']}・規格{s_}）" for y, h0, _, s_ in found),
                             '合わなかった候補': ' / '.join(f"{y} {h0['brand']}（一般名{'○' if a else '×'}・規格{s_}）" for y, h0, a, s_ in ng),
                             '結果': f'{len(found)}銘柄を対象に加えた' if found else UNIFIED_EXCLUDE.get(u['YJコード'], 'XMLに銘柄が見つからない → 要確認（統一名収載）')})

    match = [{'YJコード': t['YJコード'], '品名': t['品名'], '採用薬': t['採用薬'], '結果': t['XML'], '理由': t['XMLの選び方']} for t in targets if t['XML'] != 'あり']

    os.makedirs(OUT, exist_ok=True)
    def w(fn, data, cols, header=True):
        with open(os.path.join(OUT, fn), 'w', newline='', encoding='utf-8-sig') as fp:
            wr = csv.DictWriter(fp, cols, extrasaction='ignore')
            if header: wr.writeheader()
            wr.writerows(data)
    key = lambda x: (x['採用薬'] != '○', x['YJコード'])
    # 販売中止の薬を消す（第9章の4。2026-12-13 ユーザー指示）。判定は薬価基準のエクセルだけで行う。
    # 統一名収載の銘柄と採用薬リストだけのコードは、自分のコードが薬価基準にないので、統一名収載のコード（先頭9文字が同じでメーカー名なし）で見る。
    uni9 = {c[:9]: c for c, r in yrow.items() if not r[8]}
    today = datetime.date.today()
    kept, deleted = [], []
    for t in targets:
        c = t['YJコード']
        m = re.search(r'薬価基準 (\w{12})', t['収載'])
        lc = c if c in yrow else (m.group(1) if m else uni9.get(c[:9]))
        if c in USER_DISCONTINUED:
            deleted.append({**t, '削除の理由': '削除（販売中止）：' + USER_DISCONTINUED[c]}); continue
        if lc not in yrow:
            deleted.append({**t, '削除の理由': '削除（販売中止）：薬価基準に載っていない'}); continue
        lim = parse_limit(yrow[lc][13])
        if lim is False:
            sys.exit(f'経過措置の書き方が読めない：{c} {yrow[lc][13]!r}')
        if lim and lim < today:
            deleted.append({**t, '削除の理由': f'削除（販売中止）：経過措置の期限（{lim}）が過ぎた'}); continue
        t['経過措置'] = f'{lim.year}年{lim.month}月{lim.day}日まで（{yrow[lc][13]}{"、統一名収載 " + lc if lc != c else ""}）' if lim else ''
        kept.append(t)
    targets[:] = kept
    w('販売中止_削除.csv', sorted(deleted, key=key), ['YJコード', '品名', '採用薬', '収載', '削除の理由'])
    if deleted:  # 更新履歴（第9章の5）。すでに記録した削除は書かない（回し直しても重複しない）
        hist = os.path.join(ROOT, '小児散剤', 'review', f'更新履歴_{today:%Y%m%d}.csv')
        os.makedirs(os.path.dirname(hist), exist_ok=True)
        old = list(csv.reader(open(hist, encoding='utf-8-sig'))) if os.path.exists(hist) else [['日付', 'YJコード', '品名', '変更']]
        done = {(r[1], r[3]) for r in old[1:]}
        new = [[today.isoformat(), d['YJコード'], d['品名'], d['削除の理由']] for d in deleted if (d['YJコード'], d['削除の理由']) not in done]
        with open(hist, 'w', newline='', encoding='utf-8-sig') as fp:
            csv.writer(fp).writerows(old + new)
    print(f'販売中止で消した {len(deleted)} / 経過措置で残した {sum(1 for t in targets if t["経過措置"])}（期限 {sorted({t["経過措置"][:11] for t in targets if t["経過措置"]})}）')
    w('targets.csv', sorted(targets, key=key), ['YJコード', '品名', '成分名', '規格', '剤形', '採用薬', 'メーカー', '収載', '添付文書XML', '改訂年月', 'XMLの選び方', '経過措置'])
    w('判定保留.csv', sorted(hold, key=key), ['YJコード', '品名', '成分名', '規格', '採用薬', '収載', '理由'])
    with open(os.path.join(OUT, '対象外_件数.csv'), 'w', newline='', encoding='utf-8-sig') as fp:
        wr = csv.writer(fp); wr.writerow(['区分', '件数']); wr.writerows(out.most_common())
    # 探す品目のコード一覧（1行1コード・見出しなし）。XMLがない銘柄別の品目だけ。文字コードの印（BOM）は付けない。
    with open(os.path.join(OUT, 'mylist_import.csv'), 'w', newline='', encoding='ascii') as fp:
        for t in sorted(targets, key=key):
            if t['XML'] == 'なし' and t['収載'] == '銘柄別':  # 統一名収載は対象から外した（2026-12-13 ユーザー決定）
                fp.write(t['YJコード'] + '\r\n')
    match += [{'YJコード': u['薬価基準コード'], '品名': u['品名'], '採用薬': '', '結果': 'なし', '理由': u['結果']}
              for u in unified_rows if not u['見つかった銘柄数'] and u['薬価基準コード'] not in UNIFIED_EXCLUDE]
    w('統一名収載_照合.csv', unified_rows, ['薬価基準コード', '品名', '成分名', '規格', '見つかった銘柄数', '銘柄', '同じ規格ですでに対象の品目', '合わなかった候補', '結果'])
    w('xml照合.csv', match, ['YJコード', '品名', '採用薬', '結果', '理由'])
    w('xml重複.csv', sorted(dup, key=key), ['YJコード', '品名', '採用薬', 'XMLの数', '候補', '使うXML', '理由'])
    with open(os.path.join(OUT, 'xmlその他.csv'), 'w', newline='', encoding='utf-8-sig') as fp:
        wr = csv.writer(fp); wr.writerow(['ファイル', '内容'])
        wr.writerows([[f, 'XML以外（SGMLなど）'] for f in other_files] + [[f, 'XMLとして読めない：' + e] for f, e in bad_xml])
    tyj = {t['YJコード'] for t in targets}
    n_unused = sum(1 for y in idx if y not in tyj)
    print(f'XML照合：XMLあり {sum(1 for t in targets if t["XML"] == "あり")} / なし {sum(1 for t in targets if t["XML"] == "なし")} / 区別できない {sum(1 for t in targets if t["XML"] == "区別できない")}')
    print(f'  重複（同じYJコードに2つ以上のXML）{len(dup)}品目：', collections.Counter(re.sub(r'[0-9（）\-]+', '', d['理由']) for d in dup).most_common())
    print(f'  XML以外のファイル {len(other_files)} / 読めないXML {len(bad_xml)} / 対象外の品目だけを含むYJコード {n_unused}')

    n_ad = sum(1 for t in targets if t['採用薬'] == '○')
    print(f'対象 {len(targets)}（採用薬 {n_ad} / 採用外 {len(targets) - n_ad}） 判定保留 {len(hold)}（うち採用薬 {sum(1 for h in hold if h["採用薬"])}）')
    print('剤形別', collections.Counter(t['剤形'] for t in targets).most_common())
    print('収載別', collections.Counter(t['収載'] for t in targets).most_common())
    print('保留の理由別', collections.Counter(re.sub(r'「.」', '「?」', h['理由']) for h in hold).most_common())
    print('対象外', out.most_common())

if __name__ == '__main__':
    main()
