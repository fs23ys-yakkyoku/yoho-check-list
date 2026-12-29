
/* 鑑査用 処方チェック
   - 貼った処方を薬ごとのカードにして、電子添文の用法・用量と照らし合わせる
   - 患者さんの状態（腎機能・肝障害・妊娠・授乳・8疾患）に当たる記載をカードの上に出す
   - 貼った薬から疾患の候補を出し、確認してチェックを入れてもらう（自動では入れない）
   データは data.json（webapps/build_apps.py が作る）。照合は添付文書の文を機械で読んだもので、読み切れない薬は「照合なし」として文をそのまま出す。 */
(function(){
"use strict";
const {esc,nz,header,SHIRYO}=window.KANSA;
const $=s=>document.querySelector(s);
const N=s=>String(s??"").normalize("NFKC");
$("#head").innerHTML=header("syohou");

let D,P,TOK,byKey,byBase,nCheck=0;
const S={mode:"rx",text:"",q:"",sel:null,cond:{renal:"",hep:false,preg:false,nurse:false,dm:false,dz:new Set()},dzNo:new Set(),ind:{},open:{}};

const EX={
 a:["- アメナリーフ錠２００ｍｇ","- open_in_new","- 1日2錠　1日1回　夕食後　7日分","- open_in_browser","- カロナール錠２００","- open_in_new","- 1日2錠　1日2回　朝夕食後　7日分","- open_in_browser"].join("\n"),
 b:null};
EX.b=EX.a+"\n"+["- メトホルミン塩酸塩錠２５０ｍｇＭＴ「ＴＥ」","- open_in_new","- 1日6錠　1日3回　毎食後　14日分","- open_in_browser"].join("\n");

/* ================= 読み込み ================= */
(async()=>{try{
 const res=await fetch("data.json");if(!res.ok)throw new Error(res.status);
 const rd=res.body.getReader();let got=0;const ch=[];
 for(;;){const {done,value}=await rd.read();if(done)break;ch.push(value);got+=value.length;$("#load").textContent=`データを読み込んでいます… ${(got/1e6).toFixed(1)} MB`}
 const buf=new Uint8Array(got);let o=0;for(const c of ch){buf.set(c,o);o+=c.length}
 D=JSON.parse(new TextDecoder().decode(buf));P=D.P;TOK=D.TOK;
 try{const cr=await fetch("ca.json");if(cr.ok){const CA=await cr.json();P.forEach(p=>{if(!p.ca&&CA[p.yj])p.ca=CA[p.yj]})}}catch(e){}
 byKey=new Map();byBase=new Map();
 P.forEach((p,i)=>{p.i=i;p.nk=nz(p.n);p.nb=nz(N(p.n).replace(/「[^」]*」/g,""));p.key=p.nk+"|"+nz(p.gn)+"|"+nz(p.cls);
  if(!byKey.has(p.nk))byKey.set(p.nk,p);if(!byBase.has(p.nb))byBase.set(p.nb,[]);byBase.get(p.nb).push(p);
  if(p.f==="内服"&&p.inds&&p.inds[0]&&p.inds[0].r)nCheck++});
 drawCond();foot();render();
}catch(e){$("#load").textContent="データを読み込めませんでした。ページを開き直してください。"}})();

function foot(){
 const nIn=P.filter(p=>p.f==="内服").length;
 $("#foot").innerHTML=`データ：${esc(D.built)} 作成（${esc(D.commit)}）。収録 ${P.length} 品目、うち内服 ${nIn} 品目。内服のうち ${nCheck} 品目は、電子添文の用法・用量を機械で読み取って処方と照らし合わせます。外用は回数・1回の滴数や枚数・部位を添付文書の用法と比べ、上限とタイミングは並べて出します。読み取れない薬は「照合なし」として文をそのまま出します。<br>`+
 `腎機能・肝障害・妊娠・授乳の判定は、添付文書の禁忌と 9.2〜9.6、用法関連注意の表、特殊条件から拾っています。eGFR と CLcr は同じ目安として扱います。最終的な判断は添付文書と薬歴で行ってください。疾患の候補は、採用薬データにある薬の電子添文の効能から予想したもので、自動ではチェックしません。採用薬にない薬からは候補は出ず、候補に出ない疾患もあります。`;
}

/* ================= 処方の読み取り ================= */
const NOISE=/^(open_in_new|open_in_browser|content_copy|more_vert|more_horiz|expand_more|expand_less|launch|edit|delete|close|check|search|info|arrow_\w+|chevron_\w+)$/i;
const UN="(錠|カプセル|cap|C|包|g|mg|μg|µg|mL|ml|個|枚|本|丸|滴|単位)";
const DOSE=new RegExp("(1日|1回|\\d*週(?:間)?(?:に)?\\s?\\d+回|隔日|\\d+日(?:に|毎|ごと)\\s?1回|【部位】|部位[:：]|分\\s?\\d|\\d+日分|\\d+回分|頓用|頓服|疼痛時|発熱時|不眠時|便秘時|発作時|必要時|毎食|朝夕|朝昼|朝食|昼食|夕食|食後|食前|食間|食直|就寝前|寝る前|起床時|(?:^|\\s)\\d+(?:\\.\\d+)?\\s*"+UN+"(?![a-zA-Z0-9ァ-ヶ]))","i");
const DRUGISH=/錠|カプセル|散|顆粒|細粒|液|シロップ|DS|テープ|パップ|軟膏|クリーム|ゲル|ローション|点眼|点鼻|吸入|坐剤|注|【般】|mg|μg|%/;
const unitN=u=>{u=N(u);if(/^(cap|C|カプセル)$/i.test(u))return "カプセル";if(/^ml$/i.test(u))return "mL";if(u==="µg")return "μg";return u};

function cleanLine(l){
 l=N(l).replace(/\s+/g," ").trim();
 l=l.replace(/^[-・*●○◯■□▶>＞]+\s*/,"").replace(/^rp\.?\s*\d+[.)）:：]?\s*/i,"").replace(/^\(?\d{1,2}(?:[)）]|\.\s)\s*/,"").trim();
 return l;
}
function parseRx(text){
 const items=[];let cur=null,ign=0;
 for(const raw of String(text||"").split(/\r?\n/)){
  const l=cleanLine(raw);if(!l)continue;
  if(NOISE.test(l)){ign++;continue}
  const m=byKey.has(nz(l))?null:l.match(DOSE),at=m?m.index+(m[0].match(/^\s/)?1:0):-1;
  if(at===0){if(cur)cur.dose+=(cur.dose?" ":"")+l;else ign++;continue}
  const name=at>0?l.slice(0,at).trim():l;
  if(at<0&&!DRUGISH.test(name)&&!findDrug(name)){ign++;continue}
  cur={name,dose:at>0?l.slice(at).trim():""};items.push(cur);
 }
 items.forEach(it=>{const f=findDrug(it.name);it.p=f&&f.p;it.note=f&&f.note;it.rx=parseDose(it.dose)});
 return {items,ign};
}
function parseDose(t){
 t=N(t).replace(/,/g,"").replace(/\s+/g," ");const o={src:t};let m;
 if(!t)return o;
 if((m=t.match(new RegExp("1日\\s*(\\d+(?:\\.\\d+)?)\\s*"+UN))))o.day=[+m[1],unitN(m[2])];
 if((m=t.match(new RegExp("1回\\s*(\\d+(?:\\.\\d+)?)\\s*"+UN))))o.per=[+m[1],unitN(m[2])];
 if((m=t.match(/1日\s*(\d+)\s*回/)))o.times=+m[1];else if((m=t.match(/分\s*(\d+)/)))o.times=+m[1];
 if((m=t.match(/(\d+)\s*日分/)))o.days=+m[1];
 if((m=t.match(/(\d+)\s*回分/)))o.tonN=+m[1];
 if(/頓用|頓服|疼痛時|発熱時|不眠時|便秘時|発作時|必要時|回分/.test(t))o.ton=true;
 if(!o.day&&!o.per){m=t.match(new RegExp("(?:^|\\s)(\\d+(?:\\.\\d+)?)\\s*"+UN+"(?![a-zA-Z0-9])"));if(m){if(o.ton&&!o.times)o.per=[+m[1],unitN(m[2])];else o.day=[+m[1],unitN(m[2])]}}
 const tm=t.match(/朝昼夕食?直?[前後間]|朝夕食?直?[前後間]|朝昼食?直?[前後間]|昼夕食?直?[前後間]|毎食直?[前後間]|朝食直?[前後]|昼食直?[前後]|夕食直?[前後]|食直[前後]|食[前後間]|就寝前|寝る前|起床時|空腹時|疼痛時|発熱時|不眠時|便秘時|発作時|必要時/g);
 if(tm)o.timing=[...new Set(tm)].join("・");
 if(!o.times&&o.timing){const x=o.timing;if(/毎食|朝昼夕/.test(x))o.times=3;else if(/朝夕|朝昼|昼夕/.test(x))o.times=2;else if(!x.includes("・")&&/^(朝食|昼食|夕食|就寝前|寝る前|起床時)/.test(x))o.times=1}
 if(o.day&&o.times&&!o.per)o.per=[o.day[0]/o.times,o.day[1]];
 if(o.per&&o.times&&!o.day)o.day=[o.per[0]*o.times,o.per[1]];
 return o;
}

/* 薬の名前 → 採用品。メーカー違い・一般名処方は近いものを出して、その旨を書く */
function findDrug(name){
 let raw=N(name).trim(),gen=false;
 if(/【般】|^般[)）]/.test(raw)){gen=true;raw=raw.replace(/【般】|^般[)）]/,"").trim()}
 const k=nz(raw);if(k.length<2)return null;
 if(!gen){
  const p=byKey.get(k);if(p)return {p};
  let best=null;for(const x of P){if(x.nk.length>=4&&k.startsWith(x.nk)&&(!best||x.nk.length>best.nk.length))best=x}
  if(best)return {p:best};
  const kb=nz(raw.replace(/「[^」]*」/g,""));
  const sb=byBase.get(kb);
  if(sb&&sb.length)return {p:sb[0],note:`処方の「${raw}」は採用品にないため、同じ名前・規格の ${sb[0].n} の情報を出しています。`};
  const pre=P.filter(x=>x.nk.startsWith(k));
  if(pre.length===1)return {p:pre[0]};
  if(pre.length>1)return {p:pre[0],note:`「${raw}」に当たる採用品が ${pre.length} つあります。${pre[0].n} の情報を出しています。`};
 }
 const g=genMatch(raw);
 if(g)return {p:g,note:gen?`一般名処方「${raw}」：採用品の ${g.n} の情報を出しています。`:`処方の「${raw}」は採用品にないため、同じ成分・規格の ${g.n} の情報を出しています。`};
 return null;
}
/* データにない名前のとき、近い採用品を挙げる */
function near(name){
 const m=N(name).replace(/【般】/,"").match(/^(.+?)(OD錠|口腔内崩壊錠|錠|カプセル|散|細粒|顆粒|ドライシロップ|DS|シロップ|内用液|液|テープ|パップ|軟膏|クリーム|ゲル|ローション|点眼液|点鼻液|坐剤|$)/);
 const st=nz(m?m[1]:name);if(st.length<3)return [];
 return P.filter(p=>p.nk.startsWith(st)||nz(p.gn).startsWith(st)).slice(0,5).map(p=>p.n);
}
function genMatch(raw){
 const m=N(raw).match(/^(.+?)(OD錠|口腔内崩壊錠|錠|カプセル|散|細粒|顆粒|ドライシロップ|DS|シロップ|内用液|液|テープ|パップ|軟膏|クリーム|ゲル|ローション|点眼液|点鼻液|坐剤)(.*)$/);
 if(!m)return null;
 let g=nz(m[1]).replace(/na$/,"ナトリウム").replace(/k$/,"カリウム").replace(/ca$/,"カルシウム").replace(/mg$/,"マグネシウム");
 const form=m[2],nums=(N(m[3]).replace(/,/g,"").match(/\d+(?:\.\d+)?/g)||[]);
 const c=P.filter(p=>{const gn=nz(p.gn);if(!gn||!(gn.startsWith(g)||g.startsWith(gn)))return false;
  const n=N(p.n);if(!n.includes(form))return false;if(form==="錠"&&/OD錠|口腔内崩壊/.test(n))return false;
  const pn=(n.replace(/,/g,"").match(/\d+(?:\.\d+)?/g)||[]);return nums.every(x=>pn.includes(x))});
 c.sort((a,b)=>a.n.localeCompare(b.n,"ja"));return c[0]||null;
}

/* ================= 用量の照合 ================= */
const fmt=v=>{if(v==null)return "";const r=Math.round(v*1000)/1000;return String(r)};
const fr=a=>a?(a[0]===a[1]?fmt(a[0]):`${fmt(a[0])}〜${fmt(a[1])}`):"";
const CV={mg:{mg:1,g:1000,"μg":0.001},g:{g:1,mg:0.001},"μg":{"μg":1,mg:1000}};
/* 処方の量を添付文書の単位に直す（例：2錠 → 400mg） */
function toLabel(v,u,p,r){
 if(!r||v==null)return null;
 if(u===p.ru)return v*r.k;
 if(r.base==="ing"&&!(u==="g"&&p.ru==="g")){const f=CV[r.u]&&CV[r.u][u];if(f!=null)return v*f}
 if(r.base==="prod"&&u===r.u)return v;
 return null;
}
function labelText(r){
 const s=[];
 if(r.per)s.push(`1回${fr(r.per)}${r.u}`);
 if(r.day)s.push(`1日${fr(r.day)}${r.u}`);
 if(r.times)s.push(`1日${r.times.join("〜")}回`);
 if(r.max)s.push(`1日上限 ${fmt(r.max)}${r.u}`);
 if(r.pmax)s.push(`1回上限 ${fmt(r.pmax)}${r.u}`);
 if(r.ton)s.push("頓用");
 if(r.adj)s.push("適宜増減");
 return s.join("・");
}
function judge(v,lo,hi,max,adj,what){
 const E=1e-6;
 if(lo!=null&&hi!=null){
  if(v>=lo-E&&v<=hi+E)return ["ok","OK",""];
  if(v<lo)return ["warn","要確認",`通常の${what}より少ない`+(adj?"（適宜増減あり）":"")];
  if(max!=null)return v<=max+E?["warn","要確認",`通常の${what}を超えるが上限（${fmt(max)}）以内`]:["warn","要確認",`上限（${fmt(max)}）を超えている`];
  return ["warn","要確認",`通常の${what}を超えている`+(adj?"（適宜増減の範囲か確認）":"")];
 }
 if(max!=null)return v<=max+E?["ok","OK","上限以内"]:["warn","要確認",`上限（${fmt(max)}）を超えている`];
 return ["none","—",""];
}
const STRICT=["食直後・食後必須","食直前","食前","空腹時","就寝前","起床時"];
function timingRow(p,rx){
 const t=rx.timing||"",y=p.y;
 if(!y||!y.k||!y.k.length)return t?{label:"タイミング",rx:t,ref:"用法早見表では指定なし",mk:"none",mt:"—"}:null;
 const u=y.u||"",K=y.k;
 const aft=/食後|食直後/.test(t),bef=/食前|食直前/.test(t),btw=/食間|空腹/.test(t),wake=/起床/.test(t),bed=/就寝|寝る前/.test(t);
 let bad="";
 /* 「睡眠障害は就寝前」のように適応つきの指定は、ほかの適応では当てはまらないので参考にとどめる */
 const condl=/は[^。]*?(就寝|起床|食前|食直前|空腹)/.test(u);
 if(t&&!condl){
  if(K.includes("食直後・食後必須")&&(bef||btw||wake))bad="食後に飲む指定がある";
  else if(K.includes("食直前")&&!/食直前/.test(t)&&!(aft&&/食後/.test(u)))bad="食直前の指定がある";
  else if(K.includes("食前")&&!bef&&!(aft&&/食後/.test(u))&&!(btw&&/食間/.test(u)))bad="食前の指定がある";
  else if(K.includes("空腹時")&&aft&&!/食後/.test(u))bad="空腹時の指定がある";
  else if(K.includes("起床時")&&!wake)bad="起床時の指定がある";
  else if(K.includes("就寝前")&&!bed&&!/朝|夕|食/.test(u))bad="就寝前の指定がある";
 }
 const strict=K.some(k=>STRICT.includes(k));
 const ref=u+(y.w?`（${y.w}）`:"");
 if(!t)return {label:"タイミング",rx:"（読み取れず）",ref,mk:"none",mt:"—"};
 if(bad)return {label:"タイミング",rx:t,ref,mk:"warn",mt:"要確認",note:bad};
 if(!/食|就寝|寝る|起床|空腹/.test(t))return {label:"タイミング",rx:t,ref,mk:"info",mt:"参考"};
 return {label:"タイミング",rx:t,ref,mk:strict?"ok":"info",mt:strict?"OK":"参考"};
}
/* 1つの適応について、処方と添付文書を並べる */
function checkInd(p,ind,rx){
 const rows=[],r=ind&&ind.r;
 let dayL=null;
 if(r&&rx){
  const dU=rx.day&&rx.day[1],pU=rx.per&&rx.per[1];
  if(rx.day&&!(rx.ton&&!rx.times&&!r.day&&!r.max)){
   const v=toLabel(rx.day[0],dU,p,r);dayL=v;
   let lo=null,hi=null;
   if(r.day){lo=r.day[0];hi=r.day[1]}
   else if(r.per&&r.times&&!r.ton){lo=r.per[0]*Math.min(...r.times);hi=r.per[1]*Math.max(...r.times)}
   const ref=r.day?`1日${fr(r.day)}${r.u}`:(lo!=null?`1回${fr(r.per)}${r.u}×1日${r.times.join("〜")}回`:"")+"";
   const ref2=[ref,r.max!=null?`上限 1日${fmt(r.max)}${r.u}`:""].filter(Boolean).join("、")||"1日量の記載なし";
   if(v==null)rows.push({label:"1日量",rx:`${fmt(rx.day[0])}${dU}`,ref:ref2,mk:"none",mt:"—",note:"単位が合わず比べられない"});
   else{const [mk,mt,note]=judge(v,lo,hi,r.max,r.adj,"1日量");rows.push({label:"1日量",rx:`${fmt(rx.day[0])}${dU}`+(dU!==r.u?`（${fmt(v)}${r.u}）`:""),ref:ref2+(r.adj?"（適宜増減）":""),mk,mt,note})}
  }
  if(rx.per&&r.per){
   const v=toLabel(rx.per[0],pU,p,r);
   const ref=`1回${fr(r.per)}${r.u}`+(r.pmax!=null?`、上限 1回${fmt(r.pmax)}${r.u}`:"")+(r.adj?"（適宜増減）":"");
   if(v==null)rows.push({label:"1回量",rx:`${fmt(rx.per[0])}${pU}`,ref,mk:"none",mt:"—",note:"単位が合わず比べられない"});
   else{const [mk,mt,note]=judge(v,r.per[0],r.per[1],r.pmax,r.adj,"1回量");rows.push({label:"1回量",rx:`${fmt(rx.per[0])}${pU}`+(pU!==r.u?`（${fmt(v)}${r.u}）`:""),ref,mk,mt,note})}
  }
  if(rx.times&&r.times){
   const ok=r.times.includes(rx.times);
   rows.push({label:"回数",rx:`1日${rx.times}回`,ref:`1日${r.times.join("〜")}回`+(r.ton?"（頓用）":""),mk:ok?"ok":"warn",mt:ok?"OK":"要確認",note:ok?"":r.ton?"頓用の回数の目安と違う":"添付文書の回数と違う"});
  }
 }
 if(rx){const tr=timingRow(p,rx);if(tr)rows.push(tr);
  if(rx.days||rx.tonN)rows.push({label:"日数",rx:[rx.days?`${rx.days}日分`:"",rx.tonN?`${rx.tonN}回分`:""].filter(Boolean).join("・"),ref:"投与期間の決まりは特殊条件を確認",mk:"none",mt:"—"});
 }
 const doseRows=rows.filter(x=>x.label!=="タイミング"&&x.label!=="日数");
 let st;
 if(rows.some(x=>x.mk==="warn"))st="warn";
 else if(r&&doseRows.some(x=>x.mk==="ok"))st="ok";
 else st="none";
 return {rows,st,dayL,r};
}

/* ================= 外用の照合（回数・1回量・部位・上限・タイミング） =================
   添付文書の用法の文から、回数・1回の滴数や枚数・部位・使用量の上限を読み、処方と並べる。
   読めないものは比べずに、その理由を出す。 */
const TN=s=>N(s).replace(/[〜～]/g,"~").replace(/\s+/g,"");
const CNT="(滴|枚|噴霧|吸入|プッシュ|個|錠|カプセル|本)";
/* [添付文書での名前, 処方の書き方, 添付文書の書き方] */
const SITES=[["背部",/背/,/背部/],["上腕部",/上腕|二の腕|腕/,/上腕/],["下腹部",/下腹/,/下腹部/],["腹部",/腹|おなか/,/(?:^|[^下])腹部/],["胸部",/胸/,/胸部/],["臀部",/臀|尻/,/臀部/],["腰部",/腰/,/腰部/],["腋窩",/腋|脇|わき/,/腋窩/],["手掌",/手掌|手のひら|てのひら/,/手掌/],["足底",/足底|足の裏/,/足底/],["眼瞼",/眼瞼|まぶた/,/眼瞼/],["頭部",/頭/,/頭部|頭皮/],["顔面",/顔/,/顔面/],["爪",/爪/,/爪/],["大腿部",/大腿|太もも|ふともも/,/大腿/]];
const EXW=[["顔",/顔/],["眼",/眼|目/],["口唇",/口唇|唇|くちびる/],["鼻",/鼻/],["口",/口/],["陰部",/陰部|外陰/],["頭",/頭/],["粘膜",/粘膜/]];
function topLabel(t){
 t=TN(t);const o={};let m;
 /* 回数 */
 let lo=Infinity,hi=0,any=false;
 const add=(a,b)=>{lo=Math.min(lo,a);hi=Math.max(hi,b);any=true};
 for(const x of t.matchAll(/1日\s*(\d+)\s*(?:~\s*(\d+|数)\s*)?回/g))add(+x[1],x[2]==="数"?Infinity:+(x[2]||x[1]));
 if(/1日\s*数回|1日に?数回/.test(t))add(1,Infinity);
 for(const x of t.matchAll(/(\d+)\s*~\s*(\d+)\s*回に分(?:割|け)/g))add(+x[1],+x[2]);
 const hh=[...t.matchAll(/(\d+)時間(?:又は|もしくは|または)?(?:(\d+)時間)?(?:毎|ごと)に(?:貼り?(?:替|か)え|交換)/g)];
 for(const x of hh)[x[1],x[2]].filter(Boolean).forEach(v=>{v=+v;if(v===24)add(1,1);else if(v===12)add(2,2)});
 if(/1日\(約24時間\)(?:毎|ごと)/.test(t))add(1,1);
 /* 何日かに1回（2日ごとの貼り替え・週1回の注射など） */
 if((m=t.match(/(\d+)日(?:毎|ごと)に(?:貼り?(?:替|か)え|取り?(?:替|か)え)/))&&+m[1]>1)o.every=+m[1];
 else if(/隔日/.test(t))o.every=2;
 else if((m=t.match(/(\d*)週(?:間)?(?:に)?1回/)))o.every=7*(+m[1]||1);
 if(any)o.times=[lo,hi];
 o.ton=/発現時|発作時|疼痛時|必要時|頓用/.test(t)&&!/1日\s*\d+\s*回(?!を超え)/.test(t.replace(/1日\s*\d+\s*回を?超え/g,""));
 /* 1回量（数で数えるもの） */
 if((m=t.match(new RegExp("1回\\s*(\\d+)\\s*(?:~\\s*(\\d+)\\s*)?"+CNT))))o.per=[+m[1],+(m[2]||m[1]),m[3]];
 o.adj=/適宜増減|増量|減量/.test(t);
 /* 部位（添付文書が場所を決めているとき） */
 const st=SITES.filter(([,,re])=>re.test(t)).map(([k])=>k);
 if(st.length)o.sites=st;
 /* タイミング */
 if((m=t.match(/[^、。]*?(洗顔後|入浴後|入浴前|就寝前|就寝時|起床時|排便後|夜間のみ)/)))o.tm=m[1],o.tmc=m[0].replace(/^(通常|なお)、?/,"").trim();
 /* 上限 */
 const lim=[];
 for(const x of t.matchAll(/[^。]*?(?:1日|1週間?|1回|同時に)[^。]*?\d+(?:\.\d+)?\s*(?:g|枚|mg|mL|本|個)[^。]*?(?:まで|を超え|以内|以下|を限度)[^。]*。?/g))lim.push(x[0].replace(/^[ 、]+/,"").trim());
 if(lim.length)o.lim=[...new Set(lim)];
 if((m=t.match(/1日\s*(\d+)\s*枚\s*(?:まで|を超え|以内|以下)/))||(m=t.match(/同時に\s*(\d+)\s*枚\s*(?:まで|を超え|以内|以下)/)))o.maxSheets=+m[1];
 return o;
}
function topRx(src){
 const t=TN(src),o={};let m;
 if((m=t.match(/1日\s*(\d+)\s*~\s*(\d+)\s*回/)))o.times=[+m[1],+m[2]];
 else if((m=t.match(/1日\s*(\d+)\s*回/)))o.times=[+m[1],+m[1]];
 else if(/1日\s*数回/.test(t))o.times=[1,Infinity];
 if((m=t.match(/(\d+)日(?:に|毎|ごと)1回/))&&+m[1]>1)o.every=+m[1];else if(/隔日/.test(t))o.every=2;else if((m=t.match(/(\d*)週(?:間)?(?:に)?1回/)))o.every=7*(+m[1]||1);
 if((m=t.match(new RegExp("1回\\s*(?:各)?\\s*(\\d+)\\s*(?:~\\s*(\\d+)\\s*)?"+CNT))))o.per=[+m[1],+(m[2]||m[1]),m[3]];
 if((m=t.match(/(?:【部位】|部位\s*[:：]?|〔部位〕|\[部位\])\s*([^\s　【\[]+)/)))o.site=m[1];
 else if((m=t.match(/([^\s0-9]{1,6})に(?:塗布|貼付|塗擦)/))&&!/患部/.test(m[1]))o.site=m[1];
 if((m=t.match(/(洗顔後|入浴後|入浴前|就寝前|寝る前|起床時|排便後|朝|昼|夕|夜)/)))o.tm=m[1];
 const tot=[...t.matchAll(/(?<!1[回日]\s*(?:各)?\s*)(?<![\d.])(\d+(?:\.\d+)?)\s*(g|mL|枚|本|個|瓶)(?![a-zA-Z])/g)];
 if(tot.length)o.total=tot[tot.length-1][1]+tot[tot.length-1][2];
 o.ton=/頓用|頓服|疼痛時|発作時|発現時|必要時|かゆい時|痒い時/.test(t);
 return o;
}
const rngT=a=>a[1]===Infinity?(a[0]===1?"数回":`${a[0]}〜数回`):a[0]===a[1]?`${a[0]}回`:`${a[0]}〜${a[1]}回`;
function checkTop(p,ind,rxp){
 const L=topLabel(ind?ind.t:""),R=topRx(rxp.src||""),rows=[];
 /* 回数 */
 if(R.times&&L.times&&!(R.ton&&L.ton)){
  const ok=R.times[0]>=L.times[0]&&R.times[1]<=L.times[1];
  rows.push({label:"回数",rx:`1日${rngT(R.times)}`,ref:`1日${rngT(L.times)}`+(L.adj?"（適宜増減の記載あり）":""),mk:ok?"ok":"warn",mt:ok?"OK":"要確認",note:ok?"":"添付文書の回数と違う"});
 }else if(L.every&&(R.times||R.every)){
  const ok=R.every===L.every;const ev=d=>d%7===0?(d===7?"週1回":`${d/7}週に1回`):`${d}日に1回`;
  rows.push({label:"回数",rx:R.every?ev(R.every):`1日${rngT(R.times)}`,ref:ev(L.every),mk:ok?"ok":"warn",mt:ok?"OK":"要確認",note:ok?"":`添付文書は${ev(L.every)}`});
 }else if(R.times&&!L.times&&!L.every)rows.push({label:"回数",rx:`1日${rngT(R.times)}`,ref:"回数の決まりなし",mk:"none",mt:"—"});
 /* 1回量 */
 if(R.per&&L.per&&R.per[2]===L.per[2]){
  const ok=R.per[0]>=L.per[0]&&R.per[1]<=L.per[1];
  rows.push({label:"1回量",rx:`1回${R.per[0]===R.per[1]?R.per[0]:R.per[0]+"〜"+R.per[1]}${R.per[2]}`,ref:`1回${L.per[0]===L.per[1]?L.per[0]:L.per[0]+"〜"+L.per[1]}${L.per[2]}`+(L.adj?"（適宜増減の記載あり）":""),mk:ok?"ok":"warn",mt:ok?"OK":"要確認",note:ok?"":"添付文書の1回量と違う"});
 }
 /* 部位 */
 if(R.site){
  const rs=SITES.filter(([,re])=>re.test(R.site)).map(([k])=>k);
  const ex=[];
  for(const l of p.p14||[]){if(typeof l!=="string")continue;for(const s of tx(l).split(/(?<=。)/)){if(!/使用しない|塗布しない|貼付しない|避け|入れない/.test(s))continue;for(const [w,re] of EXW)if(re.test(R.site)&&re.test(s.replace(/洗顔|顔料/g,"")))ex.push(s.trim())}}
  if(L.sites){
   const ok=rs.some(k=>L.sites.includes(k)||(k==="腹部"&&L.sites.includes("下腹部"))||(k==="下腹部"&&L.sites.includes("腹部")));
   rows.push({label:"部位",rx:R.site,ref:L.sites.join("・"),mk:ok?"ok":rs.length?"warn":"none",mt:ok?"OK":rs.length?"要確認":"—",note:ok?"":rs.length?"添付文書の部位と違う":"処方の部位を読み取れない"});
  }else if(ex.length)rows.push({label:"部位",rx:R.site,ref:[...new Set(ex)].join(" "),mk:"warn",mt:"要確認",note:"適用上の注意に使わない部位として書かれている"});
  else rows.push({label:"部位",rx:R.site,ref:"部位の決まりなし（患部）",mk:"none",mt:"—"});
 }
 /* 使用量の上限 */
 if(L.lim){
  let mk="info",mt="参考",note="";
  if(L.maxSheets&&R.per&&R.per[2]==="枚"&&R.times&&R.times[1]!==Infinity&&R.per[1]*R.times[1]>L.maxSheets){mk="warn";mt="要確認";note=`1日${R.per[1]*R.times[1]}枚になり上限を超える`}
  rows.push({label:"上限",rx:R.total?`全量 ${R.total}`:"—",ref:cut(L.lim.join(" "),120),mk,mt,note});
 }
 /* タイミング（参考） */
 if(L.tm||R.tm){
  const same=L.tm&&R.tm&&(L.tm===R.tm||(/就寝|寝る/.test(L.tm)&&/就寝|寝る/.test(R.tm)));
  rows.push({label:"タイミング",rx:R.tm||"（指定なし）",ref:L.tm?L.tmc:"指定なし",mk:same?"ok":"info",mt:same?"OK":"参考",note:""});
 }
 const main=rows.filter(x=>x.label!=="タイミング"&&x.label!=="上限");
 let st;
 if(rows.some(x=>x.mk==="warn"))st="warn";
 else if(main.some(x=>x.mk==="ok"))st="ok";
 else st="none";
 let why="";
 if(st==="none")why=!ind?"電子添文のデータがない":(!L.times&&!L.per&&!L.sites&&!L.every)?"添付文書に回数や量の決まりがない":(!R.times&&!R.per&&!R.site)?"処方から回数や量を読み取れない":"比べられる項目がない";
 return {rows,st,r:null,top:true,why};
}


/* ================= 併用チェック（添付文書 10.1 併用禁忌・10.2 併用注意） =================
   A の併用禁忌・併用注意の表に、B の成分名・商品名が出てくるかを見る（逆も）。
   併用禁忌は赤、併用注意は黄色で出す。
   ・名前の左がカタカナで続くとき（レレバクタム の中の バクタ など）は別の語とみなす
   ・「エルゴタミン・無水カフェイン・…」のような配合剤やパックの成分の一部だけが合うときは数えない
   ・「（注射剤、経口剤、吸入剤…）」と剤形を限っているときは、剤形が違えば参考にとどめる */
const KATA=/[ァ-ヶー]/;
const ROUTEW=/(注射剤|経口剤|内服剤|吸入剤|注腸剤|坐剤|外用剤|点眼剤|点鼻剤|貼付剤)/g;
function routeOf(p){const n=N(p.n);if(/吸入|エアゾール|タービュヘイラー|エリプタ|ディスカス|インヘラー|エアロスフィア|ブリーズヘラー/.test(n))return ["吸入剤"];if(/坐剤/.test(n))return ["坐剤"];if(/注/.test(n))return ["注射剤"];if(/点鼻/.test(n))return ["点鼻剤"];if(/点眼|眼軟膏|眼科/.test(n))return ["点眼剤"];if(/テープ|パップ|パッチ|プラスター/.test(n))return ["貼付剤","外用剤"];if(p.f==="内服")return ["経口剤","内服剤"];return ["外用剤"]}
function ccMatch(A,B,field,kind){
 const out=[],keys=(B.ck||[]).slice().sort((a,b)=>b.length-a.length);
 (A[field]||[]).forEach((e,ei)=>{
  const T=N(e.n);let got=null;
  for(const k of keys){
   let i=-1;
   while((i=T.indexOf(k,i+1))>=0){
    if(i>0&&KATA.test(T[i-1]))continue;
    const a=Math.max(T.lastIndexOf("\n",i),T.lastIndexOf("、",i),T.lastIndexOf("(",i),T.lastIndexOf(")",i),T.lastIndexOf("/",i))+1;
    let b=T.slice(i).search(/[\n、()/]/);b=b<0?T.length:i+b;
    const seg=T.slice(a,b);
    if(seg.includes("・")&&seg.split("・").some(x=>x.trim()&&!keys.some(kk=>x.includes(kk))))continue;
    const la=T.lastIndexOf("\n",i)+1;let lb=T.indexOf("\n",i);lb=lb<0?T.length:lb;
    const nx=T.slice(lb+1).split("\n")[0]||"";
    const wa=Math.max(la,i-40),wb=Math.min(lb,i+k.length+60);
    got={k,line:(wa>la?"…":"")+T.slice(wa,wb)+(wb<lb?"…":(/^[(（]/.test(nx)||nx.length<=20)&&nx?" "+nx:"")};break;
   }
   if(got)break;
  }
  if(!got)return;
  const rw=[...new Set(T.match(ROUTEW)||[])];
  let lv=kind==="併用禁忌"?"ng":"warn",rn="";
  if(rw.length>=2){const r=routeOf(B);if(!r.some(x=>rw.includes(x)||(x==="経口剤"&&rw.includes("内服剤"))||(x==="内服剤"&&rw.includes("経口剤")))){lv="chk";rn=`添付文書は${rw.join("・")}が対象で、この薬は${r[0]}`}}
  out.push({ei,e,k:got.k,line:got.line.trim(),lv,rn,kind});
 });
 return out;
}
function comboHits(cards){
 const cs=cards.filter(c=>c.p),res=[];
 for(let x=0;x<cs.length;x++)for(let y=x+1;y<cs.length;y++){
  const A=cs[x],B=cs[y];if(A.p===B.p)continue;
  const ab=[...ccMatch(A.p,B.p,"cc","併用禁忌"),...ccMatch(A.p,B.p,"ca","併用注意")].map(m=>({...m,from:A,to:B}));
  const ba=[...ccMatch(B.p,A.p,"cc","併用禁忌"),...ccMatch(B.p,A.p,"ca","併用注意")].map(m=>({...m,from:B,to:A}));
  const ms=[...ab,...ba];if(!ms.length)continue;
  res.push({A,B,ms,lv:ms.some(m=>m.lv==="ng")?"ng":ms.some(m=>m.lv==="warn")?"warn":"chk"});
 }
 return res;
}
function comboHTML(cards,CH){
 const cs=cards.filter(c=>c.p);
 let h=`<section class="pane combo" aria-label="併用チェック"><div class="ttl"><h2><svg class="hic" viewBox="0 0 24 24" fill="none" stroke="#2E7FB8" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 17H7A5 5 0 0 1 7 7"/><path d="M15 7h2a5 5 0 0 1 4 8"/><line x1="8" x2="12" y1="12" y2="12"/><line x1="2" x2="22" y1="2" y2="22"/></svg>併用チェック</h2><span>貼った薬どうしを、添付文書の併用禁忌（10.1・赤）と併用注意（10.2・黄色）で照らし合わせます</span></div>`;
 if(cs.length<2)h+=`<p class="cbn">2剤以上を貼ると照らし合わせます。</p>`;
 else if(!CH.length)h+=`<p class="cbn ok"><span class="pill p-ok">なし</span>貼った ${cs.length} 剤のあいだに、併用禁忌・併用注意に当たる組み合わせは見つかりませんでした。</p>`;
 else h+=CH.map(r=>`<div class="cbx${r.lv==="ng"?" ng":r.lv==="warn"?" warn":""}"><div class="cbh"><span class="pill ${r.lv==="ng"?"p-ng":"p-warn"}">${r.lv==="ng"?"併用禁忌":r.lv==="warn"?"併用注意":"要確認"}</span><a href="#${r.A.id}">${nmh(r.A.p.n)}</a><span class="x">×</span><a href="#${r.B.id}">${nmh(r.B.p.n)}</a></div>`+
  r.ms.map(m=>`<div class="cbm"><p class="cbl"><span class="pill ${m.kind==="併用禁忌"?"p-ng":"p-warn"}">${m.kind}</span> <b>${esc(short(m.from.p.n))}の添付文書：</b>${esc(cut(m.line,160))}</p>${m.rn?`<p class="cbr">${esc(m.rn)}。剤形が違うので参考です。</p>`:""}${m.e.s?`<p class="cbs">${esc(m.e.s)}</p>`:""}${m.e.m?`<details><summary>機序・危険因子</summary><p>${esc(m.e.m)}</p></details>`:""}</div>`).join("")+`</div>`).join("");
 const nod=cs.filter(c=>!c.p.rev).map(c=>short(c.p.n));
 h+=`<p class="note">薬の名前と成分名で照らしています。「CYP3Aを強く阻害する薬剤」のような分類の書き方は、例として挙がった薬名でしか拾えません。併用注意も名前が当たったものだけ出します。${nod.length?`電子添文のデータがない薬：${esc(nod.join("・"))}。`:""}</p></section>`;
 return h;
}

/* ================= 患者さんの状態 ================= */
const BAND={"45-60":[45,60],"30-45":[30,45],"lt30":[0,30],"low":[0,60]};
const BANDL={"45-60":"eGFR 45〜60未満","30-45":"eGFR 30〜45未満","lt30":"eGFR 30未満・透析","low":"腎機能低下（eGFR不明）"};
const RW=/eGFR|CLcr|Ccr|CCr|GFR|クレアチニンクリアランス|クレアチニン・クリアランス/i;
const ov=(a,b)=>a[0]<b[1]&&b[0]<a[1];
const tx=l=>typeof l==="string"?l.replace(/^　+/,""):"";
function stripU(t){return N(t).replace(/,/g,"").replace(/mL\/(?:min|分)(?:\/1\.73\s*m(?:2|²))?/gi,"").replace(/\/1\.73\s*m(?:2|²)/gi,"").replace(/\s+/g,"")}
function rng(t){
 t=stripU(t).replace(/≦|=</g,"<=").replace(/≧|=>/g,">=").replace(/＜/g,"<").replace(/＞/g,">").replace(/[～〜~]/g,"~");
 let m;
 if((m=t.match(/(\d+(?:\.\d+)?)(<=|<)[^<>\d]*(?:eGFR|CLcr|Ccr|GFR|クレアチニン)[^<>\d]*(<=|<)(\d+(?:\.\d+)?)/i)))return [+m[1]+(m[2]==="<"?1e-6:0),+m[4]+(m[3]==="<="?1e-6:0)];
 if((m=t.match(/(\d+(?:\.\d+)?)以上(\d+(?:\.\d+)?)未満/)))return [+m[1],+m[2]];
 if((m=t.match(/(\d+(?:\.\d+)?)以上(\d+(?:\.\d+)?)以下/)))return [+m[1],+m[2]+1e-6];
 if((m=t.match(/(\d+(?:\.\d+)?)~(\d+(?:\.\d+)?)/)))return [+m[1],+m[2]+1e-6];
 if((m=t.match(/(?:>=|>)(\d+(?:\.\d+)?)/)||t.match(/(\d+(?:\.\d+)?)以上/)||t.match(/(\d+(?:\.\d+)?)超/)))return [+m[1],1e9];
 if((m=t.match(/<=(\d+(?:\.\d+)?)/)))return [0,+m[1]+1e-6];
 if((m=t.match(/<(\d+(?:\.\d+)?)/)))return [0,+m[1]];
 if((m=t.match(/(\d+(?:\.\d+)?)未満/)))return [0,+m[1]];
 if((m=t.match(/(\d+(?:\.\d+)?)以下/)))return [0,+m[1]+1e-6];
 if(/透析/.test(t))return [0,15];
 return null;
}
/* 7・9.2 の表から、腎機能で分けた行を取り出す */
function renalRows(p){
 if(p._rr)return p._rr;
 const out=[];
 for(const sec of ["p7","p92"]){
  let cur=null,prev="";
  const tbls=[];
  for(const l of p[sec]||[]){if(Array.isArray(l)&&l[0]==="|"){if(!cur){cur={rows:[],ctx:prev};tbls.push(cur)}cur.rows.push(l.slice(1))}else{cur=null;prev=tx(l)}}
  for(const t of tbls){
   const head=t.rows[0]||[];
   const isR=RW.test(head.join(" ")+" "+t.ctx)||t.rows.some(r=>RW.test(r[0]||""));
   if(!isR)continue;
   const capCol=head.length===2&&/1日/.test(head[1]||"")&&/最高|最大|上限|投与量|用量/.test(head[1]||"");
   t.rows.forEach((row,i)=>{if(i===0&&!rng(row[0]||""))return;const r=rng(row[0]||"");if(!r)return;
    let cap=null;if(capCol){const m=N(row[1]||"").replace(/,/g,"").trim().match(/^(\d+(?:\.\d+)?)\s*(mg|g|μg)$/);if(m)cap={v:+m[1],u:m[2]}}
    out.push({r,row,head,ctx:t.ctx,cap,sec})});
  }
 }
 return p._rr=out;
}
function tokFor(p,re){return (p.tk||[]).map(i=>TOK[i]).filter(r=>r&&r.t==="腎機能・肝機能"&&re.test((r.c||"")+(r.sm||"")))}
function firstLines(ls,n){const o=[];for(const l of ls||[]){if(typeof l!=="string")continue;const s=tx(l);if(!s||/^[＜<〈【].*[＞>〉】]$/.test(s))continue;o.push(s);if(o.length>=n)break}return o.join(" ")}
function cut(s,n){s=String(s||"");return s.length>n?s.slice(0,n)+"…":s}

function condHits(p,chk){
 const H=[],C=S.cond,ci=(p.ci||[]).map(tx).filter(Boolean);
 const add=(lv,kind,text,src)=>H.push({lv,kind,text,src});
 /* 腎機能 */
 if(C.renal){
  const band=BAND[C.renal],low=C.renal==="low";
  ci.filter(l=>/(?<!副)腎|透析|eGFR|CLcr|Ccr|クレアチニン/i.test(l)).forEach(l=>{
   const s=stripU(l),m=s.match(/(\d+(?:\.\d+)?)未満/);
   if(m){const th=[0,+m[1]];if(low)add("chk","腎機能",`禁忌：${l}（eGFRが分かれば判定できます）`,"2.禁忌");
    else if(band[1]<=th[1])add("ng","腎機能",`禁忌：${l}`,"2.禁忌");else if(ov(band,th))add("chk","腎機能",`禁忌に当たるかもしれません：${l}`,"2.禁忌")}
   else if(/重篤|重度|高度|腎不全|透析|末期/.test(l)){if(C.renal==="lt30"||low)add("chk","腎機能",`禁忌：${l}（重度・透析に当たるか確認）`,"2.禁忌")}
   else add("chk","腎機能",`禁忌：${l}（程度を確認）`,"2.禁忌");
  });
  const rr=renalRows(p).filter(x=>low?x.r[0]<60:ov(x.r,band));
  rr.forEach(x=>{
   const what=x.head.length>1?x.head.slice(1).join("・"):"";
   let lv="c",text=`${x.row[0]}：${x.row.slice(1).join("／")}`+(what?`（${what}）`:"")+(x.ctx?`　${cut(x.ctx,60)}`:"");
   if(x.cap&&chk&&chk.dayL!=null&&chk.r&&x.cap.u===chk.r.u&&!low){
    if(chk.dayL>x.cap.v+1e-6){lv="chk";text=`腎機能の目安は 1日最高 ${fmt(x.cap.v)}${x.cap.u}。処方は 1日${fmt(chk.dayL)}${chk.r.u}で超えています（${x.row[0]}）`}
    else text=`腎機能の目安 1日最高 ${fmt(x.cap.v)}${x.cap.u} 以内です（${x.row[0]}、処方 1日${fmt(chk.dayL)}${chk.r.u}）`;
   }
   add(lv,"腎機能",text,x.sec==="p7"?"7.用法関連注意":"9.2");
  });
  tokFor(p,/(?<!副)腎|eGFR|CLcr|Ccr|透析|クレアチニン/i).forEach(r=>{const g=rng(r.c||"");if(g&&!low&&!ov(g,band))return;add("c","腎機能",r.sm||r.c,"特殊条件")});
  if(!H.some(h=>h.kind==="腎機能")&&p.p92&&p.p92.length)add("c","腎機能",`9.2 に記載あり：${cut(firstLines(p.p92,2),140)}`,"9.2");
 }
 /* 肝障害（重篤・重度） */
 if(C.hep){
  const hc=ci.filter(l=>/肝/.test(l));
  hc.forEach(l=>add(/重篤|重度|高度|肝不全|非代償|Child-Pugh(分類)?\s*C/i.test(N(l))?"ng":"chk","肝障害",`禁忌：${l}`,"2.禁忌"));
  tokFor(p,/肝/).forEach(r=>add("c","肝障害",r.sm||r.c,"特殊条件"));
  if(!hc.length&&p.p93&&p.p93.length){
   const ls=(p.p93||[]).filter(l=>typeof l==="string").map(tx);const sev=[];
   ls.forEach((l,i)=>{if(/重篤|重度|高度/.test(l)&&sev.length<2)sev.push(l+(ls[i+1]&&!/重篤|重度|高度/.test(ls[i+1])?" "+ls[i+1]:""))});
   add("c","肝障害",`9.3：${cut(sev.length?sev.join(" ／ "):firstLines(p.p93,2),160)}`,"9.3");
  }
 }
 /* 妊娠 */
 if(C.preg){
  const pc=ci.filter(l=>/妊婦|妊娠/.test(l));
  if(pc.length)pc.forEach(l=>add("ng","妊娠",`禁忌：${l}`,"2.禁忌"));
  else if(p.p95&&p.p95.length){const t=firstLines(p.p95,2);add(/投与しないこと(?!が望ましい)/.test(t)?"chk":"c","妊娠",`9.5：${cut(t,160)}`,"9.5")}
 }
 /* 授乳 */
 if(C.nurse){
  const nc=ci.filter(l=>/授乳/.test(l));
  if(nc.length)nc.forEach(l=>add("ng","授乳",`禁忌：${l}`,"2.禁忌"));
  else if(p.p96&&p.p96.length)add("c","授乳",`9.6：${cut(firstLines(p.p96,2),160)}`,"9.6");
 }
 /* 糖尿病（禁忌文・9.1から拾う。糖尿病性ケトアシドーシスや1型糖尿病の記載は除く） */
 if(C.dm){
  const dmEx=/糖尿病性(ケトアシドーシス|昏睡|壊疽)|1型糖尿病|インスリン依存型|若年型糖尿病|ブリットル型|糖尿病を有する患者では/;
  ci.filter(l=>/糖尿病/.test(l)&&!dmEx.test(l)).forEach(l=>{
   const plain=/糖尿病の患者|糖尿病の既往歴/.test(l)&&!/アリスキレン|血管病変|蛋白尿|アルブミン尿|重症/.test(l);
   add(plain?"ng":"chk","糖尿病",`禁忌：${l}`,"2.禁忌");
  });
  (p.p91||[]).filter(l=>typeof l==="string").map(tx).filter(l=>/糖尿病/.test(l)&&!dmEx.test(l)).forEach(l=>add("c","糖尿病",`9.1：${cut(l,160)}`,"9.1"));
 }
 /* 8疾患 */
 for(const i of C.dz){const c=p.kc&&p.kc[i];if(!c)continue;const nm=D.H[i][0];
  const src=(c.src||[]).map(s=>cut(N(s[2]).replace(/\s+/g," "),140)).join(" ／ ");
  add(c.lv==="禁"?"ng":"c",nm,(c.lv==="禁"?"禁忌：":"慎重投与：")+src,(c.src&&c.src[0]&&c.src[0][1])||"疾患禁忌")}
 const ord={ng:0,chk:1,c:2};H.sort((a,b)=>ord[a.lv]-ord[b.lv]);
 /* 同じ文が腎機能と肝障害の両方に当たるときは1行にまとめる */
 const out=[];for(const h of H){const d=out.find(x=>x.text===h.text);if(d){if(!d.kind.split("・").includes(h.kind))d.kind+="・"+h.kind}else out.push(h)}
 return out;
}

/* ================= カード ================= */
/* ================= 疾患の候補提示 =================
   貼った薬の中に、その疾患の治療薬があったら候補だけ出す。自動ではチェックしない。
   対象薬は採用薬データにある薬だけを、電子添文の「効能又は効果」で確認して選んだ
   （2026-12-20に全品目と照合。採用薬にない薬からは候補は出ない。
   SGLT2阻害薬＝心不全のように別の病気でも使う薬は原則拾わず、
   拾うものは候補にその旨を書く。QT延長は候補を出さない。消化性潰瘍はPPI・P-CABから候補を出す）。
   ほかの薬にその疾患の禁忌・慎重投与があるときだけ出す。 */
const DZ_GUESS=[
 {dz:"緑内障",form:/点眼/,note:"点眼薬では閉塞隅角かどうか分かりません。薬歴で確認してください。",
  g:["ラタノプロスト","トラボプロスト","タフルプロスト","ビマトプロスト","チモロール","カルテオロール","ブリンゾラミド","ドルゾラミド","ブリモニジン","リパスジル","オミデネパグ","セペタプロスト"],
  n:["キサラタン","トラバタンズ","セタネオ","ルミガン","ミケラン","トルソプト","グラナテック","エイベリス"]},
 {dz:"前立腺肥大",note:"高血圧症など、別の病気で使う薬も含まれます。",
  g:["タムスロシン","シロドシン","ナフトピジル","セルニルトン","ウラピジル"],
  n:["デュタステリド錠0.5mgAV","エブランチル","エルサメット"]},
 {dz:"喘息・COPD",form:/吸入|ディスカス|タービュ|レスピマット|エリプタ|ブリーズヘラー|インヘラー|エアゾール|ジェヌエア|ツイストヘラー|ヘラー/,
  g:["フルチカゾン","ブデソニド","シクレソニド","サルメテロール","ホルモテロール","インダカテロール","オロダテロール","ビランテロール","チオトロピウム","グリコピロニウム","ウメクリジニウム","プロカテロール"],
  n:["アドエア","シムビコート","レルベア","テリルジー","スピリーバ","ウルティブロ","アノーロ","フルティフォーム","オルベスコ","パルミコート","メプチン","スピオルト","ビレーズトリ"]},
 {dz:"喘息・COPD",note:"アレルギー性鼻炎など、別の病気で使う薬も含まれます。",
  g:["プランルカスト","テオフィリン","ツロブテロール","モンテルカスト","イブジラスト"],
  n:["オノン","ケタス"]},
 {dz:"パーキンソン病",note:"レストレスレッグス症候群など、パーキンソン病以外の病気・状態で使う薬も含まれます。",
  g:["レボドパ","セレギリン","ラサギリン","サフィナミド","エンタカポン","イストラデフィリン","ドロキシドパ","プラミペキソール","ロピニロール","ロチゴチン","トリヘキシフェニジル","オピカポン","カベルゴリン"],
  n:["マドパー","スタレボ","ニュープロ","エフピー","アジレクト","エクフィナ","ノウリアスト","アーテン","ゾニサミドOD錠","オンジェンティス"]},
 {dz:"てんかん",note:"鎮静など、別の目的で使う薬も含まれます。",
  g:["レベチラセタム","ラコサミド","ペランパネル","フェニトイン","フェノバルビタール","クロバザム","トピラマート","クロナゼパム"],
  n:["ビムパット","フィコンパ","アレビアチン","マイスタン","ガバペン錠","ランドセン","リボトリール","エクセグラン","ゾニサミド錠"]},
 {dz:"心不全",note:"心房細動・高血圧症・慢性腎臓病など、別の病気で使う薬も含まれます。",
  g:["ベルイシグアト","イバブラジン","ピモベンダン","ジゴキシン","トルバプタン","フィネレノン","サクビトリル"],
  n:["ベリキューボ","コララン","ジゴシン","ケレンディア","エンレスト"]},
 {dz:"消化性潰瘍",note:"逆流性食道炎や、潰瘍の再発抑制でも使う薬です。",
  g:["エソメプラゾール","オメプラゾール","ラベプラゾール","ランソプラゾール","ボノプラザン"],
  n:["タケキャブ","ネキシウム","パリエット"]}
];
function dzMatch(r,p){
 const nm=N(p.n);
 if(r.form&&!r.form.test(nm))return false;
 const hay=N((p.gn||"")+" "+nm);
 return r.g.concat(r.n).some(k=>hay.includes(k));
}
function dzGuesses(cards){
 if(S.mode!=="rx")return [];
 const out=[],seen=new Set();
 for(const r of DZ_GUESS){
  const i=D.H.findIndex(h=>h[0]===r.dz);
  if(i<0||seen.has(i)||S.cond.dz.has(i)||S.dzNo.has(i))continue;
  const mk=cards.filter(c=>c.p&&dzMatch(r,c.p));
  if(!mk.length)continue;
  const aff=cards.filter(c=>c.p&&!mk.includes(c)&&c.p.kc&&c.p.kc[i]);
  if(!aff.length)continue;
  seen.add(i);
  out.push({i,name:r.dz,note:r.note||"",mk:[...new Set(mk.map(c=>short(c.p.n)))],aff:[...new Set(aff.map(c=>short(c.p.n)))]});
 }
 return out;
}
function guessHTML(cards){
 const gs=dzGuesses(cards);
 if(!gs.length)return "";
 return `<section class="pane guess" aria-label="疾患の候補"><div class="ttl"><h2>疾患の候補</h2><span>貼った薬から予想した候補です。自動ではチェックしません。薬歴で確認して、合っていれば入れてください。</span></div>`+
 gs.map(x=>`<div class="gitem"><span class="ic" aria-hidden="true">${ICON[x.name]||""}</span><p>「${esc(x.mk.join("」「"))}」があるので <b>${esc(x.name)}</b> の可能性。チェックを入れると「${esc(x.aff.slice(0,3).join("」「"))}」${x.aff.length>3?`ほか${x.aff.length-3}剤`:""}の禁忌・慎重投与を確認します。${x.note?esc(x.note):""}</p><button type="button" class="b2 pri" data-dzadd="${x.i}">チェックを入れる</button><button type="button" class="b2" data-dzno="${x.i}">違う</button></div>`).join("")+
 `</section>`;
}

const HYP=/過敏症/;
const GHEAD=/^[＜<〈【].*[＞>〉】]$/;
function alertsOf(p){
 const out=[];
 (p.w||[]).forEach(l=>{if(typeof l!=="string")return;const s=tx(l);if(!s)return;out.push(GHEAD.test(s)?{gl:s}:{kind:"警告",text:s,d:dep(l)})});
 (p.ci||[]).forEach(l=>{if(typeof l!=="string")return;const s=tx(l);if(!s||HYP.test(s))return;out.push(GHEAD.test(s)?{gl:s}:{kind:"禁忌",text:s,d:dep(l)})});
 /* 見出しだけが続く・最後が見出しのときは見出しを落とす */
 return out.filter((x,i)=>!x.gl||(out[i+1]&&!out[i+1].gl));
}
const dep=l=>(String(l).match(/^　*/)[0].length);

/* ================= 重複（同じ働きの薬・同じ成分） ================= */
/* data.json の P[].dup = {k:[成分名], g:[同効薬グループID]}、D.DUP = {g:{ID:グループ名}, x:[[名前,[ID,ID]]]}（webapps/dup_groups.py） */
function dupHits(cards){
 const cs=cards.filter(c=>c.p&&c.p.dup),res=[],DG=(D.DUP||{}).g||{};
 const same=new Map();
 cs.forEach(c=>(c.p.dup.k||[]).forEach(k=>{if(!same.has(k))same.set(k,[]);same.get(k).push(c)}));
 const sameSets=[];
 for(const [k,arr] of same){if(arr.length<2)continue;const one=arr.every(c=>c.p===arr[0].p);res.push({kind:"同じ成分",label:one?`${k}（同じ薬が${arr.length}行）`:k,cards:arr});sameSets.push(new Set(arr))}
 const covered=arr=>sameSets.some(s=>arr.every(c=>s.has(c)));
 const grp=new Map();
 cs.forEach(c=>(c.p.dup.g||[]).forEach(g=>{if(!grp.has(g))grp.set(g,[]);grp.get(g).push(c)}));
 for(const [g,arr] of grp){if(arr.length<2||covered(arr))continue;res.push({kind:"重複",label:DG[g]||g,cards:arr})}
 for(const [name,gs] of ((D.DUP||{}).x||[])){
  const arr=cs.filter(c=>(c.p.dup.g||[]).some(g=>gs.includes(g)));
  const hasAll=gs.every(g=>arr.some(c=>(c.p.dup.g||[]).includes(g)));
  if(hasAll&&arr.length>=2&&!covered(arr))res.push({kind:"重複",label:name,cards:arr});
 }
 return res;
}
function dupHTML(DH){
 if(!DH.length)return "";
 return `<section class="pane combo dup" aria-label="重複チェック"><div class="ttl"><h2><svg class="hic" viewBox="0 0 24 24" fill="none" stroke="#2E7FB8" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>重複チェック</h2><span>同じ働きの薬（同効薬）や同じ成分が、貼った処方の中に2つ以上あります</span></div>`+
  DH.map(r=>`<div class="cbx warn"><div class="cbh"><span class="pill p-warn">${r.kind}</span><b>${esc(r.label)}</b></div><p class="cbl">${r.cards.map(c=>`<a href="#${c.id}">${nmh(c.p.n)}</a>`).join(`<span class="x">・</span>`)}</p></div>`).join("")+
  `<p class="note">わざと一緒に出している処方もあります。重なっていてよいか確認してください。</p></section>`;
}

function buildCards(){
 const cards=[];
 if(S.mode==="rx"){
  const {items}=parseRx(S.text);
  items.forEach((it,i)=>cards.push(card(it,i)));
  S.combo=comboHits(cards);
  for(const r of S.combo)for(const [me,ot] of [[r.A,r.B],[r.B,r.A]]){
   const kinds=[...new Set(r.ms.map(m=>m.kind))];
   kinds.forEach(kind=>me.hits.push({lv:kind==="併用禁忌"?(r.lv==="chk"?"chk":"ng"):"warn",kind,text:`${short(ot.p.n)}と${kind}`+(r.lv==="chk"?"（剤形が違うので参考）":""),src:kind==="併用禁忌"?"添付文書 10.1":"添付文書 10.2"}));
   if(r.lv==="ng"&&me.st!=="ng"){me.st0=me.st;me.st="ng"}else if(r.lv!=="ng"&&!["ng","look"].includes(me.st))me.st="warn";
  }
  S.dup=dupHits(cards);
  for(const r of S.dup)for(const me of r.cards){
   const ot=[...new Set(r.cards.filter(c=>c!==me).map(c=>short(c.p.n)))];
   me.hits.push({lv:"warn",kind:r.kind,text:(ot.length?`${ot.join("・")}と`:"")+`${r.kind}（${r.label}）`,src:"同効薬グループ表"});
   if(!["ng","look"].includes(me.st))me.st="warn";
  }
 }else{S.combo=[];S.dup=[];if(S.sel!=null)cards.push(card({p:P[S.sel],name:P[S.sel].n,dose:"",rx:null,look:true},0))}
 return cards;
}
function card(it,i){
 const p=it.p,c={id:"c"+i,it,p};
 c.key=i+":"+(p?p.i:"x");
 if(!p){c.st="unk";c.near=near(it.name);return c}
 const inds=p.inds||[];
 const rx=it.look?null:it.rx;
 c.alerts=alertsOf(p);
 c.tok=(p.tk||[]).map(i=>TOK[i]).filter(Boolean);
 const topical=p.f!=="内服";
 if(rx&&inds.length){
  c.chk=inds.map(ind=>topical?checkTop(p,ind,rx):checkInd(p,ind,rx));
  let k=S.ind[c.key];
  let sure=k!=null;
  if(k==null){const pn=N(p.n);k=inds.findIndex(x=>x.n&&x.n.length<=6&&pn.includes(N(x.n)));sure=k>=0;if(k<0)k=0}
  if(k>=inds.length)k=0;c.k=k;
  const cur=c.chk[k];c.rows=cur.rows;c.st=cur.st;
  if(topical){if(cur.st==="none")c.why=cur.why}
  else if(!cur.r)c.why=inds[k].why||"添付文書の用量の文を機械で読み切れなかった";
  c.sure=sure;
  /* 適応がいくつもあり、まだ選ばれていなくて、適応によって結果が変わるときは、判定を決めずに先に選んでもらう */
  c.pick=!sure&&inds.length>1&&cur.st!=="ok"&&new Set(c.chk.map(indSum)).size>1;
  const alt=c.chk.findIndex((x,j)=>j!==k&&x.st==="ok");
  if(cur.st==="warn"&&alt>=0)c.hint=`「${inds[alt].n}」の用量なら合っています。`;
 }else if(rx){c.st="none";c.why="電子添文のデータがない";c.rows=[];const tr=timingRow(p,rx);if(tr)c.rows.push(tr)}
 else c.st="look";
 c.hits=condHits(p,c.chk?c.chk[c.k]:null);
 if(c.hits.some(h=>h.lv==="ng"))c.st0=c.st,c.st="ng";
 else if(c.hits.some(h=>h.lv==="chk")&&c.st!=="look")c.st="warn";
 return c;
}
/* 適応1つ分の結果を短い言葉にする（選ぶボタンに出す） */
function indSum(x){
 if(x.st==="ok")return "OK";
 const w=x.rows.filter(r=>r.mk==="warn");
 if(!w.length)return "照合なし（添付文書の文を確認）";
 const per=w.some(r=>r.label==="1回量");
 return w.filter(r=>!(r.label==="1日量"&&per&&/少ない/.test(r.note))).map(r=>{
  const n=r.note||"",v=/以内/.test(n)?"が通常より多い（上限以内）":/上限/.test(n)&&/超え/.test(n)?"が上限を超える":/少ない/.test(n)?"が通常より少ない":/超え/.test(n)?"が通常より多い":/違う/.test(n)?"が違う":"："+n;
  return `${r.label}${v}（添付文書 ${cut(r.ref.replace(/（(適宜増減[^）]*)）/,"・$1"),40)}）`}).join("、");
}
/* 判定の印。適応を選ぶ前は「適応を選ぶ」。患者さんの状態や併用で確認が要るときはそちらを優先する */
const pickOnly=c=>!!c.pick&&c.st!=="ng"&&!(c.hits||[]).some(h=>["ng","chk","warn"].includes(h.lv));
const pillOf=c=>pickOnly(c)?["p-pick","適応を選ぶ"]:ST[c.st];
const ST={ng:["p-ng","禁忌に該当"],warn:["p-warn","要確認"],ok:["p-ok","OK"],none:["p-none","照合なし"],unk:["p-none","データなし"],look:["p-info","1剤を調べる"]};
const short=n=>N(n).replace(/「[^」]*」/g,"").replace(/(錠|カプセル|散|細粒|顆粒|ドライシロップ|シロップ|内用液|OD錠).*$/,"").trim()||n;
const nmh=n=>esc(n).replace(/「[^」]*」/g,m=>`<span class="mk">${m}</span>`);

function linesHTML(ls){
 let h="",tb=null;
 const flush=()=>{if(tb){h+=`<table class="lt">${tb.map(r=>`<tr>${r.map(c=>`<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</table>`;tb=null}};
 for(const l of ls||[]){
  if(Array.isArray(l)){(tb=tb||[]).push(l.slice(1));continue}
  flush();const d=Math.min(dep(l),3);h+=`<p class="s${d?" i"+d:""}">${esc(tx(l))}</p>`;
 }
 flush();return h;
}
function sect(t,ls,n){
 if(!ls||!ls.length)return null;
 const k=n||4;
 if(ls.length<=k+1)return {t,h:linesHTML(ls)};
 return {t,h:linesHTML(ls.slice(0,k))+`<details><summary>続きを読む（あと ${ls.length-k} 行）</summary>${linesHTML(ls.slice(k))}</details>`};
}
function others(p,c){
 const o=[];
 const hyp=(p.ci||[]).filter(l=>typeof l==="string"&&HYP.test(l));
 if(hyp.length)o.push({t:"禁忌（過敏症）",h:linesHTML(hyp)});
 if(p.y)o.push({t:"用法早見表",h:`<p>${esc(p.y.k.join("・"))}：<b>${esc(p.y.u)}</b></p>${p.y.w?`<p class="s">理由：${esc(p.y.w)}</p>`:""}<p class="s">${esc(p.y.src)}</p>`});
 if(!c.it.look&&p.inds&&p.inds.length)o.push({t:"用法・用量（全文）",h:p.inds.map(x=>`<p><b>${esc(x.n)}</b></p><p class="s" style="white-space:pre-line">${esc(x.t)}</p>`).join("")});
 [["用法関連注意（7）","p7"],["合併症・既往歴等（9.1）","p91"],["腎機能障害（9.2）","p92"],["肝機能障害（9.3）","p93"],["妊婦（9.5）","p95"],["授乳婦（9.6）","p96"],["適用上の注意（14）","p14"]].forEach(([t,k])=>{const s=sect(t,p[k]);if(s)o.push(s)});
 (p.hk||[]).forEach(i=>{const r=D.HAI[i];if(r)o.push({t:"配合剤",h:`<p>${esc(r["主成分"])}</p><p><b>1日量 ${esc(r["1日量"])}　${esc(r["1日回数"])}</b></p>${r["タイミング・注意"]?`<p class="s">${esc(r["タイミング・注意"])}</p>`:""}`})});
 if(p.ih!=null&&D.INH[p.ih]){const r=D.INH[p.ih];o.push({t:"吸入薬の標準用法",h:`<p style="white-space:pre-line"><b>${esc(r.u)}</b></p><p class="s">1日吸入数 ${esc(r.day)}　1本 ${esc(r.per)}</p>${r.pt?`<p class="s">${esc(r.pt)}</p>`:""}`})}
 if(p.dm!=null&&D.DM[p.dm]){const r=D.DM[p.dm];o.push({t:"糖尿病の配合剤",h:`<p>${esc(r["主成分（1錠中）"])}</p><p><b>1日 ${esc(r["1日量（最大）"])}　${esc(r["1日回数"])}　${esc(r["タイミング"])}</b></p>${r["注意"]?`<p class="s">${esc(r["注意"])}</p>`:""}`})}
 return o;
}
function cardHTML(c){
 const it=c.it,p=c.p;
 if(!p)return `<article class="card" id="${c.id}"><div class="ch"><div><h3>${esc(it.name)}</h3><p class="meta">${esc(it.dose||"")}</p></div><div class="cr"><span class="pill big p-none">データなし</span></div></div><p class="reason m">採用薬のデータにない名前です。${c.near&&c.near.length?`近い採用品：${esc(c.near.join("、"))}。`:""}綴りを確かめるか、「1剤を調べる」で探してください。</p></article>`;
 const [sc,stt]=pillOf(c);
 const O=S.open[c.key]||{};
 const spOpen=O.sp!=null?O.sp:(c.st==="ng"||c.hits.some(h=>h.src==="特殊条件"&&h.lv!=="c"));
 let h=`<article class="card${c.st==="ng"?" ng":""}" id="${c.id}"><div class="ch"><div style="min-width:0"><h3>${nmh(p.n)}</h3>`;
 h+=`<p class="meta">${esc([p.gn,p.cls].filter(Boolean).join("・"))}${p.rev?`　電子添文 ${esc(p.rev)} 版`:""}</p>`;
 h+=`<p class="meta">${it.look?"":`処方：<b style="color:var(--c-ink)">${esc(it.dose||"（用法の行が読み取れません）")}</b>　`}<a href="${SHIRYO}#drug-${esc(p.yj)}" target="_blank" rel="noopener">資料まとめで開く</a>${p.url?`<a href="${esc(p.url)}" target="_blank" rel="noopener">電子添文（PMDA）</a>`:""}</p></div>`;
 h+=`<div class="cr">${c.tok.length?`<button type="button" class="spb" data-a="sp" data-k="${c.key}" aria-expanded="${spOpen}">特殊条件 ${c.tok.length}</button>`:""}${c.st!=="look"?`<span class="pill big ${sc}">${stt}</span>`:""}</div></div>`;
 /* 適応の選択（判定より先に目に入る場所に置く） */
 const inds=p.inds||[];
 if(!it.look&&c.chk&&inds.length>1){
  h+=c.pick?`<div class="pick" role="group" aria-label="適応を選ぶ"><b class="pq">どの適応の処方ですか？</b><span class="ps">適応で用法・用量が違います。押すと、その適応で照合します。</span>`+inds.map((x,j)=>`<button type="button" class="pb" data-a="ind" data-k="${c.key}" data-j="${j}"><b>${esc(x.n)}</b><small class="${c.chk[j].st}">${esc(indSum(c.chk[j]))}</small></button>`).join("")+`</div>`
   :`<div class="inds top"><span>照合する適応</span>`+inds.map((x,j)=>`<button type="button" class="ib" data-a="ind" data-k="${c.key}" data-j="${j}" aria-pressed="${j===c.k}" title="${esc(x.n)}"><span class="d ${c.chk[j].st}"></span>${esc(cut(x.n,34))}</button>`).join("")+`</div>`;
 }
 /* ひとこと */
 const rs=[];
 if(it.note)rs.push(["m",it.note]);
 if(c.st==="ng"){const ks=[...new Set(c.hits.filter(x=>x.lv==="ng").map(x=>x.kind))];const kc=ks.filter(k=>k!=="併用禁忌");
  if(kc.length)rs.push(["n",`選んだ患者さんの状態が禁忌に当たります（${kc.join("・")}）。`]);
  if(ks.includes("併用禁忌"))rs.push(["n","一緒に貼った薬と併用禁忌です。上の併用チェックで確認してください。"])}
 if(c.hits.some(x=>x.kind==="併用注意"))rs.push(["w","一緒に貼った薬と併用注意です。上の併用チェックで確認してください。"]);
 if(c.hits.some(x=>x.kind==="重複"||x.kind==="同じ成分"))rs.push(["w","同じ働きの薬・同じ成分が重なっています。上の重複チェックで確認してください。"]);
 if(!c.pick&&c.rows&&c.rows.some(r=>r.mk==="warn"))rs.push(["w",(inds.length>1?`「${cut(inds[c.k||0].n,24)}」として照合　`:"")+c.rows.filter(r=>r.mk==="warn").map(r=>`${r.label}：${r.note||"添付文書と違う"}`).join("。")+"。"]);
 if(c.hits.some(x=>x.lv==="chk"&&x.kind!=="併用禁忌"))rs.push(["w","患者さんの状態で確認が必要な記載があります。"]);
 if(c.hits.some(x=>x.lv==="chk"&&x.kind==="併用禁忌"))rs.push(["w","一緒に貼った薬が併用禁忌の欄に出てきます（剤形が違うので参考）。上の併用チェックで確認してください。"]);
 if(c.why&&!it.look&&!c.pick)rs.push(["m",`照合なし：${c.why}。添付文書の用法の文を下に出しています。`]);
 rs.forEach(([k,t])=>h+=`<p class="reason ${k}">${esc(t)}</p>`);
 /* 当てはまる */
 if(c.hits.length){
  h+=`<div class="band hits"><span class="bh">この患者さんに当てはまる</span>`+c.hits.map(x=>`<div class="it"><span class="pill ${x.lv==="ng"?"p-ng":x.lv==="chk"||x.lv==="warn"?"p-warn":"p-hit"}">${kindIc(x.kind)?`<span class="ic" aria-hidden="true">${kindIc(x.kind)}</span>`:""}${esc(x.kind)}</span><span>${esc(x.text)}<small style="color:#7A5A20;margin-left:6px">${esc(x.src||"")}</small></span></div>`).join("")+`</div>`;
 }
 /* 警告・禁忌 */
 if(c.alerts.length){
  const real=c.alerts.filter(x=>!x.gl);const lim=4;const all=O.al||real.length<=lim+1;
  let n=0;const shown=[];
  for(const x of c.alerts){if(!x.gl){if(!all&&n>=lim)break;n++}shown.push(x)}
  while(shown.length&&shown[shown.length-1].gl)shown.pop();
  h+=`<div class="band alerts">`+shown.map(x=>x.gl?`<span class="gl">${esc(x.gl)}</span>`:`<div class="it"><span class="pill p-ng">${x.kind}</span><span>${esc(x.text)}</span></div>`).join("")+(real.length>lim+1?`<button type="button" class="lnk" data-a="al" data-k="${c.key}">${all?"たたむ":`ほか ${real.length-lim} 件をすべて表示`}</button>`:"")+`</div>`;
 }
 /* 照合 */
 if(!it.look&&!c.pick&&(c.rows&&c.rows.length||inds.length)){
  h+=`<div class="rxz">`;
  if(c.hint)h+=`<p class="hint">${esc(c.hint)}</p>`;
  if(c.rows&&c.rows.length)h+=`<div class="tw"><table class="rx"><thead><tr><th scope="col">項目</th><th scope="col">処方</th><th scope="col">添付文書</th><th scope="col">判定</th></tr></thead><tbody>`+c.rows.map(r=>`<tr><th scope="row">${esc(r.label)}</th><td class="v">${esc(r.rx)}</td><td class="r">${esc(r.ref)}</td><td class="j"><div><span class="pill p-${r.mk}">${esc(r.mt)}</span>${r.note?`<small>${esc(r.note)}</small>`:""}</div></td></tr>`).join("")+`</tbody></table></div>`;
  const ind=inds[c.k||0];
  if(ind){const used=c.chk&&(c.chk[c.k].r||c.chk[c.k].top&&c.chk[c.k].st!=="none");h+=`<p class="src">${used?"照合に使った文":"添付文書の用法・用量"}（${esc(ind.n)}）：${esc(cut(ind.t,used?300:600))}</p>`}
  if(c.chk&&c.chk[c.k].r)h+=`<p class="src">読み取った値：${esc(labelText(c.chk[c.k].r))}。1${esc(p.ru||"")} = ${esc(fmt(c.chk[c.k].r.k))}${esc(c.chk[c.k].r.u)} として計算（${esc(p.comp||"")}）。</p>`;
  h+=`</div>`;
 }
 if(it.look){
  h+=`<div class="lbl"><h4>添付文書の用法・用量</h4>`+(inds.length?inds.map(x=>`<div class="lb"><b>${esc(x.n)}</b><p>${esc(x.t)}</p></div>`).join(""):`<p class="src">電子添文のデータがありません。</p>`);
  if(p.y)h+=`<p class="src">タイミング：${esc(p.y.k.join("・"))}　${esc(p.y.u)}${p.y.w?`（${esc(p.y.w)}）`:""}　${esc(p.y.src)}</p>`;
  h+=`</div>`;
 }
 /* 特殊条件 */
 if(c.tok.length){
  const kinds={};c.tok.forEach(r=>kinds[r.t]=(kinds[r.t]||0)+1);
  h+=`<div class="fold sp"><button type="button" data-a="sp" data-k="${c.key}" aria-expanded="${spOpen}"><span>特殊条件（${c.tok.length}件）</span><small>${esc(Object.entries(kinds).map(([k,n])=>`${k} ${n}`).join("・"))}</small></button>`;
  if(spOpen)h+=`<div class="fb">`+c.tok.map(r=>`<div class="gi"><b>${esc(r.t)}${r.st?`<br>${esc(r.st)}`:""}</b><div><p><b>${esc(r.c)}</b></p><p class="s">${esc(r.sm)}</p>${r.o?`<details><summary>添付文書の原文（${esc(r.f)}）</summary><p>${esc(r.o)}</p></details>`:""}</div></div>`).join("")+`</div>`;
  h+=`</div>`;
 }
 /* その他 */
 const ot=others(p,c);
 if(ot.length){
  const oo=!!O.ot;
  h+=`<div class="fold"><button type="button" data-a="ot" data-k="${c.key}" aria-expanded="${oo}"><span>その他の注意（${ot.length}件）</span><small>${esc(ot.map(x=>x.t.replace(/（.*）/,"")).join("・"))}</small></button>`;
  if(oo)h+=`<div class="fb">`+ot.map(x=>`<div class="gi"><b>${esc(x.t)}</b><div>${x.h}</div></div>`).join("")+`</div>`;
  h+=`</div>`;
 }
 return h+`</article>`;
}

/* ================= 画面 ================= */
/* 見つけやすくするための印（Lucide のアイコン・ISCライセンス。どのPCでも同じ形で出る） */
const ICP={"併用禁忌": "<path d=\"M9 17H7A5 5 0 0 1 7 7\"/><path d=\"M15 7h2a5 5 0 0 1 4 8\"/><line x1=\"8\" x2=\"12\" y1=\"12\" y2=\"12\"/><line x1=\"2\" x2=\"22\" y1=\"2\" y2=\"22\"/>", "腎機能": "<path d=\"M10.165 6.598C9.954 7.478 9.64 8.36 9 9s-1.521.954-2.402 1.165A6 6 0 0 0 8 22c7.732 0 14-6.268 14-14a6 6 0 0 0-11.835-1.402\"/><path d=\"M5.341 10.62a4 4 0 1 0 5.279-5.28\"/>", "肝障害": "<path d=\"M14 2v6a2 2 0 0 0 .245.96l5.51 10.08A2 2 0 0 1 18 22H6a2 2 0 0 1-1.755-2.96l5.51-10.08A2 2 0 0 0 10 8V2\"/><path d=\"M6.453 15h11.094\"/><path d=\"M8.5 2h7\"/>", "妊娠": "<path d=\"M10 16c.5.3 1.2.5 2 .5s1.5-.2 2-.5\"/><path d=\"M15 12h.01\"/><path d=\"M19.38 6.813A9 9 0 0 1 20.8 10.2a2 2 0 0 1 0 3.6 9 9 0 0 1-17.6 0 2 2 0 0 1 0-3.6A9 9 0 0 1 12 3c2 0 3.5 1.1 3.5 2.5s-.9 2.5-2 2.5c-.8 0-1.5-.4-1.5-1\"/><path d=\"M9 12h.01\"/>", "授乳": "<path d=\"M8 2h8\"/><path d=\"M9 2v2.789a4 4 0 0 1-.672 2.219l-.656.984A4 4 0 0 0 7 10.212V20a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2v-9.789a4 4 0 0 0-.672-2.219l-.656-.984A4 4 0 0 1 15 4.788V2\"/><path d=\"M7 15a6.47 6.47 0 0 1 5 0 6.47 6.47 0 0 0 5 0\"/>", "緑内障": "<path d=\"M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0\"/><circle cx=\"12\" cy=\"12\" r=\"3\"/>", "前立腺肥大": "<path d=\"M7 16.3c2.2 0 4-1.83 4-4.05 0-1.16-.57-2.26-1.71-3.19S7.29 6.75 7 5.3c-.29 1.45-1.14 2.84-2.29 3.76S3 11.1 3 12.25c0 2.22 1.8 4.05 4 4.05\"/><path d=\"M12.56 6.6A11 11 0 0 0 14 3.02c.5 2.5 2 4.9 4 6.5s3 3.5 3 5.5a6.98 6.98 0 0 1-11.91 4.97\"/>", "喘息・COPD": "<path d=\"M12.8 19.6A2 2 0 1 0 14 16H2\"/><path d=\"M17.5 8a2.5 2.5 0 1 1 2 4H2\"/><path d=\"M9.8 4.4A2 2 0 1 1 11 8H2\"/>", "パーキンソン病": "<path d=\"M4 16v-2.38C4 11.5 2.97 10.5 3 8c.03-2.72 1.49-6 4.5-6C9.37 2 10 3.8 10 5.5c0 3.11-2 5.66-2 8.68V16a2 2 0 1 1-4 0\"/><path d=\"M20 20v-2.38c0-2.12 1.03-3.12 1-5.62-.03-2.72-1.49-6-4.5-6C14.63 6 14 7.8 14 9.5c0 3.11 2 5.66 2 8.68V20a2 2 0 1 0 4 0\"/><path d=\"M16 17h4\"/><path d=\"M4 13h4\"/>", "QT延長": "<path d=\"M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2\"/>", "心不全": "<path d=\"M2 9.5a5.5 5.5 0 0 1 9.591-3.676.56.56 0 0 0 .818 0A5.49 5.49 0 0 1 22 9.5c0 2.29-1.5 4-3 5.5l-5.492 5.313a2 2 0 0 1-3 .019L5 15c-1.5-1.5-3-3.2-3-5.5\"/>", "てんかん": "<path d=\"M15.914 4a1.5 1.5 0 0 0-2.474-1.561l-9 9A1.5 1.5 0 0 0 5.5 14h4.002a.5.5 0 0 1 .471.666L8.086 20a1.5 1.5 0 0 0 2.475 1.56l9-9A1.5 1.5 0 0 0 18.5 10h-3.997a.5.5 0 0 1-.472-.667z\"/>", "消化性潰瘍": "<path d=\"M3 2v7c0 1.1.9 2 2 2h4a2 2 0 0 0 2-2V2\"/><path d=\"M7 2v20\"/><path d=\"M21 15V2a5 5 0 0 0-5 5v6c0 1.1.9 2 2 2zm0 0v7\"/>", "糖尿病": "<path d=\"M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z\"/>"};
const ICON=Object.fromEntries(Object.entries(ICP).map(([k,v])=>[k,`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">${v}</svg>`]));
const kindIc=k=>k.split("・").map(x=>ICON[x]||ICON[k]||"").filter((v,i,a)=>v&&a.indexOf(v)===i).join("");
function drawCond(){
 const C=S.cond;
 const cb=(id,l,note,on)=>`<label class="cb${on?" on":""}"><input type="checkbox" data-c="${id}"${on?" checked":""}><span class="ic" aria-hidden="true">${ICON[l]||""}</span><b>${esc(l)}</b>${note?`<small>${esc(note)}</small>`:""}</label>`;
 const n=(C.renal?1:0)+(C.hep?1:0)+(C.preg?1:0)+(C.nurse?1:0)+(C.dm?1:0)+C.dz.size;
 return `<section class="pane cond" aria-label="患者さんの状態"><div class="ttl"><div style="display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 12px"><h2>患者さんの状態</h2><span>薬歴で分かっていることにチェック。当てはまる記載をカードの一番上に出します。貼った薬から疾患の候補も出します（自動ではチェックしません）。</span></div>${n?`<button type="button" class="b3" id="cclr">選んだ ${n} 件を外す</button>`:""}</div>`+
 `<div class="row"><label for="renal" class="rl"><span class="ic" aria-hidden="true">${ICON["腎機能"]}</span>腎機能</label><select id="renal" class="${C.renal?"on":""}">${[["","指定なし"],["low","低下あり（eGFR不明）"],["45-60","eGFR 45〜60未満"],["30-45","eGFR 30〜45未満"],["lt30","eGFR 30未満・透析"]].map(([v,l])=>`<option value="${v}"${C.renal===v?" selected":""}>${l}</option>`).join("")}</select><span class="vsep" aria-hidden="true"></span>`+
 cb("hep","肝障害","重篤・重度",C.hep)+cb("preg","妊娠","可能性あり",C.preg)+cb("nurse","授乳","授乳中",C.nurse)+`</div>`+
 `<div class="row"><span class="lab">疾患</span>`+D.H.map((h,i)=>h[0]==="QT延長"?"":cb("dz"+i,h[0],h[1],C.dz.has(i))).join("")+cb("dm","糖尿病","既往歴含む",C.dm) /* QT延長は画面に出さない（2026-12-20 ユーザー判断） */+`</div></section>`;
}
function focusKey(){const a=document.activeElement;if(!a||!$("#main").contains(a))return null;return a.id?"#"+a.id:a.dataset.c?`[data-c="${a.dataset.c}"]`:a.dataset.a?`[data-a="${a.dataset.a}"][data-k="${a.dataset.k}"]${a.dataset.j?`[data-j="${a.dataset.j}"]`:""}`:null}
function render(){
 if(!D)return;
 const fk=focusKey();
 const cards=buildCards();
 let h=drawCond()+guessHTML(cards);
 if(S.mode==="rx"){
  const {items,ign}=parseRx(S.text);
  $("#plog").textContent=items.length?`${items.length} 剤を読み取りました`+(ign?`（読み飛ばした行 ${ign}）`:"")+"。":"薬の名前の行と、用法の行（1日○錠　1日○回　毎食後　○日分）を読み取ります。";
 }
 if(cards.length&&S.mode==="rx"){
  const cnt=k=>cards.filter(c=>k==="pick"?pickOnly(c):c.st===k&&!pickOnly(c)).length;
  const parts=[["ng","禁忌に該当"],["warn","要確認"],["pick","適応を選ぶ"],["ok","問題なし"],["none","照合なし"],["unk","データなし"]].filter(([k])=>cnt(k)).map(([k,l])=>`${l} ${cnt(k)}剤`);
  h+=`<section class="pane sum" aria-label="まとめ"><div class="ttl"><h2><svg class="hic" viewBox="0 0 24 24" fill="none" stroke="#2E7FB8" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="8" height="4" x="8" y="2" rx="1" ry="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="m9 14 2 2 4-4"/></svg>${esc(parts.join("・"))}</h2><span>${cards.length} 剤。カードを押すとその薬へ移ります</span></div><div class="chips">`+
   cards.map(c=>{const [sc,st]=pillOf(c);const ak=c.alerts?[...new Set(c.alerts.filter(x=>!x.gl).map(x=>x.kind))].join("・"):"";return `<a href="#${c.id}"><span class="pill ${sc}">${st}</span><span style="font-weight:500">${esc(short(c.p?c.p.n:c.it.name))}</span>${ak?`<em>${esc(ak)}</em>`:""}</a>`}).join("")+`</div></section>`;
 }
 if(S.mode==="rx"&&cards.length)h+=dupHTML(S.dup||[])+comboHTML(cards,S.combo||[]);
 if(cards.length)h+=cards.map(cardHTML).join("");
 else h+=`<div class="empty">${S.mode==="rx"?(S.text.trim()?"薬の名前が読み取れませんでした。1行に1剤の名前、その下に用法の行がある形で貼ってください。":"左の欄に処方を貼り付けると、薬ごとのカードがここに並びます。"):"左の欄に薬の名前を入れて、候補から選んでください。"}</div>`;
 $("#main").innerHTML=h;
 if(fk){const el=$("#main").querySelector(fk);if(el)el.focus({preventScroll:true})}
 if(S.mode==="lk")drawCands();
}
function cands(){
 const q=nz(S.q);if(!q)return [];
 const out=[];for(const p of P){const k=p.key;if(k.indexOf(q)<0)continue;out.push([p.nk.startsWith(q)?0:p.nk.includes(q)?1:2,p])}
 out.sort((a,b)=>a[0]-b[0]||a[1].n.localeCompare(b[1].n,"ja"));return out.slice(0,40).map(x=>x[1]);
}
function drawCands(){
 const cs=cands();
 $("#cands").innerHTML=S.q?(cs.length?cs.map(p=>`<button type="button" class="cand" role="listitem" data-i="${p.i}" aria-pressed="${S.sel===p.i}"><b>${nmh(p.n)}</b><small>${esc([p.gn,p.cls].filter(Boolean).join("・"))}</small></button>`).join(""):`<p class="note">当たる薬がありません。名前の一部や成分名でも探せます。</p>`):"";
}

/* ================= 操作 ================= */
let tmr=0;
$("#rx").addEventListener("input",e=>{S.text=e.target.value;if(!S.text.trim())S.dzNo.clear();clearTimeout(tmr);tmr=setTimeout(render,180)});
/* 貼り付け欄は中身に合わせて高さが伸びる（上限は画面の7割、超えたらスクロール） */
const fitRx=()=>{const t=$("#rx");t.style.height="auto";t.style.height=t.scrollHeight+2+"px"};
["input","change"].forEach(e=>$("#rx").addEventListener(e,fitRx));
document.querySelectorAll("[data-ex]").forEach(b=>b.addEventListener("click",()=>{S.text=EX[b.dataset.ex];$("#rx").value=S.text;fitRx();S.ind={};S.open={};if(b.dataset.ex==="b")S.cond.renal="30-45";render()}));
$("#clr").addEventListener("click",()=>{S.text="";$("#rx").value="";fitRx();S.ind={};S.open={};S.dzNo.clear();render();$("#rx").focus()});
const setMode=m=>{S.mode=m;$("#mRx").setAttribute("aria-pressed",m==="rx");$("#mLk").setAttribute("aria-pressed",m==="lk");$("#fRx").hidden=m!=="rx";$("#fLk").hidden=m!=="lk";render();(m==="rx"?$("#rx"):$("#q")).focus()};
$("#mRx").addEventListener("click",()=>setMode("rx"));
$("#mLk").addEventListener("click",()=>setMode("lk"));
$("#q").addEventListener("input",e=>{S.q=e.target.value;drawCands()});
$("#q").addEventListener("keydown",e=>{if(e.key==="Enter"){const c=cands()[0];if(c){S.sel=c.i;render()}}});
$("#cands").addEventListener("click",e=>{const b=e.target.closest(".cand");if(!b)return;S.sel=+b.dataset.i;render()});
$("#main").addEventListener("change",e=>{const t=e.target;
 if(t.id==="renal"){S.cond.renal=t.value;render();return}
 const c=t.dataset.c;if(!c)return;
 if(c.startsWith("dz")){const i=+c.slice(2);t.checked?S.cond.dz.add(i):S.cond.dz.delete(i)}else S.cond[c]=t.checked;
 render();
});
$("#main").addEventListener("click",e=>{
 if(e.target.closest("#cclr")){S.cond={renal:"",hep:false,preg:false,nurse:false,dz:new Set()};S.dzNo.clear();render();return}
 const dzAdd=e.target.closest("[data-dzadd]");
 if(dzAdd){S.cond.dz.add(+dzAdd.dataset.dzadd);render();const cb=$("#main").querySelector(`[data-c="dz${dzAdd.dataset.dzadd}"]`);if(cb)cb.focus({preventScroll:true});return}
 const dzNo=e.target.closest("[data-dzno]");
 if(dzNo){S.dzNo.add(+dzNo.dataset.dzno);render();return}
 const b=e.target.closest("[data-a]");if(!b)return;
 const k=b.dataset.k,a=b.dataset.a,O=S.open[k]=S.open[k]||{};
 if(a==="ind"){S.ind[k]=+b.dataset.j}
 else if(a==="sp"){O.sp=b.getAttribute("aria-expanded")!=="true"}
 else if(a==="ot"){O.ot=!O.ot}
 else if(a==="al"){O.al=!O.al}
 render();
});
})();
