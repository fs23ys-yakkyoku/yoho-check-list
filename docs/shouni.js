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
  const S = { data: null, loading: false, failed: false, find: '', yj: null, w: '', y: '', m: '', rxv: '', rxu: '', rxp: '' };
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

  /* ---------- 1つの entry の表示 ---------- */
  function condText(c) {
    const kind = { age: '年齢', weight: '体重', bsa: '体表面積', other: 'その他の条件' }[c.kind] || c.kind;
    return `${kind}：${c.label || c.text || ''}`;
  }
  function doseOriginal(e) {
    const d = e.dose || {};
    const per = (p) => (p === 'day' ? '1日' : p === 'dose' ? '1回' : '');
    if (d.bands) return '<table class="sht"><thead><tr><th>区分</th><th>量</th></tr></thead><tbody>' + d.bands.map((b) => {
      const k = b.age ? 'age' : b.weight ? 'weight' : 'bsa', r = b[k] || {};
      return `<tr><td>${esc(r.label || `${r.min ?? ''}〜${r.max ?? ''}`)}</td><td>${per(b.per)} ${num(b.min)}${b.max !== b.min ? '〜' + num(b.max) : ''} ${esc(b.unit || '')}（${esc(b.basis || '')}）</td></tr>`;
    }).join('') + '</tbody></table>';
    if (e.dose_type === 'mg_per_kg_day' || e.dose_type === 'mg_per_kg_dose') return `<p class="sho">${per(d.per)} ${num(d.min)}${d.max !== d.min ? '〜' + num(d.max) : ''} mg/kg（${esc(d.basis || '')}）</p>`;
    if (e.dose_type === 'fixed') return `<p class="sho">${per(d.per)} ${num(d.min)}${d.max !== d.min ? '〜' + num(d.max) : ''} ${esc(d.unit || 'mg')}（${esc(d.basis || '')}）</p>`;
    return '';
  }
  const WARN_CLASS = { contra: 'x', condition: 'w', cap: 'x', adult: 'w', age_label_only: 'i', other_condition: 'i' };

  function entryHtml(p, e, inp) {
    const st = p.strength;
    const stage = e.dose_stage ? `<span class="shst">${esc(e.dose_stage)}</span>` : '';
    let body = '', cls = '';
    const none = e.dose_type === 'none' || !e.dose;
    let res = null;
    if (inp.filled && !inp.err.length) res = C.calcEntry(e, st, inp.w, inp.age);

    // 投与しない条件は、計算結果より先に必ず出す（入力前・計算対象外の薬でも）
    const contra = (e.contraindications_peds || []).map((c) => `<div class="shw x">投与しない条件：${esc(c)}</div>`).join('');
    if (none) {
      body = contra + '<p class="shna">計算対象外（添付文書に小児用量の記載なし）</p>';
      cls = ' na';
    } else if (!res) {
      body = contra + (e.age_weight_conditions || []).map((c) => `<div class="shw i">対象 ${esc(condText(c))}</div>`).join('') +
        '<p class="shwait">体重と年齢を入れると計算します。</p>' + doseOriginal(e);
    } else if (res.status === 'error') {
      body = contra + res.errors.map((t) => `<div class="shw x">${esc(t)}</div>`).join('');
    } else {
      body = res.warnings.map((w) => `<div class="shw ${WARN_CLASS[w.kind] || 'w'}">${esc(w.text)}</div>`).join('');
      if (res.status === 'out_of_scope') {
        cls = ' out';
        body += '<p class="shout">この体重・年齢は、この用量の対象に当たりません（計算していません）。</p>' + doseOriginal(e);
      } else if (res.status === 'table_only') {
        body += res.notes.map((t) => `<p class="shn">${esc(t)}</p>`).join('') + doseOriginal(e);
      } else {
        const dv = e.divisions || {};
        const divs = dv.min ? `${dv.min === dv.max ? dv.min : dv.min + '〜' + dv.max}回に分けて` : '';
        const line = (lab, r) => {
          if (!r) return `<tr><th>${lab}</th><td colspan="2" class="shmut">添付文書の記載からは出せません${lab === '1回' ? '（分割回数の記載がないなど）' : ''}</td></tr>`;
          const pr = { min: C.toProduct(r.min, st), max: C.toProduct(r.max, st) };
          const prod = pr.min && pr.max ? `${rng({ min: pr.min.value, max: pr.max.value }, (x) => C.fmt(x, 2))} ${pr.min.unit}` : '（濃度なし）';
          return `<tr><th>${lab}</th><td>成分 <b>${rng(r, num)} mg</b></td><td>＝ 製剤 <b>${prod}</b></td></tr>`;
        };
        body += `<table class="shr"><tbody>${line('1日', res.perDay)}${line('1回', res.perDose)}</tbody></table>`;
        if (divs || dv.text) body += `<p class="shdv">${esc(divs)}${dv.text ? `<span class="shmut">（原文：${esc(dv.text)}）</span>` : ''}</p>`;
        if (res.band) { const b = res.band, k = b.age ? 'age' : b.weight ? 'weight' : 'bsa'; body += `<p class="shn">表の区分：${esc((b[k] || {}).label || '')}</p>`; }
        if ((res.caps || []).length) body += `<p class="shn">添付文書の上限：${res.caps.map((c) => `${esc(c.label)}（＝${num(c.mg)}mg）`).join('、')}</p>`;
        body += res.notes.map((t) => `<p class="shn">${esc(t)}</p>`).join('');
        // 処方量の判定
        const rx = rxJudge(res, st);
        if (rx) body += rx;
      }
    }
    const src = (e.source_quotes || []).map((q) => `<p>${esc(q)}</p>`).join('');
    return `<article class="she${cls}"><h4>${esc(e.indication && e.indication.name || '')}${stage}<small>${esc(typeName(e))}</small></h4>${body}` +
      `<details class="shsrc"><summary>根拠（添付文書の該当箇所）・承認</summary>${src}${e.peds_notes ? `<p class="shmut">小児等の注意（要約）：${esc(e.peds_notes)}</p>` : ''}${e.adjust ? `<p class="shmut">記載：「${esc(e.adjust)}」（増減後の範囲は計算していません）</p>` : ''}<p class="shmut">添付文書の改訂：${ymd(p.revision)}　承認日：${ymd(e.approved_date)}</p></details></article>`;
  }
  const typeName = (e) => ({ mg_per_kg_day: '体重あたり1日量', mg_per_kg_dose: '体重あたり1回量', age_table: '年齢別の表', weight_table: '体重別の表', fixed: '決まった量', none: '小児用量の記載なし' }[e.dose_type] || e.dose_type);

  function rxJudge(res, st) {
    if (S.rxv === '') return '';
    const v = Number(S.rxv);
    const j = C.judge(res, { value: Number.isFinite(v) ? v : S.rxv, unit: S.rxu || null, per: S.rxp || null }, st);
    if (!j) return '';
    if (j.status === 'in' || j.status === 'below' || j.status === 'above') {
      const cl = j.status === 'in' ? 'ok' : 'ng';
      const cap = j.capOver && j.capOver.length ? `<div class="shw x">添付文書の上限（${j.capOver.map((c) => esc(c.label)).join('、')}）を超えます。</div>` : '';
      return `<div class="shj ${cl}">処方量の判定（${S.rxp === 'day' ? '1日量' : '1回量'} 成分${num(j.mg)}mg）：<b>${esc(j.text)}</b></div>${cap}`;
    }
    return `<div class="shj nj">${esc(j.text)}</div>`;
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
    let h = `<header class="shp"><h3>${esc(p.product_name)}</h3><p>${esc(p.ingredient || '')}　${esc(strengthText(p.strength))}${p.adopted ? '　<span class="k" style="border-color:currentColor">採用薬</span>' : ''}</p>`;
    if (p.transitional) h += `<div class="shw w">経過措置：${esc(p.transitional)}</div>`;
    h += `<p class="shmut">添付文書の改訂：${ymd(p.revision)}　承認日：${ymd(p.approved_date)}　YJコード ${esc(p.yj_code)}</p></header>`;
    if (inp.err.length) h += inp.err.map((t) => `<div class="shw x">${esc(t)}</div>`).join('');
    // 効能ごとにまとめる
    const groups = [];
    for (const e of p.entries) {
      const k = e.indication && e.indication.name || '';
      let g = groups.find((x) => x.k === k);
      if (!g) groups.push((g = { k, es: [] }));
      g.es.push(e);
    }
    h += groups.map((g) => g.es.map((e) => entryHtml(p, e, inp)).join('')).join('');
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

  function view() {
    load();
    return `<div class="shb">医療従事者向け・添付文書に基づく計算。最終判断は薬剤師が行う</div>
<div class="shg">
 <section class="shin">
  <h2>小児の散剤 用量計算</h2>
  <p class="shmut">ユーザーが承認した薬だけが出ます（いまは試作の${S.data ? S.data.products.length : ''}品目）。入力は保存しません。</p>
  <label class="shl">薬（商品名・成分名。ひらがな可）<input id="shf" type="text" autocomplete="off" value="${esc(S.find)}" placeholder="例：かろなーる"></label>
  <div id="shlist" class="shlist" role="listbox" aria-label="薬の候補"></div>
  <div class="shrow">
   <label class="shl">体重<span class="shu"><input id="shw" type="number" inputmode="decimal" min="0" step="0.1" value="${esc(S.w)}"> kg</span></label>
   <label class="shl">年齢<span class="shu"><input id="shy" type="number" inputmode="numeric" min="0" step="1" value="${esc(S.y)}"> 歳 <input id="shm" type="number" inputmode="numeric" min="0" max="11" step="1" value="${esc(S.m)}"> か月</span></label>
  </div>
  <fieldset class="shrx"><legend>処方量（任意）</legend>
   <span class="shu"><input id="shrv" type="number" inputmode="decimal" min="0" step="any" value="${esc(S.rxv)}" aria-label="処方量">
   <select id="shru" aria-label="単位">${unitOptions()}</select>
   <select id="shrp" aria-label="1日量か1回量か"><option value="">1日量／1回量を選ぶ</option><option value="day"${S.rxp === 'day' ? ' selected' : ''}>1日量</option><option value="dose"${S.rxp === 'dose' ? ' selected' : ''}>1回量</option></select></span>
   <p class="shmut">単位と「1日量／1回量」を選ばないと判定しません。</p>
  </fieldset>
  <button type="button" class="btn" id="shclr">入力を消す</button>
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
    const u = root.querySelector('#shru'); if (u) u.innerHTML = unitOptions();
  }
  function draw() { drawList(); drawResult(); }

  function bind(el) {
    root = el;
    const on = (id, k, f) => { const x = el.querySelector(id); x.addEventListener('input', () => { S[k] = x.value; (f || drawResult)(); }); };
    on('#shf', 'find', drawList); on('#shw', 'w'); on('#shy', 'y'); on('#shm', 'm'); on('#shrv', 'rxv');
    el.querySelector('#shru').addEventListener('change', (e) => { S.rxu = e.target.value; drawResult(); });
    el.querySelector('#shrp').addEventListener('change', (e) => { S.rxp = e.target.value; drawResult(); });
    el.querySelector('#shlist').addEventListener('click', (e) => { const b = e.target.closest('[data-yj]'); if (b) { S.yj = b.dataset.yj; draw(); } });
    el.querySelector('#shclr').addEventListener('click', () => {
      Object.assign(S, { w: '', y: '', m: '', rxv: '', rxu: '', rxp: '' });
      for (const id of ['#shw', '#shy', '#shm', '#shrv']) el.querySelector(id).value = '';
      el.querySelector('#shrp').value = '';
      draw();
    });
    draw();
  }

  window.Shouni = { view, bind };
})();
