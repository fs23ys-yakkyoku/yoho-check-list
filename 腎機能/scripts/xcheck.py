import re,json,sys,unicodedata
def load(path):
    t=open(path).read(); P={}
    for i,p in enumerate(re.split(r'<page ',t)[1:],1):
        P[i]=[(float(a),float(b),float(c),float(d),unicodedata.normalize('NFKC',__import__('html').unescape(w))) for a,b,c,d,w in re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>',p)]
    for k,ws in P.items():
        out=[]
        for w in ws:
            if any(abs(w[0]-v[0])<1.2 and abs(w[1]-v[1])<1.2 and w[4]==v[4] for v in out[-30:]): continue
            out.append(w)
        P[k]=out
    return P
def norm(s): return re.sub(r'\s','',unicodedata.normalize('NFKC',s or '')).replace('⊘','/').replace('⊖','-')
def inbox(P,pg,x0,y0,x1,y1):
    ws=[w for w in P[pg] if x0<=(w[0]+w[2])/2<=x1 and y0<=(w[1]+w[3])/2<=y1]
    ws.sort(key=lambda w:(round((w[1]+w[3])/2/3.2),w[0]))
    return ''.join(w[4] for w in ws)
def chars(s): 
    from collections import Counter; return Counter(norm(s))
if __name__=='__main__':
    kind=sys.argv[1]
    if kind=='jsn':
        P=load('jsn_bbox.html'); R=json.load(open('jsn.json')); M=json.load(open('jsn_m.json'))
        rows=sorted({i for v in M.values() for i in v['rows']}); bad=0
        for i in rows:
            r=R[i]
            for b in r['blocks']:
                x0,y0,x1,y1=b['bb']; got=inbox(P,r['page'],x0,y0,x1,y1)
                if chars(got)!=chars(b['t']):
                    bad+=1; print('JSN',r['no'],N:=r['br'][:15].replace('\n',''),'|',norm(b['t'])[:80],'||',norm(got)[:80])
        print('checked',len(rows),'bad',bad)
    if kind=='jsnp':
        P=load('jsnp_bbox.html'); R=json.load(open('jsnp2.json')); M=json.load(open('jsnp_m.json'))
        rows=sorted({i for v in M.values() for i in v['rows']}); bad=0
        for i in rows:
            r=R[i]
            for b in r['blocks']:
                got=inbox(P,r['page'],b['L']-1,b['T']-1,b['R']+1,b['B']+1)
                gt=norm(b['text']); gg=norm(got)
                if chars(gt)!=chars(gg):
                    bad+=1; d1=chars(gt)-chars(gg); d2=chars(gg)-chars(gt)
                    print('JSNP',i,r['br'][:12].replace('\n',''),'| mine-only',''.join(d1.elements())[:40],'| poppler-only',''.join(d2.elements())[:40])
        print('checked',len(rows),'bad',bad)
