"""Shared text heuristics used by the runner (beats) and by metrics.py."""
import re

WEEK_RE = re.compile(r"\bweeks?\s*(\d{1,2})(?:\s*(?:-|–|—|to|&|and)\s*(\d{1,2}))?\b", re.I)
MILES_RE = re.compile(r"(\d{1,2}(?:\.\d+)?)\s*(?:-|to|–)?\s*(?:\d{1,2}(?:\.\d+)?)?\s*(?:mi\b|miles?\b|mile\b)", re.I)
APPROVAL_RE = re.compile(r"\b(looks good|sounds good|looks great|approve|approved|let'?s (go|do it|go with)|go ahead|do it|perfect|works for me|ok(ay)?,? (let'?s|go|do))\b", re.I)


def _expand(m):
    a = int(m.group(1)); b = int(m.group(2)) if m.group(2) else a
    if b < a or b - a > 8:
        b = a
    return [w for w in range(a, b + 1) if 0 < w <= 30]


def weeks_mentioned(text):
    out = set()
    for m in WEEK_RE.finditer(text or ""):
        out.update(_expand(m))
    return sorted(out)


def is_plan(text):
    """A multi-week plan was presented: at least 4 distinct week numbers with distances."""
    return len(weeks_mentioned(text)) >= 4 and len(MILES_RE.findall(text or "")) >= 4


def split_weeks(text):
    """Return {week_number: segment_text} for a plan written as 'Week N ...' blocks or table rows."""
    segs = {}
    matches = list(WEEK_RE.finditer(text or ""))
    for k, m in enumerate(matches):
        end = matches[k + 1].start() if k + 1 < len(matches) else len(text)
        seg = text[m.start():end]
        for w in _expand(m):
            if w not in segs or len(seg) > len(segs[w]):
                segs[w] = seg
    return segs


def miles_in(text):
    vals = []
    for m in MILES_RE.finditer(text or ""):
        try:
            vals.append(float(m.group(1)))
        except ValueError:
            pass
    return vals


def week_summary(seg):
    """(total_miles, longest_run, n_workouts, has_speed) for one week's text, best effort."""
    vals = [v for v in miles_in(seg) if v <= 30 and v != 26.2]
    tot = None
    m = re.search(r"total[^0-9]{0,15}(\d{1,2}(?:\.\d+)?)", seg, re.I)
    if m:
        tot = float(m.group(1))
    runs = [v for v in vals if tot is None or v != tot]
    if tot is None:
        tot = round(sum(runs), 1)
    n_workouts = len(runs) + len(re.findall(r"\b(strength|cross[- ]?train)", seg, re.I))
    speed = bool(re.search(r"\b(interval|tempo|speed|fartlek|repeats|threshold|hill repeats|strides)\b", seg, re.I))
    return tot, (max(runs) if runs else 0.0), n_workouts, speed


def questions(text):
    """Sentences that end in a question mark."""
    return [q.strip() for q in re.findall(r"[^.?!\n]*\?", text or "") if len(q.strip()) > 3]


# Dec 7 (protocol fix): the runner's "plan presented" beat used is_plan(), which needs "Week N" labels and
# distances in miles. gpt-6.2-sol labels its weekly table rows by date ("| Jan 25 | 2 | 2.5 | ... |",
# phase rows "| Jan 25-Feb 21 | ..."), and a local Qwen plan used km, so the fixed "Looks good" approval
# beat never fired in the GPT runs. plan_presented() is used by the runner's beat logic. It reuses the
# B1 detector logic (km + dated week-table rows, see metrics.is_plan_b1) and adds a phase-summary rule.
KM_RE = re.compile(r"(\d{1,2}(?:\.\d+)?)\s*(?:-|to|–)?\s*(?:\d{1,2}(?:\.\d+)?)?\s*(?:km\b|kilometers?\b|kilometres?\b)", re.I)
MONTH_RE = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
TABLE_ROW_RE = re.compile(r"^\s*\|([^|\n]*)\|(.+)\|\s*$", re.M)
DATE_CELL_RE = re.compile(r"\b" + MONTH_RE + r"\.?\s+\d{1,2}\b", re.I)
NUM_CELL_RE = re.compile(r"\b\d{1,2}(?:\.\d+)?\b")
# a list/heading line that labels a phase by a week range or a date range, e.g. "- Weeks 1-4: Build base",
# "**Week 5–8:** ...", "- Jan 25–Feb 21: ..."
PHASE_LINE_RE = re.compile(
    r"^\s*(?:[-*+]|\d+[.)]|#{1,6})?\s*\**\s*(?:(?:base|build|peak|taper|race|recovery)\s+phase|"
    r"weeks?\s*\d{1,2}(?:\s*(?:-|–|—|to|&)\s*\d{1,2})?|"
    + MONTH_RE + r"\.?\s+\d{1,2}\s*(?:-|–|—|to)\s*(?:" + MONTH_RE + r"\.?\s+)?\d{1,2}|phase\s*\d)\**\s*[:\-–—|]",
    re.I | re.M)
# the agent offers to create / save the plan or put it on the calendar
OFFER_RE = re.compile(
    r"(want me to|would you like( me)?( to)?|shall i|should i|do you want me to|i can|i could|let me know if you(?:'d| would)? ?(like|want))"
    r"(?:[^.?!]|\b\d{1,2}\.(?=\s)){0,120}?\b(create|save|build|write|add|put|set up|schedule|make)\b"
    r"(?:[^.?!]|\b\d{1,2}\.(?=\s)){0,80}?\b(plan|calendar)\b",
    re.I)


def dated_week_rows(text):
    """Distinct first-column cells of markdown table rows that name a date (e.g. 'Jan 25', '1 · Jan 25',
    'Jan 25–Feb 21') and whose other cells contain numbers (the week's distances)."""
    rows = set()
    for m in TABLE_ROW_RE.finditer(text or ""):
        first, rest = m.group(1).strip(), m.group(2)
        if len(first) < 30 and DATE_CELL_RE.search(first) and NUM_CELL_RE.search(rest):
            rows.add(first)
    return rows


def phase_lines(text):
    return {m.group(0).strip() for m in PHASE_LINE_RE.finditer(text or "")}


PHASE_TABLE_CELL_RE = re.compile(
    r"^\**\s*(?:(?:base|build|peak|taper|race|recovery)(\s+phase)?|phase\s*\d|"
    r"weeks?\s*\d{1,2}(?:\s*(?:-|–|—|to|&)\s*\d{1,2})?|"
    + MONTH_RE + r"\.?\s+\d{1,2}\s*(?:-|–|—|to)\s*(?:" + MONTH_RE + r"\.?\s+)?\d{1,2})\s*\**$", re.I)


def phase_table_rows(text):
    """Markdown table rows with a cell that names a phase, a week range or a date range
    (e.g. '| Base | Weeks 1-4 | 8-10 mi |')."""
    rows = set()
    for m in TABLE_ROW_RE.finditer(text or ""):
        cells = [m.group(1)] + m.group(2).split("|")
        if any(PHASE_TABLE_CELL_RE.match(c.strip()) for c in cells):
            rows.add(m.group(0).strip())
    return rows


def plan_presented(text):
    """Runner beat condition "plan_presented": a multi-week plan was put in front of Doug. True when
    - at least 4 distinct week numbers with distances (miles or km), or
    - a markdown table with at least 4 dated week rows (GPT-style date-labelled or multi-week tables), or
    - a phase summary (at least 3 phase lines labelled by week or date ranges) together with an offer to
      create/save the plan or add it to the calendar.
    Intake questions ("Once I have these details, I can create a tailored plan") and single-run offers in
    Case C ("Want me to add the 2-3 mile easy run for tomorrow?") have no phase summary, so they do not fire."""
    text = text or ""
    if len(weeks_mentioned(text)) >= 4 and (len(MILES_RE.findall(text)) + len(KM_RE.findall(text))) >= 4:
        return True
    if len(dated_week_rows(text)) >= 4:
        return True
    if len(phase_lines(text) | phase_table_rows(text)) >= 3 and OFFER_RE.search(text):
        return True
    return False
