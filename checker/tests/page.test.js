// ページの動作確認（Firestore の通信を偽の応答に置き換えて、本物のページを Chromium で動かす）。
// 使い方：checker フォルダで
//   python3 scripts/upload.py --export tests/.rows.json   （原本からページ用データを作る）
//   node tests/page.test.js tests/.rows.json
const { chromium } = require("playwright");
const fs = require("fs");
const http = require("http");
const path = require("path");

const rowsPath = process.argv[2];
if (!rowsPath) { console.error("使い方：node tests/page.test.js <rows.json>"); process.exit(2); }
const ROWS = JSON.parse(fs.readFileSync(rowsPath, "utf8"));
const WEB = path.join(__dirname, "..", "web");

// web/ を配る小さなサーバー（config.js だけテスト用の値に差し替える）
function serve() {
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      const p = decodeURIComponent(req.url.split("?")[0]);
      if (p === "/config.js") {
        res.setHeader("Content-Type", "text/javascript");
        return res.end('window.CHECKER_CONFIG={projectId:"test-project",apiKey:"test-key"};');
      }
      const f = path.join(WEB, p === "/" ? "index.html" : p);
      if (!f.startsWith(WEB) || !fs.existsSync(f)) { res.statusCode = 404; return res.end(); }
      const ext = path.extname(f);
      res.setHeader("Content-Type", { ".html": "text/html", ".js": "text/javascript", ".css": "text/css" }[ext] || "text/plain");
      res.end(fs.readFileSync(f));
    });
    srv.listen(0, () => resolve(srv));
  });
}

// Firestore REST の偽物：meta と data_v{版}_{i}
function makeFirestore(rows, version, updatedAt) {
  const chunks = [];
  for (let i = 0; i < rows.length; i += 400) chunks.push(rows.slice(i, i + 400));
  const counts = { "確認待ち": 0, "採用中": 0, "採用外": 0 };
  rows.forEach((r) => counts[r["状態"]]++);
  return {
    version, reads: [], online: true,
    handle(route) {
      const url = route.request().url();
      const id = url.split("/documents/checker/")[1].split("?")[0];
      this.reads.push(id);
      if (!this.online) return route.abort();
      let fields;
      if (id === "meta") {
        fields = {
          version: { integerValue: String(version) }, chunks: { integerValue: String(chunks.length) },
          rowCount: { integerValue: String(rows.length) }, updatedAt: { stringValue: updatedAt },
          counts: { mapValue: { fields: Object.fromEntries(Object.entries(counts).map(([k, v]) => [k, { integerValue: String(v) }])) } },
        };
      } else {
        const m = id.match(/^data_v(\d+)_(\d+)$/);
        if (!m || Number(m[1]) !== version) return route.fulfill({ status: 404, body: "{}" });
        fields = { rows: { stringValue: JSON.stringify(chunks[Number(m[2])]) } };
      }
      route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ fields }) });
    },
  };
}

let failed = 0;
function check(name, ok, detail) {
  console.log(`${ok ? "OK  " : "NG  "} ${name}${!ok && detail ? "  → " + detail : ""}`);
  if (!ok) failed++;
}

(async () => {
  const srv = await serve();
  const base = `http://localhost:${srv.address().port}/`;
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();

  // テスト用に、状態の違う行を少し混ぜる（確認待ち・採用外の印の確認用）
  const rows = JSON.parse(JSON.stringify(ROWS));
  const iTake = rows.findIndex((r) => r["採用品"].includes("タケルダ配合錠"));
  rows[iTake]["状態"] = "確認待ち";
  const iCal = rows.findIndex((r) => r["採用品"].some((p) => p.startsWith("カロナール")));
  rows[iCal]["状態"] = "採用外";

  let fs1 = makeFirestore(rows, 7, "2026-12-03 10:15");
  await ctx.route("https://firestore.googleapis.com/**", (r) => fs1.handle(r));

  const type = async (text) => {
    await page.fill("#q", text);
    await page.waitForTimeout(300);
  };
  const sectionText = (tok) => page.locator(`section.token[data-token="${tok}"]`).innerText();

  // --- 初回の読み込み ---
  await page.goto(base);
  await page.waitForSelector("#q:not([disabled])");
  check("初回は meta と全データを読む", fs1.reads[0] === "meta" && fs1.reads.length > 1, fs1.reads.join(","));
  const status = await page.textContent("#dataStatus");
  check("画面の隅に更新日（最後のアップロード日）が出る", status.includes("2026-12-03 10:15"), status);
  const counts = await page.textContent("#counts");
  check("ページ側の件数が登録行数と一致", counts.includes(rows.length.toLocaleString()), counts);

  // --- 検索と表示 ---
  await type("アジル");
  let t = await sectionText("アジル");
  check("アジル → アジルサルタン錠とOD錠", t.includes("アジルサルタン錠") && t.includes("アジルサルタンＯＤ錠"));

  for (const q of ["あすぱら", "ｱｽﾊﾟﾗ"]) {
    await type(q);
    t = await sectionText(q);
    check(`${q} → アスパラカリウムとアスパラ-CA`, t.includes("アスパラカリウム") && t.includes("アスパラ－ＣＡ"));
  }

  await type("エレンタール");
  t = await sectionText("エレンタール");
  check("エレンタール（成分名が空）が品名で当たる", t.includes("エレンタール配合内用剤") && !t.includes("特殊条件なし"));

  await type("バイアス ワルファリン");
  const first = page.locator("#results > section").first();
  const firstId = await first.getAttribute("id");
  const firstCards = await first.locator(".card.partner").allInnerTexts();
  check("バイアス ワルファリン → バイアスピリンの「併用薬の減量」が強調されていちばん上",
    firstId === "highlights" && firstCards.some((c) => c.includes("バイアスピリン") && c.includes("併用薬の減量")),
    firstCards.join(" / ").slice(0, 200));

  await type("アジル ほげほげ");
  t = await sectionText("ほげほげ");
  check("当たらない語に「特殊条件なし（登録なし）」", t.includes("特殊条件なし（登録なし）"));

  // EP ボタン：EP がある行だけ
  await type("アジル アスパラ バイアス タケルダ カロナール");
  const cards = page.locator("section.token .card");
  const n = await cards.count();
  let epOk = true, epShown = false;
  const allRows = new Map(rows.map((r) => [r["要約"] + "|" + r["条件"], r]));
  for (let i = 0; i < n; i++) {
    const c = cards.nth(i);
    const hasBtn = (await c.locator("button.ep").count()) > 0;
    const sum = (await c.locator(".sum").count()) ? await c.locator(".sum").innerText() : "";
    const cond = (await c.locator(".cond").count()) ? await c.locator(".cond").innerText() : "";
    const r = allRows.get(sum + "|" + cond);
    const shouldHave = r ? r["EP"].some((x) => x["EP"]) : null;
    if (shouldHave !== null && shouldHave !== hasBtn) epOk = false;
    if (hasBtn && !epShown) {
      await c.locator("button.ep").click();
      const box = await c.locator(".epbox").innerText();
      epShown = r && box.includes(r["EP"].find((x) => x["EP"])["EP"].slice(0, 10));
    }
  }
  check("EP がある行だけ EP ボタンが出る", epOk);
  check("EP ボタンを押すと説明文が出る", !!epShown);

  // 原文などを見る
  await cards.first().locator("button:not(.ep)").click();
  const more = await cards.first().locator(".more").innerText();
  check("クリックで原文・書かれている欄・薬効分類が開く", more.includes("添付文書の原文") && more.includes("書かれている欄") && more.includes("薬効分類"));
  const html = await page.content();
  check("根拠XMLファイル名を出さない", !/\.xml/i.test(html));

  t = await sectionText("タケルダ");
  check("確認待ちの行に「未確認」", t.includes("未確認"));
  t = await sectionText("カロナール");
  check("採用外の行に「現在採用外」", t.includes("現在採用外"));

  // Esc で全部消す
  await page.keyboard.press("Escape");
  check("Esc で入力が消える", (await page.inputValue("#q")) === "");

  const foot = await page.textContent("footer");
  check("下部に「最終判断は最新の添付文書で確認すること」", foot.includes("最終判断は最新の添付文書で確認すること"));

  // --- 2回目：版が同じなら meta だけ ---
  fs1.reads = [];
  await page.reload();
  await page.waitForSelector("#q:not([disabled])");
  await page.waitForTimeout(300);
  check("版が同じなら meta の読み取りだけ", fs1.reads.length === 1 && fs1.reads[0] === "meta", fs1.reads.join(","));

  // --- 版が変わったら読み直す（Excel を1行直して upload した想定） ---
  const rows2 = JSON.parse(JSON.stringify(rows));
  rows2[0]["要約"] = "【テスト】直した内容";
  const fs2 = makeFirestore(rows2, 8, "2026-12-04 09:00");
  fs1.handle = fs2.handle.bind(fs2);
  fs1.reads = fs2.reads;
  await page.reload();
  await page.waitForSelector("#q:not([disabled])");
  await type(rows2[0]["採用品"][0].slice(0, 5));
  const body = await page.locator("#results").innerText();
  check("版が変わると読み直し、直した内容が出る", body.includes("【テスト】直した内容") && fs2.reads.length > 1);

  // --- オフライン：保存したデータで動く ---
  fs2.online = false;
  await page.reload();
  await page.waitForSelector("#q:not([disabled])");
  const st2 = await page.textContent("#dataStatus");
  check("接続できないときは「オフライン：○月○日時点のデータ」", st2.includes("オフライン：12月4日時点のデータ"), st2);
  await type("アジル");
  t = await sectionText("アジル");
  check("オフラインでも検索できる", t.includes("アジルサルタン錠"));

  // 画面の見た目を保存（確認用）
  fs2.online = true;
  await page.reload();
  await page.waitForSelector("#q:not([disabled])");
  await type("バイアス ワルファリン タケルダ ほげほげ");
  await page.locator("#highlights .card button.ep").first().click().catch(() => {});
  if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT, fullPage: false });

  await browser.close();
  srv.close();
  console.log(failed ? `\n${failed} 件 NG` : "\nすべて OK");
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
