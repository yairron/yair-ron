#!/usr/bin/env python3
"""
circular_update.py
------------------
עדכון nii-constants.json מתוך חוזר שיעורי התשלום השנתי של הביטוח הלאומי
(קצבאות אזרח ותיק ושארים), דרך תמלול JSON של החוזר ומיפוי קבוע.

קבצים (בתיקייה BTL/support_files/senior_rights/circulars/):
    circular-mapping.json   — המבנה המדויק של החוזר הקודם + מפתח NII לכל שורה + כללי עקביות
    circular-YYYY-MM.json   — תמלול חוזר (אחד לכל שנה). הקודם = baseline במיפוי
    applied-YYYY-MM.json    — נכתב ב-apply: רשימת הערכים שהשתנו (ישן → חדש), לסריקת סכומים ישנים

שימוש:
    python circular_update.py check  circulars/circular-2027-01.json   # בדיקה בלבד, לא כותב כלום
    python circular_update.py apply  circulars/circular-2027-01.json   # בדיקה, ואם עברה — כתיבה
    python circular_update.py selftest                                  # בודק את ה-baseline מול המיפוי ומול האתר
    python circular_update.py sources                                   # כותב מקור (source*) לכל מפתח שמגיע מה-baseline, בלי לשנות ערכים

מקור לכל מפתח: apply ו-sources כותבים לכל מפתח שהחוזר מכסה source (חוזר, טבלה, שורה),
source_type="btl", source_file (נתיב ה-PDF בריפו) ו-source_checked (תאריך הכתיבה).

    --no-corrections   מתעלם משדות "correction" בתמלול (כדי לראות מה החוזר עצמו אומר)

שלבי הבדיקה:
    1. מבנה  — אותן טבלאות, באותו סדר, אותן כותרות, אותן עמודות (כל עמודת "חודש שנה" זזה בשנה
               אחת), אותן תוויות שורות באותו סדר. כל הבדל → עצירה (קוד יציאה 2) עם רשימת ההבדלים.
    2. כללים — יחסים קבועים בין שורות (למשל יחיד + 2 ילדים = יחיד + 2 × תוספת ילד) והשכר הממוצע.
               הפרה → עצירה (קוד יציאה 3). טעות מוכחת בחוזר מתקנים בתמלול בשדה "correction".
    3. אזהרות (לא עוצרות): ירידה בסכום, שינוי חריג ביחס לחציון, סכום שלא השתנה, אי-התאמה בין
               עמודות השנים הקודמות בחוזר החדש לחוזר הקודם, ערך באתר ששונה מעמודת השנה שעברה.
"""

import io
import json
import re
import statistics
import sys
import unicodedata
from datetime import date
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
CIRC_DIR = REPO_ROOT / "BTL" / "support_files" / "senior_rights" / "circulars"
MAPPING_PATH = CIRC_DIR / "circular-mapping.json"
NII_PATH = REPO_ROOT / "BTL" / "senior_rights" / "data" / "nii-constants.json"

MONTHS = {"ינואר": "01", "פברואר": "02", "מרץ": "03", "אפריל": "04", "מאי": "05", "יוני": "06",
          "יולי": "07", "אוגוסט": "08", "ספטמבר": "09", "אוקטובר": "10", "נובמבר": "11", "דצמבר": "12"}
COL_RE = re.compile(r"^(\S+) (\d{4})$")
OUTLIER_PTS = 3.0  # סטייה (בנקודות אחוז) מחציון השינוי שנחשבת חריגה


# ---------------------------------------------------------------- helpers
def circ_label(cm):
    y, mo = cm["effective"].split("-")
    month_name = {v: k for k, v in MONTHS.items()}[mo]
    return f"חוזר תשלומים {cm.get('number')} ({month_name} {y})"


def circ_file(cm):
    """נתיב ה-PDF של החוזר יחסית לשורש הריפו (או None אם לא נמצא)."""
    f = cm.get("source_file")
    if f and (CIRC_DIR / f).exists():
        return (CIRC_DIR / f).resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    return None


def norm(s):
    """נרמול להשוואת מבנה: רווחים, מרכאות, מקפים. לא משנה מילים."""
    s = unicodedata.normalize("NFC", str(s))
    for a, b in (("״", '"'), ("“", '"'), ("”", '"'), ("׳", "'"), ("‘", "'"), ("’", "'"),
                 ("–", "-"), ("—", "-"), ("−", "-"), ("‑", "-")):
        s = s.replace(a, b)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s*([+/|\-])\s*", r"\1", s)
    return s


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def fmt(v):
    if not is_num(v):
        return str(v)
    if float(v).is_integer():
        return f"{int(v):,}"
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def json_num(v):
    return str(int(v)) if float(v).is_integer() else repr(float(v))


def col_month(col, fallback):
    m = COL_RE.match(norm(col))
    if m and m.group(1) in MONTHS:
        return f"{m.group(2)}-{MONTHS[m.group(1)]}"
    return fallback


class Report:
    def __init__(self):
        self.errors, self.warnings, self.infos = [], [], []

    def err(self, s): self.errors.append(s)
    def warn(self, s): self.warnings.append(s)
    def info(self, s): self.infos.append(s)


# ---------------------------------------------------------------- structure
def check_structure(mapping, circ, shift, rep):
    mt, ct = mapping["tables"], circ.get("tables", [])
    mcodes, ccodes = [t["code"] for t in mt], [t.get("code") for t in ct]
    if mcodes != ccodes:
        rep.err("רשימת הטבלאות או הסדר שלהן שונים מהחוזר הקודם:\n"
                f"      צפוי: {' , '.join(mcodes)}\n      נמצא: {' , '.join(map(str, ccodes))}")
        missing = [c for c in mcodes if c not in ccodes]
        extra = [c for c in ccodes if c not in mcodes]
        if missing: rep.err(f"   טבלאות שחסרות בחוזר החדש: {', '.join(missing)}")
        if extra: rep.err(f"   טבלאות חדשות שלא קיימות במיפוי: {', '.join(map(str, extra))}")
        # ממשיכים להשוות את הטבלאות המשותפות כדי לתת תמונה מלאה
    cmap = {t.get("code"): t for t in ct}
    for t in mt:
        c = cmap.get(t["code"])
        if c is None:
            continue
        code = t["code"]
        if norm(c.get("title", "")) != norm(t["title"]):
            rep.err(f"[{code}] כותרת שונה:\n      צפוי: {t['title']}\n      נמצא: {c.get('title')}")
        mcols, ccols = t["columns"], c.get("columns", [])
        if len(mcols) != len(ccols):
            rep.err(f"[{code}] מספר עמודות שונה: צפוי {len(mcols)} ({', '.join(mcols)}), נמצא {len(ccols)} ({', '.join(ccols)})")
        else:
            for i, (a, b) in enumerate(zip(mcols, ccols)):
                ma, mb = COL_RE.match(norm(a)), COL_RE.match(norm(b))
                if ma:
                    exp = f"{ma.group(1)} {int(ma.group(2)) + shift}"
                    if not mb or norm(b) != exp:
                        rep.err(f"[{code}] עמודה {i + 1}: צפוי '{exp}', נמצא '{b}'")
                elif norm(a) != norm(b):
                    rep.err(f"[{code}] עמודה {i + 1}: צפוי '{a}', נמצא '{b}'")
        mrows, crows = t["rows"], c.get("rows", [])
        if len(mrows) != len(crows):
            rep.err(f"[{code}] מספר שורות שונה: צפוי {len(mrows)}, נמצא {len(crows)}")
        for i in range(max(len(mrows), len(crows))):
            a = mrows[i]["label"] if i < len(mrows) else "(אין)"
            b = crows[i].get("label", "") if i < len(crows) else "(אין)"
            if norm(a) != norm(b):
                rep.err(f"[{code}#{i + 1}] תווית שורה שונה:\n      צפוי: {a}\n      נמצא: {b}")
        for i, r in enumerate(crows):
            vals = r.get("values", [])
            if len(vals) != len(ccols):
                rep.err(f"[{code}#{i + 1}] {len(vals)} ערכים אבל {len(ccols)} עמודות")
            elif not is_num(vals[-1]):
                rep.err(f"[{code}#{i + 1}] הערך בעמודה האחרונה אינו מספר: {vals[-1]!r}")
            corr = r.get("correction")
            if corr is not None and (not is_num(corr.get("value")) or not corr.get("reason")):
                rep.err(f"[{code}#{i + 1}] שדה correction חייב לכלול value מספרי ו-reason")


# ---------------------------------------------------------------- values
def current_values(circ, use_corr):
    """{'א#1': value} — הערך העדכני (עמודה אחרונה, או correction)."""
    out = {}
    for t in circ["tables"]:
        for i, r in enumerate(t["rows"]):
            v = r["values"][-1]
            if use_corr and r.get("correction"):
                v = r["correction"]["value"]
            out[f"{t['code']}#{i + 1}"] = v
    return out


def evaluate(expr, vals):
    def sub(m):
        ref = m.group(1)
        if ref not in vals:
            raise KeyError(ref)
        return repr(vals[ref])
    py = re.sub(r"\[([^\]]+)\]", sub, expr)
    return eval(py, {"__builtins__": {}}, {"round": round, "abs": abs})


def check_rules(mapping, vals, rep):
    for rule in mapping.get("rules", []):
        left, right = rule["expr"].split("==")
        tol = rule.get("tol", 0)
        try:
            a, b = evaluate(left, vals), evaluate(right, vals)
        except KeyError as e:
            rep.err(f"כלל {rule['id']}: הפניה לשורה שלא קיימת {e}")
            continue
        if abs(a - b) > tol + 1e-9:
            rep.err(f"כלל {rule['id']} נכשל — {rule['desc']}\n      {rule['expr']}  →  {fmt(a)} ≠ {fmt(b)}")


def check_average_wage(mapping, vals, nii, rep):
    aw = mapping.get("average_wage")
    if not aw:
        return None
    items = []
    for it in aw["rows"]:
        v = vals[it["row"]]
        p = float(evaluate(it["pct"], vals))
        items.append((it["row"], v, p))
    lo = int(min(v / (p / 100) for _, v, p in items)) - 60
    hi = int(max(v / (p / 100) for _, v, p in items)) + 60
    ok = [w for w in range(lo, hi + 1)
          if all(abs(round(w * p / 100) - v) <= 1 for _, v, p in items)]
    site = nii.get(aw["key"], {}).get("value")
    if not ok:
        rep.err("כלל השכר הממוצע נכשל — אין שכר ממוצע אחד שמסביר את כל השורות:\n      " +
                "\n      ".join(f"{r}: {fmt(v)} = {p}% → {v / (p / 100):,.1f}" for r, v, p in items))
        return None
    rng = (ok[0], ok[-1])
    rep.info(f"שכר ממוצע משתמע מהחוזר: {fmt(rng[0])}–{fmt(rng[1])} ₪ (באתר, {aw['key']}: {fmt(site)})")
    return rng


def aw_source(circ_meta, mapping, rng):
    """מקור לשכר הממוצע: נגזר מטבלאות האחוזים בחוזר."""
    codes = sorted({it["row"].split("#")[0] for it in mapping["average_wage"]["rows"]})
    r = fmt(rng[0]) if rng[0] == rng[1] else f"{fmt(rng[0])}–{fmt(rng[1])}"
    return (f"{circ_label(circ_meta)}, נגזר מטבלאות {', '.join(codes)} (שורות שהן אחוז מהשכר הממוצע) — "
            f"שכר ממוצע משתמע {r} ₪")


def check_history(base, circ, shift, rep, use_corr):
    """עמודות השנים הקודמות בחוזר החדש חייבות להתאים לחוזר הקודם."""
    bmap = {t["code"]: t for t in base["tables"]}
    for t in circ["tables"]:
        b = bmap.get(t["code"])
        if not b:
            continue
        bcols = [norm(c) for c in b["columns"]]
        for ci, col in enumerate(t["columns"]):
            if not COL_RE.match(norm(col)) or norm(col) not in bcols:
                continue
            bi = bcols.index(norm(col))
            for ri, (r, br) in enumerate(zip(t["rows"], b["rows"])):
                nv = r["values"][ci]
                bv = br["values"][bi]
                if use_corr and bi == len(bcols) - 1 and br.get("correction"):
                    bv = br["correction"]["value"]
                if nv != bv:
                    rep.warn(f"[{t['code']}#{ri + 1}] {r['label']} — עמודת '{col}': בחוזר החדש {fmt(nv)}, בחוזר הקודם {fmt(bv)}")


CPI_KEY = "cpi_rate_2026"


def build_updates(mapping, circ, vals, nii, rep, prev_col_check=True):
    """רשימת עדכונים: (key, new_value, updated, source_ref, row_info)."""
    updates = []
    ctables = {t["code"]: t for t in circ["tables"]}
    eff = circ["circular"].get("effective")
    clabel = circ_label(circ["circular"])
    changes_pct = []
    rows_out = []
    for t in mapping["tables"]:
        ct = ctables[t["code"]]
        upd = col_month(ct["columns"][-1], eff)
        for i, mr in enumerate(t["rows"]):
            ref = f"{t['code']}#{i + 1}"
            cr = ct["rows"][i]
            new = vals[ref]
            prev = cr["values"][-2] if len(cr["values"]) >= 2 else None
            if cr.get("correction"):
                rep.info(f"[{ref}] {cr['label']}: תיקון ידני בתמלול — בחוזר {fmt(cr['values'][-1])}, נלקח {fmt(cr['correction']['value'])}. {cr['correction']['reason']}")
            if not mr.get("key"):
                continue
            keys = [mr["key"]] + mr.get("also_keys", [])
            for k in keys:
                if k not in nii:
                    rep.err(f"[{ref}] המפתח {k} לא קיים ב-nii-constants.json")
                    continue
                src = f"{clabel}, טבלה {t['code']} — {t['title']}, שורה {i + 1}: {cr['label']}"
                if cr.get("correction"):
                    src += f" (בחוזר נדפס {fmt(cr['values'][-1])}; תוקן ל-{fmt(cr['correction']['value'])} — טעות בחוזר)"
                updates.append((k, new, upd, ref, src))
            pct = None
            if is_num(prev) and prev:
                pct = (new / prev - 1) * 100
                changes_pct.append(pct)
                if new < prev:
                    rep.warn(f"[{ref}] {cr['label']}: ירידה {fmt(prev)} → {fmt(new)} ({pct:+.2f}%)")
                elif new == prev:
                    rep.info(f"[{ref}] {cr['label']}: ללא שינוי ({fmt(new)})")
            site = nii.get(mr["key"], {}).get("value")
            if prev_col_check and is_num(prev) and site != prev and site != new:
                rep.warn(f"[{ref}] {mr['key']}: באתר {fmt(site)}, אבל בחוזר החדש עמודת השנה שעברה היא {fmt(prev)}")
            rows_out.append((ref, cr["label"], mr["key"], site, prev, new, pct))
    if changes_pct:
        med = statistics.median(changes_pct)
        rep.info(f"חציון השינוי בכל השורות הממופות: {med:+.2f}%")
        for ref, label, key, site, prev, new, pct in rows_out:
            if pct is not None and abs(pct - med) > OUTLIER_PTS and new >= prev:
                rep.warn(f"[{ref}] {label}: שינוי חריג {pct:+.2f}% (חציון {med:+.2f}%) — {fmt(prev)} → {fmt(new)}")
    for d in mapping.get("derived", []):
        try:
            v = evaluate(d["expr"], vals)
        except KeyError as e:
            rep.err(f"ערך נגזר {d['key']}: הפניה לשורה שלא קיימת {e}")
            continue
        updates.append((d["key"], v, eff, f"נגזר: {d['expr']}", f"{clabel}, נגזר מהטבלאות: {d['expr']}"))
    # cpi_rate_2026 — שיעור ההצמדה למדד שמוצג באתר ("קצבאות אזרח ותיק עלו ב-X% ב..."). נוסף 20.12.2026.
    # נגזר מקצבת היחיד הבסיסית: העמודה הקודמת בחוזר → העמודה החדשה (2026: 1,795 → 1,838 = 2.4%).
    # שם המפתח נשאר cpi_rate_2026 (שם פנימי, לא שונה כדי לא לשבור הפניות).
    psb = next((r for r in rows_out if r[2] == "pension_single_basic"), None)
    if CPI_KEY in nii and psb and is_num(psb[4]) and psb[4]:
        rate = round((psb[5] / psb[4] - 1) * 100, 1)
        updates.append((CPI_KEY, rate, eff, f"נגזר: {psb[0]}",
                        f"{clabel}, נגזר מטבלה {psb[0].split('#')[0]} — קצבת יחיד בסיסית {fmt(psb[4])} → {fmt(psb[5])} (= {rate}%)"))
        rep.info(f"{CPI_KEY}: שיעור ההצמדה למדד נגזר מקצבת היחיד — {fmt(psb[4])} → {fmt(psb[5])} = {rate}%")
    elif CPI_KEY in nii:
        rep.warn(f"{CPI_KEY}: לא ניתן לגזור את שיעור ההצמדה (אין עמודה קודמת לקצבת היחיד) — לעדכן ידנית")
    return updates, rows_out


def uncovered_keys(mapping, nii, base_eff):
    covered = set()
    for t in mapping["tables"]:
        for r in t["rows"]:
            if r.get("key"):
                covered.add(r["key"]); covered.update(r.get("also_keys", []))
    covered.update(d["key"] for d in mapping.get("derived", []))
    if mapping.get("average_wage"):
        covered.add(mapping["average_wage"]["key"])
    covered.add("data_as_of")  # מתעדכן אוטומטית ב-write_nii
    covered.add(CPI_KEY)  # נגזר אוטומטית ב-build_updates
    return [(k, v) for k, v in nii.items()
            if isinstance(v, dict) and v.get("updated") == base_eff and k not in covered]


# ---------------------------------------------------------------- writing
def locate_block(text, key):
    """מחזיר (start, end) של תוכן הבלוק של מפתח (בין { ל-} הסוגר), גם לבלוק בשורה אחת."""
    m = re.search(r'\n  "' + re.escape(key) + r'":\s*\{', text)
    if not m:
        return None, None
    eol = text.find("\n", m.end())
    line = text[m.end():eol]
    if line.rstrip().rstrip(",").endswith("}"):
        return m.end(), m.end() + line.rstrip().rstrip(",").rstrip().rfind("}")
    return m.end(), text.index("\n  }", m.end())


def set_field(block, name, value):
    """מעדכן שדה מחרוזת בבלוק של מפתח, או מוסיף אותו מיד אחרי "updated"."""
    enc = json.dumps(value, ensure_ascii=False)
    pat = r'("' + name + r'":\s*)"(?:[^"\\]|\\.)*"'
    if re.search(pat, block):
        return re.sub(pat, lambda mm: mm.group(1) + enc, block, count=1)
    # מוסיף אחרי השדה האחרון מבין updated/source* (כדי ששדות המקור יישארו בסדר הכתיבה)
    ms = list(re.finditer(r'(\n(\s*)"(?:updated|source|source_also|source_type|source_file|source_checked)":\s*"(?:[^"\\]|\\.)*")(,?)', block))
    if not ms and "\n" not in block:
        # בלוק בשורה אחת: מוסיפים בסוף, לפני ה-}
        body = block.rstrip()
        return body + f', "{name}": {enc} ' + block[len(body):].lstrip()
    if not ms:
        raise SystemExit("לא נמצא updated בבלוק")
    m = ms[-1]
    ins = f'{m.group(1)},\n{m.group(2)}"{name}": {enc}{m.group(3)}'
    return block[:m.start()] + ins + block[m.end():]


def write_nii(updates, circ_meta, values=True):
    """updates: (key, value, updated, source). values=False — כותב רק שדות מקור."""
    text = open(NII_PATH, encoding="utf-8", newline="").read()
    sfile = circ_file(circ_meta)
    today = f"{date.today():%Y-%m-%d}"
    # כותרת הקובץ (_meta): מקור ותאריך עדכון
    if values:
        y, mo = circ_meta["effective"].split("-")
        month_name = {v: k for k, v in MONTHS.items()}[mo]
        text = re.sub(r'(\n    "source":\s*)"[^"]*"', lambda m: f'{m.group(1)}"חוזר תשלומים {circ_meta.get("number")}, {month_name} {y}"', text, count=1)
        text = re.sub(r'(\n    "last_updated":\s*)"[^"]*"', lambda m: f'{m.group(1)}"{date.today():%d.%m.%Y}"', text, count=1)
        # data_as_of — המועד שמוצג באתר בשורת "הנתונים מעודכנים ל..." (ערך טקסט, לא מספר)
        s, e = locate_block(text, "data_as_of")
        if s is not None:
            b = text[s:e]
            b = re.sub(r'("value":\s*)"[^"]*"', lambda mm: f'{mm.group(1)}"{month_name} {y}"', b, count=1)
            b = re.sub(r'("updated":\s*)"[^"]*"', lambda mm: f'{mm.group(1)}"{circ_meta["effective"]}"', b, count=1)
            b = re.sub(r'("source":\s*)"[^"]*"', lambda mm: f'{mm.group(1)}"{circ_label(circ_meta)} — תחולת החוזר"', b, count=1)
            text = text[:s] + b + text[e:]
    for key, value, upd, source in updates:
        start, end = locate_block(text, key)
        if start is None:
            raise SystemExit(f"לא נמצא בלוק למפתח {key}")
        block = text[start:end]
        nb = block
        if values:
            nb, n = re.subn(r'("value":\s*)[^,\r\n]+', lambda mm: mm.group(1) + json_num(value), nb, count=1)
            if n != 1:
                raise SystemExit(f"לא נמצא value למפתח {key}")
            nb, n = re.subn(r'("updated":\s*)"[^"]*"', lambda mm: f'{mm.group(1)}"{upd}"', nb, count=1)
        if source:
            old = re.search(r'"source":\s*"((?:[^"\\]|\\.)*)"', nb)
            if old and old.group(1).startswith("http"):
                nb = set_field(nb, "source_also", json.loads('"' + old.group(1) + '"'))  # קישור ציבורי קודם נשמר
            nb = set_field(nb, "source", source)
            nb = set_field(nb, "source_type", "btl")
            if sfile:
                nb = set_field(nb, "source_file", sfile)
            else:  # אין PDF לחוזר הזה — לא להשאיר נתיב של חוזר קודם
                nb = re.sub(r'\n\s*"source_file":\s*"(?:[^"\\]|\\.)*",?', '', nb)
            nb = set_field(nb, "source_checked", today)
        text = text[:start] + nb + text[end:]
    json.loads(text)  # וידוא שהקובץ עדיין JSON תקין
    open(NII_PATH, "w", encoding="utf-8", newline="").write(text)


def roll_mapping(circ_path, circ):
    text = open(MAPPING_PATH, encoding="utf-8", newline="").read()
    text = re.sub(r'("baseline":\s*)"[^"]*"', lambda m: f'{m.group(1)}"{circ_path.name}"', text, count=1)
    spans = list(re.finditer(r'"columns": \[[^\]]*\]', text))
    if len(spans) != len(circ["tables"]):
        raise SystemExit("לא ניתן לגלגל את המיפוי: מספר שורות columns לא תואם למספר הטבלאות")
    for m, t in reversed(list(zip(spans, circ["tables"]))):
        new = '"columns": ' + json.dumps(t["columns"], ensure_ascii=False).replace('","', '", "')
        text = text[:m.start()] + new + text[m.end():]
    json.loads(text)
    open(MAPPING_PATH, "w", encoding="utf-8", newline="").write(text)


# ---------------------------------------------------------------- main
def print_report(rep, rows_out=None):
    if rows_out:
        print("\n=== ישן מול חדש (שורות ממופות) ===")
        print(f"{'שורה':<10}{'מפתח':<44}{'באתר':>10}{'שנה שעברה':>11}{'חדש':>10}{'שינוי':>9}")
        for ref, label, key, site, prev, new, pct in rows_out:
            p = f"{pct:+.2f}%" if pct is not None else ""
            mark = "" if site == new else " ←"
            print(f"{ref:<10}{key:<44}{fmt(site):>10}{fmt(prev) if prev is not None else '':>11}{fmt(new):>10}{p:>9}{mark}")
    if rep.infos:
        print("\n=== מידע ===")
        for s in rep.infos: print("  ℹ️ ", s)
    if rep.warnings:
        print(f"\n=== אזהרות ({len(rep.warnings)}) — לבדוק, לא עוצרות ===")
        for s in rep.warnings: print("  ⚠️ ", s)
    if rep.errors:
        print(f"\n=== שגיאות ({len(rep.errors)}) — עצירה ===")
        for s in rep.errors: print("  ❌", s)


def main(argv):
    if len(argv) < 1 or argv[0] not in ("check", "apply", "selftest", "sources"):
        print(__doc__); return 1
    cmd = argv[0]
    use_corr = "--no-corrections" not in argv
    # לבדיקות בלבד: --nii=<path> --dir=<circulars dir> (ברירת מחדל: הקבצים האמיתיים)
    global NII_PATH, CIRC_DIR, MAPPING_PATH
    for a in argv:
        if a.startswith("--nii="):
            NII_PATH = Path(a[6:])
        elif a.startswith("--dir="):
            CIRC_DIR = Path(a[6:]); MAPPING_PATH = CIRC_DIR / "circular-mapping.json"
    mapping = load_json(MAPPING_PATH)
    nii = load_json(NII_PATH)
    base_path = CIRC_DIR / mapping["baseline"]
    base = load_json(base_path)

    if cmd in ("selftest", "sources"):
        circ_path, circ, shift = base_path, base, 0
    else:
        args = [a for a in argv[1:] if not a.startswith("--")]
        if not args:
            print("חסר נתיב לקובץ תמלול החוזר"); return 1
        circ_path = Path(args[0])
        if not circ_path.is_absolute():
            circ_path = (CIRC_DIR / circ_path.name) if not circ_path.exists() else circ_path.resolve()
        circ = load_json(circ_path)
        shift = 1

    print(f"מיפוי: {MAPPING_PATH.name} | חוזר קודם (baseline): {base_path.name} | נבדק: {circ_path.name}")
    print(f"חוזר: מס' {circ['circular'].get('number')} מיום {circ['circular'].get('date')} — {circ['circular'].get('title')}")
    rep = Report()

    # 1. מבנה
    check_structure(mapping, circ, shift, rep)
    if rep.errors:
        print("\n❌ המבנה של החוזר החדש שונה מהחוזר הקודם. לא בוצעו בדיקות נוספות ולא נכתב דבר.")
        print("   אם השינוי אמיתי בחוזר (טבלה/שורה/עמודה חדשה או שהוסרה) — יש לעדכן את circular-mapping.json ידנית,")
        print("   ואם זו טעות תמלול — לתקן את קובץ התמלול. ראו README.md.")
        print_report(rep); return 2

    vals = current_values(circ, use_corr)
    # 2. כללים
    check_rules(mapping, vals, rep)
    aw_range = check_average_wage(mapping, vals, nii, rep)
    # 3. היסטוריה ושינויים
    if shift:
        check_history(base, circ, shift, rep, use_corr)
    updates, rows_out = build_updates(mapping, circ, vals, nii, rep, prev_col_check=bool(shift))
    if cmd in ("selftest", "sources"):
        for k, v, eff, src, _s in updates:
            if nii[k]["value"] != v:
                rep.warn(f"[{src}] {k}: באתר {fmt(nii[k]['value'])}, ב-baseline {fmt(v)}")
    unc = uncovered_keys(mapping, nii, base["circular"].get("effective"))
    if unc and shift:
        if "--list-uncovered" in argv:
            rep.info(f"{len(unc)} מפתחות עם updated={base['circular'].get('effective')} שהחוזר לא מכסה — לעדכן ממקור אחר:\n      " +
                     "\n      ".join(f"{v.get('id')} {k} = {fmt(v.get('value'))} — {v.get('label', '')}" for k, v in unc))
        else:
            rep.info(f"{len(unc)} מפתחות עם updated={base['circular'].get('effective')} שהחוזר לא מכסה (צריך לעדכן ממקורות אחרים). "
                     "הרשימה המלאה: --list-uncovered (וגם נשמרת ב-applied-*.json אחרי apply).")
    print_report(rep, rows_out)

    if rep.errors:
        print("\n❌ נמצאו שגיאות עקביות. לא נכתב דבר. טעות מוכחת בחוזר — לתקן בתמלול עם שדה correction (value + reason).")
        return 3
    if cmd == "sources":
        if not circ_file(circ["circular"]):
            print(f"\n⚠️  קובץ ה-PDF של החוזר ({circ['circular'].get('source_file')}) לא נמצא ב-{CIRC_DIR} — source_file לא ייכתב.")
        final, seen, skipped = [], set(), []
        for k, v, upd, ref, s in updates:
            if k in seen:
                continue
            seen.add(k)
            if nii[k]["value"] != v:
                skipped.append(f"{k} (באתר {fmt(nii[k]['value'])}, בחוזר {fmt(v)})")
                continue
            final.append((k, v, upd, s))
        aw = mapping.get("average_wage")
        if aw and aw_range and aw_range[0] <= nii[aw["key"]]["value"] <= aw_range[1]:
            final.append((aw["key"], nii[aw["key"]]["value"], None, aw_source(circ["circular"], mapping, aw_range)))
        write_nii(final, circ["circular"], values=False)
        print(f"\n✅ נכתב מקור ל-{len(final)} מפתחות.")
        if skipped:
            print("   לא נכתב (הערך באתר שונה מהחוזר — לבדוק ידנית): " + ", ".join(skipped))
        return 0
    if cmd != "apply":
        print("\n✅ הבדיקה עברה." + (" להחלה: python circular_update.py apply " + circ_path.name if cmd == "check" else ""))
        return 0

    # ---- apply
    todo = []
    aw = mapping.get("average_wage")
    if aw and aw_range:
        site = nii[aw["key"]]["value"]
        if aw_range[0] <= site <= aw_range[1]:
            updates.append((aw["key"], site, nii[aw["key"]].get("updated") or circ["circular"]["effective"], "שכר ממוצע משתמע",
                            aw_source(circ["circular"], mapping, aw_range)))
        else:
            if aw_range[0] == aw_range[1]:
                updates.append((aw["key"], aw_range[0], circ["circular"]["effective"], "שכר ממוצע משתמע",
                                aw_source(circ["circular"], mapping, aw_range)))
            else:
                msg = f"{aw['key']} ({fmt(site)}) מחוץ לטווח המשתמע {fmt(aw_range[0])}–{fmt(aw_range[1])} — לא עודכן אוטומטית; לעדכן ידנית לפי השכר הממוצע שפרסם הביטוח הלאומי."
                todo.append(msg)
                print(f"\n⚠️  {msg}")
    final, seen = [], set()
    for k, v, upd, src, s in updates:
        if k in seen:
            continue
        seen.add(k)
        final.append((k, v, upd, s))
    changed = [{"key": k, "id": nii[k].get("id"), "old": nii[k]["value"], "new": v}
               for k, v, upd, _s in final if nii[k]["value"] != v]
    if not circ_file(circ["circular"]):
        print(f"\n⚠️  קובץ ה-PDF של החוזר ({circ['circular'].get('source_file')}) לא נמצא ב-{CIRC_DIR} — source_file לא נכתב. "
              "לשים את ה-PDF בתיקייה ולהריץ: python circular_update.py sources")
    write_nii(final, circ["circular"])
    eff = circ["circular"]["effective"]
    applied_path = CIRC_DIR / f"applied-{eff}.json"
    with open(applied_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"circular": circ_path.name, "previous": base_path.name, "changes": changed,
                   "updated_keys": [k for k, _, _, _ in final],
                   "manual_todo": todo,
                   "not_covered_by_circular": [f"{v.get('id')} {k}" for k, v in unc]}, f, ensure_ascii=False, indent=2)
        f.write("\n")
    roll_mapping(circ_path, circ)
    print(f"\n✅ עודכנו {len(final)} מפתחות ב-nii-constants.json ({len(changed)} עם ערך חדש).")
    print(f"   רשימת השינויים: {applied_path}")
    print(f"   המיפוי גולגל: baseline = {circ_path.name}")
    print("   השלב הבא: python BTL/support_files/senior_rights/scripts/run_nii_pipeline.py")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
