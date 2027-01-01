"""GHOST: ghost, the coding agent (the bromigos-ghost package), on the desktop.

It says whether ghost is installed and which version, read from the package's own
package.json, and lists your recent projects (lib/bromigos_projects.py: the WORKBENCH
panel's list, and Start ghost's). A click on a project starts ghost there, the same way the
menu's LAUNCH › Start ghost does: `bromigos-ghost-start FOLDER`, which runs `bromigos code`
in your terminal (docs/menu.md, "Start ghost"). OTHER FOLDER opens Start ghost's folder
picker. Without ghost the panel says so, and INSTALL runs `sudo pacman -S bromigos-ghost`
in your terminal, which asks before it installs anything.

ghost is looked for where `bromigos code` looks (core/crates/bromigos/src/main.rs,
`ghost_bins`): `ghost` on PATH, then the package's harness, $BROMIGOS_GHOST_HARNESS or
/usr/lib/ghost-shift/harness/bin/ghost.mjs. Read every minute while the panel is on screen.
Demo pictures draw made-up projects, never your folders.
"""
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.append(os.path.dirname(os.path.realpath(__file__)))   # after the standard library
import _kit as K  # noqa: E402

import draw as D  # noqa: E402

HARNESS = "/usr/lib/ghost-shift/harness/bin/ghost.mjs"     # packaging/bromigos-ghost/PKGBUILD
INSTALL = ["sudo", "pacman", "-S", "bromigos-ghost"]
PROJECTS, FOLDERS = 8, 4


# ------------------------------------------------------------------ the data
def _runnable(p):
    return os.path.isfile(p) and os.access(p, os.X_OK)


def find_ghost():
    """The ghost `bromigos code` would start first, or None: `ghost` on PATH, then the
    package's harness (or $BROMIGOS_GHOST_HARNESS)."""
    on_path = shutil.which("ghost")
    if on_path:
        return on_path
    harness = os.environ.get("BROMIGOS_GHOST_HARNESS") or HARNESS
    return harness if _runnable(harness) else None


def version(ghost):
    """ghost's version from its package's package.json (the harness's folder, above bin/),
    or None when it can't be read: never a guess."""
    if not ghost:
        return None
    d = os.path.dirname(os.path.realpath(ghost))
    for pj in (os.path.join(d, "..", "package.json"), os.path.join(d, "package.json")):
        try:
            with open(pj) as f:
                doc = json.load(f)
        except (OSError, ValueError):
            continue
        v = doc.get("version") if isinstance(doc, dict) else None
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def folders():
    """[{path, name, t}]: your recent Git projects, newest first, then the folders you visit
    most (zoxide); t is the project's last local activity, None for a folder."""
    import bromigos_projects as PR             # lib/, on the path with draw
    repos = PR.recent(PROJECTS)
    out = [{"path": p, "name": os.path.basename(p) or p, "t": PR.activity(p)} for p in repos]
    out += [{"path": p, "name": os.path.basename(p) or p, "t": None} for _s, p in PR.visited(FOLDERS, skip=set(repos))]
    return out


def read():
    ghost = find_ghost()
    return {"ghost": ghost, "version": version(ghost), "folders": folders() if ghost else []}


def pick_folder():
    """A folder chosen in GTK's folder chooser (the panels are a GTK process), or None when
    it was cancelled or GTK can't open it. Start ghost's own picker needs bromigos-desktop."""
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        dlg = Gtk.FileChooserDialog(title="Start ghost in…", action=Gtk.FileChooserAction.SELECT_FOLDER)
    except (ImportError, ValueError, RuntimeError) as e:
        print(f"ghost panel: no folder chooser: {e}", file=sys.stderr)
        return None
    dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Start ghost", Gtk.ResponseType.OK)
    dlg.set_current_folder(os.path.expanduser("~"))
    try:
        return dlg.get_filename() if dlg.run() == Gtk.ResponseType.OK else None
    finally:
        dlg.destroy()


def start(folder):
    """ghost in `folder`, in your terminal: Start ghost's own command (bromigos-desktop;
    no folder: its picker), else `bromigos code` in a terminal opened there (no folder:
    GTK's folder chooser first; cancelled, nothing starts)."""
    if shutil.which("bromigos-ghost-start"):
        argv, cwd = ["bromigos-ghost-start"] + ([folder] if folder else []), None
    else:
        folder = folder or pick_folder()
        if not folder:
            return False
        argv, cwd = ["bromigos", "terminal", "--keep", "--", "bromigos", "code"], folder
    try:
        subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        print(f"ghost panel: couldn't start ghost: {e}", file=sys.stderr)
        return False
    return True


def install():
    K.terminal(INSTALL, title="Install ghost")


DEMO = {"ghost": "/usr/bin/ghost", "version": "0.1.39", "folders": [
    {"path": os.path.expanduser("~/github.com/acme/app"), "name": "app", "t": time.time() - 12 * 60},
    {"path": os.path.expanduser("~/github.com/acme/site"), "name": "site", "t": time.time() - 5 * 3600},
    {"path": os.path.expanduser("~/.dotfiles"), "name": ".dotfiles", "t": time.time() - 2 * 86400},
    {"path": os.path.expanduser("~/notes"), "name": "notes", "t": None}]}


# ------------------------------------------------------------------ the panel
class GhostPanel(K.KitPanel):
    name, title = "ghost", "GHOST"
    description = "ghost, the coding agent: whether it's installed, its version, and your recent projects to start it in"
    category, reads = "notes", "where ghost is installed, and your Git repositories and zoxide, every minute while shown"
    width, height = 470, 280
    interval = 5.0
    sizes = {
        "compact": ((240, 100), (460, 200), (300, 130)),
        "standard": ((360, 210), (700, 440), (470, 280)),
        "tall": ((360, 450), (700, 1100), (470, 560)),
    }
    default_size = "standard"
    settings = []
    ROW = 26

    def __init__(self, cfg=None, wake=None):
        super().__init__(cfg, wake)
        self.demo = DEMO if K.demo() else None
        self.poll = None if self.demo else self.poller(read, every=60, name="ghost")

    def snap(self):
        if self.demo is not None:
            return self.demo
        return self.poll.data if self.poll else None

    def refresh(self):
        if self.poll:
            self.poll.kick()

    @staticmethod
    def _when(t):
        a = K.ago(t)
        return "just now" if a == "now" else f"{a} ago"

    @staticmethod
    def _short(p):
        return K.home_path(p) if p != os.path.expanduser("~") else "~"

    def draw(self, cr, w, h):
        cls = self.size_class(w, h)
        s = self.snap()
        ghost = (s or {}).get("ghost")
        right = None
        if s is not None:
            right = (f"V{s['version']}" if s.get("version") else "INSTALLED") if ghost else "NOT INSTALLED"
        top = D.frame(cr, w, h, self.title, right, "phosphor" if ghost else "amber")
        self.region(0, 0, w, 34, "ghost, the coding agent (bromigos-ghost): "
                    + ((f"version {s['version']}, " if s.get("version") else "installed, ") + f"at {self._short(ghost)}"
                       if ghost else "not installed" if s is not None else "looking for it")
                    + ". Checked every minute while this panel is on screen. Click to check now", self.refresh)
        x0, x1 = 16, w - 16
        if s is None:
            if self.poll and self.poll.error:
                self.empty(cr, w, h, top, "COULDN'T LOOK", self.poll.error,
                           button=("Try again", "Look for ghost and your projects again", self.refresh))
            else:
                self.empty(cr, w, h, top, "LOOKING…", "Looking for ghost and your recent projects.", color="static")
            return
        if not ghost:
            self.empty(cr, w, h, top, "GHOST ISN'T INSTALLED",
                       "Install it with `sudo pacman -S bromigos-ghost`, then connect it to your models with `ghost setup`.",
                       tip="ghost, the coding agent, isn't installed: neither `ghost` on PATH nor its package's harness "
                       "was found", button=("Install", "Run `sudo pacman -S bromigos-ghost` in a terminal. It asks before "
                                            "it installs anything", install))
            return
        if cls == "compact":
            D.label(cr, x0, top + 4, "READY TO CODE", "phosphor", size=13)
            self.region(x0, top, x1 - x0, 24, "ghost is installed. START picks a folder and starts it there")
            self.button(cr, x0, h - 30, "Start", "Pick a folder (your recent projects first), then start ghost there in "
                        "your terminal", lambda: start(None), on=True)
            first = (s.get("folders") or [None])[0]
            if first:
                lab = f"Last: {first['name']}"
                D.text(cr, x1, h - 27, lab, 11, "soft", "medium", align="right", width=x1 - x0 - 90)
                self.region(x1 - min(x1 - x0 - 90, D.layout(cr, lab, 11).get_pixel_size()[0]), h - 30,
                            min(x1 - x0 - 90, D.layout(cr, lab, 11).get_pixel_size()[0]), 20,
                            f"Start ghost in {self._short(first['path'])}, your last project",
                            lambda p=first["path"]: start(p))
            return
        y = top
        D.label(cr, x0, y + 2, "START GHOST IN", "phosphor", size=10)
        D.rule(cr, x0 + D.layout(cr, "START GHOST IN", 10, "semibold", 0.18).get_pixel_size()[0] + 10, y + 9, x1, "dim", 0.35)
        self.region(x0, y, x1 - x0, 18, "Your recent Git projects, then the folders you visit most (zoxide), as in "
                    "WORKBENCH and Start ghost")
        y += 22
        foot = h - 34
        rows = s.get("folders") or []
        if not rows:
            D.text(cr, x0, y, "No recent projects yet.", 11, "static", "regular")
            self.region(x0, y - 2, x1 - x0, 20, "No Git projects in the usual places (~/github.com/*/*, ~/Repos/*, ~/*) "
                        "and no folders in zoxide yet. OTHER FOLDER starts ghost anywhere")
        for f in rows:
            if y + self.ROW > foot:
                break
            bw = max(34, D.layout(cr, "START", 10, "semibold", 0.08).get_pixel_size()[0] + 16)
            self.button(cr, x1 - bw, y + 2, "Start", f"Start ghost in {self._short(f['path'])}, in your terminal",
                        lambda p=f["path"]: start(p))
            name_w = x1 - bw - 8 - x0
            D.text(cr, x0, y + 1, f["name"], 12, "soft", "semibold", width=name_w * 0.55)
            nw = min(name_w * 0.55, D.layout(cr, f["name"], 12, "semibold").get_pixel_size()[0])
            meta = self._short(f["path"]) + (f" · {self._when(f['t'])}" if f.get("t") else "")
            D.text(cr, x0 + nw + 8, y + 3, meta, 10, "static", "regular", width=max(0, name_w - nw - 8))
            when = (f", last worked on {self._when(f['t'])}" if f.get("t") else ", a folder you visit often")
            self.region(x0, y, name_w, self.ROW - 2, f"{self._short(f['path'])}{when}. Click to start ghost there",
                        lambda p=f["path"]: start(p))
            y += self.ROW
        bx = x0
        bx += self.button(cr, bx, foot + 8, "Other folder", "Pick or type another folder, then start ghost there "
                          "(Start ghost, as Super+Enter does)", lambda: start(None)) + 8
        self.button(cr, bx, foot + 8, "Home", "Start ghost in your home folder", lambda: start(os.path.expanduser("~")))


PANEL = GhostPanel
LAYOUT = {"visible": False}
