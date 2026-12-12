/* المخزن: نفس الأربع تبويبات اللي في الموقع، على القاعدة المحلية. */

const SRC_STORE = 'من المخزن';
const SRC_VILLAGE = 'مساهمة أهل القرية';

let INV = null;
let pmMode = 'full';
let selWell = null;
let selIssue = 0;

const wlLabel = w => w && (w.id || w.well_name || w.village)
  ? `${w.well_no ? 'رقم ' + w.well_no + ' - ' : ''}${w.well_name || '(بدون اسم)'}${w.village ? ' - ' + w.village : ''}`
  : '(بدون اسم)';

function loadInv() {
  INV = call('inv');
  renderInv();
}

function renderInv() {
  renderStock();
  buildPItems();
  pTotal();
  renderPurch();
  buildIssueRows();
  renderWells();
  issueCost();
  renderReport();
}

/* ---------- 1. المخزن والرصيد ---------- */

function renderStock() {
  $('#isum').textContent = `المخزن الحالي يكفي لتجهيز (${INV.enough_all}) بئر مكتمل`;
  $('#istock').innerHTML = INV.items.map(it => `<article class="icard">
    <div class="ic-h"><b>${esc(it.name_ar)}</b><span class="unit">${esc(it.unit)}</span></div>
    <div class="ic-en">${esc(it.name_en || '')}</div>
    <div class="ic-grid">
      <span><small>الكمية للبئر</small><b class="ltr">${fmt(it.qty_per_well)}</b></span>
      <span><small>سعر الوحدة</small><b class="ltr">${fmt(it.price)}</b></span>
      <span><small>الرصيد الحالي</small><b class="ltr">${fmt(it.stock)}</b></span>
      <span><small>يكفي لعدد</small><b>${it.enough}</b></span>
    </div>
    <div class="ic-foot"><button type="button" class="btn tiny" data-price="${it.id}">تعديل السعر</button><button type="button" class="btn tiny" data-delinv="${it.id}" style="color:#a11">حذف الصنف</button></div>
  </article>`).join('');
}

function editPrice(id) {
  const it = INV.items.find(x => String(x.id) === String(id));
  if (!it) return;
  ask('تعديل سعر صنف',
    `<p>الصنف: <b>${esc(it.name_ar)}</b></p>
     <div class="fld"><label for="np">السعر (TZS)</label><input id="np" dir="ltr" inputmode="decimal" value="${plain(it.price)}"></div>`,
    'حفظ السعر',
    () => {
      const v = parseNum($('#np').value);
      if (v === null) { toast('أدخل رقماً صحيحاً للسعر.'); return; }
      try {
        call('invPrice', JSON.stringify({id: it.id, price: v}));
        toast('تم حفظ السعر ✓');
        loadInv();
      } catch (e) { toast(e.message); }
    });
}

/* ---------- 2. الشراء ---------- */

function setPmode(m) {
  pmMode = m;
  $$('#pseg .segbtn').forEach(b => b.classList.toggle('on', b.dataset.m === m));
  $('#pcountwrap').hidden = m === 'partial';
  $('#pitems').hidden = m !== 'partial';
  pTotal();
}

function buildPItems() {
  $('#pitems').innerHTML = INV.items.map(it => `<article class="iline" data-pid="${it.id}">
    <div class="il-h"><b>${esc(it.name_ar)}</b><small>${esc(it.unit)} · ${fmt(it.price)} TZS</small></div>
    <div class="il-row"><input class="q" dir="ltr" inputmode="decimal" value="0"></div>
  </article>`).join('');
}

function pTotal() {
  let total = 0;
  if (pmMode === 'partial') {
    for (const inp of $$('#pitems input.q')) {
      const it = INV.items.find(x => String(x.id) === inp.closest('[data-pid]').dataset.pid);
      const q = parseNum(inp.value) || 0;
      total += q * (it ? it.price : 0);
    }
  } else {
    const c = parseNum($('#pcount').value) || 0;
    total = INV.items.reduce((a, it) => a + it.qty_per_well * it.price, 0) * c;
  }
  $('#ptotal').textContent = fmt(total);
}

function renderPurch() {
  $('#purch').innerHTML = INV.purchases.map(p => {
    const part = p.kind === 'partial';
    const det = part
      ? p.items.map(x => `${x.name_ar} (${fmt(x.qty)} ${x.unit})`).join('، ')
      : 'كل أصناف الطقم';
    return `<article class="icard">
      <div class="ic-h"><b>${part ? 'أصناف ناقصة' : 'أطقم كاملة' + (p.wells_count ? ' — ' + fmt(p.wells_count) + ' بئر' : '')}</b><span class="unit ltr">${esc(fmtDate(p.date))}</span></div>
      <div class="ic-en rtl">${esc(det || '—')}</div>
      <div class="ic-grid">
        <span><small>المورد</small><b>${esc(p.supplier || '—')}</b></span>
        <span><small>التكلفة (TZS)</small><b class="ltr">${fmt(p.total_cost)}</b></span>
        ${p.note ? `<span class="full"><small>ملاحظة</small><b>${esc(p.note)}</b></span>` : ''}
      </div>
    </article>`;
  }).join('') || '<div class="empty">لا توجد مشتريات بعد.</div>';
}

function doPurchase() {
  const body = {mode: pmMode, supplier: $('#psup').value, note: $('#pnote').value};
  if (pmMode === 'partial') {
    body.items = {};
    for (const inp of $$('#pitems input.q')) {
      const t = inp.value.trim();
      if (t === '') continue;
      const v = parseNum(t);
      if (v === null) { toast('الكمية غير صحيحة'); return; }
      if (v <= 0) continue;
      body.items[inp.closest('[data-pid]').dataset.pid] = v;
    }
  } else {
    const c = parseNum($('#pcount').value);
    if (c === null || c < 1 || c !== Math.floor(c)) { toast('أدخل عدداً صحيحاً للآبار (1 أو أكثر).'); return; }
    body.count = c;
  }
  try {
    call('invPurchase', JSON.stringify(body));
    toast(pmMode === 'partial' ? 'تمت إضافة الأصناف إلى المخزن ✓' : 'تمت إضافة خامات الأطقم إلى المخزن ✓');
    $('#psup').value = '';
    $('#pnote').value = '';
    loadInv();
    setPmode('full');
    $('#pcount').value = '1';
    pTotal();
  } catch (e) { toast(e.message); }
}

/* ---------- 3. الصرف لبئر ---------- */

function buildIssueRows() {
  $('#issrows').innerHTML = INV.items.map(it => `<article class="iline" data-iid="${it.id}">
    <div class="il-h"><b>${esc(it.name_ar)} (${esc(it.unit)})</b><small>المتاح: ${fmt(it.stock)}</small></div>
    <div class="il-row">
      <input class="q" dir="ltr" inputmode="decimal" value="${plain(it.qty_per_well)}">
      <div class="seg">
        <button type="button" class="segbtn on" data-s="store">من المخزن</button>
        <button type="button" class="segbtn" data-s="village">مساهمة القرية</button>
      </div>
    </div>
  </article>`).join('');
}

function renderWells() {
  const q = ($('#wq').value || '').trim().toLowerCase();
  const list = INV.wells.filter(w => !q || [w.well_no, w.well_name, w.village, w.area, w.imam]
    .some(v => String(v ?? '').toLowerCase().includes(q)));
  $('#wlist').innerHTML = list.map(w => `<button type="button" class="witem ${String(w.id) === String(selWell) ? 'on' : ''}" data-wid="${w.id}">
      <span class="no ltr">${esc(w.well_no || '—')}</span>
      <span class="nm">${esc(w.well_name || '(بدون اسم)')}</span>
      <span class="vg">${esc(clean(w.village))}${blank(w.area) ? '' : ' / ' + esc(w.area)}</span>
    </button>`).join('') || '<div class="muted small" style="padding:10px">لا توجد نتائج.</div>';
  const w = INV.wells.find(x => String(x.id) === String(selWell));
  $('#wsel').innerHTML = w ? `البئر المختار: <b>${esc(wlLabel(w))}</b>` : 'لم يتم اختيار بئر.';
}

function issueCost() {
  let cost = 0;
  for (const el of $$('#issrows .iline')) {
    const it = INV.items.find(x => String(x.id) === el.dataset.iid);
    const q = parseNum(el.querySelector('input.q').value) || 0;
    const src = el.querySelector('.segbtn.on');
    if (it && src && src.dataset.s === 'store') cost += q * it.price;
  }
  $('#icost').textContent = fmt(cost);
  return cost;
}

function doIssue() {
  const w = INV.wells.find(x => String(x.id) === String(selWell));
  if (!w) { toast('اختر بئراً من القائمة أولاً.'); return; }
  const lines = [];
  for (const el of $$('#issrows .iline')) {
    const it = INV.items.find(x => String(x.id) === el.dataset.iid);
    const q = parseNum(el.querySelector('input.q').value);
    const srcBtn = el.querySelector('.segbtn.on');
    if (!it || !srcBtn) continue;
    const src = srcBtn.dataset.s === 'store' ? SRC_STORE : SRC_VILLAGE;
    if (q === null) { toast('الكمية غير صحيحة للصنف: ' + it.name_ar); return; }
    if (src === SRC_STORE && it.stock + 1e-9 < q) {
      toast(`الرصيد غير كافٍ للصنف: ${it.name_ar} (المتاح: ${fmt(it.stock)} | المطلوب: ${fmt(q)})`);
      return;
    }
    lines.push({id: it.id, qty: q, source: src});
  }
  if (!lines.some(l => l.qty > 0)) { toast('أدخل كمية لصنف واحد على الأقل.'); return; }
  const cost = lines.filter(l => l.source === SRC_STORE)
    .reduce((a, l) => a + l.qty * (INV.items.find(x => x.id === l.id) || {price: 0}).price, 0);
  ask('تأكيد الصرف',
    `<p>هيتم تسجيل صرف خامات للبئر (${esc(wlLabel(w))}) وخصم الأصناف التي من المخزن فقط.\nالتكلفة على المؤسسة: ${fmt(cost)} TZS</p>`,
    'نعم، اصرف',
    () => {
      try {
        call('invIssue', JSON.stringify({well_id: w.id, contractor: $('#contr').value, lines}));
        toast('تم تسجيل الصرف ✓');
        $('#contr').value = '';
        selIssue = 9999;
        loadInv();
      } catch (e) { toast(e.message); }
    });
}

/* ---------- 4. سجل الآبار ---------- */

function renderReport() {
  const ent = INV.issues.map((is, i) => ({i, is, w: INV.wells.find(x => x.id === is.well_id) || {}}));
  const sel = $('#wpick');
  sel.innerHTML = ent.map(e => `<option value="${e.i}">${esc(wlLabel(e.w))} — ${esc(fmtDate(e.is.date || ''))}</option>`).join('');
  if (!ent.length) {
    $('#winfo').innerHTML = '<div class="small muted">لا توجد آبار مسجلة بعد.</div>';
    $('#wrep').innerHTML = '';
    return;
  }
  if (selIssue >= ent.length) selIssue = ent.length - 1;
  if (selIssue < 0) selIssue = 0;
  sel.value = selIssue;
  const e = ent[selIssue];
  $('#winfo').innerHTML = `<div class="small">
    <b>البئر:</b> ${esc(wlLabel(e.w))}<br>
    <b>المقاول:</b> ${esc(e.is.contractor || '—')}<br>
    <b>التاريخ:</b> <span class="ltr">${esc(fmtDate(e.is.date || ''))}</span><br>
    <b>إجمالي تكلفة المخزن:</b> <span class="ltr">${fmt(e.is.org_cost)}</span> TZS</div>`;
  $('#wrep').innerHTML = e.is.items.map(x => `<article class="icard">
    <div class="ic-h"><b>${esc(x.name_ar)}</b><span class="unit">${esc(x.unit)}</span></div>
    <div class="ic-grid">
      <span><small>الكمية</small><b class="ltr">${fmt(x.qty)}</b></span>
      <span><small>المصدر</small><b>${esc(x.source)}</b></span>
      <span><small>التكلفة (TZS)</small><b class="ltr">${fmt(x.cost)}</b></span>
    </div>
  </article>`).join('');
}

/* ---------- أحداث ---------- */

$('#nav-inv').addEventListener('click', () => {
  openScreen('inv');
  try { loadInv(); } catch (e) { toast('تعذّر تحميل المخزن'); }
});

$$('#invtabs .tab').forEach(b => b.addEventListener('click', () => {
  $$('#invtabs .tab').forEach(x => x.classList.toggle('on', x === b));
  $$('#inv .panel').forEach(p => p.classList.toggle('on', p.id === b.dataset.t));
}));

$('#istock').addEventListener('click', e => {
  const del = e.target.closest('[data-delinv]');
  if (del) {
    const it = INV.items.find(x => String(x.id) === del.dataset.delinv) || {};
    ask('حذف صنف', 'هيتم حذف «' + esc(it.name_ar || 'الصنف') + '» من المخزن، وهينتشر الحذف للكمبيوتر في المزامنة الجاية. متأكد؟', 'حذف', function () {
      try {
        call('deleteRow', JSON.stringify({coll: 'inventory', n: Number(it.id)}));
        loadInv();
        toast('تم الحذف — هينتشر مع المزامنة');
      } catch (err) { toast('تعذّر الحذف: ' + (err.message || err)); }
    });
    return;
  }
  const b = e.target.closest('[data-price]');
  if (b) editPrice(b.dataset.price);
});

$$('#pseg .segbtn').forEach(b => b.addEventListener('click', () => setPmode(b.dataset.m)));
$('#pcount').addEventListener('input', pTotal);
$('#pitems').addEventListener('input', pTotal);
$('#addp').addEventListener('click', doPurchase);

$('#wq').addEventListener('input', renderWells);
$('#wlist').addEventListener('click', e => {
  const b = e.target.closest('[data-wid]');
  if (!b) return;
  selWell = b.dataset.wid;
  renderWells();
});

$('#issrows').addEventListener('input', issueCost);
$('#issrows').addEventListener('click', e => {
  const b = e.target.closest('.segbtn');
  if (!b) return;
  const seg = b.closest('.seg');
  [...seg.children].forEach(x => x.classList.toggle('on', x === b));
  issueCost();
});
$('#reg').addEventListener('click', doIssue);
$('#wpick').addEventListener('change', e => { selIssue = Number(e.target.value); renderReport(); });
