# 腎機能低下時の投与量一覧（採用薬分）を作る。入力：jsnp2.json・jsn.json（PDFから読み取ったもの）と照合結果 jsnp_m.json・jsn_m.json
import json,re,unicodedata,sys
def nf(s): return (s or '').replace('⊘','/').replace('⊖','-')
def nk(s): return unicodedata.normalize('NFKC',nf(s))
BRK=re.compile(r'^([①-⑳【\[［・＜<※＊*]|\(\d|（\d)')
def join(s):
    s=nf(s); ls=[l.strip() for l in s.split('\n') if l.strip()]
    out=''
    for l in ls:
        if not out: out=l; continue
        p=out[-1]
        if BRK.match(l) or p in '。）)】]］': out+='\n'+l
        elif re.match(r'[0-9A-Za-z.,~]',p) and re.match(r'[0-9A-Za-z(~]',l): out+=' '+l
        else: out+=l
    return out
def one(s): return re.sub(r'\s*\n\s*','',nk(s)).strip()
SRC={
 'jsnp':{'name':'日本腎臓病薬物療法学会 腎機能低下時に最も注意の必要な薬剤投与量一覧','ed':'2026年改訂 第39版','unit':'GFRまたはCCr（mL/min）',
   'url':'https://jsnp.org/files/dosage_recommendations_39.pdf'},
 'jsn':{'name':'薬剤性腎障害診療ガイドライン2016 付表2 腎機能低下時の主な薬剤投与量一覧','ed':'2015年11月1日現在','unit':'GFRまたはCCr（mL/分）',
   'url':'https://cdn.jsn.or.jp/academicinfo/report/CKD-guideline2016.pdf'},
}
def jsnp_label(b):
    if b.get('hdonly'): return 'HD/PD'
    hi,lo=b['hi'],b['lo']
    s=('正常' if hi is None else str(hi))+'〜'+str(lo or 0)
    if b['hd']: s+='・HD/PD'
    return s
JSN_BANDS=['常用量','30〜59','15〜29','<15','HD/PD']
def build():
    items=[]
    R=json.load(open('jsnp2.json')); M=json.load(open('jsnp_m.json'))
    byrow={}
    for pn,v in M.items():
        for i in v['rows']: byrow.setdefault(i,[]).append(pn)
    for i in sorted(byrow):
        r=R[i]; bands=[]; notes=[]; seen=set()
        bs=sorted(r['blocks'],key=lambda b:(-(b['hi'] if b['hi'] is not None else 999),b['L'],b['T']))
        for b in bs:
            k=(b['L'],b['R'],b['T'],b['B'])
            if k in seen: continue
            seen.add(k)
            t=join(b['text'])
            if b.get('note'): notes.append(re.sub(r'^＜注記＞\n?|^<注記>\n?','',t)); continue
            bands.append({'b':jsnp_label(b),'t':t,'s':1 if b['shared'] else 0})
        ref=[]
        for n in notes:
            for m in re.finditer(r'・?(.+?)を参照',n):
                tg=one(m.group(1))
                for j,q in enumerate(R):
                    if one(q['gn']).startswith(tg) and j!=i:
                        for qb in q['blocks']:
                            if qb.get('note'):
                                rt=re.sub(r'^(＜注記＞|<注記>)\n?','',join(qb['text']))
                                if '参照' not in rt and rt not in ref: ref.append(tg+'の注記：'+rt)
                        break
        notes+=ref
        items.append({'src':'jsnp','pg':r['page']-1,'sec':one(r.get('section','')),'gn':one(r['gn']),'br':one(r['br']),
            'tou':one(r['tou']),'kin':one(r['kin']),'jin':one(r['jin']),'bands':bands,'notes':notes,'adopted_names':sorted(byrow[i])})
    R=json.load(open('jsn.json')); M=json.load(open('jsn_m.json'))
    cls=''; C=[]
    for r in R:
        if r['cls'].strip(): cls=r['cls']
        C.append(cls)
    byrow={}
    for pn,v in M.items():
        for i in v['rows']: byrow.setdefault(i,[]).append(pn)
    for i in sorted(byrow):
        r=R[i]; bands=[]
        for b in sorted(r['blocks'],key=lambda b:b['c0']):
            bands.append({'b':'・'.join(JSN_BANDS[b['c0']:b['c1']]),'t':join(b['t']),'s':1 if b['rs'] else 0})
        items.append({'src':'jsn','pg':r['page']+476,'no':r['no'],'sec':one(C[i]),'imp':one(r['imp']),'gn':one(r['gn']),'br':join(r['br']),
            'tou':one(r['tou']),'kin':one(r['kin']),'jin':one(r['jin']),'bands':bands,'adopted_names':sorted(byrow[i])})
    return {'sources':SRC,'items':items}
if __name__=='__main__':
    d=build(); json.dump(d,open(sys.argv[1],'w'),ensure_ascii=False,indent=1)
    print(len(d['items']),'rows',sum(1 for x in d['items'] if x['src']=='jsnp'),'jsnp')
