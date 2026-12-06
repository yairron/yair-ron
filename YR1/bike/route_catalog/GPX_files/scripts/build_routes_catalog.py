#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_routes_catalog.py
========================
מרכיב את קובץ הקטלוג המרוכז (routes-catalog.json) שיזין את דפי אתר הקטלוג -
לא מחליף את שני הכלים הקיימים, אלא מפעיל אותם ומוסיף עליהם:

  1. שינוי שם לקבצים חדשים - מפעיל ממש את gpx_meaningful_rename.py הקיים (import + קריאה
     ל-main שלו, עם פרמטרי ברירת המחדל שלו), בלי לשכפל את היגיון הזיהוי/השינוי-שם. קבצים
     שכבר יש להם שם משמעותי (כמעט כל הקבצים הקיימים) לא ייגעו בהם, בדיוק כמו היום.
  2. ניתוח וסיווג - קורא ל-analyze_file() מתוך gpx_analyzer.py הקיים לכל קובץ (סוג
     פעילות, מרחק מצטבר, סוג מקור וכו') - בלי לשכפל את ההיוריסטיקות שלו.
  3. ישובים סמוכים - קורא ל-load_settlements()/sample_points()/find_nearby_settlements()
     מתוך gpx_meaningful_rename.py, כדי שלכל קובץ (גם אם כבר יש לו שם משמעותי ולכן לא
     "נגעו" בו בשלב 1) תהיה רשימת ישובים סמוכים לצורך חיפוש בדף הקטלוג - לא רק לקבצים
     שהשם שלהם נבנה מהם.
  4. טיפוס וירידה מצטברים - לא קיימים באף אחד משני הכלים הקיימים. מחושבים לפי אלגוריתם
     סף-רעש (hysteresis) - ראו תיעוד מלא ליד calc_elevation_gain_loss() - לא סכימת כל
     הפרש חיובי/שלילי בין נקודות עוקבות (זו הייתה הנוסחה המקורית כאן עד 16.08.2026,
     ועדיין הנוסחה בכלי "ניקוי קובץ GPX", YR1/bike/gpx_cleaner/gpx_cleaner.html - תוקן
     כאן בלבד אחרי שהתגלה בפועל שהיא מנפחת משמעותית "טיפוס" ממסלולים שכמעט ואינם
     מטפסים, בגלל רעש GPS טבעי). קובץ בלי תגי גובה בכלל מקבל "אין נתון" בשניהם.
  5. תמונה ממוזערת - נוצרת בדפדפן אמיתי (Playwright, אותו כלי כבר בשימוש בסקריפטים אחרים
     באתר תחת BTL/support_files/senior_rights/scripts/) שמריץ עמוד מפה מקומי
     (thumbnail_template.html, לצדו של הסקריפט הזה) עם אותה בדיוק שכבת מפה טופוגרפית
     שכבר בשימוש בכלי "ניקוי קובץ GPX" (Israel Hiking Map). הדף נטען פעם אחת בלבד -
     ולכל מסלול רק מציירים עליו קו חדש ומצלמים, בלי לפתוח דפדפן/עמוד מחדש לכל קובץ.

תלות חדשה שהתווספה לצורך הסקריפט הזה (מותקנת כבר בסביבת הפיתוח המקומית - ראו קובץ
ה-README.md לצד הסקריפט הזה): pyproj - נדרשת בפועל על ידי load_settlements() כדי להמיר
את קואורדינטות מאגר היישובים (Web Mercator) ל-WGS84, גם קודם לכתיבת הסקריפט הזה.

פלט: קובץ יחיד, route_catalog/data/routes-catalog.json, ותמונות ממוזערות תחת
route_catalog/data/thumbnails/. זו כרגע התיקייה היחידה באתר שדפי הקטלוג בפועל יקראו
ממנה - קבצי ה-GPX המקוריים עצמם נשארים בינתיים במקומם הנוכחי (GPX_files/), עד שתסוכם
ותבוצע חלוקת התיקיות המלאה של הפרויקט.

הרצה (מתוך תיקיית scripts):
    python build_routes_catalog.py                    # הרצה מלאה, כולל תמונות ממוזערות
    python build_routes_catalog.py --skip-thumbnails   # מדלג על שלב התמונות (מהיר יותר לבדיקות)
"""

import argparse
import bisect
import fnmatch
import http.server
import json
import math
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from functools import partial
from pathlib import Path
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gpx_analyzer as analyzer          # noqa: E402
import gpx_meaningful_rename as renamer  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402


def get_script_dir() -> Path:
    return Path(__file__).resolve().parent


def get_gpx_dir() -> Path:
    return get_script_dir().parent


def get_support_data_dir() -> Path:
    return get_script_dir() / "support_data"


def get_catalog_data_dir() -> Path:
    """route_catalog/data/ - התיקייה שדפי האתר (בעתיד) קוראים ממנה, לא תיקיית העבודה
    הפנימית של הסקריפטים (support_data/)."""
    return get_script_dir().parent.parent / "data"


def rename_new_files():
    """שינוי שם לקבצים חדשים (בלי שם משמעותי עדיין) - מריץ את אלגוריתם הסדר
    הכרונולוגי (start/furthest/end + זיהוי מעגלי, עם עדיפות לנקודות מאומתות
    ב-verified_start_settlements.csv) מתוך rename_by_chronological_order.py,
    ולא את gpx_meaningful_rename.py.main() הישן (רשימת 'ישובים קרובים' גנרית
    לאורך המסלול, בלי סדר/זיהוי-מעגלי, ובלי הישענות על נתונים מאומתים) - הוחלף
    20.08.2026 אחרי שהתגלה בפועל שם שגוי ('שבי ציון' לנקודת התחלה שהיא בפועל
    געתון) בקובץ חדש שעבר דרך המסלול הישן. ייבוא בתוך הפונקציה (לא בראש הקובץ)
    כדי להימנע מייבוא-מעגלי - rename_by_chronological_order.py עצמו מייבא את
    המודול הזה (build_routes_catalog) כ-builder."""
    import rename_by_chronological_order as chrono  # noqa: PLC0415

    gpx_dir = get_gpx_dir()
    support_data_dir = get_support_data_dir()

    # בדיקה זולה (רק שמות קבצים, בלי לפתוח אף קובץ) לפני load_known_points() -
    # נמדד בפועל (22.08.2026) שהיא עצמה לוקחת כ-30 שניות (קוראת מחדש את כל
    # קבצי ה-GPX כדי לבנות את טבלת הנקודות המאומתות) - מיותר לגמרי כשאין בכלל
    # קובץ חדש-בלי-שם-משמעותי לשנות לו שם.
    unnamed = [p for p in analyzer.list_gpx_files_top_level(gpx_dir) if not renamer.has_meaningful_word(p.stem)]
    if not unnamed:
        print("  אין קבצים חדשים ללא שם משמעותי - מדלג על בניית טבלת הנקודות המאומתות.")
        return

    settlements_db = renamer.load_settlements(support_data_dir)
    known_points = chrono.load_known_points(gpx_dir, support_data_dir, get_catalog_data_dir())
    renamed = chrono.auto_rename_unnamed_files(gpx_dir, settlements_db, known_points)
    for old_name, new_name in renamed:
        print(f"  [OK] {old_name}  ->  {new_name}")


def extract_track_points(path: Path):
    """כמו renamer.extract_points_and_times, ומשתמש באותה זיהוי-namespace
    (renamer.get_namespace) - אבל שולף גם גובה (ele) לכל נקודה, ששתי הפונקציות הקיימות
    (באנלייזר ובסקריפט שינוי השם) לא שולפות בכלל."""
    try:
        tree = ET.parse(path)
    except ET.ParseError:
        return []
    root = tree.getroot()
    ns_uri = renamer.get_namespace(root.tag)
    ns = {"g": ns_uri} if ns_uri else {}

    def findall(tag_path):
        return root.findall(tag_path.replace("g:", "{" + ns_uri + "}") if ns_uri else tag_path.replace("g:", ""))

    # כל נקודה מתויגת ב-"seg" - אינדקס ה-<trkseg> שלה (נוסף 22.10.2026, ראו
    # split_segments). rtept/wpt אין להם מקטעים - כולם seg 0.
    trkpt_tag = "{" + ns_uri + "}trkpt" if ns_uri else "trkpt"
    points_el = [(seg_idx, pt) for seg_idx, seg in enumerate(findall(".//g:trk//g:trkseg"))
                 for pt in seg.findall(trkpt_tag)]
    if not points_el:
        points_el = [(0, pt) for pt in (findall(".//g:rte//g:rtept") or findall(".//g:wpt"))]

    points = []
    for seg_idx, pt in points_el:
        try:
            lat = float(pt.attrib["lat"])
            lon = float(pt.attrib["lon"])
        except (KeyError, ValueError):
            continue
        ele_el = pt.find("g:ele" if ns_uri else "ele", ns) if ns_uri else pt.find("ele")
        ele = None
        if ele_el is not None and ele_el.text:
            try:
                ele = float(ele_el.text)
            except ValueError:
                ele = None
        time_el = pt.find("g:time" if ns_uri else "time", ns) if ns_uri else pt.find("time")
        t = renamer.parse_gpx_time(time_el.text) if time_el is not None else None
        points.append({"lat": lat, "lon": lon, "ele": ele, "time": t, "seg": seg_idx})
    return points


# מקטעים (<trkseg>) נפרדים, נוסף 22.10.2026: עד אז כל הנקודות נקראו כקו רציף
# אחד, וקובץ עם כמה מקטעים רחוקים זה מזה (למשל "רשת מסלולים באזור" מ-gps_upload)
# קיבל קווים ישרים בין סוף מקטע לתחילת הבא - בתמונה הממוזערת, במרחק ובקו של
# routes-tracks.json. מקטעים סמוכים (פער עד SEGMENT_JOIN_MAX_GAP_M) מאוחדים
# בחזרה לקו אחד: כך נראים כמעט כל הקבצים עם כמה מקטעים בקטלוג (הקלטה עם
# השהיה/המשך - נבדק: הפער הגדול ביניהם 20 מ'), והם נשארים בדיוק כמו קודם.
# אותו סף בדיוק ב-joinCloseSegments() ב-data/route_editor.js (צד הדפדפן).
SEGMENT_JOIN_MAX_GAP_M = 25


def split_segments(points):
    """מחזיר את אינדקסי ההתחלה של המקטעים ברשימת points (ללא 0) - רשימה ריקה =
    קו רציף אחד. גבול מקטע נשמר רק כשה-seg משתנה **וגם** הפער גדול מהסף."""
    starts = []
    for i in range(1, len(points)):
        a, b = points[i - 1], points[i]
        if a.get("seg", 0) != b.get("seg", 0) and \
                renamer.haversine_km(a["lat"], a["lon"], b["lat"], b["lon"]) * 1000 > SEGMENT_JOIN_MAX_GAP_M:
            starts.append(i)
    return starts


def coords_by_segment(coords, segment_starts):
    bounds = [0] + list(segment_starts) + [len(coords)]
    return [coords[bounds[i]:bounds[i + 1]] for i in range(len(bounds) - 1)]


ELEVATION_NOISE_THRESHOLD_M = 4.0


def calc_elevation_gain_loss(elevations):
    """טיפוס וירידה מצטברים, לפי אלגוריתם סף-רעש (hysteresis/deadband) - לא סכימת כל
    הפרש בין נקודות עוקבות (כך היה קודם, וגם כך זה עדיין בכלי "ניקוי קובץ GPX",
    gpx_cleaner.html - ראו הערה בסוף). מתעלמים משינוי גובה עד שהוא חוצה סף מינימלי
    (ELEVATION_NOISE_THRESHOLD_M) ביחס לנקודת הייחוס האחרונה; רק אז נספר אותו ונוזזת
    נקודת הייחוס. זה מונע מרעש GPS טבעי (תזוזה של מטר-שניים סביב הגובה האמיתי, בין
    נקודה לנקודה) להצטבר לכדי מאות מטרים של "טיפוס" מדומה על מסלול שבפועל שטוח/יורד.

    אומת בפועל (16.08.2026) מול gpx.studio על קובץ אמיתי (ערד שפך זוהר.gpx, מסלול
    שכולו ירידה בפועל אבל הנוסחה הישנה הראתה לו 659 מ' טיפוס): סף 4 מ' נתן כאן
    448 מ' טיפוס / 1377 מ' ירידה, מול 453/1384 בפועל ב-gpx.studio - פער <2%.

    מחזיר (gain, loss) מעוגלים, או (None, None) אם אין בכלל נתוני גובה בקובץ.
    **לא** תוקן ב-gpx_cleaner.html - זה כלי נפרד, עצמאי, שמשמש להעלאה/ניקוי חד-פעמיים
    של קובץ בודד ע"י המשתמש בעצמו; התיקון כאן נוגע רק לחישוב המוצג בקטלוג."""
    if not any(e is not None for e in elevations):
        return None, None
    gain = 0.0
    loss = 0.0
    ref = None
    for e in elevations:
        if e is None:
            continue
        if ref is None:
            ref = e
            continue
        diff = e - ref
        if diff >= ELEVATION_NOISE_THRESHOLD_M:
            gain += diff
            ref = e
        elif diff <= -ELEVATION_NOISE_THRESHOLD_M:
            loss += -diff
            ref = e
    return round(gain), round(loss)


# ---------- חלוקה ל-5 אזורים גיאוגרפיים (17.08.2026) ----------
#
# לפי הגדרה מפורשת של המשתמש, לא לפי המפה המקורית בת 34 האזורים (שהייתה מדויקת
# מדי ודרשה נתוני GIS רשמיים שלא היו זמינים בפועל). כל הגבולות פה קווים ישרים בין
# ערים אמיתיות (קואורדינטות אמיתיות, לא מומצאות) - ראו הסבר ליד כל אחד.
#
# רמת הגולן והחרמון: "כל מה שמזרחית לירדן" - קו אורך גיאוגרפי אחד (מזרחית לירדן/כנרת).
# צפון: "כל מה שצפונית לגבעת עוז" - קו רוחב של גבעת עוז (תוקן 30.10.2026; עד אז
#   קו אלכסוני חיפה-בית שאן, שהשאיר את הכרמל, יגור ורמות מנשה מחוץ לצפון).
# מרכז: מדרום לגבעת עוז, עד קו אשקלון-בית גוברין, ומערבית לבית שמש.
# ירושלים ומדבר יהודה: מזרחית לבית שמש, מדרום לקו רוחב 32.0 (מעט צפונית לרמאללה),
#   עד קו רוחב שמפריד ממדבר הנגב (בסביבות ערד/צפון ים המלח).
#   תוקן 30.10.2026: עד אז לא היה גבול צפוני - כל נקודה מדרום לקו חיפה-בית שאן
#   ומזרחית ל-35.05 נפלה ל"יהודה", כולל יגור, רמות מנשה, שער העמקים ועין שמר.
# נגב וערבה: כל השאר - "כל מה שמדרום לאשקלון ובית גוברין" (במערב; תוקן 30.10.2026,
#   עד אז קו אשקלון-בית שמש, שבית שמש עצמה ישבה עליו ונפלה לנגב) ודרומית לגבול
#   מדבר יהודה/נגב (במזרח), עד אילת.
#
# בקעת הירדן (נוסף 17.08.2026, לבקשת המשתמש): רצועה תחומה סביב הירדן עצמו -
# מדרום הכנרת (~32.75) ועד צפון ים המלח/יריחו (~31.75), ברוחב אורך גיאוגרפי
# 35.30-35.65. נבדקת **לפני** "צפון" (כדי לתפוס בעצמה נקודות שאחרת היו נופלות
# ל"צפון" הכללי) אבל **אחרי** גולן (כדי שגולן עדיין "מנצח" לשטח שברור שהוא שלו).
# תוקן בעקבות באג אמיתי שהתגלה: אזור בקעת בית שאן היה נופל בטעות ל"ירושלים ומדבר
# יהודה" (כי הוא מזרחית לגבול מרכז/יהודה ומדרום לקו חיפה-בית שאן) - האזור החדש
# פותר את זה ישירות. אימות שטח: בית הערבה/קליה/אלמוג (בתוך הרצועה) הם בפועל
# יישובי "מועצה אזורית בקעת הירדן" האמיתית - התאמה מלאה.

GIVAT_OZ_LAT = 32.555   # צפונית לזה = צפון (קואורדינטה מ-city.csv)
ASHKELON = (31.667, 34.570)
BEIT_GUVRIN = (31.612, 34.896)

GOLAN_LON_CUTOFF = 35.50   # מזרחית לזה = מזרחית לירדן/לכנרת
CENTER_JUDEA_LON_CUTOFF = 35.05   # מעט מזרחית לבית שמש עצמה - בית שמש נשארת "מרכז"
JUDEA_NEGEV_LAT_CUTOFF = 31.3   # בערך גובה ערד/צפון ים המלח
JUDEA_NORTH_LAT_CUTOFF = 32.0   # צפונית לזה (ומזרחית ל-35.05) = מרכז, לא יהודה
JORDAN_VALLEY_LON_MIN = 35.42   # תוקן 17.08.2026: 35.30 היה תפס בטעות את עמק יזרעאל/הר תבור (~35.35-35.41)
JORDAN_VALLEY_LON_MAX = 35.65
JORDAN_VALLEY_LAT_MIN = 31.75   # ~יריחו/צפון ים המלח
JORDAN_VALLEY_LAT_MAX = 32.75   # ~דרום הכנרת

# חו"ל (נוסף 30.10.2026): נקודה מחוץ למלבן שתוחם את ישראל (אילת-חרמון, חוף עזה-רמת
# הגולן). עד אז מסלולים בחו"ל קיבלו אזור ישראלי לפי המשך הקווים מעבר לגבולות -
# בודפשט/וינה "צפון", לאוס/נפאל "רמת הגולן" או "נגב". מלבן גס מספיק: בפינות שלו
# יש קצת סיני/ירדן/לבנון, ושם אין מסלולים.
ISRAEL_LAT_MIN, ISRAEL_LAT_MAX = 29.4, 33.45
ISRAEL_LON_MIN, ISRAEL_LON_MAX = 34.15, 35.95

REGION_ORDER = ["רמת הגולן והחרמון", "בקעת הירדן", "צפון", "מרכז", "ירושלים ומדבר יהודה", "נגב וערבה", "חו״ל"]


def _side_of_line(lat, lon, p1, p2):
    """סימן של מכפלה וקטורית - צד של הנקודה ביחס לקו p1->p2 (מישור lat/lon מקורב
    כקרטזי, מספיק מדויק בסדר הגודל של ישראל). חיובי = צפונית/מזרחית לקו."""
    return (p2[1] - p1[1]) * (lat - p1[0]) - (p2[0] - p1[0]) * (lon - p1[1])


def classify_point_region(lat, lon):
    if not (ISRAEL_LAT_MIN <= lat <= ISRAEL_LAT_MAX and ISRAEL_LON_MIN <= lon <= ISRAEL_LON_MAX):
        return "חו״ל"
    if lon >= GOLAN_LON_CUTOFF and _side_of_line(lat, lon, ASHKELON, BEIT_GUVRIN) > 0:
        return "רמת הגולן והחרמון"
    if JORDAN_VALLEY_LON_MIN <= lon <= JORDAN_VALLEY_LON_MAX and JORDAN_VALLEY_LAT_MIN <= lat <= JORDAN_VALLEY_LAT_MAX:
        return "בקעת הירדן"
    if lat >= GIVAT_OZ_LAT:
        return "צפון"
    if lat >= JUDEA_NORTH_LAT_CUTOFF:
        return "מרכז"
    if lon < CENTER_JUDEA_LON_CUTOFF:
        if _side_of_line(lat, lon, ASHKELON, BEIT_GUVRIN) > 0:
            return "מרכז"
        return "נגב וערבה"
    if lat >= JUDEA_NEGEV_LAT_CUTOFF:
        return "ירושלים ומדבר יהודה"
    return "נגב וערבה"


def classify_route_regions(coords):
    """מסווג כל נקודה נדגמת למחוז אחד, ומחזיר את **איחוד** האזורים שנמצאו - כך
    שמסלול שחוצה בין שני אזורים סמוכים (למשל מתחיל במרכז ומסתיים בירושלים) מסומן
    בשניהם באופן טבעי, בלי צורך במנגנון "רצועת חפיפה" נפרד - בדיוק כמו שהמשתמש
    ביקש ("ניתן יהיה לשמור לכל מסלול יותר מאזור אחד בתנאי שנושקים")."""
    if not coords:
        return []
    samples = renamer.sample_points(coords)
    found = {classify_point_region(lat, lon) for lat, lon in samples}
    return [r for r in REGION_ORDER if r in found]


# ---------- ניקוי קפיצות GPS (שיבוש/ריגול), 17.08.2026 ----------
#
# פורט ישיר של האלגוריתם הקיים והמוכח בכלי "ניקוי קובץ GPX" של האתר עצמו
# (YR1/bike/gpx_cleaner/gpx_cleaner.html, reprocess()) - לא המצאה מחדש. משתמש
# בסף ברירת המחדל "רכיבה" של הכלי המקורי (המקל מבין השניים, בטוח כסף אחיד
# לכל המסלולים) - לא לפי activity שכבר מסווג לכל מסלול, כי הסיווג עצמו עלול
# להיות מוטה ע"י אותה קפיצה (מהירות ממוצעת מנופחת -> activity שגוי) לפני
# שהניקוי קרה - תלות מעגלית שצריך להימנע ממנה.
CLEAN_MAX_SPEED_KMH = 80.0
CLEAN_MAX_ELE_DIFF_M = 35.0
INVALID_REMOVED_RATIO = 0.2   # מעל 20% נקודות שהוסרו -> "מסלול לא תקין"
INVALID_MIN_POINTS = 10       # פחות מזה נקודות נשארות -> "מסלול לא תקין" גם אם היחס נמוך

# "עוגן מורעל" ומנגנון resync, נוסף 17.08.2026 - ראו הסבר מלא בתוך clean_track_points.
RESYNC_MIN_RUN = 3
# תקרת מרחק ל-resync, נוספה אחרי בדיקה בפועל על 5 קבצים: הגרסה הראשונה (בלי
# תקרה) תיקנה נכון קבצים עם עוגן מורעל אמיתי (קפיצות resync של 0.03-2.5 ק"מ),
# אבל גם "אימצה" בטעות אשכולות GPS מרוגלים/משובשים לגמרי כעוגן חדש - נמצא
# בפועל בקובץ עם קפיצות resync חוזרות של 94-178 ק"מ (בדיוק דפוס הריגול לעמאן
# שהאלגוריתם המקורי נבנה כדי לתפוס!), שגרם למרחק מדווח מנופח לגמרי (380-741
# ק"מ למסלול רכיבה/הליכה מקומי). 10 ק"מ נבחר כי הוא הרבה מעל הקפיצות הלגיטימיות
# שנמצאו בפועל (עד 2.5 ק"מ) והרבה מתחת לקפיצות המרוגלות שנמצאו בפועל (94+ ק"מ).
MAX_RESYNC_JUMP_KM = 10.0


def _points_consistent(a, b):
    """בדיוק אותה בדיקת סף כמו בלולאה הראשית של clean_track_points - אבל בין שתי
    נקודות גולמיות עוקבות (סדר קובץ), לא מול נקודת-הייחוס. משמש רק לבדיקת
    resync (ראו למטה): האם קטע קטן של נקודות עוקבות עקבי-פנימית בפני עצמו."""
    if a["time"] is None or b["time"] is None:
        return True
    dt = (b["time"] - a["time"]).total_seconds()
    if dt <= 0:
        return True
    dist = renamer.haversine_km(a["lat"], a["lon"], b["lat"], b["lon"])
    speed = dist / dt * 3600
    ele_diff = abs(b["ele"] - a["ele"]) if (a["ele"] is not None and b["ele"] is not None) else 0
    return speed <= CLEAN_MAX_SPEED_KMH and ele_diff <= CLEAN_MAX_ELE_DIFF_M


def clean_track_points(points):
    """מנקה קפיצות GPS בלתי-אפשריות (למשל הקפיצה החוזרת שנמצאה בפועל לשדה
    התעופה המלכה עליא בעמאן, 31.717/35.999 - ראו תיעוד מלא ב-README). ההיגיון:
    נקודה נבדקת מול נקודת-הייחוס האחרונה **שהתקבלה** (לא הנקודה הקודמת בקובץ) -
    אם המהירות המרומזת או הפרש הגובה חורגים מהסף, הנקודה נדחית **ונקודת הייחוס
    לא זזה**. כך קפיצה שנמשכת נקודה בודדת או אלפי נקודות ברצף (נמצא בפועל: קובץ
    עם 99.8% מהנקודות "תקועות" בשיבוש לאורך שעה שלמה) מטופלת באותו אופן בדיוק,
    בלי צורך להעריך מראש כמה נקודות הקפיצה תפסה - כל הנקודות הרחוקות/מהירות
    מדי מהנקודה התקינה האחרונה נדחות ברצף, עד שמגיעה נקודה שבאמת הגיונית שוב.

    תוקן 17.08.2026 - "עוגן מורעל": נמצא בפועל בקובץ אמיתי (2013-09-26,
    געתון_כפר ורדים_מנות) שקפיצת GPS יחידה מיד אחרי נקודת ההתחלה השאירה את
    נקודת הייחוס קפואה שם, וכ-799 נקודות אמיתיות (כ-45 דקות רכיבה של ממש) שבאו
    אחריה נדחו בשרשרת - לא כי הן עצמן שגויות, אלא כי נמדדו מול עוגן ישן/רחוק.
    הפתרון: כשנקודה נדחית מול העוגן, בודקים אם היא פותחת קטע עקבי-פנימית (לפי
    _points_consistent, בין נקודות עוקבות בקטע - לא מול העוגן הישן) באורך
    RESYNC_MIN_RUN לפחות. אם כן - כנראה שמצאנו קטע אמיתי שהתנתק מהעוגן, ומאמצים
    אותו כעוגן חדש (ה"קפיצה" עצמה, אם הייתה, נשארת כמעבר בודד וממוקם בין שתי
    נקודות אמיתיות - שגיאת מרחק חד-פעמית ומוגבלת, לא אובדן מאות נקודות אמיתיות).
    מקרה קצה נוסף: אם הקטע העקבי נמצא **לפני** שאושרה אף נקודה אמיתית מלבד זרע
    ההתחלה (kept עדיין רק points[0]) - סימן שנקודת ההתחלה עצמה היא הבעיה (למשל
    "fix" GPS ראשוני מיושן שנקלט לפני שהמכשיר נעל מיקום אמיתי), לא הקטע החדש;
    במקרה כזה מוותרים על נקודת ההתחלה ופותחים מחדש מהקטע העקבי.

    מחזיר (kept_points, removed_count)."""
    if not points:
        return points, 0
    n = len(points)
    kept = [points[0]]
    ref = points[0]
    removed_count = 0
    i = 1
    while i < n:
        p = points[i]
        if p["time"] is None or ref["time"] is None:
            kept.append(p)  # אין timestamp להשוואה - אי אפשר לחשב מהירות, שומרים
            ref = p
            i += 1
            continue
        dt = (p["time"] - ref["time"]).total_seconds()
        dist = renamer.haversine_km(ref["lat"], ref["lon"], p["lat"], p["lon"])
        speed = (dist / dt * 3600) if dt > 0 else 0
        ele_diff = abs(p["ele"] - ref["ele"]) if (p["ele"] is not None and ref["ele"] is not None) else 0
        if speed <= CLEAN_MAX_SPEED_KMH and ele_diff <= CLEAN_MAX_ELE_DIFF_M:
            kept.append(p)
            ref = p
            i += 1
            continue

        # p נדחתה מול העוגן הנוכחי - בדיקת resync: האם מתחיל כאן קטע עקבי-פנימית
        # (לפי המעבר הישיר בין נקודות עוקבות בקטע, לא מול העוגן) באורך מספיק,
        # **וגם** לא רחוק מדי מהעוגן הישן (ראו MAX_RESYNC_JUMP_KM למעלה - בלי
        # התקרה הזו, אשכול מרוגל ועקבי-פנימית-בפני-עצמו במיקום מזויף רחוק היה
        # מתקבל בטעות כעוגן "לגיטימי")?
        run = [p]
        j = i + 1
        while j < n and len(run) < RESYNC_MIN_RUN:
            if _points_consistent(run[-1], points[j]):
                run.append(points[j])
                j += 1
            else:
                break
        jump_dist = renamer.haversine_km(ref["lat"], ref["lon"], run[0]["lat"], run[0]["lon"])

        if len(run) >= RESYNC_MIN_RUN and jump_dist <= MAX_RESYNC_JUMP_KM:
            if len(kept) == 1 and kept[0] is points[0]:
                # אף נקודה אמיתית לא אושרה עדיין מלבד זרע ההתחלה - נקודת ההתחלה
                # עצמה כנראה הבעיה, לא הקטע החדש. מוותרים עליה ופותחים מחדש.
                removed_count += 1
                kept = list(run)
            else:
                kept.extend(run)
            ref = run[-1]
            i = j
        else:
            removed_count += 1
            i += 1
    return kept, removed_count


# זיהוי נסיעה ברכב בתוך הקלטה (נוסף 25.10.2026) - הקלטה שנשארה דולקת ברכב היא
# טעות: מסלול "רכיבה-נסיעה-רכיבה" צריך להתחלק לשני מסלולים, ונסיעה בהתחלה/בסוף
# צריכה להיחתך. כאן רק מזהים ומסמנים (שדה "driving" ברשומה, ותגית בקטלוג) - לא
# מתקנים את הקובץ. ההבחנה: רכב מהיר גם במישור ובעלייה, אופניים מהירים רק בירידה.
# לכן חלון של DRIVE_WINDOW_S שניות סביב כל נקודה נחשב נסיעה אם המהירות הממוצעת בו
# מעל סף ה"מישור" בלי ירידה של יותר מ-DRIVE_DESCENT_TOL_M, או מעל סף ה"כל מצב".
# נבדק על כל ההקלטות בקטלוג: סף ממוצע פשוט (45 קמ"ש, בלי תנאי הירידה) סימן 73
# מסלולים - כמעט כולם הירידה המהירה מגעתון באופניים, לא נסיעה. עם תנאי הירידה - 9.
DRIVE_WINDOW_S = 120
DRIVE_MIN_DURATION_S = 60     # נסיעה קצרה מזה לא מסומנת (רמזור/האצה רגעית)
DRIVE_DESCENT_TOL_M = 5       # ירידה קטנה מזה בחלון נחשבת "מישור"
DRIVE_FLAT_KMH = 40.0         # ממוצע במישור/עלייה מעל זה - נסיעה
DRIVE_ANY_KMH = 70.0          # ממוצע בכל מצב מעל זה - נסיעה
# קטע שזוהה נשמר רק אם גם **החציון** של המהירות בין נקודות עוקבות בתוכו מעל
# DRIVE_FLAT_KMH: בנסיעה אמיתית המהירות יציבה (נמדד: חציון 44-71 קמ"ש), ואילו
# שאריות של קפיצות GPS (ראו MAX_RESYNC_JUMP_KM ב-clean_track_points) הן כמה צעדים
# ענקיים בודדים (190-307 קמ"ש) בתוך תנועה איטית (חציון 7-23) שמנפחים את הממוצע.
# סף אחד לכל המסלולים, לא לפי activity - בדיוק כמו CLEAN_MAX_SPEED_KMH למעלה: הסיווג
# הליכה/רכיבה לא אמין (נמצא: רכיבות של 30-44 ק"מ מסווגות "הליכה"), וסף הליכה (נבדק
# 15 קמ"ש) סימן בהן רכיבה רגילה כנסיעה - 22 מסלולים שגויים.


def detect_driving(points):
    """מחזיר רשימת קטעי נסיעה ברכב: [{"start", "end" (ISO, UTC), "km"}], ריקה אם אין.
    points - נקודות אחרי clean_track_points (קפיצות GPS כבר הוסרו). נקודות בלי זמן
    לא נבדקות."""
    pts = [p for p in points if p["time"] is not None]
    if len(pts) < 2:
        return []
    times = [p["time"].timestamp() for p in pts]
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + renamer.haversine_km(pts[i - 1]["lat"], pts[i - 1]["lon"], pts[i]["lat"], pts[i]["lon"]))

    driving = []
    for i in range(len(pts)):
        j = bisect.bisect_left(times, times[i] - DRIVE_WINDOW_S / 2)
        k = bisect.bisect_right(times, times[i] + DRIVE_WINDOW_S / 2) - 1
        span = times[k] - times[j] if j < k else 0
        if span < 30:
            driving.append(False)
            continue
        kmh = (cum[k] - cum[j]) / span * 3600
        ele_j, ele_k = pts[j]["ele"], pts[k]["ele"]
        not_descending = ele_j is not None and ele_k is not None and ele_k - ele_j > -DRIVE_DESCENT_TOL_M
        driving.append((kmh > DRIVE_FLAT_KMH and not_descending) or kmh > DRIVE_ANY_KMH)

    blocks = []
    i = 0
    while i < len(pts):
        if not driving[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(pts) and driving[j + 1]:
            j += 1
        steps = sorted((cum[m + 1] - cum[m]) / (times[m + 1] - times[m]) * 3600
                       for m in range(i, j) if times[m + 1] > times[m])
        steady = bool(steps) and steps[len(steps) // 2] > DRIVE_FLAT_KMH
        if times[j] - times[i] >= DRIVE_MIN_DURATION_S and steady:
            blocks.append({"start": pts[i]["time"].isoformat(), "end": pts[j]["time"].isoformat(),
                           "km": round(cum[j] - cum[i], 1)})
        i = j + 1
    return blocks


def calc_distance_km(coords):
    """מרחק מצטבר מהנקודות שנשמרו אחרי ניקוי - **לא** משתמשים ב-distance_km
    שמחזיר analyze_file() הקיים, כי הוא מחושב מהנקודות הגולמיות (כולל קפיצות),
    ולכן היה מנופח לכל קובץ עם שיבוש GPS (נצפה בפועל: 169 ק"מ למסלול מקומי
    שאמור להיות 20-40 ק"מ)."""
    total = 0.0
    for i in range(1, len(coords)):
        total += renamer.haversine_km(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1])
    return round(total, 2)


def find_nearby_settlement_names(coords, settlements_db):
    """עוטף את find_nearby_settlements הקיים בהרחבת רדיוס הדרגתית, בדיוק כמו הלולאה
    שכבר קיימת בתוך renamer.main() - אבל מופעל כאן על כל קובץ (גם קבצים שכבר יש להם
    שם משמעותי ולכן renamer.main() לא נגע בהם, ולכן גם לא חישב עבורם ישובים סמוכים)."""
    if not coords:
        return []
    samples = renamer.sample_points(coords)
    radius = renamer.DEFAULT_RADIUS_KM
    matches = renamer.find_nearby_settlements(samples, settlements_db, radius)
    while len(matches) < renamer.MIN_SETTLEMENTS_IN_NAME and radius < renamer.MAX_RADIUS_KM:
        radius *= renamer.RADIUS_STEP_MULTIPLIER
        matches = renamer.find_nearby_settlements(samples, settlements_db, radius)
    return [name for name, _ in matches[:renamer.MAX_SETTLEMENTS_IN_NAME]]


def determine_display_date(path: Path, times):
    """אותה שרשרת נפילה-לאחור בדיוק שכבר קיימת בתוך renamer.main(): קודם תאריך משם
    הקובץ, אחר כך timestamps בתוך הקובץ, ולבסוף תאריך שינוי הקובץ."""
    date_obj = renamer.extract_date_from_filename(path.stem)
    if date_obj:
        return date_obj, "שם קובץ"
    valid_times = [t for t in times if t is not None]
    if valid_times:
        return min(valid_times).date(), "timestamps בקובץ"
    return datetime.fromtimestamp(path.stat().st_mtime).date(), "תאריך שינוי הקובץ (גיבוי)"


def normalize_source_guess(source_guess: str) -> str:
    """gpx_analyzer.py הקיים מחזיר שלושה נוסחים שונים לאותה משמעות ("תכנון מסלול",
    "תכנון מסלול (route)", "תכנון מסלול (לפי שם קובץ)") - הבדל בין ענפי הקוד השונים
    שקבעו את הסיווג, לא הבדל משמעותי לצורך תגית בקטלוג. מאחד אותם לתווית אחת אחידה."""
    if source_guess.startswith("תכנון מסלול"):
        return "תכנון מסלול"
    return source_guess


def content_signature(path: Path):
    """חתימת תוכן יציבה למסלול - **זהה בכוונה** ל-signature() ב-import_gpx_batch.py
    (לא שכפול-בטעות, אלא אותה הגדרה בדיוק בשני מקומות - ראו הערה שם על עיגול
    חותמת הזמן לשנייה השלמה). משמשת כאן כמפתח ל-route_ids.json במקום שם קובץ
    (ראו תיקון 20.08.2026 למטה) - מבוססת על points גולמיים (extract_track_points,
    לא points אחרי clean_track_points), כדי שהחתימה תישאר יציבה גם אם אלגוריתם
    הניקוי משתנה בעתיד, לא רק אם שם הקובץ משתנה."""
    return content_signature_from_points(extract_track_points(path))


def content_signature_from_points(points):
    """כמו content_signature, אבל מקבלת points שכבר חולצו - נמנעת מפענוח כפול
    של אותו קובץ XML (unified caller ב-main() כבר שולף points בכל מקרה)."""
    if not points:
        return None
    times = [p["time"] for p in points if p["time"] is not None]
    first_t = min(times).replace(microsecond=0).isoformat() if times else None
    sig = (
        len(points),
        first_t,
        round(points[0]["lat"], 5),
        round(points[0]["lon"], 5),
        round(points[-1]["lat"], 5),
        round(points[-1]["lon"], 5),
    )
    return "|".join(str(x) for x in sig)


def load_route_ids(support_data_dir: Path) -> dict:
    """מזהה קבוע ("id") לכל מסלול, נוסף 18.08.2026 - נשמר בקובץ route_ids.json
    נפרד (לא בתוך routes-catalog.json עצמו, כדי שהמיפוי ישרוד גם אם
    routes-catalog.json נבנה מחדש מאפס).

    תוקן 20.08.2026 - **המפתח הוא content_signature, לא שם קובץ**: במקור המפתח
    היה שם הקובץ, ושינוי שם בפועל נחשב "קובץ חדש" וקיבל מזהה חדש. זה התנגש
    ישירות עם rename_by_chronological_order.py (שינה שם ל-584/601 קבצים בבת
    אחת, ראו שם) - היה מבטל את היציבות של כמעט כל מזהה קיים. עם מפתח לפי תוכן,
    שינוי שם (בלי שינוי בנקודות עצמן) לא נוגע במזהה בכלל - יציב באמת, לא רק
    "יציב כל עוד לא משנים שם"."""
    path = support_data_dir / "route_ids.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def assign_route_ids(signatures, id_map: dict) -> dict:
    next_id = (max(id_map.values()) + 1) if id_map else 1
    for sig in sorted(s for s in signatures if s is not None):
        if sig not in id_map:
            id_map[sig] = next_id
            next_id += 1
    return id_map


def save_route_ids(id_map: dict, support_data_dir: Path):
    path = support_data_dir / "route_ids.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(id_map, f, ensure_ascii=False, indent=2, sort_keys=True)


# מטמון בין-הרצות לשלב הניתוח (נוסף 22.08.2026) - לפני זה כל הרצה ניתחה מחדש
# את כל קבצי ה-GPX, גם כשהשינוי היחיד היה הוספת קובץ אחד. המפתח לזיהוי "לא
# השתנה" הוא שם קובץ + גודל + מועד שינוי (mtime) - זול לבדוק (stat() בלבד,
# בלי לפתוח את הקובץ), ומספיק כדי לדעת בבטחון שהניתוח הקודם עדיין תקף. שומרים
# את הרשומה **כולל** "_coords" (לא רק את הגרסה הציבורית) כי generate_thumbnails()
# צריך אותו גם לרשומות שמגיעות מהמטמון (למשל אם התמונה הממוזערת נמחקה חיצונית).
def load_build_cache(support_data_dir: Path) -> dict:
    path = support_data_dir / "catalog_build_cache.json"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_build_cache(cache: dict, support_data_dir: Path):
    path = support_data_dir / "catalog_build_cache.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)


# תיקונים ידניים לסיווג האוטומטי (נוסף 05.10.2026) - support_data/route_overrides.json.
# הסיווג של gpx_analyzer.py (הליכה/רכיבה לפי מהירות, הקלטה/תכנון לפי timestamps)
# שגוי לקבצים שהורדו ממקור חיצוני: למשל קטעי שביל ישראל לאופניים (ibt*) - חלקם
# עם timestamps של מי שהקליט אותם במקור, וקצב שנראה כמו הליכה. כלל = תבנית שם
# קובץ (fnmatch, לא תלוי אותיות גדולות/קטנות) + השדות לכפות. כמה כללים תואמים -
# מתמזגים לפי הסדר (המאוחר גובר).
# שדה אופציונלי "creator" (נוסף 19.11.2026): הכלל חל רק על קבצים שתכונת creator
# בתג <gpx> שלהם שווה לערך הזה (לא תלוי אותיות גדולות/קטנות) - למשל "StravaGPX"
# לכל מה שהורד מסטרבה, בלי תלות בשם הקובץ.
ALLOWED_OVERRIDE_VALUES = {
    "activity": {"רכיבת אופניים", "הליכה רגלית"},
    "source": {"הקלטה", "תכנון מסלול"},
}


def load_route_overrides(support_data_dir: Path) -> list:
    path = support_data_dir / "route_overrides.json"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        rules = json.load(f).get("rules", [])
    for rule in rules:
        if "pattern" not in rule:
            raise ValueError(f"route_overrides.json: כלל בלי pattern: {rule}")
        if "creator" in rule and not isinstance(rule["creator"], str):
            raise ValueError(f"route_overrides.json: creator חייב להיות מחרוזת: {rule}")
        for field, allowed in ALLOWED_OVERRIDE_VALUES.items():
            if field in rule and rule[field] not in allowed:
                raise ValueError(f'route_overrides.json: ערך לא חוקי "{rule[field]}" בשדה {field} '
                                 f"(מותר: {sorted(allowed)})")
    return rules


GPX_CREATOR_RE = re.compile(r'<gpx\b[^>]*?\bcreator\s*=\s*["\']([^"\']*)["\']', re.IGNORECASE | re.DOTALL)


def gpx_creator(path: Path) -> str:
    """ערך התכונה creator של תג <gpx> (מתחילת הקובץ בלבד), או "" אם אין."""
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            m = GPX_CREATOR_RE.search(f.read(4096))
    except OSError:
        return ""
    return m.group(1).strip() if m else ""


def find_override(file_name: str, rules: list, creator: str = "") -> dict:
    override = {}
    for rule in rules:
        if "creator" in rule and rule["creator"].strip().lower() != (creator or "").strip().lower():
            continue
        if fnmatch.fnmatch(file_name.lower(), rule["pattern"].lower()):
            override.update({k: rule[k] for k in ALLOWED_OVERRIDE_VALUES if k in rule})
    return override


# פרמטר מרחק לסוג פעילות "לא ברור" (אושר ע"י יאיר 06.12.2026): הסיווג הרגיל (מהירות,
# זמנים, שם קובץ, route_overrides.json, והכלל שקובץ בלי זמנים הוא "לא ברור") לא משתנה.
# רק מסלול שיצא ממנו "לא ברור" (כולל "לא ברור (מהירות חריגה...)") ואורכו מעל הסף -
# מסווג רכיבה: מעל 16 ק"מ זה בטוח רכיבה. הערך מסומן "(לפי מרחק)" כדי שיהיה ברור
# מאיפה הגיע; כל הבדיקות באתר לפי תחילית ("רכיבת"), כך שהוא נספר כרכיבה בכל מקום.
# מוחל על כל רשומה בכל בנייה (גם מהמטמון) - ראו main(). העלאת הסף בעתיד לא תחזיר
# רשומות מהמטמון ל"לא ברור" - צריך בנייה מלאה (מחיקת build_cache) אחרי שינוי כזה.
UNCLEAR_CYCLING_MIN_KM = 16.0

# סיווג הליכה/רכיבה לפי מהירות **בתנועה** (אושר ע"י יאיר 06.12.2026). עד אז הסיווג היה
# לפי המהירות הממוצעת על כל הזמן (gpx_analyzer: avg_speed_kmh), כולל עמידה - ורכיבה עם
# עצירה ארוכה או מכשיר שנשאר דלוק בבית סווגה הליכה (נצפה: #582, 46 דק' עצירה, 7.0 ->
# 17.2 קמ"ש בתנועה; #542, 5.4 שעות דלוק בבית). "בתנועה" = אותה הגדרה כמו "זמן בתנועה"
# בכרטיס המסלול ב-catalog.html (MOVING_*): חלונות של 30 שנ', חלון נספר אם המהירות בו
# לפחות 1.5 קמ"ש, פער של יותר מ-15 דק' בין נקודות לא נספר. קטעי נסיעה ברכב (driving)
# לא נספרים. גבול ההליכה תלוי באורך: 7 קמ"ש עד 7 ק"מ, 5.5 קמ"ש מעל 7 ק"מ (נבדק על 424
# הקלטות: כל ההליכות מעל 7 ק"מ זזות 2.4-5.1 קמ"ש בתנועה, הרכיבות הארוכות מ-7.9).
MOVING_WINDOW_S = 30
MOVING_MIN_KMH = 1.5
MOVING_MAX_GAP_S = 900
WALK_MAX_KMH_SHORT = 7.0     # מסלול עד WALK_SHORT_MAX_KM
WALK_MAX_KMH_LONG = 5.5      # מסלול ארוך יותר
WALK_SHORT_MAX_KM = 7.0
ACTIVITY_RULE_VERSION = 2    # רשומה מהמטמון עם גרסה ישנה יותר - הסיווג מחושב מחדש (ראו main)


def moving_speed_kmh(points, driving):
    """מהירות ממוצעת בתנועה (ק"מ בתנועה / שעות בתנועה), או None אם אין מספיק זמנים."""
    blocks = [(datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"])) for b in driving or []]
    pts = [p for p in points if p["time"] is not None
           and not any(s <= p["time"] <= e for s, e in blocks)]
    moving_s = moving_km = win_s = win_km = 0.0
    for a, b in zip(pts, pts[1:]):
        dt = (b["time"] - a["time"]).total_seconds()
        if a.get("seg", 0) == b.get("seg", 0) and 0 < dt <= MOVING_MAX_GAP_S:
            win_s += dt
            win_km += renamer.haversine_km(a["lat"], a["lon"], b["lat"], b["lon"])
            if win_s >= MOVING_WINDOW_S:
                if win_km / (win_s / 3600) >= MOVING_MIN_KMH:
                    moving_s += win_s
                    moving_km += win_km
                win_s = win_km = 0.0
        else:
            win_s = win_km = 0.0
    if moving_s <= 0:
        return None
    return moving_km / (moving_s / 3600)


def decide_activity(info, override, is_planned, points, driving, distance_km):
    """סוג הפעילות של מסלול. points - אחרי clean_track_points; driving - detect_driving.
    סדר: קובץ בלי זמנים -> "לא ברור" (כלל גורף, גובר גם על תיקון ידני); תיקון ידני
    (route_overrides.json); מהירות בתנועה; ואם אין מספיק זמנים - הניחוש של gpx_analyzer.
    פרמטר המרחק ל"לא ברור" מוחל אחר כך, ב-apply_distance_activity_rule()."""
    if info.get("points_with_time_pct", 0) <= analyzer.PLANNED_MAX_TIME_RATIO * 100:
        return "לא ברור"
    if "activity" in override:
        return override["activity"]
    if not is_planned:
        speed = moving_speed_kmh(points, driving)
        if speed is not None:
            return activity_by_moving_speed(speed, distance_km)
    return info["activity_guess"]


def activity_for_cached_record(path: Path, record: dict, override: dict):
    """הסיווג מחדש לרשומה מהמטמון שנבנתה בכלל ישן (ACTIVITY_RULE_VERSION) - בלי ניתוח
    מלא, כדי לא לסמן את הקובץ "נותח עכשיו" ולמחוק בלי צורך תמונות ממוזערות."""
    info = analyzer.analyze_file(path)
    is_planned = record["source"] == "תכנון מסלול"
    points = [] if is_planned else clean_track_points(extract_track_points(path))[0]
    return decide_activity(info, override or {}, is_planned, points, record.get("driving") or [],
                           record["distance_km"])


def activity_by_moving_speed(speed, distance_km):
    walk_max = WALK_MAX_KMH_SHORT if distance_km <= WALK_SHORT_MAX_KM else WALK_MAX_KMH_LONG
    if speed <= walk_max:
        return "הליכה רגלית"
    if speed <= analyzer.CYCLE_MAX_SPEED_KMH:
        return "רכיבת אופניים"
    return f"לא ברור (מהירות חריגה: {round(speed, 1)} קמ״ש)"
ACTIVITY_BY_DISTANCE = "רכיבת אופניים (לפי מרחק)"


def apply_distance_activity_rule(record: dict) -> dict:
    # מסלול בחו"ל (אושר ע"י יאיר 06.12.2026): הפעילות ריקה - בחו"ל יכולה להיות גם
    # פעילות אחרת (נסיעה בטוקטוק/סירה, טיול מודרך וכו'), ומהירות/מרחק לא מעידים עליה.
    # גובר על כל שאר הכללים, כולל תיקון ידני ופרמטר המרחק. חל גם על רשומות מהמטמון,
    # כי האזורים מחושבים מחדש בכל בנייה לפני הקריאה לכאן.
    if "חו״ל" in (record.get("regions") or []):
        record["activity"] = ""
    elif record.get("activity", "").startswith("לא ברור") and (record.get("distance_km") or 0) > UNCLEAR_CYCLING_MIN_KM:
        record["activity"] = ACTIVITY_BY_DISTANCE
    return record


def build_catalog_record(path: Path, info: dict, points: list, settlements_db, route_id: int,
                         override: dict = None):
    source = normalize_source_guess(info["source_guess"])  # "הקלטה" / "תכנון מסלול" / "לא ברור"
    override = override or {}
    source = override.get("source", source)  # תיקון ידני, ראו load_route_overrides()
    # סוג הפעילות נקבע ב-decide_activity() אחרי הניקוי וזיהוי הנסיעה (למטה).
    # כלל גורף (אושר ע"י יאיר 22.11.2026): קובץ בלי חותמות זמן (עד 10% מהנקודות,
    # PLANNED_MAX_TIME_RATIO) הוא תמיד תכנון מסלול עם סוג פעילות "לא ברור" - גובר
    # גם על route_overrides.json (למשל ייצוא סטרבה בלי זמנים, שקודם סווג כהקלטת
    # רכיבה). בלי זמנים אי אפשר לדעת אם זו הקלטה, ולא באיזו מהירות נעשתה.
    if info.get("points_with_time_pct", 0) <= analyzer.PLANNED_MAX_TIME_RATIO * 100:
        source = "תכנון מסלול"
    is_planned = source == "תכנון מסלול"

    # ניקוי קפיצות GPS מבוסס על מהירות/הפרש-גובה **מרומזים מחותמות הזמן** בין
    # נקודות. במסלול מתוכנן (source == "תכנון מסלול") אין הקלטת GPS אמיתית
    # שיכולה להישבש/להיות מזויפת בכלל - וגם אם יש timestamps בקובץ (ראו
    # UNIFORM_TIMESTAMP_* ב-gpx_analyzer.py) הם מלאכותיים ולא משקפים זמן אמיתי
    # בין נקודות, כך שחישוב "מהירות" מהם חסר משמעות וגורם ל"לא תקין" שגוי (נצפה
    # בפועל: מהירות מרומזת של 1,343 קמ"ש בקובץ תכנון תקין לגמרי). לכן מדלגים
    # לגמרי על הניקוי ועל הדגל "לא תקין" למסלולים מתוכננים - נשמרות כל הנקודות
    # כמו שהן, נסמכים על הקואורדינטות הגולמיות בלבד.
    original_count = len(points)
    if is_planned:
        removed_count = 0
        driving = []  # אין זמנים אמיתיים במסלול מתוכנן - אין ממה לזהות נסיעה
    else:
        points, removed_count = clean_track_points(points)
        driving = detect_driving(points)

    coords = [(p["lat"], p["lon"]) for p in points]
    segment_starts = split_segments(points)
    distance_km = round(sum(calc_distance_km(seg) for seg in coords_by_segment(coords, segment_starts)), 2)

    activity = decide_activity(info, override, is_planned, points, driving, distance_km)

    elevations = [p["ele"] for p in points]
    times = [p["time"] for p in points]

    date_obj, date_source = determine_display_date(path, times)
    settlements = find_nearby_settlement_names(coords, settlements_db)
    elevation_gain, elevation_loss = calc_elevation_gain_loss(elevations)

    # "לא תקין" - נצפה בפועל שקפיצת GPS יחידה (כמו לשדה תעופה בעמאן) יכולה
    # להימשך בין נקודה בודדת ל-99.8% מהקובץ. אם הוסר חלק גדול מדי, או נשארו
    # מעט מדי נקודות, כנראה שאין כאן בכלל מסלול אמיתי-ברובו לסמוך עליו.
    # לא רלוונטי למסלול מתוכנן (ראו למעלה) - שם הדגל תמיד False.
    if is_planned:
        invalid = False
    else:
        removed_ratio = (removed_count / original_count) if original_count else 0
        invalid = removed_ratio > INVALID_REMOVED_RATIO or len(points) < INVALID_MIN_POINTS

    return {
        "id": route_id,
        "file_name": path.name,
        "gpx_path": f"GPX_files/{path.name}",
        "date": date_obj.isoformat(),
        "date_source": date_source,
        "activity": activity,
        "source": source,
        "distance_km": distance_km,
        "_activity_rule": ACTIVITY_RULE_VERSION,  # שדה עבודה (מטמון) - מוסר לפני הכתיבה לקובץ
        "elevation_gain_m": elevation_gain,
        "elevation_loss_m": elevation_loss,
        "point_count": len(points),
        # נקודות התחלה/סיום - נוספו 22.08.2026 כדי לאפשר בקטלוג.html חיפוש לפי
        # קורדינטות (לא היה קיים שום שדה קואורדינטה ברשומה עד כה).
        "start_lat": round(coords[0][0], 5) if coords else None,
        "start_lon": round(coords[0][1], 5) if coords else None,
        "end_lat": round(coords[-1][0], 5) if coords else None,
        "end_lon": round(coords[-1][1], 5) if coords else None,
        "regions": classify_route_regions(coords),
        "settlements": settlements,
        # True/False מפורש (לא רק הסתמכות על רשימה ריקה) - כדי שדף הקטלוג יוכל
        # להציג תגית ברורה ("מיקום לא זוהה") במקום עמודת ישובים ריקה לא-מוסברת.
        "settlements_found": bool(settlements),
        # מסלול "לא תקין" - ראו הסבר למעלה. גם אם לא תקין, עדיין מוצג בקטלוג
        # (עם הנתונים הנקיים שכן נשארו) - לא נמחק ולא מוסתר, רק מסומן ונדחק
        # לתחתית הרשימה בדף עצמו.
        "invalid": invalid,
        "removed_points": removed_count,
        # קטעי נסיעה ברכב בתוך ההקלטה (ראו detect_driving) - רשימה ריקה = תקין.
        # מסלול עם נסיעה מסומן בקטלוג כטעות ונדחק לתחתית, כמו "לא תקין".
        "driving": driving,
        "thumbnail": None,  # ימולא ב-generate_thumbnails, או יישאר None אם אין נקודות
        "_coords": [[lat, lon] for lat, lon in coords],  # שדה עבודה זמני - מוסר לפני הכתיבה לקובץ
        "_segment_starts": segment_starts,  # שדה עבודה זמני (ראו split_segments) - מוסר לפני הכתיבה לקובץ
    }


# מסלולים מפושטים לחיפוש לפי קורדינטות (נוסף 05.10.2026) - data/routes-tracks.json.
# catalog.html מודד בחיפוש לפי קורדינטות את המרחק הקצר ביותר **לקו המסלול כולו**
# (לא רק לנקודות התחלה/סיום), עם רדיוס שהמשתמש קובע (50-9999 מ'). לשם כך הוא צריך
# את קו המסלול - אבל לא בכל הצפיפות של קובץ ה-GPX: Douglas-Peucker עם סבולת
# TRACK_SIMPLIFY_TOLERANCE_M שומר כל נקודה שהשמטתה הייתה מזיזה את הקו ביותר מזה,
# כך שהשגיאה המקסימלית במרחק המחושב חסומה בסבולת (קטנה בהרבה מהרדיוס המינימלי).
# קובץ נפרד מהקטלוג כדי שהדף יטען אותו רק בחיפוש הראשון לפי קורדינטות.
TRACK_SIMPLIFY_TOLERANCE_M = 15


def simplify_track(coords, tolerance_m=TRACK_SIMPLIFY_TOLERANCE_M):
    """Douglas-Peucker איטרטיבי (לא רקורסיבי - מסלולים של עשרות אלפי נקודות היו
    חורגים מעומק הרקורסיה של פייתון), על הקרנה מקומית שוות-מרחקים במטרים."""
    n = len(coords)
    if n <= 2:
        return list(coords)
    lat0 = math.radians(sum(c[0] for c in coords) / n)
    kx, ky = 111320.0 * math.cos(lat0), 110540.0
    xy = [(c[1] * kx, c[0] * ky) for c in coords]
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tolerance_m * tolerance_m
    while stack:
        a, b = stack.pop()
        ax, ay = xy[a]
        bx, by = xy[b]
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        worst, worst_d2 = -1, tol2
        for i in range(a + 1, b):
            px, py = xy[i]
            if seg2 == 0:
                d2 = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
                d2 = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d2 > worst_d2:
                worst, worst_d2 = i, d2
        if worst != -1:
            keep[worst] = True
            stack.append((a, worst))
            stack.append((worst, b))
    return [coords[i] for i in range(n) if keep[i]]


def track_segments_without_driving(r):
    """מקטעי הקו של מסלול ל-routes-tracks.json, בלי קטעי נסיעה ברכב (נוסף 06.12.2026).
    routes-tracks.json הוא מקור הקווים של רשת המסלולים באזור (gps_upload.html - כולל
    'חיתוך לפי מסלולים קיימים' והורדת הרשת) ושל החיפוש לפי קורדינטות (catalog.html) -
    קטע נסיעה ברכב שנשאר בו מופיע שם כאילו היה שביל. בקובץ עצמו אין זמנים, לכן החיתוך
    נעשה כאן: הנקודות שבתוך טווח הזמן של כל קטע נסיעה (r["driving"]) מוסרות, והמסלול
    מתפצל במקומן למקטעים נפרדים (בלי קו ביניהם). הקטלוג, התמונה הממוזערת והמרחק לא
    משתנים - שם הנסיעה מוצגת ומסומנת כטעות הקלטה."""
    coords = r.get("_coords") or []
    segments = coords_by_segment(coords, r.get("_segment_starts") or [])
    if not r.get("driving"):
        return segments
    points, _ = clean_track_points(extract_track_points(get_gpx_dir() / r["file_name"]))
    if len(points) != len(coords):
        print(f"  ⚠ #{r['id']}: מספר הנקודות לא תואם את הרשומה - קטעי הנסיעה לא נחתכו מ-routes-tracks.json")
        return segments
    blocks = [(datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"])) for b in r["driving"]]
    drop = [p["time"] is not None and any(s <= p["time"] <= e for s, e in blocks) for p in points]
    bounds = [0] + list(r.get("_segment_starts") or []) + [len(coords)]
    out = []
    for k in range(len(bounds) - 1):
        run = []
        for i in range(bounds[k], bounds[k + 1]):
            if drop[i]:
                if len(run) >= 2:
                    out.append(run)
                run = []
            else:
                run.append(coords[i])
        if len(run) >= 2:
            out.append(run)
    return out


def write_tracks_file(records, out_path: Path):
    """שורה אחת לכל מסלול (ממוין לפי id) - כדי שמסלול חדש/שהשתנה יופיע ב-diff
    של גיט כשורה בודדת, לא כשינוי בקובץ ענק בשורה אחת. הנקודות שטוחות
    [lat,lon,lat,lon,...] בעיגול ל-5 ספרות (~1 מ') - חוסך כמחצית מהנפח.
    מסלול עם כמה מקטעים נפרדים (ראו split_segments) נכתב כמערך של מערכים
    שטוחים, [[lat,lon,...],[lat,lon,...]] - כל מקטע מפושט בנפרד, בלי קו ביניהם."""
    def flatten(coords):
        flat = []
        for lat, lon in simplify_track(coords):
            flat.extend((round(lat, 5), round(lon, 5)))
        return flat

    lines = []
    for r in sorted(records, key=lambda r: r["id"]):
        coords = r.get("_coords") or []
        if not coords:
            continue
        segments = track_segments_without_driving(r)
        if not segments:
            continue
        data = flatten(segments[0]) if len(segments) == 1 else [flatten(seg) for seg in segments]
        lines.append(f'"{r["id"]}":' + json.dumps(data, separators=(",", ":")))
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("{\n" + ",\n".join(lines) + "\n}\n")
    return len(lines)


# קישורים קצרים לשיתוף מסלול (נוסף 10.11.2026) - /r/<id>.gpx בקובץ _redirects שבשורש
# הריפו. כלל rewrite (סטטוס 200): Netlify מגיש את הקובץ בכתובת הקצרה עצמה, כך שהנתיב
# האמיתי (/YR1/bike/route_catalog/GPX_files/...) לא מופיע בהודעה המשותפת ולא בדפדפן.
# הבלוק בין שני הסימונים נכתב מחדש במלואו בכל בנייה - לא לערוך אותו ידנית.
SHORT_LINK_BEGIN = "# BEGIN bike-route-short-links (נוצר אוטומטית ע\"י build_routes_catalog.py - לא לערוך ידנית)"
SHORT_LINK_END = "# END bike-route-short-links"


def get_repo_root() -> Path:
    # scripts -> GPX_files -> route_catalog -> bike -> YR1 -> שורש הריפו
    return get_script_dir().parents[4]


def write_short_link_redirects(records, redirects_path: Path) -> int:
    """מעדכן את בלוק הקישורים הקצרים בתוך _redirects. הבלוק נכנס לפני כלל ה-404
    הכללי בסוף הקובץ (Netlify עוצר בכלל התואם הראשון), ושאר הקובץ לא משתנה."""
    from urllib.parse import quote
    rules = [
        f'/r/{r["id"]}.gpx   /YR1/bike/route_catalog/GPX_files/{quote(r["file_name"])}   200'
        for r in sorted(records, key=lambda r: r["id"])
    ]
    block = [SHORT_LINK_BEGIN] + rules + [SHORT_LINK_END]

    raw = redirects_path.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.splitlines()

    if SHORT_LINK_BEGIN in lines and SHORT_LINK_END in lines:
        start, end = lines.index(SHORT_LINK_BEGIN), lines.index(SHORT_LINK_END)
        lines = lines[:start] + block + lines[end + 1:]
    else:
        # מקום ההכנסה: לפני כלל ה-404 הכללי (השורה האחרונה שמסתיימת ב-404)
        idx = next((i for i in range(len(lines) - 1, -1, -1) if lines[i].split()[-1:] == ["404"]), len(lines))
        lines = lines[:idx] + block + [""] + lines[idx:]

    new_text = newline.join(lines) + newline
    if new_text != raw:
        with open(redirects_path, "w", encoding="utf-8", newline="") as f:
            f.write(new_text)
    return len(rules)


def generate_thumbnails(records, thumbnails_dir: Path, scripts_dir: Path, force=False):
    thumbnails_dir.mkdir(parents=True, exist_ok=True)

    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(scripts_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()

    # רשימת קבצים קיימים בבת-אחת (listdir בודד) במקום Path.exists() לכל רשומה
    # בנפרד (564 קריאות) - נמדד בפועל (22.08.2026) שזה היה השלב האיטי ביותר
    # בכל הסקריפט (148 מתוך 158 שניות סה"כ באותה הרצה!) אף על פי שכל רשומה
    # דילגה בלי לגעת ב-Playwright בכלל - כי כל קובץ נמצא בתיקייה שמסונכרנת עם
    # Google Drive, ושם ל-stat/exists בודד יש חביון גבוה משמעותית מדיסק מקומי.
    existing_thumbnails = {p.name for p in thumbnails_dir.glob("*.jpg")} if thumbnails_dir.exists() else set()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 460, "height": 340})
            page.goto(f"http://127.0.0.1:{port}/thumbnail_template.html", wait_until="networkidle")

            total = len(records)
            for i, record in enumerate(records, 1):
                coords = record["_coords"]
                if not coords:
                    print(f"  [{i}/{total}] {record['file_name']} - אין נקודות, מדלג על תמונה")
                    continue

                thumb_name = path_stem_from_filename(record["file_name"]) + ".jpg"
                out_path = thumbnails_dir / thumb_name
                if thumb_name in existing_thumbnails and not force:
                    print(f"  [{i}/{total}] {record['file_name']} - תמונה כבר קיימת, מדלג")
                    record["thumbnail"] = f"thumbnails/{thumb_name}"
                    continue

                print(f"  [{i}/{total}] {record['file_name']}")
                page.evaluate("([coords, starts]) => window.renderTrack(coords, starts)",
                              [coords, record.get("_segment_starts") or []])
                try:
                    page.wait_for_function("window.__tilesLoaded === true", timeout=8000)
                except Exception:
                    pass
                page.wait_for_timeout(150)

                # JPEG באיכות 80 במקום PNG - נבדק בפועל (16.08.2026): כ-80% קטן יותר על
                # תמונת מפה טיפוסית, בלי פגיעה נראית לעין (מפת טיילים אינה קווי-אמנות/טקסט
                # חד שדורש PNG חסר-אובדן - היא יותר "צילומית" בגלל הגוונים והמרקם).
                page.locator("#map").screenshot(path=str(out_path), type="jpeg", quality=80)
                record["thumbnail"] = f"thumbnails/{thumb_name}"

            browser.close()
    finally:
        server.shutdown()


def path_stem_from_filename(filename: str) -> str:
    return filename.rsplit(".", 1)[0]


def invalidate_thumbnails_for_cleaned_routes(records, thumbnails_dir: Path) -> int:
    """מוחק את התמונה הממוזערת הקיימת (אם יש) לכל מסלול שניקוי הקפיצות (17.08.2026)
    בפועל הסיר ממנו נקודות - כי generate_thumbnails מדלג על יצירת תמונה חדשה
    כשכבר קיים קובץ באותו שם (אופטימיזציה לריצות רגילות), ותמונה שנוצרה **לפני**
    הניקוי מציגה את קו הקפיצה הבלתי-אפשרי (למשל קו ישר עד עמאן) - צריך לצייר
    מחדש, לא לדלג. **חייב לרוץ לפני** generate_thumbnails - בשלב הזה עדיין
    r["thumbnail"] הוא None לכולם (generate_thumbnails הוא זה שממלא אותו), אז
    בונים את שם הקובץ הצפוי ישירות מ-file_name, לא מהשדה thumbnail."""
    if not thumbnails_dir.exists():
        return 0
    removed = 0
    for r in records:
        if r["removed_points"] <= 0:
            continue
        thumb_path = thumbnails_dir / (path_stem_from_filename(r["file_name"]) + ".jpg")
        if thumb_path.exists():
            thumb_path.unlink()
            removed += 1
    return removed


def invalidate_thumbnails_for_segmented_routes(records, thumbnails_dir: Path) -> int:
    """כמו invalidate_thumbnails_for_cleaned_routes, למסלולים עם כמה מקטעים נפרדים
    (ראו split_segments) - תמונה שנוצרה לפני 22.10.2026 מציגה קווים ישרים בין
    המקטעים. נקראת רק עם רשומות שנותחו מחדש בהרצה הנוכחית."""
    if not thumbnails_dir.exists():
        return 0
    removed = 0
    for r in records:
        if not r.get("_segment_starts"):
            continue
        thumb_path = thumbnails_dir / (path_stem_from_filename(r["file_name"]) + ".jpg")
        if thumb_path.exists():
            thumb_path.unlink()
            removed += 1
    return removed


def cleanup_orphan_thumbnails(records, thumbnails_dir: Path) -> int:
    """מוחק קבצי תמונה ממוזערת בתיקייה שאין להם יותר רשומה תואמת בקטלוג - קורה
    בעיקר אחרי ששינו שם לקובץ GPX ידנית: התמונה הישנה (תחת השם הקודם) לא
    נמחקת בעצמה על ידי generate_thumbnails (שרק בודק/יוצר לפי השם הנוכחי),
    ונשארת "יתומה". מריץ רק כשבאמת עברו על כל הקבצים (לא תחת --skip-thumbnails,
    שם records[i]['thumbnail'] הוא None לכולם ולכן הכול היה נמחק בטעות)."""
    if not thumbnails_dir.exists():
        return 0
    expected = {r["thumbnail"].split("/", 1)[1] for r in records if r["thumbnail"]}
    removed = 0
    # גם *.png: עד 16.08.2026 התמונות נוצרו כ-PNG - כל הקבצים הישנים בפורמט הזה
    # יתומים במובהק אחרי המעבר ל-JPEG (אף רשומה בקטלוג לא מצביעה יותר על .png).
    for img in list(thumbnails_dir.glob("*.jpg")) + list(thumbnails_dir.glob("*.png")):
        if img.name not in expected:
            img.unlink()
            removed += 1
    return removed


def driving_for_cached_record(path: Path, record: dict):
    if record["source"] == "תכנון מסלול":
        return []
    points, _ = clean_track_points(extract_track_points(path))
    return detect_driving(points)


def main():
    parser = argparse.ArgumentParser(description="בונה את קובץ הקטלוג המרוכז של מסלולי ה-GPX")
    parser.add_argument("--skip-thumbnails", action="store_true", help="לדלג על יצירת תמונות ממוזערות (מהיר יותר לבדיקות)")
    parser.add_argument("--force-thumbnails", action="store_true", help="ליצור מחדש את כל התמונות הממוזערות, גם אם כבר קיימות (למשל אחרי שינוי עיצוב בתבנית)")
    args = parser.parse_args()

    gpx_dir = get_gpx_dir()
    scripts_dir = get_script_dir()
    support_data_dir = get_support_data_dir()
    catalog_data_dir = get_catalog_data_dir()
    thumbnails_dir = catalog_data_dir / "thumbnails"

    t_start = time.time()
    print("שלב 1: קליטת קבצים חדשים (שינוי שם באמצעות הכלי הקיים)")
    rename_new_files()
    print(f"  (שלב 1 לקח {time.time() - t_start:.1f} שניות)")

    t_stage = time.time()
    print("\nשלב 2: טעינת מאגר היישובים")
    settlements_db = renamer.load_settlements(support_data_dir)
    print(f"  (שלב 2 לקח {time.time() - t_stage:.1f} שניות)")

    files = analyzer.list_gpx_files_top_level(gpx_dir)

    t_stage = time.time()
    print(f"\nשלב 3: ניתוח {len(files)} קבצי GPX (עם מטמון לקבצים שלא השתנו)")

    route_ids = load_route_ids(support_data_dir)
    build_cache = load_build_cache(support_data_dir)
    overrides = load_route_overrides(support_data_dir)
    new_build_cache = {}
    records = []
    reused_count = 0
    freshly_analyzed_names = set()
    for i, path in enumerate(files, 1):
        stat = path.stat()
        cached = build_cache.get(path.name)
        override = find_override(path.name, overrides, gpx_creator(path))
        # שינוי בכלל תיקון (הוספה/הסרה/שינוי ערך) מנתח מחדש את הקובץ, גם בלי שינוי בקובץ עצמו.
        # רשומה מלפני תמיכת המקטעים (22.10.2026, אין בה "_segment_starts") - מנותחת מחדש פעם אחת.
        if (cached and cached.get("size") == stat.st_size and cached.get("mtime") == stat.st_mtime
                and cached.get("override", {}) == override and "_segment_starts" in cached["record"]):
            if "driving" not in cached["record"]:
                # רשומה מלפני זיהוי הנסיעה (25.10.2026) - מחשבים רק את השדה החדש, בלי
                # ניתוח מלא: ניתוח מלא היה מסמן את הקובץ "נותח עכשיו" ומוחק בלי צורך
                # את התמונה הממוזערת של כל מסלול עם ניקוי קפיצות/כמה מקטעים.
                cached["record"]["driving"] = driving_for_cached_record(path, cached["record"])
            # האזורים מחושבים מחדש בכל הרצה (זול - רק דגימת נקודות), כדי ששינוי בגבולות
            # ב-classify_point_region() יחול גם על מסלולים מהמטמון.
            cached["record"]["regions"] = classify_route_regions(cached["record"].get("_coords") or [])
            if cached["record"].get("_activity_rule") != ACTIVITY_RULE_VERSION:
                cached["record"]["activity"] = activity_for_cached_record(path, cached["record"], override)
                cached["record"]["_activity_rule"] = ACTIVITY_RULE_VERSION
            records.append(apply_distance_activity_rule(cached["record"]))
            new_build_cache[path.name] = cached
            reused_count += 1
            continue
        print(f"  [{i}/{len(files)}] {path.name}")
        info = analyzer.analyze_file(path)
        points = extract_track_points(path)
        sig = content_signature_from_points(points)
        if sig is not None and sig not in route_ids:
            route_ids = assign_route_ids([sig], route_ids)
        route_id = route_ids.get(sig, 0)  # 0 = קובץ בלי נקודות בכלל, לא אמור לקרות בפועל
        record = apply_distance_activity_rule(build_catalog_record(path, info, points, settlements_db, route_id, override))
        records.append(record)
        new_build_cache[path.name] = {"size": stat.st_size, "mtime": stat.st_mtime, "record": record,
                                      "override": override}
        freshly_analyzed_names.add(path.name)
    save_route_ids(route_ids, support_data_dir)
    save_build_cache(new_build_cache, support_data_dir)
    print(f"  {reused_count}/{len(files)} קבצים ללא שינוי - נלקחו מהמטמון, לא נותחו מחדש")
    print(f"  (שלב 3 לקח {time.time() - t_stage:.1f} שניות)")
    t_stage = time.time()

    cleaned_count = sum(1 for r in records if r["removed_points"] > 0)
    if cleaned_count:
        print(f"\nניקוי קפיצות GPS: {cleaned_count} קבצים הכילו נקודות שהוסרו")
        # רק בין הקבצים שנותחו מחדש ממש עכשיו (לא נלקחו מהמטמון) - אחרת הפונקציה
        # הזו מוחקת ומייצרת מחדש את אותה תמונה בכל הרצה, לנצח, לכל קובץ עם ניקוי
        # קבוע (תכונה קבועה של הקובץ הגולמי, לא "תוקן עכשיו") - נמדד בפועל
        # (22.08.2026) שזה גרם ל-54 מסלולים "לתקוע" כ-8.5 שניות בכל הרצה, כי
        # ה-thumbnail תמיד נמחק מחדש לפני שהספיק בכלל להיבדק אם כבר קיים.
        freshly_cleaned = [r for r in records if r["removed_points"] > 0 and r["file_name"] in freshly_analyzed_names]
        if freshly_cleaned:
            stale = invalidate_thumbnails_for_cleaned_routes(freshly_cleaned, thumbnails_dir)
            if stale:
                print(f"  נמחקו {stale} תמונות ממוזערות ישנות (נוצרו לפני הניקוי, מציגות את הקפיצה)")

    freshly_segmented = [r for r in records if r.get("_segment_starts") and r["file_name"] in freshly_analyzed_names]
    if freshly_segmented:
        stale = invalidate_thumbnails_for_segmented_routes(freshly_segmented, thumbnails_dir)
        if stale:
            print(f"\nנמחקו {stale} תמונות ממוזערות של מסלולים עם כמה מקטעים (ייווצרו מחדש בלי קווים בין המקטעים)")

    if args.skip_thumbnails:
        print("\nשלב 4: דולג (--skip-thumbnails)")
    else:
        print(f"\nשלב 4: יצירת תמונות ממוזערות ({len(records)} מסלולים)" + (" - כפוי מחדש לכולם" if args.force_thumbnails else ""))
        generate_thumbnails(records, thumbnails_dir, scripts_dir, force=args.force_thumbnails)
        removed_orphans = cleanup_orphan_thumbnails(records, thumbnails_dir)
        if removed_orphans:
            print(f"  נמחקו {removed_orphans} תמונות ממוזערות יתומות (שם קובץ שכבר לא קיים בקטלוג)")
        print(f"  (שלב 4 לקח {time.time() - t_stage:.1f} שניות)")

    print(f"\nזמן כולל: {time.time() - t_start:.1f} שניות")

    no_elevation = sum(1 for r in records if r["elevation_gain_m"] is None)
    no_settlements = sum(1 for r in records if not r["settlements"])
    no_thumbnail = sum(1 for r in records if r["thumbnail"] is None)
    invalid_count = sum(1 for r in records if r["invalid"])
    driving_records = sorted((r for r in records if r.get("driving")), key=lambda r: r["id"])

    tracks_path = catalog_data_dir / "routes-tracks.json"
    catalog_data_dir.mkdir(parents=True, exist_ok=True)
    track_count = write_tracks_file(records, tracks_path)
    short_link_count = write_short_link_redirects(records, get_repo_root() / "_redirects")

    for r in records:
        r.pop("_coords", None)
        r.pop("_segment_starts", None)
        r.pop("_activity_rule", None)

    catalog = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "route_count": len(records),
        "routes": records,
    }

    catalog_data_dir.mkdir(parents=True, exist_ok=True)
    out_path = catalog_data_dir / "routes-catalog.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=2)

    from collections import Counter
    region_counts = Counter()
    for r in records:
        for reg in r["regions"]:
            region_counts[reg] += 1
    no_region = sum(1 for r in records if not r["regions"])

    print(f"\nהושלם. קובץ הקטלוג נשמר ב: {out_path}")
    print(f"  סה\"כ מסלולים: {len(records)}")
    print(f"  מסלולים מפושטים לחיפוש לפי קורדינטות: {track_count} ({tracks_path.stat().st_size / 1024:.0f}KB)")
    print(f"  קישורים קצרים לשיתוף (/r/<id>.gpx ב-_redirects): {short_link_count}")
    print(f"  בלי נתוני גובה: {no_elevation}")
    print(f"  בלי ישוב קרוב שנמצא: {no_settlements}")
    print(f"  בלי תמונה ממוזערת: {no_thumbnail}")
    print(f"  מסומנים 'לא תקין' (קפיצת GPS משמעותית): {invalid_count}")
    print(f"  בלי אזור מזוהה (בלי נקודות בכלל): {no_region}")
    print(f"  מסומנים 'כולל נסיעה ברכב' (טעות הקלטה - לחלק/לחתוך את הקובץ): {len(driving_records)}")
    for r in driving_records:
        parts = ", ".join(f"{d['start'][11:16]}-{d['end'][11:16]} UTC ({d['km']} ק\"מ)" for d in r["driving"])
        print(f"    #{r['id']} {r['file_name']}: {parts}")
    print("  פילוח לפי אזור (מסלול שחוצה כמה אזורים נספר בכל אחד מהם):")
    for reg in REGION_ORDER:
        print(f"    {reg}: {region_counts[reg]}")


if __name__ == "__main__":
    main()
