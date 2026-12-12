"""照合済みの判定から、紙2枚（監査台用・投薬台用）と画面版のHTMLを作る。

使い方（疾患禁忌/ フォルダで実行）:
  python3 scripts/extract.py      # 先に候補を作る
  python3 scripts/build.py        # work/照合結果.csv の判定で output/ を作る

照合結果.csv が無いときは仮判定で作り、紙に「未照合」と大きく出す。
"""
import csv
import datetime
import html
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK, OUT, RULES = ROOT / "work", ROOT / "output", ROOT / "rules"
D = ["緑内障", "前立腺肥大", "喘息・COPD", "パーキンソン病", "QT延長", "心不全", "てんかん", "消化性潰瘍"]
HEAD = [("緑内障", "閉塞隅角"), ("前立腺肥大", "排尿障害・尿閉"), ("喘息・COPD", "アスピリン喘息含む"), ("パーキンソン病", ""),
        ("QT延長", "低K血症含む"), ("心不全", ""), ("てんかん", "痙攣性疾患"), ("消化性潰瘍", "")]
RANK = {"禁": 3, "慎": 2, "注": 1}
TODAY = datetime.date.today()
e = html.escape


def short(name):
    s = re.sub(r"^ツムラ", "", name)
    s = re.split(r"[０-９0-9（(「〈]", s)[0]
    for _ in range(3):
        s = re.sub(r"(エキス顆粒|ＯＤ錠|OD錠|徐放錠|徐放カプセル|配合錠|速崩錠|舌下錠|錠|カプセル|散|顆粒|細粒|内服液|坐剤|配合点眼液|ＸＥ点眼液|ＬＡ点眼液|点眼液|"
                   r"吸入用カプセル|エリプタ|レスピマット|エアロスフィア|テープ|パップ|ゲル|クリーム|ローション|酒石酸塩|塩酸塩|臭化物|コハク酸塩|フマル酸塩|酢酸塩|リン酸塩|"
                   r"ナトリウム|Ｎａ|Na|配合|ＸＲ|Ｌ|ＥＸ|ＨＤ|ＬＤ|ＡＰ)$", "", s)
    return s or name


def load():
    items = json.loads((WORK / "品目.json").read_text(encoding="utf-8"))
    cand = list(csv.DictReader(open(WORK / "候補.csv", encoding="utf-8-sig")))
    verified = (WORK / "照合結果.csv").exists()
    judge = {}
    if verified:
        for r in csv.DictReader(open(WORK / "照合結果.csv", encoding="utf-8-sig")):
            judge[(r["疾患"], r["項"], r["原文"].strip())] = (r["判定"].strip(), r["理由"].strip())
    cells = {}  # (品目, 疾患) -> [ {lv, 項, 条件, 原文, xml} ]
    for r in cand:
        lv, why = judge.get((r["疾患"], r["項"], r["原文"].strip()), (r["仮判定"], "")) if verified else (r["仮判定"], "")
        if lv not in RANK:
            continue
        cells.setdefault((r["品目"], r["疾患"]), []).append(
            {"lv": lv, "項": r["項"], "条件": r["条件"].strip(), "原文": r["原文"].strip(), "xml": r["根拠XML"], "理由": why})
    return items, cells, verified


def top(lst):
    return max((c["lv"] for c in lst), key=RANK.get) if lst else ""


BASE_CSS = """
*{box-sizing:border-box}body{margin:0;font-family:"Yu Gothic UI","Yu Gothic","Meiryo","Hiragino Sans","Noto Sans JP",sans-serif;color:#111;background:#fff}
.x{background:#c8371e;color:#fff;font-weight:700}.c{color:#777}.n{color:#999}
"""


def paper_audit(items, cells, verified):
    G = json.loads((RULES / "紙のグループ.json").read_text(encoding="utf-8"))["グループ"]
    rows = []
    for g in G:
        mem = [n for n in items if re.search(g["品目"], n)]
        tds = []
        for d in D:
            lv = {m: top(cells.get((m, d), [])) for m in mem}
            xs = [m for m in mem if lv[m] == "禁"]
            if xs:
                names = sorted({short(m) for m in xs})
                rest = sorted({short(m) for m in mem} - set(names))
                if not rest:
                    sm = ""
                elif len(names) <= 3:
                    sm = "・".join(map(e, names)) + "のみ"
                elif len(rest) <= 3:
                    sm = "・".join(map(e, rest)) + "以外"
                else:
                    sm = f"{len(names)}品目（画面版で確認）"
                tds.append(f'<td class="kx"><b>禁</b>{"<small>" + sm + "</small>" if sm else ""}</td>')
            elif any(v == "慎" for v in lv.values()):
                tds.append('<td class="kc">慎</td>')
            elif any(v == "注" for v in lv.values()):
                tds.append('<td class="kc">注</td>')
            else:
                tds.append("<td></td>")
        rows.append(f'<tr><th><b>{e(g["表示"])}</b><small>{e(g["薬効"])}・{e(g["剤形"])}</small></th>{"".join(tds)}</tr>')
    warn = "" if verified else '<p class="warn">未照合の仮判定です。印刷しないでください。</p>'
    head = "".join(f"<th>{a}<small>{b}</small></th>" for a, b in HEAD)
    doc = f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>疾患禁忌 監査台用</title><style>{BASE_CSS}
@page{{size:A4 landscape;margin:6mm}}
body{{padding:4px}}
h1{{font-size:16px;margin:0 0 1px}}
.sub{{font-size:10px;margin:0 0 3px;color:#333}}
table{{width:100%;border-collapse:collapse;table-layout:fixed}}
th,td{{border:1px solid #444;padding:2px 3px;vertical-align:middle}}
thead th{{background:#111;color:#fff;font-size:11px;text-align:center;line-height:1.15}}
thead th small{{display:block;font-weight:400;font-size:8px;opacity:.85}}
thead th:first-child{{width:40%;text-align:left}}
tbody th{{text-align:left;font-weight:400;line-height:1.05;padding:1px 4px}}
tbody th b{{display:block;font-size:10px}}
tbody th small{{font-size:8px;color:#555}}
td{{text-align:center;height:7mm;font-size:12px;padding:0 2px}}
td.kx{{background:#c8371e;color:#fff;line-height:1.05}}
td.kx b{{font-size:13px;display:block;line-height:1}}
td.kx small{{font-size:7.5px;display:block;line-height:1}}
td.kc{{color:#8a8a8a;font-size:10px}}
tbody tr:nth-child(even) th{{background:#f3f1ee}}
.foot{{display:flex;justify-content:space-between;gap:12px;font-size:9.5px;margin-top:4px;color:#333}}
.warn{{color:#c8371e;font-weight:700;font-size:18px;margin:4px 0}}
</style></head><body>
<h1>疾患禁忌マトリクス（監査台用）</h1>
<p class="sub">赤い「禁」が付く薬が処方されたら、薬歴・手帳・聞き取りで病気を確かめる。マスの小さい字＝その薬だけが禁忌。<span style="color:#8a8a8a">慎</span>＝特定の背景を有する患者に関する注意。空欄＝添付文書に記載なし。</p>
{warn}
<table><thead><tr><th>薬（処方箋の名前）／薬効・剤形</th>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table>
<div class="foot"><span>根拠：添付文書XML（特殊条件/input/pmda_xml、{TODAY:%Y-%m-%d} 抽出）。詳しくは画面版で原文を確認。</span>
<span>作成日 {TODAY:%Y-%m-%d}　次の見直し日 {TODAY.year + 1}-{TODAY:%m}-{TODAY:%d}　担当 ＿＿＿＿＿＿</span></div>
</body></html>"""
    (OUT / "監査台用.html").write_text(doc, encoding="utf-8")


ASK = [
    ("緑内障", "眼科で「使ってはいけない薬がある」と言われていますか？", "緑内障の種類、レーザーや白内障手術の有無。分からなければ眼科へ確認。"),
    ("前立腺肥大", "おしっこが出にくい、出るまで時間がかかることはありますか？", "泌尿器科の受診、前立腺の薬の服用。"),
    ("喘息・COPD", "喘息や、ゼーゼーする持病、タバコによる肺の病気はありますか？", "痛み止めや湿布で息苦しくなったことは？（アスピリン喘息）"),
    ("パーキンソン病", "手のふるえや動きにくさで、神経内科にかかっていますか？", ""),
    ("QT延長", "心電図で「QTが長い」「不整脈」と言われたことはありますか？", "手帳では分かりにくい。利尿薬・甘草の漢方で低カリウムにも注意。"),
    ("心不全", "心臓が弱いと言われたり、むくみや息切れで治療していますか？", ""),
    ("てんかん", "けいれんやてんかんで、薬を飲んでいる（飲んでいた）ことはありますか？", ""),
    ("消化性潰瘍", "胃や十二指腸の潰瘍、ピロリ菌の除菌をしたことはありますか？", "黒い便、胃カメラの時期。胃薬は予防目的のことも多い。"),
]
REV = {"緑内障": r"緑内障|高眼圧", "前立腺肥大": r"前立腺肥大", "喘息・COPD": r"気管支喘息|慢性閉塞性肺疾患", "パーキンソン病": r"パーキンソン",
       "QT延長": None, "心不全": r"心不全", "てんかん": r"てんかん", "消化性潰瘍": r"胃潰瘍|十二指腸潰瘍|消化性潰瘍"}


def paper_counter(items):
    blocks = []
    for d, q, note in ASK:
        names = []
        if REV[d]:
            names = sorted({short(n) for n, it in items.items() if re.search(REV[d], it["効能効果"])
                            and not (d == "喘息・COPD" and re.search(r"去たん|去痰|鎮咳", it["薬効分類"]))})
        hint = "・".join(map(e, names)) if names else "（手帳の薬からは推定しにくい）"
        blocks.append(f'<section><h2>{e(d)}</h2><p class="q">「{e(q)}」</p>'
                      f'{"<p class=n2>" + e(note) + "</p>" if note else ""}'
                      f'<p class="rv"><b>手帳にあれば疑う薬（効能効果に記載）</b>{hint}</p></section>')
    doc = f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>疾患禁忌 投薬台用</title><style>{BASE_CSS}
@page{{size:A4 landscape;margin:7mm}}
body{{padding:8px}}
h1{{font-size:19px;margin:0 0 4px}}
.grid{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px}}
section{{border:1px solid #444;padding:5px 7px;break-inside:avoid}}
h2{{font-size:16px;margin:0;color:#c8371e}}
.q{{font-size:15px;font-weight:700;margin:4px 0}}
.n2{{font-size:11.5px;margin:3px 0;color:#333}}
.rv{{font-size:10.5px;margin:5px 0 0;line-height:1.4;color:#333}}
.rv b{{display:block;font-size:10.5px;color:#111}}
.foot{{font-size:9.5px;margin-top:5px;color:#333;display:flex;justify-content:space-between}}
</style></head><body>
<h1>疾患禁忌（投薬台用）聞き取りフレーズと逆引き</h1>
<div class="grid">{"".join(blocks)}</div>
<div class="foot"><span>聞いた結果は「なし」も含めて薬歴の患者情報に残す。該当すれば疑義照会。逆引きの薬名は在庫品の添付文書「効能又は効果」から抽出。</span>
<span>作成日 {TODAY:%Y-%m-%d}　次の見直し日 {TODAY.year + 1}-{TODAY:%m}-{TODAY:%d}　担当 ＿＿＿＿＿＿</span></div>
</body></html>"""
    (OUT / "投薬台用.html").write_text(doc, encoding="utf-8")


def screen(items, cells, verified):
    data = []
    for n, it in items.items():
        c = {}
        for i, d in enumerate(D):
            lst = cells.get((n, d))
            if lst:
                c[i] = {"lv": top(lst), "src": [[x["lv"], x["項"], x["原文"]] for x in lst]}
        if not c and not it["禁忌"]:
            continue
        data.append({"n": n, "s": short(n), "g": it["一般名"], "k": it["薬効分類"] or "（薬効分類なし）", "r": it["剤形"],
                     "x": it["根拠XML"], "c": c, "ci": it["禁忌"]})
    data.sort(key=lambda r: (r["k"], r["n"]))
    js = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    heads = json.dumps(HEAD, ensure_ascii=False)
    warn = "" if verified else '<p class="warn">未照合の仮判定です。</p>'
    doc = SCREEN.replace("__DATA__", js).replace("__HEAD__", heads).replace("__WARN__", warn).replace("__DATE__", f"{TODAY:%Y-%m-%d}").replace("__N__", str(len(data)))
    (OUT / "画面版.html").write_text(doc, encoding="utf-8")


SCREEN = r"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>疾患禁忌 画面版</title><style>
*{box-sizing:border-box;min-width:0}
body{margin:0;font:15px/1.5 "Yu Gothic UI","Yu Gothic","Meiryo","Hiragino Sans","Noto Sans JP",sans-serif;color:#111;background:#e7e4df}
header{background:#111;color:#fff;padding:14px 18px}
h1{margin:0;font-size:24px}header p{margin:4px 0 0;font-size:13px;color:#ccc}
.ctl{background:#fff;padding:12px 18px;display:grid;gap:10px;border-bottom:1px solid #ccc;position:sticky;top:0;z-index:5}
.lbl{font-size:12px;color:#555;margin-bottom:3px}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{min-height:38px;padding:6px 12px;border:1.5px solid #111;background:#fff;color:#111;border-radius:20px;cursor:pointer;font:inherit;font-size:14px}
.chip[aria-pressed=true]{background:#111;color:#fff}
.row{display:flex;flex-wrap:wrap;gap:14px;align-items:end}
#q{min-height:38px;font:inherit;font-size:16px;padding:6px 10px;border:1.5px solid #111;border-radius:4px;width:min(420px,100%)}
#st{font-size:14px}#st b{font-size:20px}
.wrap{padding:12px 18px}
.tw{overflow:auto;background:#fff;border:1px solid #bbb;max-height:calc(100vh - 230px)}
table{border-collapse:separate;border-spacing:0;width:100%;min-width:1100px}
thead th{position:sticky;top:0;background:#111;color:#fff;font-size:12.5px;padding:7px 3px;z-index:2;text-align:center;line-height:1.2}
thead th small{display:block;font-weight:400;font-size:10.5px;opacity:.8}
thead th.on{background:#c8371e}
thead th:first-child{text-align:left;padding-left:10px;width:300px}
thead th:last-child{width:260px}
tr.gh td{background:#e7e4df;font-weight:700;font-size:13px;padding:10px 10px 4px;border-bottom:2px solid #111;text-align:left}
tr.r td{border-bottom:1px solid #ddd;text-align:center;padding:4px 2px;cursor:pointer}
tr.r td.nm{text-align:left;padding:6px 10px}
td.nm b{display:block;font-size:14px}td.nm span{font-size:12px;color:#666}
.tg{display:inline-block;font-size:11px;border:1px solid #111;border-radius:3px;padding:0 5px;margin-left:4px}
.tg.o{border-color:#c8371e;color:#c8371e;font-weight:700}
tr.r:hover td{background:#fbe9e5}
.mk{display:inline-grid;place-items:center;width:28px;height:28px;border-radius:3px;font-weight:700;font-size:13px}
.mk.禁{background:#c8371e;color:#fff}.mk.慎{border:1.5px solid #888;color:#777;font-weight:400}.mk.注{color:#999;border:1px dashed #aaa;font-weight:400}
td.dim{opacity:.2}td.hit{background:#fbe9e5}
td.oth{text-align:left!important;font-size:11.5px;color:#444;line-height:1.35}
tr.dt td{background:#f6f4f1;text-align:left;padding:10px 14px 14px;border-bottom:2px solid #111;cursor:default}
.dl{margin:0;padding:0;list-style:none;display:grid;gap:6px}
.dl li{font-size:13.5px}.dl em{font-style:normal;font-weight:700}
.src{font-size:12px;color:#555}
.warn{color:#c8371e;font-weight:700;font-size:18px;margin:6px 0}
#cards{display:none}
.gk{font-weight:700;font-size:13px;margin:16px 2px 6px;border-bottom:2px solid #111;padding-bottom:2px}
.cd{background:#fff;border:1px solid #ccc;border-radius:6px;padding:10px 12px;margin-bottom:8px;cursor:pointer}
.cd>b{font-size:15px}.cd>span{display:block;font-size:12px;color:#666}
.bd{display:flex;flex-wrap:wrap;gap:4px;margin-top:6px}
.bg{font-size:13px;padding:2px 7px;border-radius:3px}
.bg.禁{background:#c8371e;color:#fff;font-weight:700}.bg.慎{border:1px solid #999;color:#666}.bg.注{border:1px dashed #aaa;color:#888}
.bg.hit{outline:2px solid #111}
.cdt{margin-top:8px;padding-top:8px;border-top:1px solid #ddd;font-size:13px}
.cdt .dl li{font-size:13px}
@media(max-width:700px){
header{padding:10px 14px}h1{font-size:19px}header p{display:none}
.ctl{position:static;padding:10px 14px;gap:8px}
.chips{flex-wrap:nowrap;overflow-x:auto;padding-bottom:3px}
.chip{flex:none;min-height:40px}
.row{gap:8px}#q{width:100%}
.wrap{padding:8px 10px}
.tw{display:none}#cards{display:block}
}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
</style></head><body>
<header><h1>疾患禁忌（画面版）</h1><p>在庫品の添付文書XMLから抽出（__DATE__）。8疾患は禁・慎で分類、それ以外は「その他の禁忌」に禁忌の全文。行をクリックで原文と根拠XML。</p></header>
<div class="ctl">
<div><div class="lbl">この患者の病気（選ぶと該当する薬だけ表示）</div><div class="chips" id="dz"></div></div>
<div class="row">
<div><div class="lbl">剤形</div><div class="chips" id="rt"></div></div>
<div><div class="lbl"><label for="q">薬品名・一般名・禁忌の文で検索</label></div><input id="q" type="search" placeholder="例：サインバルタ、重症筋無力症" autocomplete="off"></div>
<div id="st"></div>
</div></div>
<div class="wrap">__WARN__
<div class="tw"><table><thead><tr id="hd"></tr></thead><tbody id="tb"></tbody></table></div><div id="cards"></div>
<p style="font-size:12px;color:#555">対象 __N__ 品目（8疾患のどれかに記載があるか、禁忌の項がある品目）。最終判断は最新の電子化された添付文書で。</p>
</div>
<script>
{
const R=__DATA__;const H=__HEAD__;
const RT=[["all","すべて"],["non","内服以外"],["点眼","点眼"],["吸入","吸入"],["貼付","貼付"],["外用","外用"],["坐剤","坐剤"]];
const sel=new Set();let rt="all",q="";const open=new Set();
const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const $=s=>document.querySelector(s);
$("#dz").innerHTML=H.map((h,i)=>`<button class="chip" id="dz${i}" data-i="${i}" aria-pressed="false">${esc(h[0])}</button>`).join("");
$("#rt").innerHTML=RT.map(([k,l])=>`<button class="chip" id="rt-${k}" data-k="${k}" aria-pressed="${k==="all"}">${l}</button>`).join("");
function ok(r){
 if(rt==="non"&&r.r==="内服")return false;
 if(rt!=="all"&&rt!=="non"&&r.r!==rt)return false;
 if(q&&!(r.n+r.g+r.k+r.ci.join("")).toLowerCase().includes(q))return false;
 if(sel.size&&![...sel].some(i=>r.c[i]))return false;
 return true}
function draw(){
 $("#hd").innerHTML="<th>薬（販売名）・一般名</th>"+H.map((h,i)=>`<th class="${sel.has(i)?"on":""}">${esc(h[0])}<small>${esc(h[1]||" ")}</small></th>`).join("")+"<th>その他の禁忌（全文）</th>";
 let s="",cs="",last="",n=0,nx=0;
 R.forEach((r,ri)=>{
  if(!ok(r))return;
  if(r.k!==last){last=r.k;s+=`<tr class="gh"><td colspan="10">${esc(r.k)}</td></tr>`;cs+=`<div class="gk">${esc(r.k)}</div>`}
  n++;if(sel.size&&[...sel].some(i=>r.c[i]&&r.c[i].lv==="禁"))nx++;
  const tg=`<span class="tg ${r.r==="内服"?"":"o"}">${esc(r.r)}</span>`;
  s+=`<tr class="r" data-i="${ri}"><td class="nm"><b>${esc(r.n)}${tg}</b><span>${esc(r.g)}</span></td>`+
   H.map((h,i)=>{const c=r.c[i];const cl=sel.size?(sel.has(i)?(c?"hit":""):"dim"):"";return `<td class="${cl}">${c?`<i class="mk ${c.lv}">${c.lv}</i>`:""}</td>`}).join("")+
   `<td class="oth">${r.ci.length?esc(r.ci.map(x=>x.replace(/［[^］]*］/g,"")).join(" ／ ")).slice(0,160)+(r.ci.join("").length>160?"…":""):""}</td></tr>`;
  const bd=H.map((h,i)=>r.c[i]?`<span class="bg ${r.c[i].lv}${sel.has(i)?" hit":""}">${r.c[i].lv} ${esc(h[0])}</span>`:"").join("")+(r.ci.length?`<span class="bg 注">禁忌の全文 ${r.ci.length}件</span>`:"");
  let cd=`<div class="cd" data-i="${ri}"><b>${esc(r.n)}${tg}</b><span>${esc(r.g)}</span><div class="bd">${bd}</div>`;
  if(open.has(ri)){
   const li=H.map((h,i)=>r.c[i]?r.c[i].src.map(x=>`<li><i class="mk ${x[0]}">${x[0]}</i> <em>${esc(h[0])}</em>（${esc(x[1])}）${esc(x[2])}</li>`).join(""):"").join("");
   const ci=r.ci.map(x=>`<li>・${esc(x)}</li>`).join("");
   s+=`<tr class="dt"><td colspan="10"><ul class="dl">${li}</ul>${ci?`<p style="margin:10px 0 4px;font-weight:700">禁忌（全文）</p><ul class="dl">${ci}</ul>`:""}<p class="src">根拠XML：特殊条件/input/pmda_xml/${esc(r.x)}</p></td></tr>`;
   cd+=`<div class="cdt"><ul class="dl">${li}</ul>${ci?`<p style="margin:8px 0 4px;font-weight:700">禁忌（全文）</p><ul class="dl">${ci}</ul>`:""}</div>`}
  cs+=cd+"</div>";
 });
 $("#cards").innerHTML=cs||'<p style="padding:20px;text-align:center">該当なし</p>';
 $("#tb").innerHTML=s||'<tr><td colspan="10" style="padding:30px;text-align:center">該当なし</td></tr>';
 $("#st").innerHTML=`<b>${n}</b> 品目`+(sel.size?`　うち禁忌 <b style="color:#c8371e">${nx}</b>`:"");
}
document.addEventListener("click",ev=>{
 const d=ev.target.closest("#dz .chip");if(d){const i=+d.dataset.i;sel.has(i)?sel.delete(i):sel.add(i);d.setAttribute("aria-pressed",sel.has(i));draw();return}
 const t=ev.target.closest("#rt .chip");if(t){rt=t.dataset.k;document.querySelectorAll("#rt .chip").forEach(b=>b.setAttribute("aria-pressed",b===t));draw();return}
 const tr=ev.target.closest("tr.r,.cd");if(tr){const i=+tr.dataset.i;open.has(i)?open.delete(i):open.add(i);draw()}
});
$("#q").addEventListener("input",ev=>{q=ev.target.value.trim().toLowerCase();draw()});
draw();
}
</script></body></html>"""


def list_print(items, cells, verified):
    """画面版の中身を、PDFにするための静的な一覧にする（スマホで見る用）。"""
    rows, last = [], ""
    data = []
    for n, it in items.items():
        lv = {i: top(cells.get((n, d), [])) for i, d in enumerate(D)}
        if not any(lv.values()) and not it["禁忌"]:
            continue
        data.append((it["薬効分類"] or "（薬効分類なし）", n, it, lv))
    for k, n, it, lv in sorted(data, key=lambda x: (x[0], x[1])):
        if k != last:
            last = k
            rows.append(f'<tr class="gh"><td colspan="10">{e(k)}</td></tr>')
        tds = "".join(f'<td class="{ {"禁": "kx", "慎": "kc", "注": "kc"}.get(lv[i], "")}">{lv[i]}</td>' for i in range(len(D)))
        ci = " ／ ".join(REASON_RE.sub("", x).strip(" ,") for x in it["禁忌"])
        rows.append(f'<tr><th>{e(n)}<small>{e(it["剤形"])}</small></th>{tds}<td class="ci">{e(ci)}</td></tr>')
    head = "".join(f"<th>{a}</th>" for a, _ in HEAD)
    warn = "" if verified else '<p style="color:#c8371e;font-weight:700">未照合の仮判定です。</p>'
    doc = f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>疾患禁忌 一覧（PDF用）</title><style>{BASE_CSS}
@page{{size:A4 landscape;margin:7mm}}
h1{{font-size:16px;margin:0 0 2px}}.sub{{font-size:9.5px;margin:0 0 4px}}
table{{width:100%;border-collapse:collapse;table-layout:fixed}}
th,td{{border:1px solid #999;padding:1px 3px;font-size:9px;vertical-align:top}}
thead{{display:table-header-group}}
thead th{{background:#111;color:#fff;text-align:center;font-size:9.5px}}
thead th:first-child{{width:24%}}thead th:last-child{{width:38%}}
tbody th{{text-align:left;font-weight:700}}tbody th small{{font-weight:400;color:#c8371e;margin-left:4px}}
td{{text-align:center}}td.kx{{background:#c8371e;color:#fff;font-weight:700}}td.kc{{color:#888}}
td.ci{{text-align:left;font-size:8.5px;color:#333}}
tr{{break-inside:avoid}}tr.gh td{{background:#e7e4df;font-weight:700;text-align:left;font-size:9.5px}}
</style></head><body>
<h1>疾患禁忌 一覧（在庫品・PDF用）</h1>
<p class="sub">在庫品の添付文書XMLから抽出（{TODAY:%Y-%m-%d}）。禁＝禁忌、慎＝特定の背景を有する患者に関する注意、注＝大量・長期投与の制限など。右端は禁忌の全文（理由は省略）。PDFの検索で薬の名前や病名を探せる。原文は画面版で確認。</p>{warn}
<table><thead><tr><th>薬（販売名）・剤形</th>{head}<th>禁忌（全文）</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
</body></html>"""
    (OUT / "一覧_PDF用.html").write_text(doc, encoding="utf-8")


REASON_RE = re.compile(r"［[^］]*］|〔[^〕]*〕")


def main():
    OUT.mkdir(exist_ok=True)
    items, cells, verified = load()
    paper_audit(items, cells, verified)
    paper_counter(items)
    screen(items, cells, verified)
    list_print(items, cells, verified)
    print("照合済み" if verified else "未照合（仮判定）", "→", ", ".join(p.name for p in sorted(OUT.glob("*.html"))))


if __name__ == "__main__":
    main()
