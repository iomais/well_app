/* المزامنة: القاعدة المحلية هي الأساس (التطبيق شغال أوفلاين بالكامل).
   الزرار بيسحب الجديد من سيرفر الكمبيوتر (لوكال هوست على نفس الواي فاي)
   ويرفع اللي اتغيّر محلياً. مفيش أي سيرفر على النت ولا مفاتيح جوه التطبيق. */

const SYNC_SHADOW = 'wells.sync.shadow';   // شكل الداتا آخر مرة اتزامنت
const SYNC_MERGE = 'wells.sync.merge';     // جمع رصيد لسه ما اتأكدش إنه اتحفظ
const SYNC_AT = 'wells.sync.at';           // وقت آخر مزامنة ناجحة
const SYNC_URL = 'wells.sync.url';         // عنوان الموقع
const SYNC_TOKEN = 'wells.sync.token';     // توكن المزامنة

const COLLS = ['wells', 'inventory', 'purchases', 'issues', 'waitlist'];

/* فاضي = null/undefined/نص فاضي/«null» (سطر مستقل عن ui.js) */
const isBlank = v => v === null || v === undefined || String(v).trim() === '' || String(v).toLowerCase() === 'null';



/* ====== واجهة إعدادات المزامنة ======
   CFG_HIDE_TOKEN: خانة «كود المزامنة» متشالة من الواجهة (الوضع المحلي مش محتاج كود).
   CFG_URL_ONLY_ON_FAILURE: خانة «عنوان السيرفر» متخفية، وبتظهر بس لو المزامنة فشلت
   أو لسه ما اتظبطتش. لو المستخدم قال نرجّعها دايمة، خليها false. */
const CFG_HIDE_TOKEN = true;
const CFG_URL_ONLY_ON_FAILURE = false;

/* تنضيف مرة واحدة: أي عنوان قديم للسيرفر القديم (اللي على النت) بيتشال،
   وأي توكن قديم بيتشال كمان. التطبيق بقى بيشتغل مع سيرفر الكمبيوتر بس.
   ملاحظة: بنسيب "الشادو" (آخر حالة متزامنة) زي ما هو عشان ما نرفعش كل الصفوف تاني. */
const OLD_HOSTS = ['pythonanywhere.com'];
function purgeOldCfg() {
  const u = localStorage.getItem(SYNC_URL) || '';
  if (OLD_HOSTS.some(h => u.indexOf(h) >= 0)) {
    localStorage.removeItem(SYNC_URL);
    localStorage.removeItem(SYNC_TOKEN);
  }
}
purgeOldCfg();

const syncCfg = () => ({
  url: (localStorage.getItem(SYNC_URL) || '').replace(/\/$/, ''),
  token: localStorage.getItem(SYNC_TOKEN) || ''
});

/* ====== العثور على الكمبيوتر ======
   الراوتر أو الهوت سبوت بيدّي الكمبيوتر عنوان جديد كل ما الشبكة تتغير، فالعنوان
   اللي اتكتب مرة بيبقى قديم. الحل: بنحتفظ بالعناوين اللي اشتغلت قبل كده، ونجرّبهم
   كلهم، ولو كلهم مش شغالين بندوّر على الكمبيوتر في نفس الشبكة لوحده. */
const SYNC_URLS = 'wells.sync.urls';

function rememberedUrls() {
  try {
    const a = JSON.parse(localStorage.getItem(SYNC_URLS) || '[]');
    return Array.isArray(a) ? a.filter(u => typeof u === 'string' && u) : [];
  } catch (e) { return []; }
}

function rememberUrl(u) {
  if (!u) return;
  const a = rememberedUrls().filter(x => x !== u);
  a.unshift(u);
  try { localStorage.setItem(SYNC_URLS, JSON.stringify(a.slice(0, 5))); } catch (e) {}
}

/* الكمبيوتر بيرد على /api/sync/ping بعلامة البرنامج، من غير أي بيانات */
async function pingUrl(u) {
  try {
    const r = await fetch(String(u).replace(/\/+$/, '') + '/api/sync/ping', {cache: 'no-store'});
    if (!r.ok) return false;
    const j = await r.json();
    return !!(j && j.app === 'wells');
  } catch (e) { return false; }
}

/* البحث نفسه بيحصل في التطبيق (Kotlin) لأنه بيعرف شبكة التليفون، والـWebView لأ */
function discoverViaBridge(port) {
  return new Promise(resolve => {
    if (!bridge() || typeof bridge().discoverHost !== 'function') { resolve([]); return; }
    /* البحث بيقعد كام ثانية وبيلجم الجافاسكريبت، فبنأجّله شوية عشان رسالة
       «جارٍ البحث…» تظهر الأول، وبعدها بنكمّل. */
    setTimeout(() => {
      try {
        const j = JSON.parse(bridge().discoverHost(port) || '{}');
        resolve(Array.isArray(j.found) ? j.found : []);
      } catch (e) { resolve([]); }
    }, 80);
  });
}

async function resolveBase(onNote) {
  const cfg = syncCfg();
  const list = [];
  const push = u => { if (u && list.indexOf(u) < 0) list.push(u); };
  push(cfg.url);
  rememberedUrls().forEach(push);
  for (const u of list) {
    if (await pingUrl(u)) { rememberUrl(u); localStorage.setItem(SYNC_URL, u); return u; }
  }
  let port = 8000;
  const m = String(cfg.url || list[0] || '').match(/:(\d+)/);
  if (m) port = Number(m[1]) || 8000;
  if (onNote) onNote('جارٍ البحث عن الكمبيوتر في الشبكة…');
  const found = await discoverViaBridge(port);
  for (const u of found) {
    if (await pingUrl(u)) { rememberUrl(u); localStorage.setItem(SYNC_URL, u); return u; }
  }
  return null;
}

/* قيمة موحّدة للمقارنة: 170 = «170» = «170.0» = 170.0، والفاضي/«null» = null.
   (الأرقام اللي بتبدأ بصفر زي أرقام التليفون بتفضل نص زي ما هي) */
function normScalar(v) {
  if (v === undefined || v === null) return null;
  if (typeof v === 'number') return isFinite(v) ? String(v) : String(v);
  let s = String(v).trim();
  if (s === '' || s.toLowerCase() === 'null') return null;
  if (/^-?\d+(\.\d+)?$/.test(s) && !/^-?0\d/.test(s)) {
    const n = Number(s);
    if (isFinite(n)) return String(n);
  }
  return s;
}

const ftOf = (row, f) => {
  try { const m = JSON.parse((row && row.ftimes) || '{}'); return String((m && m[f]) || ''); }
  catch (e) { return ''; }
};

const canon = v => {
  if (Array.isArray(v)) return '[' + v.map(canon).join(',') + ']';
  if (v && typeof v === 'object') {
    return '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + canon(v[k])).join(',') + '}';
  }
  return JSON.stringify(normScalar(v));
};

/* وقت تعديل التليفون لكل خانة على حدة.
   بعض الخانات بتتكتب من غير ما القاعدة تسجّل وقتها (زي شيب عاطل)، فبنحتفظ
   بوقت الدوسة هنا، والمزامنة بترفع الخانة بوقتها الحقيقي مش بوقت المزامنة. */
const EDIT_STAMP_KEY = 'wells.editstamp';
function editStamps() {
  try { return JSON.parse(localStorage.getItem(EDIT_STAMP_KEY) || '{}') || {}; } catch (e) { return {}; }
}
function clearEditStamps() {
  try { localStorage.removeItem(EDIT_STAMP_KEY); } catch (e) { /* مش مشكلة */ }
}
/* بيدّي كل خانة اتعدلت على التليفون وقت تعديلها في ftimes، قبل مقارنة المزامنة */
function stampLocalEdits(local) {
  const m = editStamps();
  if (!Object.keys(m).length) return;
  for (const c of COLLS) {
    for (const r of (local[c] || [])) {
      let ft = {};
      try { ft = JSON.parse(r.ftimes || '{}') || {}; } catch (e) { ft = {}; }
      let touched = false;
      for (const f of (SYNC_FIELDS[c] || [])) {
        const ts = m[c + ':' + r.n + ':' + f];
        if (!ts) continue;
        if (!ft[f] || ts > ft[f]) { ft[f] = ts; touched = true; }
      }
      if (touched) r.ftimes = JSON.stringify(ft);
    }
  }
}

function shadowLoad() {
  try { return JSON.parse(localStorage.getItem(SYNC_SHADOW) || '{}') || {}; } catch (e) { return {}; }
}
function shadowSave(s) { localStorage.setItem(SYNC_SHADOW, JSON.stringify(s)); }
function lastSyncAt() { return localStorage.getItem(SYNC_AT) || ''; }

/* الصفوف اللي اتغيّرت محلياً من آخر مزامنة، والجديد منها بيتعلّم new.
   دي بتتحسب قبل السحب، عشان تعديل التليفون ميتغطاش بنسخة الكمبيوتر. */
function localChanges(local, shadow) {
  const out = {};
  for (const c of COLLS) {
    const old = shadow[c] || {};
    const rows = [];
    for (const r of (local[c] || [])) {
      const S = old[r.n];
      if (!S) {
        // صف جديد على التليفون: بيتبعت كامل
        rows.push(Object.assign({}, r, {new: true}));
        continue;
      }
      if (canon(r) === canon(S)) continue;
      const row = {n: r.n};
      let any = false;
      for (const f of (SYNC_FIELDS[c] || [])) {
        if (canon(r[f]) !== canon(S[f])) {
          row[f] = (r[f] === undefined ? null : r[f]);
          any = true;
        }
      }
      if (r.deleted && !S.deleted) { row.deleted = true; row.deleted_at = r.deleted_at || ''; any = true; }
      // بنبعت الخانات اللي اتغيّرت بس. كده جهاز مالهوش قيمة في خانة
      // ما بيبعتش فاضي يمسح بيه قيمة الجهاز التاني.
      if (!any) continue;
      if (r.ftimes) row.ftimes = r.ftimes;
      rows.push(row);
    }
    out[c] = rows;
  }
  return out;
}

/* المفتاح الطبيعي: بيه نعرف إن صف التليفون وصف الكمبيوتر هما نفس الحاجة (نفس قاعدة السيرفر) */
const NKEYS = {
  waitlist: ['village', 'area', 'visit_date'], inventory: ['name_ar', 'name_en'],
  purchases: ['date', 'supplier', 'note'], issues: ['well_id', 'date', 'contractor']
};
function sameThing(coll, a, b) {
  if (!a || !b) return false;
  const eq = f => String(a[f] == null ? '' : a[f]).trim() === String(b[f] == null ? '' : b[f]).trim();
  if (coll === 'wells') {
    return isBlank(a.well_no) ? (!isBlank(a.village) && eq('village') && eq('well_name')) : eq('well_no');
  }
  const total = {purchases: 'total_cost', issues: 'org_cost'}[coll];
  return NKEYS[coll].some(f => !isBlank(a[f])) && NKEYS[coll].every(eq)
    && (!total || normScalar(a[total]) === normScalar(b[total]));
}

/* الصفوف الجديدة على التليفون بتترفع لوحدها الأول وتاخد أرقامها من الكمبيوتر،
   عشان بئرين مختلفين بنفس الرقم ما يتلخبطوش في بعض. */
async function pushNewRows(local, shadow, remote, batch) {
  const rows = {};
  for (const c of COLLS) {
    const theirs = new Map((remote[c] || []).map(r => [r.n, r]));
    rows[c] = (local[c] || [])
      .filter(r => !r.deleted && !(shadow[c] || {})[r.n] && !sameThing(c, r, theirs.get(r.n)))
      .map(r => Object.assign({}, r, {new: true}));
  }
  if (!anyChanges(rows)) return null;
  const sent = await sitePush(rows, batch, []);
  const map = (sent && sent.map) || {};
  if (Object.keys(map).length) checkBridge(call('syncRemap', JSON.stringify(map)), 'ترقيم الصفوف الجديدة');
  const after = call('syncSnapshot');
  for (const c of COLLS) {
    const ids = new Set(rows[c].map(r => Number((map[c] || {})[r.n] || r.n)));
    shadow[c] = shadow[c] || {};
    for (const r of (after[c] || [])) if (ids.has(r.n)) shadow[c][r.n] = r;
  }
  shadowSave(shadow);
  return sent;
}

/* رصيد اتجمع: الـshadow بياخد رصيد الكمبيوتر بس لو الرصيد المجموع اتحفظ فعلًا على التليفون.
   بتتنده بعد الحفظ، وكمان أول المزامنة الجاية لو التطبيق وقف في النص. */
function settleMerges(shadow) {
  let merges = [];
  try { merges = JSON.parse(localStorage.getItem(SYNC_MERGE) || '[]') || []; } catch (e) { merges = []; }
  if (!merges.length) return;
  const items = new Map((call('syncSnapshot').inventory || []).map(r => [r.n, r]));
  for (const m of merges) {
    const L = items.get(m.n), S = (shadow.inventory || {})[m.n];
    if (L && S && canon(L.stock) === canon(m.value)) S.stock = m.base;
  }
  shadowSave(shadow);
  localStorage.removeItem(SYNC_MERGE);
}

/* مقارنة تلات نسخ: التليفون والكمبيوتر وآخر مزامنة (shadow).
   - اتغيّرت على الكمبيوتر بس: ناخد قيمة الكمبيوتر.
   - اتغيّرت على التليفون بس: تترفع بوقت جديد عشان السيرفر يقبلها.
   - رصيد المخزن لو اتغيّر على الاتنين: نجمع الحركتين.
   بتعدّل local و changes. */
function reconcile(local, remote, shadow, changes) {
  const fills = {}, logs = [], merges = [];
  const now = new Date().toISOString().slice(0, 19);
  const touch = (row, f) => {
    let m = {};
    try { m = JSON.parse(row.ftimes || '{}') || {}; } catch (e) { m = {}; }
    m[f] = now;
    row.ftimes = JSON.stringify(m);
  };
  for (const c of COLLS) {
    const theirs = new Map((remote[c] || []).map(r => [r.n, r]));
    for (const L of (local[c] || [])) {
      const R = theirs.get(L.n), S = (shadow[c] || {})[L.n];
      if (!R || !S || R.deleted || L.deleted) continue;
      const row = {n: L.n};
      const mine = (changes[c] || []).filter(x => x.n === L.n);
      for (const f of SYNC_FIELDS[c]) {
        if (isBlank(R[f]) || canon(L[f]) === canon(R[f])) continue;
        const phone = canon(L[f]) !== canon(S[f]), pc = canon(R[f]) !== canon(S[f]);
        if (phone && !pc) {
          for (const x of [L].concat(mine)) touch(x, f);
          continue;
        }
        if (!pc) continue;
        let value = R[f];
        const stock = phone && c === 'inventory' && f === 'stock';
        if (stock) {
          value = Math.round((Number(R[f]) + Number(L[f]) - Number(S[f])) * 1e6) / 1e6;
          merges.push({n: L.n, value: value, base: R[f]});
        } else if (phone) continue;   // اتغيّرت على الاتنين: الوقت الأحدث يكسب
        logs.push({coll: c, title: rowTitle(c, L), field: FIELD_LABELS[f] || f,
          old: isBlank(L[f]) ? '' : String(L[f]), new: String(value), direction: 'down', status: 'ok',
          reason: stock ? 'اتجمعت حركة التليفون مع حركة الكمبيوتر' : ''});
        row[f] = L[f] = value;
        for (const x of mine) { x[f] = value; if (stock) touch(x, f); }
        if (stock) touch(L, f);
      }
      if (Object.keys(row).length > 1) (fills[c] = fills[c] || []).push(row);
    }
  }
  return {fills, logs, merges};
}

/* الصفوف اللي لازم نحميها من نسخة السيرفر: أي صف اتغيّر محلياً.
   (حتى في أول مزامنة، تعديل التليفون ميتغطاش بنسخة الكمبيوتر.) */
function protectRows(changes) {
  const out = {};
  for (const c of COLLS) out[c] = changes[c] || [];
  return out;
}

/* أي رد من جسر الأندرويد بيرجع JSON، ولو فيه error يبقى العملية فشلت */
function checkBridge(res, what) {
  let o = res;
  if (typeof res === 'string') { try { o = JSON.parse(res); } catch (e) { o = {}; } }
  if (o && o.error) throw new Error(what + ' فشل: ' + o.error);
  return o || {};
}

const anyChanges = ch => COLLS.some(c => (ch[c] || []).length > 0);

/* ---------- سجل المزامنة ---------- */

const FIELD_LABELS = {
  imam: 'اسم الإمام', village: 'اسم القرية', area: 'اسم الحي', well_name: 'اسم البئر',
  well_no: 'رقم البئر', imam_phone: 'رقم هاتف الإمام', location: 'الموقع', cycle: 'دورة المرور',
  start_date: 'تاريخ الحفر', open_date: 'تاريخ الافتتاح', depth: 'العمق',
  last_visit: 'تاريخ آخر مرور', deputy_phone: 'رقم النائب', mayor_phone: 'رقم العمدة',
  notes: 'ملاحظات', broken: 'عاطل', visit_date: 'تاريخ الزيارة', visited_by: 'مَن قام بالزيارة',
  guide_phone: 'رقم هاتف المرشد', priority: 'الأولوية', name_ar: 'اسم الصنف',
  name_en: 'الاسم الإنجليزي', unit: 'الوحدة', qty_per_well: 'الكمية للبئر', price: 'السعر',
  stock: 'الرصيد', date: 'التاريخ', kind: 'النوع', wells_count: 'عدد الآبار',
  supplier: 'المورد', note: 'ملاحظة', total_cost: 'التكلفة', contractor: 'المقاول',
  org_cost: 'تكلفة المؤسسة', well_id: 'البئر', converted_at: 'تاريخ التحويل'
};

const SYNC_FIELDS = {
  wells: ['imam', 'village', 'area', 'well_name', 'well_no', 'imam_phone', 'location', 'cycle',
          'start_date', 'open_date', 'depth', 'last_visit', 'deputy_phone', 'mayor_phone', 'notes',
          'broken'],
  waitlist: ['village', 'area', 'visit_date', 'visited_by', 'imam', 'imam_phone', 'guide_name',
             'guide_phone', 'priority', 'notes', 'well_id', 'converted_at'],
  inventory: ['name_ar', 'name_en', 'unit', 'qty_per_well', 'price', 'stock'],
  purchases: ['date', 'kind', 'wells_count', 'supplier', 'note', 'total_cost'],
  issues: ['well_id', 'contractor', 'date', 'org_cost']
};

function rowTitle(coll, r) {
  r = r || {};
  if (coll === 'wells') {
    const no = String(r.well_no || '').trim();
    const nm = String(r.well_name || '').trim();
    const vil = String(r.village || '').trim();
    if (no && nm) return 'بئر ' + no + ' — ' + nm;
    if (no) return 'بئر ' + no + ((nm || vil) ? ' — ' + (nm || vil) : '');
    if (nm) return 'بئر — ' + nm + (vil ? ' — ' + vil : '');
    if (vil) return 'بئر — ' + vil;
    return 'بئر بدون رقم';
  }
  if (coll === 'waitlist') return 'قائمة الانتظار — ' + (String(r.village || '').trim() || 'قرية');
  if (coll === 'inventory') return 'المخزن — ' + (String(r.name_ar || '').trim() || 'صنف');
  if (coll === 'purchases') return 'عملية شراء — ' + String(r.date || '');
  if (coll === 'issues') return 'عملية صرف — ' + String(r.date || '');
  return 'صف';
}

/* الصفوف الجديدة اللي على الكمبيوتر ولسه مش موجودة على التليفون */
function newRemoteRows(local, remote) {
  const apply = {};
  let count = 0;
  for (const c of COLLS) {
    const mine = new Set((local[c] || []).map(r => r.n));
    const rows = (remote[c] || []).filter(r => r && r.n && !r.deleted && !mine.has(r.n));
    if (rows.length) { apply[c] = rows; count += rows.length; }
  }
  return {apply, count};
}

/* تعبئة الحقول الفارغة بس من الكمبيوتر — مفيش استبدال ولا مسح */
/* عزل اتجاه الأرقام جوه نص عادي (من غير HTML): LRI … PDI */
const iso = v => '\u2066' + String(v == null ? '' : v) + '\u2069';

/* السحب بيملأ الخانات الفاضية بس.
   أي خانة فيها قيمة على التليفون وقيمة مختلفة على الكمبيوتر = تعارض:
   التليفون بيكسب، التعارض بيتسجل كمرفوض بالسبب، وقيمة التليفون بترجع تتبعت
   للسيرفر بعد السحب (resend) عشان الكمبيوتر ياخد نفس القيمة. */
function computeFills(local, remote, protect) {
  const fills = {}, logs = [], conflicts = [], push = {};
  for (const c of COLLS) {
    const mine = new Map((local[c] || []).map(r => [r.n, r]));
    const prot = new Set((protect[c] || []).map(r => r.n));
    for (const r of (remote[c] || [])) {
      if (!r || !r.n || r.deleted) continue;   // المحذوف بيتعامل معاه في remoteDeletes
      const L = mine.get(r.n);
      if (!L) continue;
      const row = {n: r.n};          // الخانات اللي هناخدها من الكمبيوتر
      const up = {n: r.n};           // الخانات اللي عندنا أحدث وهنرفعها
      let any = false, anyUp = false;
      const keep = {n: r.n};
      let hasConflict = false;
      for (const f of (SYNC_FIELDS[c] || [])) {
        if (!(f in r)) continue;
        const rT = ftOf(r, f), lT = ftOf(L, f);
        const SEED_T = '2026-01-01T00:00:00';
        const realR = !!rT && rT !== SEED_T, realL = !!lT && lT !== SEED_T;
        if (isBlank(r[f])) {
          // الكمبيوتر مسح الخانة: المسح بيتنفذ لو وقته أحدث من وقت التليفون
          // (أو التليفون مالوش وقت أصلاً). لو التليفون أحدث، قيمته هي اللي تفضل وتترفع.
          if (!isBlank(L[f]) && realR && (!realL || rT > lT)) {
            row[f] = null;
            any = true;
            logs.push({coll: c, title: rowTitle(c, L), field: FIELD_LABELS[f] || f,
              old: String(L[f]), new: '', direction: 'down', status: 'ok',
              reason: 'مسح على الكمبيوتر — ' + iso(rT)});
          }
          continue;
        }
        const same = canon(r[f]) === canon(L[f]);
        if (same) continue;
        if (!realR && !realL) {          // مفيش وقت حقيقي: القاعدة القديمة
          if (prot.has(r.n)) continue;
          if (isBlank(L[f])) {
            row[f] = r[f];
            any = true;
            logs.push({coll: c, title: rowTitle(c, L), field: FIELD_LABELS[f] || f,
              old: '', new: String(r[f]), direction: 'down', status: 'ok', reason: ''});
          } else {
            hasConflict = true;
            keep[f] = L[f];
            logs.push({coll: c, title: rowTitle(c, L), field: FIELD_LABELS[f] || f,
              old: String(L[f]), new: String(L[f]), direction: 'up', status: 'ok', conflict: true,
              reason: 'تعارض — قيمة الكمبيوتر كانت: ' + iso(r[f])});
          }
          continue;
        }
        if (realR && realL && rT > lT) {
          // الكمبيوتر أحدث في الخانة دي
          row[f] = r[f];
          any = true;
          logs.push({
            coll: c, title: rowTitle(c, L), field: FIELD_LABELS[f] || f,
            old: String(L[f]), new: String(r[f]), direction: 'down', status: 'ok',
            reason: 'أحدث على الكمبيوتر — كمبيوتر ' + iso(rT) + ' / تليفون ' + iso(lT)
          });
          continue;
        }
        if (realR && realL && lT > rT) {
          // التليفون أحدث في الخانة دي: بنرفعها
          up[f] = L[f];
          anyUp = true;
          logs.push({
            coll: c, title: rowTitle(c, L), field: FIELD_LABELS[f] || f,
            old: String(r[f]), new: String(L[f]), direction: 'up', status: 'ok',
            reason: 'أحدث على التليفون — تليفون ' + iso(lT) + ' / كمبيوتر ' + iso(rT)
          });
          continue;
        }
        if (realR && !realL) {
          row[f] = r[f];
          any = true;
          logs.push({
            coll: c, title: rowTitle(c, L), field: FIELD_LABELS[f] || f,
            old: String(L[f]), new: String(r[f]), direction: 'down', status: 'ok',
            reason: 'أحدث على الكمبيوتر — كمبيوتر ' + iso(rT) + ' / تليفون بدون وقت'
          });
          continue;
        }
        if (!realR && realL) { up[f] = L[f]; anyUp = true; continue; }
        // مفيش أوقات على الطرفين: القاعدة القديمة (الفاضي بيتملى، والقيمة مش بتتغطى)
        if (prot.has(r.n)) continue;
        if (isBlank(L[f])) {
          row[f] = r[f];
          any = true;
          logs.push({
            coll: c, title: rowTitle(c, L), field: FIELD_LABELS[f] || f,
            old: '', new: String(r[f]), direction: 'down', status: 'ok', reason: ''
          });
        } else {
          hasConflict = true;
          keep[f] = L[f];
          logs.push({
            coll: c, title: rowTitle(c, L), field: FIELD_LABELS[f] || f,
            old: String(L[f]), new: String(L[f]), direction: 'up', status: 'ok',
            conflict: true,
            reason: 'تعارض — قيمة الكمبيوتر كانت: ' + iso(r[f])
          });
        }
      }
      if (any) (fills[c] = fills[c] || []).push(row);
      if (anyUp) (push[c] = push[c] || []).push(up);
      if (hasConflict) conflicts.push({coll: c, row: keep});
    }
  }
  return {fills, logs, conflicts, push};
}

/* تعبئة الفاضي على الكمبيوتر من التليفون: خانة فاضية على السيرفر والتليفون فيها قيمة */
function computeUpFills(local, remote, protect) {
  const out = {};
  for (const c of COLLS) {
    const mine = new Map((local[c] || []).map(r => [r.n, r]));
    const prot = new Set((protect[c] || []).map(r => r.n));
    for (const r of (remote[c] || [])) {
      if (!r || !r.n || r.deleted) continue;
      const L = mine.get(r.n);
      if (!L || prot.has(r.n) || L.deleted) continue;
      const row = {n: r.n};
      let any = false;
      for (const f of (SYNC_FIELDS[c] || [])) {
        if (isBlank(L[f])) continue;      // جهاز مالهوش قيمة ما بيرفعش فاضي
        if (!isBlank(r[f])) continue;
        const rT = ftOf(r, f), lT = ftOf(L, f);
        const SEED_T = '2026-01-01T00:00:00';
        const realR = !!rT && rT !== SEED_T, realL = !!lT && lT !== SEED_T;
        // الكمبيوتر مسح الخانة: بنرفع قيمة التليفون بس لو وقتها أحدث من وقت المسح
        if (realR && (!realL || rT >= lT)) continue;
        row[f] = L[f];
        any = true;
      }
      if (any) (out[c] = out[c] || []).push(row);
    }
  }
  return out;
}

/* ضمّ خانات للرفع من غير ما نلمس أي قيمة موجودة في صف مرفوع بالفعل */
function mergeUpFills(changes, upfills) {
  for (const c of COLLS) {
    const list = changes[c] = changes[c] || [];
    for (const r of (upfills[c] || [])) {
      const found = list.find(x => String(x.n) === String(r.n));
      if (found) {
        for (const k of Object.keys(r)) {
          if (k === 'n') continue;
          if (!(k in found) || isBlank(found[k])) found[k] = r[k];
        }
      } else {
        list.push(r);
      }
    }
  }
  return changes;
}

/* المحذوف على الكمبيوتر: بيتحذف هنا (حذف ناعم) إلا لو الصف اتعدّل على التليفون
   بعد الحذف — ساعتها التعديل يكسب والحذف يتلغى، والصف بيترفع تاني في نفس المزامنة. */
function remoteDeletes(local, remote, protect) {
  const apply = {}, logs = [];
  let count = 0;
  for (const c of COLLS) {
    const mine = new Map((local[c] || []).map(r => [r.n, r]));
    const prot = new Set((protect[c] || []).map(r => r.n));
    for (const r of (remote[c] || [])) {
      if (!r || !r.n || !r.deleted) continue;
      const L = mine.get(r.n);
      if (!L) continue;
      if (prot.has(r.n)) continue;      // اتعدّل هنا: التعديل يكسب
      (apply[c] = apply[c] || []).push({n: r.n, deleted: true, deleted_at: r.deleted_at || ''});
      logs.push({
        coll: c, title: rowTitle(c, L), field: '', old: '', new: '',
        direction: 'down', status: 'ok', reason: 'تم الحذف من الكمبيوتر'
      });
      count++;
    }
  }
  return {apply, logs, count};
}

/* ضمّ قيم التليفون اللي اترفضت قيمة الكمبيوتر في مقابلها إلى اللي هنرفعه */
function mergeResend(changes, conflicts) {
  for (const c of (conflicts || [])) {
    const list = changes[c.coll] = changes[c.coll] || [];
    const found = list.find(r => String(r.n) === String(c.row.n));
    const row = Object.assign({silent: true}, c.row);
    if (found) Object.assign(found, row);
    else list.push(row);
  }
  return changes;
}

/* دمج صفوف الموقع: صفوفنا اللي هنبعتها هي الأحدث فبتفضل، والباقي بينزل */
function mergeRemote(local, remote, pushing) {
  const apply = {};
  let count = 0;
  for (const c of COLLS) {
    const mine = new Map((local[c] || []).map(r => [r.n, r]));
    const pushSet = new Set((pushing[c] || []).map(r => r.n));
    const rows = [];
    for (const r of (remote[c] || [])) {
      if (!r || !r.n || pushSet.has(r.n)) continue;
      if (canon(mine.get(r.n)) === canon(r)) continue;
      rows.push(r);
    }
    if (rows.length) { apply[c] = rows; count += rows.length; }
  }
  return {apply, count};
}

/* ---------- النقل: الموقع ---------- */

async function sitePull() {
  const cfg = syncCfg();
  if (!cfg.url) throw new Error('عنوان الكمبيوتر لم يُضبط بعد');
  const r = await fetch(cfg.url + '/api/sync/pull', {
    headers: cfg.token ? {'Authorization': 'Bearer ' + cfg.token} : {}
  });
  if (r.status === 401) throw new Error('الرفع مرفوض من الخادم');
  if (!r.ok) throw new Error('خادم الكمبيوتر رد بخطأ (' + r.status + ')');
  return await r.json();
}

async function sitePush(changes, batch, log) {
  const cfg = syncCfg();
  if (!cfg.url) throw new Error('عنوان الكمبيوتر لم يُضبط بعد');
  const r = await fetch(cfg.url + '/api/sync/push', {
    method: 'POST',
    headers: Object.assign({'Content-Type': 'application/json'},
      cfg.token ? {'Authorization': 'Bearer ' + cfg.token} : {}),
    body: JSON.stringify({rows: changes, batch: batch, log: log || []})
  });
  if (r.status === 401) throw new Error('الرفع مرفوض من الخادم');
  if (!r.ok) throw new Error('خادم الكمبيوتر رد بخطأ (' + r.status + ')');
  return await r.json();
}

/* ---------- العملية كلها ---------- */

let syncing = false;

/* رفع كل البيانات من التليفون: بيستخدمه لما بيانات الكمبيوتر تكون قديمة أو ضاعت.
   كل صف بيتبعت كأنه جديد، والسيرفر بيطابقه بمفتاحه الطبيعي (رقم البئر) فيحدّثه أو يضيفه.

   ملاحظة مهمة: مفيش confirm() ولا alert() هنا خالص. الـWebView في أندرويد
   مش بيعرضهم من غير WebChromeClient، وكانوا بيرجعوا false من غير ما يبان
   أي حاجة — فالزرار كان بيقف من غير أي أثر ولا رسالة. التأكيد بقى نافذة
   جوه الإعدادات، والحالة (جارٍ / تم / فشل + السبب) بتظهر في سطر تحت الزرار. */

/* سطر الحالة جوه نافذة الإعدادات */
function fullState(msg, kind) {
  const el = document.getElementById('cfg-full-state');
  if (!el) return null;
  el.textContent = msg || '';
  el.hidden = !msg;
  el.className = 'cfgstate' + (kind ? ' ' + kind : '');
  return el;
}

function openFullConfirm() {
  const box = document.getElementById('cfg-confirm');
  if (!box) return;
  const cfg = syncCfg();
  fullState(cfg.url ? '' : 'لازم تحدد عنوان الكمبيوتر الأول.', cfg.url ? '' : 'err');
  box.hidden = false;
}

function closeFullConfirm() {
  const box = document.getElementById('cfg-confirm');
  if (box) box.hidden = true;
}

let fullBusy = false;

async function fullUpload() {
  if (fullBusy) return;
  const cfg = syncCfg();
  if (!cfg.url) {
    fullState('لازم تحدد عنوان الكمبيوتر الأول.', 'err');
    openCfg();
    const u = document.getElementById('cfg-url');
    if (u) setTimeout(() => u.focus(), 60);
    toast('حدد عنوان الكمبيوتر الأول');
    return;
  }
  closeFullConfirm();
  fullBusy = true;
  const btn = document.getElementById('cfg-full');
  if (btn) { btn.disabled = true; btn.textContent = 'جارٍ الرفع...'; }
  fullState('جارٍ رفع كل البيانات... استنى لحد ما تظهر النتيجة.', 'run');
  paintSync('جارٍ رفع كل البيانات...');
  try {
    const local = call('syncSnapshot');
    const rows = {};
    let total = 0;
    for (const c of COLLS) {
      rows[c] = (local[c] || []).map(r => { total++; return Object.assign({}, r, {new: true}); });
    }
    if (!total) throw new Error('مفيش أي بيانات على التليفون تترفع');
    const batch = 'full' + Date.now();
    const sent = await sitePush(rows, batch, []);
    if (sent && sent.map && Object.keys(sent.map).length) {
      try { call('syncRemap', JSON.stringify(sent.map)); } catch (e) { /* مش مشكلة */ }
    }
    const after = call('syncSnapshot');
    const nextShadow = {};
    for (const c of COLLS) {
      nextShadow[c] = {};
      for (const r of (after[c] || [])) nextShadow[c][r.n] = r;
    }
    shadowSave(nextShadow);
    localStorage.setItem(SYNC_AT, new Date().toISOString());
    paintSync();
    const changed = Number((sent && sent.changed) || 0) || total;
    fullState('تم رفع ' + changed + ' صف من التليفون للكمبيوتر.', 'ok');
    toast('تم رفع ' + changed + ' صف من التليفون');
    if (typeof loadWells === 'function') { await loadWells(); if (typeof render === 'function') render(); }
    // نافذة السجل بتتفتح بس لو فيه حاجة محتاجة انتباه (مرفوض/تعارض)،
    // عشان سطر الحالة «تم رفع N صف» يفضل ظاهر قدام المستخدم بعد الرفع الكامل.
    if (sent && sent.log && sent.log.some(r => r.status !== 'ok' || r.conflict)) {
      showSyncLog({batch: batch, ts: batchTime(), rows: sent.log});
    }
  } catch (e) {
    paintSync();
    const msg = friendlyError(e);
    fullState('فشل الرفع: ' + msg, 'err');
    toast('فشل الرفع: ' + msg);
  } finally {
    fullBusy = false;
    if (btn) { btn.disabled = false; btn.textContent = 'رفع كل البيانات من التليفون'; }
  }
}

async function syncNow() {
  if (syncing) return;
  if (!bridge() || typeof bridge().syncSnapshot !== 'function') {
    toast('المزامنة غير متاحة هنا');
    return;
  }
  syncing = true;
  paintSync('جارٍ المزامنة...');
  try {
    // 0-أ) نلاقي الكمبيوتر: العنوان المحفوظ، أو اللي اشتغل قبل كده، أو بحث في الشبكة
    const base = await resolveBase(m => paintSync(m));
    if (!base) {
      paintSync('لم يتم العثور على الكمبيوتر');
      toast('لم يتم العثور على الكمبيوتر — تأكد أن البرنامج يعمل على الكمبيوتر وأن الهاتف على الشبكة نفسها');
      openCfg();
      return;
    }
    const batch = 'b' + Date.now();
    const shadow = shadowLoad();
    settleMerges(shadow);

    // 0) الجديد على التليفون يترفع الأول وياخد رقمه
    const first = await pushNewRows(call('syncSnapshot'), shadow, await sitePull(), batch);
    const local = call('syncSnapshot');
    stampLocalEdits(local);

    // 1) التغييرات المحلية الأول (مقارنة بآخر مزامنة) — قبل السحب
    const changes = localChanges(local, shadow);

    // 2) نسحب
    const remote = await sitePull();
    for (const c of COLLS) {
      const theirs = new Map((remote[c] || []).map(r => [r.n, r]));
      for (const r of changes[c]) if (r.new && sameThing(c, r, theirs.get(r.n))) delete r.new;
    }

    // 2-0) مقارنة خانة بخانة مع آخر مزامنة
    const pcEdits = reconcile(local, remote, shadow, changes);
    if (anyChanges(pcEdits.fills)) {
      localStorage.setItem(SYNC_MERGE, JSON.stringify(pcEdits.merges));
      checkBridge(call('syncSet', JSON.stringify(pcEdits.fills)), 'تطبيق تعديلات الكمبيوتر');
      settleMerges(shadow);
    }

    // 2-أ) الآبار الجديدة اللي على الكمبيوتر ولسه مش على التليفون
    const fresh = newRemoteRows(local, remote);
    if (fresh.count) {
      checkBridge(call('syncApply', JSON.stringify(fresh.apply)), 'حفظ ما نزل من الكمبيوتر');
    }

    // 2-أ-2) المحذوف على الكمبيوتر بيتحذف من التليفون (إلا لو اتعدّل هنا بعد الحذف)
    const dels = remoteDeletes(local, remote, protectRows(changes));
    if (dels.count) {
      checkBridge(call('syncApply', JSON.stringify(dels.apply)), 'حذف ما اتمسح على الكمبيوتر');
    }

    // 2-ب) تعبئة الحقول الفارغة بس (مفيش استبدال ولا مسح لأي قيمة على التليفون)
    const {fills, logs: fillLogs, conflicts, push: fieldPush} = computeFills(local, remote, protectRows(changes));
    const fillCount = Object.keys(fills).reduce((a, k) => a + fills[k].length, 0);
    if (fillCount) {
      // syncSet بيستبدل الخانات اللي وقت السيرفر أحدث فيها، وsyncFill بيملأ الفاضي بس
      let fn = 'syncFill';
      try { if (bridge() && typeof bridge().syncSet === 'function') fn = 'syncSet'; } catch (e) { /* الأقدم */ }
      checkBridge(call(fn, JSON.stringify(fills)), 'تطبيق خانات الكمبيوتر');
    }

    // 2-ج) التعارض: قيمة التليفون هي اللي بتفضل، وبترجع تتبعت للسيرفر بعد السحب
    mergeResend(changes, conflicts);
    if (fieldPush) mergeUpFills(changes, fieldPush);   // خانات عندنا أحدث من الكمبيوتر

    // 2-د) تعبئة الفاضي على الكمبيوتر من التليفون: خانة فاضية على السيرفر
    //     والتليفون فيها قيمة بتترفع تلقائي، وبتتسجل في سجل المزامنة
    mergeUpFills(changes, computeUpFills(local, remote, protectRows(changes)));

    // 3) نرفع اللي اتغيّر محلياً (والسجل بيتبعت مع الرفع عشان يتحفظ عند الاتنين)
    let sent = {changed: 0, map: {}, log: []};
    // شواهد الحذف اللي رايحة مع الرفع (بتتشال بعد النجاح)
    const tombstones = {};
    for (const c of COLLS) {
      for (const r of (changes[c] || [])) {
        if (r.deleted) (tombstones[c] = tombstones[c] || []).push(r.n);
      }
    }
    const pullLogs = fillLogs.concat(pcEdits.logs, dels.logs || []);
    sent = await sitePush(changes, batch, pullLogs);
    clearEditStamps();   // أوقات التعديلات اللي اترفعت خلصت
    if (sent && sent.map && Object.keys(sent.map).length) {
      checkBridge(call('syncRemap', JSON.stringify(sent.map)), 'ترقيم الصفوف الجديدة');
    }

    // 3-ص) السحب أخد نسخة السيرفر قبل الرفع، فبنرجّع خانات التليفون اللي اترفعت
    //     (خانة بخانة، ومش بنلمس الصفوف اللي السيرفر رفضها لأنه أحدث)
    const rejectedRows = {};
    for (const c of COLLS) {
      const m = (sent && sent.conflicts && sent.conflicts[c]) || null;
      if (m) rejectedRows[c] = new Set(Object.keys(m));
    }
    const back = {};
    for (const c of COLLS) {
      for (const r of (changes[c] || [])) {
        if (r.deleted) continue;
        // الخانات اللي السيرفر قبلها بس هي اللي بنرجّعها؛ اللي رفضها بتفضل بقيمة السيرفر
        const srv = (sent && sent.conflicts && sent.conflicts[c] && sent.conflicts[c][String(r.n)]) || null;
        const rej = (srv && srv._rejected) || [];
        const row = {n: r.n};
        let any = false;
        for (const f of (SYNC_FIELDS[c] || [])) {
          if (!(f in r) || isBlank(r[f])) continue;
          if (rej.indexOf(f) >= 0) continue;      // الخانة دي السيرفر رفضها لأنه أحدث
          row[f] = r[f];
          any = true;
        }
        if (any) (back[c] = back[c] || []).push(row);
      }
    }
    let setFnName = null;
    if (Object.keys(back).length) {
      let setFn = 'syncFill';
      try { if (bridge() && typeof bridge().syncSet === 'function') setFn = 'syncSet'; } catch (err) { /* الأقدم */ }
      setFnName = setFn;
      try { call(setFn, JSON.stringify(back)); } catch (err) { console.log('   [setFields fail]', String(err)); }
    }

    // 3-أ) الحذف اللي اتبعت خلاص: نشيل شواهده من التليفون
    if (Object.keys(tombstones).length) {
      try { call('deletedDone', JSON.stringify(tombstones)); } catch (err) { /* مش مشكلة */ }
    }

    // 3-ب) لو السيرفر ألغى حذف (الطرف التاني عدّل الصف بعده)، نرجّع الصف على التليفون
    const cancelled = (sent && sent.conflicts) || {};
    for (const c of COLLS) {
      const m = cancelled[c];
      if (!m) continue;
      const rows = Object.keys(m).map(k => {
        const src = m[k] || {};
        const rej = src._rejected || null;
        const o = {n: Number(k)};
        if (rej) {
          for (const f of rej) if (f in src) o[f] = src[f];
          return Object.keys(o).length > 1 ? o : null;
        }
        return Object.assign({}, src, {n: Number(k)});
      }).filter(Boolean);
      if (rows.length) {
        checkBridge(call('syncApply', JSON.stringify({[c]: rows})), 'استرجاع صف اتلغى حذفه');
      }
    }

    // 3) نحفظ الشكل اللي بقى عليه الحال = مرجع المرة الجاية
    const after = call('syncSnapshot');
    const nextShadow = {};
    for (const c of COLLS) {
      nextShadow[c] = {};
      for (const r of (after[c] || [])) nextShadow[c][r.n] = r;
    }
    shadowSave(nextShadow);
    localStorage.setItem(SYNC_AT, new Date().toISOString());

    paintSync();
    if (typeof loadWells === 'function') { await loadWells(); if (typeof render === 'function') render(); }

    const entries = ((first && first.log) || []).concat((sent && sent.log) || pullLogs || []);
    const changedCount = Number((sent && sent.changed) || 0) + Number((first && first.changed) || 0);
    if (!entries.length && changedCount > 0) {
      entries.push({
        coll: '', title: 'تحديث البيانات', field: 'عدد الصفوف',
        old: '', new: String(changedCount), direction: 'up', status: 'ok', reason: ''
      });
    }
    if (entries.length) {
      try { call('syncLog', JSON.stringify(entries.map(e => Object.assign({batch: batch, ts: batchTime()}, e)))); }
      catch (err) { /* لو السجل مش متاح منكمل عادي */ }
      showSyncLog({batch: batch, ts: batchTime(), rows: entries});
    } else {
      toast('تمت المزامنة — لا توجد تغييرات');
    }
  } catch (e) {
    paintSync();
    if (CFG_URL_ONLY_ON_FAILURE) openCfg();
    toast(friendlyError(e));
  } finally {
    syncing = false;
  }
}

/* رسالة مفهومة بدل خطأ المتصفح الجاف */
function friendlyError(e) {
  const msg = String((e && e.message) || e || '');
  if (/Failed to fetch|NetworkError|Load failed/i.test(msg)) {
    return 'تعذّر الوصول إلى الكمبيوتر — تأكد أن الخادم يعمل، وأن الهاتف على شبكة الواي فاي نفسها، وأن العنوان في الإعدادات صحيح';
  }
  return msg || 'حدث خطأ في المزامنة';
}


/* ---------- Backup / Recovery ---------- */

function doBackup() {
  try { call('backup'); toast('اختر مكان حفظ النسخة'); }
  catch (e) { toast(String(e.message || e)); }
}

function doRecovery() {
  try { call('recovery'); toast('اختر ملف النسخة'); }
  catch (e) { toast(String(e.message || e)); }
}

/* ---------- الزرار ---------- */

function fmtWhen(iso) {
  if (!iso) return 'لم تتم بعد';
  const d = new Date(iso);
  if (isNaN(d)) return 'لم تتم بعد';
  const p = x => String(x).padStart(2, '0');
  return p(d.getDate()) + '/' + p(d.getMonth() + 1) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
}

function paintSync(msg) {
  const b = document.getElementById('nav-sync');
  if (!b) return;
  const when = document.getElementById('sync-when');
  if (!when) return;
  const cfg = syncCfg();
  if (msg) { when.textContent = msg; return; }
  if (!cfg.url) { when.textContent = 'الإعداد مطلوب'; return; }
  when.textContent = fmtWhen(lastSyncAt());
}

/* ---------- نافذة نتيجة المزامنة ---------- */

function batchTime() {
  const d = new Date();
  const p = x => String(x).padStart(2, '0');
  return p(d.getDate()) + '/' + p(d.getMonth() + 1) + '/' + d.getFullYear()
    + ' — ' + p(d.getHours()) + ':' + p(d.getMinutes());
}

/* إغلاق نافذة السجل: دالة عامة عشان تشتغل من onclick ومن زر الرجوع في أندرويد.
   بتخفي وبتحذف العنصر من الصفحة كمان (بعض نسخ WebView على أندرويد بتفضل
   ترسم الطبقات الثابتة لو الصفحة متزحزحة، فالحذف بيضمن إنها تختفي). */
let SLG_HTML = '';
function closeSyncLog() {
  const box = document.getElementById('slg');
  if (!box) return '0';
  SLG_HTML = box.outerHTML;
  box.hidden = true;
  box.style.display = 'none';
  box.setAttribute('aria-hidden', 'true');
  document.body.classList.remove('modal');
  box.remove();
  return '1';
}
function openSyncLogBox() {
  let box = document.getElementById('slg');
  if (!box && SLG_HTML) {
    const tmp = document.createElement('div');
    tmp.innerHTML = SLG_HTML;
    box = tmp.firstElementChild;
    if (box) document.body.appendChild(box);
  }
  if (!box) return null;
  box.style.display = '';
  box.setAttribute('aria-hidden', 'false');
  box.hidden = false;
  // ملاحظة: مش بنقفل تمرير الصفحة (overflow:hidden) عشان من السبب المعروف
  // في WebView على أندرويد اللي بيخلي الضغط يوصل لمكان تاني غير اللي شايفه.
  return box;
}
/* سطر تشخيص مؤقت: بيوضّح أي زرار اتضغط جوه النافذة */
function slgDiag(msg) {
  const box = document.getElementById('slg');
  if (!box) return;
  let d = document.getElementById('slgdiag');
  if (!d) {
    d = document.createElement('div');
    d.id = 'slgdiag';
    d.className = 'slgdiag';
    const body = document.getElementById('slgb');
    if (body && body.parentNode) body.parentNode.insertBefore(d, body);
  }
  d.textContent = msg;
  d.hidden = false;
}

/* للـWebView: ترجع '1' لو كانت النافذة مفتوحة واتقفلت */
function backPressed() {
  const box = document.getElementById('slg');
  if (box && !box.hidden) { closeSyncLog(); return '1'; }
  const cfg = document.getElementById('cfgmodal');
  if (cfg && !cfg.hidden) { closeCfg(); return '1'; }
  const form = document.getElementById('form');
  if (form && !form.hidden) { form.hidden = true; syncModal(); return '1'; }
  return '0';
}

/* سجل المزامنة كامل: كل الدفعات المحفوظة على التليفون */
/* في التطبيق مفيش زرار للسجل: النافذة بتظهر أوتوماتيك بعد المزامنة بس */
function openSyncLog() {
  const box = openSyncLogBox();
  if (!box) return;
  let data = null;
  try { data = call('syncLogTail'); } catch (e) { data = null; }
  const ttl = document.getElementById('slgtitle');
  if (ttl) ttl.textContent = 'سجل المزامنة';
  const hint0 = document.getElementById('slghint');
  const bs = (data && data.batches) || [];
  const sub = document.getElementById('slgsub');
  const body = document.getElementById('slgb');
  if (!bs.length) {
    if (hint0) hint0.hidden = true;
    if (sub) sub.textContent = '';
    if (body) body.innerHTML = '<div class="muted" style="padding:14px">لا يوجد سجل مزامنة بعد.</div>';
    return;
  }
  let html = '';
  let nOk = 0, nRej = 0;
  bs.forEach(b => {
    const rows = b.rows || [];
    const ok = rows.filter(r => r.status === 'ok');
    const rej = rows.filter(r => r.status !== 'ok');
    nOk += ok.length; nRej += rej.length;
    html += '<div class="slgbatch"><div class="slgbh"><b>' + esc(b.ts || '') + '</b><i></i></div>';
    html += syncLogCards(ok) + syncLogRejected(rej);
    html += '</div>';
  });
  if (sub) sub.textContent = bs.length + ' عملية مزامنة · ' + nOk + ' تغيير · ' + nRej + ' مرفوض';
  html = conflictHintHtml(bs.reduce((a, b) => a.concat(b.rows || []), [])) + html;
  if (body) body.innerHTML = html;
  if (hint0) hint0.hidden = !(body && body.scrollHeight > body.clientHeight + 4);
  box.hidden = false;
  document.body.classList.add('modal');
}

/* كارت واحد لكل سجل: السجل مرة واحدة وجواه كل الخانات اللي اتغيّرت */
function syncLogGroups(rows) {
  const out = [], map = new Map();
  (rows || []).forEach(r => {
    const key = (r.coll || '') + '|' + (r.title || '');
    let g = map.get(key);
    if (!g) { g = {title: r.title || '', rows: []}; map.set(key, g); out.push(g); }
    g.rows.push(r);
  });
  return out;
}
function syncLogValue(v) {
  return isBlank(v) ? 'فارغ' : v;
}
function syncLogCards(rows) {
  let html = '';
  syncLogGroups(rows).forEach(g => {
    const dirs = Array.from(new Set(g.rows.map(r => (r.direction === 'up' ? 'up' : 'down'))));
    const one = dirs.length === 1;
    const down = dirs[0] !== 'up';
    html += '<div class="slgchg">'
      + '<div class="slgch"><b>' + esc(g.title) + '</b>'
      + (one ? '<span class="slgdir ' + (down ? 'down' : 'up') + '">'
          + (down ? 'تم التنزيل من الكمبيوتر' : 'تم الرفع من التليفون') + '</span>' : '')
      + '</div>';
    g.rows.forEach(r => {
      const d = r.direction === 'up' ? 'up' : 'down';
      html += '<div class="slgln"><span class="k">' + esc(r.field || '—') + '</span>'
        + '<span class="old">' + esc(syncLogValue(r.old)) + '</span>'
        + '<span class="ar">←</span>' + ltrSpan(syncLogValue(r.new))
        + (one ? '' : ' <span class="slgdir ' + d + '">'
            + (d === 'up' ? 'تم الرفع من التليفون' : 'تم التنزيل من الكمبيوتر') + '</span>')
        + '</div>';
      if (r.conflict || (r.reason && /تعارض/.test(r.reason)))
        html += '<div class="slgcf">' + esc(r.reason || 'تعارض') + '</div>';
    });
    html += '</div>';
  });
  return html;
}
function syncLogRejected(rows) {
  if (!rows || !rows.length) return '';
  let html = '<div class="slgsec"><span>ما تم رفضه</span><i></i></div>';
  syncLogGroups(rows).forEach(g => {
    html += '<div class="slgrej"><div class="t">' + esc(g.title) + '</div>'
      + g.rows.map(r => '<div class="r">' + (r.field ? esc(r.field) + ': ' : '')
          + esc(r.reason || 'مرفوض') + '</div>').join('')
      + '</div>';
  });
  return html;
}

/* سطر تذكير واحد لو فيه تعارضات */
function conflictHintHtml(rows) {
  const has = (rows || []).some(r => r.conflict || (r.reason && /تعارض/.test(r.reason)));
  return has ? '<div class="slgmore">فيه تعارضات — تقدر ترفع كل البيانات من التليفون من شاشة الإعدادات.</div>' : '';
}

function ltrSpan(v) {
  return '<span class="slgv" dir="ltr">' + esc(v) + '</span>';
}

function showSyncLog(batch) {
  const box = openSyncLogBox();
  if (!box) return;
  const rows = (batch && batch.rows) || [];
  const okRows = rows.filter(r => r.status === 'ok');
  const rejRows = rows.filter(r => r.status !== 'ok');
  const ttl2 = document.getElementById('slgtitle');
  if (ttl2) ttl2.textContent = 'اكتملت المزامنة';
  document.getElementById('slgsub').textContent =
    (batch && batch.ts ? batch.ts + ' · ' : '') + okRows.length + ' تغييرات · ' + rejRows.length + ' مرفوضة';

  let html = syncLogCards(okRows) + syncLogRejected(rejRows);
  html = conflictHintHtml(rows) + html;
  document.getElementById('slgb').innerHTML = html || '<div class="muted" style="padding:14px">لا توجد تغييرات.</div>';
}

/* ---------- إعدادات المزامنة ---------- */

function openCfg() {
  const box = document.getElementById('cfgmodal');
  if (!box) return;
  const cfg = syncCfg();
  const u = document.getElementById('cfg-url');
  const t = document.getElementById('cfg-token');
  if (u) u.value = cfg.url || '';
  if (t) t.value = cfg.token || '';
  box.hidden = false;
  if (u) setTimeout(() => u.focus(), 30);
}

function closeCfg() {
  closeFullConfirm();
  const box = document.getElementById('cfgmodal');
  if (box) box.hidden = true;
}

function saveCfg() {
  const u = (document.getElementById('cfg-url') || {}).value || '';
  const t = (document.getElementById('cfg-token') || {}).value || '';
  const url = u.trim().replace(/\/+$/, '');
  const token = t.trim();
  if (!url) { toast('اكتب عنوان الكمبيوتر'); return; }
  localStorage.setItem(SYNC_URL, url);
  rememberUrl(url);
  if (!CFG_HIDE_TOKEN) {
    if (!token) { toast('الصق رمز المزامنة'); return; }
    localStorage.setItem(SYNC_TOKEN, token);
  }
  closeCfg();
  paintSync();
  toast('تم حفظ إعدادات المزامنة');
}

document.addEventListener('DOMContentLoaded', () => {
  const b = document.getElementById('nav-sync');
  if (b) b.addEventListener('click', syncNow);
  const c = document.getElementById('nav-cfg');
  if (c) {
    c.addEventListener('click', openCfg);
    if (CFG_URL_ONLY_ON_FAILURE) c.style.display = 'none';
  }
  const fu = document.getElementById('cfg-full');
  if (fu) fu.addEventListener('click', openFullConfirm);
  const fyes = document.getElementById('cfg-confirm-yes');
  if (fyes) fyes.addEventListener('click', fullUpload);
  const fno = document.getElementById('cfg-confirm-no');
  if (fno) fno.addEventListener('click', closeFullConfirm);
  const bk = document.getElementById('nav-backup');
  if (bk) bk.addEventListener('click', doBackup);
  const rc = document.getElementById('nav-recovery');
  if (rc) rc.addEventListener('click', doRecovery);
  const sv = document.getElementById('cfg-save');
  if (sv) sv.addEventListener('click', saveCfg);
  const cl = document.getElementById('cfg-close');
  if (cl) cl.addEventListener('click', closeCfg);
  const md = document.getElementById('cfgmodal');
  if (md) md.addEventListener('click', e => { if (e.target === md) closeCfg(); });

  // إغلاق النافذة بأكتر من مسار: onclick على الزرارين + مستمع على المستند + الضغط على الخلفية
  document.addEventListener('click', e => {
    const t = e.target;
    if (!t || !t.closest) return;
    if (t.closest('#slgok')) { slgDiag('تم الضغط: حسنًا'); closeSyncLog(); return; }
    if (t.closest('#slgx')) { slgDiag('تم الضغط: ✕'); closeSyncLog(); return; }
    if (t.id === 'slg') { slgDiag('تم الضغط: الخلفية'); closeSyncLog(); }
  }, true);
  paintSync();
});
