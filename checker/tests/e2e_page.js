// e2e_emulator.sh から呼ぶ：ページの Firestore 通信をエミュレーターへ回して、本物のページで読む。
const { chromium } = require("playwright");
const fs = require("fs");
const http = require("http");
const path = require("path");

const EMU = process.argv[2]; // 例：127.0.0.1:8080
const PROJECT = "demo-checker";
const WEB = path.join(__dirname, "..", "web");
let failed = 0;
const check = (name, ok, d) => { console.log((ok ? "OK   " : "NG   ") + name + (ok || !d ? "" : "  → " + d)); if (!ok) failed++; };

(async () => {
  // エミュレーターの文書一覧（古い版が消えているか）
  const list = await (await fetch(`http://${EMU}/v1/projects/${PROJECT}/databases/(default)/documents/checker?pageSize=100`)).json();
  const ids = (list.documents || []).map((d) => d.name.split("/").pop()).sort();
  check("3回目の upload 後は版3・版2（1つ前）と meta だけが残る",
    ids.includes("meta") && ids.every((i) => i === "meta" || /^(data|products)_v[23]_/.test(i)) && ids.some((i) => i.startsWith("data_v3_")), ids.join(","));
  check("採用品一覧も同じ版で入る", ids.includes("products_v3_0"), ids.join(","));

  const srv = http.createServer((req, res) => {
    const p = decodeURIComponent(req.url.split("?")[0]);
    if (p === "/config.js") return res.end(`window.CHECKER_CONFIG={projectId:"${PROJECT}",apiKey:""};`);
    const f = path.join(WEB, p === "/" ? "index.html" : p);
    if (!fs.existsSync(f)) { res.statusCode = 404; return res.end(); }
    res.setHeader("Content-Type", { ".html": "text/html", ".js": "text/javascript", ".css": "text/css" }[path.extname(f)]);
    res.end(fs.readFileSync(f));
  }).listen(0);
  await new Promise((r) => srv.on("listening", r));

  const browser = await chromium.launch();
  const page = await browser.newPage();
  const reads = [];
  await page.route("https://firestore.googleapis.com/**", async (route) => {
    const u = new URL(route.request().url());
    reads.push(u.pathname.split("/").pop());
    const r = await fetch(`http://${EMU}${u.pathname}`);
    route.fulfill({ status: r.status, contentType: "application/json", body: await r.text() });
  });
  await page.goto(`http://localhost:${srv.address().port}/`);
  await page.waitForSelector("#q:not([disabled])");
  const counts = await page.textContent("#counts");
  check("ページ側の件数が upload の表示と一致（1,633行：採用中1,632・確認待ち1）",
    counts.includes("1,633") && counts.includes("採用中 1632") && counts.includes("確認待ち 1"), counts);
  const st = await page.textContent("#dataStatus");
  check("更新日が出る", /データ更新日：\d{4}-\d{2}-\d{2} \d{2}:\d{2}/.test(st), st);
  await page.fill("#q", "アスパラ");
  await page.waitForTimeout(300);
  const body = await page.locator("#results").innerText();
  check("直した内容が出る", body.includes("【E2Eテスト】直した内容"));
  check("確認待ちにした行に「未確認」", body.includes("未確認"));
  reads.length = 0;
  await page.reload();
  await page.waitForSelector("#q:not([disabled])");
  check("開き直しても版が同じなら meta だけ読む", reads.length === 1 && reads[0] === "meta", reads.join(","));

  await browser.close();
  srv.close();
  console.log(failed ? `\n${failed} 件 NG` : "\nすべて OK");
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
