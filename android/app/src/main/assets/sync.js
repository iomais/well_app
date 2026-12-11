/* المزامنة: القاعدة المحلية هي الأساس (التطبيق شغال أوفلاين بالكامل).
   الزرار بيسحب الجديد من سيرفر الكمبيوتر (لوكال هوست على نفس الواي فاي)
   ويرفع اللي اتغيّر محلياً. مفيش أي سيرفر على النت ولا مفاتيح جوه التطبيق. */

const SYNC_SHADOW = 'wells.sync.shadow';   // شكل الداتا آخر مرة اتزامنت
const SYNC_AT = 'wells.sync.at';           // وقت آخر مزامنة ناجحة
const SYNC_URL = 'wells.sync.url';         // عنوان الموقع
const SYNC_TOKEN = 'wells.sync.token';     // توكن المزامنة

const COLLS = ['wells', 'inventory', 'purchases', 'issues', 'waitlist'];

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

const canon = v => {
  if (Array.isArray(v)) return '[' + v.map(canon).join(',') + ']';
  if (v && typeof v === 'object') {
    return '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + canon(v[k])).join(',') + '}';
  }
  return JSON.stringify(normScalar(v));
};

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
    out[c] = (local[c] || [])
      .filter(r => canon(r) !== canon(old[r.n]))
      .map(r => (old[r.n] ? r : Object.assign({}, r, {new: true})));
  }
  return out;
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
  if (!cfg.url) throw new Error('عنوان الكمبيوتر لسه مش متظبط');
  const r = await fetch(cfg.url + '/api/sync/pull', {
    headers: cfg.token ? {'Authorization': 'Bearer ' + cfg.token} : {}
  });
  if (r.status === 401) throw new Error('الرفع مرفوض من السيرفر');
  if (!r.ok) throw new Error('سيرفر الكمبيوتر رد بخطأ (' + r.status + ')');
  return await r.json();
}

async function sitePush(changes) {
  const cfg = syncCfg();
  if (!cfg.url) throw new Error('عنوان الكمبيوتر لسه مش متظبط');
  const r = await fetch(cfg.url + '/api/sync/push', {
    method: 'POST',
    headers: Object.assign({'Content-Type': 'application/json'},
      cfg.token ? {'Authorization': 'Bearer ' + cfg.token} : {}),
    body: JSON.stringify({rows: changes})
  });
  if (r.status === 401) throw new Error('الرفع مرفوض من السيرفر');
  if (!r.ok) throw new Error('سيرفر الكمبيوتر رد بخطأ (' + r.status + ')');
  return await r.json();
}

/* ---------- العملية كلها ---------- */

let syncing = false;

async function syncNow() {
  if (syncing) return;
  if (!bridge() || typeof bridge().syncSnapshot !== 'function') {
    toast('المزامنة مش متاحة هنا');
    return;
  }
  const cfgNow = syncCfg();
  if (!cfgNow.url) {
    openCfg();
    toast('محتاج تحدد عنوان الكمبيوتر الأول');
    return;
  }
  syncing = true;
  paintSync('syncing...');
  try {
    const local = call('syncSnapshot');
    const shadow = shadowLoad();

    // 1) التغييرات المحلية الأول (مقارنة بآخر مزامنة) — قبل السحب
    const changes = localChanges(local, shadow);

    // 2) نسحب، وما نغطيش الصفوف اللي اتعدّلت محلياً بنسخة السيرفر
    const remote = await sitePull();
    const {apply, count} = mergeRemote(local, remote, protectRows(changes));
    if (count) {
      checkBridge(call('syncApply', JSON.stringify(apply)), 'حفظ اللي نزل من الموقع');
    }

    // 3) نرفع اللي اتغيّر محلياً فعلاً (الجديد بياخد رقم من الموقع)
    let sent = {changed: 0, map: {}};
    if (anyChanges(changes)) {
      sent = await sitePush(changes);
      if (sent && sent.map && Object.keys(sent.map).length) {
        checkBridge(call('syncRemap', JSON.stringify(sent.map)), 'ترقيم الصفوف الجديدة');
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
    const up = (sent && sent.changed) || 0;
    toast('تمت المزامنة' + (count ? ' — نزل ' + count : '') + (up ? ' — رفع ' + up : ''));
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
    return 'مش قادر أوصل للكمبيوتر — اتأكد إن السيرفر شغال، وإن التليفون على نفس الواي فاي، وإن العنوان في Settings صح';
  }
  return msg || 'حصل خطأ في المزامنة';
}


/* ---------- Backup / Recovery ---------- */

function doBackup() {
  try { call('backup'); toast('اختار مكان حفظ النسخة'); }
  catch (e) { toast(String(e.message || e)); }
}

function doRecovery() {
  try { call('recovery'); toast('اختار ملف النسخة'); }
  catch (e) { toast(String(e.message || e)); }
}

/* ---------- الزرار ---------- */

function fmtWhen(iso) {
  if (!iso) return 'لسه ما اتعملتش';
  const d = new Date(iso);
  if (isNaN(d)) return 'لسه ما اتعملتش';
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
  if (!cfg.url) { when.textContent = 'setup needed'; return; }
  when.textContent = fmtWhen(lastSyncAt());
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
  if (!CFG_HIDE_TOKEN) {
    if (!token) { toast('الصق كود المزامنة'); return; }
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
  paintSync();
});
