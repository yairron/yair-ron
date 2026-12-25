"""הוספת נתוני גובה לקובצי GPX שאין בהם גובה (נוסף 06.12.2026).

מקור הגובה: מודל השטח SRTM ברזולוציה 30 מ', דרך ה-API הציבורי של Open Topo Data
(https://www.opentopodata.org) - נשלחות רק קואורדינטות, בקבוצות של 100 נקודות,
בקצב של בקשה אחת לשנייה (מגבלת השירות: 1000 בקשות ליום).

הסקריפט משנה רק את תגי <ele>: מוסיף <ele> לכל נקודה (trkpt, ואם אין - rtept,
ואם אין - wpt, בדיוק לפי הסדר של build_routes_catalog.extract_track_points),
או מחליף <ele> קיים כשכל ערכי הגובה בקובץ הם 0 (ייצוא gpx.studio בלי בקשת גובה).
קואורדינטות, סדר נקודות, זמנים ושם הקובץ לא משתנים. קובץ שיש בו כבר גובה אמיתי
(לפחות ערך אחד שונה מ-0) - מדולג, אלא אם ניתן --force (נוסף 25.12.2026): אז כל
ערכי הגובה בקובץ מוחלפים בערכי SRTM ונקודות חסרות גובה מקבלות גובה - לקובץ שהגובה
בו חלקי או לא אמין (למשל ייצוא מעורך המסלולים שבו חלק מהקטעים בלי <ele>).

שימוש:
  python add_elevation.py                 # כל הקבצים בתיקייה שצריכים גובה
  python add_elevation.py "file1.gpx" ... # רק קבצים מסוימים
  python add_elevation.py --dry-run       # רק מדווח מה יקרה, בלי לכתוב
  python add_elevation.py --force "x.gpx" # החלפת כל הגבהים בקובץ + השלמת החסרים

אחרי ההרצה - commit רגיל: ה-pre-commit hook בונה מחדש את הקטלוג ומחשב טיפוס/ירידה.
הגבלה ידועה: בקובץ דליל (נקודה כל כמה מאות מטרים) הטיפוס המחושב יהיה נמוך מהאמיתי,
כי הגובה נדגם רק בנקודות שקיימות בקובץ - הסקריפט לא מוסיף נקודות.
"""
import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_routes_catalog as builder  # noqa: E402

API_URL = "https://api.opentopodata.org/v1/srtm30m"
BATCH = 100
DELAY_S = 1.1
USER_AGENT = "bike-route-catalog-elevation/1.0"

TAG_RE = {t: re.compile(r"<%s\b([^>]*?)(/?)>" % t) for t in ("trkpt", "rtept", "wpt")}
ATTR_RE = re.compile(r'\b(lat|lon)\s*=\s*["\']([^"\']+)["\']')
ELE_RE = re.compile(r"<ele>\s*([^<]*?)\s*</ele>")


def point_tag(text):
    """אותו סדר עדיפות כמו extract_track_points: trkpt, אחרת rtept, אחרת wpt."""
    for tag in ("trkpt", "rtept", "wpt"):
        if TAG_RE[tag].search(text):
            return tag
    return None


def scan(text, tag):
    """רשימת (match, lat, lon, ele_match_or_None, end_of_element) לכל נקודה."""
    out = []
    close = "</%s>" % tag
    for m in TAG_RE[tag].finditer(text):
        attrs = dict(ATTR_RE.findall(m.group(1)))
        lat, lon = float(attrs["lat"]), float(attrs["lon"])
        if m.group(2) == "/":
            out.append((m, lat, lon, None, m.end()))
            continue
        end = text.find(close, m.end())
        body = text[m.end():end]
        em = ELE_RE.search(body)
        out.append((m, lat, lon, (em, m.end()) if em else None, end))
    return out


def needs_elevation(points):
    vals = []
    for _, _, _, e, _ in points:
        if e is not None:
            try:
                vals.append(float(e[0].group(1)))
            except ValueError:
                pass
    return not any(v != 0 for v in vals)


def fetch_elevations(coords):
    result = []
    for i in range(0, len(coords), BATCH):
        chunk = coords[i:i + BATCH]
        locs = "|".join("%.6f,%.6f" % c for c in chunk)
        req = urllib.request.Request(API_URL, data=json.dumps({"locations": locs}).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = json.load(r)
                break
            except Exception as exc:  # noqa: BLE001 - רשת/429: המתנה וניסיון חוזר
                if attempt == 4:
                    raise
                print(f"    ניסיון חוזר ({exc})")
                time.sleep(5 * (attempt + 1))
        if data.get("status") != "OK":
            raise RuntimeError(f"Open Topo Data: {data}")
        result += [r["elevation"] for r in data["results"]]
        time.sleep(DELAY_S)
    # נקודה בלי ערך (למשל מעל הים) - הערך הקרוב הקודם/הבא
    last = next((v for v in result if v is not None), 0.0)
    for i, v in enumerate(result):
        if v is None:
            result[i] = last
        else:
            last = v
    return result


def apply(text, points, elevations):
    """מחזיר טקסט חדש - עריכות מהסוף להתחלה כדי שהמיקומים לא יזוזו."""
    tag = None
    edits = []
    for (m, _, _, e, end), ele in zip(points, elevations):
        ele_txt = "<ele>%.1f</ele>" % ele
        if m.group(2) == "/":
            tag = tag or re.match(r"<(\w+)", m.group(0)).group(1)
            edits.append((m.start(), m.end(), "<%s%s>%s</%s>" % (tag, m.group(1), ele_txt, tag)))
        elif e is not None:
            em, base = e
            edits.append((base + em.start(), base + em.end(), ele_txt))
        else:
            edits.append((m.end(), m.end(), ele_txt))
    for s, t, rep in sorted(edits, reverse=True):
        text = text[:s] + rep + text[t:]
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true",
                    help="להחליף את כל ערכי הגובה הקיימים (רק עם שמות קבצים מפורשים)")
    args = ap.parse_args()
    if args.force and not args.files:
        ap.error("--force דורש שמות קבצים מפורשים")
    gpx_dir = builder.get_gpx_dir()
    paths = [gpx_dir / f for f in args.files] if args.files else sorted(
        p for p in gpx_dir.iterdir() if p.suffix.lower() == ".gpx")

    done = 0
    for p in paths:
        raw = p.read_bytes()
        text = raw.decode("utf-8")
        tag = point_tag(text)
        if not tag:
            continue
        points = scan(text, tag)
        if not points or not (args.force or needs_elevation(points)):
            if args.files:
                print(f"  [דילוג - כבר יש גובה] {p.name}")
            continue
        print(f"  {p.name}: {len(points)} נקודות ({tag})")
        if args.dry_run:
            continue
        elevations = fetch_elevations([(la, lo) for _, la, lo, _, _ in points])
        new_text = apply(text, points, elevations)
        # בדיקת שפיות אחרי הכתיבה: אותן נקודות באותן קואורדינטות, ולכל נקודה יש גובה
        p.write_bytes(new_text.encode("utf-8"))
        pts = builder.extract_track_points(p)
        assert len(pts) == len(points), p
        assert all(abs(a["lat"] - b[1]) < 1e-9 and abs(a["lon"] - b[2]) < 1e-9 for a, b in zip(pts, points)), p
        assert all(x["ele"] is not None for x in pts), p
        gain, loss = builder.calc_elevation_gain_loss([x["ele"] for x in pts])
        print(f"    גובה {min(elevations):.0f}..{max(elevations):.0f} מ' | טיפוס {gain} מ' | ירידה {loss} מ'")
        done += 1
    print(f"עודכנו {done} קבצים." if not args.dry_run else "dry-run - לא נכתב דבר.")


if __name__ == "__main__":
    main()
