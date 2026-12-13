"""採用薬リストから小児散剤アプリの対象品目を選び、添付文書XMLと照合する（フェーズ0）。
使い方（リポジトリの直下で）:  python 小児散剤/scripts/make_targets.py
出力: 小児散剤/targets/targets.csv, 判定保留.csv, xml照合.csv
判定は「YJコード8文字目（剤形）」と「品名の剤形語」の両方が合うときだけ対象にする。
品名の「」内（メーカー略号。例：ＤＳＥＰ）は剤形語の判定に使わない。
薬価基準（採用していない薬）はまだ置かれていないため、採用薬だけを扱う。"""
import csv, glob, os, re, unicodedata, xml.etree.ElementTree as ET
import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, '小児散剤', 'targets')
ADOPT = os.path.join(ROOT, '用法早見表', 'input', '採用薬リスト_2026-11-08.xlsx')
XMLDIR = os.path.join(ROOT, '特殊条件', 'input', 'pmda_xml')
NS = '{http://info.pmda.go.jp/namespace/prescription_drugs/package_insert/1.0}'

# 品名の剤形語 → 剤形名と、合うYJコード8文字目（採用薬リストの実データで確認した組み合わせ）
FORMS = [  # 長い語を先に
    ('ドライシロップ', 'ドライシロップ', 'R'), ('ＤＳ', 'ドライシロップ', 'R'),
    ('細粒', '細粒', 'C'), ('顆粒', '顆粒', 'D'), ('散', '散剤', 'B'),
    ('シロップ', 'シロップ', 'QS'), ('内用液', '内用液', 'QS'),
]
POWDER_LETTERS = 'BCDR'
# 判定保留のうち、ユーザーが対象に含めると決めたもの（2026-12-13）
USER_INCLUDE = {
    '6132002E2030': '顆粒', '8114005S1024': '内用液', '2190016S1027': '内用液',
    '2359110B1037': '散剤', '2359110B2025': '散剤', '3259103B1036': '散剤',
    '2316014B1030': '散剤', '2115003X1170': '原末', '2312001X1260': '原末', '7111001X1302': '原末',
}

def form_of(name):
    body = re.sub(r'「[^」]*」|〈[^〉]*〉', '', name)  # メーカー略号などを除く
    for w, f, letters in FORMS:
        if w in body:
            return w, f, letters
    return None

def main():
    ws = openpyxl.load_workbook(ADOPT, read_only=True, data_only=True).worksheets[0]
    rows = [r for r in list(ws.iter_rows(values_only=True))[1:] if r[0]]
    targets, hold = [], []
    for r in rows:
        name, maker, yj = str(r[0]).strip(), str(r[1] or '').strip(), str(r[3] or '').strip()
        letter = yj[7] if len(yj) == 12 else ''
        if yj.startswith('52'):  # 漢方エキス製剤は対象外（CLAUDE.md 第2章の決定9）
            continue
        fm = form_of(name)
        if yj in USER_INCLUDE:
            targets.append({'YJコード': yj, '品名': name, 'メーカー': maker, '剤形': USER_INCLUDE[yj], '採用薬': '○'})
        elif fm and letter and letter in fm[2]:
            targets.append({'YJコード': yj, '品名': name, 'メーカー': maker, '剤形': fm[1], '採用薬': '○'})
        elif fm:
            hold.append({'YJコード': yj, '品名': name, '理由': f'品名に「{fm[0]}」があるが、YJコード8文字目が「{letter}」で剤形と合わない'})
        elif letter in POWDER_LETTERS:
            hold.append({'YJコード': yj, '品名': name, '理由': f'YJコード8文字目「{letter}」は散剤・顆粒系だが、品名に剤形語がない'})
        elif re.search(r'原末|微粒|内服液|経口液|内用剤', name):
            hold.append({'YJコード': yj, '品名': name, '理由': '原末・微粒・内服液・経口液・内用剤のどれか。対象に含めるか確認が必要'})
    # XML照合（YJCode要素の位置は実ファイルで確認済み：ApprovalEtc/DetailBrandName/BrandCode/YJCode）
    idx = {}
    for f in glob.glob(os.path.join(XMLDIR, '*', '*.xml')):
        try:
            t = ET.parse(f).getroot()
        except ET.ParseError as e:
            print('XML読み込み失敗', f, e); continue
        rev = t.findtext(f'{NS}DateOfPreparationOrRevision/{NS}PreparationOrRevision[@id="今回"]/{NS}YearMonth') or ''
        for y in t.iter(f'{NS}YJCode'):
            idx.setdefault((y.text or '').strip(), []).append((os.path.relpath(f, ROOT), rev))
    match = []
    for t in targets:
        hits = idx.get(t['YJコード'], [])
        t['添付文書XML'] = hits[0][0] if len(hits) == 1 else ''
        t['改訂年月'] = hits[0][1] if len(hits) == 1 else ''
        if len(hits) != 1:
            match.append({'YJコード': t['YJコード'], '品名': t['品名'],
                          '結果': 'XMLなし' if not hits else '複数のXMLが一致',
                          '候補': ' / '.join(h[0] for h in hits)})
    os.makedirs(OUT, exist_ok=True)
    def w(fn, data, cols):
        with open(os.path.join(OUT, fn), 'w', newline='', encoding='utf-8-sig') as fp:
            wr = csv.DictWriter(fp, cols); wr.writeheader(); wr.writerows(data)
    w('targets.csv', sorted(targets, key=lambda x: x['YJコード']), ['YJコード', '品名', 'メーカー', '剤形', '採用薬', '添付文書XML', '改訂年月'])
    w('判定保留.csv', sorted(hold, key=lambda x: x['YJコード']), ['YJコード', '品名', '理由'])
    w('xml照合.csv', match, ['YJコード', '品名', '結果', '候補'])
    print(f'対象 {len(targets)} / 判定保留 {len(hold)} / XML照合の問題 {len(match)}')

if __name__ == '__main__':
    main()
