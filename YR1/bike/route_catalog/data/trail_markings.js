// trail_markings.js
// =================
// סימוני שבילים (נוסף 26.12.2026): ⚫ קטע קשה מאוד (קטע שחלק גדול מהרוכבים לא יכולים
// לרכוב בו) ו-⚠️ מכשול נקודתי (מדרגת סלע, מים עמוקים, שער סגור...). הסימון שייך
// לשביל ולא למסלול, וחל בשני הכיוונים. נטען אחרי leaflet.js.
//
// מקור הנתונים: data/trail-markings.json, שנבנה ע"י
// GPX_files/scripts/sync_trail_markings.py מהלשונית "סימוני שבילים" בגיליון ההערות.
// הסקריפט כבר חישב לכל מסלול איפה עובר בו כל סימון (מטרים מתחילת המסלול) -
// כאן רק מציירים ומציגים:
//   { markings: [{type:'section'|'point', note, date:'YYYY-MM-DD', coords:[[lat,lon],...], length_m}],
//     routes: { "<id>": [{m:<אינדקס סימון>, from_m, to_m} | {m, at_m}] } }
//
// המיקומים נמדדים על נקודות קובץ ה-GPX כמו שהן, מקטעים סמוכים מאוחדים
// (RouteEditor.joinCloseSegments), ובין מקטעים נפרדים לא נוסף מרחק - אותה שיטה
// כמו route_km_markers.js, כך שהק"מ בכרטיס תואם לסימוני הקילומטרים במפה.
(function () {
  var data = { markings: [], routes: {} };
  var routeCounts = {};      // אינדקס סימון -> בכמה מסלולים בקטלוג הוא עובר
  var shownByRoute = {};     // אינדקס סימון -> כמה מסלולים טעונים מציירים אותו כרגע (ראו drawForRoute)
  var standaloneLayers = []; // שכבות "סימוני שבילים" שעל מפה כרגע
  var STANDALONE_MIN_ZOOM = 11;
  var OVERLAY_KEY = 'bikeTrailMarks';
  var OVERLAY_NAME = '⚫ קטעים קשים ומכשולים';
  var R_M = 6371008.8;

  var css = document.createElement('style');
  css.textContent =
    '.trail-mark-icon{background:none;border:none}' +
    '.trail-mark-icon span{position:absolute;left:0;top:0;transform:translate(-50%,-50%);width:24px;height:24px;' +
      'border-radius:50%;background:#fff;border:2px solid #111;display:flex;align-items:center;justify-content:center;' +
      'font-size:13px;line-height:1;box-shadow:0 1px 4px rgba(0,0,0,.5)}' +
    '.trail-mark-popup b{display:block;margin-bottom:2px}' +
    '.trail-mark-popup .tm-meta{color:#5C7A6B;font-size:.85em}';
  document.head.appendChild(css);

  function load(url) {
    return fetch(url, { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (d && Array.isArray(d.markings) && d.routes && typeof d.routes === 'object') data = d;
        routeCounts = {};
        Object.keys(data.routes).forEach(function (rid) {
          var seen = {};
          data.routes[rid].forEach(function (h) {
            if (!seen[h.m]) { seen[h.m] = true; routeCounts[h.m] = (routeCounts[h.m] || 0) + 1; }
          });
        });
        refreshStandalone();
      })
      .catch(function () {});
  }

  // סימוני המסלול, כל אחד עם הסימון המלא: [{mark, from_m, to_m} | {mark, at_m}], לפי הסדר לאורך המסלול
  function forRoute(routeId) {
    return (data.routes[String(routeId)] || []).map(function (h) {
      var o = { mark: data.markings[h.m], idx: h.m };
      if (h.at_m !== undefined) o.at_m = h.at_m; else { o.from_m = h.from_m; o.to_m = h.to_m; }
      return o;
    }).filter(function (o) { return o.mark; });
  }

  function formatDate(iso) {
    var p = (iso || '').split('-');
    return p.length === 3 ? (+p[2]) + '.' + (+p[1]) + '.' + p[0] : (iso || '');
  }
  function km(m) { return (m / 1000).toFixed(1); }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function label(o) {
    return o.mark.type === 'section' ? '⚫ קטע קשה מאוד' : '⚠️ מכשול';
  }
  function where(o) {
    return o.mark.type === 'section'
      ? 'מק"מ ' + km(o.from_m) + ' עד ק"מ ' + km(o.to_m) + ' (' + km(o.to_m - o.from_m) + ' ק"מ)'
      : 'בק"מ ' + km(o.at_m);
  }

  // תגית קצרה לשורת הכותרת בכרטיס - '' כשאין סימונים
  function badgeHtml(routeId) {
    var list = forRoute(routeId);
    if (!list.length) return '';
    var s = list.filter(function (o) { return o.mark.type === 'section'; }).length;
    var p = list.length - s;
    var parts = [];
    if (s) parts.push('⚫ ' + s);
    if (p) parts.push('⚠️ ' + p);
    return ' <span class="badge badge-trail-mark" title="קטעים קשים מאוד ומכשולים לאורך המסלול">' + parts.join(' · ') + '</span>';
  }

  // רשימה לפרטי הכרטיס - '' כשאין סימונים
  function listHtml(routeId) {
    var list = forRoute(routeId);
    if (!list.length) return '';
    return '<div class="trail-marks"><strong>קטעים קשים ומכשולים:</strong><ul>' +
      list.map(function (o) {
        return '<li>' + label(o) + ' · ' + where(o) +
          (o.mark.note ? ' · ' + escapeHtml(o.mark.note) : '') +
          ' <span class="tm-date">(עודכן ' + formatDate(o.mark.date) + ')</span></li>';
      }).join('') + '</ul></div>';
  }

  function popupHtml(o) {
    return '<div class="trail-mark-popup"><b>' + label(o) + '</b>' +
      (o.mark.note ? escapeHtml(o.mark.note) + '<br>' : '') +
      '<span class="tm-meta">' + where(o) + ' · עודכן ' + formatDate(o.mark.date) + '</span></div>';
  }

  function distM(a, b) {
    var toRad = Math.PI / 180;
    var dLat = (b.lat - a.lat) * toRad, dLon = (b.lon - a.lon) * toRad;
    var s = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
            Math.cos(a.lat * toRad) * Math.cos(b.lat * toRad) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    return 2 * R_M * Math.asin(Math.min(1, Math.sqrt(s)));
  }

  // segments: מערך מקטעים של {lat,lon} (אחרי joinCloseSegments) -> [{seg, pos}] לכל נקודה
  function withPositions(segments) {
    var pos = 0;
    return segments.map(function (seg) {
      return seg.map(function (p, i) {
        if (i > 0) pos += distM(seg[i - 1], p);
        return { lat: p.lat, lon: p.lon, pos: pos };
      });
    });
  }

  function interp(a, b, pos) {
    var t = b.pos === a.pos ? 0 : (pos - a.pos) / (b.pos - a.pos);
    return [a.lat + t * (b.lat - a.lat), a.lon + t * (b.lon - a.lon)];
  }

  // נקודות הקו בין from ל-to (מטרים) - [] אם הטווח לא נמצא במקטע אחד
  function pathBetween(posSegs, from, to) {
    for (var s = 0; s < posSegs.length; s++) {
      var seg = posSegs[s];
      if (!seg.length || from < seg[0].pos - 1 || to > seg[seg.length - 1].pos + 1) continue;
      var out = [];
      for (var i = 0; i < seg.length - 1; i++) {
        var a = seg[i], b = seg[i + 1];
        if (b.pos < from || a.pos > to) continue;
        if (!out.length) out.push(interp(a, b, Math.max(from, a.pos)));
        if (b.pos <= to) out.push([b.lat, b.lon]);
        else { out.push(interp(a, b, to)); break; }
      }
      if (out.length >= 2) return out;
    }
    return [];
  }

  function pointAt(posSegs, at) {
    var p = pathBetween(posSegs, at, at + 0.01);
    return p.length ? p[0] : null;
  }

  function onMarkClick(map, layer, o, isEditing) {
    layer.on('click', function (e) {
      // במצב עריכה הלחיצה ממשיכה למפה (הצמדה לקו), בלי חלונית
      if (isEditing && isEditing()) return;
      L.DomEvent.stopPropagation(e);
      L.popup().setLatLng(e.latlng).setContent(popupHtml(o)).openOn(map);
    });
  }

  // מצייר את סימוני המסלול על המפה ומחזיר את השכבות (כדי שהסתרת המסלול במקרא
  // תסתיר גם אותן). isEditing - פונקציה אופציונלית: true = לא לפתוח חלונית בלחיצה.
  function drawForRoute(map, routeId, segments, isEditing) {
    var list = forRoute(routeId);
    if (!list.length || !segments || !segments.length) return [];
    var posSegs = withPositions(segments);
    var layers = [];
    list.forEach(function (o) {
      if (o.mark.type === 'section') {
        var path = pathBetween(posSegs, o.from_m, o.to_m);
        if (path.length < 2) return;
        var casing = L.polyline(path, { color: '#fff', weight: 10, opacity: 0.9, interactive: false }).addTo(map);
        var line = trackShown(L.polyline(path, { color: '#111', weight: 6, opacity: 0.95 }), o.idx).addTo(map);
        onMarkClick(map, line, o, isEditing);
        layers.push(casing, line);
        [path[0], path[path.length - 1]].forEach(function (ll) {
          var end = L.marker(ll, { icon: icon('⚫') }).addTo(map);
          onMarkClick(map, end, o, isEditing);
          layers.push(end);
        });
      } else {
        var ll = pointAt(posSegs, o.at_m);
        if (!ll) return;
        var mk = trackShown(L.marker(ll, { icon: icon('⚠️'), zIndexOffset: 500 }), o.idx).addTo(map);
        onMarkClick(map, mk, o, isEditing);
        layers.push(mk);
      }
    });
    return layers;
  }

  // סימון שמצויר דרך מסלול טעון נספר כל עוד השכבה שלו על המפה (גם הסתרה במקרא
  // מורידה אותה) - בזמן הזה השכבה העצמאית לא מציירת אותו, כדי שלא יופיע פעמיים.
  function trackShown(layer, idx) {
    layer.on('add', function () { shownByRoute[idx] = (shownByRoute[idx] || 0) + 1; refreshStandalone(); });
    layer.on('remove', function () { shownByRoute[idx] = Math.max(0, (shownByRoute[idx] || 0) - 1); refreshStandalone(); });
    return layer;
  }

  // --- שכבת "סימוני שבילים" עצמאית (נוסף 26.12.2026) ---
  // כל הסימונים, גם בלי שנטען מסלול - מהקו שנשמר לכל קטע (line, ראו
  // sync_trail_markings.py) ומנקודת המכשול. מוצגת מזום STANDALONE_MIN_ZOOM ומעלה,
  // ואפשר לכבות אותה בכפתור שכבות המפה (BikeBaseMaps.addTo(map, overlay(...))).
  var refreshTimer = null;
  function refreshStandalone() {
    if (refreshTimer) return;
    refreshTimer = setTimeout(function () {
      refreshTimer = null;
      standaloneLayers.forEach(function (l) { l._redraw(); });
    }, 0);
  }

  function standalonePopupHtml(m, idx) {
    var n = routeCounts[idx] || 0;
    return '<div class="trail-mark-popup"><b>' + (m.type === 'section' ? '⚫ קטע קשה מאוד' : '⚠️ מכשול') + '</b>' +
      (m.note ? escapeHtml(m.note) + '<br>' : '') +
      '<span class="tm-meta">' + (m.type === 'section' && m.length_m ? 'אורך ' + km(m.length_m) + ' ק"מ · ' : '') +
      'עודכן ' + formatDate(m.date) + (n ? ' · עובר ב-' + n + ' מסלולים בקטלוג' : '') + '</span></div>';
  }

  var StandaloneLayer = window.L ? L.LayerGroup.extend({
    initialize: function (isEditing) {
      L.LayerGroup.prototype.initialize.call(this);
      this._isEditing = isEditing;
    },
    onAdd: function (map) {
      L.LayerGroup.prototype.onAdd.call(this, map);
      this._map = map;
      // load - מפה שנוצרה בלי מיקום (הקטלוג קובע אותו רק אחרי טעינת המסלולים).
      // הציור נדחה בצעד אחד: בזמן הטעינה הראשונה של המפה עוד אין למצייר הקווים של
      // Leaflet גבולות, וקו שנוסף אז זורק שגיאה (ומפיל גם את ציור המסלול עצמו).
      map.on('zoomend load', refreshStandalone);
      standaloneLayers.push(this);
      refreshStandalone();
    },
    onRemove: function (map) {
      map.off('zoomend load', refreshStandalone);
      standaloneLayers = standaloneLayers.filter(function (l) { return l !== this; }, this);
      this.clearLayers();
      L.LayerGroup.prototype.onRemove.call(this, map);
    },
    _redraw: function () {
      this.clearLayers();
      var map = this._map, isEditing = this._isEditing, self = this;
      if (!map || !map._loaded || map.getZoom() < STANDALONE_MIN_ZOOM) return;
      data.markings.forEach(function (m, idx) {
        if (shownByRoute[idx]) return;
        var html = standalonePopupHtml(m, idx);
        var click = function (layer) {
          layer.on('click', function (e) {
            if (isEditing && isEditing()) return;
            L.DomEvent.stopPropagation(e);
            L.popup().setLatLng(e.latlng).setContent(html).openOn(map);
          });
          return layer;
        };
        if (m.type === 'section') {
          var path = m.line || m.coords;
          if (!path || path.length < 2) return;
          self.addLayer(L.polyline(path, { color: '#fff', weight: 10, opacity: 0.9, interactive: false }));
          self.addLayer(click(L.polyline(path, { color: '#111', weight: 6, opacity: 0.95 })));
          [path[0], path[path.length - 1]].forEach(function (ll) {
            self.addLayer(click(L.marker(ll, { icon: icon('⚫') })));
          });
        } else {
          self.addLayer(click(L.marker(m.coords[0], { icon: icon('⚠️'), zIndexOffset: 500 })));
        }
      });
    }
  }) : null;

  // יוצר את השכבה, מוסיף אותה למפה לפי הבחירה השמורה (ברירת מחדל: מוצגת), וזוכר
  // הדלקה/כיבוי בכפתור השכבות. מחזיר { שם: שכבה } להעברה ל-BikeBaseMaps.addTo.
  // isEditing - פונקציה: true = לחיצה על סימון לא פותחת חלונית (מצב עריכה).
  function overlay(map, isEditing) {
    var layer = new StandaloneLayer(isEditing);
    var on = true;
    try { on = localStorage.getItem(OVERLAY_KEY) !== 'off'; } catch (e) {}
    if (on) layer.addTo(map);
    map.on('overlayadd overlayremove', function (e) {
      if (e.layer !== layer) return;
      try { localStorage.setItem(OVERLAY_KEY, e.type === 'overlayadd' ? 'on' : 'off'); } catch (err) {}
    });
    var out = {};
    out[OVERLAY_NAME] = layer;
    return out;
  }

  function icon(ch) {
    return L.divIcon({ className: 'trail-mark-icon', iconSize: [0, 0], html: '<span>' + ch + '</span>' });
  }

  // --- כלי הסימון (מצב מקומי בלבד): שורה מוכנה להדבקה בלשונית "סימוני שבילים" ---
  // סדר העמודות: תאריך | סוג | הערה | נ.צ | אורך - ראו sync_trail_markings.py.
  function coordText(p) { return p.lat.toFixed(6) + ',' + p.lon.toFixed(6); }

  // points: נקודות הקטע לפי הסדר [{lat,lon}] -> {start, mid, end, length_m}
  function describeSection(points) {
    var total = 0, cum = [0];
    for (var i = 1; i < points.length; i++) { total += distM(points[i - 1], points[i]); cum.push(total); }
    var half = total / 2, mid = points[0];
    for (var j = 1; j < points.length; j++) {
      if (cum[j] >= half) {
        var t = cum[j] === cum[j - 1] ? 0 : (half - cum[j - 1]) / (cum[j] - cum[j - 1]);
        mid = { lat: points[j - 1].lat + t * (points[j].lat - points[j - 1].lat),
                lon: points[j - 1].lon + t * (points[j].lon - points[j - 1].lon) };
        break;
      }
    }
    return { start: points[0], mid: mid, end: points[points.length - 1], length_m: Math.round(total) };
  }

  function sheetRow(type, note, isoDate, points) {
    var clean = function (s) { return String(s || '').replace(/[\t\r\n]+/g, ' ').trim(); };
    if (type === 'section') {
      var d = describeSection(points);
      return [isoDate, 'קטע', clean(note), [d.start, d.mid, d.end].map(coordText).join(' ; '), d.length_m].join('\t');
    }
    return [isoDate, 'מכשול', clean(note), coordText(points[0]), ''].join('\t');
  }

  // --- כלי הסימון (מצב מקומי בלבד), משותף ל-catalog.html ול-gps_upload.html ---
  // הכלי רק מחשב את הנקודות ומעתיק שורה מוכנה ללשונית "סימוני שבילים"; השיוך
  // למסלולים נעשה ב-sync_trail_markings.py. הדף מספק את הבריכה (RouteEditor.buildPool
  // של הקווים שעל המפה) ואת פס הסטטוס, ומעביר לכאן את הלחיצות במצבי הסימון:
  //   mode = 'markSection' (שתי לחיצות על אותו קו: התחלה וסוף) | 'markPoint' (לחיצה אחת)
  // opts: { getMap(), getPool(), setStatus(msg), setStats(points|null), onRowReady(bool),
  //         onMarking(mark) }
  // onMarking (נוסף 27.12.2026, טופס "הוספת מסלול"): אם הוגדר, הכלי לא שואל הערה ותאריך
  // ולא מעתיק שורה - הוא מעביר לדף { type:'section'|'point', points, length_m, layers }
  // והדף אחראי על הסימון מכאן (רשימה, הערה, מחיקת השכבות מהמפה). setStats/onRowReady - רשות.
  function createMarkingTool(opts) {
    var start = null, startMarker = null, layers = [], lastRow = '';
    opts.setStats = opts.setStats || function () {};
    opts.onRowReady = opts.onRowReady || function () {};

    function map() { return opts.getMap(); }
    function screenPoints() {
      var m = map();
      return opts.getPool().map(function (p) { return m.latLngToContainerPoint([p.lat, p.lon]); });
    }
    function startHint(mode) {
      return mode === 'markSection' ? 'לחץ על קו המסלול בתחילת הקטע הקשה'
        : 'לחץ על מקום המכשול (ליד קו המסלול הנקודה נצמדת אליו)';
    }
    function cancelStart() {
      start = null;
      if (startMarker) map().removeLayer(startMarker);
      startMarker = null;
    }
    function clear() {
      cancelStart();
      if (map()) layers.forEach(function (l) { map().removeLayer(l); });
      layers = [];
      lastRow = '';
      opts.onRowReady(false);
    }
    function begin(mode) {
      cancelStart();
      opts.setStatus(startHint(mode));
      opts.setStats(null);
    }
    function todayIso() {
      var d = new Date();
      return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
    }
    function copy(what) {
      var done = function () {
        opts.setStatus('✓ ' + what + ' - השורה הועתקה. הדבק אותה בלשונית "' + TAB_NAME + '" בגיליון');
      };
      var fallback = function () {
        var ta = document.createElement('textarea');
        ta.value = lastRow; ta.style.position = 'fixed'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select();
        var ok = false;
        try { ok = document.execCommand('copy'); } catch (e) {}
        document.body.removeChild(ta);
        if (ok) done(); else prompt('העתק את השורה (Ctrl+C):', lastRow);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(lastRow).then(done, fallback);
      else fallback();
    }
    // שואל הערה ותאריך, ומעתיק את השורה. ביטול באחת השאלות - הסימון נמחק מהמפה.
    function finish(type, points, newLayers, what) {
      if (opts.onMarking) {
        opts.onMarking({ type: type, points: points, layers: newLayers, what: what,
          length_m: type === 'section' ? describeSection(points).length_m : null });
        return;
      }
      var note = prompt((type === 'section' ? 'קטע קשה מאוד' : 'מכשול') + ' - הערה (למשל: ' +
        (type === 'section' ? 'ירידה סלעית' : 'מדרגת סלע / מים עמוקים / שער סגור') + '):', '');
      var date = note === null ? null : prompt('תאריך הסימון (YYYY-MM-DD):', todayIso());
      if (note === null || date === null || !/^\d{4}-\d{2}-\d{2}$/.test(date.trim())) {
        newLayers.forEach(function (l) { map().removeLayer(l); });
        opts.setStats(null);
        opts.setStatus(note !== null && date !== null ? '⚠ תאריך לא תקין - הסימון בוטל' : 'הסימון בוטל');
        return;
      }
      layers = layers.concat(newLayers);
      lastRow = sheetRow(type, note, date.trim(), points);
      opts.onRowReady(true);
      copy(what);
    }
    function click(mode, containerPoint, latlng) {
      var pool = opts.getPool();
      if (!pool) return;
      var anchor = RouteEditor.resolveClick(pool, screenPoints(), containerPoint.x, containerPoint.y,
        mode === 'markSection' ? start : null, RouteEditor.SNAP_THRESHOLD_PX);
      if (mode === 'markPoint') {
        var pt = anchor ? { lat: anchor.point.lat, lon: anchor.point.lon } : { lat: latlng.lat, lon: latlng.lng };
        var mk = L.marker([pt.lat, pt.lon], { icon: icon('⚠️'), zIndexOffset: 500 }).addTo(map());
        finish('point', [pt], [mk], anchor ? 'נקודה על קו המסלול' : 'נקודה חופשית (לא על קו)');
        return;
      }
      if (!anchor) { opts.setStatus('⚠ יש ללחוץ קרוב יותר לקו של מסלול'); return; }
      if (!start) {
        start = anchor;
        startMarker = L.marker([anchor.point.lat, anchor.point.lon], { icon: icon('⚫') }).addTo(map());
        opts.setStatus('עכשיו לחץ על קו המסלול בסוף הקטע');
        return;
      }
      if (anchor.point.routeIdx !== start.point.routeIdx) {
        opts.setStatus('⚠ ההתחלה והסוף צריכים להיות על אותו קו. לחץ שוב על סוף הקטע');
        return;
      }
      var points = [start.point].concat(RouteEditor.pointsBetweenAnchors(pool, start, anchor));
      var desc = describeSection(points);
      if (desc.length_m < 10) { opts.setStatus('⚠ הקטע קצר מדי. לחץ על סוף הקטע במקום אחר'); return; }
      opts.setStats(points);
      var latlngs = points.map(function (p) { return [p.lat, p.lon]; });
      var newLayers = [
        L.polyline(latlngs, { color: '#fff', weight: 10, opacity: 0.9, interactive: false }).addTo(map()),
        L.polyline(latlngs, { color: '#111', weight: 6, dashArray: '10,6', interactive: false }).addTo(map()),
        startMarker,
        L.marker(latlngs[latlngs.length - 1], { icon: icon('⚫') }).addTo(map())
      ];
      start = null;
      startMarker = null;
      finish('section', points, newLayers, 'קטע של ' + desc.length_m + ' מ\'');
    }
    // UNDO: קודם מבטל התחלה של קטע שעוד לא הסתיים, אחרת מוחק את הסימונים מהמפה
    function undo(mode) {
      if (start) { cancelStart(); opts.setStatus(startHint(mode)); return; }
      clear();
      opts.setStats(null);
      opts.setStatus('הסימונים נמחקו מהמפה (שורות שכבר הודבקו בגיליון לא נמחקות)');
    }
    return {
      begin: begin, click: click, undo: undo, clear: clear, cancelStart: cancelStart,
      copyAgain: function () { if (lastRow) copy('הסימון האחרון'); }
    };
  }

  var TAB_NAME = 'סימוני שבילים';

  window.TrailMarkings = {
    load: load,
    forRoute: forRoute,
    badgeHtml: badgeHtml,
    listHtml: listHtml,
    drawForRoute: drawForRoute,
    describeSection: describeSection,
    sheetRow: sheetRow,
    formatDate: formatDate,
    createMarkingTool: createMarkingTool,
    overlay: overlay,
    TAB_NAME: TAB_NAME
  };
})();
