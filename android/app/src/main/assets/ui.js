/* أدوات مشتركة بين كل شاشات التطبيق */

const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const bridge = () => (window.AndroidData || null);

/* خانة فاضية؟ null أو فاضي أو النص "null" (نسخ قديمة سجّلت الكلمة نفسها).
   بنستخدمها في كل مكان بيتعرض فيه نص، عشان الكارت يطلع فاضي مش "null". */
const blank = v => v === null || v === undefined
  || String(v).trim() === '' || String(v).trim().toLowerCase() === 'null';
const clean = v => (blank(v) ? '' : v);

/* تاريخ للعرض: 2026-03-01 -> 01/03/2026 (التخزين بيفضل ISO) */
const fmtDate = v => {
  const s = String(v ?? '').trim();
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})(.*)$/);
  return m ? (m[3] + '/' + m[2] + '/' + m[1] + m[4]) : s;
};
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/* نداء الجسر (قراءة أو حفظ). بيرمي الخطأ لو رجع {error}. */
function call(name, arg) {
  const b = bridge();
  if (!b || typeof b[name] !== 'function') throw new Error('غير متاح هنا');
  const raw = arg === undefined ? b[name]() : b[name](arg);
  const j = JSON.parse(raw);
  if (j && j.error) throw new Error(j.error);
  return j;
}

const fmt = v => {
  const n = Math.round(Number(v || 0) * 1e6) / 1e6;
  return n.toLocaleString('en-US', {maximumFractionDigits: 6});
};
const plain = v => String(Math.round(Number(v || 0) * 1e6) / 1e6);

/* رقم للعرض والمزامنة: 170 مش 170.0، واللي فيه كسور يفضل زي ما هو (170.5) */
function numText(v) {
  if (v === null || v === undefined) return '';
  const s = String(v).trim();
  if (s === '' || s.toLowerCase() === 'null') return '';
  const n = Number(s);
  return isFinite(n) ? String(n) : s;
}

/* رقم من أي نص (بيقبل الأرقام العربية والفواصل)، أو null */
function parseNum(t) {
  let s = String(t ?? '').trim();
  if (s === '') return null;
  s = s.replace(/[٠-٩]/g, c => '٠١٢٣٤٥٦٧٨٩'.indexOf(c)).replace(/[۰-۹]/g, c => '۰۱۲۳۴۵۶۷۸۹'.indexOf(c));
  s = s.replace(/[\u200f\u200e\s\u00a0٬,]/g, '').replace(/[٫،]/g, '.');
  return /^(\d+(\.\d*)?|\.\d+)$/.test(s) ? parseFloat(s) : null;
}

function toast(msg) {
  const t = $('#toast');
  t.textContent = msg;
  t.classList.add('on');
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove('on'), 2200);
}

/* قفل سكرول الصفحة ورا أي شاشة مفتوحة */
function syncModal() {
  document.body.classList.toggle('modal', !!document.querySelector('.screen:not([hidden])'));
}
function openScreen(id) { $('#' + id).hidden = false; syncModal(); }
function closeScreen(id) { $('#' + id).hidden = true; syncModal(); }

/* نافذة صغيرة: سؤال أو تأكيد */
function ask(title, body, okText, onOk) {
  $('#asktitle').textContent = title;
  $('#askbody').innerHTML = body;
  $('#askok').textContent = okText || 'حفظ';
  $('#askok').onclick = () => { $('#ask').hidden = true; if (onOk) onOk(); };
  $('#askno').onclick = () => { $('#ask').hidden = true; };
  $('#ask').hidden = false;
}

document.addEventListener('click', e => {
  const cl = e.target.closest('[data-close]');
  if (cl) { closeScreen(cl.dataset.close); return; }
  const soon = e.target.closest('[data-soon]');
  if (soon) { toast(soon.dataset.soon + ' — في المرحلة القادمة'); }
});


/* أسماء الأعلام بتتحول كابيتال وقت الحفظ (عربي مش بيتأثر) */
const UP_KEYS = ['imam', 'village', 'area'];
function upText(k, v) {
  if (UP_KEYS.indexOf(k) < 0) return v;
  return String(v == null ? '' : v).toUpperCase();
}
function upRow(o) {
  const out = Object.assign({}, o);
  UP_KEYS.forEach(k => { if (k in out) out[k] = upText(k, out[k]); });
  return out;
}

/* كابيتال لحظي وانت بتكتب في خانات الأسماء (بتحافظ على مكان المؤشر) */
function bindUpper(scope) {
  const root = scope || document;
  UP_KEYS.forEach(k => {
    root.querySelectorAll('[data-up="' + k + '"], #f_' + k + ', #wl_' + k).forEach(el => {
      if (el.dataset.upBound) return;
      el.dataset.upBound = '1';
      el.addEventListener('input', () => {
        const start = el.selectionStart, end = el.selectionEnd;
        const up = el.value.toUpperCase();
        if (up !== el.value) {
          el.value = up;
          try { el.setSelectionRange(start, end); } catch (e) { /* مش مشكلة */ }
        }
      });
    });
  });
}

/* قراءة الموقع بأي صيغة: عشري «6.1730, 35.7410» أو دقايق وثواني
   «6°10'22.8"N 35°44'27.6"E» أو «6 10 22.8 S 35 44 27.6 E» أو بعلامة سالبة. */
function parseLocOne(s) {
  const t = String(s == null ? '' : s).trim();
  if (!t || t.toLowerCase() === 'null') return null;
  // 1) عشري: رقمين مفصولين بفاصلة أو مسافة
  let m = t.match(/^(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)$/);
  if (m) {
    const la = parseFloat(m[1]), lo = parseFloat(m[2]);
    if (isFinite(la) && isFinite(lo) && Math.abs(la) <= 90 && Math.abs(lo) <= 180) return {lat: la, lng: lo};
    return null;
  }
  // 2) درجة/دقيقة/ثانية مع حرف الاتجاه
  const re = /(-?\d+(?:\.\d+)?)\s*(?:°|deg|d)?\s*(?:(\d+(?:\.\d+)?)\s*(?:'|′|m)?\s*)?(?:(\d+(?:\.\d+)?)\s*(?:"|″|s)?\s*)?([NSEW])/gi;
  const parts = [...t.matchAll(re)];
  if (parts.length < 2) return null;
  const one = x => {
    let v = Math.abs(parseFloat(x[1])) + (parseFloat(x[2] || '0') / 60) + (parseFloat(x[3] || '0') / 3600);
    const h = x[4].toUpperCase();
    if (h === 'S' || h === 'W') v = -v;
    else if (parseFloat(x[1]) < 0) v = -v;   // سالب مع N/E يبقى سالب برضه
    return v;
  };
  const a = one(parts[0]), b = one(parts[1]);
  const la = parts[0][4].toUpperCase() === 'N' || parts[0][4].toUpperCase() === 'S' ? a : b;
  const lo = parts[0][4].toUpperCase() === 'N' || parts[0][4].toUpperCase() === 'S' ? b : a;
  if (Math.abs(la) > 90 || Math.abs(lo) > 180) return null;
  return {lat: la, lng: lo};
}

/* نفس القراءة، وكمان لو الأرقام بفاصلة عشرية (5,05575) بنحوّلها ونجرّب تاني */
function parseLoc(s) {
  const first = parseLocOne(s);
  if (first) return first;
  const raw = String(s == null ? '' : s);
  const fixed = raw.replace(/(\d),(\d)/g, '$1.$2');
  return fixed !== raw ? parseLocOne(fixed) : null;
}

/* الموقع المخزّن بيبقى عشري دايماً: «6.173, 35.741» */
function normLoc(v) {
  const p = parseLoc(v);
  if (!p) return null;
  const n = x => {
    const r = Math.round(x * 1e6) / 1e6;
    return String(r);
  };
  return n(p.lat) + ', ' + n(p.lng);
}
