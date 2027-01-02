/* 処方日数カレンダー（ヘッダーの「処方日数カレンダー」、または #calendar で開く）
   - 7の倍数の印（7日後〜91日後）は、いつも今日から数える。服用開始日を変えても動かない
   - 服用期間は開始日を含む。終わりの日＝開始日＋日数－1（1/2から28日分 → 1/2〜1/29）
   - 必要日数＝「この日まで」－開始日＋1－残薬（その日の分も含む）
   - 日付は「1970/1/1から何日目か」の整数で計算する（時差や夏時間で1日ずれない）
   - 入力した内容は送信も保存もしない。処方チェックの画面・データとは関係なく動く */
(function(){
"use strict";
const $=s=>document.querySelector(s);
const MARK_MAX=91,STRONG=[14,28,56],PRESET=Array.from({length:13},(_,i)=>(i+1)*7),Y0=2022,Y1=2099,WD="日月火水木金土";

/* ================= 日付 ================= */
const dn=(y,m,d)=>Date.UTC(y,m-1,d)/864e5;
const ymd=n=>{const t=new Date(n*864e5);return{y:t.getUTCFullYear(),m:t.getUTCMonth()+1,d:t.getUTCDate(),w:t.getUTCDay()}};
const today=()=>{const t=new Date();return dn(t.getFullYear(),t.getMonth()+1,t.getDate())};
const p2=x=>String(x).padStart(2,"0");
const iso=n=>{const t=ymd(n);return `${t.y}-${p2(t.m)}-${p2(t.d)}`};
const fromIso=s=>{const m=/^(\d{4})-(\d\d)-(\d\d)$/.exec(s||"");return m&&+m[1]>=Y0&&+m[1]<=Y1?dn(+m[1],+m[2],+m[3]):null};
const mon=n=>{const t=ymd(n);return t.y*12+t.m-1};
/* 年は、基準の年と違うときだけ付ける */
const md=(n,ry)=>{const t=ymd(n);return `${t.y!==ry?t.y+"/":""}${t.m}/${t.d}`};
const wd=n=>WD[ymd(n).w];

/* ================= 祝日（今の祝日法。振替休日・国民の休日を含む） ================= */
const HC={};
function holidays(y){
  if(HC[y])return HC[y];
  const h=new Map(),add=(m,d,s)=>h.set(dn(y,m,d),s);
  const nth=(m,k)=>{const w=ymd(dn(y,m,1)).w;return 1+(8-w)%7+(k-1)*7};           // 第k月曜
  const eq=b=>Math.floor(b+0.242194*(y-1980)-Math.floor((y-1980)/4));                // 春分・秋分（1980〜2099年の計算式）
  add(1,1,"元日");add(1,nth(1,2),"成人の日");add(2,11,"建国記念の日");add(2,23,"天皇誕生日");add(3,eq(20.8431),"春分の日");
  add(4,29,"昭和の日");add(5,3,"憲法記念日");add(5,4,"みどりの日");add(5,5,"こどもの日");add(7,nth(7,3),"海の日");add(8,11,"山の日");
  add(9,nth(9,3),"敬老の日");add(9,eq(23.2488),"秋分の日");add(10,nth(10,2),"スポーツの日");add(11,3,"文化の日");add(11,23,"勤労感謝の日");
  const base=[...h.keys()].sort((a,b)=>a-b);
  for(const n of base)if(ymd(n).w===0){let k=n+1;while(h.has(k))k++;h.set(k,"振替休日")}   // 日曜に当たったら次の平日
  for(const n of base)if(base.includes(n+2)&&!h.has(n+1))h.set(n+1,"国民の休日");           // 祝日にはさまれた日
  return HC[y]=h;
}
const holiday=n=>holidays(ymd(n).y).get(n)||"";
const yearEnd=n=>{const t=ymd(n);return t.m===12&&t.d>=29?"年末":t.m===1&&t.d<=3?"年始":""};

/* ================= 計算 ================= */
/* 数字の欄：全角でもよい。空欄は empty、整数でない・範囲外は null */
const num=(s,empty,min)=>{const t=String(s??"").normalize("NFKC").replace(/\s/g,"");if(!t)return empty;return /^\d{1,3}$/.test(t)&&+t>=min?+t:null};
const period=(start,days)=>({from:start,to:start+days-1,next:start+days});
function need(start,goal,left){const all=goal-start+1;return{all,days:Math.max(0,all-left),over:Math.max(0,left-all)}}

/* 休みの目安：日曜・祝日・年末年始（土曜は数えない）。医療機関ごとの休診日は分からない */
const closed=n=>ymd(n).w===0||!!holiday(n)||!!yearEnd(n);
/* 次の日が休みのとき、薬が切れる前に受診できる最後の日。休みが続くときは、さかのぼって休みでない日。なければ null */
function visitBy(p,now){const lo=Math.max(p.from,now);let n=p.to;while(n>=lo&&closed(n))n--;return n>=lo?n:null}

/* ================= 画面 ================= */
const T=today();
const S={today:T,start:T,days:28,goal:null,left:0,view:mon(T),cur:null};
const sec=document.createElement("section");sec.id="cal";sec.hidden=true;sec.setAttribute("aria-label","処方日数カレンダー");
sec.innerHTML=`
<div class="cal-top"><h2>処方日数カレンダー</h2><p>7日後・14日後・28日後などの印は、今日から数えています。</p></div>
<div class="cal-cols">
<div class="cal-in">
  <div class="cal-box">
    <div class="cal-f"><label for="calStart" class="w">服用開始日</label><input type="date" id="calStart" min="${Y0}-01-01" max="${Y1}-12-31"><button type="button" class="cal-b" id="calToday">今日</button></div>
  </div>
  <div class="cal-box">
    <div class="cal-h"><h3>何日分で、いつまで飲む？</h3></div>
    <div class="cal-days" role="group" aria-label="よく使う日数">${PRESET.map(d=>`<button type="button" class="cal-b" data-d="${d}">${d}</button>`).join("")}</div>
    <div class="cal-f"><label for="calDays" class="w">日数</label><input class="n" id="calDays" inputmode="numeric" autocomplete="off" maxlength="4"><span class="cal-lab">日分</span></div>
    <div class="cal-r take" id="calR1" aria-live="polite"></div>
  </div>
  <div class="cal-box">
    <div class="cal-h"><h3>この日まで飲むには、何日分？</h3><button type="button" class="cal-b s" id="calClr">消す</button></div>
    <div class="cal-f"><label for="calGoal" class="w">この日まで</label><input type="date" id="calGoal" min="${Y0}-01-01" max="${Y1}-12-31"></div>
    <div class="cal-f"><label for="calLeft" class="w">残薬</label><input class="n" id="calLeft" inputmode="numeric" autocomplete="off" maxlength="4" placeholder="0"><span class="cal-lab">日分</span></div>
    <div class="cal-r goal" id="calR2" aria-live="polite"></div>
  </div>
</div>
<div class="cal-view">
  <div class="cal-nav"><div><button type="button" class="cal-b" id="calPrev">‹ 前の月</button><button type="button" class="cal-b" id="calNow">今月</button><button type="button" class="cal-b" id="calNext">次の月 ›</button></div>
  <p class="cal-tip">カレンダーの日を押すと、「この日まで」に入ります。</p>
  <div class="cal-key"><span><i class="k1"></i>飲む期間</span><span><i class="k2"></i>この日まで</span></div></div>
  <div id="calM"></div>
</div>
</div>
<p class="cal-foot">開始日と終わりの日も1日に数えます。年末年始（12/29〜1/3）は祝日ではありませんが、休診の目安として書いています。「受診」の日は、日曜・祝日・年末年始を休みとして出しています（土曜は休みに数えていません）。実際の休診日は医療機関で確かめてください。先の年の春分の日・秋分の日は計算で出した日です。<br>入力した内容は送信も保存もしません。</p>`;
document.querySelector(".wrap").after(sec);

/* 色を塗る期間：日数の分。「この日まで」が入っていれば、色はその日で止める（日数が空なら、その日まで塗る） */
function paint(){
  if(S.start==null)return null;
  const g=S.goal!=null&&S.goal>=S.start?S.goal:null,p=S.days!=null?period(S.start,S.days):null;
  return p?{from:p.from,to:g==null?p.to:Math.min(p.to,g)}:g!=null?{from:S.start,to:g}:null;
}
function month(k){
  const y=Math.floor(k/12),m=k%12+1,a=dn(y,m,1),z=dn(m===12?y+1:y,m===12?1:m+1,1)-1,w0=ymd(a).w;
  const pr=paint();
  let h=`<table class="cal-m"><caption>${y}年${m}月</caption><thead><tr>${[...WD].map((c,i)=>`<th scope="col"${i===0?' class="sun"':i===6?' class="sat"':""}><span>${c}</span></th>`).join("")}</tr></thead><tbody><tr>${"<td></td>".repeat(w0)}`;
  for(let n=a;n<=z;n++){
    const t=ymd(n),hol=holiday(n),ye=hol?"":yearEnd(n),df=n-S.today,c=[];
    if(n===S.today)c.push("today");
    const inp=pr&&n>=pr.from&&n<=pr.to;
    if(inp){c.push("take");if(n===pr.from)c.push("first");if(n===pr.to)c.push("last")}
    if(n===S.goal)c.push("goal");
    const mk=n===S.today?'<em class="now">今日</em>':df>0&&df<=MARK_MAX&&df%7===0?`<em${STRONG.includes(df)?' class="hi"':""}>${df}日後</em>`:"";
    const sub=[];
    if(inp&&n===pr.from)sub.push('<span class="edge">開始</span>');
    if(inp&&n===pr.to&&n!==S.goal)sub.push('<span class="edge">終わり</span>');
    if(n===S.goal)sub.push('<span class="gl">この日まで</span>');
    if(hol)sub.push(`<span class="hol">${hol}</span>`);if(ye)sub.push(ye);
    if(t.w===0&&n>a)h+="</tr><tr>";
    h+=`<td data-n="${iso(n)}"${c.length?` class="${c.join(" ")}"`:""}${hol?` title="${hol}"`:""}><div class="cal-d"><b${hol||t.w===0?' class="sun"':t.w===6?' class="sat"':""}>${t.d}</b>${mk}</div><div class="cal-s">${sub.join(" ")}</div><button type="button" class="cal-t" tabindex="${n===S.cur?0:-1}" aria-label="${t.m}月${t.d}日（${WD[t.w]}）を「この日まで」に入れる"${n===S.goal?' aria-pressed="true"':""}></button></td>`;
  }
  return h+"<td></td>".repeat(6-ymd(z).w)+"</tr></tbody></table>";
}
const first=k=>dn(Math.floor(k/12),k%12+1,1);
const box=(id,err,html)=>{const e=$(id);e.classList.toggle("err",err);e.innerHTML=html};
function draw(){
  const ty=ymd(S.today).y,bad=(id,b)=>$(id).setAttribute("aria-invalid",b);
  bad("#calStart",S.start==null);bad("#calDays",S.days==null);bad("#calLeft",S.left==null);
  sec.querySelectorAll("[data-d]").forEach(b=>b.setAttribute("aria-pressed",+b.dataset.d===S.days));
  if(S.start==null)box("#calR1",true,"<b>服用開始日を入れてください</b>");
  else if(S.days==null)box("#calR1",true,"<b>日数は1〜999の数字で入れてください</b>");
  else{
    const p=period(S.start,S.days),sy=ymd(p.from).y,ey=ymd(p.to).y,nh=holiday(p.next)||yearEnd(p.next),d1=n=>`${md(n,ey)}（${wd(n)}）`;
    let w="";
    if(p.next>S.today&&closed(p.next)){
      const v=visitBy(p,S.today),a=`${md(p.next,ey)}は休みです。薬は${d1(p.to)}まで。`;
      w=`<p class="cal-w">${v==null?`${a}<strong>休みの前に受診できる日がありません</strong>`:`${a}${v===p.to?"":`${md(p.to,ey)}も休みなので、`}<strong>${d1(v)}までに受診</strong>`}</p>`;
    }
    box("#calR1",false,`<b>${md(p.from,ty)}<small>（${wd(p.from)}）</small>～${md(p.to,sy)}<small>（${wd(p.to)}）</small></b><span>${S.days}日分。次は${md(p.next,ey)}（${wd(p.next)}${nh?"・"+nh:""}）から</span>${w}`);
  }
  if(S.start==null)box("#calR2",true,"<b>服用開始日を入れてください</b>");
  else if(S.goal==null)box("#calR2",false,"<span>「この日まで」を選ぶと、必要な日数が出ます。残薬は空欄なら0日分です。</span>");
  else if(S.goal<S.start)box("#calR2",true,"<b>「この日まで」が服用開始日より前です</b>");
  else if(S.left==null)box("#calR2",true,"<b>残薬は0〜999の数字で入れてください</b>");
  else{
    const r=need(S.start,S.goal,S.left),sy=ymd(S.start).y,span=`${md(S.start,ty)}～${md(S.goal,sy)}の${r.all}日分`;
    box("#calR2",false,`<b>${r.days}日分</b><span>${span}${!S.left?"（残薬なし）":` － 残薬${S.left}日分${r.over?`。残薬で足りて、${r.over}日分あまります`:r.days?"":"。残薬でちょうど足ります"}`}</span>`);
  }
  /* Tabで止まるのは1日だけ。そこから矢印キーで動く */
  const a=first(S.view),z=first(S.view+2)-1,see=n=>n!=null&&n>=a&&n<=z;
  if(!see(S.cur))S.cur=[S.goal,S.start,S.today,a].find(see);
  const fc=$("#calM").contains(document.activeElement);
  $("#calM").innerHTML=month(S.view)+month(S.view+1);
  if(fc)$('#calM .cal-t[tabindex="0"]').focus({preventScroll:true});
  $("#calPrev").disabled=S.view<=Y0*12;$("#calNext").disabled=S.view>=Y1*12+10;$("#calNow").disabled=S.view===mon(S.today);
}
/* 開始日が見えている2か月の外なら、その月を出す */
const seeStart=()=>{if(S.start!=null){const k=mon(S.start);if(k<S.view||k>S.view+1)S.view=Math.min(k,Y1*12+10)}};
const setStart=n=>{S.start=n;$("#calStart").value=iso(n);seeStart();draw()};
$("#calStart").value=iso(S.start);$("#calDays").value=S.days;
$("#calStart").addEventListener("input",e=>{S.start=fromIso(e.target.value);seeStart();draw()});
$("#calToday").addEventListener("click",()=>setStart(S.today));
$("#calDays").addEventListener("input",e=>{S.days=num(e.target.value,null,1);draw()});
sec.querySelectorAll("[data-d]").forEach(b=>b.addEventListener("click",()=>{S.days=+b.dataset.d;$("#calDays").value=S.days;draw()}));
$("#calGoal").addEventListener("input",e=>{S.goal=fromIso(e.target.value);draw()});
$("#calM").addEventListener("click",e=>{const td=e.target.closest("td[data-n]");if(!td)return;S.goal=S.cur=fromIso(td.dataset.n);$("#calGoal").value=td.dataset.n;draw()});
$("#calM").addEventListener("keydown",e=>{
  const d={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7}[e.key];if(!d||e.ctrlKey||e.altKey||e.metaKey)return;
  e.preventDefault();const n=S.cur+d;if(n<dn(Y0,1,1)||n>dn(Y1,12,31))return;
  S.cur=n;const k=mon(n);if(k<S.view)S.view=k;else if(k>S.view+1)S.view=k-1;draw();
});
$("#calLeft").addEventListener("input",e=>{S.left=num(e.target.value,0,0);draw()});
$("#calClr").addEventListener("click",()=>{S.goal=null;S.left=0;$("#calGoal").value="";$("#calLeft").value="";draw();$("#calGoal").focus()});
$("#calPrev").addEventListener("click",()=>{S.view--;draw()});
$("#calNext").addEventListener("click",()=>{S.view++;draw()});
$("#calNow").addEventListener("click",()=>{S.view=mon(S.today);draw()});
/* 開いたまま日付が変わったら、今日と印を新しくする。開始日が「今日」のままなら一緒に進める */
function roll(){const t=today();if(t===S.today)return;const o=S.today;S.today=t;if(S.view===mon(o))S.view=mon(t);if(S.start===o)setStart(t);else draw()}
setInterval(roll,30000);["focus","pageshow"].forEach(e=>addEventListener(e,roll));document.addEventListener("visibilitychange",roll);

/* ================= 処方チェックとの切り替え ================= */
const TITLE=document.title,wrap=$(".wrap"),foot=$("#foot");
const nav=$("#head .app-nav"),nCheck=nav.querySelector("a"),nCal=nav.querySelector('a[href="#calendar"]');
let on=false,keep=0;
function sync(){
  const v=location.hash==="#calendar";if(v===on)return;
  if(v)keep=scrollY;
  on=v;sec.hidden=!v;wrap.hidden=v;foot.hidden=v;document.body.classList.toggle("cal-on",v);
  document.title=v?"処方日数カレンダー":TITLE;
  const [a,b]=v?[nCal,nCheck]:[nCheck,nCal];a.setAttribute("aria-current","page");b.removeAttribute("aria-current");
  if(v)roll();
  if(v||!location.hash)scrollTo(0,v?0:keep);
}
/* カレンダーから戻るときは読み込み直さない（貼った処方を残す） */
nCheck.addEventListener("click",e=>{if(!on||e.ctrlKey||e.metaKey||e.shiftKey||e.button)return;e.preventDefault();history.pushState(null,"",location.pathname+location.search);sync()});
addEventListener("hashchange",sync);addEventListener("popstate",sync);
draw();sync();
window.CAL={closed,visitBy,dn,ymd,iso,holidays,holiday,yearEnd,period,need,num};
})();
