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
const fromApproved = !fs.statSync(src).isDirectory();
const skipAdult = new Set();

const results = {}; // yj -> {pass, fail, msgs[]}
// 期待値はあるが、渡したデータに入っていない商品（承認前の商品など）は飛ばす。飛ばした数は最後に出す
const skip = new Set();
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
  if (!d) { skip.add(yj); continue; }
  const g = d.strength || {};
  // value が null の期待は「濃度を1つに決められない（配合剤など）」：データも null であること
  rec(yj, s.value === null ? g.value == null : g.unit === s.unit && near(g.value, s.value), `含量：期待 ${s.value} ${s.unit}／データ ${g.value} ${g.unit}`);
}

// 用量の範囲と判定
const label = (e) => (e.age_weight_conditions || []).map((c) => c.label || '').join(' ');
for (const c of exp.cases) {
  const d = data[c.yj];
  // adult: true は成人量（参考）（adult_reference）の entry。年齢・体重は使わない（小児の量に直さない）
  const name = (c.adult ? `${c.yj} 成人量（参考） ${c.ind || ''} ${c.dt || ''} ${c.type}` : `${c.yj} ${c.ind || ''} ${c.grp || ''} ${c.dt || ''} ${c.type} 体重${c.w}kg ${c.age}か月`).replace(/\s+/g, ' ');
  if (!d) { skip.add(c.yj); continue; }
  // approved.json では、成人量（参考）が承認されていない商品（adult_reference がない）の成人量のケースは飛ばす
  if (c.adult && fromApproved && !Array.isArray(d.adult_reference)) { skipAdult.add(c.yj); continue; }
  let ents = ((c.adult ? d.adult_reference : d.entries) || []).filter((e) => (c.type === 'none' ? e.dose_type === 'none' || !e.dose : e.dose_type === c.type));
  if (c.ind) {
    const nm = (e) => (e.indication && e.indication.name) || '';
    // 効能名がちょうど同じ entry があればそれを使う（「単純疱疹」と「…（単純疱疹）の発症抑制」を区別する）
    ents = ents.some((e) => nm(e) === c.ind) ? ents.filter((e) => nm(e) === c.ind) : ents.filter((e) => nm(e).includes(c.ind));
  }
  // 同じ効能・同じ型で量だけが違う entry（例：通常量と「重症の場合」）は、dose の min で選ぶ
  if (c.doseMin != null) ents = ents.filter((e) => e.dose && e.dose.min === c.doseMin);
  if (c.doseMax != null) ents = ents.filter((e) => e.dose && e.dose.max === c.doseMax);
  if (c.grp) ents = ents.filter((e) => label(e).includes(c.grp));
  if (c.dt) ents = ents.filter((e) => e.dose_stage === c.dt);
  if (!ents.length) { rec(c.yj, false, `${name}：当てはまる entry がない`); continue; }
  const rs = ents.map((e) => (c.adult ? C.calcEntry(e, d.strength, null, null, { reference: true }) : C.calcEntry(e, d.strength, c.w, c.age)));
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
  // 量の単位（mg に直せる量は mg、μg は μg、それ以外は添付文書の単位：滴・包・mEq・濃度のない g など）
  if (c.unit) rec(c.yj, r.unit === c.unit, `${name}：単位 期待 ${c.unit}／結果 ${r.unit}`);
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

// 成人量（参考）がある商品は、小児用量の欄が「記載なし」だけであること（抽出仕様）
for (const [yj, d] of Object.entries(data)) {
  if (!Array.isArray(d.adult_reference)) continue;
  rec(yj, (d.entries || []).length > 0 && d.entries.every((e) => e.dose_type === 'none' || !e.dose), '成人量（参考）があるのに、小児用量の欄に量がある');
}

// ありえない入力（どの薬でも計算しない）
const anyEntry = { dose_type: 'mg_per_kg_day', dose: { basis: '成分量', per: 'day', min: 1, max: 1, unit: 'mg/kg' } };
for (const [w, a] of exp.invalid_inputs) {
  const r = C.calcEntry(anyEntry, { value: 100, unit: 'mg_per_g' }, w, a);
  rec('（入力）', r.status === 'error', `体重${w} 年齢${a}か月：エラーにならない`);
}

// 判定の言い方（2026-12-14 ユーザーの指示）：「上限超え」は添付文書の上限だけ。用量範囲とのずれは割合で出す。
{
  const one = { perDay: { min: 70, max: 70 }, perDose: null, caps: [{ per: 'day', mg: 100, label: '1日 10mg/kg' }] };
  const a = C.judgeMg(one, 72.1, 'day');
  rec('（判定の言い方）', a.status === 'above' && a.text === '添付文書の通常量の 103%' && a.capOver.length === 0, `1つの値 70mg に 72.1mg：${a.status} ${a.text}`);
  const b = C.judgeMg(one, 70, 'day');
  rec('（判定の言い方）', b.status === 'in' && b.text === '添付文書の通常量どおり', `1つの値 70mg に 70mg：${b.text}`);
  const c = C.judgeMg(one, 70.2, 'day');
  rec('（判定の言い方）', c.text === '添付文書の通常量の 100.3%', `100% 近くは小数第1位：${c.text}`);
  const d = C.judgeMg(one, 120, 'day');
  rec('（判定の言い方）', d.capOver.length === 1 && !/上限/.test(d.text), `上限超えは capOver だけ：${d.text}`);
  const rg = { perDay: { min: 300, max: 600 }, caps: [] };
  rec('（判定の言い方）', C.judgeMg(rg, 450, 'day').text === '用量範囲内', '範囲の中');
  rec('（判定の言い方）', C.judgeMg(rg, 240, 'day').text === '用量範囲より少ない（範囲の最小量の 80%）', '範囲より少ない');
  rec('（判定の言い方）', C.judgeMg(rg, 720, 'day').text === '用量範囲より多い（範囲の最大量の 120%）', '範囲より多い');
}

// 生年月日から年齢（2026-12-14 ユーザーの指示）
{
  const T = '（生年月日）';
  const P = (x) => C.parseDate(x);
  const eq = (a, y, m, d) => a && a.y === y && a.m === m && a.d === d;
  rec(T, eq(P('2020/4/15'), 2020, 4, 15) && eq(P('２０２０－０４－１５'), 2020, 4, 15) && eq(P('20200415'), 2020, 4, 15) && eq(P('2020年4月15日'), 2020, 4, 15), '西暦の書き方');
  rec(T, eq(P('R2.4.15'), 2020, 4, 15) && eq(P('令和2年4月15日'), 2020, 4, 15) && eq(P('r2/4/15'), 2020, 4, 15) && eq(P('H31.4.30'), 2019, 4, 30) && eq(P('R元.5.1'), 2019, 5, 1), '和暦の書き方');
  rec(T, !!P('R1.4.30').error && !!P('H31.5.1').error && !!P('2021/2/29').error && !!P('2020/13/1').error && !!P('あいう').error, 'ない日・元号の外は誤り');
  const A = (b, base) => C.ageFromBirth(P(b), P(base));
  rec(T, A('2019/12/14', '2026/12/14').months === 84, '誕生日の当日に7歳（84か月）');
  rec(T, A('2019/12/15', '2026/12/14').months === 83 && A('2019/12/15', '2026/12/14').nextBirthdayDays === 1, '誕生日の前日は6歳11か月、あと1日');
  rec(T, A('2026/1/31', '2026/2/28').months === 0 && A('2026/1/31', '2026/3/1').months === 1, '1/31生まれは3/1に1か月');
  rec(T, A('2020/2/29', '2025/2/28').years === 4 && A('2020/2/29', '2025/3/1').years === 5, '2/29生まれは平年の3/1に年をとる');
  rec(T, !!A('2027/1/1', '2026/12/14').error, '基準日より後の生年月日は誤り');
}

let fail = 0;
for (const [yj, r] of Object.entries(results).sort()) {
  const nm = data[yj] ? data[yj].product_name : '';
  console.log(`${r.fail ? '✗' : '○'} ${yj} ${nm}  合格 ${r.pass} / 失敗 ${r.fail}`);
  for (const m of r.msgs) console.log('    - ' + m);
  fail += r.fail;
}
if (skipAdult.size) console.log(`（成人量（参考）がまだ承認されていない商品 ${skipAdult.size} 品目は、成人量のケースを飛ばした）`);
if (skip.size) console.log(`（期待値はあるがデータにない商品 ${skip.size} 品目は飛ばした）`);
console.log(fail ? `失敗 ${fail} 件` : 'すべて合格');
process.exit(fail ? 1 : 0);
