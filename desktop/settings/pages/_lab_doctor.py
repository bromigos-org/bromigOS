"""Settings › Lab › Doctor: the lab doctor's findings (`bromigos lab doctor --json`), and Fix on a
failing check of the lab's names (private DNS), which runs the one-action repair and then the
doctor again (docs/settings.md, "Lab"). lab.py loads it; no GTK here, so its tests need no display.
The leading underscore keeps the page registry from loading it as a page of its own."""
import os

MARK = {"ok": "●", "warn": "▲", "crit": "✖", "unreachable": "?", "empty": "·", "unknown": "·", "fail": "✖",
        "skip": "·"}

DOCTOR = ["bromigos", "lab", "doctor", "--json"]
# the lab's names (private DNS) on this computer: the one-action repair the doctor names, run as root
# once through the password prompt (polkit), as Settings › Network's Fix does (network.py NAMES_FIX)
LAB_BIN = "/usr/lib/bromigos/bin/bromigos-lab"
NAMES_REPAIR = "bromigos lab network names --fix"
NAMES_FIX = ["pkexec", LAB_BIN, "network", "names", "--fix", "--json"]


def doctor_view(doc, shown=()):
    """The Doctor group from `bromigos lab doctor --json` (None when it didn't answer):
    {"summary": (title, subtitle), "rows": [{title, subtitle, hint, fix}]}. A row for each failing
    or to-look-at finding (at most 12), and, for a check in `shown` (the one a Fix just repaired),
    its passing findings too, so the doctor says the repair worked. `fix` is true on the first line
    whose own fix is the lab's names' one-action repair: one Fix runs it, whatever line it's on."""
    if not doc:
        return None
    s = doc.get("summary") or {}
    found = [f for f in doc.get("findings") or [] if isinstance(f, dict)]
    pick = [f for f in found if f.get("status") in ("fail", "warn")][:12]
    pick += [f for f in found if f.get("status") == "ok" and f.get("check") in shown]
    rows, offered = [], False
    for f in pick:
        fix = f.get("status") in ("fail", "warn") and NAMES_REPAIR in (f.get("fix") or "") and not offered
        offered = offered or fix
        if f.get("status") == "ok":
            sub = f.get("detail") or "passes"
        else:
            sub = f"{f.get('detail') or ''}\n→ " + ("Fix repairs it in one step (it asks for your password once)"
                                                    if fix else f.get("fix") or "")
        rows.append({"title": f"{MARK.get(f.get('status'), '·')}  {f.get('title') or f.get('id')}", "subtitle": sub,
                     "hint": f"{f.get('id')}: {f.get('fix') or f.get('detail')}", "fix": fix})
    return {"summary": (f"{s.get('ok', 0)} ok · {s.get('warn', 0)} to look at · {s.get('fail', 0)} failing",
                        f"{s.get('skip', 0)} skipped (nothing to check)"), "rows": rows}


def run(ctx, gd, rows, waiting, shown=()):
    """Runs the doctor and fills its group; again after a Fix, showing that check's passing lines.
    `waiting()` adds the "running the checks" line to the group and returns it."""
    ctx.clear_group(gd, rows)
    rows.append(waiting())

    def got(doc, err):
        ctx.clear_group(gd, rows)
        v = doctor_view(doc, shown)
        if v is None:
            rows.append(ctx.note(gd, f"bromigos lab doctor didn't answer: {err}", "warn"))
            return
        rows.append(ctx.row(gd, *v["summary"],
                            hint="Each finding below has its fix; the dashboard's Doctor tab lists the ok ones too"))
        for r in v["rows"]:
            buttons = [("Fix", lambda: _names_fix(ctx, gd, rows, waiting),
                        "Repairs this computer's lookups of the lab's names in one step (it asks for your "
                        "password once), then runs the doctor again")] if r["fix"] else []
            rows.append(ctx.row(gd, r["title"], r["subtitle"], hint=r["hint"], buttons=buttons,
                                advanced={"runs": NAMES_REPAIR} if r["fix"] else None))
    ctx.json(DOCTOR, got)


def _names_fix(ctx, gd, rows, waiting):
    """The doctor's Fix for the lab's names: the repair as root, then the doctor again."""
    if not os.access(LAB_BIN, os.X_OK):
        ctx.toast("The repair comes with bromigos-lab, which isn't installed here")
        return

    def done(doc, err):
        ctx.toast(((doc or {}).get("words") or f"Not repaired: {err or 'the password prompt was dismissed'}")[:200],
                  timeout=8)
        run(ctx, gd, rows, waiting, shown=("names",))
    ctx.json(NAMES_FIX, done)
