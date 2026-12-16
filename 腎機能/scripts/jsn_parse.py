from pdfplumber.utils import extract_text
import pdfplumber, json, re, sys, collections
pdf=pdfplumber.open(sys.argv[1])
def fix(s):
    s=(s or '').replace('⊘','/').replace('⊖','-')
    return s.strip()
COLS={'cls':(60.9,99.2),'imp':(99.2,110.6),'gn':(110.6,163.0),'br':(172.9,225.4),
 'tou':(225.4,235.3),'kin':(235.3,245.2),'jin':(245.2,255.1)}
BANDS=[255.1,339.4,377.7,416.0,454.3,524.4]  # std,30-59,15-29,<15,HD
def near(a,b): return abs(a-b)<1.5
rows=[]; odd=[]
for pi in range(57,79):
    pg=pdf.pages[pi]; chars=pg.chars
    for t in pg.find_tables():
        cells=[]
        for c in t.cells:
            ch=[o for o in chars if c[0]<=(o['x0']+o['x1'])/2<c[2] and c[1]<=(o['top']+o['bottom'])/2<c[3]]
            txt=fix(extract_text(ch))
            cells.append(dict(b=c,t=txt,id='%d:%d:%d'%(pi+1,round(c[0]),round(c[1]))))
        nos=[c for c in cells if near(c['b'][0],163.0) and near(c['b'][2],172.9) and re.fullmatch(r'\d+',c['t'])]
        for n in nos:
            y0,y1=n['b'][1],n['b'][3]
            def ov(c): return min(c['b'][3],y1)-max(c['b'][1],y0)>1
            r=dict(page=pi+1,no=int(n['t']),y=round(y0,1))
            for k,(a,b) in COLS.items():
                cs=[c for c in cells if c['b'][0]<b-1 and c['b'][2]>a+1 and ov(c) and c is not n]
                cs=[c for c in cs if c['b'][0]>=a-1.5 and c['b'][2]<=b+1.5]
                r[k]=' '.join(c['t'] for c in cs if c['t'])
                r[k+'_id']=[c['id'] for c in cs]
            bl=[]
            for c in cells:
                if not ov(c): continue
                if c['b'][2]<=BANDS[0]+1 or c['b'][0]>=BANDS[-1]-1: continue
                i0=min(range(5),key=lambda i:abs(BANDS[i]-c['b'][0])); i1=min(range(1,6),key=lambda i:abs(BANDS[i]-c['b'][2]))
                if not(near(BANDS[i0],c['b'][0]) and near(BANDS[i1],c['b'][2])): odd.append((pi+1,int(n['t']),c['b'],c['t'][:30]))
                bl.append(dict(c0=i0,c1=i1,t=c['t'],id=c['id'],bb=[round(v,1) for v in c['b']],rs=c['b'][1]<y0-1 or c['b'][3]>y1+1))
            bl.sort(key=lambda x:x['c0'])
            r['blocks']=bl
            rows.append(r)
rows.sort(key=lambda r:r['no'])
json.dump(rows,open('jsn.json','w'),ensure_ascii=False,indent=0)
print(len(rows), rows[0]['no'], rows[-1]['no'])
nums=[r['no'] for r in rows]; 
miss=sorted(set(range(1,max(nums)+1))-set(nums)); dup=[k for k,v in collections.Counter(nums).items() if v>1]
print('missing',miss[:50],len(miss),'dup',dup)
print('odd',len(odd)); [print(o) for o in odd[:20]]
# coverage check: each row should cover bands 0..4
bad=[]
for r in rows:
    cov=set()
    for b in r['blocks']: cov|=set(range(b['c0'],b['c1']))
    if cov!=set(range(5)): bad.append((r['no'],sorted(cov)))
print('coverage bad',len(bad),bad[:30])
