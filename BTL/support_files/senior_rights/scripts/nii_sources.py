#!/usr/bin/env python3
"""
nii_sources.py
--------------
ניהול המקור של כל מפתח ב-nii-constants.json.

שדות המקור בכל מפתח:
    source          — כתובת URL, או שם מסמך (חוזר, טבלה ושורה / נוהל / ילקוט פרסומים)
    source_type     — אחד מ-SOURCE_TYPES (לפי סדר העדיפות של יאיר, 13.12.2026)
    source_checked  — YYYY-MM-DD: התאריך שבו הערך אומת מול המקור. בלי שדה זה המפתח נחשב "לא אומת"
    source_file     — (חוזר בלבד) נתיב ה-PDF בריפו. נכתב ע"י circular_update.py
    source_also     — (רשות) מקור נוסף, למשל קישור ציבורי קודם למפתח שמקורו הראשי בחוזר

שימוש:
    python nii_sources.py report [--list]        # סיכום: כמה עם מקור, כמה אומתו, לפי סוג. --list מפרט מפתחות
    python nii_sources.py check                  # כמו report, קוד יציאה 1 אם יש מפתח בלי מקור
    python nii_sources.py classify [--write]     # ממלא source_type לפי דומיין ה-source (בלי --write: רק מציג)
    python nii_sources.py set KEY --source "..." --type btl [--checked 2026-12-13] [--also "..."]

מקור לכל מפתח שמגיע מחוזר שיעורי התשלום נכתב אוטומטית ע"י:
    python circular_update.py sources   (ו-apply כל שנה)
"""

import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from circular_update import set_field, locate_block, NII_PATH  # noqa: E402  אותה פונקציית כתיבה טקסטואלית (גם מגדיר stdout ל-UTF-8)

# סדר העדיפות בבחירת מקור (לפי ההקשר): ביטוח לאומי, הרשות לזכויות ניצולי השואה, משרד הרווחה,
# משרד הבריאות, כל זכות, הקרן לרווחת ניצולי השואה, אתרים מקצועיים אחרים.
SOURCE_TYPES = {
    "btl": "המוסד לביטוח לאומי (אתר / חוזר)",
    "holocaust_authority": "הרשות לזכויות ניצולי השואה",
    "welfare_ministry": "משרד הרווחה",
    "health_ministry": "משרד הבריאות",
    "kolzchut": "כל זכות",
    "holocaust_fund": "הקרן לרווחת ניצולי השואה",
    "other": "אתר מקצועי / רשמי אחר",
}

# זיהוי סוג לפי תוכן ה-source (הכלל הראשון שמתאים)
CLASSIFY_RULES = [
    (r"^ילקוט הפרסומים|^רשומות", "other"),  # פרסום רשמי של המדינה — לפני כללי הארגונים, כי הטקסט עשוי להזכיר ארגון
    (r"btl\.gov\.il|חוזר תשלומים", "btl"),
    (r"gov\.il/he/pages/rights_subject|gov\.il/BlobFolder/policy/regulations-chapter|הרשות לזכויות ניצולי השואה", "holocaust_authority"),
    (r"molsa\.gov\.il|gov\.il/he/departments/ministry_of_welfare|משרד הרווחה", "welfare_ministry"),
    (r"health\.gov\.il|gov\.il/he/departments/ministry_of_health|משרד הבריאות", "health_ministry"),
    (r"kolzchut\.org\.il", "kolzchut"),
    (r"k-shoa\.org|הקרן לרווחת", "holocaust_fund"),
]


def load_text():
    return open(NII_PATH, encoding="utf-8", newline="").read()


def keys_of(nii):
    return {k: v for k, v in nii.items() if isinstance(v, dict) and "id" in v}


def classify_one(src):
    for pat, t in CLASSIFY_RULES:
        if re.search(pat, src):
            return t
    return "other"


def edit_block(text, key, fn):
    start, end = locate_block(text, key)
    if start is None:
        raise SystemExit(f"המפתח {key} לא נמצא")
    return text[:start] + fn(text[start:end]) + text[end:]


def cmd_report(nii, listing, strict):
    ks = keys_of(nii)
    no_src = [k for k, v in ks.items() if not v.get("source")]
    unchecked = [k for k, v in ks.items() if v.get("source") and not v.get("source_checked")]
    by_type = {}
    for k, v in ks.items():
        if v.get("source"):
            by_type.setdefault(v.get("source_type", "(ללא סוג)"), []).append(k)
    print(f"{len(ks)} מפתחות | עם מקור: {len(ks) - len(no_src)} | אומתו (source_checked): "
          f"{sum(1 for v in ks.values() if v.get('source_checked'))} | בלי מקור: {len(no_src)} | עם מקור אך לא אומתו: {len(unchecked)}")
    for t in list(SOURCE_TYPES) + ["(ללא סוג)"]:
        if t in by_type:
            print(f"  {t:20} {len(by_type[t]):4}  {SOURCE_TYPES.get(t, 'יש להריץ classify')}")
    if listing:
        for title, lst in (("בלי מקור", no_src), ("עם מקור, לא אומתו", unchecked)):
            if lst:
                print(f"\n{title} ({len(lst)}):")
                for k in lst:
                    v = ks[k]
                    print(f"  {v['id']:9} {k} = {v['value']} — {v.get('label', '')}")
    return 1 if (strict and no_src) else 0


def cmd_classify(write):
    text = load_text()
    nii = json.loads(text)
    todo = [(k, classify_one(v["source"])) for k, v in keys_of(nii).items()
            if v.get("source") and not v.get("source_type")]
    for k, t in todo:
        print(f"  {nii[k]['id']:9} {k:45} → {t:20} {nii[k]['source'][:70]}")
    if write and todo:
        for k, t in todo:
            text = edit_block(text, k, lambda b, t=t: set_field(b, "source_type", t))
        json.loads(text)
        open(NII_PATH, "w", encoding="utf-8", newline="").write(text)
        print(f"נכתב source_type ל-{len(todo)} מפתחות.")
    elif todo:
        print(f"{len(todo)} מפתחות. להחלה: --write")
    return 0


def cmd_set(argv):
    key = argv[0]
    opts = {}
    i = 1
    while i < len(argv):
        if argv[i] in ("--source", "--type", "--checked", "--also"):
            opts[argv[i][2:]] = argv[i + 1]; i += 2
        else:
            raise SystemExit(f"פרמטר לא מוכר: {argv[i]}")
    if "source" not in opts or "type" not in opts:
        raise SystemExit("חובה --source ו---type")
    if opts["type"] not in SOURCE_TYPES:
        raise SystemExit(f"סוג לא מוכר. אפשרויות: {', '.join(SOURCE_TYPES)}")
    checked = opts.get("checked", f"{date.today():%Y-%m-%d}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", checked):
        raise SystemExit("--checked בפורמט YYYY-MM-DD")
    text = load_text()

    def fn(b):
        b = set_field(b, "source", opts["source"])
        if "also" in opts:
            b = set_field(b, "source_also", opts["also"])
        b = set_field(b, "source_type", opts["type"])
        return set_field(b, "source_checked", checked)
    text = edit_block(text, key, fn)
    json.loads(text)
    open(NII_PATH, "w", encoding="utf-8", newline="").write(text)
    print(f"✅ {key}: {opts['type']} | {opts['source'][:80]} | {checked}")
    return 0


def main(argv):
    if not argv or argv[0] not in ("report", "check", "classify", "set"):
        print(__doc__); return 1
    if argv[0] == "set":
        return cmd_set(argv[1:])
    if argv[0] == "classify":
        return cmd_classify("--write" in argv)
    nii = json.loads(load_text())
    return cmd_report(nii, "--list" in argv, argv[0] == "check")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
