/* قائمة الانتظار: قرى اتزارت ولسه ما اتفقناش. نفس الحقول والترتيب بالأولوية. */

const WLF = [
  ['village', 'اسم القرية', 'text', 'req'],
  ['area', 'اسم الحي', 'text'],
  ['visit_date', 'تاريخ الزيارة', 'date'],
  ['visited_by', 'مَن قام بالزيارة', 'text'],
  ['guide_name', 'اسم المرشد', 'text'],
  ['guide_phone', 'رقم هاتف المرشد', 'tel', 'ltr'],
  ['priority', 'الأولوية (1 إلى 10)', 'number'],
  ['notes', 'ملاحظات', 'textarea']
];

let WROWS = [];

function buildWlForm() {
  $('#wlfields').innerHTML = WLF.map(([k, label, type, cls]) => {
    if (type === 'textarea') {
      return `<div class="fld full"><label for="wl_${k}">${label}</label><textarea id="wl_${k}" placeholder="ملاحظات عن القرية..."></textarea></div>`;
    }
    const extra = cls === 'ltr' ? ' dir="ltr"' : '';
    const minmax = type === 'number' ? ' min="1" max="10" step="1"' : '';
    if (type === 'date') {
      return `<div class="fld"><label for="wl_${k}">${label}${cls === 'req' ? ' *' : ''}</label>${DatePick.html(k, '', 'wl_' + k)}</div>`;
    }
    return `<div class="fld"><label for="wl_${k}">${label}${cls === 'req' ? ' *' : ''}</label><input id="wl_${k}" type="${type}"${extra}${minmax}></div>`;
  }).join('');
}

function wlVal(r, k) {
  const v = r[k];
  return blank(v) ? '<span class="muted">—</span>' : esc(v);
}

function wlCard(r) {
  const done = !!r.converted_at;
  const ph = x => x ? `<a class="ltr" href="tel:${esc(x)}">${esc(x)}</a>` : '<span class="muted">—</span>';
  return `<article class="wlcard ${done ? 'done' : ''}">
    <div class="wl-h">
      ${r.priority != null ? `<span class="pr">${r.priority}</span>` : ''}
      <b>${esc(r.village)}</b>
      ${done ? `<span class="donebadge">اتحولت${r.well_name ? ' - ' + esc(r.well_name) : ''}</span>` : ''}
    </div>
    <div class="wl-kv">
      <span><small>الحي</small><b>${wlVal(r, 'area')}</b></span>
      <span><small>تاريخ الزيارة</small><b>${r.visit_date ? `<span class="ltr">${esc(fmtDate(r.visit_date))}</span>` : '—'}</b></span>
      <span><small>مَن قام بالزيارة</small><b>${wlVal(r, 'visited_by')}</b></span>
      <span><small>المرشد</small><b>${wlVal(r, 'guide_name')}</b></span>
      <span class="full"><small>هاتف المرشد</small><b>${ph(r.guide_phone)}</b></span>
      ${r.notes ? `<span class="full"><small>ملاحظات</small><b>${esc(r.notes)}</b></span>` : ''}
    </div>
    ${done ? '' : `<div class="wl-foot"><button type="button" class="btn primary" data-start="${esc(r.id)}">بدء العمل</button><button type="button" class="btn" data-delwl="${esc(r.id)}" style="color:#a11">حذف</button></div>`}
  </article>`;
}

function renderWl() {
  $('#wllist').innerHTML = WROWS.map(wlCard).join('');
  $('#wlnone').hidden = WROWS.length > 0;
}

function refreshWaitlist() {
  try {
    WROWS = call('waitlist');
    renderWl();
  } catch (e) { /* لو الشاشة مش متاحة */ }
}

function addWait() {
  if (DatePick.check($('#wlfields'))) { toast('صيغة التاريخ غير صحيحة — اختر التاريخ من التقويم.'); return; }
  const body = {};
  WLF.forEach(([k]) => { body[k] = upText(k, ($('#wl_' + k).value || '').trim()); });
  if (!body.village) { toast('اسم القرية مطلوب.'); return; }
  if (body.priority !== '') {
    const p = parseNum(body.priority);
    if (p === null || p < 1 || p > 10 || p !== Math.floor(p)) { toast('الأولوية رقم من 1 إلى 10.'); return; }
  }
  try {
    call('waitAdd', JSON.stringify(body));
    toast('تمت الإضافة إلى القائمة ✓');
    WLF.forEach(([k]) => { const el = $('#wl_' + k); if (el) el.value = ''; });
    document.querySelectorAll('#wlfields .dp').forEach(el => DatePick.reset(el));
    closeScreen('wlform');
    refreshWaitlist();
  } catch (e) { toast(e.message); }
}

$('#nav-wl').addEventListener('click', () => {
  openScreen('wl');
  refreshWaitlist();
});

$('#wllist').addEventListener('click', e => {
  const del = e.target.closest('[data-delwl]');
  if (del) {
    const rr = WROWS.find(x => String(x.id) === del.dataset.delwl);
    if (!rr) return;
    ask('حذف', 'هيتم حذف صف «' + esc(rr.village || 'قرية') + '» من قائمة الانتظار، وهينتشر الحذف للكمبيوتر في المزامنة الجاية. متأكد؟', 'حذف', function () {
      try {
        call('deleteRow', JSON.stringify({coll: 'waitlist', n: Number(rr.id)}));
        refreshWaitlist();
        toast('تم الحذف — هينتشر مع المزامنة');
      } catch (err) { toast('تعذّر الحذف: ' + (err.message || err)); }
    });
    return;
  }
  const b = e.target.closest('[data-start]');
  if (!b) return;
  const r = WROWS.find(x => String(x.id) === b.dataset.start);
  if (!r) return;
  openForm({village: r.village, area: r.area, notes: r.notes}, r.id);
});

$('#wladd').addEventListener('click', () => openScreen('wlform'));
$('#wlsave').addEventListener('click', addWait);
$('#wlcancel').addEventListener('click', () => closeScreen('wlform'));
$('#wlclose').addEventListener('click', () => closeScreen('wlform'));

buildWlForm();
