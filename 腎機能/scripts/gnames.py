# YJ -> generic name(s), from P.gn, 部品辞書, and PMDA XML (yoho-check-list + yakureki-new-template pmda_xml)
import json,csv,glob,re,unicodedata,os
import xml.etree.ElementTree as ET
P=json.load(open('/home/claude/yoho-check-list/webapps/dist/shiryo-matome/data.json'))['P']
gn={}
for r in csv.DictReader(open('/home/user/yakureki-new-template/output/部品辞書.csv',encoding='utf-8-sig')):
    gn.setdefault(r['YJコード'],r['一般名'])
want={p['yj'] for p in P if p.get('yj')}
xg={}
def strip(t): return t.split('}')[-1]
for d in ['/home/claude/yoho-check-list/特殊条件/input/pmda_xml','/home/user/yakureki-new-template/input/pmda_xml']:
    for f in glob.glob(d+'/**/*.xml',recursive=True):
        yjs=re.findall(r'_(\w{12})_',os.path.basename(f))
        try: root=ET.parse(f).getroot()
        except Exception: continue
        g=[];y=[]
        for e in root.iter():
            t=strip(e.tag)
            if t=='YJCode' and e.text: y.append(e.text.strip())
        for e in root.iter():
            if strip(e.tag) in ('GenericName','NonproprietaryName'):
                s=''.join(e.itertext()).strip()
                if s and s not in g: g.append(s)
        for yy in y:
            if yy in want and yy not in xg: xg[yy]=g[:3]
out={}
for p in P:
    names=[]
    for s in [p.get('gn'),gn.get(p.get('yj'))]+xg.get(p.get('yj'),[]):
        if s and s not in names: names.append(s)
    out[p['n']]={'yj':p.get('yj'),'f':p.get('f'),'names':names}
json.dump(out,open('pgn.json','w'),ensure_ascii=False,indent=0)
print(len(out),'none:',[k for k,v in out.items() if not v['names']])
