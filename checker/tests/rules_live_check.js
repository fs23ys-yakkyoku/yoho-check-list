// 本番の Firestore で、ブラウザと同じ方法（鍵なし・REST）で書き込みが拒否されることを確かめる。
// 使い方（checker フォルダで）：  node tests/rules_live_check.js
// web/config.js の projectId と apiKey を使う。読み取りは成功し、書き込み・削除は 403 になれば OK。
const fs = require("fs");
const path = require("path");
const src = fs.readFileSync(path.join(__dirname, "..", "web", "config.js"), "utf8");
const projectId = (src.match(/projectId:\s*"([^"]*)"/) || [])[1];
const apiKey = (src.match(/apiKey:\s*"([^"]*)"/) || [])[1];
if (!projectId) { console.error("web/config.js に projectId を書いてください"); process.exit(2); }
const base = `https://firestore.googleapis.com/v1/projects/${projectId}/databases/(default)/documents`;
const k = apiKey ? `key=${apiKey}` : "";

(async () => {
  let failed = 0;
  const t = (name, ok, s) => { console.log((ok ? "OK   " : "NG   ") + name + `（HTTP ${s}）`); if (!ok) failed++; };
  let r = await fetch(`${base}/checker/meta?${k}`);
  t("meta を読める", r.status === 200, r.status);
  const body = JSON.stringify({ fields: { version: { integerValue: "999" } } });
  r = await fetch(`${base}/checker/meta?${k}`, { method: "PATCH", body, headers: { "Content-Type": "application/json" } });
  t("meta を書き換えられない", r.status === 403, r.status);
  r = await fetch(`${base}/checker?documentId=rules_test&${k}`, { method: "POST", body, headers: { "Content-Type": "application/json" } });
  t("新しい文書を足せない", r.status === 403, r.status);
  r = await fetch(`${base}/checker/meta?${k}`, { method: "DELETE" });
  t("meta を消せない", r.status === 403, r.status);
  r = await fetch(`${base}/patients?documentId=x&${k}`, { method: "POST", body, headers: { "Content-Type": "application/json" } });
  t("他のコレクションに書けない", r.status === 403, r.status);
  console.log(failed ? `\n${failed} 件 NG` : "\nすべて OK");
  process.exit(failed ? 1 : 0);
})();
