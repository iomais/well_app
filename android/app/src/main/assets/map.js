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
      <button type="button" class="btn" id="map-close">إغلاق</button>
      <div class="maptitle">أماكن الآبار</div>
    </div>
    <div class="mapnote" id="map-note"></div>
    <div id="mapcanvas"></div>`;
  document.body.appendChild(box);
  box.querySelector('#map-close').addEventListener('click', closeMap);
  return box;
}

function popupHtml(r) {
  const p = dms(r.location);
  const line = (k, v) => (v === null || v === undefined || String(v).trim() === '')
    ? '' : `<div class="mrow"><span>${k}</span><b>${esc(v)}</b></div>`;
  const gmap = p ? `<a class="mgo" href="https://www.google.com/maps?q=${p.lat},${p.lng}">افتح في خرائط جوجل</a>` : '';
  return `<div class="mpop">
    <div class="mhead">${esc(r.well_name || 'بئر')}${r.well_no ? ' — رقم ' + esc(r.well_no) : ''}</div>
    ${line('القرية', r.village)}
    ${line('الحي', r.area)}
    ${line('الإمام', r.imam)}
    ${line('تليفون الإمام', r.imam_phone)}
    ${line('العمق', r.depth)}
    ${line('آخر مرور', r.last_visit)}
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
    + (missing > 0 ? ` — و<b>${missing}</b> بئر من غير إحداثيات` : '');

  if (!pts.length) {
    box.querySelector('#mapcanvas').innerHTML =
      '<div class="mapempty">مفيش ولا بئر عنده إحداثيات في الداتا.</div>';
    return;
  }

  if (!mapObj) {
    mapObj = L.map(box.querySelector('#mapcanvas'), {zoomControl: true, attributionControl: true});
    const layer = L.tileLayer(MAP_TILE, {maxZoom: 19, attribution: MAP_ATTRIB}).addTo(mapObj);
    let failed = 0;
    layer.on('tileerror', () => {
      failed += 1;
      if (failed === 3) {
        note.innerHTML += ' <span class="mapoff">الخريطة محتاجة نت لتحميل الصورة — '
          + 'الدبابيس موجودة بس الخلفية مش هتظهر.</span>';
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
