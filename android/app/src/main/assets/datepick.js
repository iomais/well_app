/* منتقي تاريخ موحّد للموقع والتطبيق.
   الخانة بتعرض dd/mm/yyyy من الشمال لليمين على كل الأجهزة، والقيمة المخزنة تفضل ISO (yyyy-mm-dd).
   الاستخدام: DatePick.html(name, isoValue, id) جوّه النموذج، والقيمة بتتقرأ من الـinput المخفي. */
const DatePick = (function () {
  const MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'];
  const DAYS = ['السبت', 'الأحد', 'الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة'];
  const DAYS_S = ['س', 'ح', 'ن', 'ث', 'ر', 'خ', 'ج'];   /* أحرف مختصرة عشان تناسب أي عرض */
  const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;
  const ICON = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M8 3v4M16 3v4M3 11h18"/></svg>';
  const pad = n => (n < 10 ? '0' + n : String(n));
  const isoOf = (y, m, d) => y + '-' + pad(m) + '-' + pad(d);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const txt = v => String(v == null ? '' : v).trim();

  /* ISO -> 17/12/2026 ؛ أي نص قديم مش ISO بيظهر زي ما هو عشان ما يضيعش */
  function display(v) {
    const m = txt(v).match(ISO);
    return m ? m[3] + '/' + m[2] + '/' + m[1] : txt(v);
  }
  function isISO(v) { return ISO.test(txt(v)); }

  function html(name, value, id) {
    const v = txt(value);
    return '<span class="dp" data-val="' + esc(v) + '" data-orig="' + esc(v) + '">'
      + '<span class="dp-i">'
      + '<input type="hidden" name="' + esc(name) + '"' + (id ? ' id="' + esc(id) + '"' : '') + ' value="' + esc(v) + '">'
      + '<input class="dp-t" type="text" readonly dir="ltr" autocomplete="off" placeholder="يوم/شهر/سنة" value="' + esc(display(v)) + '">'
      + '<span class="dp-b" role="button" tabindex="-1" aria-label="اختيار تاريخ">' + ICON + '</span>'
      + '</span>'
      + '<span class="dp-p" hidden></span>'
      + '</span>';
  }

  function hidden(el) { return el.querySelector('input[type=hidden]'); }
  function value(el) { return el ? txt(el.getAttribute('data-val')) : ''; }

  function setValue(el, iso) {
    const v = txt(iso);
    el.setAttribute('data-val', v);
    const h = hidden(el);
    if (h) h.value = v;
    const t = el.querySelector('.dp-t');
    if (t) t.value = display(v);
  }

  function render(el) {
    const p = el.querySelector('.dp-p');
    if (!p) return;
    const view = txt(el.getAttribute('data-view') || '').split('-');
    const y = Number(view[0]), m = Number(view[1]);
    const first = new Date(y, m - 1, 1);
    const off = (first.getDay() + 1) % 7;              /* الأسبوع يبدأ بالسبت */
    const start = new Date(y, m - 1, 1 - off);
    const sel = value(el);
    const now = new Date();
    const todayISO = isoOf(now.getFullYear(), now.getMonth() + 1, now.getDate());
    const box = el.querySelector('.dp-t');
    const wide = !!box && box.clientWidth >= 300;   /* عرض كفاية لأسماء الأيام كاملة */
    let cells = '';
    for (let i = 0; i < 42; i++) {
      const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
      const iso = isoOf(d.getFullYear(), d.getMonth() + 1, d.getDate());
      let cls = 'dp-d';
      if (d.getMonth() !== m - 1) cls += ' out';
      if (iso === sel) cls += ' sel';
      if (iso === todayISO) cls += ' now';
      cells += '<span class="' + cls + '" role="button" data-d="' + iso + '">' + d.getDate() + '</span>';
    }
    p.innerHTML = '<span class="dp-h"><span class="dp-n" role="button" data-nav="-1">›</span><b>' + MONTHS[m - 1] + ' ' + y
      + '</b><span class="dp-n" role="button" data-nav="1">‹</span></span>'
      + '<span class="dp-g dp-w">' + (wide ? DAYS : DAYS_S).map((d, i) => '<span title="' + DAYS[i] + '">' + d + '</span>').join('') + '</span>'
      + '<span class="dp-g dp-days">' + cells + '</span>'
      + '<span class="dp-f"><span class="dp-c" role="button">مسح التاريخ</span></span>';
  }

  function viewFromValue(el) {
    const v = value(el);
    const now = new Date();
    if (isISO(v)) {
      const m = v.match(ISO);
      return Number(m[1]) + '-' + Number(m[2]);
    }
    return now.getFullYear() + '-' + (now.getMonth() + 1);
  }

  function open(el) {
    closeAll(el);
    el.setAttribute('data-view', viewFromValue(el));
    render(el);
    const p = el.querySelector('.dp-p');
    if (p) p.hidden = false;
  }
  function close(el) {
    const p = el && el.querySelector('.dp-p');
    if (p) p.hidden = true;
  }
  function closeAll(except) {
    document.querySelectorAll('.dp').forEach(el => { if (el !== except) close(el); });
  }
  function toggle(el) {
    const p = el.querySelector('.dp-p');
    if (p && !p.hidden) close(el); else open(el);
  }
  function shift(el, delta) {
    const view = txt(el.getAttribute('data-view') || '').split('-');
    let y = Number(view[0]), m = Number(view[1]) + delta;
    if (m < 1) { m = 12; y--; }
    if (m > 12) { m = 1; y++; }
    el.setAttribute('data-view', y + '-' + m);
    render(el);
  }

  function reset(el) {
    if (!el) return;
    setValue(el, '');
    el.setAttribute('data-orig', '');
    close(el);
  }

  /* قيمة صالحة: فاضية، أو ISO، أو نص قديم زي ما هو (مايتغيّرش لوحده) */
  function ok(el) {
    const v = value(el);
    return !v || isISO(v) || v === txt(el.getAttribute('data-orig'));
  }
  function check(root) {
    const list = (root || document).querySelectorAll('.dp');
    for (let i = 0; i < list.length; i++) if (!ok(list[i])) return list[i];
    return null;
  }

  document.addEventListener('click', function (e) {
    const t = e.target;
    if (!t || !t.closest) return;
    const day = t.closest('.dp-d');
    if (day) {
      const el = day.closest('.dp');
      setValue(el, day.getAttribute('data-d'));
      close(el);
      e.preventDefault();
      return;
    }
    const nav = t.closest('.dp-n');
    if (nav) { shift(nav.closest('.dp'), Number(nav.getAttribute('data-nav'))); e.preventDefault(); return; }
    if (t.closest('.dp-c')) { const el = t.closest('.dp'); setValue(el, ''); close(el); e.preventDefault(); return; }
    const trig = t.closest('.dp-t') || t.closest('.dp-b');
    if (trig) { toggle(trig.closest('.dp')); e.preventDefault(); return; }
    if (t.closest('.dp-p')) return;
    closeAll();
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') closeAll();
  });

  return {html: html, value: value, ok: ok, check: check, display: display, isISO: isISO, open: open, close: close, reset: reset};
})();
