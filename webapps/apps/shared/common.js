
/* 処方チェック・資料まとめ 共通：文字の正規化とヘッダー */
(function(){
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const kata=s=>String(s??"").replace(/[ぁ-ゖ]/g,c=>String.fromCharCode(c.charCodeAt(0)+96));
/* 検索・照合用：全角→半角、ひらがな→カタカナ、小文字、記号と空白を除く */
const nz=s=>kata(String(s??"").normalize("NFKC").toLowerCase()).replace(/[\s・\-ー－「」()（）［］\[\]〔〕]/g,"");

/* 2つのアプリの場所。同じ github.io の下に並ぶので相対パスで行き来する */
const SYOHOU="../syohou-check-list/",SHIRYO="../shiryo-matome/";
const LOGO='<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 11l3 3 8-8"/><path d="M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9"/></svg>';
const LOGO2='<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>';

/* ナビの線アイコン（Lucide・ISCライセンス。どのPCでも同じ形で出る） */
const NIC={"calendar": "<path d=\"M8 2v4\"/><path d=\"M16 2v4\"/><rect width=\"18\" height=\"18\" x=\"3\" y=\"4\" rx=\"2\"/><path d=\"M3 10h18\"/>", "syohou": "<rect width=\"8\" height=\"4\" x=\"8\" y=\"2\" rx=\"1\" ry=\"1\"/><path d=\"M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2\"/><path d=\"m9 14 2 2 4-4\"/>", "shiryo": "<path d=\"M12 5v16\"/><path d=\"M20.001 19A2 2 0 0 0 22 17V5a2 2 0 0 0-1.999-2L16 3.002A5 5 0 0 0 12 5a5 5 0 0 0-4-2H4a2 2 0 0 0-2 2v12a2 2 0 0 0 1.999 2H8a5 5 0 0 1 4 2 5 5 0 0 1 4-2z\"/>", "list-naifuku": "<path d=\"m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7\"/><path d=\"m8.5 8.5 7 7\"/>", "list-tokushu": "<path d=\"M13 5h8\"/><path d=\"M13 12h8\"/><path d=\"M13 19h8\"/><path d=\"m3 17 2 2 4-4\"/><path d=\"m3 7 2 2 4-4\"/>", "list-kinki": "<circle cx=\"12\" cy=\"12\" r=\"10\"/><path d=\"M4.929 4.929 19.07 19.071\"/>", "list-haigou": "<path d=\"M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83z\"/><path d=\"M2 12a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 12\"/><path d=\"M2 17a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 17\"/>", "list-shouni": "<path d=\"M10 16c.5.3 1.2.5 2 .5s1.5-.2 2-.5\"/><path d=\"M15 12h.01\"/><path d=\"M19.38 6.813A9 9 0 0 1 20.8 10.2a2 2 0 0 1 0 3.6 9 9 0 0 1-17.6 0 2 2 0 0 1 0-3.6A9 9 0 0 1 12 3c2 0 3.5 1.1 3.5 2.5s-.9 2.5-2 2.5c-.8 0-1.5-.4-1.5-1\"/><path d=\"M9 12h.01\"/>", "list-gaiyo": "<path d=\"M10 2v6L4.5 18a2 2 0 0 0 1.8 3h11.4a2 2 0 0 0 1.8-3L14 8V2\"/><path d=\"M8.5 2h7\"/><path d=\"M7 16h10\"/>", "list-jin": "<path d=\"M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z\"/>", "list-kasan": "<rect width=\"16\" height=\"20\" x=\"4\" y=\"2\" rx=\"2\"/><line x1=\"8\" x2=\"16\" y1=\"6\" y2=\"6\"/><line x1=\"8\" x2=\"8\" y1=\"11\" y2=\"11\"/><line x1=\"12\" x2=\"12\" y1=\"11\" y2=\"11\"/><line x1=\"16\" x2=\"16\" y1=\"11\" y2=\"11\"/><line x1=\"8\" x2=\"8\" y1=\"15\" y2=\"15\"/><line x1=\"12\" x2=\"12\" y1=\"15\" y2=\"15\"/><line x1=\"16\" x2=\"16\" y1=\"15\" y2=\"15\"/><line x1=\"8\" x2=\"8\" y1=\"19\" y2=\"19\"/><line x1=\"12\" x2=\"12\" y1=\"19\" y2=\"19\"/><line x1=\"16\" x2=\"16\" y1=\"19\" y2=\"19\"/>", "list-kyunyu": "<path d=\"M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2\"/><path d=\"M9.6 4.6A2 2 0 1 1 11 8H2\"/><path d=\"M12.6 19.4A2 2 0 1 0 14 16H2\"/>", "list-dm": "<path d=\"M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z\"/>", "list-ag": "<rect width=\"14\" height=\"14\" x=\"8\" y=\"8\" rx=\"2\"/><path d=\"M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2\"/>"};
const nic=k=>`<svg class="nic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${NIC[k]}</svg>`;
/* app: "syohou" | "shiryo"。cur は資料まとめで今開いているタブ */
function header(app,cur){
  const me=app==="syohou";
  const brand=me
    ?`<a class="app-brand" href="./"><span class="app-logo">${LOGO}</span><span><h1>鑑査用 処方チェック</h1><p>初期鑑査・鑑査・投薬前の確認に</p></span></a>`
    :`<a class="app-brand" href="./"><span class="app-logo">${LOGO2}</span><span><h1>鑑査用 資料まとめ</h1><p>用法早見表・特殊条件・疾患禁忌・配合剤・吸入薬・小児散剤</p></span></a>`;
  const base=me?SHIRYO:"";
  const links=[["list-naifuku","用法（内服）"],["list-gaiyo","用法（外用）"],["list-tokushu","特殊条件"],["list-jin","腎機能"],["list-kasan","加算"],["list-kinki","疾患禁忌"],["list-haigou","配合剤"],["list-kyunyu","吸入薬"],["list-dm","糖尿病"],["list-ag","AG"],["list-shouni","小児用量"]];
  const nav=`<nav class="app-nav" aria-label="アプリと資料">`
    +`<a href="${me?"./":SYOHOU}"${me?' aria-current="page"':""}>${nic("syohou")}処方チェック</a>${me?`<a href="#calendar">${nic("calendar")}処方日数カレンダー</a>`:""}<span class="sep" aria-hidden="true"></span>`
    +`<a href="${me?SHIRYO:"./"}"${!me&&!cur?' aria-current="page"':""}>${nic("shiryo")}資料まとめ</a>`
    +links.map(([h,l])=>`<a href="${base}#${h}"${!me&&(cur===h)?' aria-current="page"':""}>${nic(h)}${l}</a>`).join("")
    +`</nav>`;
  return `<div class="w">${brand}${nav}</div>`;
}
window.KANSA={esc,kata,nz,header,SYOHOU,SHIRYO};
})();
