import json,re,unicodedata,sys,os
from collections import defaultdict
pg=json.load(open('pgn.json'))
N=lambda s:unicodedata.normalize('NFKC',s or '').replace('\n','').replace(' ','').replace('　','')
SALTS=['塩酸塩','臭化水素酸塩','硫酸塩','水和物','メシル酸塩','マレイン酸塩','酒石酸塩','フマル酸塩','コハク酸塩','リン酸塩','酢酸塩','ベシル酸塩','トシル酸塩','クエン酸塩','乳酸塩','水和','エタノール付加物','ヒドロキシナフトエ酸塩','L-リシン','ベタデクス','硝酸塩','エステル']
def strict(s):
    s=re.sub(r'Na$','ナトリウム',s); s=re.sub(r'Ca$','カルシウム',s); s=re.sub(r'Mg$','マグネシウム',s); s=re.sub(r'(?<=[ァ-ヶー])K$','カリウム',s)
    s=re.sub(r'水和物$','',s); s=re.sub(r'^(dl-|DL-|l-|L-|d-)','',s); return s
def loose(s):
    s=strict(s); s=re.sub(r'^(塩酸|硫酸|硝酸|酒石酸|マレイン酸|リン酸|臭化水素酸)(?=..)','',s)
    prev=None
    while prev!=s:
        prev=s
        for t in sorted(SALTS,key=len,reverse=True):
            if s.endswith(t) and len(s)>=len(t)+4: s=s[:-len(t)]
    m=re.match(r'^(.{4,}?)(ナトリウム|カルシウム|カリウム|マグネシウム)$',s)
    if m and not m.group(1).endswith('酸'): s=m.group(1)
    return s
def ingr(s):
    s=N(s); s=re.sub(r'[（(\[［][^）)\]］]*[)）\]］]','',s)
    s=re.sub(r'[\d.,]+(mg|μg|g|mL|%|単位)','・',s)
    s=re.sub(r'(添加物|配合錠|配合剤|配合顆粒|配合散|配合|徐放錠|徐放性|徐放剤|徐放カプセル|徐放|口腔内崩壊錠|腸溶錠|錠|カプセル|細粒|顆粒|散|原末|注射液|注|外用剤|外用)','・',s)
    parts=[p for p in re.split(r'[・/、,]',s) if len(p)>=2]
    return frozenset(strict(p) for p in parts), frozenset(loose(p) for p in parts)
def routes(br):
    b=N(br); r=set()
    if re.search(r'注|点滴|輸液|静注|皮下注|筋注|キット|シリンジ|バッグ|ペン|補正液|サクシネート',b): r.add('注射')
    if re.search(r'錠|カプセル|散|顆粒|細粒|内用|内服|シロップ|ゼリー|ドライ|エリキシル|経口|カプレット|トローチ|原末',b): r.add('内服')
    if re.search(r'坐|サポ|テープ|パップ|軟膏|クリーム|点眼|点耳|点鼻|吸入|貼付|ゲル|ローション|外用|噴霧|膣|腟|スプレー|パッチ|エアゾール|フォーム|含嗽|うがい',b): r.add('外用')
    return r
REL=r'徐放|LA|SR|CR|XR|ER錠|コンチン|ワントラム|ツートラム|デパケンR|セレニカR|L錠|持続|スローケー|^L-|L-ケフレックス'
def fclass(s):
    s=N(s)
    if re.search(r'眼瞼',s): return '皮膚'
    if re.search(r'点眼|眼軟膏|眼科',s): return '眼'
    if re.search(r'点鼻|鼻',s): return '鼻'
    if re.search(r'点耳|耳科',s): return '耳'
    if re.search(r'吸入',s): return '吸入'
    if re.search(r'坐',s): return '坐'
    if re.search(r'腟|膣',s): return '腟'
    if re.search(r'テープ|パッチ|パップ|TTS|貼付',s): return '貼付'
    if re.search(r'口腔|舌下|バッカル|トローチ',s): return '口腔'
    if re.search(r'軟膏|クリーム|ゲル|ローション|フォーム|外用液|スプレー|エアゾール',s): return '皮膚'
    return None
def fclasses(s):
    out=set()
    for part in (re.split(r'[・/,、\n]',unicodedata.normalize('NFKC',s)) if s else []):
        c=fclass(part)
        if c: out.add(c)
    c=fclass(s)
    if c: out.add(c)
    return out
def tags(s):
    s=N(s); t=set()
    if re.search(REL,s): t.add('徐放')
    if re.search(r'OD|口腔内崩壊',s): t.add('OD')
    if re.search(r'内服液|内用液|シロップ|エリキシル',s): t.add('液')
    if re.search(r'CR',s): t.add('CR')
    if re.search(r'L錠',s): t.add('L錠')
    if re.search(r'LA',s): t.add('LA')
    return t
def stems(br):
    out=[]
    for part in re.split(r'[・/,、\n]',unicodedata.normalize('NFKC',br or '')):
        part=part.replace(' ','')
        m=re.match(r'^([ァ-ヶーA-Za-z]+?)(?=錠|カプセル|散|顆粒|細粒|OD|注|坐|テープ|軟膏|クリーム|点眼|内用|内服|シロップ|ドライ|配合|徐放|LA|SR|XR|CR|ゲル|フォーム|$)',part)
        if m and len(m.group(1))>=3: out.append(m.group(1))
    return out
ADD={('jsn.json','モメタゾン点鼻液５０μｇ「杏林」１１２噴霧用'):[544]}
OVR={('jsn.json','ツートラム錠５０ｍｇ'):None,('jsn.json','Ｌ－ケフレックス顆粒'):None,('jsn.json','リアルダ錠１２００ｍｇ'):None,('jsn.json','メサラジン腸溶錠４００ｍｇ「サワイ」'):['アサコール錠']}
P={}
for pn,v in pg.items():
    names=[x for x in v['names'] if x]
    f=v['f']
    if f is None:
        rr=routes(pn); f=list(rr)[0] if len(rr)==1 else ('注射' if '注射' in rr else ('外用' if '外用' in rr else None))
    P[pn]=dict(yj=v['yj'],f=f,S={ingr(x)[0] for x in names},L={ingr(x)[1] for x in names},tags=tags(pn+' '.join(names)),N=N(pn))
def match(rows,label):
    res=defaultdict(list)
    for i,r in enumerate(rows):
        if not r.get('blocks'): continue
        S,L=ingr(r['gn']); rr=routes(r['br']); st=stems(r['br'])
        if not rr:
            std=' '.join(b.get('text',b.get('t','')) for b in r['blocks'][:3])
            if re.search(r'静注|点滴|筋注|皮下注|静脈内',std): rr={'注射'}
            elif re.search(r'直腸|点眼|塗布|貼付|吸入',std): rr={'外用'}
        fc=fclasses(r['br']) or {None}
        for pn,p in P.items():
            how=None
            if S and S in p['S']: how='exact'
            elif L and L in p['L']: how='loose'
            elif any(p['N'].startswith(x) for x in st): how='brand'
            if not how: continue
            if rr and p['f'] in('内服','外用','注射') and p['f'] not in rr: continue
            if p['f']=='外用' and fclass(pn) not in fc: continue
            if p['f']=='内服' and fclass(pn) in ('口腔',) and fclass(pn) not in fc: continue
            res[pn].append(dict(i=i,how=how,brand=any(p['N'].startswith(x) for x in st),tags=tags(r['br']+r['gn'])))
    out={}
    for (lab,pn),ids in ADD.items():
        if lab==os.path.basename(label):
            for i in ids: res[pn].append(dict(i=i,how='manual',brand=True,tags=set()))
    for pn,c in res.items():
        p=P[pn]
        why='auto'
        if any(x['brand'] for x in c): c=[x for x in c if x['brand']]; why='brand'
        if any(x['how']=='exact' for x in c): c=[x for x in c if x['how']=='exact']
        if True:
            if '徐放' in p['tags']:
                if any('徐放' in x['tags'] for x in c): c=[x for x in c if '徐放' in x['tags']]
            else:
                c=[x for x in c if '徐放' not in x['tags']]
            for t in ('CR','L錠','LA'):
                if t in p['tags'] and any(t in x['tags'] for x in c): c=[x for x in c if t in x['tags']]
            for t in ('OD','液'):
                if t in p['tags'] and any(t in x['tags'] for x in c): c=[x for x in c if t in x['tags']]
                elif t not in p['tags'] and any(t not in x['tags'] for x in c): c=[x for x in c if t not in x['tags']]
        c=[x for x in c if N(rows[x["i"]]['br']) and not re.search(r'参照$',N(rows[x["i"]]['br'])) and not all(re.search(r'参照$',N(b.get('text',b.get('t','')))) for b in rows[x["i"]].get('blocks',[]) or [{'t':'x'}])]
        ov=OVR.get((os.path.basename(label),pn),'-')
        if ov is None: continue
        if ov!='-': c=[x for x in c if N(rows[x["i"]]['br']) in ov] 
        if not c: continue
        out[pn]=dict(rows=[x['i'] for x in c],how=sorted({x['how'] for x in c}),why=why)
    return out
if __name__=='__main__':
    src=json.load(open(sys.argv[1])); m=match(src,sys.argv[1])
    json.dump(m,open(sys.argv[2],'w'),ensure_ascii=False,indent=0)
    print(len(m),'products', len({i for v in m.values() for i in v['rows']}),'rows')
    for pn,v in sorted(m.items(),key=lambda kv:kv[1]['rows']):
        print(pn,'→',[(i,N(src[i]['br'])[:18]) for i in v['rows']],v['how'],v['why'])
