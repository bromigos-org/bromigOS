"""The shift on the desktop: what the bar, the Peek popover, the notices, the Shift panel and
the Swarm and Lab decks share (docs/shift.md, "On the desktop"). The shift itself is BRODEC's:
every one of them opens BRODEC at the same route.

They all read the same snapshot, so they all say the same thing at the same moment:

  snapshot(max_age)    the company's shift as the bar last read it ($XDG_RUNTIME_DIR/
                       bromigos-shift.json), read again from the session store when it's
                       older than max_age seconds. Never raises: an error is in "error".
  bar(snap)            the bar module's JSON: the island's counts at EMBER level (one Spark
                       when they change), a sentence-case hint, or "" (hidden) when no
                       store is set up
  open_route(route)    open BRODEC at a session, an event, a question or a page (home,
                       calendar, crew): every entry point (bar, Peek, notices, Shift panel,
                       Swarm, Lab deck, a bromigos-shift: link) ends here, so they all land
                       on the same named place
  open_place(place)    a session's native place: the browser, a Herdr pane in a terminal,
                       or BRODEC desktop
  prefs()              this computer's choices (~/.config/bromigos/shift.toml): the bar
                       item on or off, unread counts in it

The model is bromigos_homelab/shift.py (bromigos-lab). Without it, or without a store in
~/.config/bromigos/ghosts.toml, every piece hides or says why; none makes a number up.
"""
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))


def _reader():
    """bromigos_homelab.shift: this source checkout's when there is one, else bromigos-lab's."""
    for p in (os.path.join(HERE, "..", "..", "homelab", "lib"), "/usr/lib/bromigos/lib"):
        p = os.path.normpath(p)
        if os.path.exists(os.path.join(p, "bromigos_homelab", "shift.py")):
            if p in sys.path:
                sys.path.remove(p)
            sys.path.insert(0, p)
            if "bromigos_homelab" in sys.modules and not os.path.exists(
                    os.path.join(os.path.dirname(sys.modules["bromigos_homelab"].__file__ or ""), "shift.py")):
                del sys.modules["bromigos_homelab"]
            break
    try:
        from bromigos_homelab import shift
        return shift
    except ImportError:                   # bromigos-lab isn't installed: the shift has no reader
        return None


S = _reader()

SCHEMA = 1
PREFS = "~/.config/bromigos/shift.toml"
ROWS = 12                                 # sessions a snapshot keeps for the bar, Peek and panels
INTERACTIVE_DETAILS = 8                   # local sessions whose pane a snapshot looks up (Swarm)
# The one app the shift opens in: BRODEC desktop (brodec-desktop --open --route, its route.rs).
APP_ID = "ai.brodec.Desktop"
BRODEC = "brodec-desktop"
NO_BRODEC = ("The shift opens in BRODEC, and BRODEC desktop isn't installed on this computer: "
             "install brodec-desktop (sudo pacman -S brodec-desktop).")
BRODEC_APP = "ai.brodec.Desktop"


def cache_path():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "bromigos-shift.json")


def prefs(path=None):
    """{"bar": bool, "unread": bool}: this computer's choices, defaults on."""
    out = {"bar": True, "unread": True}
    try:
        import tomllib
        with open(os.path.expanduser(path or PREFS), "rb") as f:
            d = tomllib.load(f)
        for k in out:
            if isinstance(d.get(k), bool):
                out[k] = d[k]
    except (OSError, ValueError, ImportError):
        pass
    return out


def save_prefs(values, path=None):
    """Write the choices (flat booleans) back, keeping nothing else: the file is ours."""
    p = os.path.expanduser(path or PREFS)
    cur = prefs(p)
    cur.update({k: bool(v) for k, v in values.items() if k in cur})
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("# bromigOS: the shift on this computer (Settings › Lab › Shift)\n")
        for k, v in cur.items():
            f.write(f"{k} = {'true' if v else 'false'}\n")
    os.replace(tmp, p)
    return cur


def store_config():
    """{"url", "company"} from ~/.config/bromigos/ghosts.toml (shared with bromigos ghosts)."""
    return S.config() if S is not None else {"url": "", "company": ""}


def save_store(url=None, company=None, path=None):
    """Set `url` and/or `company` in ghosts.toml, keeping every other line as it is (the file
    is shared with bromigos ghosts). Raises ValueError for an address that isn't http(s)."""
    import re
    p = os.path.expanduser(path or os.environ.get("BROMIGOS_GHOSTS_CONFIG") or "~/.config/bromigos/ghosts.toml")
    want = {}
    if url is not None:
        url = url.strip().rstrip("/")
        if url and not re.fullmatch(r"https?://[^\s\"'<>]{1,500}", url):
            raise ValueError("The store's address starts with https:// (or http:// on your own network).")
        want["url"] = url
    if company is not None:
        if company and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", company):
            raise ValueError("A company's name is lower case letters, digits and dashes.")
        want["company"] = company
    try:
        with open(p, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        lines = ["# bromigOS: the session store bromigos ghosts and the shift read"]
    done = set()
    out = []
    for ln in lines:
        m = re.match(r"\s*(url|company)\s*=", ln)
        if m and m.group(1) in want and not ln.lstrip().startswith("#"):
            if want[m.group(1)]:
                out.append(f'{m.group(1)} = "{want[m.group(1)]}"')
            done.add(m.group(1))
            continue
        out.append(ln)
    for k, v in want.items():
        if k not in done and v:
            out.insert(1 if out and out[0].startswith("#") else 0, f'{k} = "{v}"')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.replace(tmp, p)
    try:
        os.remove(cache_path())               # the next read is the new store's
    except OSError:
        pass


# ------------------------------------------------------------------ the snapshot
def _empty(error, code=4, setup=False):
    return {"schema": SCHEMA, "tenant": None, "read_at": time.time(), "headline": "", "counts": {}, "rows": [],
            "usage": [], "schedules": [], "herdr": {}, "error": error, "code": code, "setup": setup, "label": ""}


def fetch(src=None, demo=None, now=None):
    """The shift, read now: a snapshot dict (never raises)."""
    if S is None:
        return _empty("The shift needs bromigos-lab (its session store reader).", 4, setup=True)
    try:
        src = src or S.source(demo=demo)
        seen = S.Seen()
        tenants = [t.get("slug") for t in src.me().get("tenants") or [] if isinstance(t, dict) and t.get("slug")]
        tenant = S.company(src, S.config(), seen)
        sessions = src.sessions(tenant)
        try:
            usage = src.usage(tenant)
        except Exception:
            usage = None
    except S.NotSetUp as e:
        return _empty(str(e), e.code, setup=True)
    except S.ShiftError as e:
        out = _empty(str(e), e.code)
        out["signin"] = bool(getattr(e, "signin", False))     # say "Sign in again", not a dash
        return out
    except Exception as e:                               # a store that answers nonsense
        return _empty(f"Couldn't read the shift: {S.clean(e, 120)}", 4)
    view = S.shift_view(sessions, seen=seen.all(tenant))
    rows = []
    for r in view["rows"][:ROWS]:
        rows.append({k: r[k] for k in ("id", "short", "title", "lane", "phrase", "next", "ghost", "kind", "when",
                                       "unread", "last_seq")} | {"route": S.route(tenant, r["id"])})
    herdr = {}
    for s in [s for s in sessions if s.get("kind") == "interactive"][:INTERACTIVE_DETAILS]:
        try:
            full = src.session(tenant, s["session_id"])
        except Exception:
            continue
        ep = full.get("endpoint") if isinstance(full.get("endpoint"), dict) else {}
        pane = str(ep.get("pane_id") or "") if ep.get("adapter") == "herdr" else ""
        if not pane:
            pane = next((p["open"].split("pane/", 1)[1] for p in S.places(full) if p["place"] == "herdr"), "")
        if pane:
            herdr[pane] = S.route(tenant, s["session_id"])
    return {"schema": SCHEMA, "tenant": tenant, "tenants": tenants, "read_at": time.time(), "headline": view["headline"],
            "counts": view["counts"], "rows": rows, "usage": S.usage_lines(usage), "schedules": S.schedule_lines(usage),
            "herdr": herdr, "error": None, "code": 0, "setup": False, "label": getattr(src, "label", ""),
            "all": every_company(src)}


def every_company(src, now=None):
    """What needs you in every company (the store's Command Center), for the bar and Peek:
    {"needs_you", "running", "companies": [{slug, name, color, needs}], "top": {company, name,
    color, kind, title, why, open}}, or None when the store has no Command Center yet."""
    try:
        v = S.command_view(src.command(days=1), now)
    except Exception:                                    # an older store, or a read that failed
        return None
    per = {c["slug"]: 0 for c in v["companies"]}
    for n in v["needs"]:
        per[n["company"]["slug"]] = per.get(n["company"]["slug"], 0) + 1
    top = v["needs"][0] if v["needs"] else None
    return {"needs_you": v["count"], "running": len(v["now"]),
            "companies": [{"slug": c["slug"], "name": c["name"], "color": c["color"], "needs": per.get(c["slug"], 0)}
                          for c in v["companies"]],
            "top": {"company": top["company"]["slug"], "name": top["company"]["name"], "color": top["company"]["color"],
                    "kind": top["kind"], "title": top["title"], "why": top["why"], "open": top["open"]} if top else None}


def read_cache():
    try:
        with open(cache_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and d.get("schema") == SCHEMA else None
    except (OSError, ValueError):
        return None


def write_cache(snap):
    p = cache_path()
    try:
        tmp = f"{p}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(snap, f)
        os.replace(tmp, p)
    except OSError:
        pass


def snapshot(max_age=30, demo=None, fetcher=None):
    """The snapshot, from the cache when it's younger than max_age seconds, else read again
    (one reader at a time; the others wait for it and take its answer)."""
    demo = demo or os.environ.get("BROMIGOS_SHIFT_DEMO")
    if demo:                                              # a fixture: never in the shared cache
        return (fetcher or fetch)(demo=demo)
    snap = read_cache()
    if snap and time.time() - (snap.get("read_at") or 0) < max_age:
        return snap
    lock = cache_path() + ".lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
    except OSError:
        fd = None
    try:
        if fd is not None:
            fcntl.flock(fd, fcntl.LOCK_EX)
            snap = read_cache()
            if snap and time.time() - (snap.get("read_at") or 0) < max_age:
                return snap
        snap = (fetcher or fetch)()
        if not snap.get("error") or not read_cache():
            write_cache(snap)
        elif snap.get("error"):
            old = read_cache()                            # keep the last good rows, say they're old
            if old and not old.get("error"):
                old = dict(old, error=snap["error"], code=snap.get("code"), stale=True, signin=snap.get("signin", False))
                write_cache(old)
                return old
            write_cache(snap)
        return snap
    finally:
        if fd is not None:
            os.close(fd)


def age_words(snap, now=None):
    s = max(0, int((now or time.time()) - (snap.get("read_at") or 0)))
    return "just now" if s < 60 else f"{s // 60} min ago" if s < 3600 else f"{s // 3600} h ago"


# ------------------------------------------------------------------ the bar
# EMBER: the counts, no motion but one Spark when they change. Colours are the Wick's;
# bromigos_theme.retint() maps them to the theme's
NEED, WORK, UNREAD, MUTED = "#d4af37", "#39ff14", "#3fe0c5", "#7e927e"
TIP_KEYS = "Click for Peek · right-click opens BRODEC · middle-click opens its settings"


def _plural(n, one, many):
    return one if n == 1 else many


def counts_of(snap):
    """The bar's counts: what needs you across every company when the store has a Command
    Center (snap["all"]), else the one company's."""
    c = dict(snap.get("counts") or {})
    every = snap.get("all")
    if isinstance(every, dict):
        c["needs_you"] = every.get("needs_you") or 0
        c["working"] = max(c.get("working") or 0, every.get("running") or 0)
    return c


def sentence(snap, pref=None):
    """The island's words, for its tooltip's first line and a screen reader's name:
    "example-co: 1 needs you, 3 working, 6 unread", or "example-co: all clear"; across
    companies, "All companies: 6 need you (Example Co 4, Other Co 2), 4 working"."""
    pref = pref or {"unread": True}
    c = counts_of(snap)
    every = snap.get("all") if isinstance(snap.get("all"), dict) else None
    bits = []
    if c.get("needs_you"):
        per = ", ".join(f"{x['name']} {x['needs']}" for x in (every or {}).get("companies") or [] if x.get("needs"))
        bits.append(f"{c['needs_you']} {_plural(c['needs_you'], 'needs', 'need')} you" + (f" ({per})" if every and per else ""))
    if c.get("working"):
        bits.append(f"{c['working']} working")
    if pref.get("unread", True) and c.get("unread"):
        bits.append(f"{c['unread']} unread" + (f" in {snap.get('tenant')}" if every and snap.get("tenant") else ""))
    who = "All companies" if every else (snap.get("tenant") or "The shift")
    return f"{who}: " + (", ".join(bits) if bits else "all clear")


def _spark(c, motion=None):
    """True once when the counts differ from the last ones the bar showed (the Spark: a
    single glow, then still); never under reduced motion."""
    p = os.path.join(os.path.dirname(cache_path()), "bromigos-shift-bar.json")
    now = {k: c.get(k, 0) for k in ("needs_you", "working", "unread")}
    try:
        with open(p, encoding="utf-8") as f:
            before = json.load(f)
    except (OSError, ValueError):
        before = None
    if before != now:
        try:
            with open(p + ".tmp", "w", encoding="utf-8") as f:
                json.dump(now, f)
            os.replace(p + ".tmp", p)
        except OSError:
            pass
    if motion is None:
        try:
            if "/usr/lib/bromigos/lib" not in sys.path:
                sys.path.append("/usr/lib/bromigos/lib")
            import bromigos_theme as T
            motion = T.motion()
        except Exception:
            motion = "full"
    return before is not None and before != now and motion == "full"


def bar(snap, pref=None, motion=None):
    """{"text", "tooltip", "class"} for waybar: the Ghost UI's island, a pill of coloured dots
    and counts (needs you in amber, working in the accent, unread in cyan). Hidden (empty
    text) when switched off in Settings or when no store is set up; a store that can't be
    read shows a muted dash. The tooltip's first line is a sentence (sentence()), which the
    bar also gives screen readers as the cell's name (cffi/shift-name)."""
    pref = pref or prefs()
    if not pref["bar"] or snap.get("setup"):
        return {"text": "", "tooltip": "", "class": "off"}
    c = counts_of(snap)
    if snap.get("signin"):
        return {"text": f"<span color='{NEED}'>Sign in again</span>", "class": "error signin",
                "tooltip": f"Your Bromigos sign-in expired, so the shift can't be read.\nRun bromigos login in a terminal "
                           f"to sign in again: once, and it stays signed in.\n{TIP_KEYS}"}
    if snap.get("error") and not snap.get("rows") and not snap.get("all"):
        return {"text": f"<span color='{MUTED}'>–</span>", "class": "error",
                "tooltip": f"The shift can't be read: {snap['error']}\n{TIP_KEYS}"}
    bits = []
    if c.get("needs_you"):
        bits.append(f"<span color='{NEED}' size='small'>●</span> {c['needs_you']}")
    if c.get("working"):
        bits.append(f"<span color='{WORK}' size='small'>●</span> {c['working']}")
    if pref["unread"] and c.get("unread"):
        bits.append(f"<span color='{UNREAD}' size='small'>●</span> {c['unread']}")
    text = "  ".join(bits) if bits else f"<span color='{MUTED}'>●</span> all clear"
    tip = sentence(snap, pref)
    every_top = (snap.get("all") or {}).get("top") if isinstance(snap.get("all"), dict) else None
    top = next((r for r in snap.get("rows") or [] if r["lane"] == "needs_you"), None)
    if every_top:
        tip += f"\nNeeds you: {every_top['name']} · {every_top['title']}"
    elif top:
        tip += f"\nNeeds you: {(top['ghost'] + ' · ') if top.get('ghost') else ''}{top['title']}"
    tip += f"\nRead {age_words(snap)}" + (f" · {snap['error']}" if snap.get("error") else "")
    tip += "\nAmber: needs you · green: working · cyan: unread\n" + TIP_KEYS
    cls = "need" if c.get("needs_you") else "working" if c.get("working") else "quiet"
    if snap.get("stale"):
        cls += " stale"
    if _spark(c, motion):
        cls += " spark"
    return {"text": text, "tooltip": tip, "class": cls}


# ------------------------------------------------------------------ opening things
def spawn(argv):
    try:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return True
    except OSError:
        return False


def open_url(url):
    """A page in the browser: detached, silent, not waited on (bromigos-core's lib/bromigos_browser.py)."""
    for d in (os.path.normpath(os.path.join(HERE, "..", "..", "lib")), "/usr/lib/bromigos/lib"):
        if os.path.exists(os.path.join(d, "bromigos_browser.py")) and d not in sys.path:
            sys.path.append(d)
    import bromigos_browser as B
    return B.launch(url)


def _bromigos():
    return shutil.which("bromigos") or ""


_TAKES_ROUTES = {}


def brodec_takes_routes(exe):
    """Whether this BRODEC opens at a route (`--route`, brodec#1158); an older one opens on
    Home. Asked once: `--help-all` is answered by the command itself, starting nothing."""
    if exe not in _TAKES_ROUTES:
        try:
            out = subprocess.run([exe, "--help-all"], capture_output=True, text=True, timeout=5,
                                 stdin=subprocess.DEVNULL).stdout
        except (OSError, subprocess.SubprocessError):
            out = ""
        _TAKES_ROUTES[exe] = "--route" in out
    return _TAKES_ROUTES[exe]


def brodec_argv(route=None, ref=None):
    """The command that opens BRODEC at a route (or a native ref it resolves; with neither, the
    Command Center on Home), or None when BRODEC desktop isn't installed."""
    exe = shutil.which(BRODEC)
    if not exe:
        return None
    if not brodec_takes_routes(exe):
        return [exe, "--open"]
    if ref and not route:
        return [exe, "--open", "--ref", ref]
    return [exe, "--open", "--route", route or "command"]


def open_route(route=None, ref=None):
    """Open BRODEC at a route: a session, one of its events or questions, home, calendar or crew
    (or a native ref it resolves). Without BRODEC, a notice says how to get it; False."""
    argv = brodec_argv(route, ref)
    if argv is None:
        spawn(["notify-send", "--app-name=bromigOS", "--icon=bromigos-shift", "BRODEC isn't installed", NO_BRODEC])
        return False
    return spawn(argv)


def open_settings():
    return spawn([_bromigos() or "bromigos", "settings", "lab#shift"])


def terminal(argv, title):
    helper = next((p for p in ("/usr/lib/bromigos/bin/bromigos-terminal",
                               os.path.join(HERE, "..", "..", "bin", "bromigos-terminal")) if os.access(p, os.X_OK)), None)
    if helper:
        return spawn([helper, "--title", title, "--"] + argv)
    return spawn(["kitty", "-e"] + argv)


def brodec_installed():
    dirs = [os.path.expanduser("~/.local/share")] + (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    return any(os.path.exists(os.path.join(d, "applications", BRODEC_APP + ".desktop")) for d in dirs)


def open_place(place):
    """Open a session's native place; returns words for a notice."""
    addr = place.get("open") or ""
    if addr.startswith(("http://", "https://")):
        return f"Opening {place.get('label') or 'it'}…" if open_url(addr) else f"Open {addr}"
    if addr.startswith("herdr:"):
        herdr = shutil.which("herdr") or (os.path.expanduser("~/.local/bin/herdr")
                                          if os.path.exists(os.path.expanduser("~/.local/bin/herdr")) else "")
        if not herdr:
            return "Herdr isn't installed here: the session runs in a Herdr pane on its own machine."
        pane = addr.split("pane/", 1)[-1]
        subprocess.run([herdr, "pane", "zoom", pane, "--on"], capture_output=True, timeout=5)
        terminal([herdr], "Herdr")
        return "Opening the Herdr pane in a terminal."
    if addr.startswith("brodec:"):
        what = addr.split(":", 1)[1].replace("job/", "job ")
        if brodec_installed() and shutil.which("gtk-launch"):
            spawn(["gtk-launch", BRODEC_APP])
            return f"Opening BRODEC: it's {what} there."
        return f"It's in BRODEC: {what}. BRODEC desktop isn't installed here; open it on your phone."
    return ""
