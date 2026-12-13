#!/usr/bin/env node
/* 境界値テスト（第8章②）
 * 使い方（リポジトリの直下で）: node 小児散剤/tests/run_tests.js <データのフォルダ>
 *   例: node 小児散剤/tests/run_tests.js 小児散剤/extract_a
 *   データのフォルダには <YJコード>.json（抽出仕様.md の形）を置く。approved.json を渡すと、その中の商品を使う。
 * 期待値（tests/expected.json）は、計算ロジックや抽出結果とは別に、添付文書の原文から手で作ったもの。
 * 1件でも失敗した薬は公開データに入れない。終了コード：失敗があれば 1。
 */
'use strict';
const fs = require('fs');
const path = require('path');
const C = require('../app/calc.js');

const EPS = 1e-4;
const exp = JSON.parse(fs.readFileSync(path.join(__dirname, 'expected.json'), 'utf8'));
const src = process.argv[2];
if (!src) { console.error('データのフォルダ（または approved.json）を指定してください。'); process.exit(2); }

function loadData(p) {
  const out = {};
  if (fs.statSync(p).isDirectory()) {
    for (const f of fs.readdirSync(p)) if (f.endsWith('.json')) { const d = JSON.parse(fs.readFileSync(path.join(p, f), 'utf8')); out[d.yj_code] = d; }
  } else {
    const d = JSON.parse(fs.readFileSync(p, 'utf8'));
    for (const x of d.products || d) out[x.yj_code] = x;
  }
  return out;
}
const data = loadData(src);

const results = {}; // yj -> {pass, fail, msgs[]}
const rec = (yj, ok, msg) => {
  const r = (results[yj] = results[yj] || { pass: 0, fail: 0, msgs: [] });
  if (ok) r.pass++; else { r.fail++; r.msgs.push(msg); }
};
const near = (a, b) => a != null && b != null && Math.abs(a - b) <= EPS * Math.max(1, Math.abs(b));
const sameRange = (got, want) => (want === null ? got == null : got != null && near(got.min, want[0]) && near(got.max, want[1]));
const show = (r) => (r == null ? 'なし' : `${C.fmt(r.min, 4)}～${C.fmt(r.max, 4)}`);

// 含量
for (const [yj, s] of Object.entries(exp.strength)) {
  const d = data[yj];
  if (!d) { rec(yj, false, 'データがない'); continue; }
  const g = d.strength || {};
  rec(yj, g.unit === s.unit && near(g.value, s.value), `含量：期待 ${s.value} ${s.unit}／データ ${g.value} ${g.unit}`);
}

// 用量の範囲と判定
const label = (e) => (e.age_weight_conditions || []).map((c) => c.label || '').join(' ');
for (const c of exp.cases) {
  const d = data[c.yj];
  const name = `${c.yj} ${c.ind || ''} ${c.grp || ''} ${c.dt || ''} ${c.type} 体重${c.w}kg ${c.age}か月`.replace(/\s+/g, ' ');
  if (!d) { rec(c.yj, false, `${name}：データがない`); continue; }
  let ents = (d.entries || []).filter((e) => (c.type === 'none' ? e.dose_type === 'none' || !e.dose : e.dose_type === c.type));
  if (c.ind) {
    const nm = (e) => (e.indication && e.indication.name) || '';
    // 効能名がちょうど同じ entry があればそれを使う（「単純疱疹」と「…（単純疱疹）の発症抑制」を区別する）
    ents = ents.some((e) => nm(e) === c.ind) ? ents.filter((e) => nm(e) === c.ind) : ents.filter((e) => nm(e).includes(c.ind));
  }
  // 同じ効能・同じ型で量だけが違う entry（例：通常量と「重症の場合」）は、dose の min で選ぶ
  if (c.doseMin != null) ents = ents.filter((e) => e.dose && e.dose.min === c.doseMin);
  if (c.grp) ents = ents.filter((e) => label(e).includes(c.grp));
  if (c.dt) ents = ents.filter((e) => e.dose_stage === c.dt);
  if (!ents.length) { rec(c.yj, false, `${name}：当てはまる entry がない`); continue; }
  const rs = ents.map((e) => C.calcEntry(e, d.strength, c.w, c.age));
  const live = rs.filter((r) => r.status !== 'out_of_scope');
  if (c.status === 'out_of_scope') { rec(c.yj, live.length === 0, `${name}：条件外のはずが ${live.map((r) => r.status).join(',')}`); continue; }
  if (live.length !== 1) { rec(c.yj, false, `${name}：使える entry が ${live.length} 個（1個のはず）`); continue; }
  const r = live[0];
  rec(c.yj, r.status === c.status, `${name}：状態 期待 ${c.status}／結果 ${r.status} ${r.errors.join(' ')}`);
  const kinds = r.warnings.map((w) => w.kind);
  for (const k of c.warn || []) rec(c.yj, kinds.includes(k), `${name}：警告「${k}」が出ない`);
  for (const k of c.noWarn || []) rec(c.yj, !kinds.includes(k), `${name}：警告「${k}」が出てはいけない`);
  if (c.contraFirst) rec(c.yj, kinds[0] === 'contra', `${name}：投与しない条件の警告が、ほかの表示より先に出ていない`);
  if (c.status !== 'ok') continue;
  if ('perDay' in c) rec(c.yj, sameRange(r.perDay, c.perDay), `${name}：1日量 期待 ${c.perDay}／結果 ${show(r.perDay)}`);
  if ('perDose' in c) rec(c.yj, sameRange(r.perDose, c.perDose), `${name}：1回量 期待 ${c.perDose}／結果 ${show(r.perDose)}`);
  for (const [v, unit, per, want] of c.rx || []) {
    const j = C.judge(r, { value: v, unit, per }, d.strength);
    rec(c.yj, j && j.status === want, `${name}：処方 ${v}${unit || '(単位なし)'}/${per === 'day' ? '日' : '回'} 判定 期待 ${want}／結果 ${j && j.status}`);
  }
  // 1日の回数・日数つき（judgeRx）
  const e0 = ents[rs.indexOf(r)];
  for (const [v, unit, per, times, days, wMain, wOther, wNote, wTotal, wErr, wCap] of c.rx2 || []) {
    const x = C.judgeRx(r, { value: v, unit, per, times, days }, d.strength, e0);
    const nm2 = `${name}：処方 ${v}${unit}/${per === 'day' ? '日' : '回'} 1日${times}回 ${days}日分`;
    rec(c.yj, x.main && x.main.status === wMain, `${nm2} 判定 期待 ${wMain}／結果 ${x.main && x.main.status}`);
    rec(c.yj, (x.other ? x.other.status : null) === wOther, `${nm2} もう一方 期待 ${wOther}／結果 ${x.other && x.other.status}`);
    rec(c.yj, !!x.timesNote === wNote, `${nm2} 分割回数の警告 期待 ${wNote}／結果 ${!!x.timesNote}`);
    rec(c.yj, wTotal === null ? x.total == null : x.total != null && near(x.total.mg, wTotal), `${nm2} 総量 期待 ${wTotal}／結果 ${x.total && x.total.mg}`);
    rec(c.yj, x.errors.length === wErr, `${nm2} 入力エラー 期待 ${wErr}／結果 ${x.errors.length}`);
    if (wCap != null) { const n = ((x.other && x.other.capOver) || []).length; rec(c.yj, n === wCap, `${nm2} もう一方の上限超え 期待 ${wCap}／結果 ${n}`); }
  }
}

// ありえない入力（どの薬でも計算しない）
const anyEntry = { dose_type: 'mg_per_kg_day', dose: { basis: '成分量', per: 'day', min: 1, max: 1, unit: 'mg/kg' } };
for (const [w, a] of exp.invalid_inputs) {
  const r = C.calcEntry(anyEntry, { value: 100, unit: 'mg_per_g' }, w, a);
  rec('（入力）', r.status === 'error', `体重${w} 年齢${a}か月：エラーにならない`);
}

let fail = 0;
for (const [yj, r] of Object.entries(results).sort()) {
  const nm = data[yj] ? data[yj].product_name : '';
  console.log(`${r.fail ? '✗' : '○'} ${yj} ${nm}  合格 ${r.pass} / 失敗 ${r.fail}`);
  for (const m of r.msgs) console.log('    - ' + m);
  fail += r.fail;
}
console.log(fail ? `失敗 ${fail} 件` : 'すべて合格');
process.exit(fail ? 1 : 0);
