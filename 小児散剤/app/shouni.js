/* 小児散剤 用量計算（「鑑査用 資料まとめ」の最後のタブ）
 * - 計算は shouni_calc.js（= 小児散剤/app/calc.js のコピー）だけで行う。この画面は表示だけ。
 * - データは shouni_data.json（ユーザーが承認した薬だけ。小児散剤/scripts/build_approved.py で作る）。
 * - 入力した体重・年齢・処方量は、保存も送信もしない（localStorage・URL・Cookie にも入れない）。画面を閉じれば消える。
 */
(function () {
  'use strict';
  const C = window.PedsCalc;
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const kata = (s) => String(s ?? '').replace(/[ぁ-ゖ]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 96));
  const nz = (s) => kata(String(s ?? '').normalize('NFKC').toLowerCase()).replace(/[\s・\-ー－「」()（）［］\[\]〔〕]/g, '');

  // 画面の状態（メモリの中だけ。保存しない）
  const S = { data: null, loading: false, failed: false, find: '', yj: null, w: '', y: '', m: '', d: '', rxv: '', rxu: '', rxp: '', rxt: '', ind: '' };
  let root = null;

  function load() {
    if (S.data || S.loading) return;
    S.loading = true;
    fetch('shouni_data.json', { cache: 'no-store' })
      .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then((d) => { S.data = d; S.data.products.forEach((p) => { p.key = nz(p.product_name) + '|' + nz(p.ingredient); }); })
      .catch(() => { S.failed = true; })
      .finally(() => { S.loading = false; if (root && root.isConnected) draw(); });
  }

  const prodUnit = (st) => { const s = C.splitStrength(st); return s ? s.pu : null; };
  const strengthText = (st) => { if (!st || st.value == null) return '濃度の登録なし'; const s = C.splitStrength(st); return s ? `1${s.pu}中 ${numx(s.v)}${s.cu}` : `${st.value} ${st.unit}`; };
  const num = (x) => { if (x == null || !Number.isFinite(x)) return '—'; const t = x.toFixed(2).replace(/\.?0+$/, ''); return t; };
  const rng = (r, f) => (r ? (Math.abs(r.min - r.max) < 1e-9 ? f(r.min) : `${f(r.min)}〜${f(r.max)}`) : null);
  /** 量の範囲 r（単位 U）を、製剤量の文字（pr）と成分量の文字（cp）にする。出せないほうは null。
   *  滴・包・濃度のない g などは製剤量だけ、濃度の登録がない薬の mg は成分量だけになる。 */
  // 製剤量の数字：g・mL は小数第2位まで「0.60」とそろえる（はかる量）。滴・包などは「7」のまま
  const pfmt = (u) => (u === 'g' || u === 'mL' ? (x) => C.fmt(x, 2) : num);
  function both(r, U, st) {
    if (!r) return { pr: null, cp: null };
    const a = C.pair(r.min, U, st), b = C.pair(r.max, U, st);
    return {
      pr: a.prod && b.prod ? `${rng({ min: a.prod.value, max: b.prod.value }, pfmt(a.prod.unit))} ${a.prod.unit}` : null,
      cp: a.comp && b.comp ? `${rng({ min: a.comp.value, max: b.comp.value }, num)} ${a.comp.unit}` : null,
    };
  }
  const oneAmt = (x, U, st) => both({ min: x, max: x }, U, st);
  /** 判定の行などに出す量：「成分 120mg（製剤 0.6g）」。片方しか出せないときはそれだけ */
  const amtText = (x, U, st) => { const a = oneAmt(x, U, st); return a.cp && a.pr ? `成分 ${a.cp}（製剤 ${a.pr}）` : a.cp ? `成分 ${a.cp}` : a.pr ? `製剤 ${a.pr}` : '—'; };
  // 用量の単位（/kg を除く）。書いていなければ mg（抽出仕様）
  const unitOf = (x) => (x && x.unit ? String(x.unit).replace(/\/(kg|m2)$/, '') : 'mg');
  const ymd = (s) => (s ? String(s).replace(/^(\d{4})-(\d{2})(?:-(\d{2}))?$/, (_, y, m, d) => `${y}年${+m}月${d ? +d + '日' : ''}`) : '—');

  function inputs() {
    const w = S.w === '' ? NaN : Number(S.w);
    const y = S.y === '' ? 0 : Number(S.y), m = S.m === '' ? 0 : Number(S.m);
    const filled = S.w !== '' && (S.y !== '' || S.m !== '');
    const age = Number.isInteger(y) && Number.isInteger(m) && m >= 0 && m < 12 ? y * 12 + m : NaN;
    const err = [];
    if (S.m !== '' && !(Number.isInteger(m) && m >= 0 && m < 12)) err.push('「か月」は0〜11の整数で入れてください。');
    if (S.y !== '' && !Number.isInteger(y)) err.push('「歳」は整数で入れてください。');
    return { w, age, filled, err };
  }
  const intOrBlank = (s) => (s === '' ? null : Number(s));
  // 年齢の表示（入れた値をそのまま歳・か月と月齢で見せる。体重から年齢を推定することはしない）
  function ageChip() {
    const inp = inputs();
    if (S.y === '' && S.m === '') return '<span class="shchip mute">年齢を入れてください</span>';
    if (!Number.isFinite(inp.age)) return '<span class="shchip bad">年齢の入れ方を確かめてください</span>';
    const y = Math.floor(inp.age / 12), m = inp.age % 12;
    return `<span class="shchip">${y}歳${m}か月（${inp.age}か月）</span>`;
  }

  /* ---------- 1つの entry の表示 ---------- */
  // 表の区分の名前。label があればそれ（原文の語）。なければ境界の数値から「12kg以上18kg未満」「1歳以上3歳未満」のように書く（年齢は月数で持っている）
  const ageText = (mo) => (mo % 12 === 0 ? `${mo / 12}歳` : mo < 12 ? `${mo}か月` : `${Math.floor(mo / 12)}歳${mo % 12}か月`);
  function bandLabel(r, kind) {
    if (!r) return '';
    if (r.label) return r.label;
    const f = kind === 'age' ? ageText : kind === 'weight' ? (x) => `${num(x)}kg` : (x) => `${num(x)}m²`;
    if (r.min != null && r.max != null && Math.abs(r.min - r.max) < 1e-9) return f(r.min);
    const lo = r.min != null ? `${f(r.min)}${r.min_inclusive === false ? 'より上' : '以上'}` : '';
    const hi = r.max != null ? `${f(r.max)}${r.max_inclusive ? '以下' : '未満'}` : '';
    return lo + hi || '—';
  }
  function condText(c) {
    const kind = { age: '年齢', weight: '体重', bsa: '体表面積', other: 'その他の条件' }[c.kind] || c.kind;
    return `${kind}：${c.label || c.text || ''}`;
  }
  function doseOriginal(e) {
    const d = e.dose || {};
    const per = (p) => (p === 'day' ? '1日' : p === 'dose' ? '1回' : '');
    if (d.bands) return '<table class="sht"><thead><tr><th>区分</th><th>量</th></tr></thead><tbody>' + d.bands.map((b) => {
      const k = b.age ? 'age' : b.weight ? 'weight' : 'bsa', r = b[k] || {};
      return `<tr><td>${esc(bandLabel(r, k))}</td><td>${per(b.per)} ${numx(b.min)}${b.max !== b.min ? '〜' + numx(b.max) : ''} ${esc(unitOf(b))}（${esc(b.basis || '')}）</td></tr>`;
    }).join('') + '</tbody></table>';
    if (e.dose_type === 'mg_per_kg_day' || e.dose_type === 'mg_per_kg_dose') return `<p class="sho">${per(d.per) || (e.dose_type === 'mg_per_kg_day' ? '1日' : '1回')} ${numx(d.min)}${d.max !== d.min ? '〜' + numx(d.max) : ''} ${esc(unitOf(d))}/kg（${esc(d.basis || '')}）</p>`;
    if (e.dose_type === 'mg_per_m2_day' || e.dose_type === 'mg_per_m2_dose') return `<p class="sho">${per(d.per) || (e.dose_type === 'mg_per_m2_day' ? '1日' : '1回')} ${numx(d.min)}${d.max !== d.min ? '〜' + numx(d.max) : ''} ${esc(unitOf(d))}/m²（${esc(d.basis || '')}）</p>`;
    if (e.dose_type === 'fixed') return `<p class="sho">${per(d.per)} ${numx(d.min)}${d.max !== d.min ? '〜' + numx(d.max) : ''} ${esc(unitOf(d))}（${esc(d.basis || '')}）</p>`;
    return '';
  }
  // 添付文書の数値はそのまま出す（0.025 を 0.03 に丸めない）。計算結果は num（小数第2位まで）。
  const numx = (x) => (x == null || !Number.isFinite(x) ? '—' : String(+x.toPrecision(6)));
  const perJa = (p) => (p === 'day' ? '1日' : p === 'dose' ? '1回' : '');
  const divText = (dv) => (dv && dv.min && dv.max ? (dv.min === dv.max ? `${dv.min}` : `${dv.min}〜${dv.max}`) : '');
  /** 添付文書の用量そのもの（入力に当てはまる区分だけ） */
  function doseRule(e, res) {
    const d = e.dose || {};
    if (e.dose_type === 'mg_per_kg_day' || e.dose_type === 'mg_per_kg_dose') return `${e.dose_type === 'mg_per_kg_day' ? '1日' : '1回'} ${rng(d, numx)} ${unitOf(d)}/kg${d.basis === '製剤量' ? '（製剤量）' : ''}`;
    if (e.dose_type === 'mg_per_m2_day' || e.dose_type === 'mg_per_m2_dose') return `${e.dose_type === 'mg_per_m2_day' ? '1日' : '1回'} ${rng(d, numx)} ${unitOf(d)}/m²${d.basis === '製剤量' ? '（製剤量）' : ''}`;
    if (e.dose_type === 'fixed') return `${perJa(d.per)} ${rng(d, numx)} ${unitOf(d)}${d.basis === '製剤量' ? '（製剤量）' : ''}`;
    if (res.band) { const b = res.band, k = b.age ? 'age' : b.weight ? 'weight' : 'bsa'; return `${bandLabel(b[k], k)}：${perJa(b.per)} ${rng(b, numx)} ${unitOf(b)}${b.basis === '製剤量' ? '（製剤量）' : ''}`; }
    return '';
  }
  /** 監査用の計算式（表示している数値と同じ計算をたどる）。
   *  添付文書の単位（u）で書き、濃度があれば製剤量と成分量のあいだを1回だけ換算して見せる。 */
  function formula(e, res, st, w) {
    const d = e.dose || {}, dv = e.divisions || {}, U = res.unit || 'mg';
    const src = res.band || d, u = unitOf(src);
    const inU = (r) => { if (!r) return null; const a = C.convert(r.min, U, u, st), b = C.convert(r.max, U, u, st); return a == null || b == null ? null : { min: a, max: b }; };
    const fu = (r, unit) => `${rng(r, C.isComp(unit) ? num : pfmt(unit))}${unit}`;
    let per = null, head = '';
    const kg = e.dose_type === 'mg_per_kg_day' || e.dose_type === 'mg_per_kg_dose';
    if (kg) per = e.dose_type === 'mg_per_kg_day' ? 'day' : 'dose';
    else if (e.dose_type === 'fixed') per = d.per;
    else if (res.band) per = res.band.per;
    const r1 = per === 'day' ? res.perDay : per === 'dose' ? res.perDose : null;
    const a1 = inU(r1);
    if (!a1) return '';
    const pj = (pp) => (pp === 'day' ? '日' : '回');
    if (kg) head = `${num(w)}kg × ${rng(d, numx)}${u}/kg = ${fu(a1, u)}/${pj(per)}`;
    else if (e.dose_type === 'fixed') head = `${perJa(per)} ${fu(a1, u)}`;
    else head = `表の区分の${perJa(per)} ${fu(a1, u)}`;
    // 濃度での換算（成分量 → 製剤量、または製剤量 → 成分量）
    const s = C.splitStrength(st);
    let show = (r) => { const x = inU(r); return x ? fu(x, u) : null; };
    let f = head;
    if (s && s.v) {
      const toP = (r) => { const a = C.convert(r.min, U, s.pu, st), b = C.convert(r.max, U, s.pu, st); return a == null || b == null ? null : { min: a, max: b }; };
      const toC = (r) => { const a = C.convert(r.min, U, s.cu, st), b = C.convert(r.max, U, s.cu, st); return a == null || b == null ? null : { min: a, max: b }; };
      if (C.isComp(u) && toP(r1)) {
        f += `${u !== s.cu ? ` = ${fu(toC(r1), s.cu)}` : ''} ÷ ${numx(s.v)}${s.cu}/${s.pu} = ${fu(toP(r1), s.pu)}/${pj(per)}`;
        show = (r) => { const x = toP(r); return x ? fu(x, s.pu) : null; };
      } else if (u === s.pu && toC(r1)) {
        f += ` × ${numx(s.v)}${s.cu}/${s.pu} = ${fu(toC(r1), s.cu)}/${pj(per)}`;
      }
    }
    const r2 = per === 'day' ? res.perDose : res.perDay;
    const dt = divText(dv);
    if (r2 && dt && show(r2)) f += ` → ${per === 'day' ? '÷' : '×'} ${dt}回 = ${show(r2)}/${per === 'day' ? '回' : '日'}`;
    return f;
  }
  /** 現場向けの結果（製剤量のカード・要点のタイル・計算式） */
  function practical(e, res, st, inp, opt) {
    const ref = !!(opt && opt.reference); // 成人量（参考）：全量（日数分）は出さない
    const dv = e.divisions || {}, U = res.unit || 'mg';
    const card = (lab, r, sub) => {
      if (!r) return `<div class="shcd none"><span class="shcl">${lab}</span><b class="shcv">—</b><span class="shcs">添付文書の記載からは出せません${lab === '1回量' ? '（分割回数の記載がないなど）' : ''}</span></div>`;
      const x = both(r, U, st);
      const small = x.pr && x.cp ? `成分 ${x.cp}` : x.pr ? '添付文書の単位のまま（成分量には直していません）' : '製剤の濃度の登録なし（成分量）';
      return `<div class="shcd${sub ? ' sub' : ''}"><span class="shcl">${lab}${x.pr ? '（製剤）' : ''}</span><b class="shcv">${x.pr || x.cp || '—'}</b><span class="shcs">${small}</span></div>`;
    };
    const days = intOrBlank(S.d);
    const dOk = days != null && Number.isInteger(days) && days >= 1 && days <= 365;
    // 包数＝日数×1日の回数。回数は処方の「1日○回」、なければ添付文書の回数が1つに決まるときだけ。
    const rt = intOrBlank(S.rxt);
    const times = rt != null && Number.isInteger(rt) && rt >= 1 && rt <= 12 ? rt : dv.min && dv.min === dv.max ? dv.min : null;
    // 「○包」は散剤（g）のときだけ。液剤・滴・包の量は「○回分」
    const packs = / g$/.test(both(res.perDay, U, st).pr || '') ? '包' : '回分';
    const tot = !ref && dOk && res.perDay ? card(`全量 ${days}日分${times ? `・${days * times}${packs}` : ''}`, { min: res.perDay.min * days, max: res.perDay.max * days }, true) : '';
    let h = `<div class="shcds">${card('1回量', res.perDose)}${card('1日量', res.perDay)}${tot}</div>`;
    const tile = (lab, val, sub, wide) => `<div class="shti${wide ? ' wide' : ''}"><span class="shtl">${lab}</span><b>${esc(val)}</b>${sub ? `<span class="shts">${esc(sub)}</span>` : ''}</div>`;
    const tiles = [];
    const rule = doseRule(e, res);
    if (rule) tiles.push(tile('用量（添付文書）', rule));
    const cd = both(res.perDose, U, st).cp, cy = both(res.perDay, U, st).cp;
    if (res.perDose && cd) tiles.push(tile('1回の成分量', `${cd}/回`));
    else if (res.perDay && cy) tiles.push(tile('1日の成分量', `${cy}/日`));
    if ((res.caps || []).length) tiles.push(tile('上限（添付文書）', res.caps.map((c) => (/\/kg/.test(c.label) ? `${c.label}（＝${num(c.mg)}${U}）` : c.label)).join('、')));
    const dt = divText(dv);
    if (dt || dv.text) tiles.push(tile('投与', dt ? `1日${dt}回` : dv.min ? `1日${dv.min}回以上` : '回数の記載なし', dv.text ? `原文：${dv.text}` : ''));
    const f = formula(e, res, st, inp.w);
    if (f) tiles.push(tile('計算式（監査用）', f, '', true));
    h += `<div class="shtis">${tiles.join('')}</div>`;
    return h;
  }
  const WARN_CLASS = { contra: 'x', condition: 'w', cap: 'x', adult: 'w', age_label_only: 'i', other_condition: 'i' };

  /** 1つの entry を部品に分ける：warns（注意の行。同じ効能の欄どうしでまとめられるように別にする）、body、notes、res */
  function entryParts(p, e, inp) {
    const st = p.strength;
    let body = '', cls = '', warns = [], notes = [];
    const none = e.dose_type === 'none' || !e.dose;
    let res = null;
    if (inp.filled && !inp.err.length) res = C.calcEntry(e, st, inp.w, inp.age);
    // 投与しない条件は、計算結果より先に必ず出す（入力前・計算対象外の薬でも）
    const contra = (e.contraindications_peds || []).map((c) => `<div class="shw x">投与しない条件：${esc(c)}</div>`);
    if (none) {
      warns = contra; body = '<p class="shna">計算対象外（添付文書に小児用量の記載なし）</p>'; cls = ' na';
    } else if (!res) {
      warns = contra.concat((e.age_weight_conditions || []).map((c) => `<div class="shw i">対象 ${esc(condText(c))}</div>`));
      body = '<p class="shwait">体重と年齢を入れると計算します。</p>' + doseOriginal(e);
    } else if (res.status === 'error') {
      warns = contra; body = res.errors.map((t) => `<div class="shw x">${esc(t)}</div>`).join('');
    } else {
      warns = res.warnings.map((w) => `<div class="shw ${WARN_CLASS[w.kind] || 'w'}">${esc(w.text)}</div>`);
      if (res.status === 'out_of_scope') {
        cls = ' out'; body = '<p class="shout">この体重・年齢は、この用量の対象に当たりません（計算していません）。</p>' + doseOriginal(e);
      } else if (res.status === 'table_only') {
        notes = res.notes; body = doseOriginal(e);
      } else {
        notes = res.notes;
        body = practical(e, res, st, inp) + (inp.noJudge ? '' : rxJudge(res, st, e));
      }
    }
    return { e, res, warns, body, notes, cls };
  }
  // 「添付文書の記載：…」の行には左に情報のマーク（丸に i）を付ける（ユーザーの指示）
  const notesHtml = (ns) => ns.map((t) => (t.startsWith('添付文書の記載') ? `<p class="shn shinfo">${ic('i')}<span>${esc(t)}</span></p>` : `<p class="shn">${esc(t)}</p>`)).join('');
  const uniq = (xs) => [...new Set(xs)];
  function srcHtml(p, es) {
    const quotes = uniq(es.flatMap((e) => e.source_quotes || [])).map((q) => `<p>${esc(q)}</p>`).join('');
    const pn = uniq(es.map((e) => e.peds_notes).filter(Boolean)).map((t) => `<p class="shmut">小児等の注意（要約）：${esc(t)}</p>`).join('');
    const ad = uniq(es.map((e) => e.adjust).filter(Boolean)).map((t) => `<p class="shmut">記載：「${esc(t)}」（増減後の範囲は計算していません）</p>`).join('');
    const days = uniq(es.map((e) => ymd(e.approved_date)));
    return `<details class="shsrc"><summary>根拠（添付文書の該当箇所）・承認</summary>${quotes}${pn}${ad}<p class="shmut">添付文書の改訂：${ymd(p.revision)}　承認日：${days.join('、')}</p></details>`;
  }
  function entryHtml(p, e, inp) {
    const x = entryParts(p, e, inp);
    const stage = e.dose_stage ? `<span class="shst">${esc(e.dose_stage)}</span>` : '';
    const iname = (e.indication && e.indication.name) || '';
    return `<article class="she${x.cls}"><h4>${esc(iname)}${stage}${iname === typeName(e) ? '' : `<small>${esc(typeName(e))}</small>`}</h4>${x.warns.join('')}${x.body}${notesHtml(x.notes)}${srcHtml(p, [e])}</article>`;
  }
  // 表の上の原文（「体重別の標準投与量は、通常、…」）。添付文書が表を何と呼んでいるかを、推測せずに原文で見せる
  const tableCaption = (e) => { const q = (e.source_quotes || []).find((t) => t.includes('（表）')); return q ? q.slice(0, q.indexOf('（表）')).trim() : ''; };
  const isTable = (e) => e.dose_type === 'age_table' || e.dose_type === 'weight_table' || e.dose_type === 'bsa_table';
  /** 同じ効能に用量が2つ以上あるときは、1つの欄にまとめる（ユーザーの指示：どっちがどっちか分からなくなる）。
   *  - 共通の注意（対象・成人量など）は1回だけ出す。
   *  - それぞれの量には、何の量かを見出しで言葉にする（段階・対象のちがい・計算のしかた）。
   *  - 体重の式と、同じ段階の「添付文書の表」が両方当てはまるときは、式を大きなカードで出し、表は1行の照らし合わせにする。 */
  function groupHtml(p, es, inp) {
    if (es.length === 1) return entryHtml(p, es[0], inp);
    const parts = es.map((e) => entryParts(p, e, inp));
    const shared = parts[0].warns.filter((w) => parts.every((x) => x.warns.includes(w)));
    // 見出し：欄どうしで違う条件だけを出す（全部に共通の「小児」などは出さない）
    const condOf = (e) => (e.age_weight_conditions || []).map((c) => c.label || c.text || '').filter(Boolean);
    const allConds = parts.map((x) => condOf(x.e));
    const label = (x, i) => {
      const diff = allConds[i].filter((c) => !allConds.every((cs) => cs.includes(c)) && c.length <= 24);
      const how = isTable(x.e) ? `添付文書の${typeName(x.e)}` : `${typeName(x.e)}（${doseRule(x.e, x.res || {}) || '—'}）`;
      return [x.e.dose_stage, diff.length ? `対象：${diff.join('・')}` : '', how].filter(Boolean).join('　');
    };
    const ok = (x) => x.res && x.res.status === 'ok';
    const compact = new Set(parts.filter((x) => isTable(x.e) && ok(x) && parts.some((y) => y !== x && !isTable(y.e) && ok(y) && (y.e.dose_stage || '') === (x.e.dose_stage || ''))));
    const st = p.strength;
    const prodTxt = (r, U) => { if (!r) return '—'; const x = both(r, U, st); return x.pr || x.cp || '—'; };
    const compTxt = (r, U) => (r ? both(r, U, st).cp : null);
    const alt = (x) => {
      const r = x.res, cap = tableCaption(x.e);
      const rx = inp.noJudge || S.rxv === '' ? '' : (() => { const j = C.judgeRx(r, { value: Number(S.rxv), unit: S.rxu || null, per: S.rxp || null, times: intOrBlank(S.rxt), days: intOrBlank(S.d) }, st, x.e).main; return j && ['in', 'below', 'above'].includes(j.status) ? `<span class="shts">処方の${S.rxp === 'day' ? '1日量' : '1回量'}は、この表の量と比べて：${esc(j.status === 'in' && !j.single ? '表の量の範囲内' : j.text.replace('添付文書の通常量', '表の量'))}</span>` : ''; })();
      return `<div class="shalt"><span class="shtl">照らし合わせ：${esc([x.e.dose_stage, `添付文書の${typeName(x.e)}`].filter(Boolean).join('　'))}${r.band ? `（${esc(bandLabel(r.band[r.band.age ? 'age' : r.band.weight ? 'weight' : 'bsa'], r.band.age ? 'age' : r.band.weight ? 'weight' : 'bsa'))}）` : ''}</span>` +
        `<b>1回 ${prodTxt(r.perDose, r.unit)}　1日 ${prodTxt(r.perDay, r.unit)}</b><span class="shts">${both(r.perDose || r.perDay, r.unit, st).pr && (compTxt(r.perDose, r.unit) || compTxt(r.perDay, r.unit)) ? `成分 1回 ${compTxt(r.perDose, r.unit) || '—'}・1日 ${compTxt(r.perDay, r.unit) || '—'}` : ''}${cap ? `　原文：${esc(cap)}` : ''}</span>${rx}</div>`;
    };
    let h = shared.join('');
    const placed = new Set();
    for (const x of parts) {
      if (compact.has(x)) continue; // 表は、同じ段階の式の下に照らし合わせとして1回だけ出す
      h += `<section class="shsub${x.cls}"><h5>${esc(label(x, parts.indexOf(x)))}</h5>${x.warns.filter((w) => !shared.includes(w)).join('')}${x.body}</section>`;
      // この式と同じ段階の表を、すぐ下に照らし合わせとして出す
      if (!isTable(x.e)) for (const y of parts) if (compact.has(y) && !placed.has(y) && (y.e.dose_stage || '') === (x.e.dose_stage || '')) { h += `${y.warns.filter((w) => !shared.includes(w)).join('')}${alt(y)}`; placed.add(y); }
    }
    h += notesHtml(uniq(parts.flatMap((x) => x.notes)));
    const iname = (es[0].indication && es[0].indication.name) || '';
    return `<article class="she grp"><h4>${esc(iname)}<small>用量の記載 ${es.length}通り</small></h4>${h}${srcHtml(p, es)}</article>`;
  }
  const typeName = (e) => ({ mg_per_kg_day: '体重あたり1日量', mg_per_kg_dose: '体重あたり1回量', age_table: '年齢別の表', weight_table: '体重別の表', bsa_table: '体表面積別の表', mg_per_m2_day: '体表面積あたり1日量', mg_per_m2_dose: '体表面積あたり1回量', fixed: '決まった量', none: '小児用量の記載なし' }[e.dose_type] || e.dose_type);

  function rxJudge(res, st, e) {
    if (S.rxv === '') return '';
    const v = Number(S.rxv);
    const x = C.judgeRx(res, { value: Number.isFinite(v) ? v : S.rxv, unit: S.rxu || null, per: S.rxp || null, times: intOrBlank(S.rxt), days: intOrBlank(S.d) }, st, e);
    const j = x.main, U = res.unit || 'mg'; // 判定の量（r.mg）は res.unit の単位
    let h = x.errors.filter((t) => !t.startsWith('日数')).map((t) => `<div class="shw x">${esc(t)}</div>`).join(''); // 日数の誤りは上にまとめて出す
    if (!j) return h;
    const perName = (p) => (p === 'day' ? '1日量' : '1回量');
    const one = (r, label) => {
      const over = r.capOver && r.capOver.length;
      const cl = over ? 'ng' : r.status === 'in' ? 'ok' : 'dv';
      const cap = r.capOver && r.capOver.length ? `<div class="shw x">添付文書の上限（${r.capOver.map((c) => esc(c.label)).join('、')}）を超えます。</div>` : '';
      return `<div class="shj ${cl}">${label}：${esc(amtText(r.mg, U, st))}　<b>${esc(r.text)}</b></div>${cap}`;
    };
    // 範囲が出せないときも、添付文書の上限（1日○mg など）を超えていないかは見る
    const unable = (r, label) => {
      if (r.mg == null) return `<div class="shj nj">${esc(r.text)}</div>`;
      const over = r.capOver && r.capOver.length;
      return `<div class="shj ${over ? 'ng' : 'nj'}">${label}：${esc(amtText(r.mg, U, st))}　${esc(r.text)}</div>` +
        (over ? `<div class="shw x">添付文書の上限（${r.capOver.map((c) => esc(c.label)).join('、')}）を超えます。</div>` : '');
    };
    if (['in', 'below', 'above'].includes(j.status)) {
      h += one(j, `処方の${perName(S.rxp)}`);
      if (x.other) h += ['in', 'below', 'above'].includes(x.other.status) ? one(x.other, `${perName(x.other.per)}に直すと（1日${x.other.times}回）`) : unable(x.other, `${perName(x.other.per)}に直すと（1日${x.other.times}回）`);
    } else h += j.status === 'unable' ? unable(j, `処方の${perName(S.rxp)}`) : `<div class="shj nj">${esc(j.text)}</div>`;
    if (x.timesNote) h += `<div class="shw w">${esc(x.timesNote.text)}</div>`;
    if (x.total) { const a = oneAmt(x.total.mg, U, st); h += `<p class="shtot">処方の${x.total.days}日分の総量：${a.cp ? `成分 ${esc(a.cp)}` : ''}${a.cp && a.pr ? ' ＝ ' : ''}${a.pr ? `製剤 <b>${esc(a.pr)}</b>` : ''}</p>`; }
    return h;
  }

  /* ---------- 小児用量の記載がない薬：成人量（参考） ---------- */
  // 2026-12 ユーザーの指示「成人量も載せる」。小児の量には直さない（第10章）。処方量の判定もしない。
  const noPeds = (p) => p.entries.length > 0 && p.entries.every((e) => e.dose_type === 'none' || !e.dose);
  function adultHtml(p, inp) {
    const st = p.strength, ar = p.adult_reference;
    let h = '<div class="shnone"><b>小児用量の記載なし</b><span>添付文書に小児の用量は書かれていません。</span></div>';
    if (!Array.isArray(ar)) return h;
    h += '<section class="shadult"><h4 class="shadh">成人量<small>小児の量ではありません。</small></h4>';
    if (S.rxv !== '') h += '<div class="shw i">処方量の判定はしません（小児用量の記載がないため。成人量とも比べません）。</div>';
    if (!ar.length) h += '<p class="shna">成人量も、添付文書に数値の記載がありません（下の根拠を見てください）。</p>';
    for (const e of ar) {
      const res = C.calcEntry(e, st, null, null, { reference: true });
      const iname = (e.indication && e.indication.name) || '';
      const stage = e.dose_stage ? `<span class="shst">${esc(e.dose_stage)}</span>` : '';
      // 「成人」以外の対象（「対象の記載なし（成人量として扱う）」など）は、そのまま見せる
      const tg = (e.age_weight_conditions || []).map((c) => c.label || c.text || '').filter((t) => t && t !== '成人').map((t) => `<div class="shw i">対象：${esc(t)}</div>`).join('');
      const warns = res.warnings.filter((w) => w.kind !== 'contra').map((w) => `<div class="shw ${WARN_CLASS[w.kind] || 'w'}">${esc(w.text)}</div>`).join('');
      let body;
      if (res.status === 'ok') body = practical(e, res, st, inp, { reference: true });
      else if (res.status === 'ref_only') body = (doseOriginal(e) || `<p class="sho">${esc(doseRule(e, {}))}</p>`) + '<p class="shmut">体重・年齢あたりの成人量のため、子どもの体重・年齢では計算していません。</p>';
      else body = res.errors.map((t) => `<div class="shw x">${esc(t)}</div>`).join('') || doseOriginal(e);
      h += `<article class="she adult"><h4>${esc(iname)}${stage}<small>成人量</small></h4>${tg}${warns}${body}${notesHtml(res.notes)}${srcHtml(p, [e])}</article>`;
    }
    return h + '</section>';
  }

  /* ---------- 画面 ---------- */
  function matches() {
    const ps = S.data ? S.data.products : [];
    const t = nz(S.find);
    return ps.filter((p) => !t || p.key.includes(t)).sort((a, b) => (b.adopted - a.adopted) || a.product_name.localeCompare(b.product_name, 'ja'));
  }

  function resultHtml() {
    if (S.failed) return '<p class="shwait">データを読み込めませんでした。ページを開き直してください。</p>';
    if (!S.data) return '<p class="shwait">データを読み込んでいます…</p>';
    const p = S.data.products.find((x) => x.yj_code === S.yj);
    if (!p) return '<p class="shwait">薬を選んでください。</p>';
    const inp = inputs();
    const pi = p.url && /^https:\/\/www\.pmda\.go\.jp\/PmdaSearch\/iyakuDetail\/[0-9A-Za-z_]+$/.test(p.url)
      ? `<a class="shpi" href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">${ic('f')}添付文書</a>`
      : '<span class="shpi off" title="この品目は添付文書のリンクがありません">添付文書（リンクなし）</span>';
    let h = `<header class="shp"><h3>${esc(p.product_name)}${pi}</h3><p>${esc(p.ingredient || '')}　${esc(strengthText(p.strength))}${p.adopted ? '　<span class="k" style="border-color:currentColor">採用薬</span>' : ''}</p>`;
    if (p.transitional) h += `<div class="shw w">経過措置：${esc(p.transitional)}</div>`;
    h += `</header>`;
    const dn = intOrBlank(S.d);
    const derr = dn != null && !(Number.isInteger(dn) && dn >= 1 && dn <= 365) ? ['日数は1〜365の整数で入れてください。'] : [];
    h += inp.err.concat(derr).map((t) => `<div class="shw x">${esc(t)}</div>`).join('');
    // 小児用量の記載がない薬：投与しない条件を出してから、「小児用量の記載なし」と成人量（参考）
    if (noPeds(p) && Array.isArray(p.adult_reference)) {
      const contra = uniq(p.entries.concat(p.adult_reference).flatMap((e) => e.contraindications_peds || []));
      h += contra.map((c) => `<div class="shw x">投与しない条件：${esc(c)}</div>`).join('');
      return h + adultHtml(p, inp) + `<details class="shhid"><summary>小児の欄の根拠（添付文書）</summary>${p.entries.map((e) => entryHtml(p, e, inp)).join('')}</details>`;
    }
    // 効能ごとにまとめる
    const groups = [];
    for (const e of p.entries) {
      const k = e.indication && e.indication.name || '';
      let g = groups.find((x) => x.k === k);
      if (!g) groups.push((g = { k, es: [] }));
      g.es.push(e);
    }
    // 入れた体重・年齢に当てはまらない用量の欄は隠す（ユーザーの指示）。
    // 表の区切りが重なるなどデータの問題は隠さない。投与しない条件は隠した欄のぶんも上に出す。
    const hidden = new Set();
    if (inp.filled && !inp.err.length) {
      for (const e of p.entries) {
        if (e.dose_type === 'none' || !e.dose) continue;
        const r = C.calcEntry(e, p.strength, inp.w, inp.age);
        if (r && r.status === 'out_of_scope' && !r.warnings.some((w) => /重なって/.test(w.text))) hidden.add(e);
      }
    }
    if (hidden.size) {
      const shownContra = new Set(p.entries.filter((e) => !hidden.has(e)).flatMap((e) => e.contraindications_peds || []));
      const extra = [...new Set([...hidden].flatMap((e) => e.contraindications_peds || []))].filter((c) => !shownContra.has(c));
      h += extra.map((c) => `<div class="shw x">投与しない条件：${esc(c)}</div>`).join('');
      if (p.entries.every((e) => hidden.has(e))) h += '<p class="shout">入れた体重・年齢に当てはまる用量は、添付文書にありません。</p>';
    }
    // 効能をしぼる（ユーザーの指示）。用量のある効能が2つ以上出るときだけボタンを出す。
    // しぼっていないときは、処方量の判定はしない（効能ごとに用量が違い、判定が食い違うため）。
    const live = groups.filter((g) => g.es.some((e) => !hidden.has(e) && e.dose_type !== 'none' && e.dose));
    const multi = live.length >= 2;
    if (S.ind && !live.some((g) => g.k === S.ind)) S.ind = '';
    const pickOne = multi && S.ind !== '';
    if (multi) {
      h += `<div class="shind" role="group" aria-label="効能をしぼる"><span class="shlab">効能</span>` +
        `<button type="button" data-ind="" aria-pressed="${!pickOne}">すべて</button>` +
        live.map((g) => `<button type="button" data-ind="${esc(g.k)}" aria-pressed="${S.ind === g.k}">${esc(g.k || '（効能の記載なし）')}</button>`).join('') + '</div>';
      if (!pickOne && S.rxv !== '') h += '<div class="shw i">処方量を判定するには、上の「効能」で1つ選んでください（効能ごとに用量が違うため）。</div>';
    }
    const inp2 = Object.assign({}, inp, { noJudge: multi && !pickOne });
    const showG = pickOne ? groups.filter((g) => g.k === S.ind) : groups;
    h += showG.map((g) => { const es = g.es.filter((e) => !hidden.has(e)); return es.length ? groupHtml(p, es, inp2) : ''; }).join('');
    const hid = showG.flatMap((g) => g.es).filter((e) => hidden.has(e));
    if (hid.length) h += `<details class="shhid"><summary>この体重・年齢に当てはまらない用量（${hid.length}件）</summary>${hid.map((e) => entryHtml(p, e, inp2)).join('')}</details>`;
    return h;
  }

  function unitOptions() {
    const p = S.data && S.data.products.find((x) => x.yj_code === S.yj);
    // その薬の用量で判定できる単位だけを出す（mg・μg・mEq＝成分量、g・mL・滴・包＝製剤量）。
    // 用量が mg に直せる薬は mg と製剤の単位。滴・包・mEq・濃度のない g などは、その単位（と濃度で換算できる製剤の単位）。
    const st = p ? p.strength : null, s = C.splitStrength(st);
    const us = [];
    const add = (u) => { if (u && !us.includes(u)) us.push(u); };
    for (const e of p ? p.entries : []) {
      if (e.dose_type === 'none' || !e.dose) continue;
      for (const x of e.dose.bands || [e.dose]) {
        const u = unitOf(x);
        if (C.convert(1, u, 'mg', st) != null) { add('mg'); if (u === 'μg') add('μg'); if (s) add(s.pu); }
        else { add(u); if (s && C.convert(1, s.pu, u, st) != null) add(s.pu); }
      }
    }
    if (!us.length) { add('mg'); if (s) add(s.pu); }
    const opts = [['', '単位を選ぶ']].concat(us.map((u) => [u, `${u}（${C.isComp(u) ? '成分量' : '製剤量'}）`]));
    if (S.rxu && !opts.some((o) => o[0] === S.rxu)) S.rxu = '';
    return opts.map(([v, l]) => `<option value="${v}"${S.rxu === v ? ' selected' : ''}>${l}</option>`).join('');
  }

  // 線のアイコン（Lucide と同じ形）
  const ICON = {
    w: '<circle cx="12" cy="5" r="3"/><path d="M6.5 8a2 2 0 0 0-1.905 1.46L2.1 18.5A2 2 0 0 0 4 21h16a2 2 0 0 0 1.925-2.54L19.4 9.5A2 2 0 0 0 17.48 8Z"/>',
    a: '<path d="M10 16c.5.3 1.2.5 2 .5s1.5-.2 2-.5"/><path d="M15 12h.01"/><path d="M19.38 6.813A9 9 0 0 1 20.8 10.2a2 2 0 0 1 0 3.6 9 9 0 0 1-17.6 0 2 2 0 0 1 0-3.6A9 9 0 0 1 12 3c2 0 3.5 1.1 3.5 2.5s-.9 2.5-2 2.5c-.8 0-1.5-.4-1.5-1"/><path d="M9 12h.01"/>',
    i: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    f: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
    d: '<path d="M8 2v4"/><path d="M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M3 10h18"/>',
    p: '<path d="m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7"/><path d="m8.5 8.5 7 7"/>',
  };
  const ic = (k) => `<svg class="shic" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[k]}</svg>`;
  const box = (id, val, attrs, label) => `<input id="${id}" class="shnum" type="text" ${attrs} value="${esc(val)}" aria-label="${label}" autocomplete="off">`;

  // o.yj を渡すと、その薬だけの計算を出す（「薬から引く」の1枚に入れる形。薬を探す欄は出さない）
  function view(o) {
    load();
    const one = o && o.yj;
    if (one && S.yj !== one) { Object.assign(S, { rxv: '', rxu: '', rxp: '', rxt: '', ind: '' }); S.yj = one; }
    return `<div class="shb">医療従事者向け・添付文書に基づく計算。最終判断は薬剤師が行う</div>
<div class="shbar" role="group" aria-label="患者さんの体重・年齢と日数">
 <div class="shf">${ic('w')}<span class="shlab">体重</span>${box('shw', S.w, 'inputmode="decimal" placeholder="0.0"', '体重（kg）')}<span class="shunit">kg</span></div>
 <div class="shf">${ic('a')}<span class="shlab">年齢</span>${box('shy', S.y, 'inputmode="numeric" placeholder="0"', '年齢（歳）')}<span class="shunit">歳</span>${box('shm', S.m, 'inputmode="numeric" placeholder="0"', '年齢（か月）')}<span class="shunit">か月</span><span id="shage">${ageChip()}</span></div>
 <div class="shf">${ic('d')}<span class="shlab">日数</span>${box('shd', S.d, 'inputmode="numeric" placeholder="—"', '日数')}<span class="shunit">日分</span></div>
 <button type="button" class="shclr" id="shclr">入力を消す</button>
</div>
<div class="shg">
 <section class="shin">
  <h2>小児の散剤 用量計算</h2>
${one ? `  <p class="shmut">この薬の小児用量です（ユーザーが承認した薬）。入力は保存も送信もしません。</p>` : `  <p class="shmut">ユーザーが承認した薬だけが出ます（いまは試作の${S.data ? S.data.products.length : ''}品目）。入力は保存も送信もしません。</p>
  <label class="shl">薬（商品名・成分名。ひらがな可）<input id="shf" type="text" autocomplete="off" value="${esc(S.find)}" placeholder="例：かろなーる"></label>
  <div id="shlist" class="shlist" role="listbox" aria-label="薬の候補"></div>`}
  <fieldset class="shrx"><legend>${ic('p')}処方量（任意）</legend>
   <div class="shrxr">${box('shrv', S.rxv, 'inputmode="decimal" placeholder="0.00"', '処方量')}
   <select id="shru" aria-label="単位">${unitOptions()}</select>
   <select id="shrp" aria-label="1日量か1回量か"><option value="">1日量／1回量</option><option value="day"${S.rxp === 'day' ? ' selected' : ''}>1日量</option><option value="dose"${S.rxp === 'dose' ? ' selected' : ''}>1回量</option></select></div>
   <div class="shrxr"><span class="shlab">1日</span>${box('shrt', S.rxt, 'inputmode="numeric" placeholder="—"', '1日の回数')}<span class="shunit">回</span><span class="shmut">（分3なら 3。入れると1日量と1回量の両方で見ます）</span></div>
   <p class="shmut">単位と「1日量／1回量」を選ばないと判定しません。日数は上の欄に入れると総量も出ます。</p>
  </fieldset>
 </section>
 <section class="shout2" id="shres" aria-live="polite"></section>
</div>`;
  }

  function drawList() {
    const el = root.querySelector('#shlist');
    if (!el) return;
    if (!S.data) { el.innerHTML = ''; return; }
    const ms = matches();
    el.innerHTML = ms.length ? ms.slice(0, 40).map((p) => `<button type="button" role="option" data-yj="${p.yj_code}" aria-selected="${p.yj_code === S.yj}">${esc(p.product_name)}${p.adopted ? '<small>採用</small>' : ''}</button>`).join('') : '<p class="shmut">当たる薬がありません（承認済みの薬だけを収録）。</p>';
  }
  function drawResult() {
    root.querySelector('#shres').innerHTML = resultHtml();
    const a = root.querySelector('#shage'); if (a) a.innerHTML = ageChip();
    const u = root.querySelector('#shru'); if (u) u.innerHTML = unitOptions();
  }
  function draw() { drawList(); drawResult(); }

  function bind(el) {
    root = el;
    // 数字の欄は全角で打っても読めるようにする（１０．５ → 10.5）。表示はそのまま
    const on = (id, k, f) => { const x = el.querySelector(id); if (!x) return; x.addEventListener('input', () => { S[k] = k === 'find' ? x.value : x.value.normalize('NFKC').trim(); (f || drawResult)(); }); };
    on('#shf', 'find', drawList); on('#shw', 'w'); on('#shy', 'y'); on('#shm', 'm'); on('#shd', 'd'); on('#shrv', 'rxv'); on('#shrt', 'rxt');
    // 数字の欄で Enter を押したら次の欄へ（体重 → 歳 → か月 → 日数 → 薬）
    const order = ['#shw', '#shy', '#shm', '#shd', '#shf'].filter((id) => el.querySelector(id));
    order.slice(0, -1).forEach((id, i) => el.querySelector(id).addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); el.querySelector(order[i + 1]).focus(); } }));
    // 効能をしぼるボタン
    el.querySelector('#shres').addEventListener('click', (e) => { const b = e.target.closest('[data-ind]'); if (!b) return; S.ind = b.dataset.ind; drawResult(); });
    el.querySelector('#shru').addEventListener('change', (e) => { S.rxu = e.target.value; drawResult(); });
    el.querySelector('#shrp').addEventListener('change', (e) => { S.rxp = e.target.value; drawResult(); });
    // 薬を替えたら処方量は消す（前の薬の量で次の薬を判定しないため）。体重・年齢・日数は残す
    const li = el.querySelector('#shlist');
    if (li) li.addEventListener('click', (e) => {
      const b = e.target.closest('[data-yj]'); if (!b) return;
      if (S.yj !== b.dataset.yj) {
        Object.assign(S, { rxv: '', rxu: '', rxp: '', rxt: '', ind: '' });
        for (const id of ['#shrv', '#shrt']) el.querySelector(id).value = '';
        el.querySelector('#shrp').value = '';
      }
      S.yj = b.dataset.yj; draw();
    });
    el.querySelector('#shclr').addEventListener('click', () => {
      Object.assign(S, { w: '', y: '', m: '', d: '', rxv: '', rxu: '', rxp: '', rxt: '', ind: '' });
      for (const id of ['#shw', '#shy', '#shm', '#shd', '#shrv', '#shrt']) el.querySelector(id).value = '';
      el.querySelector('#shrp').value = '';
      draw();
    });
    draw();
  }

  window.Shouni = { view, bind };
})();
