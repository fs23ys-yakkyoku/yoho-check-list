/* 小児散剤 用量計算ロジック（画面から切り離した純粋な関数）
 * - 添付文書から抽出・承認したデータ（entry）だけを使う。換算式・推奨量・「適宜増減」の数値化はしない。
 * - ブラウザでは window.PedsCalc、Node では require() で使う（tests/ から直接検査する）。
 * - 量はすべて成分量 mg を基準に計算し、製剤量（g・mL）は濃度で換算して並べて出す。
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.PedsCalc = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // 入力として受け付ける範囲（ありえない入力を弾くため。用量の判断には使わない）
  const LIMITS = { weightMin: 0, weightMax: 150, ageMonthsMax: 240 };
  // 浮動小数点の誤差対策：mg を 1e-6 単位に丸めてから比べる
  const q = (x) => Math.round(x * 1e6) / 1e6;
  const le = (a, b) => q(a) <= q(b);
  const lt = (a, b) => q(a) < q(b);

  /** 範囲 {min,min_inclusive,max,max_inclusive} に値が入るか。端が null の側は制限なし。
   *  端があるのに inclusive が null の場合は判定できない（null を返す）。 */
  function inRange(v, r) {
    if (!r) return true;
    if (r.min != null) {
      if (r.min_inclusive == null) return null;
      if (r.min_inclusive ? lt(v, r.min) : le(v, r.min)) return false;
    }
    if (r.max != null) {
      if (r.max_inclusive == null) return null;
      if (r.max_inclusive ? lt(r.max, v) : le(r.max, v)) return false;
    }
    return true;
  }
  const hasBounds = (r) => r && (r.min != null || r.max != null);

  /** 入力の検査。エラーがあれば計算しない。 */
  function validateInput(weightKg, ageMonths) {
    const errors = [];
    if (typeof weightKg !== 'number' || !Number.isFinite(weightKg)) errors.push('体重を数値で入れてください。');
    else if (weightKg <= LIMITS.weightMin) errors.push('体重は0より大きい値を入れてください。');
    else if (weightKg > LIMITS.weightMax) errors.push(`体重が大きすぎます（${LIMITS.weightMax}kgまで）。入力を確かめてください。`);
    if (typeof ageMonths !== 'number' || !Number.isFinite(ageMonths) || !Number.isInteger(ageMonths)) errors.push('年齢を入れてください（歳・か月）。');
    else if (ageMonths < 0) errors.push('年齢がマイナスです。');
    else if (ageMonths > LIMITS.ageMonthsMax) errors.push(`年齢が大きすぎます（${LIMITS.ageMonthsMax / 12}歳まで）。`);
    return errors;
  }

  /** 製剤量（g・mL）→ 成分量 mg。strength = {value, unit:'mg_per_g'|'mg_per_mL'} */
  function toMg(amount, unit, strength) {
    if (unit === 'mg') return { mg: amount };
    const need = strength && strength.unit === 'mg_per_g' ? 'g' : strength && strength.unit === 'mg_per_mL' ? 'mL' : null;
    if (!need || strength.value == null) return { error: 'この薬は濃度が登録されていないため、製剤量では判定できません。' };
    if (unit !== need) return { error: `この薬の製剤量は ${need} で入れてください（${unit} は使えません）。` };
    return { mg: amount * strength.value };
  }
  /** 成分量 mg → 製剤量 {value, unit} */
  function toProduct(mg, strength) {
    if (mg == null || !strength || !strength.value) return null;
    if (strength.unit === 'mg_per_g') return { value: mg / strength.value, unit: 'g' };
    if (strength.unit === 'mg_per_mL') return { value: mg / strength.value, unit: 'mL' };
    return null;
  }

  /** bands などの量を成分量 mg に直す。 */
  function amountToMg(x, basis, unit, strength) {
    if (x == null) return null;
    if (basis === '製剤量') { const r = toMg(x, unit, strength); return r.error ? null : r.mg; }
    return unit == null || unit === 'mg' ? x : null;
  }

  /** 1つの entry について計算する。
   *  戻り値: {status, warnings[], errors[], perDay:{min,max}|null, perDose:{min,max}|null, band, notes[]}
   *  status: 'error' | 'not_applicable'（計算対象外）| 'out_of_scope'（年齢・体重の条件外）| 'table_only' | 'ok' */
  function calcEntry(entry, strength, weightKg, ageMonths) {
    const res = { status: 'ok', warnings: [], errors: [], notes: [], perDay: null, perDose: null, band: null };
    res.errors = validateInput(weightKg, ageMonths);
    if (res.errors.length) { res.status = 'error'; return res; }
    if (!entry) { res.status = 'not_applicable'; return res; }

    // 投与しない条件は、計算より先に必ず出す（小児用量の記載がなく計算しない薬でも出す）
    for (const c of entry.contraindications_peds || []) res.warnings.push({ kind: 'contra', text: c });
    if (entry.dose_type === 'none' || !entry.dose) { res.status = 'not_applicable'; return res; }

    // 年齢・体重の条件
    for (const c of entry.age_weight_conditions || []) {
      const v = c.kind === 'age' ? ageMonths : c.kind === 'weight' ? weightKg : null;
      // 年齢・体重以外の条件（患者の状態など。抽出仕様の kind:"other"）は自動判定せず、必ず原文の対象を出す。
      if (c.kind === 'other') { res.warnings.push({ kind: 'other_condition', text: `対象：${c.label || c.text || ''}（年齢・体重以外の条件。判断は薬剤師が行う）`, source: c.text || '' }); continue; }
      // 年齢の区切りが書かれていない区分（乳児・幼児・学童など）は自動判定しない。一般的な区切りを当てはめない（第12章）。
      if (v != null && !hasBounds(c) && c.label) { res.warnings.push({ kind: 'age_label_only', text: `対象：${c.label}（添付文書に${c.kind === 'age' ? '年齢' : '体重'}の区切りの記載なし。判断は薬剤師が行う）`, source: c.text || '' }); continue; }
      if (v == null || !hasBounds(c)) continue;
      const ok = inRange(v, c);
      if (ok === false) { res.warnings.push({ kind: 'condition', text: `添付文書の対象（${c.text || c.label || ''}）に当たりません。` }); res.status = 'out_of_scope'; }
      if (ok === null) res.warnings.push({ kind: 'condition', text: `条件の境界が不明確です（${c.text || ''}）。添付文書で確認してください。` });
    }
    if (res.status === 'out_of_scope') return res;

    const d = entry.dose, dv = entry.divisions || {};
    const dmin = dv.min, dmax = dv.max;
    const fromDay = (lo, hi) => { res.perDay = { min: lo, max: hi }; if (dmin && dmax) res.perDose = { min: lo / dmax, max: hi / dmin }; };
    const fromDose = (lo, hi) => { res.perDose = { min: lo, max: hi }; if (dmin && dmax) res.perDay = { min: lo * dmin, max: hi * dmax }; };

    if (entry.dose_type === 'mg_per_kg_day' || entry.dose_type === 'mg_per_kg_dose') {
      if (d.min == null || d.max == null) { res.status = 'error'; res.errors.push('用量の数値が登録されていません。'); return res; }
      let lo = d.min * weightKg, hi = d.max * weightKg;
      if (d.basis === '製剤量') { lo = amountToMg(lo, '製剤量', strength.unit === 'mg_per_g' ? 'g' : 'mL', strength); hi = amountToMg(hi, '製剤量', strength.unit === 'mg_per_g' ? 'g' : 'mL', strength); }
      (entry.dose_type === 'mg_per_kg_day' ? fromDay : fromDose)(lo, hi);
    } else if (entry.dose_type === 'fixed') {
      const lo = amountToMg(d.min, d.basis, d.unit, strength), hi = amountToMg(d.max, d.basis, d.unit, strength);
      if (lo == null || hi == null) { res.status = 'error'; res.errors.push('用量の数値が登録されていません。'); return res; }
      (d.per === 'dose' ? fromDose : fromDay)(lo, hi);
    } else if (entry.dose_type === 'age_table' || entry.dose_type === 'weight_table') {
      const key = entry.dose_type === 'age_table' ? 'age' : 'weight', v = key === 'age' ? ageMonths : weightKg;
      const bands = d.bands || [];
      if (bands.some((b) => !hasBounds(b[key]))) { res.status = 'table_only'; res.notes.push('表の区切りに数値の境界がないため、自動では選べません。表を見て判断してください。'); return res; }
      const hit = bands.filter((b) => inRange(v, b[key]) === true);
      if (hit.length !== 1) { res.status = 'out_of_scope'; res.warnings.push({ kind: 'condition', text: hit.length ? '表の区切りが重なっています。添付文書で確認してください。' : `添付文書の表の範囲（${key === 'age' ? '年齢' : '体重'}）に当たりません。` }); return res; }
      const b = hit[0]; res.band = b;
      const lo = amountToMg(b.min, b.basis, b.unit, strength), hi = amountToMg(b.max, b.basis, b.unit, strength);
      if (lo == null || hi == null) { res.status = 'error'; res.errors.push('表の数値を成分量に直せません（濃度・単位を確認）。'); return res; }
      (b.per === 'dose' ? fromDose : fromDay)(lo, hi);
    } else { res.status = 'error'; res.errors.push('未対応の用量の型です。'); return res; }

    // 上限量（添付文書に書かれたものだけ）
    const m = entry.max_dose || {};
    const caps = [];
    if (m.per_dose_mg != null) caps.push(['dose', m.per_dose_mg, `1回 ${m.per_dose_mg}mg`]);
    if (m.per_dose_mg_per_kg != null) caps.push(['dose', m.per_dose_mg_per_kg * weightKg, `1回 ${m.per_dose_mg_per_kg}mg/kg`]);
    if (m.per_day_mg != null) caps.push(['day', m.per_day_mg, `1日 ${m.per_day_mg}mg`]);
    if (m.per_day_mg_per_kg != null) caps.push(['day', m.per_day_mg_per_kg * weightKg, `1日 ${m.per_day_mg_per_kg}mg/kg`]);
    res.caps = caps.map(([per, mg, label]) => ({ per, mg, label }));
    for (const c of res.caps) {
      const r = c.per === 'dose' ? res.perDose : res.perDay;
      if (r && lt(c.mg, r.max)) res.warnings.push({ kind: 'cap', text: `体重から計算した${c.per === 'dose' ? '1回' : '1日'}量の上限側（${fmt(r.max)}mg）が、添付文書の上限（${c.label}＝${fmt(c.mg)}mg）を超えます。` });
    }
    if (m.adult_dose_cap) res.warnings.push({ kind: 'adult', text: `「${m.adult_dose_text || '成人の用量を超えない'}」と記載があります。成人量と比べて確認してください。` });
    if (entry.adjust) res.notes.push(`添付文書の記載：「${entry.adjust}」（増減後の範囲は計算していません）`);
    return res;
  }

  /** 処方量の判定。rx = {value, unit:'mg'|'g'|'mL', per:'day'|'dose'}。単位・1日/1回が未選択なら判定しない。 */
  function judge(res, rx, strength) {
    if (!rx || rx.value == null || rx.value === '') return null;
    if (!rx.unit) return { status: 'need_unit', text: '単位（mg＝成分量 か g・mL＝製剤量）を選んでください。' };
    if (!rx.per) return { status: 'need_per', text: '1日量か1回量かを選んでください。' };
    if (typeof rx.value !== 'number' || !Number.isFinite(rx.value) || rx.value <= 0) return { status: 'error', text: '処方量は0より大きい数値を入れてください。' };
    if (!res || res.status !== 'ok') return { status: 'unable', text: '用量範囲が出ていないため判定できません。' };
    const conv = toMg(rx.value, rx.unit, strength);
    if (conv.error) return { status: 'error', text: conv.error };
    const r = rx.per === 'day' ? res.perDay : res.perDose;
    if (!r) return Object.assign(judgeMg(res, conv.mg, rx.per), { text: `添付文書の記載からは${rx.per === 'day' ? '1日' : '1回'}量の範囲が出せません（分割回数の記載がないなど）。もう一方で入れてください。` });
    return judgeMg(res, conv.mg, rx.per);
  }
  /** 成分量 mg を、1日量（per='day'）か1回量（per='dose'）の範囲と上限に当てる。
   *  範囲が出せないとき（分割回数の記載がないなど）も、添付文書の上限（1日○mg など）は capOver で見る。 */
  function judgeMg(res, mg, per) {
    const r = per === 'day' ? res.perDay : res.perDose;
    const capOver = (res.caps || []).filter((c) => c.per === per && lt(c.mg, mg));
    if (!r) return { status: 'unable', text: `添付文書の記載からは${per === 'day' ? '1日' : '1回'}量の範囲が出せません（分割回数の記載がないなど）。`, mg, capOver };
    let status = 'in', text = '範囲内';
    if (lt(mg, r.min)) { status = 'below'; text = '下回る'; }
    else if (lt(r.max, mg)) { status = 'above'; text = '上限超え'; }
    return { status, text, mg, range: r, capOver };
  }

  /** 1日の回数と日数を足した処方の判定。rx = {value, unit, per, times, days}（times・days は空でもよい）。
   *  - main：入れた量（1日量か1回量）の判定（judge と同じ）。
   *  - other：回数があれば、もう一方（1日量＝1回量×回数、1回量＝1日量÷回数）も同じ範囲・上限に当てる。
   *  - timesNote：回数が添付文書の分割回数の範囲から外れるとき（範囲が書かれている entry だけ）。
   *  - total：日数があれば、処方の総量（成分 mg）。1日量が分からない（1回量だけで回数なし）ときは出さない。
   *  - rangeTotal：日数があれば、添付文書の1日量の範囲×日数（表示用。推奨量ではない）。
   *  入力の誤り（回数・日数が正の整数でない）は errors に入れ、その項目は使わない。 */
  function judgeRx(res, rx, strength, entry) {
    const out = { main: judge(res, rx, strength), other: null, timesNote: null, total: null, rangeTotal: null, errors: [] };
    const posInt = (x, max) => typeof x === 'number' && Number.isInteger(x) && x >= 1 && x <= max;
    let times = null, days = null;
    if (rx && rx.times != null && rx.times !== '') { if (posInt(rx.times, 12)) times = rx.times; else out.errors.push('1日の回数は1〜12の整数で入れてください。'); }
    if (rx && rx.days != null && rx.days !== '') { if (posInt(rx.days, 365)) days = rx.days; else out.errors.push('日数は1〜365の整数で入れてください。'); }
    if (res && res.status === 'ok' && days && res.perDay) out.rangeTotal = { min: res.perDay.min * days, max: res.perDay.max * days, days };
    const dv = (entry && entry.divisions) || {};
    if (times && dv.min != null && dv.max != null && (times < dv.min || times > dv.max)) {
      out.timesNote = { times, text: `1日${times}回は、添付文書の分割回数（${dv.min === dv.max ? dv.min : dv.min + '〜' + dv.max}回）と違います。` };
    }
    const m = out.main;
    if (!m || !['in', 'below', 'above'].includes(m.status)) return out;
    let dayMg = rx.per === 'day' ? m.mg : null;
    if (times) {
      const per = rx.per === 'day' ? 'dose' : 'day';
      const mg = rx.per === 'day' ? m.mg / times : m.mg * times;
      out.other = Object.assign(judgeMg(res, mg, per), { per, times });
      if (per === 'day') dayMg = mg;
    }
    if (days && dayMg != null) out.total = { mg: dayMg * days, days };
    return out;
  }

  /** 表示用：小数第2位まで（丸めは表示だけ。判定には使わない） */
  function fmt(x, digits) {
    if (x == null || !Number.isFinite(x)) return '—';
    return x.toFixed(digits == null ? 2 : digits);
  }

  return { LIMITS, inRange, validateInput, toMg, toProduct, calcEntry, judge, judgeMg, judgeRx, fmt };
});
