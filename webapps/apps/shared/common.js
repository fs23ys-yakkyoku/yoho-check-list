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

/* app: "syohou" | "shiryo"。cur は資料まとめで今開いているタブ */
function header(app,cur){
  const me=app==="syohou";
  const brand=me
    ?`<a class="app-brand" href="./"><span class="app-logo">${LOGO}</span><span><h1>鑑査用 処方チェック</h1><p>初期鑑査・鑑査・投薬前の確認に</p></span></a>`
    :`<a class="app-brand" href="./"><span class="app-logo">${LOGO2}</span><span><h1>鑑査用 資料まとめ</h1><p>用法早見表・特殊条件・疾患禁忌・配合剤・吸入薬・小児散剤</p></span></a>`;
  const base=me?SHIRYO:"";
  const links=[["list-naifuku","用法早見表"],["list-tokushu","特殊条件"],["list-kinki","疾患禁忌"],["list-haigou","配合剤・吸入薬"],["list-shouni","小児散剤"]];
  const nav=`<nav class="app-nav" aria-label="アプリと資料">`
    +`<a href="${me?"./":SYOHOU}"${me?' aria-current="page"':""}>処方チェック</a><span class="sep" aria-hidden="true"></span>`
    +`<a href="${me?SHIRYO:"./"}"${!me&&!cur?' aria-current="page"':""}>資料まとめ</a>`
    +links.map(([h,l])=>`<a href="${base}#${h}"${!me&&(cur===h||(h==="list-haigou"&&cur==="list-kyunyu"))?' aria-current="page"':""}>${l}</a>`).join("")
    +`</nav>`;
  return `<div class="w">${brand}${nav}</div>`;
}
window.KANSA={esc,kata,nz,header,SYOHOU,SHIRYO};
})();
