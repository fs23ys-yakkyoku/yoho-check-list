import pdfplumber, json, sys, re
from jsnp_parse import segs, uniq, txt, supfix, X_GN,X_BR,X_TOU,X_KIN,X_JIN,X_STD,X_END
HD0=1057.6; STEP=8.4286
def G(x): return round((HD0-x)/STEP)
def rng(l,r):
    d={}
    d['hi']=None if l<X_STD+3 else G(l)
    if r>HD0+3: d['lo']=0; d['hd']=True
    else: d['lo']=G(r); d['hd']=False
    if l>HD0-3: d['hi']=0; d['lo']=0; d['hd']=True; d['hdonly']=True
    return d
def lines_of(ws):
    ws=sorted(ws,key=lambda w:(round(w['top']),w['x0']))
    L=[];cur=[]
    for w in ws:
        if cur and abs(w['top']-cur[-1]['top'])>2.5: L.append(cur);cur=[]
        cur.append(w)
    if cur: L.append(cur)
    return [sorted(l,key=lambda w:w['x0']) for l in L]
def parse(path):
    pdf=pdfplumber.open(path);rows=[];section=None
    for pi,pg in enumerate(pdf.pages):
        if pi==0: continue
        H,V=segs(pg)
        words=supfix(pg.extract_words(use_text_flow=False,extra_attrs=['non_stroking_color','size']))
        gys=[y for y in uniq([y for x0,x1,y in H if x0<20 and x1>150]) if y>100]
        bys=[y for y in uniq([y for x0,x1,y in H if x0<160 and x1>285]) if y>100]
        def vov(vt,vb,t,b): return vt<b-1 and vb>t+1
        pagebrs=[]
        for gi in range(len(gys)-1):
            g0,g1=gys[gi],gys[gi+1]
            gw=[w for w in words if g0<w['top']<g1]
            if not gw: continue
            if all(w['x0']<X_STD for w in gw) and not any(X_BR<w['x0']<X_TOU for w in gw) and g1-g0<35:
                section=' '.join(txt(gw)); continue
            gn='\n'.join(txt([w for w in gw if X_GN<w['x0']<X_BR]))
            inner=uniq([g0]+[y for y in bys if g0-1<y<g1+1]+[g1])
            brs=[]
            for bi in range(len(inner)-1):
                b0,b1=inner[bi],inner[bi+1]
                bw=[w for w in gw if b0<w['top']<b1]
                if not bw: continue
                cell=lambda a,b:'\n'.join(txt([w for w in bw if a-0.5<w['x0']<b-0.5]))
                brs.append(dict(page=pi+1,section=section,gn=gn,br=cell(X_BR,X_TOU),tou=cell(X_TOU,X_KIN),kin=cell(X_KIN,X_JIN),jin=cell(X_JIN,X_STD),y=[round(b0,1),round(b1,1)],gid=f'{pi+1}-{gi}',blocks=[]))
            # group-level flags (single centered value)
            for k,(a,b) in {'tou':(X_TOU,X_KIN),'kin':(X_KIN,X_JIN),'jin':(X_JIN,X_STD)}.items():
                vals=[r[k] for r in brs if r[k].strip()]
                if len(brs)>1 and len(vals)==1:
                    ws=[w for w in gw if a-0.5<w['x0']<b-0.5]; cy=(ws[0]['top']+ws[0]['bottom'])/2
                    owner=[r for r in brs if r[k].strip()][0]
                    if not(owner['y'][0]<cy<owner['y'][1]) or abs(cy-(g0+g1)/2)<12:
                        for r in brs: r[k]=vals[0]; r[k+'_merged']=True
            pagebrs+=brs
            rows+=brs
        if not pagebrs: continue
        brs=pagebrs; g0=min(r['y'][0] for r in brs); g1=max(r['y'][1] for r in brs)
        gw=[w for w in words if g0<w['top']<g1]
        secs=[(a,b) for a,b in zip(gys,gys[1:]) if not any(r['y'][0]>=a-1 and r['y'][1]<=b+1 for r in brs)]
        gw=[w for w in gw if not any(a<w['top']<b for a,b in secs)]
            # renal fragments
        rw=[w for w in gw if w['x0']>=X_STD-1]
        frags=[]
        for ln in lines_of(rw):
            f=[ln[0]]
            for w in ln[1:]:
                p=f[-1]
                bar=any(p['x1']-1<=vx<=w['x0']+1 and vov(vt,vb,w['top'],w['bottom']) for vx,vt,vb in V)
                if bar: frags.append(f); f=[w]
                else: f.append(w)
            frags.append(f)
        cells={}
        for f in frags:
            x0=f[0]['x0'];x1=max(w['x1'] for w in f);t=min(w['top'] for w in f);b=max(w['bottom'] for w in f)
            ls=[vx for vx,vt,vb in V if vx<=x0+1 and vov(vt,vb,t,b)]+[X_STD]
            rs=[vx for vx,vt,vb in V if vx>=x1-1 and vov(vt,vb,t,b)]+[X_END]
            L=max(ls);R=min(rs);mid=(x0+x1)/2
            tops=[y for hx0,hx1,y in H if hx0<mid<hx1 and y<=t+1]+[g0]
            bots=[y for hx0,hx1,y in H if hx0<mid<hx1 and y>=b-1]+[g1]
            T=max(tops);B_=min(bots)
            key=(round(L),round(R),round(T),round(B_))
            cells.setdefault(key,[]).extend(f)
        for (L,R,T,B_),ws in cells.items():
            text='\n'.join(txt(ws))
            over=max(w['x1'] for w in ws)>R+1
            d=dict(L=L,R=R,T=T,B=B_,text=text,over=over,note=text.startswith('＜注記'))
            d.update(rng(L,R))
            own=[r for r in brs if min(r['y'][1],B_)-max(r['y'][0],T)>2]
            d['shared']=len(own)>1
            for r in own: r['blocks'].append(d)
        for r in brs: r['blocks'].sort(key=lambda d:(d['T'],d['L']))
    return rows
if __name__=='__main__':
    r=parse(sys.argv[1]);json.dump(r,open(sys.argv[2],'w'),ensure_ascii=False,indent=1);print(len(r))
