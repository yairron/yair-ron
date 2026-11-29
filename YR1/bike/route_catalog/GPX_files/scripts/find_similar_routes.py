#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
find_similar_routes.py
=======================
מזהה מסלולים זהים בקטלוג לפי גאומטריית הרכיבה בפועל (לא לפי שם קובץ) - סקריפט
ניתוח עצמאי להרצה ידנית, לא חלק מ-pipeline הבנייה (build_routes_catalog.py) ולא
נוגע בקובץ הקטלוג. קריאת/ניקוי GPX דרך extract_track_points/clean_track_points
של build_routes_catalog.py - לא לוגיקה חדשה.

הגדרת "זהה" - עודכנה 28.11.2026 (מחקר על כל קבצי הקטלוג, סוכם עם יאיר):

  שתי רמות בלבד: "זהה" או "לא זהה" (אין "חשוד", אין "הכלה").

  שיטה: כל מסלול נדגם מחדש לנקודה כל 20 מ'. לכל נקודה של A - המרחק לנקודה
  הקרובה ביותר ב-B (בכל מקום לאורכו, לא לפי סדר/זמן), ולהפך. "סטייה" = רצף
  רציף של נקודות שרחוקות יותר מ-50 מ' מהמסלול השני.

  למה 50 מ': בין רכיבות חוזרות אמיתיות על אותו נתיב, רעש ה-GPS הוא חציון 5 מ',
  99% מהנקודות עד 12 מ'. קפיצות GPS בודדות מגיעות עד ~80 מ' אבל תמיד קצרות
  (פחות מ-100 מ' ברצף) - לכן ההכרעה היא לפי אורך הרצף, לא לפי נקודה בודדת.

  זוג "זהה" אם בשני הכיוונים (A מול B וגם B מול A):
    1. כל סטייה באמצע המסלול קצרה מ-300 מ' (MAX_MID_DEVIATION_M).
    2. סטייה בהתחלה או בסיום (רצף שנוגע בקצה המסלול) - עד 300 מ'
       (MAX_END_DEVIATION_M). למשל יציאה מהבית מול יציאה מהחניה.
    3. אורך החלק החופף דומה בשני המסלולים (MATCHED_LEN_DIFF_*): מונע מצב של
       אותו שביל בכיוון אחד מול הלוך-חזור עליו (למשל #184 מול #442 - כיסוי
       גאומטרי ~100%, אבל 6.8 מול 13.3 ק"מ).
  כיוון הרכיבה לא משנה (מסלול הפוך על אותו נתיב = זהה).

  ההגדרה הקודמת (18.08.2026: 90% מדגימות כל 200 מ' עד 100 מ', קצוות ואורך
  קרובים) סימנה כ"זהים" גם זוגות עם עיקוף רציף של 400-600 מ' ואף ~2 ק"מ
  (10% "פספוס" במסלול של 12 ק"מ = 1.2 ק"מ נתיב שונה) - הוחלפה.

  לא נבדקים: מסלולים invalid=true, וקובצי "רשת_מסלולים_" (רשת, לא רכיבה).
  סינון מקדים זול: זוגות שחולקים לפחות 40% מתאי 250 מ' של המסלול הקטן ויחס
  אורכים לפחות 0.4.

הרצה: python find_similar_routes.py
פלט: מודפס למסך (זוגות + קבוצות) + CSV תחת support_data/similar_routes_report.csv
"""

import csv
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gpx_analyzer as analyzer          # noqa: E402
import build_routes_catalog as builder   # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

CATALOG_PATH = Path(r"G:\My Drive\התנדבות\אתרים\yair-main\YR1\bike\route_catalog\data\routes-catalog.json")
REPORT_PATH = Path(__file__).resolve().parent / "support_data" / "similar_routes_report.csv"

STEP_M = 20.0                 # מרווח דגימה
OFF_ROUTE_M = 50.0            # נקודה רחוקה מזה מהמסלול השני = חלק מסטייה
MAX_MID_DEVIATION_M = 300.0   # סטייה באמצע: זהה רק אם קצרה מזה
MAX_END_DEVIATION_M = 300.0   # סטייה בהתחלה/בסיום: זהה אם עד זה
MATCHED_LEN_DIFF_ABS_M = 300.0
MATCHED_LEN_DIFF_REL = 0.05   # הפרש מותר באורך החלק החופף: max(300 מ', 5%)

# סינון מקדים
COARSE_CELL_M = 250.0
MIN_SHARED_CELLS = 0.4
MIN_LEN_RATIO = 0.4
NETWORK_PREFIX = "רשת_מסלולים_"

# רשת חיפוש שכנים במעלות. תא ~100 מ' לפחות (עד קו רוחב ~60), כך שחיפוש 3x3
# תאים מחזיר מרחק מדויק לכל נקודה עד 100 מ' - מספיק לסף 50 מ'.
FINE_LAT = 0.0009
FINE_LON = 0.0012
COARSE_LAT = FINE_LAT * COARSE_CELL_M / 100.0
COARSE_LON = FINE_LON * COARSE_CELL_M / 100.0
CAP_M = 200.0

M_PER_DEG_LAT = 110574.0
M_PER_DEG_LON = 111320.0


def dist_m(lat1, lon1, lat2, lon2):
    """מרחק מקורב (equirectangular) - מדויק בהחלט למרחקים של עשרות-מאות מטרים."""
    k = math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot((lon2 - lon1) * M_PER_DEG_LON * k, (lat2 - lat1) * M_PER_DEG_LAT)


def resample(coords, step):
    """נקודה כל step מטרים לאורך המסלול (לפי מרחק מצטבר, לא לפי זמן)."""
    out = [coords[0]]
    carry = 0.0
    for i in range(1, len(coords)):
        (a0, o0), (a1, o1) = coords[i - 1], coords[i]
        seg = dist_m(a0, o0, a1, o1)
        if seg == 0:
            continue
        d = step - carry
        while d <= seg:
            t = d / seg
            out.append((a0 + (a1 - a0) * t, o0 + (o1 - o0) * t))
            d += step
        carry = seg - (d - step)
    if out[-1] != coords[-1]:
        out.append(coords[-1])
    return out


def load_catalog():
    with open(CATALOG_PATH, encoding="utf-8") as f:
        data = json.load(f)
    return data["routes"] if isinstance(data, dict) else data


def precompute(routes_meta, gpx_dir):
    data = {}
    skipped = 0
    for r in routes_meta:
        if r.get("invalid") or r["file_name"].startswith(NETWORK_PREFIX):
            continue
        path = gpx_dir / r["file_name"]
        if not path.exists():
            skipped += 1
            continue
        cleaned, _ = builder.clean_track_points(builder.extract_track_points(path))
        coords = [(p["lat"], p["lon"]) for p in cleaned]
        if len(coords) < 5:
            skipped += 1
            continue
        s = resample(coords, STEP_M)
        if len(s) < 5:
            skipped += 1
            continue
        fine = defaultdict(list)
        for i, (la, lo) in enumerate(s):
            fine[(int(la // FINE_LAT), int(lo // FINE_LON))].append(i)
        coarse = {(int(la // COARSE_LAT), int(lo // COARSE_LON)) for la, lo in s}
        data[r["file_name"]] = {"meta": r, "s": s, "fine": fine, "coarse": coarse,
                                "len_m": (len(s) - 1) * STEP_M}
    print(f"מוכנים {len(data)} מסלולים לניתוח ({skipped} דולגו - קובץ חסר/קצר מדי)")
    return data


def nearest_m(pt, B):
    la, lo = pt
    ci, cj = int(la // FINE_LAT), int(lo // FINE_LON)
    best = CAP_M
    s = B["s"]
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            for j in B["fine"].get((ci + di, cj + dj), ()):
                d = dist_m(la, lo, s[j][0], s[j][1])
                if d < best:
                    best = d
    return best


def deviations(A, B):
    """כל רצפי הנקודות של A שרחוקות מ-B יותר מ-OFF_ROUTE_M: [(אורך מ', מקס' מ', 'start'|'middle'|'end')]."""
    ds = [nearest_m(p, B) for p in A["s"]]
    out, i, n = [], 0, len(ds)
    while i < n:
        if ds[i] > OFF_ROUTE_M:
            j = i
            while j < n and ds[j] > OFF_ROUTE_M:
                j += 1
            pos = "start" if i == 0 else ("end" if j == n else "middle")
            out.append(((j - i) * STEP_M, max(ds[i:j]), pos))
            i = j
        else:
            i += 1
    return out


def compare(A, B):
    """מחזיר (זהה?, סיבה, פרטים)."""
    dev_a, dev_b = deviations(A, B), deviations(B, A)
    worst_mid = max([d[0] for d in dev_a + dev_b if d[2] == "middle"], default=0.0)
    worst_end = max([d[0] for d in dev_a + dev_b if d[2] != "middle"], default=0.0)
    matched_a = A["len_m"] - sum(d[0] for d in dev_a)
    matched_b = B["len_m"] - sum(d[0] for d in dev_b)
    matched_diff = abs(matched_a - matched_b)
    matched_thr = max(MATCHED_LEN_DIFF_ABS_M, MATCHED_LEN_DIFF_REL * max(matched_a, matched_b))
    info = {"worst_mid_m": worst_mid, "worst_end_m": worst_end, "n_dev": len(dev_a) + len(dev_b),
            "matched_diff_m": round(matched_diff)}
    if worst_mid >= MAX_MID_DEVIATION_M:
        return False, f"סטייה באמצע {worst_mid:.0f} מ'", info
    if worst_end > MAX_END_DEVIATION_M:
        return False, f"סטייה בקצה {worst_end:.0f} מ'", info
    if matched_diff > matched_thr:
        return False, f"אורך חופף שונה ב-{matched_diff:.0f} מ' (מעבר חוזר על אותו קטע)", info
    return True, "", info


def candidate_pairs(data):
    inv = defaultdict(list)
    for k, d in data.items():
        for c in d["coarse"]:
            inv[c].append(k)
    shared = defaultdict(int)
    for ids in inv.values():
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = ids[i], ids[j]
                shared[(a, b) if a < b else (b, a)] += 1
    out = []
    for (a, b), n in shared.items():
        A, B = data[a], data[b]
        if n / min(len(A["coarse"]), len(B["coarse"])) < MIN_SHARED_CELLS:
            continue
        if min(A["len_m"], B["len_m"]) / max(A["len_m"], B["len_m"]) < MIN_LEN_RATIO:
            continue
        out.append((a, b))
    return out


def groups_of(pairs):
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        parent[find(a)] = find(b)
    g = defaultdict(list)
    for x in parent:
        g[find(x)].append(x)
    return sorted(g.values(), key=len, reverse=True)


def main():
    t0 = time.time()
    data = precompute(load_catalog(), analyzer.get_gpx_dir())
    pairs = candidate_pairs(data)
    print(f"בודק {len(pairs)} זוגות מועמדים...")

    same = []
    for k, (a, b) in enumerate(pairs, 1):
        ok, _, info = compare(data[a], data[b])
        if ok:
            same.append((a, b, info))
        if k % 2000 == 0:
            print(f"  ...{k}/{len(pairs)}")

    rid = lambda key: data[key]["meta"].get("id", "")
    km = lambda key: round(data[key]["len_m"] / 1000, 2)
    src = lambda key: data[key]["meta"].get("source", "")
    same.sort(key=lambda t: (int(rid(t[0]) or 0), int(rid(t[1]) or 0)))
    groups = groups_of([(a, b) for a, b, _ in same])

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(REPORT_PATH, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["קבוצה", "מזהה א'", "קובץ א'", "מקור א'", "ק\"מ א'",
                    "מזהה ב'", "קובץ ב'", "מקור ב'", "ק\"מ ב'",
                    "סטייה מקס' באמצע (מ')", "סטייה מקס' בקצה (מ')", "מספר סטיות"])
        gid = {key: n for n, g in enumerate(groups, 1) for key in g}
        for a, b, info in same:
            w.writerow([gid[a], rid(a), a, src(a), km(a), rid(b), b, src(b), km(b),
                        round(info["worst_mid_m"]), round(info["worst_end_m"]), info["n_dev"]])

    print(f"\nהושלם ב-{time.time() - t0:.0f} שניות.")
    print(f"זוגות זהים: {len(same)}, ב-{len(groups)} קבוצות")
    for n, g in enumerate(groups, 1):
        ids = sorted(g, key=lambda key: int(rid(key) or 0))
        print(f"\nקבוצה {n} ({len(g)} מסלולים):")
        for key in ids:
            print(f"  #{rid(key)}  {key}  [{src(key)}, {km(key)} ק\"מ]")
    print(f"\nדוח מלא: {REPORT_PATH}")


if __name__ == "__main__":
    main()
