/* 小児散剤 用量計算ロジック（画面から切り離した純粋な関数）
 * - 添付文書から抽出・承認したデータ（entry）だけを使う。換算式・推奨量・「適宜増減」の数値化はしない。
 * - ブラウザでは window.PedsCalc、Node では require() で使う（tests/ から直接検査する）。
 * - 量は成分量 mg を基準に計算し、製剤量（g・mL）は濃度で換算して並べて出す。
 *   添付文書が μg・mEq・滴・包、または濃度のない製剤量（配合剤の g など）で書いているときは、その単位のまま計算する（res.unit）。
 *   単位の換算は、mg と μg の間（1000倍）と、濃度（○○_per_g・○○_per_mL）による成分量と製剤量の間だけ。それ以外は換算しない。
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

  /* ---------- 単位 ---------- */
  const COMP = { mg: 1, 'μg': 0.001 }; // mg に直す倍率（成分量の単位どうしの換算はこの2つだけ）
  const COMP_UNITS = ['mg', 'μg', 'mEq'];
  const isComp = (u) => COMP_UNITS.includes(u);
  /** 含量 {value, unit:'mg_per_g'|'mg_per_mL'|'μg_per_g'|'μg_per_mL'|'mEq_per_g'|…} → {cu:成分の単位, pu:製剤の単位, v} */
  function splitStrength(st) {
    if (!st || st.value == null || !st.unit) return null;
    const m = /^(mg|μg|mEq)_per_(g|mL)$/.exec(st.unit);
    return m ? { cu: m[1], pu: m[2], v: st.value } : null;
  }
  const sameKind = (x, from, to) => (from === to ? x : COMP[from] != null && COMP[to] != null ? (x * COMP[from]) / COMP[to] : null);
  /** 量 x（単位 u）を単位 to に直す。直せなければ null。 */
  function convert(x, u, to, st) {
    if (x == null || u == null || to == null) return null;
    const d = sameKind(x, u, to);
    if (d != null) return d;
    const s = splitStrength(st);
    if (!s || !s.v) return null;
    if (u === s.pu) return sameKind(x * s.v, s.cu, to); // 製剤量 → 成分量
    if (to === s.pu) { const c = sameKind(x, u, s.cu); return c == null ? null : c / s.v; } // 成分量 → 製剤量
    return null;
  }
  /** 結果の単位 u の量 x を、製剤量と成分量の組にする（出せないほうは null）。 */
  function pair(x, u, st) {
    if (x == null) return { prod: null, comp: null };
    const s = splitStrength(st);
    if (isComp(u)) {
      const pv = s ? convert(x, u, s.pu, st) : null;
      return { comp: { value: x, unit: u }, prod: pv == null ? null : { value: pv, unit: s.pu } };
    }
    const cv = s ? convert(x, u, s.cu, st) : null;
    return { prod: { value: x, unit: u }, comp: cv == null ? null : { value: cv, unit: s.cu } };
  }

  /** 製剤量（g・mL）→ 成分量 mg。strength = {value, unit:'mg_per_g'|'mg_per_mL'|…} */
  function toMg(amount, unit, strength) {
    if (unit === 'mg') return { mg: amount };
    const s = splitStrength(strength);
    if (!s) return { error: 'この薬は濃度が登録されていないため、製剤量では判定できません。' };
    if (unit !== s.pu && COMP[unit] == null) return { error: `この薬の製剤量は ${s.pu} で入れてください（${unit} は使えません）。` };
    const v = convert(amount, unit, 'mg', strength);
    return v == null ? { error: `${unit} を成分量に直せません。` } : { mg: v };
  }
  /** 成分量 mg → 製剤量 {value, unit} */
  function toProduct(mg, strength) {
    const s = splitStrength(strength);
    if (mg == null || !s || !s.v) return null;
    const v = convert(mg, 'mg', s.pu, strength);
    return v == null ? null : { value: v, unit: s.pu };
  }

  /** dose・band の量の単位（/kg を除いたもの）。書いていなければ、成分量は mg、製剤量は含量の製剤の単位。 */
  function amountUnit(x, strength) {
    const u = x && x.unit ? String(x.unit).replace(/\/(kg|m2)$/, '') : null;
    if (u) return u;
    if (x && x.basis === '製剤量') { const s = splitStrength(strength); return s ? s.pu : null; }
    return 'mg';
  }
  /** 計算に使う単位：mg に直せるものは mg（今までどおり）。μg は μg のまま。直せないもの（滴・包・mEq・濃度のない g など）はそのまま。 */
  function baseUnit(u, strength) {
    if (u === 'μg') return 'μg';
    return convert(1, u, 'mg', strength) != null ? 'mg' : u;
  }
  /** bands などの量を成分量 mg に直す（今までの呼び方のため残す）。 */
  function amountToMg(x, basis, unit, strength) {
    if (x == null) return null;
    if (basis === '製剤量') { const r = toMg(x, unit, strength); return r.error ? null : r.mg; }
    return unit == null || unit === 'mg' ? x : convert(x, unit, 'mg', strength);
  }

  /** 1つの entry について計算する。
   *  戻り値: {status, warnings[], errors[], perDay:{min,max}|null, perDose:{min,max}|null, band, notes[]}
   *  status: 'error' | 'not_applicable'（計算対象外）| 'out_of_scope'（年齢・体重の条件外）| 'table_only' | 'ok' */
  function calcEntry(entry, strength, weightKg, ageMonths, opt) {
    const ref = !!(opt && opt.reference); // 成人量（参考）：年齢・体重を使わない。決まった量だけ計算する
    const res = { status: 'ok', warnings: [], errors: [], notes: [], perDay: null, perDose: null, band: null, unit: 'mg' };
    if (!ref) {
      res.errors = validateInput(weightKg, ageMonths);
      if (res.errors.length) { res.status = 'error'; return res; }
    }
    if (!entry) { res.status = 'not_applicable'; return res; }

    // 投与しない条件は、計算より先に必ず出す（小児用量の記載がなく計算しない薬でも出す）
    for (const c of entry.contraindications_peds || []) res.warnings.push({ kind: 'contra', text: c });
    if (entry.dose_type === 'none' || !entry.dose) { res.status = 'not_applicable'; return res; }

    // 成人量（参考）は決まった量だけを出す。体重あたり・表の成人量を、子どもの体重・年齢に当てはめない（小児の量に直すことになるため）
    if (ref && entry.dose_type !== 'fixed') { res.status = 'ref_only'; return res; }
    // 年齢・体重の条件
    for (const c of ref ? [] : entry.age_weight_conditions || []) {
      const v = c.kind === 'age' ? ageMonths : c.kind === 'weight' ? weightKg : null;
      // 年齢・体重以外の条件（患者の状態など。抽出仕様の kind:"other"）は自動判定せず、必ず原文の対象を出す。
      // 体表面積の条件は身長を入れないため自動判定しない。対象を必ず出して薬剤師が判断する（2026-12-14 7組目で追加）
      if (c.kind === 'bsa') { res.warnings.push({ kind: 'other_condition', text: `対象：${c.label || c.text || ''}（体表面積の条件。身長を入れないため自動では判定しません。判断は薬剤師が行う）`, source: c.text || '' }); continue; }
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
      const u = amountUnit(d, strength); res.unit = baseUnit(u, strength);
      const lo = convert(d.min * weightKg, u, res.unit, strength), hi = convert(d.max * weightKg, u, res.unit, strength);
      if (lo == null || hi == null) { res.status = 'error'; res.errors.push('用量の単位を計算に使えません（濃度・単位を確認）。'); return res; }
      (entry.dose_type === 'mg_per_kg_day' ? fromDay : fromDose)(lo, hi);
    } else if (entry.dose_type === 'fixed') {
      const u = amountUnit(d, strength); res.unit = baseUnit(u, strength);
      const lo = convert(d.min, u, res.unit, strength), hi = convert(d.max, u, res.unit, strength);
      if (lo == null || hi == null) { res.status = 'error'; res.errors.push('用量の数値が登録されていません。'); return res; }
      (d.per === 'dose' ? fromDose : fromDay)(lo, hi);
    } else if (entry.dose_type === 'age_table' || entry.dose_type === 'weight_table') {
      const key = entry.dose_type === 'age_table' ? 'age' : 'weight', v = key === 'age' ? ageMonths : weightKg;
      const bands = d.bands || [];
      if (bands.some((b) => !hasBounds(b[key]))) { res.status = 'table_only'; res.notes.push('表の区切りに数値の境界がないため、自動では選べません。表を見て判断してください。'); return res; }
      const hit = bands.filter((b) => inRange(v, b[key]) === true);
      if (hit.length !== 1) { res.status = 'out_of_scope'; res.warnings.push({ kind: 'condition', text: hit.length ? '表の区切りが重なっています。添付文書で確認してください。' : `添付文書の表の範囲（${key === 'age' ? '年齢' : '体重'}）に当たりません。` }); return res; }
      const b = hit[0]; res.band = b;
      const u = amountUnit(b, strength); res.unit = baseUnit(u, strength);
      const lo = convert(b.min, u, res.unit, strength), hi = convert(b.max, u, res.unit, strength);
      if (lo == null || hi == null) { res.status = 'error'; res.errors.push('表の数値を計算に使えません（濃度・単位を確認）。'); return res; }
      (b.per === 'dose' ? fromDose : fromDay)(lo, hi);
    } else if (entry.dose_type === 'mg_per_m2_day' || entry.dose_type === 'mg_per_m2_dose') {
      // 体表面積あたりの量は、身長を入れないため計算しない。添付文書の量を出す
      res.status = 'table_only'; res.notes.push('体表面積（m²）あたりの量です。身長を入れないため計算しません。体表面積を出して判断してください。'); return res;
    } else if (entry.dose_type === 'bsa_table') {
      // 体表面積で決まる表は、身長を入れないため自動で選ばない。表（添付文書の記載）を出す
      res.status = 'table_only'; res.notes.push('体表面積で決まる量です。自動では選べません。表を見て判断してください。'); return res;
    } else { res.status = 'error'; res.errors.push('未対応の用量の型です。'); return res; }

    // 上限量（添付文書に書かれたものだけ）
    const m = entry.max_dose || {};
    // 上限の数値は、mg に直せる量なら mg、そうでなければ用量と同じ単位で書いてある（抽出仕様）
    const cu = res.unit === 'mg' ? 'mg' : res.unit, U = res.unit;
    const caps = [];
    const put = (per, v, label) => { const x = convert(v, cu, U, strength); if (x != null) caps.push([per, x, label]); };
    if (m.per_dose_mg != null) put('dose', m.per_dose_mg, `1回 ${m.per_dose_mg}${cu}`);
    if (m.per_dose_mg_per_kg != null && !ref) put('dose', m.per_dose_mg_per_kg * weightKg, `1回 ${m.per_dose_mg_per_kg}${cu}/kg`);
    if (m.per_day_mg != null) put('day', m.per_day_mg, `1日 ${m.per_day_mg}${cu}`);
    if (m.per_day_mg_per_kg != null && !ref) put('day', m.per_day_mg_per_kg * weightKg, `1日 ${m.per_day_mg_per_kg}${cu}/kg`);
    res.caps = caps.map(([per, mg, label]) => ({ per, mg, label }));
    for (const c of res.caps) {
      const r = c.per === 'dose' ? res.perDose : res.perDay;
      if (r && lt(c.mg, r.max)) res.warnings.push({ kind: 'cap', text: `${ref ? '' : '体重から計算した'}${c.per === 'dose' ? '1回' : '1日'}量の上限側（${fmt(r.max)}${U}）が、添付文書の上限（${c.label}＝${fmt(c.mg)}${U}）を超えます。` });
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
    const U = res.unit || 'mg';
    let amt;
    if (U === 'mg') { const conv = toMg(rx.value, rx.unit, strength); if (conv.error) return { status: 'error', text: conv.error }; amt = conv.mg; }
    else { amt = convert(rx.value, rx.unit, U, strength); if (amt == null) return { status: 'error', text: `この薬は ${U}${isComp(U) ? '' : '（製剤量）'} で入れてください（${rx.unit} は使えません）。` }; }
    const r = rx.per === 'day' ? res.perDay : res.perDose;
    if (!r) return Object.assign(judgeMg(res, amt, rx.per), { text: `添付文書の記載からは${rx.per === 'day' ? '1日' : '1回'}量の範囲が出せません（分割回数の記載がないなど）。もう一方で入れてください。` });
    return judgeMg(res, amt, rx.per);
  }
  /** 成分量 mg を、1日量（per='day'）か1回量（per='dose'）の範囲と上限に当てる。
   *  範囲が出せないとき（分割回数の記載がないなど）も、添付文書の上限（1日○mg など）は capOver で見る。 */
  function judgeMg(res, mg, per) {
    const r = per === 'day' ? res.perDay : res.perDose;
    const capOver = (res.caps || []).filter((c) => c.per === per && lt(c.mg, mg));
    if (!r) return { status: 'unable', text: `添付文書の記載からは${per === 'day' ? '1日' : '1回'}量の範囲が出せません（分割回数の記載がないなど）。`, mg, capOver };
    // 「上限超え」は添付文書の上限（capOver）だけに使う。用量範囲とのずれは割合で出す（許容幅は足さない）。
    let status = 'in';
    if (lt(mg, r.min)) status = 'below';
    else if (lt(r.max, mg)) status = 'above';
    const single = !lt(r.min, r.max) && !lt(r.max, r.min);
    let text, pct = null;
    if (single) {
      pct = r.min > 0 ? (mg / r.min) * 100 : null;
      text = status === 'in' ? '添付文書の通常量どおり' : `添付文書の通常量の ${fmtPct(pct)}`;
    } else if (status === 'in') text = '用量範囲内';
    else if (status === 'below') { pct = r.min > 0 ? (mg / r.min) * 100 : null; text = `用量範囲より少ない（範囲の最小量の ${fmtPct(pct)}）`; }
    else { pct = r.max > 0 ? (mg / r.max) * 100 : null; text = `用量範囲より多い（範囲の最大量の ${fmtPct(pct)}）`; }
    return { status, text, mg, range: r, capOver, pct, single };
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

  /* ---------- 生年月日から年齢（2026-12-14 ユーザーの指示） ---------- */
  // 和暦の元号。start は改元の日。終わりは次の元号の前日。
  const ERAS = [
    { keys: ['R', '令和', '令'], start: [2019, 5, 1] },
    { keys: ['H', '平成', '平'], start: [1989, 1, 8] },
    { keys: ['S', '昭和', '昭'], start: [1926, 12, 25] },
    { keys: ['T', '大正', '大'], start: [1912, 7, 30] },
    { keys: ['M', '明治', '明'], start: [1868, 1, 25] },
  ];
  const ymdNum = (y, m, d) => y * 10000 + m * 100 + d;
  const realDate = (y, m, d) => { const t = new Date(Date.UTC(y, m - 1, d)); return t.getUTCFullYear() === y && t.getUTCMonth() === m - 1 && t.getUTCDate() === d; };
  /** 日付の文字列を読む。西暦（2020/4/15、2020-04-15、2020年4月15日、20200415）と和暦（R2.4.15、令和2年4月15日、H元.1.8）。
   *  戻り値 {y, m, d} か {error}。全角は NFKC で直す。 */
  function parseDate(str) {
    const s = String(str ?? '').normalize('NFKC').trim().replace(/\s+/g, '');
    if (!s) return { error: '' };
    let y, m, d, era = null;
    let x = s.match(/^(\d{4})[/.\-年](\d{1,2})[/.\-月](\d{1,2})日?$/) || s.match(/^(\d{4})(\d{2})(\d{2})$/);
    if (x) { y = +x[1]; m = +x[2]; d = +x[3]; }
    else {
      x = s.match(/^([A-Za-z]|令和|平成|昭和|大正|明治|令|平|昭|大|明)(\d{1,2}|元)[/.\-年](\d{1,2})[/.\-月](\d{1,2})日?$/);
      if (!x) return { error: '日付の形が読めません（例：2020/4/15、R2.4.15、令和2年4月15日）。' };
      era = ERAS.find((e) => e.keys.includes(x[1].toUpperCase()) || e.keys.includes(x[1]));
      if (!era) return { error: `元号「${x[1]}」が読めません（R・H・S など）。` };
      const n = x[2] === '元' ? 1 : +x[2];
      if (n < 1) return { error: '元号の年は1以上で入れてください。' };
      y = era.start[0] + n - 1; m = +x[3]; d = +x[4];
    }
    if (!(m >= 1 && m <= 12) || !(d >= 1 && d <= 31) || !realDate(y, m, d)) return { error: `${y}年${m}月${d}日という日はありません。` };
    if (era) {
      const i = ERAS.indexOf(era), st = era.start, next = i > 0 ? ERAS[i - 1].start : null;
      const v = ymdNum(y, m, d);
      if (v < ymdNum(...st) || (next && v >= ymdNum(...next))) return { error: `${era.keys[1]}${x[2]}年${m}月${d}日という日はありません（元号の期間の外です）。` };
    }
    return { y, m, d };
  }
  /** 生年月日と基準日（調剤日など）から、満の年齢を月数で出す（誕生日の当日に1つ増える。
   *  生まれた日がその月にない（1/31 生まれの 2 月など）ときは、翌月の 1 日に増える）。
   *  戻り値 {months, years, rest, nextBirthdayDays} か {error}。 */
  function ageFromBirth(b, base) {
    if (ymdNum(b.y, b.m, b.d) > ymdNum(base.y, base.m, base.d)) return { error: '生年月日が基準日より後になっています。' };
    let months = (base.y - b.y) * 12 + (base.m - b.m);
    if (base.d < b.d) months -= 1;
    const years = Math.floor(months / 12);
    // 次の誕生日までの日数（2/29 生まれで平年なら 3/1）
    let ny = b.y + years + 1, nm = b.m, nd = b.d;
    if (!realDate(ny, nm, nd)) { nm += 1; nd = 1; if (nm > 12) { nm = 1; ny += 1; } }
    const days = Math.round((Date.UTC(ny, nm - 1, nd) - Date.UTC(base.y, base.m - 1, base.d)) / 86400000);
    return { months, years, rest: months % 12, nextBirthdayDays: days, nextAge: years + 1 };
  }

  /** 割合の表示。100% のすぐ近く（99.5〜100.5%）は小数第1位まで出し、ずれを 100% に見せない */
  function fmtPct(x) {
    if (x == null || !Number.isFinite(x)) return '—%';
    return (x >= 99.5 && x < 100.5 ? x.toFixed(1) : String(Math.round(x))) + '%';
  }
  /** 表示用：小数第2位まで（丸めは表示だけ。判定には使わない） */
  function fmt(x, digits) {
    if (x == null || !Number.isFinite(x)) return '—';
    return x.toFixed(digits == null ? 2 : digits);
  }

  return { LIMITS, inRange, validateInput, toMg, toProduct, convert, pair, isComp, splitStrength, amountUnit, calcEntry, judge, judgeMg, judgeRx, fmt, fmtPct, parseDate, ageFromBirth };
});
