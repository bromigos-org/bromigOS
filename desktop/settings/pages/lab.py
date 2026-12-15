"""Lab: the homelab console in Settings (bromigos-homelab's `bromigos lab`; docs/homelab.md,
"The lab console"). The status summary (every card), the GPUs and models (unload what
ComfyUI holds), the model planner (the catalog's, when installed), recent jobs with their
results, the doctor's findings with their fixes, and where AI runs. Everything is read from
`bromigos lab … --json` without blocking the window; changing the lab itself is Phase 2.
"""
import importlib.util
import os

from gi.repository import Gtk

from bromigos_settings import Page
from bromigos_settings.registry import Entry

MARK = {"ok": "●", "warn": "▲", "crit": "✖", "unreachable": "?", "empty": "·", "unknown": "·", "fail": "✖",
        "skip": "·"}


def _find_button(ctx):
    """The Find my lab button: `bromigos lab connect --find` in a terminal, where it asks first."""
    return ("Find my lab…", lambda: ctx.terminal(["bromigos", "lab", "connect", "--find"]),
            "Find my lab, in a terminal: it says what it will read (devices that announce themselves, this "
            "computer's list of nearby devices, your Tailscale devices) and asks first. It checks only the devices "
            "it found, never an address range, and you pick what to add to homelab.toml")


def _link_group(ctx, page):
    """This computer as a lab on your Bromigos account, or a hosted lab: the welcome tour's Your
    lab step, opened on its own (docs/lab.md, "Link this computer to your account")."""
    g = ctx.group(page, "Your Bromigos lab", "Make this computer a lab on your Bromigos account, or get a hosted lab "
                                             "we run for you.",
                  hint="The welcome tour's Your lab step: three choices, then a code to approve on bromigos.org/link")
    ctx.row(g, "Link this computer, or get a hosted lab",
            "Opens the welcome tour on Your lab: approve it with a code on your phone or in a browser", key="link",
            hint="bromigos welcome --step lab. In a terminal, bromigos lab link does the same",
            buttons=[("Open…", lambda: ctx.launch(["bromigos", "welcome", "--step", "lab"]),
                      "Opens the welcome tour on its Your lab step, full screen. Skip there changes nothing")],
            advanced={"runs": "bromigos welcome --step lab"})


STUDIO_SETUP = ["bromigos", "lab", "apps", "add", "comfyui", "--json"]
STUDIO_FIX = ["bromigos", "lab", "studio", "apply", "--json"]
STUDIO_RESTART = ["bromigos", "lab", "apps", "restart", "comfyui", "--json"]
STUDIO_PAGE = "http://127.0.0.1:8188"


def studio_view(doc):
    """The Creation studio group's rows from `bromigos lab studio status --json` (or None when it
    didn't answer): [{title, subtitle, hint, buttons: [(label, action, hint)], runs}]. An action is
    setup, fix, restart or open; the page turns each into its command."""
    if not doc:
        return [{"title": "The studio didn't answer", "subtitle": "bromigos lab studio status says why, in a terminal",
                 "hint": "bromigos lab studio status", "buttons": [], "runs": "bromigos lab studio status"}]
    if not doc.get("installed"):
        return [{"title": "Not set up", "subtitle": "One choice sets up ComfyUI with the best open models that fit "
                                                    "this machine's graphics card",
                 "hint": "Downloads a few GB on a small card and about 80 GB on a 24 GB one, and checks every file. "
                         "Only models whose licence lets you sell what you make. It needs an NVIDIA or AMD card with "
                         "8 GB or more; the password prompt asks first.",
                 "buttons": [("Set up", "setup", "Sets up the Creation studio on this machine: bromigos lab apps add "
                                                 "comfyui, as a job the Activity panel follows")],
                 "runs": " ".join(STUDIO_SETUP[:-1])}]
    rows = []
    caps = doc.get("capabilities") or []
    ready = [c for c in caps if c.get("ready")]
    broken = [c for c in caps if c.get("workflow") and not c.get("ready")]
    if not doc.get("answers"):
        rows.append({"title": "✖  ComfyUI doesn't answer", "subtitle": "It may still be starting; Restart starts it again",
                     "hint": "bromigos lab apps logs comfyui says why",
                     "buttons": [("Restart", "restart", "Restarts the Creation studio's service")],
                     "runs": " ".join(STUDIO_RESTART[:-1])})
    if doc.get("locked") is False:
        rows.append({"title": "✖  Its page isn't locked",
                     "subtitle": "Fix starts ComfyUI again without its Manager, so nothing can be installed from the page",
                     "hint": "The page has no sign-in. " + "; ".join(doc.get("lock_problems") or []),
                     "buttons": [("Fix", "fix", "Locks the page again, as a job the Activity panel follows")],
                     "runs": " ".join(STUDIO_FIX[:-1])})
    if broken:
        n = len(doc.get("missing") or [])
        rows.append({"title": f"✖  {n} model file{'s' if n != 1 else ''} missing",
                     "subtitle": "Not ready: " + ", ".join(c["words"] for c in broken),
                     "hint": "Fix downloads them again and checks each one against its published checksum",
                     "buttons": [("Fix", "fix", "Fetches what's missing, checked, as a job the Activity panel follows")],
                     "runs": " ".join(STUDIO_FIX[:-1])})
    made = ", ".join(c["words"] for c in ready) or "nothing yet"
    version = f"ComfyUI {doc['comfyui_version']} · " if doc.get("comfyui_version") else ""
    rows.append({"title": ("●  Ready" if ready and not broken and doc.get("answers") and doc.get("locked") is not False
                           else "Makes"),
                 "subtitle": f"{version}makes {made}",
                 "hint": "\n".join(f"{c['words']}: {c['workflow'] or 'nothing fits this card yet'}" for c in caps),
                 "buttons": ([("Open", "open", "ComfyUI's own page, in your browser")] if doc.get("answers") else []) +
                            ([] if broken else [("Check again", "fix", "Fetches anything missing, and anything a "
                                                                       "better fit for this card")]),
                 "runs": "bromigos lab studio"})
    for c, prev in (doc.get("previous") or {}).items():
        rows.append({"title": f"Earlier model kept: {c}", "subtitle": f"{prev['workflow']}, for 14 days after an upgrade",
                     "hint": f"sudo bromigos lab studio rollback {c} puts it back", "buttons": [],
                     "runs": f"bromigos lab studio rollback {c}"})
    return rows


def _studio(ctx, page):
    """The Creation studio (docs/lab.md, "The Creation studio"): plain status, and Set up or Fix."""
    g = ctx.group(page, "Creation studio", "Pictures, edits, cutouts, video loops and 3D models on this machine's "
                                           "graphics card, at no cost per picture.",
                  hint="ComfyUI with the models that fit your card, picked from the lab's model catalog "
                       "(bromigos lab studio)", key="studio")
    wait = _waiting(g, "Looking at the studio…")
    rows = []

    def act(action):
        if action == "open":
            return ctx.open_url(STUDIO_PAGE)
        argv, said = {"setup": (STUDIO_SETUP, "Setting up the Creation studio: the Activity panel follows it"),
                      "fix": (STUDIO_FIX, "Fetching the studio's models: the Activity panel follows it"),
                      "restart": (STUDIO_RESTART, "Restarting the Creation studio")}[action]
        ctx.toast(said, timeout=6)
        ctx.json(argv, lambda doc, err: (ctx.toast("Done" if doc and doc.get("ok", True) else
                                                   f"Not done: {(err or 'no answer')[:160]}", timeout=8), refresh()))

    def shown(doc, err):
        for w in [wait] + rows:
            g.remove(w)
        rows.clear()
        for r in studio_view(doc):
            row = ctx.row(g, r["title"], r["subtitle"], hint=r["hint"],
                          buttons=[(label, (lambda a=a: act(a)), h) for label, a, h in r["buttons"]],
                          advanced={"runs": r["runs"]})
            rows.extend(w for w in (row, getattr(row, "_bromigos_details", None)) if w is not None)

    def refresh():
        ctx.json(["bromigos", "lab", "studio", "status", "--json"], shown)
    refresh()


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


def _doctor(ctx, gd, rows, shown=()):
    """Runs the doctor and fills its group; again after a Fix, showing that check's passing lines."""
    ctx.clear_group(gd, rows)
    wait = _waiting(gd, "Running the checks (up to a minute)…")
    rows.append(wait)

    def got(doc, err):
        ctx.clear_group(gd, rows)
        v = doctor_view(doc, shown)
        if v is None:
            rows.append(ctx.note(gd, f"bromigos lab doctor didn't answer: {err}", "warn"))
            return
        rows.append(ctx.row(gd, *v["summary"],
                            hint="Each finding below has its fix; the dashboard's Doctor tab lists the ok ones too"))
        for r in v["rows"]:
            buttons = [("Fix", lambda: _names_fix(ctx, gd, rows),
                        "Repairs this computer's lookups of the lab's names in one step (it asks for your "
                        "password once), then runs the doctor again")] if r["fix"] else []
            rows.append(ctx.row(gd, r["title"], r["subtitle"], hint=r["hint"], buttons=buttons,
                                advanced={"runs": NAMES_REPAIR} if r["fix"] else None))
    ctx.json(DOCTOR, got)


def _names_fix(ctx, gd, rows):
    """The doctor's Fix for the lab's names: the repair as root, then the doctor again."""
    if not os.access(LAB_BIN, os.X_OK):
        ctx.toast("The repair comes with bromigos-lab, which isn't installed here")
        return

    def done(doc, err):
        ctx.toast(((doc or {}).get("words") or f"Not repaired: {err or 'the password prompt was dismissed'}")[:200],
                  timeout=8)
        _doctor(ctx, gd, rows, shown=("names",))
    ctx.json(NAMES_FIX, done)


def _waiting(g, text):
    w = Gtk.Label(label=text, xalign=0)
    w.add_css_class("dim-label")
    g.add(w)
    return w


def _gib(b):
    return f"{(b or 0) / 2**30:.1f} GiB"


def _planner():
    """The model catalog's planner (`build_section(ctx, page)`: pages/_lab_models.py, a section
    the registry doesn't list as a page of its own; or lab_models.py), when it's installed next
    to this page; None otherwise."""
    here = os.path.dirname(os.path.abspath(__file__))
    p = next((os.path.join(here, f) for f in ("_lab_models.py", "lab_models.py")
              if os.path.isfile(os.path.join(here, f))), None)
    if not p:
        return None
    try:
        spec = importlib.util.spec_from_file_location("bromigos_settings_lab_models", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return getattr(mod, "build_section", None)
    except Exception:
        return None


def build(ctx):
    page = ctx.page()
    if not ctx.has_command("lab"):
        return _not_installed(ctx, page)

    # ---------------------------------------------------------------- status
    g = ctx.group(page, "The lab", "One line per part of your lab, as `bromigos lab status` reads it now.",
                  hint="The console's cards: each says its state and a summary; hover one for what it shows",
                  key="status")
    wait = _waiting(g, "Reading the lab (a few seconds)…")

    def status(doc, err):
        g.remove(wait)
        if not doc:
            ctx.note(g, f"bromigos lab status didn't answer: {err}", "warn")
            return
        if not doc.get("configured", True):
            ctx.row(g, "No homelab connected", "bromigos lab connect finds your services and writes homelab.toml",
                    hint="Opens a terminal. Find my lab looks in what this computer already knows; Connect… checks "
                         "the hosts you name. Both ask before writing",
                    buttons=[_find_button(ctx),
                             ("Connect…", lambda: ctx.terminal(["bromigos", "lab", "connect"]),
                              "bromigos lab connect, in a terminal")])
            return
        for c in doc.get("cards", []):
            bad = [i for i in c.get("items", []) if i.get("state") in ("warn", "crit")]
            extra = "\n".join(f"{MARK.get(i['state'])} {i.get('hint') or i.get('name')}" for i in bad[:6])
            ctx.row(g, f"{MARK.get(c['state'], '·')}  {c['title']}", c.get("summary") or "",
                    hint=(c.get("hint") or "") + (f"\n\n{extra}" if extra else ""))
    ctx.json(["bromigos", "lab", "status", "--json"], status)
    _link_group(ctx, page)
    box = Gtk.Box(spacing=8)
    box.append(ctx.button("Dashboard", lambda: ctx.terminal(["bromigos", "lab"], hold=False),
                          "bromigos lab: every card in full, live, with models, jobs and the doctor (a terminal)"))
    box.append(ctx.button("Lab deck", lambda: ctx.launch(["bromigos-live", "lab", "open"]),
                          "The rack as a hologram, lit by these readings (SUPER+SHIFT+H)"))
    g.set_header_suffix(box)

    # ---------------------------------------------------------------- the Creation studio
    _studio(ctx, page)

    # ---------------------------------------------------------------- media requests
    _media(ctx, page)

    # ---------------------------------------------------------------- GPUs and models
    gm = ctx.group(page, "GPUs and models", "What each GPU holds, and what each server has loaded.",
                   hint="bromigos lab models: installed and loaded where, with VRAM", key="models")
    wait_m = _waiting(gm, "Asking the servers…")

    def models(doc, err):
        gm.remove(wait_m)
        if not doc:
            ctx.note(gm, f"bromigos lab models didn't answer: {err}", "warn")
            return
        for x in doc.get("gpus", []):
            vram = f"{_gib(x.get('vram_used'))} of {_gib(x.get('vram_total'))}" if x.get("vram_total") else "unified memory"
            ctx.row(gm, f"{x.get('name')} · {x.get('host')}", f"{vram} · holds {', '.join(x.get('holds') or []) or '-'}",
                    hint=f"{x.get('name')} on {x.get('host')}: {x.get('temp_c') or 0:.0f} °C, {x.get('power_w') or 0:.0f} W"
                         + (f"; {x['group']}, tensor parallel" if x.get("group") else ""))
        for s in doc.get("servers", []):
            loaded = [m for m in s.get("models", []) if m.get("loaded")]
            files = sum(1 for m in s.get("models", []) if m.get("folder"))
            sub = ", ".join(m["name"] for m in loaded[:4]) or "nothing loaded"
            if files:
                sub += f" · {files} model files on disk"
            buttons = []
            if any("unload" in (m.get("can") or []) for m in s.get("models", [])) and s.get("kind") == "ComfyUI":
                src = s["source"]
                buttons.append(("Unload", lambda src=src: _unload(ctx, src),
                                "Asks ComfyUI to drop the models it holds (between jobs; the next job loads what "
                                "it needs)"))
            ctx.row(gm, f"{s.get('kind')} · {s.get('source')}", sub, buttons=buttons,
                    hint=(s.get("detail") or "") + "\n" + "\n".join(f"{m['name']}: {m.get('note') or ''}"
                                                                   for m in s.get("models", [])[:12] if not m.get("folder")))
    ctx.json(["bromigos", "lab", "models", "--json"], models)
    plan = _planner()
    if plan:
        try:
            plan(ctx, page)
        except Exception as e:
            ctx.note(ctx.group(page, "Model planner"), f"the model planner didn't load: {e}", "warn")

    # ---------------------------------------------------------------- jobs
    gj = ctx.group(page, "Recent jobs", "Lab GPU jobs, newest first; results in ~/Pictures/bromigos/lab/.",
                   hint="bromigos lab jobs: queued, waiting (and why), running, done", key="jobs")
    wait_j = _waiting(gj, "Reading the queue…")

    def jobs(doc, err):
        gj.remove(wait_j)
        if not doc:
            ctx.note(gj, f"bromigos lab jobs didn't answer: {err}", "warn")
            return
        js = doc.get("jobs") or []
        if not js:
            ctx.row(gj, "No jobs yet", "bromigos lab run image --prompt …, or n in the dashboard",
                    hint="A job runs on the lab's GPU when it has room; the voice service keeps its share")
        for j in js[:8]:
            what = j.get("preset") or j["kind"]
            outs = j.get("outputs") or []
            detail = j.get("why") if j["state"] in ("waiting", "failed", "cancelled") else (
                f"{int((j.get('progress') or 0) * 100)}% {j.get('progress_text') or ''}" if j["state"] == "running" else
                ", ".join(os.path.basename(o) for o in outs[:2]) or (j.get("prompt") or j.get("text") or ""))
            buttons = []
            if outs:
                buttons.append(("Open", lambda o=outs[0]: ctx.launch(["xdg-open", o]), f"Opens {outs[0]}"))
                buttons.append(("Folder", lambda o=outs[0]: ctx.launch(["xdg-open", os.path.dirname(o)]),
                                "Opens the folder it landed in"))
            if j["state"] in ("queued", "waiting", "running"):
                buttons.append(("Cancel", lambda i=j["id"]: _cancel(ctx, i), f"bromigos lab jobs cancel {j['id']}"))
            ctx.row(gj, f"{what} · {j['state']}", (detail or "")[:120], buttons=buttons,
                    hint=f"{j['id']} (by {j.get('by') or 'you'}): " + (j.get("why") or "") +
                         (f"\nResults: {', '.join(outs)}" if outs else ""))
        ctx.row(gj, f"The queue's service: {doc.get('service', '?')}", "bromigos-lab.service runs the jobs",
                hint="bromigos lab run starts it when it isn't running; `systemctl --user enable --now "
                     "bromigos-lab.service` keeps it up")
    ctx.json(["bromigos", "lab", "jobs", "list", "--json"], jobs)

    # ---------------------------------------------------------------- doctor
    gd = ctx.group(page, "Doctor", "Checks with fixes in plain words: DNS, certificates, GPUs, disks and NAS, "
                                   "backups, GitOps drift, tokens, targets.",
                   hint="bromigos lab doctor: it only reads. Fix on a line repairs this computer only, after your "
                        "password", key="doctor")
    _doctor(ctx, gd, [])

    # ---------------------------------------------------------------- targets
    gt = ctx.group(page, "Where AI runs", "The lab first; the cloud only where you listed it.",
                   hint="bromigos lab target (the same as bromigos target): per service, what it uses now",
                   key="targets")
    ctx.row(gt, "Creation targets", "each service's order and what answers", hint="The Creation targets page",
            activate=lambda: ctx.open_page("targets"))
    ctx.row(gt, "Connect services", "find your lab's services again and add them to homelab.toml", key="connect",
            hint="bromigos lab connect (= bromigos setup homelab), in a terminal; it never rewrites your edits",
            buttons=[_find_button(ctx),
                     ("Connect…", lambda: ctx.terminal(["bromigos", "lab", "connect"]), "bromigos lab connect")])
    return page


AUDIO = [("en ja", "English, with Japanese as a second track"), ("en", "English"), ("ja", "Japanese"),
         ("ja en", "Japanese, with English as a second track"), ("any", "Any language")]
SUBS = [("en", "English"), ("ja", "Japanese"), ("en ja", "English and Japanese"), ("es", "Spanish"), ("fr", "French"),
        ("de", "German")]


def _opts(base, cur):
    """base, plus the current value when it isn't one of them (set by hand or on the command line)."""
    return base if not cur or cur in [v for v, _ in base] else base + [(cur, cur.replace(" ", ", "))]


def _media(ctx, page):
    """Your languages for `bromigos lab media get`: [media] in homelab.toml, through `bromigos
    lab media language`. Sonarr and Radarr pick the matching profile; Bazarr fetches the
    subtitles."""
    g = ctx.group(page, "Media requests", "The languages `bromigos lab media get` and VECTOR ask your lab for.",
                  hint="Your [media] settings in homelab.toml: the audio you want (the first required, the rest welcome "
                       "as extra tracks), anime's own, and the subtitles Bazarr fetches", key="media")
    wait = _waiting(g, "Reading your languages…")

    def shown(doc, err):
        g.remove(wait)
        if not doc or doc.get("error"):
            ctx.note(g, f"bromigos lab media language didn't answer: {err or doc.get('error')}", "warn")
            return
        audio, anime, subs = " ".join(doc["audio"]), " ".join(doc["anime_audio"]), " ".join(doc["subtitles"])
        set_ = lambda verb, label: (lambda v: ctx.change(["bromigos", "lab", "media", "language", verb] + v.split()
                                                         + ["--json"], f"{label}: {v.replace(' ', ', ')}"))
        ctx.combo_row(g, "Audio", "the first language is required; a release with both tracks ranks first",
                      hint="Sonarr and Radarr use the profile that matches (Recyclarr's TRaSH profiles score the audio "
                           "languages): with English first, a release with no English track isn't grabbed",
                      options=_opts(AUDIO, audio), current=audio, on_select=set_("set", "Audio"), key="audio")
        ctx.combo_row(g, "Anime audio", "anime's own, when it differs (dub or the original with subtitles)",
                      hint="Anime goes to the TRaSH anime profile with this audio rule; 'Same as audio' follows the "
                           "row above", options=[("same", "Same as audio")] + _opts(AUDIO, anime if anime != audio
                                                                                    else None),
                      current="same" if anime == audio else anime, on_select=set_("anime", "Anime audio"),
                      key="anime_audio")
        ctx.switch_row(g, "Require the first audio language", "off: it's only preferred, other releases still count",
                       hint="On: a release without your first audio language is never grabbed",
                       active=doc.get("required", True),
                       on_toggle=lambda on: ctx.change(["bromigos", "lab", "media", "language", "required",
                                                        "yes" if on else "no", "--json"],
                                                       "Required" if on else "Preferred only"), key="required")
        ctx.combo_row(g, "Subtitles", "what Bazarr fetches for new and requested titles",
                      hint="Sets Bazarr's default language profile (made when it's missing)",
                      options=_opts(SUBS, subs), current=subs, on_select=set_("subtitles", "Subtitles"),
                      key="subtitles")
    ctx.json(["bromigos", "lab", "media", "language", "--json"], shown)


def _not_installed(ctx, page):
    """Without bromigos-homelab: what the page will show, each part a row the search can land on
    (greyed, saying why), the way to install and connect, and where AI runs (which works now)."""
    need = "needs bromigos-homelab (Connect your lab, below)"
    g = ctx.placeholder(page, "Lab", "The homelab console comes with bromigos-homelab; once it's installed, "
                                     "`bromigos lab connect` finds your services.",
                        hint="bromigos lab: status, models, jobs and the doctor for your homelab")
    for key, title, what in (("status", "The lab's status", "one line per part of your lab: nodes, GPUs, services, "
                                                            "apps, storage, alerts"),
                             ("models", "GPUs and models", "what each GPU holds and each server has loaded"),
                             ("jobs", "Recent jobs", "images, holograms and voice lines made on your lab's GPUs"),
                             ("doctor", "Doctor", "checks with fixes in plain words")):
        r = ctx.row(g, title, f"{what}: {need}", key=key,
                    hint=f"{title}: {what}. It appears here once bromigos-homelab is installed and your lab is "
                         "connected.")
        r.set_sensitive(False)
    _link_group(ctx, page)
    gc = ctx.group(page, "Connect your lab", "Install the homelab integrations, then let them find your services "
                                             "(Prometheus, Kubernetes, ComfyUI, the voice service, …).",
                   hint="bromigos-homelab, then bromigos setup homelab: it offers Find my lab first, else probes "
                        "the hosts you name, and asks before writing homelab.toml")
    ctx.row(gc, "Connect your lab", "sudo pacman -S bromigos-homelab, then bromigos setup homelab (in a terminal)",
            key="connect", hint="Opens a terminal: pacman asks for your password, then setup asks for your hosts",
            buttons=[("Install and connect…",
                      lambda: ctx.terminal(["sh", "-c", "sudo pacman -S --needed bromigos-homelab && "
                                                        "bromigos setup homelab"]),
                      "Installs bromigos-homelab and runs bromigos setup homelab, in a terminal")])
    gt = ctx.group(page, "Where AI runs", "This machine or the cloud until a lab is connected.",
                   hint="bromigos target: per service, what it uses now", key="targets")
    ctx.row(gt, "Creation targets", "each service's order and what answers", hint="The Creation targets page",
            activate=lambda: ctx.open_page("targets"))
    return page


def _unload(ctx, src):
    def done(ok, out, err):
        ctx.toast(("Unloading: " + (out.strip() or src)) if ok else f"Couldn't unload: {err.strip() or out.strip()}")
    ctx.run(["bromigos", "lab", "models", "unload", src], done)


def _cancel(ctx, jid):
    def done(ok, out, err):
        ctx.toast(f"{jid}: cancelling" if ok else f"Couldn't cancel: {err.strip()}")
    ctx.run(["bromigos", "lab", "jobs", "cancel", jid], done)


PAGE = Page(id="lab", title="Lab", icon="network-server-symbolic applications-science-symbolic", order=10,
            group="lab", summary="your homelab: status, models, jobs, doctor",
            intro="Your homelab at a glance: what each part is doing, what its GPUs hold, the work you sent it and "
                  "what needs fixing (bromigos lab).",
            docs="lab.md",
            keywords=["homelab", "gpu", "models", "jobs", "doctor", "comfyui", "voice", "argo", "lab"],
            entries=[Entry("status", "The lab's status", ["nodes", "gpus", "services", "alerts", "storage", "argo"],
                           "The lab"),
                     Entry("audio", "Media audio language", ["dub", "dual audio", "anime", "sonarr", "radarr", "language"],
                           "Media requests"),
                     Entry("subtitles", "Media subtitles", ["bazarr", "subs", "language"], "Media requests"),
                     Entry("studio", "Creation studio", ["comfyui", "images", "video", "3d", "models", "fix",
                                                         "pictures", "blender"], "Creation studio"),
                     Entry("models", "GPUs and models", ["vram", "unload", "comfyui", "ollama", "loaded"],
                           "GPUs and models"),
                     Entry("jobs", "Recent jobs", ["queue", "image", "hologram", "voice line", "results"],
                           "Recent jobs"),
                     Entry("doctor", "Doctor", ["checks", "certificates", "dns", "disk", "backups", "drift"],
                           "Doctor"),
                     Entry("link", "Link this computer or get a hosted lab",
                           ["hosted lab", "outpost", "safehouse", "stronghold", "bromigos.org/link", "link code",
                            "lab link", "welcome tour"], "Your Bromigos lab"),
                     Entry("targets", "Where AI runs", ["targets", "homelab", "cloud"], "Where AI runs"),
                     Entry("connect", "Connect services", ["setup homelab", "homelab.toml", "find my lab", "discover",
                                                            "scan"], "Where AI runs")],
            build=build)
