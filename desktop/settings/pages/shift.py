"""Settings › Lab › Shift: where the shift comes from and how this computer shows it
(docs/shift.md, "On the desktop").

A section on the Lab page. The source: the session store's address and the company, saved
in ~/.config/bromigos/ghosts.toml (the file `bromigos ghosts` reads too), with Test. The
policies on this computer: the bar item and its unread count (~/.config/bromigos/shift.toml).
And on Settings › Notifications, the ghosts' quiet hours, finished work and digest, kept by
the store for your account (`bromigos shift notify`).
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
    g = ctx.group(page, "Shift", "What your company's ghosts are doing and asking, read from your session store.",
                  hint="The shift: each company's AI workers (ghosts) and their sessions, on the bar, in Peek, in "
                       "BRODEC and the console's SHIFT tab", key="shift")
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

    company = ctx.combo_row(g, "Company", "The company the bar's item and Peek count first. BRODEC shows every company",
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
    ctx.switch_row(g, "On the bar", "A small pill beside VECTOR: who needs you, who's working, what's unread",
                   active=pref["bar"], on_toggle=bar, key="bar",
                   hint="The bar's island. Click it for Peek: a ghost's question first, then faces by who moves "
                        "next; right-click for BRODEC. It stays hidden while no store is set up")
    ctx.switch_row(g, "Count unread on the bar", "A cyan count of sessions with news you haven't read",
                   active=pref["unread"], key="unread",
                   on_toggle=lambda v: (D.save_prefs({"unread": v}), ctx.run(["pkill", "-RTMIN+11", "waybar"])),
                   hint="Read state is this computer's: opening a session here marks it read here")
    ctx.row(g, "What ghosts may do", "Set per company in its business manifest (bromigos business), not here",
            hint="Standing orders, limits, accounts and reviewers belong to the company, so they're the same on "
                 "every device. This page only changes how this computer shows the shift", key="policies",
            buttons=[("Open in BRODEC", lambda: ctx.launch(["bromigos", "shift", "open"]),
                      "BRODEC's Command Center: every company's ghosts and sessions, their work and their proof")])
    if cfg["url"]:
        test()


def build_notices(ctx, page):
    """Settings › Notifications › Ghosts: quiet hours, finished work and the digest, kept by
    the session store for your account (so your phone and watch follow them too), per company."""
    g = ctx.group(page, "Ghosts", "When your ghosts' requests and results reach you. Kept on your lab's session store, "
                  "so your phone and watch follow the same hours.",
                  hint="The shift's notices: a ghost's request, work you asked for finishing, a failure, and the digest",
                  key="ghost-notices")
    if D is None or D.S is None:
        ctx.note(g, "The ghosts' notices need bromigos-lab, the session store's reader.", "warn",
                 hint="sudo pacman -S bromigos-lab")
        return
    if not D.store_config()["url"]:
        ctx.note(g, "No session store is set up yet: Settings › Lab › Shift sets its address.", "note")
        return
    wait = {"row": ctx.note(g, "Reading your notification settings…")}

    def save(slug, *flags, said):
        ctx.run(["bromigos", "shift", "notify", "set", slug, *flags], lambda *a: ctx.toast(said))

    def got(doc, err):
        g.remove(wait["row"])
        if not doc:
            ctx.note(g, f"The store didn't answer: {err or 'no answer'}. Sign in with bromigos login, then reopen "
                        "this page.", "warn")
            return
        zone = doc.get("zone") or "UTC"
        tenants = doc.get("tenants") or {}
        if not tenants and D.store_config()["company"]:
            tenants = {D.store_config()["company"]: {}}
        for slug, pref in sorted(tenants.items()):
            q = pref.get("quiet") or {}
            on = bool(q.get("from"))
            ctx.switch_row(g, f"{slug}: quiet hours", f"{q.get('from', '22:00')}–{q.get('to', '07:00')}, "
                           f"{q.get('tz') or zone}" if on else "Off", active=on, key=f"quiet-{slug}",
                           hint="During quiet hours nothing banners; it waits until they end. The lock screen only "
                                "ever says \"A shift needs you\"",
                           on_toggle=lambda v, slug=slug, q=q: save(slug, "--quiet", f"{q.get('from', '22:00')}-"
                                                                    f"{q.get('to', '07:00')}" if v else "off",
                                                                    said=f"Quiet hours {'on' if v else 'off'}"))
            ctx.entry_row(g, f"{slug}: quiet from–to", f"{q.get('from', '22:00')}-{q.get('to', '07:00')}",
                          placeholder="22:00-07:00", key=f"quiet-hours-{slug}",
                          hint=f"24-hour time, in this computer's time zone ({zone})",
                          on_apply=lambda t, slug=slug: save(slug, "--quiet", t.strip(), said="Saved quiet hours"))
            ctx.combo_row(g, f"{slug}: finished work", "What happens when work you asked for finishes",
                          options=[("notify", "Tell me"), ("digest", "In the digest"), ("off", "Don't tell me")],
                          current=pref.get("completions") or "notify", key=f"completions-{slug}",
                          hint="Requests and failures always reach you; this is only for results",
                          on_select=lambda v, slug=slug: save(slug, "--completions", v, said="Saved"))
            ctx.entry_row(g, f"{slug}: digest at", pref.get("digest_at") or "08:00", placeholder="08:00",
                          key=f"digest-{slug}", hint="When the day's digest comes, in 24-hour time",
                          on_apply=lambda t, slug=slug: save(slug, "--digest-at", t.strip(), said="Saved the digest's time"))
            ctx.switch_row(g, f"{slug}: requests in quiet hours", "A ghost's request may come through quiet hours",
                           active=bool(pref.get("critical_through_quiet")), key=f"requests-quiet-{slug}",
                           hint="Off: a request waits until morning like everything else. Nothing is approved while it "
                                "waits",
                           on_toggle=lambda v, slug=slug: save(slug, "--requests-in-quiet", "on" if v else "off",
                                                               said="Saved"))
    ctx.json(["bromigos", "shift", "notify", "--json"], got)


SECTIONS = [Section(page="lab", id="shift", title="Shift", build=build, order=30,
                   keywords=["shift", "ghosts", "sessions", "session store", "agents", "fleet", "peek"],
                   entries=[Entry("store", "Session store address", ["shift", "ghosts", "store", "url", "address"],
                                  "Shift"),
                            Entry("company", "The company on shift", ["shift", "company", "tenant", "business"],
                                  "Shift"),
                            Entry("bar", "The shift on the bar", ["shift", "bar", "waybar", "peek", "counts"], "Shift"),
                            Entry("unread", "Unread count on the bar", ["shift", "unread", "bar"], "Shift")]),
            Section(page="notifications", id="ghost-notices", title="Ghosts", build=build_notices, order=60,
                    keywords=["ghosts", "requests", "quiet hours", "digest", "shift", "do not disturb"],
                    entries=[Entry("ghost-notices", "Ghosts' notices: quiet hours and the digest",
                                   ["quiet hours", "digest", "requests", "ghosts", "shift"], "Ghosts")])]
