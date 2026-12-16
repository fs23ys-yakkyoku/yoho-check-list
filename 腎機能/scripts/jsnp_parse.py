import pdfplumber, json, sys, re
X_GN,X_BR,X_TOU,X_KIN,X_JIN,X_STD,X_END=17.7,153.7,289.6,306.9,324.2,341.5,1171.5
B=[341.5,552.1,678.5,804.9,931.2,1057.6,1171.5]
COLS=['std','g45','g30','g15','g0','hd']
def segs(pg):
    H=[];V=[]
    for r in pg.rects:
        w=r['x1']-r['x0'];h=r['bottom']-r['top']
        if h<1.6 and w>5: H.append((r['x0'],r['x1'],(r['top']+r['bottom'])/2))
        elif w<1.6 and h>3: V.append(((r['x0']+r['x1'])/2,r['top'],r['bottom']))
    for l in pg.lines:
        if abs(l['top']-l['bottom'])<1 and l['x1']-l['x0']>5: H.append((l['x0'],l['x1'],l['top']))
        elif abs(l['x0']-l['x1'])<1: V.append((l['x0'],l['top'],l['bottom']))
    return H,V
def uniq(ys,tol=1.2):
    o=[]
    for y in sorted(ys):
        if not o or y-o[-1]>tol: o.append(y)
    return o
def txt(ws):
    # words -> text lines
    ws=sorted(ws,key=lambda w:(round(w['top']),w['x0']))
    lines=[];cur=[]
    for w in ws:
        if cur and abs(w['top']-cur[-1]['top'])>2.5: lines.append(cur);cur=[]
        cur.append(w)
    if cur: lines.append(cur)
    res=[]
    for ln in lines:
        ln=sorted(ln,key=lambda w:w['x0']);s=''
        for i,w in enumerate(ln):
            if i and w['x0']-ln[i-1]['x1']>1.5: s+=' '
            s+=w['text']
        res.append(s)
    return res
def colof(x):
    for i in range(6):
        if B[i]-1.0<=x<B[i+1]-1.0: return i
    return 5
def blocks(ws,V,y0,y1):
    # fragments per line, split at boundaries
    ws=sorted(ws,key=lambda w:(round(w['top']),w['x0']))
    lines=[];cur=[]
    for w in ws:
        if cur and abs(w['top']-cur[-1]['top'])>2.5: lines.append(cur);cur=[]
        cur.append(w)
    if cur: lines.append(cur)
    frags=[]
    for ln in lines:
        ln=sorted(ln,key=lambda w:w['x0']);f=[ln[0]]
        for w in ln[1:]:
            p=f[-1];split=False
            for b in B[1:-1]:
                if p['x1']<=b+0.8 and w['x0']>=b-0.5:
                    bar=any(abs(vx-b)<2 and vt<w['bottom']-1 and vb>w['top']+1 for vx,vt,vb in V)
                    if bar or (w['x0']-p['x1']>5): split=True
            if split: frags.append(f);f=[w]
            else: f.append(w)
        frags.append(f)
    # merge fragments vertically into blocks
    frags=[dict(x0=f[0]['x0'],x1=max(w['x1'] for w in f),top=min(w['top'] for w in f),bottom=max(w['bottom'] for w in f),ws=f) for f in frags]
    frags.sort(key=lambda f:(f['top'],f['x0']))
    bl=[]
    for f in frags:
        tgt=None
        for b in bl:
            if abs(b['x0']-f['x0'])<3.5 and 0<=f['top']-b['bottom']<7 and colof(b['x0'])==colof(f['x0']): tgt=b
        if tgt: tgt['ws']+=f['ws'];tgt['bottom']=f['bottom'];tgt['x1']=max(tgt['x1'],f['x1'])
        else: bl.append(dict(f,ws=list(f['ws'])))
    res=[]
    for b in bl:
        c0=colof(b['x0'])
        t='\n'.join(txt(b['ws']));t0=t
        # end: nearest bar to right overlapping vertically
        end=6
        if c0==0 and b['x1']<=B[1]+1 and not t0.startswith('＜注記'): end=1
        for k in range(c0+1,6 if end==6 else 0):
            bx=B[k]
            if any(abs(vx-bx)<2 and vt<b['bottom']-1 and vb>b['top']+1 for vx,vt,vb in V): end=k;break
        # also: the block's own text must not exceed; if text x1 beyond end boundary -> flag
        red=any(w.get('non_stroking_color') not in (None,(0,),(0,0,0),[0],[0,0,0],0) for w in b['ws'])
        res.append(dict(c0=c0,c1=end,top=round(b['top'],1),text=t,over=b['x1']>B[end]+1,col=str(b['ws'][0].get('non_stroking_color'))))
    return res
def supfix(ws):
    if not ws: return ws
    import statistics
    med=statistics.median(w['size'] for w in ws)
    SUP={'2':'²','3':'³','1':'¹','-':'⁻','+':'⁺'}
    for w in ws:
        if w['size']<0.8*med:
            near=[v for v in ws if v['size']>=0.8*med and abs(v['x1']-w['x0'])<4 and 0<v['top']-w['top']<6]
            if near:
                w['top']=near[0]['top'];w['bottom']=near[0]['bottom']
                w['text']=''.join(SUP.get(c,c) for c in w['text']) if all(c in SUP for c in w['text']) else '^'+w['text']
    return ws
def parse(path):
    pdf=pdfplumber.open(path);rows=[];section=None
    for pi,pg in enumerate(pdf.pages):
        if pi==0: continue
        H,V=segs(pg)
        words=pg.extract_words(use_text_flow=False,extra_attrs=['non_stroking_color','size'])
        words=supfix(words)
        gys=uniq([y for x0,x1,y in H if x0<20 and x1>150])
        bys=uniq([y for x0,x1,y in H if x0<160 and x1>285])
        # skip header (y<110)
        gys=[y for y in gys if y>100];bys=[y for y in bys if y>100]
        for gi in range(len(gys)-1):
            g0,g1=gys[gi],gys[gi+1]
            gw=[w for w in words if g0<w['top']<g1]
            if not gw: continue
            # section header: text all white?
            cols=set(str(w.get('non_stroking_color')) for w in gw)
            if all(w['x0']<X_STD for w in gw) and not any(X_BR<w['x0']<X_TOU for w in gw) and g1-g0<35:
                section=' '.join(txt(gw)); continue
            gn='\n'.join(txt([w for w in gw if X_GN<w['x0']<X_BR]))
            gflag={}
            for k,(a,b) in {'tou':(X_TOU,X_KIN),'kin':(X_KIN,X_JIN),'jin':(X_JIN,X_STD)}.items():
                gflag[k]=[w for w in gw if a-0.5<w['x0']<b-0.5]
            inner=[y for y in bys if g0-1<y<g1+1]
            inner=uniq([g0]+inner+[g1])
            for bi in range(len(inner)-1):
                b0,b1=inner[bi],inner[bi+1]
                bw=[w for w in gw if b0<w['top']<b1]
                if not bw: continue
                cell=lambda a,b:'\n'.join(txt([w for w in bw if a-0.5<w['x0']<b-0.5]))
                r=dict(page=pi+1,section=section,gn=gn,br=cell(X_BR,X_TOU),tou=cell(X_TOU,X_KIN),kin=cell(X_KIN,X_JIN),jin=cell(X_JIN,X_STD),
                  y=[round(b0,1),round(b1,1)],blocks=blocks([w for w in bw if w['x0']>=X_STD-1],V,b0,b1),gid=f'{pi+1}-{gi}',nb=len(inner)-1)
                rows.append(r)
            # flags merged across brands: single centered value
            grp=[r for r in rows if r.get('gid')==f'{pi+1}-{gi}']
            for k in ('tou','kin','jin'):
                vals=[r[k] for r in grp if r[k].strip()]
                if len(grp)>1 and len(vals)==1:
                    ws=gflag[k]; cy=(ws[0]['top']+ws[0]['bottom'])/2
                    if abs(cy-(g0+g1)/2)<12:
                        for r in grp: r[k]=vals[0]; r[k+'_merged']=True
    # merged flag cells across brands of the same group
    return rows
if __name__=="__main__":
    r=parse(sys.argv[1]);json.dump(r,open(sys.argv[2],'w'),ensure_ascii=False,indent=1);print(len(r))
