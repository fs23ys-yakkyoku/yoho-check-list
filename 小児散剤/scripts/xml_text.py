"""添付文書XMLから、小児用量の抽出に使う部分だけを読みやすいテキストにする。
抽出エージェントA・Bは、このテキスト（と元のXML）だけを根拠にする。
使い方（リポジトリの直下で）: python 小児散剤/scripts/xml_text.py [YJコード ...]
  YJコードを省くと targets.csv の全品目。出力: 小児散剤/xml_text/<YJコード>.txt
表は「 | 」区切りの行に、セル内の改行（<?enter?>）は「／」に、画像（InlineGraphic）は【画像：ファイル名（中身は読めない）】と書く。"""
import csv, os, sys, xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
W = os.path.join(ROOT, '小児散剤')
NS = '{http://info.pmda.go.jp/namespace/prescription_drugs/package_insert/1.0}'
SECTIONS = [
    ('組成', 'CompositionAndProperty/Composition'),
    ('警告', 'Warnings'),
    ('禁忌', 'ContraIndications'),
    ('効能又は効果', 'IndicationsOrEfficacy'),
    ('効能又は効果に関連する注意', 'EfficacyRelatedPrecautions'),
    ('用法及び用量', 'InfoDoseAdmin'),
    ('用法及び用量に関連する注意', 'InfoPrecautionsDosage'),
    ('小児等', 'UseInSpecificPopulations/PediatricUse'),
]
tag = lambda e: e.tag.replace(NS, '') if isinstance(e.tag, str) else '?PI'

def text(e):
    """要素の文字列。画像は印を残す。"""
    out = [e.text or '']
    for c in e:
        if c.tag is ET.PI:  # <?enter?> は改行。「／」で示す
            out.append(' ／ ' if 'enter' in (c.text or '') else '')
        elif tag(c) == 'InlineGraphic':
            out.append(f"【画像：{c.get('gfname') or '?'}（中身は読めない）】")
        elif tag(c) == 'Sup':
            out.append('^' + ''.join(c.itertext()))
        elif tag(c) == 'Sub':
            out.append('_' + ''.join(c.itertext()))
        else:
            out.append(text(c))
        out.append(c.tail or '')
    return ''.join(out)

def dump(e, depth, out):
    t = tag(e)
    if t == 'SimpTblRow':
        cells = []
        for cell in e.findall(f'{NS}SimpTblCell'):
            span = ''.join(f'[{k}={v}]' for k, v in cell.attrib.items() if k in ('cspan', 'rspan'))
            cells.append(span + ' '.join(text(l).strip() for l in cell.iter(f'{NS}Lang')))
        out.append('  ' * depth + '| ' + ' | '.join(cells) + ' |'); return
    if t == 'InlineGraphic':
        out.append('  ' * depth + text(ET.Element('x')) + f"【画像：{e.get('gfname') or '?'}（中身は読めない）】"); return
    if t in ('Lang', 'ValueAndUnit', 'ActiveIngredientName') or (t == 'ContainedAmount' and e.find(f'{NS}Lang') is None):
        s = text(e).strip()
        if s and (t != 'Lang' or e.get('{http://www.w3.org/XML/1998/namespace}lang', 'ja') == 'ja'):
            out.append('  ' * depth + s)
        return
    for c in e:
        if c.tag is ET.PI: continue
        dump(c, depth + (1 if t in ('Item', 'SimpleTable', 'Header') else 0), out)

def one(yj, xml):
    r = ET.parse(os.path.join(ROOT, xml), parser=ET.XMLParser(target=ET.TreeBuilder(insert_pis=True))).getroot()
    rev = r.findtext(f'{NS}DateOfPreparationOrRevision/{NS}PreparationOrRevision[@id="今回"]/{NS}YearMonth') or '（読めない）'
    names = [''.join(b.find(f'{NS}ApprovalBrandName').itertext()).strip() + ' / ' + (b.findtext(f'{NS}BrandCode/{NS}YJCode') or '')
             for b in r.iter(f'{NS}DetailBrandName') if b.find(f'{NS}ApprovalBrandName') is not None]
    out = [f'# 出典XML: {xml}', f'# 改訂年月（今回）: {rev}', '# このXMLに含まれる商品: ' + '、'.join(names), '']
    for h, path in SECTIONS:
        e = r.find(NS + path.replace('/', '/' + NS))
        out.append(f'## {h}')
        if e is None:
            out.append('（この項目はXMLにない）')
        else:
            dump(e, 0, out)
        out.append('')
    os.makedirs(os.path.join(W, 'xml_text'), exist_ok=True)
    with open(os.path.join(W, 'xml_text', yj + '.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(out))

if __name__ == '__main__':
    rows = list(csv.DictReader(open(os.path.join(W, 'targets', 'targets.csv'), encoding='utf-8-sig')))
    want = set(sys.argv[1:])
    for r in rows:
        if not r['添付文書XML'].endswith('.xml'):  # XMLなし（PDFが根拠の商品など）は作らない
            continue
        if not want or r['YJコード'] in want:
            one(r['YJコード'], r['添付文書XML'])
