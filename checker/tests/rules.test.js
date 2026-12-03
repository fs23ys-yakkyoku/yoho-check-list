// セキュリティルールのテスト：誰でも読める／ページ（ブラウザ）からの書き込みはすべて拒否。
// Firestore エミュレーターで firestore.rules をそのまま試す。
// 使い方（checker フォルダで）：
//   npx firebase emulators:exec --only firestore --project demo-checker "node tests/rules.test.js"
const { initializeTestEnvironment, assertSucceeds, assertFails } = require("@firebase/rules-unit-testing");
const { doc, getDoc, setDoc, updateDoc, deleteDoc, collection, addDoc } = require("firebase/firestore");
const fs = require("fs");
const path = require("path");

(async () => {
  const env = await initializeTestEnvironment({
    projectId: "demo-checker",
    firestore: { rules: fs.readFileSync(path.join(__dirname, "..", "firestore.rules"), "utf8") },
  });
  // アップロード用スクリプトと同じく、ルールを通さずに meta を置く
  await env.withSecurityRulesDisabled(async (ctx) => {
    const db = ctx.firestore();
    await setDoc(doc(db, "checker/meta"), { version: 1, chunks: 1 });
    await setDoc(doc(db, "checker/data_v1_0"), { rows: "[]" });
  });

  const anon = env.unauthenticatedContext().firestore();
  const user = env.authenticatedContext("someone").firestore();
  let failed = 0;
  const t = async (name, p) => {
    try { await p; console.log("OK   " + name); } catch (e) { failed++; console.log("NG   " + name + "  → " + e.message); }
  };

  await t("誰でも meta を読める", assertSucceeds(getDoc(doc(anon, "checker/meta"))));
  await t("誰でもデータを読める", assertSucceeds(getDoc(doc(anon, "checker/data_v1_0"))));
  await t("meta を書き換えられない", assertFails(setDoc(doc(anon, "checker/meta"), { version: 999 })));
  await t("meta を一部変更できない", assertFails(updateDoc(doc(anon, "checker/meta"), { version: 999 })));
  await t("データを消せない", assertFails(deleteDoc(doc(anon, "checker/data_v1_0"))));
  await t("新しい文書を足せない", assertFails(addDoc(collection(anon, "checker"), { x: 1 })));
  await t("ログインしていても書けない", assertFails(setDoc(doc(user, "checker/meta"), { version: 999 })));
  await t("他のコレクションは読めない", assertFails(getDoc(doc(anon, "other/x"))));
  await t("他のコレクションに書けない", assertFails(setDoc(doc(anon, "patients/x"), { name: "x" })));

  await env.cleanup();
  console.log(failed ? `\n${failed} 件 NG` : "\nすべて OK");
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
