/* الخريطة: كل الآبار اللي عندها إحداثيات على خريطة واحدة.
   البلاطات (tiles) بتيجي من OpenStreetMap وبتتحتاج نت.
   البيانات نفسها محلية، والدبوس بيفتح بيانات البئر. */

const MAP_TILE = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const MAP_ATTRIB = '&copy; OpenStreetMap';

let mapObj = null;

function mapOverlay() {
  let box = document.getElementById('mapview');
  if (box) return box;
  box = document.createElement('div');
  box.id = 'mapview';
  box.hidden = true;
  box.innerHTML = `
    <div class="mapbar">
      <button type="button" class="mapicon" id="map-me" title="مكاني" aria-label="مكاني">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
             stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="3"/><path d="M12 2v3"/><path d="M12 19v3"/>
          <path d="M2 12h3"/><path d="M19 12h3"/>
        </svg>
      </button>
      <div class="maptitle">أماكن الآبار</div>
      <button type="button" class="mapicon" id="map-close" title="إغلاق" aria-label="إغلاق">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
             stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M6 6l12 12"/><path d="M18 6L6 18"/>
        </svg>
      </button>
    </div>
    <div class="mapnote" id="map-note"></div>
    <div id="mapcanvas"></div>`;
  document.body.appendChild(box);
  box.querySelector('#map-close').addEventListener('click', closeMap);
  box.querySelector('#map-me').addEventListener('click', locateMe);
  return box;
}

function popupHtml(r) {
  const p = dms(r.location);
  const line = (k, v) => blank(v) ? '' : `<div class="mrow"><span>${k}</span><b>${esc(v)}</b></div>`;
  const gmap = p ? `<a class="mgo" href="https://www.google.com/maps?q=${p.lat},${p.lng}">افتح في خرائط جوجل</a>` : '';
  return `<div class="mpop">
    <div class="mhead">${esc(blank(r.well_name) ? 'بئر' : r.well_name)}${blank(r.well_no) ? '' : ' — رقم ' + esc(r.well_no)}</div>
    ${line('القرية', r.village)}
    ${line('الحي', r.area)}
    ${line('الإمام', r.imam)}
    ${line('هاتف الإمام', r.imam_phone)}
    ${line('العمق', numText(r.depth))}
    ${line('آخر مرور', blank(r.last_visit) ? '' : fmtDate(r.last_visit))}
    ${gmap}
  </div>`;
}

function openMap() {
  const box = mapOverlay();
  box.hidden = false;
  document.body.classList.add('modal');

  const pts = [];
  (rows || []).forEach(r => {
    const p = dms(r.location);
    if (p) pts.push({r, p});
  });
  const missing = (rows || []).length - pts.length;

  const note = box.querySelector('#map-note');
  note.innerHTML = `<b>${pts.length}</b> بئر على الخريطة`
    + (missing > 0 ? ` — و<b>${missing}</b> بئر بدون إحداثيات` : '');

  if (!pts.length) {
    box.querySelector('#mapcanvas').innerHTML =
      '<div class="mapempty">لا يوجد أي بئر له إحداثيات في البيانات.</div>';
    return;
  }

  if (!mapObj) {
    mapObj = L.map(box.querySelector('#mapcanvas'), {zoomControl: true, attributionControl: true});
    const layer = L.tileLayer(MAP_TILE, {maxZoom: 19, attribution: MAP_ATTRIB}).addTo(mapObj);
    let failed = 0;
    layer.on('tileerror', () => {
      failed += 1;
      if (failed === 3) {
        note.innerHTML += ' <span class="mapoff">الخريطة تحتاج إنترنت لتحميل الصورة — '
          + 'الدبابيس ظاهرة، لكن خلفية الخريطة لن تظهر.</span>';
      }
    });
    mapObj.offlineLayer = layer;
  } else {
    mapObj.eachLayer(l => { if (l instanceof L.CircleMarker) mapObj.removeLayer(l); });
  }

  const bounds = [];
  pts.forEach(({r, p}) => {
    const m = L.circleMarker([p.lat, p.lng], {
      radius: 7, weight: 2, color: '#0f6b57', fillColor: '#2fae8f', fillOpacity: .9
    }).addTo(mapObj);
    m.bindPopup(popupHtml(r), {maxWidth: 260});
    bounds.push([p.lat, p.lng]);
  });
  if (bounds.length === 1) mapObj.setView(bounds[0], 13);
  else mapObj.fitBounds(bounds, {padding: [30, 30]});

  // لازم invalidateSize بعد ما العنصر يبان
  setTimeout(() => mapObj.invalidateSize(), 120);

  // لو وافق على الموقع قبل كده، بنحط العلامة بهدوء من غير ما نحرّك الخريطة
  try {
    if (localStorage.getItem('wells.loc.ok') === '1') {
      const b = bridge();
      if (b && typeof b.askLocation === 'function') { locQuiet = true; call('askLocation'); }
    }
  } catch (e) { /* مش مشكلة */ }
}

function closeMap() {
  const box = document.getElementById('mapview');
  if (box) box.hidden = true;
  document.body.classList.remove('modal');
}

document.addEventListener('DOMContentLoaded', () => {
  const b = document.getElementById('nav-map');
  if (b) b.addEventListener('click', openMap);
});


/* ---------- مكاني ---------- */
let meLayer = null;
let locQuiet = false;   // لو true: بنعرض العلامة من غير ما نحرّك الخريطة

function meNote(msg) {
  const n = document.getElementById('map-note');
  if (n) n.innerHTML = msg;
}

function failMe(code) {
  try { if (code === 'permission' || code === 'denied') localStorage.removeItem('wells.loc.ok'); } catch (e) {}
  const map = {
    permission: 'تم رفض إذن الموقع — يجب السماح للتطبيق بالوصول إلى الموقع من إعدادات الهاتف.',
    gps_off: 'خدمة الموقع (GPS) مغلقة على الهاتف — افتحها من إعدادات الهاتف.',
    noprovider: 'الهاتف لا يعطي قراءة موقع الآن.',
    timeout: 'لم تصل قراءة للموقع — حاول مرة أخرى في مكان مكشوف.'
  };
  meNote(map[code] || 'تعذّر تحديد موقعك الآن.');
}

function showMe(lat, lng, acc, age) {
  try { localStorage.setItem('wells.loc.ok', '1'); } catch (e) {}
  if (!mapObj) return;
  if (meLayer) { mapObj.removeLayer(meLayer); meLayer = null; }
  const g = L.layerGroup();
  if (acc && acc > 0) {
    L.circle([lat, lng], {radius: acc, color: '#1a73e8', weight: 1, fillColor: '#1a73e8', fillOpacity: .12}).addTo(g);
  }
  L.circleMarker([lat, lng], {
    radius: 8, weight: 3, color: '#fff', fillColor: '#1a73e8', fillOpacity: 1
  }).addTo(g);
  g.addTo(mapObj);
  meLayer = g;
  if (locQuiet) return;   // من غير ما نغيّر عرض الخريطة
  mapObj.setView([lat, lng], Math.max(mapObj.getZoom(), 15));
  const d = (acc && acc > 0) ? ' — دقة حوالي ±' + Math.round(acc) + ' متر' : '';
  const t = (age && age > 60) ? ' (آخر قراءة قبل ' + Math.round(age / 60) + ' دقيقة)' : '';
  meNote('موقعك مُعلَّم بالأزرق' + d + t);
}

function locateMe() {
  locQuiet = false;
  meNote('جارٍ تحديد موقعك...');
  const b = bridge();
  if (b && typeof b.askLocation === 'function') {
    try { call('askLocation'); } catch (e) { failMe('noprovider'); }
    setTimeout(() => { if (meNote.textContent && document.getElementById('map-note').innerHTML === 'جارٍ تحديد موقعك...') failMe('timeout'); }, 15000);
    return;
  }
  // بديل للمتصفح (لو اتفتحت الصفحة على الكمبيوتر)
  if (navigator.geolocation) {
    navigator.geolocation.getCurrentPosition(
      p => showMe(p.coords.latitude, p.coords.longitude, p.coords.accuracy, 0),
      () => failMe('permission'),
      {enableHighAccuracy: true, timeout: 15000, maximumAge: 60000}
    );
  } else {
    failMe('noprovider');
  }
}

/* الجسر بينده الدالة دي لما يجيب قراءة الموقع */
window.onMyLocation = function (json) {
  let j = json;
  if (typeof j === 'string') { try { j = JSON.parse(j); } catch (e) { j = {}; } }
  if (!j || j.error) { failMe(j && j.error); return; }
  if (typeof j.lat === 'number' && typeof j.lng === 'number') {
    showMe(j.lat, j.lng, j.acc, j.age);
  }
};
