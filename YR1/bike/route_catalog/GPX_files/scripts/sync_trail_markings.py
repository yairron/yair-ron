#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sync_trail_markings.py
======================
סימוני שבילים (נוסף 26.12.2026): קטעים קשים מאוד ומכשולים נקודתיים.

סימון שייך לשביל, לא למסלול: הוא נשמר כנקודות על המפה בלשונית "סימוני שבילים"
של גיליון ההערות (אותו גיליון כמו sync_route_notes.py), והסקריפט הזה מחשב לאילו
מסלולים בקטלוג הוא שייך ובאיזה מרחק מתחילת כל מסלול. התוצאה נכתבת ל-
route_catalog/data/trail-markings.json, והקטלוג מציג אותה במפה ובכרטיס המסלול.
הקובץ נבנה מחדש במלואו בכל הרצה - סימון שנמחק מהגיליון נמחק גם מהאתר, ומסלול
חדש מקבל את הסימונים הקיימים בבנייה הבאה.

עמודות הלשונית (מזוהות לפי שם הכותרת, לא לפי מיקום):
  תאריך     - תאריך הסימון (חובה; YYYY-MM-DD, DD/MM/YYYY או D.M.YYYY)
  סוג       - "קטע" (קטע קשה מאוד) או "מכשול" (נקודה בודדת)
  הערה      - טקסט חופשי (סוג המכשול: מדרגת סלע, מים עמוקים, שער סגור...)
  נ.צ       - מכשול: "lat,lon". קטע: "התחלה ; אמצע ; סיום", כל אחת "lat,lon"
  אורך      - קטע בלבד: אורך הקטע במטרים לאורך השביל
כלי הסימון במפת הקטלוג (מצב מקומי בלבד) מעתיק שורה מוכנה בפורמט הזה.

התאמה למסלול (הסימון חל בשני הכיוונים):
  מכשול - כל מעבר של המסלול עד POINT_TOL_M מהנקודה. מעבר כפול = שני מופעים.
  קטע   - צמד מעברים, אחד ליד ההתחלה ואחד ליד הסיום (בכל סדר), באותו מקטע של
          הקובץ, שהמרחק ביניהם לאורך המסלול דומה לאורך השמור (LENGTH_TOL),
          ושהנקודה שבאמצע הדרך ביניהם קרובה לנקודת האמצע השמורה (MID_TOL_M).
          כך נפסל גם צמד שמקיף לולאה שלמה, וגם מסלול שהגיע מההתחלה לסיום בדרך אחרת.
המרחקים נמדדים על נקודות קובץ ה-GPX כמו שהן (בלי הניקוי של הקטלוג), ומקטעים
סמוכים מאוחדים כמו ב-joinCloseSegments - בדיוק כמו סימוני הקילומטרים במפה, כדי
שהדפדפן ימצא את אותו מקום. קובצי "רשת_מסלולים_" לא מקבלים סימונים.

לכל קטע נשמר גם הקו שלו ("line", מהמסלול הראשון שהתאים, מפושט ל-3 מ'), כדי שהמפה
תצייר אותו גם בלי שנטען מסלול (שכבת "סימוני שבילים" ב-trail_markings.js). קטע בלי
אף מסלול מתאים מקבל קו ישר דרך ההתחלה, האמצע והסוף.

כישלון בשליפת הגיליון לא נוגע בקובץ הקיים - יוצא בקוד 2 (ה-pre-commit מזהיר
בלי לחסום את ה-commit), כמו sync_route_notes.py.

הרצה (מתוך תיקיית scripts, אחרי build_routes_catalog.py):
    python sync_trail_markings.py                 # שליפה וכתיבה
    python sync_trail_markings.py --check         # הצגת השינויים בלבד
    python sync_trail_markings.py --csv FILE      # מקובץ CSV מקומי במקום הגיליון (בדיקות)
    python sync_trail_markings.py --out FILE      # כתיבה לקובץ אחר (בדיקות)
"""

import argparse
import csv
import io
import json
import math
import re
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_routes_catalog as builder  # noqa: E402
from sync_route_notes import SHEET_ID  # noqa: E402 - אותו גיליון בדיוק

TAB_NAME = "סימוני שבילים"
TAB_CSV_URL = (f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?tqx=out:csv&headers=1&sheet="
               + urllib.parse.quote(TAB_NAME))

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
CATALOG_PATH = DATA_DIR / "routes-catalog.json"
TRACKS_PATH = DATA_DIR / "routes-tracks.json"
OUT_PATH = DATA_DIR / "trail-markings.json"
GPX_DIR = Path(__file__).resolve().parent.parent

COLUMN_KEYWORDS = {"date": "תאריך", "type": "סוג", "note": "הערה", "coords": "נ.צ", "length": "אורך"}
TYPE_WORDS = {"קטע": "section", "מכשול": "point"}

POINT_TOL_M = 25       # מרחק מקסימלי של מעבר המסלול מנקודה (מכשול / התחלה / סיום של קטע)
CLUSTER_GAP_M = 100    # מעברים שרחוקים פחות מזה זה מזה לאורך המסלול = אותו מעבר
LENGTH_TOL = 0.15      # סטייה מותרת באורך הקטע (יחסית)
LENGTH_TOL_MIN_M = 30  # ...ולא פחות מזה במטרים (לקטעים קצרים)
MID_TOL_M = 40         # מרחק מקסימלי בין אמצע הדרך במסלול לנקודת האמצע השמורה
PREFILTER_M = 200      # סינון ראשוני לפי קו המסלול המפושט (routes-tracks.json)
LINE_SIMPLIFY_M = 3    # פישוט הקו שנשמר לכל קטע (תצוגה בלי מסלול טעון)


# ---------- קריאת הגיליון ----------

def fetch_rows(csv_path=None):
    if csv_path:
        raw = Path(csv_path).read_text(encoding="utf-8-sig")
    else:
        req = urllib.request.Request(TAB_CSV_URL, headers={"User-Agent": "sync_trail_markings"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8-sig")
        if raw.lstrip().startswith("<"):
            raise RuntimeError("התקבל HTML במקום CSV - האם הגיליון עדיין משותף לצפייה עם הקישור?")
    return list(csv.reader(io.StringIO(raw)))


def find_columns(header):
    cols = {}
    for name, keyword in COLUMN_KEYWORDS.items():
        matches = [i for i, h in enumerate(header) if keyword in h]
        if not matches:
            # gviz מחזיר את הלשונית הראשונה כשאין לשונית בשם הזה - לכן הכותרות לא יתאימו
            raise RuntimeError(f'לא נמצאה עמודה "{keyword}". האם קיימת בגיליון לשונית בשם '
                               f'"{TAB_NAME}" עם הכותרות {list(COLUMN_KEYWORDS.values())}? כותרות שהתקבלו: {header}')
        cols[name] = matches[0]
    return cols


DATE_PATTERNS = [
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})"), ("y", "m", "d")),
    (re.compile(r"^(\d{1,2})[/.](\d{1,2})[/.](\d{4})"), ("d", "m", "y")),
]


def parse_date(text):
    text = text.strip()
    for rx, order in DATE_PATTERNS:
        m = rx.match(text)
        if m:
            parts = dict(zip(order, (int(g) for g in m.groups())))
            try:
                return date(parts["y"], parts["m"], parts["d"]).isoformat()
            except ValueError:
                return None
    return None


COORD_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


def parse_coords(text):
    out = []
    for part in text.split(";"):
        m = COORD_RE.match(part)
        if not m:
            return None
        lat, lon = float(m.group(1)), float(m.group(2))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        out.append([round(lat, 6), round(lon, 6)])
    return out


def parse_markings(rows):
    header, data = rows[0], rows[1:]
    cols = find_columns(header)
    markings, warnings = [], []
    for line_no, row in enumerate(data, start=2):
        row = row + [""] * (len(header) - len(row))
        val = {k: row[i].strip() for k, i in cols.items()}
        if not any(val.values()):
            continue
        kind = TYPE_WORDS.get(val["type"])
        if not kind:
            warnings.append(f'שורה {line_no}: סוג "{val["type"]}" לא מוכר (צריך "קטע" או "מכשול") - דולגה')
            continue
        d = parse_date(val["date"])
        if not d:
            warnings.append(f'שורה {line_no}: תאריך "{val["date"]}" לא תקין - דולגה')
            continue
        coords = parse_coords(val["coords"])
        expected = 3 if kind == "section" else 1
        if not coords or len(coords) != expected:
            warnings.append(f'שורה {line_no}: נ.צ "{val["coords"]}" לא תקין - '
                            f'{"קטע צריך 3 נקודות (התחלה ; אמצע ; סיום)" if kind == "section" else "מכשול צריך נקודה אחת"} - דולגה')
            continue
        m = {"type": kind, "note": val["note"], "date": d, "coords": coords}
        if kind == "section":
            try:
                length = float(val["length"].replace(",", ""))
            except ValueError:
                length = 0
            if length < 10:
                warnings.append(f'שורה {line_no}: אורך "{val["length"]}" לא תקין לקטע - דולגה')
                continue
            m["length_m"] = round(length)
        m["_line"] = line_no
        markings.append(m)
    return markings, warnings


# ---------- גיאומטריה ----------

def to_xy(lat, lon, lat0):
    """הטלה מקומית שטוחה במטרים - מספיק מדויק לבדיקת קרבה של עשרות מטרים."""
    return (lon * 111320.0 * math.cos(math.radians(lat0)), lat * 110540.0)


def route_line(path):
    """נקודות הקובץ כמו שהן, עם מיקום מצטבר (מ') ומספר מקטע - כמו parseGpxSegments
    + joinCloseSegments בדפדפן: מקטעים סמוכים מאוחדים, ובין מקטעים נפרדים לא
    נוסף מרחק."""
    pts = builder.extract_track_points(path)
    if len(pts) < 2:
        return []
    starts = set(builder.split_segments(pts))
    out, pos, seg = [], 0.0, 0
    for i, p in enumerate(pts):
        if i in starts:
            seg += 1
        elif i > 0:
            q = pts[i - 1]
            pos += builder.renamer.haversine_km(q["lat"], q["lon"], p["lat"], p["lon"]) * 1000
        out.append((p["lat"], p["lon"], pos, seg))
    return out


def passes_near(line, lat, lon, tol_m):
    """כל המעברים של הקו עד tol_m מהנקודה: [(מיקום לאורך המסלול, מרחק, מקטע)] -
    מעבר אחד לכל קבוצת התאמות רציפה (CLUSTER_GAP_M), עם המרחק הקטן בה."""
    px, py = to_xy(lat, lon, lat)
    hits = []
    for i in range(len(line) - 1):
        a, b = line[i], line[i + 1]
        if a[3] != b[3]:
            continue
        ax, ay = to_xy(a[0], a[1], lat)
        bx, by = to_xy(b[0], b[1], lat)
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
        d = math.hypot(ax + t * dx - px, ay + t * dy - py)
        if d <= tol_m:
            hits.append((a[2] + t * (b[2] - a[2]), d, a[3]))
    clusters = []
    for h in hits:
        if clusters and h[2] == clusters[-1][-1][2] and h[0] - clusters[-1][-1][0] <= CLUSTER_GAP_M:
            clusters[-1].append(h)
        else:
            clusters.append([h])
    return [min(c, key=lambda h: h[1]) for c in clusters]


def point_at(line, pos):
    for i in range(len(line) - 1):
        a, b = line[i], line[i + 1]
        if a[2] <= pos <= b[2] and a[3] == b[3]:
            t = 0.0 if b[2] == a[2] else (pos - a[2]) / (b[2] - a[2])
            return a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
    return None


def section_line(line, lo, hi):
    """הקו של הקטע בתוך מסלול מסוים, מ-lo עד hi (מ'), מפושט - [[lat,lon],...].
    נשמר בסימון כדי שהמפה תוכל לצייר אותו גם בלי שנטען מסלול."""
    pts = [point_at(line, lo)]
    pts += [(p[0], p[1]) for p in line if lo < p[2] < hi]
    pts.append(point_at(line, hi))
    pts = [p for p in pts if p is not None]
    return [[round(a, 5), round(b, 5)] for a, b in builder.simplify_track(pts, LINE_SIMPLIFY_M)]


def dist_m(a, b):
    return builder.renamer.haversine_km(a[0], a[1], b[0], b[1]) * 1000


def match_point(line, m):
    lat, lon = m["coords"][0]
    return [{"at_m": round(p[0])} for p in passes_near(line, lat, lon, POINT_TOL_M)]


def match_section(line, m):
    start, mid, end = m["coords"]
    length = m["length_m"]
    tol = max(LENGTH_TOL * length, LENGTH_TOL_MIN_M)
    cands = []
    for a in passes_near(line, start[0], start[1], POINT_TOL_M):
        for b in passes_near(line, end[0], end[1], POINT_TOL_M):
            if a[2] != b[2]:
                continue
            lo, hi = sorted((a[0], b[0]))
            err = abs((hi - lo) - length)
            if err > tol:
                continue
            mp = point_at(line, (lo + hi) / 2)
            if mp is None or dist_m(mp, mid) > MID_TOL_M:
                continue
            cands.append((err, lo, hi))
    # מעברים שונים באותו קטע (למשל הלוך וחזור) נשמרים; צמדים חופפים - הטוב ביותר
    chosen = []
    for err, lo, hi in sorted(cands):
        if all(hi <= c[0] or lo >= c[1] for c in chosen):
            chosen.append((lo, hi))
    return [{"from_m": round(lo), "to_m": round(hi)} for lo, hi in sorted(chosen)]


# ---------- בנייה ----------

def track_bbox(flat):
    segs = flat if flat and isinstance(flat[0], list) else [flat]
    lats = [s[i] for s in segs for i in range(0, len(s) - 1, 2)]
    lons = [s[i + 1] for s in segs for i in range(0, len(s) - 1, 2)]
    return (min(lats), min(lons), max(lats), max(lons)) if lats else None


def near_bbox(bbox, lat, lon, margin_m):
    dlat = margin_m / 110540.0
    dlon = margin_m / (111320.0 * math.cos(math.radians(lat)))
    return bbox[0] - dlat <= lat <= bbox[2] + dlat and bbox[1] - dlon <= lon <= bbox[3] + dlon


def build(markings, catalog, tracks):
    routes_by_id = {r["id"]: r for r in catalog["routes"]}
    bboxes = {int(k): track_bbox(v) for k, v in tracks.items()}
    lines = {}
    result, report = {}, []
    for idx, m in enumerate(markings):
        refs = m["coords"]
        cand_ids = [rid for rid, bb in bboxes.items()
                    if bb and rid in routes_by_id
                    and not routes_by_id[rid]["file_name"].startswith("רשת_מסלולים_")
                    and all(near_bbox(bb, c[0], c[1], PREFILTER_M) for c in (refs[0], refs[-1]))]
        matched = []
        for rid in sorted(cand_ids):
            if rid not in lines:
                lines[rid] = route_line(GPX_DIR / routes_by_id[rid]["file_name"])
            line = lines[rid]
            if not line:
                continue
            hits = match_section(line, m) if m["type"] == "section" else match_point(line, m)
            for h in hits:
                result.setdefault(str(rid), []).append({"m": idx, **h})
            if hits and m["type"] == "section" and "line" not in m:
                m["line"] = section_line(line, hits[0]["from_m"], hits[0]["to_m"])
            if hits:
                matched.append(rid)
        if m["type"] == "section" and "line" not in m:
            m["line"] = [list(c) for c in m["coords"]]  # אין מסלול: קו ישר דרך התחלה, אמצע וסוף
        report.append((m, matched))
    for k in result:
        result[k].sort(key=lambda h: h.get("from_m", h.get("at_m", 0)))
    out_markings = [{k: v for k, v in m.items() if not k.startswith("_")} for m in markings]
    return {"markings": out_markings,
            "routes": {k: result[k] for k in sorted(result, key=int)}}, report


def main():
    ap = argparse.ArgumentParser(description="סימוני שבילים מהגיליון -> trail-markings.json")
    ap.add_argument("--check", action="store_true", help="הצגת השינויים בלבד, בלי לכתוב")
    ap.add_argument("--csv", help="קובץ CSV מקומי במקום הלשונית בגיליון (לבדיקות)")
    ap.add_argument("--out", help="נתיב פלט אחר (לבדיקות)")
    args = ap.parse_args()
    out_path = Path(args.out) if args.out else OUT_PATH

    try:
        rows = fetch_rows(args.csv)
        if not rows:
            raise RuntimeError("הלשונית ריקה לגמרי (גם בלי כותרת)")
        markings, warnings = parse_markings(rows)
    except Exception as e:  # noqa: BLE001
        print(f"sync_trail_markings: קריאת הסימונים נכשלה ({e}) - {out_path.name} לא שונה.")
        return 2

    with open(CATALOG_PATH, encoding="utf-8") as f:
        catalog = json.load(f)
    with open(TRACKS_PATH, encoding="utf-8") as f:
        tracks = json.load(f)
    data, report = build(markings, catalog, tracks)

    for w in warnings:
        print("  ⚠ " + w)
    for m, matched in report:
        label = "קטע" if m["type"] == "section" else "מכשול"
        if matched:
            print(f'  שורה {m["_line"]}: {label} "{m["note"]}" - {len(matched)} מסלולים: '
                  + ", ".join(f"#{r}" for r in matched))
        else:
            print(f'  ⚠ שורה {m["_line"]}: {label} "{m["note"]}" - לא נמצא אף מסלול שעובר בו')

    old = None
    if out_path.exists():
        try:
            with open(out_path, encoding="utf-8") as f:
                old = json.load(f)
        except ValueError:
            old = None
    n_routes = len(data["routes"])
    print(f"sync_trail_markings: {len(data['markings'])} סימונים | {n_routes} מסלולים עם סימון")
    if old == data:
        print(f"sync_trail_markings: אין שינוי - {out_path.name} לא נכתב מחדש.")
        return 0
    if args.check:
        print("sync_trail_markings: --check - יש שינוי, לא נכתב דבר.")
        return 0
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(f"sync_trail_markings: נכתב {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
