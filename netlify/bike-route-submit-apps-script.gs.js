// Google Apps Script - נקודת קצה (Web App) ששולחת במייל מסלול שהוגש בטופס "הוספת מסלול"
// של קטלוג מסלולי האופניים (YR1/bike/add_route/add_route.html).
//
// הקובץ הזה **לא** נפרס דרך Netlify/git - הוא נשמר כאן רק לתיעוד ולבקרת גרסאות. ההפעלה
// בפועל: להדביק את כל התוכן בפרויקט Apps Script עצמאי (script.google.com) ולפרסם כ-Web App.
// הוראות מלאות, צעד אחר צעד: YR1/bike/route_catalog/GPX_files/scripts/README.md, הסעיף
// "טופס הוספת מסלול".
//
// הזרימה: הדפדפן -> netlify/functions/bike-route-submit.js (בודק מקור, גודל ושדות, ומוסיף
// את הטוקן הסודי) -> כאן. כאן: בודקים טוקן, מגבילים קצב, משחזרים את קובץ ה-GPX (הדף דוחס
// אותו ב-gzip כדי לעבור את מגבלת 6MB של Netlify Functions) ושולחים מייל עם הקובץ מצורף.
//
// המייל נשלח **מהחשבון שמריץ את הסקריפט אל אותו חשבון** (Execute as: Me) - לכן אין כאן
// כתובת מייל קשיחה. הטוקן הסודי נשמר ב-Script Properties בשם SECRET, לא בקוד.
//
// גיליון route-notes (נוסף 07.11.2026): ההערות והמקומות מההגשה נכתבים כשורה בלשונית
// התגובות של גיליון route-notes (המקושר לטופס Google של הערות המסלולים), והקובץ המצורף
// במייל נקרא בשם המסלול - אותו מפתח שנכתב לגיליון. כך שמירת הקובץ כמו שהוא ב-GPX_files
// מספיקה כדי ש-sync_route_notes.py יתאים את ההערות למסלול (ההתאמה לפי שם קובץ מדויק).
// ההערות מופיעות באתר רק אחרי שהקובץ נוסף לקטלוג - עד אז השורה רק יושבת בגיליון.
//
// קטעים קשים ומכשולים (נוסף 27.12.2026): סימונים מהטופס (body.markings, נבדקו כבר ב-Netlify)
// נכתבים כשורות בלשונית MARK_SUGGESTIONS_TAB באותו גיליון - נוצרת לבד בפעם הראשונה. חמש
// העמודות הראשונות זהות ללשונית "סימוני שבילים" (תאריך | סוג | הערה | נ.צ | אורך), כך שאישור =
// העתקת עמודות A-E לשם והרצת sync_trail_markings.py. הסימונים גם מפורטים במייל.

const MAX_GPX_BYTES = 5 * 1024 * 1024;   // אותו מקסימום כמו בטופס (5MB)
const MAX_PER_IP_PER_HOUR = 5;          // הגנה מספאם - מאותה כתובת IP
const MAX_PER_DAY = 40;                 // תקרה כוללת, הרבה מתחת למכסת Gmail (100 מיילים ביום)
const ROUTE_NOTES_SHEET_ID = '15Qwh3dBu-TIcuiyIzyUREnpfVEUcB2d4o9liY3gmBgg';
const ROUTE_NOTES_TAB = 'Form Responses 1';   // אם שמה ישתנה - נופלים ללשונית הראשונה
const MARK_SUGGESTIONS_TAB = 'הצעות סימון';
const MARK_HEADERS = ['תאריך', 'סוג', 'הערה', 'נ.צ', "אורך (מ')", 'מסלול', 'התקבל'];

function doPost(e) {
  try {
    // getDataAsString('UTF-8') ולא e.postData.contents - האחרון משבש עברית (תקלה מתועדת
    // של Apps Script, נמצאה בפועל גם ב-netlify/chat-log-apps-script.gs.js).
    const body = JSON.parse(e.postData.getDataAsString('UTF-8'));

    const secret = PropertiesService.getScriptProperties().getProperty('SECRET');
    if (!secret || body.secret !== secret) {
      return jsonResponse({ ok: false, error: 'unauthorized' });
    }

    const limitError = checkRateLimit(String(body.clientIp || 'unknown'));
    if (limitError) {
      return jsonResponse({ ok: false, error: limitError });
    }

    const routeName = clean(body.routeName, 120);
    const fileName = clean(body.fileName, 150).replace(/[\\/:*?"<>|]/g, '_') || 'route.gpx';
    if (!routeName || !body.gpxBase64) {
      return jsonResponse({ ok: false, error: 'missing fields' });
    }

    let gpxBlob = Utilities.newBlob(Utilities.base64Decode(body.gpxBase64), 'application/x-gzip');
    if (body.gzip) {
      gpxBlob = Utilities.ungzip(gpxBlob);
    }
    if (gpxBlob.getBytes().length > MAX_GPX_BYTES) {
      return jsonResponse({ ok: false, error: 'file too large' });
    }
    const routeKey = routeFileKey(routeName);
    gpxBlob.setName(routeKey + '.gpx');
    gpxBlob.setContentType('application/gpx+xml');

    const notesStatus = appendRouteNotes(routeKey, clean(body.notes, 3000), clean(body.places, 500));
    const markings = Array.isArray(body.markings) ? body.markings.slice(0, 20) : [];
    const marksStatus = appendMarkSuggestions(routeKey, markings);

    const senderEmail = clean(body.senderEmail, 200);
    const validSender = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(senderEmail);
    const owner = Session.getEffectiveUser().getEmail();

    const mail = {
      to: owner,
      subject: '🚵 מסלול חדש לקטלוג: ' + routeName + (markings.length ? ' (+' + markings.length + ' סימוני קושי)' : ''),
      htmlBody: buildHtml(body, routeName, fileName, routeKey, notesStatus, markings, marksStatus),
      attachments: [gpxBlob],
      name: 'קטלוג מסלולים - טופס הוספה',
    };
    if (validSender) {
      mail.replyTo = senderEmail;
    }
    MailApp.sendEmail(mail);
    return jsonResponse({ ok: true });
  } catch (err) {
    return jsonResponse({ ok: false, error: String(err && err.message || err) });
  }
}

// מחזיר הודעת שגיאה אם חרגו מהמגבלה, אחרת null (ומעדכן את המונים).
function checkRateLimit(ip) {
  const cache = CacheService.getScriptCache();
  const ipKey = 'ip:' + ip;
  const dayKey = 'day:' + Utilities.formatDate(new Date(), 'Asia/Jerusalem', 'yyyy-MM-dd');
  const ipCount = Number(cache.get(ipKey) || 0);
  const dayCount = Number(cache.get(dayKey) || 0);
  if (ipCount >= MAX_PER_IP_PER_HOUR) return 'rate limit (ip)';
  if (dayCount >= MAX_PER_DAY) return 'rate limit (day)';
  cache.put(ipKey, String(ipCount + 1), 60 * 60);
  cache.put(dayKey, String(dayCount + 1), 24 * 60 * 60);
  return null;
}

// שם קובץ ה-GPX (בלי .gpx) שנגזר משם המסלול - משמש גם כמפתח השורה בגיליון route-notes.
// תווים שאסורים בשם קובץ מוחלפים ב-_, ונקודות/רווחים בסוף מוסרים (Windows לא מרשה).
// שם שכולו מספר מקבל תחילית - sync_route_notes.py היה מפרש אותו כמספר מסלול בקטלוג.
function routeFileKey(routeName) {
  let key = routeName.replace(/[\\/:*?"<>|]/g, '_').replace(/[. ]+$/, '').trim();
  if (/^#?\d+$/.test(key)) key = 'מסלול ' + key;
  return key || 'route';
}

// מוסיף שורה ללשונית התגובות: חותמת זמן, שם קובץ, הערה, מקומות - אותו סדר עמודות כמו
// בטופס. מחזיר תיאור קצר למייל. כישלון לא מפיל את ההגשה - המייל עדיין נשלח, עם ציון שהשורה
// לא נוספה, כדי להוסיף אותה ידנית.
function appendRouteNotes(routeKey, notes, places) {
  if (!notes && !places) return 'אין הערות או מקומות - לא נוספה שורה לגיליון route-notes.';
  try {
    const ss = SpreadsheetApp.openById(ROUTE_NOTES_SHEET_ID);
    const sheet = ss.getSheetByName(ROUTE_NOTES_TAB) || ss.getSheets()[0];
    sheet.appendRow([new Date(), asText(routeKey), asText(notes), asText(places)]);
    return 'ההערות והמקומות נוספו לגיליון route-notes.';
  } catch (err) {
    return 'שגיאה בהוספה לגיליון route-notes (' + String(err && err.message || err) +
      ') - יש להוסיף את ההערות והמקומות ידנית.';
  }
}

// שורה לכל סימון בלשונית "הצעות סימון" (נוצרת עם כותרות אם לא קיימת). התאים בפורמט טקסט:
// אחרת "33.055040,35.199981" או תאריך היו מומרים למספר/תאריך של הגיליון. כישלון לא מפיל
// את ההגשה - הסימונים עדיין מפורטים במייל.
function appendMarkSuggestions(routeKey, markings) {
  if (!markings.length) return '';
  try {
    const ss = SpreadsheetApp.openById(ROUTE_NOTES_SHEET_ID);
    let sheet = ss.getSheetByName(MARK_SUGGESTIONS_TAB);
    if (!sheet) {
      sheet = ss.insertSheet(MARK_SUGGESTIONS_TAB);
      sheet.getRange(1, 1, 1, MARK_HEADERS.length).setValues([MARK_HEADERS]).setFontWeight('bold');
      sheet.setFrozenRows(1);
    }
    const received = Utilities.formatDate(new Date(), 'Asia/Jerusalem', 'yyyy-MM-dd HH:mm');
    const rows = markings.map(function (m) { return markRow(m).concat([asText(routeKey), received]); });
    const range = sheet.getRange(sheet.getLastRow() + 1, 1, rows.length, MARK_HEADERS.length);
    range.setNumberFormat('@').setValues(rows);
    return markings.length + ' סימונים נוספו ללשונית "' + MARK_SUGGESTIONS_TAB + '". לאישור: להעתיק את עמודות A-E ' +
      'ללשונית "סימוני שבילים" (אחרי שהמסלול נוסף לקטלוג) ולהריץ sync_trail_markings.py.';
  } catch (err) {
    return 'שגיאה בהוספה ללשונית "' + MARK_SUGGESTIONS_TAB + '" (' + String(err && err.message || err) +
      ') - הסימונים מפורטים למעלה.';
  }
}

// [תאריך, סוג, הערה, נ.צ, אורך] - בדיוק הפורמט של "סימוני שבילים" (ראו sync_trail_markings.py)
function markRow(m) {
  const coords = (m.coords || []).map(function (c) { return Number(c[0]).toFixed(6) + ',' + Number(c[1]).toFixed(6); });
  return [clean(m.date, 10), m.type === 'section' ? 'קטע' : 'מכשול', asText(clean(m.note, 300)),
    coords.join(' ; '), m.type === 'section' ? String(m.length_m) : ''];
}

function marksHtml(markings) {
  if (!markings.length) return '';
  const tr = markings.map(function (m, i) {
    const c = m.coords || [];
    const where = m.type === 'section'
      ? 'התחלה ' + startLink(c[0][0], c[0][1]) + ' · סוף ' + startLink(c[2][0], c[2][1])
      : startLink(c[0][0], c[0][1]);
    return '<tr><td style="padding:6px 10px">' + (i + 1) + '</td><td style="padding:6px 10px;white-space:nowrap">' +
      (m.type === 'section' ? '⚫ קטע קשה, ' + esc(String(m.length_m)) + ' מ\'' : '⚠️ מכשול') + '</td><td style="padding:6px 10px">' +
      esc(clean(m.note, 300)) + '</td><td style="padding:6px 10px;white-space:nowrap">' + esc(clean(m.date, 10)) +
      '</td><td style="padding:6px 10px">' + where + '</td></tr>';
  }).join('');
  return '<h3 style="color:#1F6B4C">קטעים קשים ומכשולים שסומנו (' + markings.length + ')</h3>' +
    '<table style="border-collapse:collapse;border:1px solid #CFE0D3">' + tr + '</table>';
}

// טקסט שמתחיל ב-= + - @ היה מתפרש בגיליון כנוסחה. גרש בהתחלה שומר אותו כטקסט רגיל
// (הגרש לא מוצג בגיליון ולא נכלל בייצוא ה-CSV ש-sync_route_notes.py קורא).
function asText(s) {
  return /^[=+\-@]/.test(s) ? "'" + s : s;
}

function buildHtml(body, routeName, fileName, routeKey, notesStatus, markings, marksStatus) {
  const rows = [
    ['שם המסלול', esc(routeName)],
    ['קובץ מצורף', esc(routeKey + '.gpx')],
    ['שם הקובץ המקורי', esc(fileName)],
    ['מרחק', body.distanceKm != null ? esc(String(body.distanceKm)) + ' ק"מ' : ''],
    ['טיפוס / ירידה', body.climbM != null ? '↗' + esc(String(body.climbM)) + ' ↘' + esc(String(body.descentM)) + ' מ\'' : ''],
    ['תאריך ההקלטה', esc(clean(body.recordedDate, 20))],
    ['נקודת התחלה', startLink(body.startLat, body.startLon)],
    ['נסיעה ברכב', esc(clean(body.drivingNote, 300))],
    ['הערות', esc(clean(body.notes, 3000)).replace(/\n/g, '<br>')],
    ['מקומות עניין', esc(clean(body.places, 500))],
    ['שם השולח', esc(clean(body.senderName, 100))],
    ['מייל השולח', esc(clean(body.senderEmail, 200))],
  ];
  const tr = rows
    .filter(function (r) { return r[1]; })
    .map(function (r) {
      return '<tr><th style="text-align:right;padding:6px 10px;background:#F2F8F3;white-space:nowrap">' + r[0] +
        '</th><td style="padding:6px 10px">' + r[1] + '</td></tr>';
    }).join('');
  return '<div dir="rtl" style="font-family:Arial,sans-serif;font-size:14px">' +
    '<h2 style="color:#1F6B4C">מסלול חדש הוגש בטופס "הוספת מסלול"</h2>' +
    '<table style="border-collapse:collapse;border:1px solid #CFE0D3">' + tr + '</table>' +
    '<p style="color:#5C7A6B">' + esc(notesStatus) + '</p>' +
    marksHtml(markings || []) +
    (marksStatus ? '<p style="color:#5C7A6B">' + esc(marksStatus) + '</p>' : '') +
    '<p style="color:#5C7A6B">להוספה לקטלוג: לשמור את קובץ ה-GPX המצורף בתיקיית GPX_files ' +
    '<strong>בלי לשנות את שמו</strong> - השם זהה לשורה בגיליון, וכך ההערות מתחברות למסלול.</p></div>';
}

function startLink(lat, lon) {
  lat = Number(lat);
  lon = Number(lon);
  if (!isFinite(lat) || !isFinite(lon)) return '';
  const text = lat.toFixed(6) + ', ' + lon.toFixed(6);
  return '<a href="https://www.google.com/maps?q=' + lat + ',' + lon + '">' + text + '</a>';
}

function clean(value, maxLen) {
  return String(value == null ? '' : value).trim().slice(0, maxLen);
}

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function jsonResponse(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

// להרצה ידנית מהעורך (בחירת testSetup ולחיצה על Run) - מבקש את ההרשאות (שליחת מייל וגישה
// לגיליון route-notes) ושולח אליך מייל בדיקה קצר, בלי לעבור דרך האתר. לא כותב לגיליון.
function testSetup() {
  const ss = SpreadsheetApp.openById(ROUTE_NOTES_SHEET_ID);
  const sheet = ss.getSheetByName(ROUTE_NOTES_TAB) || ss.getSheets()[0];
  MailApp.sendEmail(Session.getEffectiveUser().getEmail(), 'בדיקת טופס הוספת מסלול',
    'הסקריפט מורשה לשלוח מיילים ולגשת לגיליון "' + ss.getName() + '" (לשונית "' + sheet.getName() + '").');
}
