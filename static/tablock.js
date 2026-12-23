/* تاب واحد بس.
   البرنامج بيفتح تاب واحد في المتصفح، والتاب ده لوحده اللي بياخد القفل من السيرفر.
   أي تاب تاني — عنوان متنسوخ من شريط العنوان، تاب جديد، أو العنوان مكتوب بالإيد —
   بيقفل على طول برسالة، ومابيوصلش لأي بيانات: كل طلبات البيانات محتاجة توكن التاب.
   الملف ده بيتحمّل قبل أي سكربت في الصفحة، عشان مايفوتش أي طلب. */
(function () {
  var MSG = 'البرنامج مفتوح في تاب تاني. اقفل التاب ده وارجع للتاب اللي فتحه البرنامج، أو دوس على أيقونة البرنامج من جديد.';
  var KEY = 'wells_tab';
  var K = new URLSearchParams(location.search).get('k');
  var tab = null;

  function block() {
    try { window.stop(); } catch (e) {}
    try {
      document.documentElement.innerHTML =
        '<head><meta charset="utf-8"><title>آبار مؤسسة أمة واحدة</title></head>' +
        '<body dir="rtl" style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;' +
        'background:#f4f6f5;color:#17302a;font-family:system-ui,\'Segoe UI\',Tahoma,sans-serif">' +
        '<div style="max-width:520px;margin:16px;padding:26px 24px;background:#fff;border:1px solid #dfe6e2;' +
        'border-radius:14px;text-align:center;line-height:1.9;font-size:16px">' + MSG + '</div></body>';
    } catch (e) {}
  }

  /* طلب متزامن: لازم نعرف الرد قبل ما أي سكربت تاني في الصفحة يشتغل */
  function postSync(url, body) {
    try {
      var x = new XMLHttpRequest();
      x.open('POST', url, false);
      x.setRequestHeader('Content-Type', 'application/json');
      x.send(JSON.stringify(body || {}));
      return JSON.parse(x.responseText || '{}');
    } catch (e) {
      return { ok: false };
    }
  }

  function post(url, body) {
    try {
      return fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' },
                          body: JSON.stringify(body || {}), cache: 'no-store' })
        .then(function (r) { return r.json().catch(function () { return {}; }); })
        .catch(function () { return { ok: false }; });
    } catch (e) {
      return Promise.resolve({ ok: false });
    }
  }

  try { tab = sessionStorage.getItem(KEY); } catch (e) {}

  if (tab) {
    /* إعادة تحميل نفس التاب: التوكن في sessionStorage، فبتفضل شغالة */
    if (!postSync('/api/tab/beat', { tab: tab }).ok) { block(); return; }
  } else if (K) {
    /* أول فتح: التوكن جاي في العنوان من البرنامج، وبيتحرق بعد أول استخدام */
    var r = postSync('/api/tab/claim', { k: K });
    if (!r || !r.ok) { block(); return; }
    tab = r.tab;
    try { sessionStorage.setItem(KEY, tab); } catch (e) {}
    try { history.replaceState(null, '', location.pathname + location.hash); } catch (e) {}
  } else {
    block();
    return;
  }

  /* كل طلبات البيانات بقت مرفوعة بتوكن التاب */
  var rawFetch = window.fetch;
  window.fetch = function (u, o) {
    o = o || {};
    try {
      var h = new Headers(o.headers || {});
      h.set('X-Wells-Tab', tab);
      o.headers = h;
    } catch (e) {}
    return rawFetch.call(this, u, o);
  };

  /* روابط التنزيل (تصدير Excel والنسخة الاحتياطية) بتحتاج التوكن في العنوان */
  window.wellsTabUrl = function (u) {
    if (!u) return u;
    return u + (u.indexOf('?') < 0 ? '?' : '&') + 'tab=' + encodeURIComponent(tab);
  };
  document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest && e.target.closest('a[href^="/export.xlsx"]');
    if (a) a.href = window.wellsTabUrl('/export.xlsx');
  }, true);

  /* نبض كل 3 ثواني: بيخلي القفل مع التاب ده، وبيتحرر لوحده لو التاب اتقفل */
  /* مفيش تحرير للقفل عند الخروج: التاب بيرجع بعد إعادة التحميل بنفس التوكن،
     والقفل بيطير لوحده في السيرفر بعد 8 ثواني من غير نبض (لو التاب أو المتصفح اتقفل). */
  setInterval(function () { post('/api/tab/beat', { tab: tab }); }, 2500);
})();
