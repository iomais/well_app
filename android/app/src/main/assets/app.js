/* صفحة الآبار: البيانات من قاعدة SQLite المحلية عن طريق الجسر (AndroidData). */

const SLABEL = {ok: 'مفتوح', dr: 'قيد الحفر', no: 'لم يبدأ', bad: 'عاطل'};
/* الحالة المعروضة: المفتوح اللي عليه عاطل بيظهر عاطل. الإحصائيات والفلاتر بالتواريخ */
const effStatus = r => (status(r) === 'ok' && Number(r.broken)) ? 'bad' : status(r);
const status = r => r.open_date ? 'ok' : (r.start_date ? 'dr' : 'no');
const SEARCH_KEYS = ['well_name', 'well_no', 'village', 'area', 'imam', 'imam_phone', 'deputy_phone', 'mayor_phone', 'cycle', 'notes'];

/* نفس ترتيب حقول الفورم في الموقع */
const FIELDS = [
  ['imam', 'اسم الإمام', 'text'],
  ['village', 'اسم القرية', 'text'],
  ['area', 'اسم الحي', 'text'],
  ['well_name', 'اسم البئر', 'text'],
  ['well_no', 'رقم البئر', 'text', 'ltr'],
  ['imam_phone', 'رقم هاتف الإمام', 'tel', 'ltr'],
  ['location', 'موقع البئر', 'text', 'ltr'],
  ['cycle', 'دورة المرور', 'text'],
  ['start_date', 'تاريخ الحفر', 'date', 'ltr'],
  ['open_date', 'تاريخ الافتتاح', 'date', 'ltr'],
  ['depth', 'العمق', 'number'],
  ['last_visit', 'تاريخ آخر مرور', 'date', 'ltr'],
  ['deputy_phone', 'رقم النائب', 'tel', 'ltr'],
  ['mayor_phone', 'رقم العمدة', 'tel', 'ltr'],
  ['notes', 'ملاحظات', 'textarea']
];

let rows = [];
let editId = null;
let waitId = null;

async function loadWells() {
  try {
    if (bridge() && typeof bridge().wells === 'function') return call('wells');
  } catch (e) { /* الجسر مش موجود: بنكمّل بالبديل */ }
  try {
    const r = await fetch('wells.json');
    if (r.ok) return await r.json();
  } catch (e) { /* مفيش نت */ }
  return [];
}

/* وقت تعديل التليفون لكل خانة، عشان المزامنة تعرف مين الأحدث */
const EDIT_STAMP = 'wells.editstamp';
function markEdit(coll, id, field) {
  let m = {};
  try { m = JSON.parse(localStorage.getItem(EDIT_STAMP) || '{}') || {}; } catch (e) { m = {}; }
  m[coll + ':' + id + ':' + field] = new Date().toISOString().slice(0, 19);
  try { localStorage.setItem(EDIT_STAMP, JSON.stringify(m)); } catch (e) { /* مش مشكلة */ }
}

/* ---------- الكروت ---------- */

function dms(s) { // 4°53'28.1"S 35°52'07.2"E  أو  -4.891124, 35.86866  -> {lat,lng}
  let t = String(s == null ? '' : s).trim();
  if (!t || t.toLowerCase() === 'null') return null;
  const m = [...t.matchAll(/(\d+(?:\.\d+)?)°\s*(?:(\d+(?:\.\d+)?)'\s*)?(?:(\d+(?:\.\d+)?)"\s*)?([NSEW])/gi)];
  if (m.length >= 2) {
    const c = x => { const v = (+x[1]) + (+(x[2] || 0)) / 60 + (+(x[3] || 0)) / 3600; return 'SW'.includes(x[4].toUpperCase()) ? -v : v; };
    return {lat: c(m[0]), lng: c(m[1])};
  }
  const d = t.match(/^(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$/);
  if (d) {
    const la = parseFloat(d[1]), lo = parseFloat(d[2]);
    if (Math.abs(la) <= 90 && Math.abs(lo) <= 180) return {lat: la, lng: lo};
  }
  return null;
}

/* صيغة موحّدة للموقع في كل حاجة: رقم عشري «-4.891124, 35.86866» */
function locText(v) {
  const p = dms(v);
  if (!p) return String(v == null ? '' : v).trim();
  const n = x => String(Math.round(x * 1e6) / 1e6);
  return n(p.lat) + ', ' + n(p.lng);
}

function locCell(r) {
  const v = r.location;
  if (blank(v)) return '<span class="muted">—</span>';
  const p = dms(v);
  if (p) return `<a class="ltr" href="https://www.google.com/maps?q=${p.lat},${p.lng}">${esc(locText(v))}</a>`;
  if (/^https?:\/\//i.test(String(v).trim())) return `<a class="ltr" href="${esc(String(v).trim())}">${esc(v)}</a>`;
  return `<b>${esc(v)}</b>`;
}

function cell(r, k) {
  const v = upText(k, r[k]);
  if (blank(v)) return '<span class="muted">—</span>';
  if (k === 'imam_phone') return `<a class="ltr" href="tel:${esc(v)}">${esc(v)}</a>`;
  if (k === 'start_date' || k === 'open_date' || k === 'last_visit') return `<b class="ltr">${esc(fmtDate(v))}</b>`;
  if (k === 'well_no') return `<b class="ltr">${esc(v)}</b>`;
  if (k === 'depth') return `<b class="ltr">${esc(numText(v))} م</b>`;
  return `<b>${esc(v)}</b>`;
}

const PENCIL = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>';

function card(r) {
  const st = effStatus(r);
  const no = String(r.well_no ?? '').trim();
  return `<article class="card">
    <div class="ch">
      <h2 class="cn">${blank(r.well_name) ? '(بدون اسم)' : esc(r.well_name)}${no ? ` <span class="wno ltr">${esc(no)}</span>` : ''}</h2>
      ${(st === 'ok' || st === 'bad')
        ? `<button type="button" class="badge b-${st}" data-broken="${esc(r.id)}">${SLABEL[st]}</button>`
        : `<span class="badge b-${st}">${SLABEL[st]}</span>`}
      <button type="button" class="btn edit" data-edit="${esc(r.id)}">${PENCIL}<span>تعديل</span></button>
    </div>
    <div class="kv">
      <div class="pair">
        <span class="pv"><small>القرية</small>${cell(r, 'village')}</span>
        <span class="pv"><small>الحي</small>${cell(r, 'area')}</span>
      </div>
      <div><small>الإمام</small>${cell(r, 'imam')}</div>
      <div><small>رقم الإمام</small>${cell(r, 'imam_phone')}</div>
      <div><small>تاريخ الافتتاح</small>${cell(r, 'open_date')}</div>
      <div class="loc"><small>الموقع</small>${locCell(r)}</div>
    </div>
  </article>`;
}

/* ---------- القايمة ---------- */

function fillVillages() {
  const vs = [...new Set(rows.map(r => String(r.village ?? '').trim()).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'ar'));
  const cur = $('#vg').value;
  $('#vg').innerHTML = '<option value="">جميع القرى</option>' + vs.map(v => `<option value="${esc(v)}">${esc(v)}</option>`).join('');
  $('#vg').value = vs.includes(cur) ? cur : '';
}

function render() {
  const q = $('#q').value.trim().toLowerCase();
  const vg = $('#vg').value;
  const st = $('#st').value;
  const list = rows.filter(r =>
    (!st || status(r) === st) &&
    (!vg || String(r.village ?? '').trim() === vg) &&
    (!q || SEARCH_KEYS.some(k => String(r[k] ?? '').toLowerCase().includes(q)))
  );
  $('#list').innerHTML = list.map(card).join('');
  $('#none').hidden = list.length > 0;
}

/* ---------- الفورم ---------- */

function openForm(row, fromWaitId) {
  editId = row && row.id ? row.id : null;
  waitId = fromWaitId || null;
  $('#ftitle').textContent = row ? 'تعديل بئر' : 'إضافة بئر';
  $('#fsub').textContent = editId
    ? `${row.well_name || '(بدون اسم)'}${row.well_no ? ' — رقم ' + row.well_no : ''}`
    : (waitId ? `من قائمة الانتظار${row && row.village ? ' — ' + row.village : ''}` : 'بئر جديد');
  $('#fields').innerHTML = FIELDS.map(([key, label, type, cls]) => {
    const raw = row && !blank(row[key]) ? row[key] : '';
    const v = esc(type === 'number' ? numText(raw) : raw);
    const extra = cls === 'ltr' ? ' dir="ltr"' : '';
    // منتقي التاريخ بتاعنا: بيعرض dd/mm/yyyy، والقيمة المخزنة تفضل ISO (أي نص قديم بيظهر زي ما هو)
    if (type === 'date') {
      return `<div class="fld"><label for="f_${key}">${label}</label>${DatePick.html(key, row && !blank(row[key]) ? row[key] : '', 'f_' + key)}</div>`;
    }
    if (type === 'textarea') {
      return `<div class="fld full"><label for="f_${key}">${label}</label><textarea id="f_${key}" name="${key}" placeholder="ملاحظات عن البئر...">${v}</textarea></div>`;
    }
    return `<div class="fld"><label for="f_${key}">${label}</label><input id="f_${key}" name="${key}" type="${type}" value="${v}"${extra}></div>`;
  }).join('');
  bindUpper($('#form'));
  const del = $('#fdel');
  if (del) del.hidden = !editId;      // الحذف للبئر الموجود بس
  $('#form').hidden = false;
  syncModal();
  $('.sbody').scrollTop = 0;
}

function closeForm() {
  $('#form').hidden = true;
  syncModal();
  editId = null;
  waitId = null;
}

function collect() {
  const o = {};
  FIELDS.forEach(([key, , type]) => {
    let v = upText(key, ($('#f_' + key).value || '').trim());
    if (type === 'number') v = numText(v);
    if (key === 'location') { const n = normLoc(v); if (n) v = n; }
    o[key] = v;
  });
  if (editId) o.id = editId;
  return o;
}

async function saveForm() {
  if (DatePick.check($('#form'))) { toast('صيغة التاريخ غير صحيحة — اختر التاريخ من التقويم.'); return; }
  const data = collect();
  if (!bridge() || typeof bridge().save !== 'function') {
    toast('الحفظ غير متاح هنا');
    return;
  }
  $('#fsave').disabled = true;
  const wasNew = !editId;
  const pendingWait = waitId;
  try {
    const saved = call('save', JSON.stringify(data));
    const i = rows.findIndex(r => String(r.id) === String(saved.id));
    const prevBroken = i >= 0 ? Number(rows[i].broken) || 0 : 0;
    if (i >= 0) rows[i] = saved; else rows.push(saved);
    // البئر اللي بقى مش مفتوح (مفيش تاريخ افتتاح) مالوش «عاطل»: العلم بيتشال مع التواريخ
    if (!String(saved.open_date || '').trim() && prevBroken) {
      try {
        checkBridge(call('syncSet', JSON.stringify({wells: [{n: Number(saved.id), broken: 0}]})), 'مسح عاطل');
        saved.broken = 0;
        markEdit('wells', saved.id, 'broken');
      } catch (e) { /* المزامنة الجاية هتظبطه من الكمبيوتر */ }
    }
    rows.sort((a, b2) => (Number(a.id) || 0) - (Number(b2.id) || 0));
    $('#form').hidden = true;
    syncModal();
    editId = null;
    waitId = null;
    fillVillages();
    render();
    if (wasNew && pendingWait) {
      try {
        call('waitConvert', JSON.stringify({id: pendingWait, well_id: saved.id}));
        if (typeof refreshWaitlist === 'function') refreshWaitlist();
        toast('تم الحفظ ✓ وتحويله من قائمة الانتظار');
      } catch (e) {
        toast('تم الحفظ ✓ لكن لم يتم تحديث قائمة الانتظار');
      }
    } else {
      toast('تم الحفظ ✓');
    }
    const el = document.querySelector(`[data-edit="${saved.id}"]`);
    const c = el ? el.closest('.card') : null;
    if (c) {
      c.scrollIntoView({block: 'center'});
      c.classList.add('flash');
      setTimeout(() => c.classList.remove('flash'), 1400);
    }
  } catch (e) {
    toast('حدث خطأ في الحفظ');
  } finally {
    $('#fsave').disabled = false;
  }
}


/* ---------- الطباعة ---------- */
function printRows() {
  const q = $('#q').value.trim().toLowerCase();
  const vg = $('#vg').value;
  const st = $('#st').value;
  return rows.filter(r =>
    (!st || status(r) === st) &&
    (!vg || String(r.village ?? '').trim() === vg) &&
    (!q || SEARCH_KEYS.some(k => String(r[k] ?? '').toLowerCase().includes(q)))
  );
}

const P_HEADS = ['م', 'اسم البئر', 'رقم البئر', 'اسم القرية', 'اسم الحي', 'اسم الإمام', 'رقم الإمام', 'موقع البئر'];
const P_BASE = [9, 9, 9, 9, 9, 9, 9, 7];           /* حجم الخط الأساسي لكل عمود */
const P_W = 200 * 96 / 25.4;                       /* عرض منطقة الطباعة: 200 مم */
const P_MIN = 4;                                   /* أصغر حجم خط مسموح */
function pMeasure() {
  const cv = document.createElement('canvas'), ctx = cv.getContext('2d');
  return (t, pt, bold) => { ctx.font = (bold ? '700 ' : '') + pt + 'pt "Segoe UI",Tahoma,Arial,sans-serif'; return ctx.measureText(t).width; };
}
/* نسب عرض الأعمدة: بعرض المحتوى الطبيعي، والأعمدة الواسعة بس هي اللي تتقلّص عند الحاجة */
function pShares(nat, mins) {
  let w = nat.slice();
  for (let it = 0; it < 8; it++) {
    const sum = w.reduce((a, b) => a + b, 0);
    if (sum <= P_W) break;
    const slack = w.map((x, i) => Math.max(0, x - mins[i]));
    const tot = slack.reduce((a, b) => a + b, 0);
    if (tot <= 0) break;
    const over = Math.min(1, (sum - P_W) / tot);
    w = w.map((x, i) => x - slack[i] * over);
  }
  const sum = w.reduce((a, b) => a + b, 0);
  return w.map(x => Math.round(x / sum * 10000) / 100);
}
/* يصغّر خط النص بالقدر اللي يخليه يدخل في عرض الخلية، من غير ما يزيد ارتفاع السطر */
function pFit(measure, text, base, avail) {
  const w0 = measure(text, base);
  if (w0 <= avail) return { size: base, clip: false };
  let s = Math.max(P_MIN, base * avail / w0);
  while (s > P_MIN && measure(text, s) > avail) s = Math.max(P_MIN, s - 0.1);
  return { size: Math.round(s * 100) / 100, clip: measure(text, s) > avail };
}
function printHTML(list) {
  const d = new Date(), p = x => String(x).padStart(2, '0');
  const date = p(d.getDate()) + '/' + p(d.getMonth() + 1) + '/' + d.getFullYear();
  const isAr = v => /[\u0600-\u06FF]/.test(String(v || ''));
  const measure = pMeasure();
  const txt = v => { const t = String(v == null ? '' : v).trim(); return t || '—'; };
  const cells = list.map((r, i) => [String(i + 1), txt(r.well_name), txt(r.well_no), txt(r.village), txt(r.area), txt(r.imam), txt(r.imam_phone), txt(locText(r.location))]);
  const mins = P_HEADS.map(h => measure(h, 9, true) + 14);
  const nat = mins.map((m, ci) => cells.reduce((w, c) => c[ci] === '—' ? w : Math.max(w, measure(c[ci], P_BASE[ci]) + 14), m));
  const shares = pShares(nat, mins), avail = shares.map(s => s / 100 * P_W - 14);
  const td = (t, ci) => {
    const ar = isAr(t), dir = t === '—' ? 'auto' : (ar ? 'rtl' : 'ltr'), al = t === '—' ? 'c' : (ar ? 'ar' : 'en');
    const f = pFit(measure, t, P_BASE[ci], avail[ci]);
    return '<td class="' + al + (f.clip ? ' clip' : '') + '" dir="' + dir + '" style="font-size:' + f.size + 'pt">' + esc(t) + '</td>';
  };
  const body = cells.map(c => '<tr>' + c.map((t, ci) => td(t, ci)).join('') + '</tr>').join('');
  const heads = P_HEADS.map((h, ci) => '<th style="font-size:' + pFit(measure, h, 9, avail[ci]).size + 'pt">' + h + '</th>').join('');
  return '<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>آبار مؤسسة أمة واحدة</title><style>'
    + '@page{size:A4 portrait;margin:6mm 5mm}'
    + '*{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}'
    + 'body{font-family:"Segoe UI",Tahoma,Arial,sans-serif;color:#111;background:#fff;margin:0}'
    + '.phead{text-align:center;margin:0 0 1.2mm}'
    + 'h1{font-size:12.5pt;margin:0;color:#0F6B57;font-weight:700}'
    + '.sub{font-size:8.5pt;color:#0F6B57;margin:0.3mm 0 0;font-weight:600}'
    + '.pmeta{display:flex;justify-content:space-between;font-size:7.5pt;color:#333;margin:0.8mm 0 0;padding-bottom:0.6mm;border-bottom:1.2px solid #0F6B57}'
    + 'table{width:100%;border-collapse:collapse;font-size:9pt;table-layout:fixed}'
    + 'th,td{border:1px solid #b9c4c0;padding:1px 5px;vertical-align:middle;line-height:1.15;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'
    + 'thead th{background:#0F6B57;color:#fff;font-weight:700;text-align:center;border-color:#0F6B57}'
    + 'tbody tr:nth-child(even) td{background:#f1f6f4}'
    + 'tbody tr{break-inside:avoid;page-break-inside:avoid}'
    + 'td.ar{text-align:right;direction:rtl}'
    + 'td.en{text-align:left;direction:ltr}'
    + 'td.c{text-align:center}'
    + '.clip{text-overflow:ellipsis}'
    + '</style></head><body>'
    + '<div class="phead"><h1>آبار مؤسسة أمة واحدة</h1><div class="sub">كوندوا، دودوما</div>'
    + '<div class="pmeta"><span>التاريخ: ' + date + '</span><span>عدد الآبار: ' + list.length + '</span></div></div>'
    + '<table><colgroup>' + shares.map(s => '<col style="width:' + s + '%">').join('') + '</colgroup><thead><tr>' + heads + '</tr></thead>'
    + '<tbody>' + body + '</tbody></table></body></html>';
}

function printFiltered() {
  const list = printRows();
  if (!list.length) { alert('لا توجد بيانات للطباعة'); return; }
  const html = printHTML(list);
  /* على الأندرويد: الطباعة بنافذة النظام عن طريق الجسر. في المتصفح: نافذة الطباعة العادية. */
  try {
    const b = bridge();
    if (b && typeof b.printHtml === 'function') { b.printHtml(html); return; }
  } catch (e) { /* مفيش جسر */ }
  const old = document.getElementById('pframe');
  if (old) old.remove();
  const f = document.createElement('iframe');
  f.id = 'pframe';
  f.setAttribute('aria-hidden', 'true');
  f.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden';
  document.body.appendChild(f);
  const d = f.contentWindow.document;
  d.open(); d.write(html); d.close();
  setTimeout(() => { try { f.contentWindow.focus(); f.contentWindow.print(); } catch (e) {} }, 400);
}

document.addEventListener('DOMContentLoaded', () => {
  const b = document.getElementById('nav-print');
  if (b) b.addEventListener('click', printFiltered);
});

/* ---------- أحداث ---------- */

document.addEventListener('click', e => {
  const ed = e.target.closest('[data-edit]');
  if (ed) {
    const row = rows.find(r => String(r.id) === ed.dataset.edit);
    if (row) openForm(row);
    return;
  }
  const br = e.target.closest('[data-broken]');
  if (br) { toggleBroken(br.dataset.broken); return; }
});

/* تبديل عاطل/مفتوح من الشيب نفسه: بيتحفظ في القاعدة ويتزامن زي أي خانة */
async function toggleBroken(id) {
  const row = rows.find(r => String(r.id) === String(id));
  if (!row) return;
  const v = Number(row.broken) ? 0 : 1;
  try {
    checkBridge(call('syncSet', JSON.stringify({wells: [{n: Number(id), broken: v}]})), 'تغيير حالة البئر');
    markEdit('wells', id, 'broken');   // وقت الدوسة، عشان المزامنة تعرف مين الأحدث
    await loadWells().then(d => { rows = (d || []).map(cleanRow); fillVillages(); render(); });
    toast(v ? 'البئر بقى عاطل' : 'البئر رجع مفتوح');
  } catch (err) {
    toast('لم يتم التغيير: ' + (err && err.message ? err.message : err));
  }
}

$('#q').addEventListener('input', render);
$('#vg').addEventListener('change', render);
$('#st').addEventListener('change', render);
$('#add').addEventListener('click', () => openForm(null));
$('#fsave').addEventListener('click', saveForm);
$('#fdel').addEventListener('click', delWell);
$('#fcancel').addEventListener('click', closeForm);
$('#fclose').addEventListener('click', closeForm);

/* حذف البئر: بيتشال من التليفون، والحذف بينتشر للكمبيوتر في المزامنة الجاية */
function delWell() {
  if (!editId) return;
  const r = rows.find(x => String(x.id) === String(editId)) || {};
  const name = r.well_no ? 'بئر ' + r.well_no + (r.well_name ? ' — ' + r.well_name : '') : (r.well_name || 'البئر');
  ask('حذف', 'هيتم حذف ' + esc(name) + ' من التليفون، وهينتشر الحذف للكمبيوتر في المزامنة الجاية. متأكد؟', 'حذف', function () {
    try {
      call('deleteRow', JSON.stringify({coll: 'wells', n: editId}));
      rows = rows.filter(x => String(x.id) !== String(editId));
      closeForm();
      fillVillages();
      render();
      toast('تم الحذف — هينتشر مع المزامنة');
    } catch (e) {
      toast('تعذّر الحذف: ' + (e.message || e));
    }
  });
}

/* بنضّف أي خانة فيها النص "null" (من نسخ قديمة) قبل العرض */
const cleanRow = r => { const o = Object.assign({}, r); for (const k in o) o[k] = clean(o[k]); return o; };

loadWells().then(d => { rows = (d || []).map(cleanRow); fillVillages(); render(); });
