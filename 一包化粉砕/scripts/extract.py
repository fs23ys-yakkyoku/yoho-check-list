"""採用薬（内服）の電子添文XMLから、一包化・粉砕の判断に使う欄の原文を抜き出す。

使い方（リポジトリの直下で）: python 一包化粉砕/scripts/extract.py 一包化粉砕/work/extract.json
- 対象：資料まとめの P（webapps/base_data.py）のうち内服薬。
- 1つのYJコードに複数のXMLがあるときは、改訂年月が新しいものを使う（同じならファイル名順で先のもの）。
- 抜き出す欄：貯法（その販売名のもの）、性状の剤形（その販売名のもの）、製剤の性状（文書内）、一般的名称、薬効分類名、
  14. 適用上の注意、20. 取扱い上の注意。
  文は原文のまま（改行と空白だけ詰める）。判定はしない（判定は build_ippoka.py）。
"""
import glob, json, os, re, sys, unicodedata, xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'webapps'))
import base_data

XML_DIR = os.path.join(ROOT, '特殊条件', 'input', 'pmda_xml')
NS = '{http://info.pmda.go.jp/namespace/prescription_drugs/package_insert/1.0}'
XL = '{http://www.w3.org/XML/1998/namespace}lang'
NOT_ORAL = re.compile(r'注|吸入|ニードル|エアゾール|インヘラー|ヘラー|エリプタ|ディスカス|タービュ|レスピマット|エアロスフィア|ファイン')


def ja(e):
    if e is None: return ''
    out = []
    for l in e.iter(NS + 'Lang'):
        if l.get(XL, 'ja') != 'ja': continue
        s = re.sub(r'\s+', ' ', ''.join(l.itertext())).strip()
        if s: out.append(s)
    return out


def sec_lines(r, name):
    """節の文を、見出しつきの行のリストにする（見出しは「■」を前に付ける）"""
    e = r.find(NS + name)
    if e is None: return []
    out = []
    def walk(x):
        t = x.tag.replace(NS, '') if isinstance(x.tag, str) else ''
        if t == 'Header':
            for s in ja(x): out.append('■' + s)
            return
        if t == 'Lang':
            if x.get(XL, 'ja') == 'ja':
                s = re.sub(r'\s+', ' ', ''.join(x.itertext())).strip()
                if s: out.append(s)
            return
        for c in x: walk(c)
    walk(e)
    return out


def main(out_path):
    base, _ = base_data.build()
    targets = {}
    for p in base['P']:
        if p.get('f') == '内服' or (not p.get('f') and not NOT_ORAL.search(p['n'])):
            targets.setdefault(p.get('yj'), []).append(p['n'])
    found = {}
    for f in sorted(glob.glob(os.path.join(XML_DIR, '*', '*.xml'))):
        try: r = ET.parse(f).getroot()
        except ET.ParseError: continue
        rev = r.findtext(f'{NS}DateOfPreparationOrRevision/{NS}PreparationOrRevision[@id="今回"]/{NS}YearMonth') or ''
        for b in r.iter(NS + 'DetailBrandName'):
            yj = b.findtext(f'{NS}BrandCode/{NS}YJCode')
            if yj not in targets: continue
            old = found.get(yj)
            if old and old['_rev'] >= rev: continue
            bid = b.get('id')
            prop = None
            for pb in r.iter(NS + 'PropertyForBrand'):
                if pb.get('ref') == bid: prop = pb; break
            forms = []
            if prop is not None:
                for fm in prop.iter(NS + 'Formulation'): forms += ja(fm)
            found[yj] = {
                '_rev': rev, 'rev': rev, 'xml': os.path.relpath(f, ROOT).replace(os.sep, '/'),
                'brand': ' '.join(ja(b.find(NS + 'ApprovalBrandName'))),
                'storage': ' '.join(ja(b.find(f'{NS}Storage/{NS}StorageMethod'))),
                'form': forms,
                'p14': sec_lines(r, 'PrecautionsForApplication'),
                'p20': sec_lines(r, 'PrecautionsForHandling'),
                'cls': ' '.join(ja(r.find(f'{NS}TherapeuticClassification'))),
                'gname': ' '.join(ja(r.find(f'{NS}GenericName'))),
                'nb': len(r.findall(f'{NS}ApprovalEtc/{NS}DetailBrandName')),
                # 製剤の性状（文書内の全規格分。規格との対応はXMLに無い）
                'unit': [t for u in r.iter(NS + 'PropertyForConstituentUnits') for t in ja(u)],
            }
    res = []
    for yj, names in targets.items():
        x = found.get(yj)
        for n in names:
            o = {'n': n, 'yj': yj}
            if x: o.update({k: v for k, v in x.items() if not k.startswith('_')})
            res.append(o)
    json.dump(res, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('内服', len(res), 'XMLあり', sum(1 for o in res if 'xml' in o))


if __name__ == '__main__':
    main(sys.argv[1])
