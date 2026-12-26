// bike-route-submit.js
// =====================
// מקבל הגשה מטופס "הוספת מסלול" (YR1/bike/add_route/add_route.html) ומעביר אותה ל-Google
// Apps Script ששולח אותה במייל עם קובץ ה-GPX מצורף (ראו netlify/bike-route-submit-apps-script.gs.js).
//
// התפקיד כאן: לבדוק מקור, גודל ושדות, ולהוסיף את הטוקן הסודי וכתובת ה-IP (להגבלת קצב
// בצד ה-Apps Script) - כך שכתובת ה-Apps Script והטוקן לא מופיעים בדף עצמו.
//
// משתני סביבה ב-Netlify: BIKE_ROUTE_SUBMIT_URL (כתובת ה-Web App, .../exec) ו-
// BIKE_ROUTE_SUBMIT_SECRET (אותו ערך כמו SECRET ב-Script Properties של ה-Apps Script).
//
// קובץ ה-GPX מגיע דחוס ב-gzip ומקודד base64 (gpxBase64, gzip:true): Netlify מגביל גוף בקשה
// לפונקציה ל-6MB, ו-base64 של קובץ 5MB לא דחוס היה מגיע ל-6.7MB. דפדפן בלי CompressionStream
// שולח לא דחוס (gzip:false), ואז הדף עצמו מגביל ל-4MB.

const ALLOWED_ORIGINS = ['https://yairron.com'];
const MAX_BASE64_CHARS = 5.5 * 1024 * 1024;
const TEXT_LIMITS = { routeName: 120, fileName: 150, notes: 3000, places: 500, senderName: 100,
  senderEmail: 200, recordedDate: 20, drivingNote: 300 };
const NUMBER_FIELDS = ['distanceKm', 'climbM', 'descentM', 'startLat', 'startLon'];
// קטעים קשים ומכשולים שסומנו בטופס (נוסף 27.12.2026) - רשות. נכתבים בלשונית "הצעות סימון"
// בגיליון route-notes, ומגיעים לאתר רק אחרי שמעבירים אותם ידנית ל"סימוני שבילים".
const MAX_MARKINGS = 20;
const MARK_NOTE_MAX = 300;

// מחזיר מערך סימונים תקין, או null אם משהו לא תקין (הדף עצמו כבר בודק - כישלון כאן הוא לא טעות משתמש)
function cleanMarkings(raw) {
  if (raw === undefined || raw === null) return [];
  if (!Array.isArray(raw) || raw.length > MAX_MARKINGS) return null;
  const out = [];
  for (const m of raw) {
    if (!m || (m.type !== 'section' && m.type !== 'point')) return null;
    const note = String(m.note ?? '').replace(/[\t\r\n]+/g, ' ').trim().slice(0, MARK_NOTE_MAX);
    const date = String(m.date ?? '');
    if (!note || !/^\d{4}-\d{2}-\d{2}$/.test(date)) return null;
    const want = m.type === 'section' ? 3 : 1;
    if (!Array.isArray(m.coords) || m.coords.length !== want) return null;
    const coords = [];
    for (const c of m.coords) {
      const lat = Number(Array.isArray(c) ? c[0] : NaN), lon = Number(Array.isArray(c) ? c[1] : NaN);
      if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
      coords.push([Math.round(lat * 1e6) / 1e6, Math.round(lon * 1e6) / 1e6]);
    }
    let length = null;
    if (m.type === 'section') {
      length = Math.round(Number(m.length_m));
      if (!Number.isFinite(length) || length < 10 || length > 5000) return null;
    }
    out.push({ type: m.type, note, date, coords, length_m: length });
  }
  return out;
}

function isAllowedOrigin(req) {
  const origin = req.headers.get('origin') || req.headers.get('referer') || '';
  return ALLOWED_ORIGINS.some((allowed) => origin.startsWith(allowed));
}

function json(status, obj) {
  return new Response(JSON.stringify(obj), { status, headers: { 'Content-Type': 'application/json' } });
}

export default async (req) => {
  if (req.method !== 'POST') return json(405, { error: 'Method Not Allowed' });
  if (!isAllowedOrigin(req)) return json(403, { error: 'מקור לא מורשה' });

  const url = process.env.BIKE_ROUTE_SUBMIT_URL;
  const secret = process.env.BIKE_ROUTE_SUBMIT_SECRET;
  if (!url || !secret) {
    // שמות המשתנים לא סודיים - מוצגים כדי שיהיה ברור מה חסר בהגדרות Netlify
    const missing = [!url && 'BIKE_ROUTE_SUBMIT_URL', !secret && 'BIKE_ROUTE_SUBMIT_SECRET'].filter(Boolean).join(', ');
    return json(503, { error: 'שליחת הטופס עדיין לא הוגדרה באתר', missing });
  }

  let body;
  try {
    body = await req.json();
  } catch {
    return json(400, { error: 'בקשה לא תקינה' });
  }

  // שדה מלכודת לבוטים - מוסתר בדף, אדם לא ממלא אותו. מחזירים "הצלחה" בלי לשלוח.
  if (body.website) return json(200, { ok: true });

  const gpxBase64 = body.gpxBase64;
  if (typeof gpxBase64 !== 'string' || !gpxBase64 || !/^[A-Za-z0-9+/=]+$/.test(gpxBase64)) {
    return json(400, { error: 'לא התקבל קובץ GPX' });
  }
  if (gpxBase64.length > MAX_BASE64_CHARS) return json(413, { error: 'הקובץ גדול מדי (מקסימום 5MB)' });

  const payload = { secret, gpxBase64, gzip: body.gzip === true,
    clientIp: req.headers.get('x-nf-client-connection-ip') || '' };
  for (const [key, max] of Object.entries(TEXT_LIMITS)) {
    payload[key] = String(body[key] ?? '').trim().slice(0, max);
  }
  for (const key of NUMBER_FIELDS) {
    const n = Number(body[key]);
    payload[key] = body[key] === null || body[key] === undefined || !Number.isFinite(n) ? null : n;
  }
  if (!payload.routeName) return json(400, { error: 'חסר שם מסלול' });
  const markings = cleanMarkings(body.markings);
  if (!markings) return json(400, { error: 'הסימונים של קטעים קשים ומכשולים לא תקינים. אפשר למחוק אותם ולסמן שוב.' });
  payload.markings = markings;

  try {
    // text/plain ולא application/json - Apps Script משבש עברית בגוף JSON (תקלה מתועדת,
    // ראו netlify/chat-log-apps-script.gs.js). הגוף עצמו עדיין JSON תקני.
    const resp = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify(payload),
    });
    const text = await resp.text();
    let result;
    try {
      result = JSON.parse(text);
    } catch {
      // תשובה שאינה JSON היא כמעט תמיד דף התחברות של גוגל - ה-Web App לא פורסם עם
      // "Who has access: Anyone"
      console.error('apps script non-JSON response:', resp.status, text.slice(0, 300));
      return json(502, { error: 'השליחה נכשלה. אפשר לנסות שוב מאוחר יותר.', detail: `non-JSON response (HTTP ${resp.status})` });
    }
    if (result.ok) return json(200, { ok: true });
    if (String(result.error || '').startsWith('rate limit')) {
      return json(429, { error: 'נשלחו יותר מדי מסלולים בזמן קצר. אפשר לנסות שוב מאוחר יותר.' });
    }
    console.error('apps script error:', result.error);
    // detail - קוד השגיאה מה-Apps Script (למשל unauthorized), לאבחון; לא מכיל סודות
    return json(502, { error: 'השליחה נכשלה. אפשר לנסות שוב מאוחר יותר.', detail: String(result.error || '').slice(0, 200) });
  } catch (err) {
    console.error('apps script fetch failed:', err);
    return json(502, { error: 'השליחה נכשלה. אפשר לנסות שוב מאוחר יותר.', detail: 'fetch failed' });
  }
};
