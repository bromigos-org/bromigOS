"""Settings › Lab › Shift: where the shift comes from and how this computer shows it
(docs/shift.md, "On the desktop").

A section on the Lab page. The source: the session store's address and the company, saved
in ~/.config/bromigos/ghosts.toml (the file `bromigos ghosts` reads too), with Test. The
policies on this computer: the bar item and its unread count (~/.config/bromigos/shift.toml).
What each company's ghosts may do on their own is set in its business manifest
(`bromigos business`), and this page says so instead of offering a switch it doesn't have.
"""
import os
import sys

from bromigos_settings.registry import Entry, Section

_HERE = os.path.dirname(os.path.realpath(__file__))
for _p in (os.path.join(_HERE, "..", "..", "lib"), "/usr/lib/bromigos/lib"):
    _p = os.path.normpath(_p)
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.append(_p)
try:
    import bromigos_shiftdesk as D
except Exception:                                       # noqa: BLE001 - shown as a note
    D = None


def build(ctx, page):
    g = ctx.group(page, "Shift", "What your company's ghosts are doing, read from your session store. Read-only.",
                  hint="The shift: each company's AI workers (ghosts) and their sessions, on the bar, in Peek, the "
                       "shift window and the console's SHIFT tab", key="shift")
    if D is None or D.S is None:
        ctx.note(g, "The shift needs bromigos-lab, the session store's reader.", "warn",
                 hint="sudo pacman -S bromigos-lab")
        return
    cfg = D.store_config()
    pref = D.prefs()
    result = {"row": None}

    def say(text, level="note"):
        if result["row"] is not None:
            g.remove(result["row"])
        result["row"] = ctx.note(g, text, level)

    def url_applied(text):
        try:
            D.save_store(url=text)
        except ValueError as e:
            say(str(e), "warn")
            return
        ctx.toast("Saved the session store's address" if text.strip() else "Removed the session store's address")
        test()
    ctx.entry_row(g, "Session store address", cfg["url"], on_apply=url_applied, key="store",
                  hint="Your lab's session store, such as https://sessions.example.com. bromigOS ships no default. "
                       "Saved in ~/.config/bromigos/ghosts.toml, which bromigos ghosts reads too")

    company = ctx.combo_row(g, "Company", "The company the shift opens on. The window can switch",
                            hint="Every row, link and count is inside one company. The list is the companies your "
                                 "account belongs to, as the store says",
                            options=[(cfg["company"] or "", cfg["company"] or "The first one")],
                            current=cfg["company"] or "",
                            on_select=lambda v: (D.save_store(company=v), ctx.toast(f"The shift opens on {v}")),
                            key="company")

    def tested(doc, err):
        if not doc:
            say(f"bromigos shift status didn't answer: {err}", "warn")
            return
        if doc.get("error"):
            say(doc["error"], "warn")
            return
        tenants = doc.get("tenants") or ([doc["tenant"]] if doc.get("tenant") else [])
        if tenants:
            company.set_options([(t, t) for t in tenants], doc.get("tenant"))
        say(f"Connected: {doc.get('tenant')} · {doc.get('headline')}", "ok")

    def test():
        say("Reading the session store…")
        ctx.json(["bromigos", "shift", "status", "--json", "--fresh"], tested)
    ctx.row(g, "Connection", "Reads the store once, with your bromigos login", key="test",
            hint="Asks the store who you are and what's on your company's shift. Nothing is written",
            buttons=[("Test", test, "Read the session store now"),
                     ("Sign in…", lambda: ctx.terminal(["bromigos", "login"]), "bromigos login, in a terminal")])

    def bar(v):
        D.save_prefs({"bar": v})
        ctx.run(["pkill", "-RTMIN+11", "waybar"])
    ctx.switch_row(g, "On the bar", "Needs you, working and unread counts beside VECTOR", active=pref["bar"],
                   on_toggle=bar, key="bar",
                   hint="The bar's shift item. Click it for Peek, the top finding; right-click for the window. "
                        "It stays hidden while no store is set up")
    ctx.switch_row(g, "Count unread on the bar", "A cyan count of sessions with news you haven't read",
                   active=pref["unread"], key="unread",
                   on_toggle=lambda v: (D.save_prefs({"unread": v}), ctx.run(["pkill", "-RTMIN+11", "waybar"])),
                   hint="Read state is this computer's: opening a session here marks it read here")
    ctx.row(g, "What ghosts may do", "Set per company in its business manifest (bromigos business), not here",
            hint="Standing orders, limits, accounts and reviewers belong to the company, so they're the same on "
                 "every device. This page only changes how this computer shows the shift", key="policies",
            buttons=[("Open the shift", lambda: ctx.launch(["bromigos", "shift", "open"]),
                      "The shift window: every session, its plan, events and transcript")])
    if cfg["url"]:
        test()


SECTION = Section(page="lab", id="shift", title="Shift", build=build, order=30,
                  keywords=["shift", "ghosts", "sessions", "session store", "agents", "fleet", "peek"],
                  entries=[Entry("store", "Session store address", ["shift", "ghosts", "store", "url", "address"],
                                 "Shift"),
                           Entry("company", "The company on shift", ["shift", "company", "tenant", "business"],
                                 "Shift"),
                           Entry("bar", "The shift on the bar", ["shift", "bar", "waybar", "peek", "counts"], "Shift"),
                           Entry("unread", "Unread count on the bar", ["shift", "unread", "bar"], "Shift")])
