#!/usr/bin/env python3
"""
run_nii_pipeline.py
-------------------
פקודה אחת שמריצה את כל שרשרת העדכון אחרי שינוי ב-nii-constants.json, ובסוף סורקת את האתר
ומחפשת סכומים ישנים שנשארו כתובים בטקסט (בלי עמודי ה-FAQ — הסכומים שם להמחשה בלבד).

שימוש (משורש הריפו):
    python BTL/support_files/senior_rights/scripts/run_nii_pipeline.py
    python ... run_nii_pipeline.py --check-only          # בלי לכתוב: bake/sync במצב בדיקה בלבד
    python ... run_nii_pipeline.py --scan-only           # רק סריקת הסכומים הישנים
    python ... run_nii_pipeline.py --changes <applied-YYYY-MM.json>
    python ... run_nii_pipeline.py --values 2874,1711    # סריקה לפי רשימה ידנית של סכומים ישנים

מקור הסכומים הישנים לסריקה: קובץ applied-*.json האחרון שנכתב ע"י circular_update.py apply
(או --changes / --values). בלי אף אחד מהם — הסריקה מדולגת.

השלבים (לפי CLAUDE.md, סעיף "עדכוני ביטוח לאומי"):
    1. update_nii_values.py                         — ערכי fallback ב-<span data-nii>
    2. bake_static_content.py   על עמודי "מנוע הליבה" (כולל בדיקת זהות אוטומטית)
    3. sync_static_values.py + check_nii_values_sync.py   על עמודי קבוצה ד׳
    4. build_ai_summary.py, build_search_index.py
    5. סריקת סכומים ישנים
אם כל שלבי ה-bake עברו — קובצי הדוח reports/parity_*.md מוחזרים לגרסה שב-git (הם משתנים בכל
הרצה ואינם חלק מהעדכון). אם שלב נכשל — הדוחות נשארים לבדיקה.
"""

import io
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

SCRIPTS = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS.parent.parent.parent.parent
BTL = REPO_ROOT / "BTL"
CIRC_DIR = SCRIPTS.parent / "circulars"
NII_PATH = BTL / "senior_rights" / "data" / "nii-constants.json"

# עמודי "מנוע הליבה" — תוכן מוטמע בריצת דפדפן (נתיב יחסי ל-BTL)
BAKE_PAGES = [
    "senior_rights/nechut_vs_shairim.html",
    "senior_rights/senior_citizens_rights_2026.html",
    "senior_rights/nursing_home_guide.html",
    "senior_rights/senior_rights_full.html",
    "senior_rights/financial-tables-and-definitions.html",
    "senior_rights/nursing_care_benefit_guide.html",
    "new_immigrants/gimlat_zikna_meyuchedet.html",
    "new_immigrants/international_treaties.html",
]
# קבוצה ד׳ — טקסט קבוע עם ערכים חיים מתויגים (נתיב יחסי ל-BTL)
SYNC_PAGES = [
    "senior_rights/imputed_income_guide.html",
    "senior_rights/old_pension_income_test_full_guide.html",
    "senior_rights/survivors_benefits_guide_2026.html",
    "senior_rights/women_transition_benefit_guide.html",
    "senior_rights/sherutim_meiuchadim.html",
    "additional_guides/html/amnot_binleumiot.html",
    "additional_guides/html/gamlay_zikna.html",
    "additional_guides/html/mekarim_meyuchadim.html",
    "additional_guides/html/nechut_mul_shairim.html",
    "additional_guides/html/takrut_hachnasa.html",
    "additional_guides/html/dmei_michya_leshairim.html",
    "additional_guides/html/nechut_klalit_mul_avoda.html",
    "additional_guides/html/zchuyot_achrei_ishpuz.html",
    "additional_guides/html/oved_zar_bituach_leumi.html",
]

# סריקה: מה לא לסרוק
SCAN_EXT = {".html", ".js", ".json"}
SCAN_SKIP_DIRS = {"node_modules", "support_files", "files", "ai-content", ".git"}
SCAN_SKIP_FILES = {"faq.html", "faq-data.js", "nii-constants.json", "search-index.json", "sitemap.xml"}
SNAPSHOT_RE = re.compile(r"^data_\d{6}\.html$")   # עמודי העתק-חוזר (data_202601.html) — היסטוריים במכוון
CTX_RE = re.compile(r'₪|ש"ח|ש״ח|שקל|אירו|€|%')


def run(label, args, results):
    t0 = time.time()
    p = subprocess.run([sys.executable, "-X", "utf8"] + [str(a) for a in args], cwd=REPO_ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    ok = p.returncode == 0 and "❌" not in out
    changed = "שינוי בקובץ: כן" in out
    status = "✅" if ok else "❌"
    extra = " (נכתב שינוי)" if changed else ""
    print(f"  {status} {label}{extra}  [{time.time() - t0:.0f}s]")
    if not ok:
        tail = "\n".join(l for l in out.splitlines() if l.strip())[-1500:]
        print("     ---- פלט ----\n     " + tail.replace("\n", "\n     "))
    results.append((label, ok))
    return ok


def old_values(args):
    """[(value, description)] — הסכומים הישנים לסריקה."""
    if "--values" in args:
        raw = args[args.index("--values") + 1]
        return [(float(x) if "." in x else int(x), "ידני") for x in raw.split(",") if x.strip()]
    path = None
    if "--changes" in args:
        path = Path(args[args.index("--changes") + 1])
        if not path.is_absolute():
            path = path if path.exists() else CIRC_DIR / path.name
    else:
        cands = sorted(CIRC_DIR.glob("applied-*.json"))
        path = cands[-1] if cands else None
    if not path:
        return None
    data = json.load(open(path, encoding="utf-8"))
    print(f"  מקור הסכומים הישנים: {path.name} ({len(data['changes'])} שינויים)")
    return [(c["old"], f"{c['id']} {c['key']}: {c['old']} → {c['new']}") for c in data["changes"]]


def num_patterns(v):
    """[(pattern, needs_context)] — צורה עם פסיק אלפים (1,838) לא צריכה הקשר. צורה בלי פסיק (1500),
    מספר קטן או עשרוני צריכים סימן מטבע/אחוז בסמוך — אחרת זה כמעט תמיד קוד, שנה או צבע."""
    out = []
    if float(v).is_integer():
        v = int(v)
        if v >= 1000:
            out.append((f"{v:,}", False))
        out.append((str(v), True))
    else:
        out.append((f"{v:g}", True))
    return [(re.compile(r"(?<![\d.,#\w])" + re.escape(p) + r"(?![\d\w]|[.,]\d)"), ctx) for p, ctx in out]


def scan(values):
    nii = json.load(open(NII_PATH, encoding="utf-8"))
    current = {v["value"] for v in nii.values() if isinstance(v, dict) and "value" in v}
    todo, skipped = [], []
    for v, desc in values:
        (skipped if v in current else todo).append((v, desc))
    if skipped:
        print(f"  ℹ️  {len(skipped)} סכומים ישנים דולגו כי הם עדיין ערך עדכני של מפתח אחר: "
              + ", ".join(str(v) for v, _ in skipped))
    files = [p for p in BTL.rglob("*") if p.is_file() and p.suffix in SCAN_EXT
             and not (set(p.relative_to(BTL).parts[:-1]) & SCAN_SKIP_DIRS)
             and p.name not in SCAN_SKIP_FILES]
    snapshots = sorted(p for p in files if SNAPSHOT_RE.match(p.name))
    files = [p for p in files if not SNAPSHOT_RE.match(p.name)]
    texts = {}
    for f in files:
        try:
            texts[f] = f.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            pass
    hits = 0
    for v, desc in todo:
        pats = num_patterns(v)
        found = []
        for f, lines in texts.items():
            for n, line in enumerate(lines, 1):
                for pat, need_ctx in pats:
                    m = next((m for m in pat.finditer(line)
                              if not need_ctx or CTX_RE.search(line[max(0, m.start() - 15):m.end() + 15])), None)
                    if m:
                        a, b = max(0, m.start() - 70), m.end() + 70
                        snip = ("…" if a else "") + line[a:b].strip() + ("…" if b < len(line) else "")
                        found.append((f, n, snip))
                        break
        if found:
            hits += len(found)
            print(f"\n  ⚠️  {v:,} — {desc}")
            for f, n, snip in found[:20]:
                print(f"      {f.relative_to(REPO_ROOT)}:{n}  {snip}")
            if len(found) > 20:
                print(f"      ... ועוד {len(found) - 20}")
    print(f"\n  סה\"כ {hits} מופעים חשודים של {len(todo)} סכומים ישנים "
          f"(הוחרגו: FAQ, nii-constants, ai-content, search-index, support_files, files, node_modules).")
    if snapshots:
        print("  ℹ️  עמודי העתק-חוזר לא נסרקו (היסטוריים במכוון) — לשקול עמוד חדש לחוזר החדש: "
              + ", ".join(str(p.relative_to(REPO_ROOT)) for p in snapshots))
    return hits


def main(args):
    check_only = "--check-only" in args
    results = []
    if "--scan-only" not in args:
        print("1. ערכי fallback (update_nii_values.py)")
        run("update_nii_values.py", [SCRIPTS / "update_nii_values.py"] + (["--dry-run"] if check_only else []), results)
        print(f"\n2. מנוע הליבה — bake ({len(BAKE_PAGES)} עמודים, כמה דקות)")
        bake_ok = True
        for p in BAKE_PAGES:
            bake_ok &= run(p, [SCRIPTS / "bake_static_content.py", p] + (["--check-only"] if check_only else []), results)
        print(f"\n3. קבוצה ד׳ — sync + check ({len(SYNC_PAGES)} עמודים)")
        for p in SYNC_PAGES:
            if not check_only:
                run(f"sync  {p}", [SCRIPTS / "sync_static_values.py", p], results)
            run(f"check {p}", [SCRIPTS / "check_nii_values_sync.py", p], results)
        if not check_only:
            print("\n4. קובצי AI ואינדקס חיפוש")
            run("build_ai_summary.py", [SCRIPTS / "build_ai_summary.py"], results)
            run("build_search_index.py", [SCRIPTS / "build_search_index.py"], results)
        if bake_ok:
            subprocess.run(["git", "checkout", "--", str(SCRIPTS / "reports")], cwd=REPO_ROOT,
                           capture_output=True)
            print("\n  (דוחות parity הוחזרו לגרסה שב-git)")

    print("\n5. סריקת סכומים ישנים באתר")
    vals = old_values(args)
    hits = 0
    if vals is None:
        print("  דולג — אין applied-*.json ולא ניתנו --changes / --values.")
    else:
        hits = scan(vals)

    print("\n6. מקורות לנתונים (nii_sources.py report)")
    subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "nii_sources.py"), "report"], cwd=REPO_ROOT)

    failed = [l for l, ok in results if not ok]
    print("\n" + "=" * 60)
    if failed:
        print(f"❌ {len(failed)} שלבים נכשלו: " + ", ".join(failed))
    elif results:
        print(f"✅ כל {len(results)} השלבים עברו.")
    if hits:
        print(f"⚠️  {hits} מופעים חשודים של סכומים ישנים — לבדוק אחד-אחד (לא כל מופע הוא שגיאה).")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
