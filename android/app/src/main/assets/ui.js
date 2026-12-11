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

/* عشرية -> درجة/دقيقة/ثانية للعرض بس (التخزين بيفضل عشري).
   مثال: -4.891124, 35.86866 -> 4°53'28.0"S 35°52'07.2"E
   بنقرّب للثانية العشرية، ولو وصلت 60 بننقل للدقيقة (ومنين للدرجة). */
function toDms(lat, lng) {
  if (!isFinite(lat) || !isFinite(lng)) return '';
  const one = (v, pos, neg) => {
    const sign = v < 0 ? neg : pos;
    let a = Math.abs(v);
    let d = Math.floor(a);
    let rem = (a - d) * 60;
    let m = Math.floor(rem);
    let s = Math.round((rem - m) * 60 * 10) / 10;
    if (s >= 60) { s -= 60; m += 1; }
    if (m >= 60) { m -= 60; d += 1; }
    return d + '\u00b0' + String(m).padStart(2, '0') + "'" + String(s.toFixed(1)).padStart(4, '0') + '"' + sign;
  };
  return one(lat, 'N', 'S') + ' ' + one(lng, 'E', 'W');
}
/* الإحداثيات من نص الخانة، لو كانت رقمية أو درجة/دقيقة/ثانية */
function dmsText(v) {
  const p = (typeof dms === 'function') ? dms(v) : null;
  return p ? toDms(p.lat, p.lng) : '';
}

/* أسماء الأعلام بتتحول كابيتال وقت الحفظ (عربي مش بيتأثر) */
const UP_KEYS = ['imam', 'village', 'area', 'well_name', 'visited_by', 'guide_name'];
function upText(k, v) {
  if (UP_KEYS.indexOf(k) < 0) return v;
  return String(v == null ? '' : v).toUpperCase();
}
function upRow(o) {
  const out = Object.assign({}, o);
  UP_KEYS.forEach(k => { if (k in out) out[k] = upText(k, out[k]); });
  return out;
}
