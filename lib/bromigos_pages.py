"""A company's pages in the terminal (docs/ghosts.md, "Pages"): `bromigos ghosts pages` and `bromigos ghosts page`.

Pages (Dossiers) live in your lab's session store: a page is widgets, each reading a source (the store's own numbers, or
the business's own admin reads) or written on it. These read them with your own sign-in, nothing else: the list of a
company's pages, pinned first; and one page's widgets as plain lines, each with its state and how old its reading is.
Read-only: nothing here changes a page.
"""

from __future__ import annotations

import bromigos_ghosts as G

MAX_ROWS = 5          # rows of a table, items of a list, bars shown per widget
MAX_NOTE_LINES = 4


def pages(store, slugs: list, q: str | None = None) -> list:
    """Every company's pages, pinned first then the newest: [(company, page)]. `q`: words of the title, the about line
    or the topics (the store's own search)."""
    out = []
    for slug in slugs:
        params = {"limit": 100, **({"q": q} if q else {})}
        try:
            doc = store.get(f"/v1/t/{G.q(slug)}/pages", params)
        except G.NotFound:
            raise G.NoCommandCenter("the session store has no pages yet (it's older than this bromigos).")
        for page in doc.get("pages") or []:
            if isinstance(page, dict) and page.get("page_id"):
                out.append((slug, page))
    out.sort(key=lambda cp: (not cp[1].get("pinned"), -(G.moment(cp[1].get("updated_at")) or 0)))
    return out


def live(store, slug: str, page_id: str) -> dict:
    return store.get(f"/v1/t/{G.q(slug)}/pages/{G.q(page_id)}/live", None, cached=False)


def render_list(rows: list, t: float, companies: int) -> str:
    if not rows:
        return "No pages yet."
    lines = []
    for slug, p in rows:
        when = G.moment(p.get("updated_at"))
        mark = "📌 " if p.get("pinned") else "   "
        who = f"{slug} · " if companies > 1 else ""
        about = f" · {G.clean(p.get('about'), 80)}" if p.get("about") else ""
        lines.append(f"{mark}{G.clean(p.get('title'), 80)}{about}  ({who}changed {G.ago(t - when) if when else 'some time ago'})")
    return "\n".join(lines)


def number(value, options: dict) -> str:
    """A widget's figure as the page shows it: cents drawn in dollars, a percent, a unit; "<3" as the source says it."""
    if value is None:
        return "–"
    if isinstance(value, str):
        return G.clean(value, 20)
    if isinstance(value, bool):
        return "yes" if value else "no"
    o = options or {}
    fmt = o.get("format") or "number"
    if fmt != "percent" and o.get("cents"):
        value = value / 100
    decimals = o.get("decimals")
    if fmt == "percent":
        text = f"{value * 100 if abs(value) <= 1 else value:.1f}%"
    elif fmt == "money":
        digits = decimals if isinstance(decimals, int) else (2 if abs(value) < 10 and value != int(value) else 0)
        sign = "-" if value < 0 else ""
        text = f"{sign}${abs(value):,.{digits}f}" if (o.get("currency") or "USD") == "USD" else f"{value:,.{digits}f} {G.clean(o.get('currency'), 3)}"
    elif fmt == "duration":
        h = value / 3600
        text = f"{h / 24:.1f} d" if h >= 24 else f"{h:.1f} h" if h >= 1 else f"{round(value / 60)} min"
    else:
        digits = decimals if isinstance(decimals, int) else 2
        text = f"{value:,.{digits}f}".rstrip("0").rstrip(".") if value != int(value) else f"{int(value):,}"
    unit = o.get("unit")
    return text + (f" {G.clean(unit, 12)}" if unit and fmt != "percent" else "")


def _body(w: dict) -> list:
    """What one widget shows, as lines (without its title)."""
    r, o = w.get("reading") or {}, w.get("options") or {}
    d = r.get("data") or {}
    kind = w.get("kind")
    if kind == "note":
        text = [G.clean(line, 120) for line in str(o.get("text") or "").splitlines() if line.strip()]
        return text[:MAX_NOTE_LINES] + (["…"] if len(text) > MAX_NOTE_LINES else [])
    if kind == "checklist":
        items = o.get("items") if not w.get("source") else d.get("items")
        return [f"[{'x' if i.get('done') else ' '}] {G.clean(i.get('text'), 100)}" for i in (items or [])[:MAX_ROWS * 2]]
    if kind == "decisions":
        return [f"- {G.clean(i.get('what'), 100)}" + (f" ({G.clean(i.get('who'), 40)})" if i.get("who") else "") for i in (o.get("items") or [])[:MAX_ROWS]]
    if kind == "html":
        return ["(an interactive part: open it on the desktop or the live view)"]
    if kind == "embed":
        return ["(another page: open it by its title)"]
    if not d:
        return []
    if kind == "number":
        line = number(d.get("value"), o)
        if d.get("delta") is not None and d.get("previous") is not None:
            sign = "+" if d["delta"] > 0 else "-" if d["delta"] < 0 else "±"
            line += f" ({sign}{number(abs(d['delta']), o)} from {number(d['previous'], o)})"
        return [line]
    if kind == "progress":
        target = d.get("target")
        line = number(d.get("value"), o) + (f" of {number(target, o)}" if target is not None else "")
        if d.get("fraction") is not None:
            line += f" ({round(d['fraction'] * 100)}%)"
        if d.get("agreed") is False:
            line += " · not agreed"
        return [line]
    if kind == "series":
        points = d.get("points") or []
        if not points:
            return []
        last = points[-1]
        names = d.get("names") or []
        values = ", ".join(f"{G.clean(n.split('.')[-1], 20)} {number(v, o)}" for n, v in zip(names, last.get("y") or []))
        return [f"latest {G.clean(last.get('x'), 20)}: {values} ({len(points)} points)"]
    if kind == "bars":
        bars = sorted(d.get("bars") or [], key=lambda b: -(b.get("value") or 0))
        return [f"{G.clean(b.get('label'), 40)}: {number(b.get('value'), o)}" for b in bars[:MAX_ROWS]]
    if kind == "table":
        cols, rows = d.get("columns") or o.get("columns") or [], d.get("rows") or o.get("rows") or []
        head = " | ".join(G.clean(str(c).split(".")[-1].replace("_", " "), 20) for c in cols)
        body = [" | ".join(number(v, o) if isinstance(v, (int, float, bool)) or v is None else G.clean(v, 30) for v in row) for row in rows[:MAX_ROWS]]
        return [head] + body + ([f"… {len(rows) - MAX_ROWS} more"] if len(rows) > MAX_ROWS else [])
    if kind == "list":
        return [G.clean(i.get("title"), 80) + (f" · {G.clean(i.get('state'), 30)}" if i.get("state") else "") for i in (d.get("items") or [])[:MAX_ROWS]]
    if kind == "board":
        return [f"{G.clean(l.get('name'), 30)}: {len(l.get('cards') or [])}" for l in (d.get("lanes") or o.get("lanes") or [])]
    if kind == "timeline":
        return [f"{G.clean(m.get('at'), 20)} {G.clean(m.get('title'), 80)}" for m in (d.get("moments") or [])[-MAX_ROWS:]]
    if kind == "email":
        return [f"{G.clean(c.get('subject'), 80)} · sent {number((c.get('numbers') or {}).get('sent'), {})}" for c in (d.get("cards") or [])[:MAX_ROWS]]
    return [f"({G.clean(kind, 20)}: open it on the desktop)"]


def render_page(doc: dict, t: float) -> str:
    """One page's widgets as plain lines: the title, its state and age, then what it shows; a widget that is not ok
    says why."""
    page = doc.get("page") or {}
    lines = [G.clean(page.get("title"), 100) + (f" · {G.clean(page.get('about'), 120)}" if page.get("about") else ""), ""]
    for w in doc.get("widgets") or []:
        r = w.get("reading") or {}
        state = r.get("state") or "ok"
        age = r.get("age_s")
        status = "" if not w.get("source") else (f"  [{state}" + (f", {G.age_words(age)} old" if isinstance(age, (int, float)) else "") + "]")
        lines.append(f"{G.clean(w.get('title'), 60)}{status}")
        if state not in ("ok", "waiting") and r.get("why"):
            lines.append(f"    {G.clean(r['why'], 160)}")
        for u in r.get("unavailable") or []:
            lines.append(f"    blank: {G.clean(u.get('reason'), 160)}")
        lines.extend(f"    {line}" for line in _body(w))
    return "\n".join(lines).rstrip()
