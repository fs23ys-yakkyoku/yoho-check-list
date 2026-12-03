// ページの動作確認（Firestore の通信を偽の応答に置き換えて、本物のページを Chromium で動かす）。
// 使い方：checker フォルダで
//   python3 scripts/upload.py --export tests/.rows.json --export-products tests/.products.json
//   node tests/page.test.js tests/.rows.json tests/.products.json
// SHOT=保存先フォルダ を付けると、確認用の画面を保存する。
const { chromium } = require("playwright");
const fs = require("fs");
const http = require("http");
const path = require("path");

const [rowsPath, productsPath] = process.argv.slice(2);
if (!rowsPath || !productsPath) { console.error("使い方：node tests/page.test.js <rows.json> <products.json>"); process.exit(2); }
const ROWS = JSON.parse(fs.readFileSync(rowsPath, "utf8"));
const PRODUCTS = JSON.parse(fs.readFileSync(productsPath, "utf8"));
const WEB = path.join(__dirname, "..", "web");
const SHOT = process.env.SHOT;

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

// Firestore REST の偽物：meta・data_v{版}_{i}・products_v{版}_{i}（products が null なら採用品一覧のない古い形）
function makeFirestore(rows, products, version, updatedAt) {
  const chunks = [];
  for (let i = 0; i < rows.length; i += 400) chunks.push(rows.slice(i, i + 400));
  const pchunks = products ? [products] : [];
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
        if (products) {
          fields.productChunks = { integerValue: String(pchunks.length) };
          fields.productCount = { integerValue: String(products.length) };
        }
      } else {
        let m = id.match(/^data_v(\d+)_(\d+)$/);
        if (m && Number(m[1]) === version) fields = { rows: { stringValue: JSON.stringify(chunks[Number(m[2])]) } };
        m = id.match(/^products_v(\d+)_(\d+)$/);
        if (m && Number(m[1]) === version && pchunks[Number(m[2])]) fields = { products: { stringValue: JSON.stringify(pchunks[Number(m[2])]) } };
        if (!fields) return route.fulfill({ status: 404, body: "{}" });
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
  // Surface（実効 約1368×912）の大きさで確かめる
  const ctx = await browser.newContext({ viewport: { width: 1368, height: 912 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));

  // テスト用に、状態の違う行・品目を少し混ぜる
  const rows = JSON.parse(JSON.stringify(ROWS));
  const iTake = rows.findIndex((r) => r["採用品"].includes("タケルダ配合錠"));
  rows[iTake]["状態"] = "確認待ち";
  const iCal = rows.findIndex((r) => r["採用品"].some((p) => p.startsWith("カロナール")));
  rows[iCal]["状態"] = "採用外";
  const products = JSON.parse(JSON.stringify(PRODUCTS));
  const iNew = products.findIndex((p) => p["品名"].startsWith("ムコダイン"));
  const pendingName = products.find((p, i) => i !== iNew && p["品名"].startsWith("カルボシステイン錠２５０"))["品名"];
  products.find((p) => p["品名"] === pendingName)["処理"] = "下書き待ち";

  let fs1 = makeFirestore(rows, products, 7, "2026-12-03 10:15");
  await ctx.route("https://firestore.googleapis.com/**", (r) => fs1.handle(r));

  const type = async (text) => {
    await page.fill("#q", text);
    await page.waitForTimeout(300);
  };
  const sectionText = (tok) => page.locator(`section.token[data-token="${tok}"]`).innerText();
  const chipText = (tok) => page.locator(`.chip[data-token="${tok}"]`).innerText();

  // --- 初回の読み込み ---
  await page.goto(base);
  await page.waitForSelector("#q:not([disabled])");
  check("初回は meta と全データ・採用品一覧を読む",
    fs1.reads[0] === "meta" && fs1.reads.some((r) => r.startsWith("data_v7_")) && fs1.reads.includes("products_v7_0"), fs1.reads.join(","));
  const status = await page.textContent("#dataStatus");
  check("画面の隅に更新日（最後のアップロード日）が出る", status.includes("2026-12-03 10:15"), status);
  const counts = await page.textContent("#counts");
  check("ページ側の件数が登録行数・採用品数と一致",
    counts.includes(rows.length.toLocaleString()) && counts.includes(products.length.toLocaleString()), counts);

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

  await type("セルシ");
  t = await sectionText("セルシ");
  check("「２ｍｇセルシン錠」（品名の先頭に規格）が「セルシ」で当たる", t.includes("セルシン"));

  await type("バイアス ワルファリン");
  const first = page.locator("#results > section").first();
  const firstId = await first.getAttribute("id");
  // 赤い欄も薬ごとの箱（見出しの帯に品名、中の行が注意）
  const firstBoxes = await first.locator(".blk").evaluateAll((bs) => bs.map((b) => ({
    head: b.querySelector(".bh").innerText, rows: [...b.querySelectorAll(".row")].map((r) => r.innerText) })));
  check("バイアス ワルファリン → バイアスピリンの「併用薬の減量」が強調されていちばん上（品名の帯の箱）",
    firstId === "highlights" && firstBoxes.some((b) => b.head.includes("バイアスピリン") && b.rows.some((r) => r.includes("併用薬の減量"))),
    JSON.stringify(firstBoxes).slice(0, 200));
  check("相手の薬のチップに赤い印", (await page.locator('.chip.partner[data-token="ワルファリン"]').count()) === 1);

  await type("バイアス タケルダ");
  check("バイアス タケルダ → タケルダ自身の成分（アスピリン）では赤にしない",
    (await page.locator("#highlights").count()) === 0);

  // --- 一致しない語の3通り ---
  await type("アジル ほげほげ ムコダ カルボシステイン錠２５");
  t = await sectionText("ほげほげ");
  check("採用品にない語 →「採用品に該当なし」（黄）", t.includes("採用品に該当なし") && (await chipText("ほげほげ")).includes("採用品に該当なし"));
  t = await sectionText("ムコダ");
  check("照合済みで注意のない採用品 →「特殊条件なし」", t.includes("特殊条件なし") && t.includes("ムコダイン"));
  t = await sectionText("カルボシステイン錠２５");
  check("下書き待ちの採用品 →「採用品だが、特殊条件はまだ未確認」", t.includes("未確認") && t.includes(pendingName));

  // --- 絞り込み（1語で複数品目） ---
  await type("アジル");
  const before = await page.locator('section.token[data-token="アジル"] .row').count();
  await page.locator('.chip[data-token="アジル"] .narrow').click();
  const boxes = page.locator('.chip[data-token="アジル"] .pop input');
  const nBox = await boxes.count();
  const odLabel = page.locator('.chip[data-token="アジル"] .pop label', { hasText: "ＯＤ錠" }).first();
  await odLabel.locator("input").uncheck();
  await page.waitForTimeout(200);
  t = await sectionText("アジル");
  check("絞り込みで外した品目は出ない", nBox > 1 && !t.includes("アジルサルタンＯＤ錠") && (await chipText("アジル")).includes("絞り込み中"), `boxes=${nBox}`);
  await page.keyboard.press("Escape"); // 絞り込みを閉じる（入力は残る）
  check("Esc 1回目は絞り込みを閉じるだけ", (await page.inputValue("#q")) === "アジル" && before > 0);

  // --- 種類で絞る ---
  await type("アジル アスパラ バイアス タケルダ カロナール");
  const allCount = await page.locator("section.token .row").count();
  await page.locator(".fk", { hasText: "腎機能・肝機能" }).click();
  await page.waitForTimeout(200);
  const kinds = await page.locator("section.token .row .kc .k").allInnerTexts();
  check("種類で絞ると、その種類の注意だけが出る", kinds.length > 0 && kinds.length < allCount && kinds.every((k) => k === "腎機能・肝機能"), kinds.join(","));
  await page.locator(".fk", { hasText: "すべて" }).click();
  await page.waitForTimeout(200);

  // EP ボタン：EP がある行だけ
  const cards = page.locator("section.token .row");
  const n = await cards.count();
  let epOk = true, epShown = false;
  const allRows = new Map(rows.map((r) => [r["要約"] + "|" + r["条件"], r]));
  for (let i = 0; i < n; i++) {
    const c = cards.nth(i);
    const hasBtn = (await c.locator("button.ep").count()) > 0;
    const sum = await c.locator(".sum").innerText();
    const cond = await c.locator(".cond").innerText();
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

  // 原文
  check("原文は最初は閉じている", !(await cards.first().locator(".more").isVisible()));
  await cards.first().locator("button.src-btn").click();
  const more = await cards.first().locator(".more").innerText();
  check("クリックで原文・書かれている欄・薬効分類が開く", more.includes("添付文書の原文") && more.includes("書かれている欄") && more.includes("薬効分類"));
  const html = await page.content();
  check("根拠XMLファイル名を出さない", !/\.xml/i.test(html));

  t = await sectionText("タケルダ");
  check("確認待ちの行に「未確認」", t.includes("未確認"));
  t = await sectionText("カロナール");
  check("採用外の行に「現在採用外」", t.includes("現在採用外"));
  if (SHOT) await page.screenshot({ path: path.join(SHOT, "1_results.png") });

  // --- 5分たった入力 ---
  await page.evaluate(() => { const real = Date.now; Date.now = () => real() + 5 * 60 * 1000 + 1000; });
  await page.waitForTimeout(10500);
  check("最後の入力から5分で「5分前の入力です」が出る", await page.locator("#stale").isVisible());
  check("5分前の入力では結果を薄くする（消さない）", await page.evaluate(() => document.body.classList.contains("is-stale")) && (await page.inputValue("#q")) !== "");
  if (SHOT) await page.screenshot({ path: path.join(SHOT, "2_stale.png") });
  await page.click("#staleKeep");
  check("「このまま使う」で表示が戻る", !(await page.locator("#stale").isVisible()));

  // クリア
  await page.click("#clear");
  check("クリアボタンで入力が消える", (await page.inputValue("#q")) === "");
  await type("アジル");
  await page.keyboard.press("Escape");
  check("Esc で入力が消える", (await page.inputValue("#q")) === "");

  const foot = await page.textContent("footer");
  check("下部に「最終判断は最新の添付文書で確認すること」", foot.includes("最終判断は最新の添付文書で確認すること"));

  // --- 2回目：版が同じなら meta だけ ---
  await page.evaluate(() => location.reload());
  await page.waitForSelector("#q:not([disabled])");
  fs1.reads = [];
  await page.reload();
  await page.waitForSelector("#q:not([disabled])");
  await page.waitForTimeout(300);
  check("版が同じなら meta の読み取りだけ", fs1.reads.length === 1 && fs1.reads[0] === "meta", fs1.reads.join(","));

  // --- 版が変わったら読み直す（Excel を1行直して upload した想定） ---
  const rows2 = JSON.parse(JSON.stringify(rows));
  rows2[0]["要約"] = "【テスト】直した内容";
  const fs2 = makeFirestore(rows2, products, 8, "2026-12-04 09:00");
  fs1.handle = fs2.handle.bind(fs2);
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
  await type("アジル ほげほげ");
  t = await sectionText("アジル");
  check("オフラインでも検索できる（採用品一覧も保存されている）", t.includes("アジルサルタン錠") && (await sectionText("ほげほげ")).includes("採用品に該当なし"));

  // --- 採用品一覧のない古いデータ（新しい upload を実行する前）でも動く ---
  const fs3 = makeFirestore(rows, null, 9, "2026-12-04 10:00");
  fs1.handle = fs3.handle.bind(fs3);
  await page.reload();
  await page.waitForSelector("#q:not([disabled])");
  await type("アジル ほげほげ");
  t = await sectionText("ほげほげ");
  check("採用品一覧がないときは「この表に一致なし（…の可能性）」と出す（「特殊条件なし」とは言わない）",
    t.includes("この表に一致なし") && !t.includes("特殊条件なし（"), t);

  // --- 狭い画面 ---
  await page.setViewportSize({ width: 400, height: 860 });
  await type("アジル バイアス ワルファリン ほげほげ");
  const sw = await page.evaluate(() => document.documentElement.scrollWidth);
  check("幅400pxでも横にはみ出さない", sw <= 400, `scrollWidth=${sw}`);
  if (SHOT) await page.screenshot({ path: path.join(SHOT, "3_narrow.png") });

  check("ページのスクリプトエラーがない", errors.length === 0, errors.join(" / "));

  await browser.close();
  srv.close();
  console.log(failed ? `\n${failed} 件 NG` : "\nすべて OK");
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
