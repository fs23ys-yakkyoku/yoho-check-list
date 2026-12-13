/* 小児散剤 用量計算（「鑑査用 資料まとめ」の最後のタブ）
 * - 計算は shouni_calc.js（= 小児散剤/app/calc.js のコピー）だけで行う。この画面は表示だけ。
 * - データは shouni_data.json（ユーザーが承認した薬だけ。小児散剤/scripts/build_approved.py で作る）。
 * - 入力した体重・年齢・生年月日・処方量は、保存も送信もしない（localStorage・URL・Cookie にも入れない）。画面を閉じれば消える。
 */
(function () {
  'use strict';
  const C = window.PedsCalc;
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const kata = (s) => String(s ?? '').replace(/[ぁ-ゖ]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 96));
  const nz = (s) => kata(String(s ?? '').normalize('NFKC').toLowerCase()).replace(/[\s・\-ー－「」()（）［］\[\]〔〕]/g, '');

  // 画面の状態（メモリの中だけ。保存しない）
  const S = { data: null, loading: false, failed: false, find: '', yj: null, w: '', y: '', m: '', d: '', rxv: '', rxu: '', rxp: '', rxt: '', b: '', bd: '', ind: '' };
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

  const prodUnit = (st) => (st && st.unit === 'mg_per_g' ? 'g' : st && st.unit === 'mg_per_mL' ? 'mL' : null);
  const strengthText = (st) => (!st || st.value == null ? '濃度の登録なし' : st.unit === 'mg_per_g' ? `1g中 ${st.value}mg` : st.unit === 'mg_per_mL' ? `1mL中 ${st.value}mg` : `${st.value} ${st.unit}`);
  const num = (x) => { if (x == null || !Number.isFinite(x)) return '—'; const t = x.toFixed(2).replace(/\.?0+$/, ''); return t; };
  const rng = (r, f) => (r ? (Math.abs(r.min - r.max) < 1e-9 ? f(r.min) : `${f(r.min)}〜${f(r.max)}`) : null);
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

  // 生年月日から年齢（基準日は空なら今日。端末の日付を使う）
  const todayYmd = () => { const t = new Date(); return { y: t.getFullYear(), m: t.getMonth() + 1, d: t.getDate() }; };
  const ymdText = (x) => `${x.y}/${x.m}/${x.d}`;
  function birthCalc() {
    if (S.b === '') return null;
    const b = C.parseDate(S.b);
    if (b.error) return { error: b.error };
    const base = S.bd === '' ? todayYmd() : C.parseDate(S.bd);
    if (base.error) return { error: '基準日：' + base.error };
    const a = C.ageFromBirth(b, base);
    return a.error ? { error: a.error } : Object.assign(a, { b, base });
  }
  function birthChip() {
    const r = birthCalc();
    if (!r) return '<span class="shchip mute">処方箋の生年月日を入れると年齢が入ります</span>';
    if (r.error) return `<span class="shchip bad">${esc(r.error)}</span>`;
    const near = r.nextBirthdayDays <= 31 ? `<span class="shchip warn">あと${r.nextBirthdayDays}日で${r.nextAge}歳</span>` : '';
    return `<span class="shchip">${ymdText(r.base)}時点で${r.years}歳${r.rest}か月</span>${near}`;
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
      return `<tr><td>${esc(bandLabel(r, k))}</td><td>${per(b.per)} ${numx(b.min)}${b.max !== b.min ? '〜' + numx(b.max) : ''} ${esc(b.unit || '')}（${esc(b.basis || '')}）</td></tr>`;
    }).join('') + '</tbody></table>';
    if (e.dose_type === 'mg_per_kg_day' || e.dose_type === 'mg_per_kg_dose') return `<p class="sho">${per(d.per)} ${numx(d.min)}${d.max !== d.min ? '〜' + numx(d.max) : ''} mg/kg（${esc(d.basis || '')}）</p>`;
    if (e.dose_type === 'fixed') return `<p class="sho">${per(d.per)} ${numx(d.min)}${d.max !== d.min ? '〜' + numx(d.max) : ''} ${esc(d.unit || 'mg')}（${esc(d.basis || '')}）</p>`;
    return '';
  }
  // 添付文書の数値はそのまま出す（0.025 を 0.03 に丸めない）。計算結果は num（小数第2位まで）。
  const numx = (x) => (x == null || !Number.isFinite(x) ? '—' : String(+x.toPrecision(6)));
  const perJa = (p) => (p === 'day' ? '1日' : p === 'dose' ? '1回' : '');
  const divText = (dv) => (dv && dv.min ? (dv.min === dv.max ? `${dv.min}` : `${dv.min}〜${dv.max}`) : '');
  /** 添付文書の用量そのもの（入力に当てはまる区分だけ） */
  function doseRule(e, res) {
    const d = e.dose || {};
    if (e.dose_type === 'mg_per_kg_day' || e.dose_type === 'mg_per_kg_dose') return `${e.dose_type === 'mg_per_kg_day' ? '1日' : '1回'} ${rng(d, numx)} mg/kg${d.basis === '製剤量' ? '（製剤量）' : ''}`;
    if (e.dose_type === 'fixed') return `${perJa(d.per)} ${rng(d, numx)} ${d.unit || 'mg'}${d.basis === '製剤量' ? '（製剤量）' : ''}`;
    if (res.band) { const b = res.band, k = b.age ? 'age' : b.weight ? 'weight' : 'bsa'; return `${bandLabel(b[k], k)}：${perJa(b.per)} ${rng(b, numx)} ${b.unit || 'mg'}${b.basis === '製剤量' ? '（製剤量）' : ''}`; }
    return '';
  }
  /** 監査用の計算式（表示している数値と同じ計算をたどる） */
  function formula(e, res, st, w) {
    const d = e.dose || {}, dv = e.divisions || {};
    const hasSt = st && st.value && (st.unit === 'mg_per_g' || st.unit === 'mg_per_mL');
    const u = st && st.unit === 'mg_per_mL' ? 'mL' : 'g';
    const prod = (r) => rng({ min: r.min / st.value, max: r.max / st.value }, (x) => C.fmt(x, 2));
    const basisOk = (x) => !x || x === '成分量';
    let per = null, head = '';
    if ((e.dose_type === 'mg_per_kg_day' || e.dose_type === 'mg_per_kg_dose') && basisOk(d.basis)) {
      per = e.dose_type === 'mg_per_kg_day' ? 'day' : 'dose';
      head = `${num(w)}kg × ${rng(d, numx)}mg/kg = ${rng(per === 'day' ? res.perDay : res.perDose, num)}mg/${per === 'day' ? '日' : '回'}`;
    } else if (e.dose_type === 'fixed' && basisOk(d.basis) && (!d.unit || d.unit === 'mg')) {
      per = d.per; head = `${perJa(per)} ${rng(per === 'day' ? res.perDay : res.perDose, num)}mg`;
    } else if (res.band && basisOk(res.band.basis) && (!res.band.unit || res.band.unit === 'mg')) {
      per = res.band.per; head = `表の区分の${perJa(per)} ${rng(per === 'day' ? res.perDay : res.perDose, num)}mg`;
    }
    const r1 = per === 'day' ? res.perDay : per === 'dose' ? res.perDose : null;
    if (!r1) return '';
    let f = head + (hasSt ? ` ÷ ${numx(st.value)}mg/${u} = ${prod(r1)}${u}/${per === 'day' ? '日' : '回'}` : '');
    const r2 = per === 'day' ? res.perDose : res.perDay;
    const dt = divText(dv);
    if (r2 && dt) f += ` → ${per === 'day' ? '÷' : '×'} ${dt}回 = ${hasSt ? prod(r2) + u : rng(r2, num) + 'mg'}/${per === 'day' ? '回' : '日'}`;
    return f;
  }
  /** 現場向けの結果（製剤量のカード・要点のタイル・計算式） */
  function practical(e, res, st, inp) {
    const dv = e.divisions || {};
    const card = (lab, r, sub) => {
      if (!r) return `<div class="shcd none"><span class="shcl">${lab}</span><b class="shcv">—</b><span class="shcs">添付文書の記載からは出せません${lab === '1回量' ? '（分割回数の記載がないなど）' : ''}</span></div>`;
      const pr = { min: C.toProduct(r.min, st), max: C.toProduct(r.max, st) };
      const ok = pr.min && pr.max;
      const big = ok ? `${rng({ min: pr.min.value, max: pr.max.value }, (x) => C.fmt(x, 2))} ${pr.min.unit}` : `${rng(r, num)} mg`;
      return `<div class="shcd${sub ? ' sub' : ''}"><span class="shcl">${lab}${ok ? '（製剤）' : ''}</span><b class="shcv">${big}</b><span class="shcs">${ok ? `成分 ${rng(r, num)} mg` : '製剤の濃度の登録なし（成分量）'}</span></div>`;
    };
    const days = intOrBlank(S.d);
    const dOk = days != null && Number.isInteger(days) && days >= 1 && days <= 365;
    // 包数＝日数×1日の回数。回数は処方の「1日○回」、なければ添付文書の回数が1つに決まるときだけ。
    const rt = intOrBlank(S.rxt);
    const times = rt != null && Number.isInteger(rt) && rt >= 1 && rt <= 12 ? rt : dv.min && dv.min === dv.max ? dv.min : null;
    const tot = dOk && res.perDay ? card(`全量 ${days}日分${times ? `・${days * times}包` : ''}`, { min: res.perDay.min * days, max: res.perDay.max * days }, true) : '';
    let h = `<div class="shcds">${card('1回量', res.perDose)}${card('1日量', res.perDay)}${tot}</div>`;
    const tile = (lab, val, sub, wide) => `<div class="shti${wide ? ' wide' : ''}"><span class="shtl">${lab}</span><b>${esc(val)}</b>${sub ? `<span class="shts">${esc(sub)}</span>` : ''}</div>`;
    const tiles = [];
    const rule = doseRule(e, res);
    if (rule) tiles.push(tile('用量（添付文書）', rule));
    if (res.perDose) tiles.push(tile('1回の成分量', `${rng(res.perDose, num)} mg/回`));
    else if (res.perDay) tiles.push(tile('1日の成分量', `${rng(res.perDay, num)} mg/日`));
    if ((res.caps || []).length) tiles.push(tile('上限（添付文書）', res.caps.map((c) => (/\/kg/.test(c.label) ? `${c.label}（＝${num(c.mg)}mg）` : c.label)).join('、')));
    const dt = divText(dv);
    if (dt || dv.text) tiles.push(tile('投与', dt ? `1日${dt}回` : '回数の記載なし', dv.text ? `原文：${dv.text}` : ''));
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
  const isTable = (e) => e.dose_type === 'age_table' || e.dose_type === 'weight_table';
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
    const prodTxt = (r) => { if (!r) return '—'; const a = C.toProduct(r.min, st), b = C.toProduct(r.max, st); return a && b ? `${rng({ min: a.value, max: b.value }, (v) => C.fmt(v, 2))} ${a.unit}` : `${rng(r, num)} mg`; };
    const alt = (x) => {
      const r = x.res, cap = tableCaption(x.e);
      const rx = inp.noJudge || S.rxv === '' ? '' : (() => { const j = C.judgeRx(r, { value: Number(S.rxv), unit: S.rxu || null, per: S.rxp || null, times: intOrBlank(S.rxt), days: intOrBlank(S.d) }, st, x.e).main; return j && ['in', 'below', 'above'].includes(j.status) ? `<span class="shts">処方の${S.rxp === 'day' ? '1日量' : '1回量'}は、この表の量と比べて：${esc(j.status === 'in' && !j.single ? '表の量の範囲内' : j.text.replace('添付文書の通常量', '表の量'))}</span>` : ''; })();
      return `<div class="shalt"><span class="shtl">照らし合わせ：${esc([x.e.dose_stage, `添付文書の${typeName(x.e)}`].filter(Boolean).join('　'))}${r.band ? `（${esc(bandLabel(r.band[r.band.age ? 'age' : r.band.weight ? 'weight' : 'bsa'], r.band.age ? 'age' : r.band.weight ? 'weight' : 'bsa'))}）` : ''}</span>` +
        `<b>1回 ${prodTxt(r.perDose)}　1日 ${prodTxt(r.perDay)}</b><span class="shts">成分 1回 ${rng(r.perDose, num) || '—'} mg・1日 ${rng(r.perDay, num) || '—'} mg${cap ? `　原文：${esc(cap)}` : ''}</span>${rx}</div>`;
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
  const typeName = (e) => ({ mg_per_kg_day: '体重あたり1日量', mg_per_kg_dose: '体重あたり1回量', age_table: '年齢別の表', weight_table: '体重別の表', fixed: '決まった量', none: '小児用量の記載なし' }[e.dose_type] || e.dose_type);

  function rxJudge(res, st, e) {
    if (S.rxv === '') return '';
    const v = Number(S.rxv);
    const x = C.judgeRx(res, { value: Number.isFinite(v) ? v : S.rxv, unit: S.rxu || null, per: S.rxp || null, times: intOrBlank(S.rxt), days: intOrBlank(S.d) }, st, e);
    const j = x.main;
    let h = x.errors.filter((t) => !t.startsWith('日数')).map((t) => `<div class="shw x">${esc(t)}</div>`).join(''); // 日数の誤りは上にまとめて出す
    if (!j) return h;
    const perName = (p) => (p === 'day' ? '1日量' : '1回量');
    const one = (r, label) => {
      const over = r.capOver && r.capOver.length;
      const cl = over ? 'ng' : r.status === 'in' ? 'ok' : 'dv';
      const pr = C.toProduct(r.mg, st);
      const cap = r.capOver && r.capOver.length ? `<div class="shw x">添付文書の上限（${r.capOver.map((c) => esc(c.label)).join('、')}）を超えます。</div>` : '';
      return `<div class="shj ${cl}">${label}：成分 ${num(r.mg)}mg${pr ? `（製剤 ${C.fmt(pr.value, 2)}${pr.unit}）` : ''}　<b>${esc(r.text)}</b></div>${cap}`;
    };
    // 範囲が出せないときも、添付文書の上限（1日○mg など）を超えていないかは見る
    const unable = (r, label) => {
      if (r.mg == null) return `<div class="shj nj">${esc(r.text)}</div>`;
      const pr = C.toProduct(r.mg, st);
      const over = r.capOver && r.capOver.length;
      return `<div class="shj ${over ? 'ng' : 'nj'}">${label}：成分 ${num(r.mg)}mg${pr ? `（製剤 ${C.fmt(pr.value, 2)}${pr.unit}）` : ''}　${esc(r.text)}</div>` +
        (over ? `<div class="shw x">添付文書の上限（${r.capOver.map((c) => esc(c.label)).join('、')}）を超えます。</div>` : '');
    };
    if (['in', 'below', 'above'].includes(j.status)) {
      h += one(j, `処方の${perName(S.rxp)}`);
      if (x.other) h += ['in', 'below', 'above'].includes(x.other.status) ? one(x.other, `${perName(x.other.per)}に直すと（1日${x.other.times}回）`) : unable(x.other, `${perName(x.other.per)}に直すと（1日${x.other.times}回）`);
    } else h += j.status === 'unable' ? unable(j, `処方の${perName(S.rxp)}`) : `<div class="shj nj">${esc(j.text)}</div>`;
    if (x.timesNote) h += `<div class="shw w">${esc(x.timesNote.text)}</div>`;
    if (x.total) { const pr = C.toProduct(x.total.mg, st); h += `<p class="shtot">処方の${x.total.days}日分の総量：成分 ${num(x.total.mg)}mg${pr ? ` ＝ 製剤 <b>${C.fmt(pr.value, 2)}${pr.unit}</b>` : ''}</p>`; }
    return h;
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
    const pu = p ? prodUnit(p.strength) : null;
    const opts = [['', '単位を選ぶ'], ['mg', 'mg（成分量）']];
    if (pu) opts.push([pu, `${pu}（製剤量）`]);
    if (S.rxu && !opts.some((o) => o[0] === S.rxu)) S.rxu = '';
    return opts.map(([v, l]) => `<option value="${v}"${S.rxu === v ? ' selected' : ''}>${l}</option>`).join('');
  }

  // 線のアイコン（Lucide と同じ形）
  const ICON = {
    w: '<circle cx="12" cy="5" r="3"/><path d="M6.5 8a2 2 0 0 0-1.905 1.46L2.1 18.5A2 2 0 0 0 4 21h16a2 2 0 0 0 1.925-2.54L19.4 9.5A2 2 0 0 0 17.48 8Z"/>',
    a: '<path d="M10 16c.5.3 1.2.5 2 .5s1.5-.2 2-.5"/><path d="M15 12h.01"/><path d="M19.38 6.813A9 9 0 0 1 20.8 10.2a2 2 0 0 1 0 3.6 9 9 0 0 1-17.6 0 2 2 0 0 1 0-3.6A9 9 0 0 1 12 3c2 0 3.5 1.1 3.5 2.5s-.9 2.5-2 2.5c-.8 0-1.5-.4-1.5-1"/><path d="M9 12h.01"/>',
    b: '<path d="M20 21v-8a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8"/><path d="M4 16s.5-1 2-1 2.5 2 4 2 2.5-2 4-2 2.5 2 4 2 2-1 2-1"/><path d="M2 21h20"/><path d="M7 8v3"/><path d="M12 8v3"/><path d="M17 8v3"/><path d="M7 4h.01"/><path d="M12 4h.01"/><path d="M17 4h.01"/>',
    i: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    f: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
    d: '<path d="M8 2v4"/><path d="M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M3 10h18"/>',
    p: '<path d="m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7"/><path d="m8.5 8.5 7 7"/>',
  };
  const ic = (k) => `<svg class="shic" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[k]}</svg>`;
  const box = (id, val, attrs, label) => `<input id="${id}" class="shnum" type="text" ${attrs} value="${esc(val)}" aria-label="${label}" autocomplete="off">`;

  function view() {
    load();
    return `<div class="shb">医療従事者向け・添付文書に基づく計算。最終判断は薬剤師が行う</div>
<div class="shbar" role="group" aria-label="患者さんの体重・年齢と日数">
 <div class="shf">${ic('w')}<span class="shlab">体重</span>${box('shw', S.w, 'inputmode="decimal" placeholder="0.0"', '体重（kg）')}<span class="shunit">kg</span></div>
 <div class="shf">${ic('b')}<span class="shlab">生年月日</span>${box('shb', S.b, 'inputmode="text" placeholder="R2.4.15"', '生年月日（西暦か和暦）')}<span class="shunit">基準日</span>${box('shbd', S.bd, `inputmode="text" placeholder="${ymdText(todayYmd())}"`, '基準日（空なら今日）')}<span id="shbchip">${birthChip()}</span></div>
 <div class="shf">${ic('a')}<span class="shlab">年齢</span>${box('shy', S.y, 'inputmode="numeric" placeholder="0"', '年齢（歳）')}<span class="shunit">歳</span>${box('shm', S.m, 'inputmode="numeric" placeholder="0"', '年齢（か月）')}<span class="shunit">か月</span><span id="shage">${ageChip()}</span></div>
 <div class="shf">${ic('d')}<span class="shlab">日数</span>${box('shd', S.d, 'inputmode="numeric" placeholder="—"', '日数')}<span class="shunit">日分</span></div>
 <button type="button" class="shclr" id="shclr">入力を消す</button>
</div>
<div class="shg">
 <section class="shin">
  <h2>小児の散剤 用量計算</h2>
  <p class="shmut">ユーザーが承認した薬だけが出ます（いまは試作の${S.data ? S.data.products.length : ''}品目）。入力は保存も送信もしません。</p>
  <label class="shl">薬（商品名・成分名。ひらがな可）<input id="shf" type="text" autocomplete="off" value="${esc(S.find)}" placeholder="例：かろなーる"></label>
  <div id="shlist" class="shlist" role="listbox" aria-label="薬の候補"></div>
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
    if (!S.data) { el.innerHTML = ''; return; }
    const ms = matches();
    el.innerHTML = ms.length ? ms.slice(0, 40).map((p) => `<button type="button" role="option" data-yj="${p.yj_code}" aria-selected="${p.yj_code === S.yj}">${esc(p.product_name)}${p.adopted ? '<small>採用</small>' : ''}</button>`).join('') : '<p class="shmut">当たる薬がありません（承認済みの薬だけを収録）。</p>';
  }
  function drawResult() {
    root.querySelector('#shres').innerHTML = resultHtml();
    const a = root.querySelector('#shage'); if (a) a.innerHTML = ageChip();
    const bc = root.querySelector('#shbchip'); if (bc) bc.innerHTML = birthChip();
    const u = root.querySelector('#shru'); if (u) u.innerHTML = unitOptions();
  }
  function draw() { drawList(); drawResult(); }

  function bind(el) {
    root = el;
    // 数字の欄は全角で打っても読めるようにする（１０．５ → 10.5）。表示はそのまま
    const on = (id, k, f) => { const x = el.querySelector(id); x.addEventListener('input', () => { S[k] = k === 'find' ? x.value : x.value.normalize('NFKC').trim(); (f || drawResult)(); }); };
    on('#shf', 'find', drawList); on('#shw', 'w'); on('#shy', 'y'); on('#shm', 'm'); on('#shd', 'd'); on('#shrv', 'rxv'); on('#shrt', 'rxt');
    // 生年月日（と基準日）が読めたら、歳・か月の欄に入れる。あとで歳・か月を手で直すこともできる
    const fromBirth = () => {
      const r = birthCalc();
      if (r && !r.error) { S.y = String(r.years); S.m = String(r.rest); el.querySelector('#shy').value = S.y; el.querySelector('#shm').value = S.m; }
      drawResult();
    };
    on('#shb', 'b', fromBirth); on('#shbd', 'bd', fromBirth);
    // 数字の欄で Enter を押したら次の欄へ（体重 → 生年月日 → 歳 → か月 → 日数 → 薬）。生年月日が読めたら歳・か月はとばす
    const order = ['#shw', '#shb', '#shy', '#shm', '#shd', '#shf'];
    order.slice(0, -1).forEach((id, i) => el.querySelector(id).addEventListener('keydown', (e) => {
      if (e.key !== 'Enter') return;
      e.preventDefault();
      const r = id === '#shb' ? birthCalc() : null;
      el.querySelector(r && !r.error ? '#shd' : order[i + 1]).focus();
    }));
    el.querySelector('#shbd').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); el.querySelector('#shd').focus(); } });
    // 効能をしぼるボタン
    el.querySelector('#shres').addEventListener('click', (e) => { const b = e.target.closest('[data-ind]'); if (!b) return; S.ind = b.dataset.ind; drawResult(); });
    el.querySelector('#shru').addEventListener('change', (e) => { S.rxu = e.target.value; drawResult(); });
    el.querySelector('#shrp').addEventListener('change', (e) => { S.rxp = e.target.value; drawResult(); });
    // 薬を替えたら処方量は消す（前の薬の量で次の薬を判定しないため）。体重・年齢・日数は残す
    el.querySelector('#shlist').addEventListener('click', (e) => {
      const b = e.target.closest('[data-yj]'); if (!b) return;
      if (S.yj !== b.dataset.yj) {
        Object.assign(S, { rxv: '', rxu: '', rxp: '', rxt: '', ind: '' });
        for (const id of ['#shrv', '#shrt']) el.querySelector(id).value = '';
        el.querySelector('#shrp').value = '';
      }
      S.yj = b.dataset.yj; draw();
    });
    el.querySelector('#shclr').addEventListener('click', () => {
      Object.assign(S, { w: '', y: '', m: '', d: '', rxv: '', rxu: '', rxp: '', rxt: '', b: '', bd: '', ind: '' });
      for (const id of ['#shw', '#shb', '#shbd', '#shy', '#shm', '#shd', '#shrv', '#shrt']) el.querySelector(id).value = '';
      el.querySelector('#shrp').value = '';
      draw();
    });
    draw();
  }

  window.Shouni = { view, bind };
})();
