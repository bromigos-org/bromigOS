"""Drive the welcome tour's Your lab step as a person would, in a compositor of
test_welcome_host_this.py's own: find the "Host this" button, read it, press it, and print what the
window shows then, as one JSON line. The tour runs with --render, so it uses its recorded events:
nothing is linked, nothing runs as root, and no password window opens.

    python3 welcome_host_this_driver.py OUTDIR [self-hosted|hosted]
"""
import faulthandler
import importlib.machinery
import importlib.util
import json
import os
import sys

faulthandler.dump_traceback_later(60, exit=True)          # a hang says where, then ends

HERE = os.path.dirname(os.path.realpath(__file__))
BIN = os.path.join(HERE, "../bin/bromigos-welcome")
OUT, PICKED = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "self-hosted")

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib, Gtk  # noqa: E402

loader = importlib.machinery.SourceFileLoader("bromigos_welcome", BIN)
spec = importlib.util.spec_from_loader("bromigos_welcome", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)

seen = {}


def walk(w):
    yield w
    c = w.get_first_child()
    while c:
        yield from walk(c)
        c = c.get_next_sibling()


def labels(win):
    return [w.get_label() for w in walk(win) if isinstance(w, Gtk.Label) and w.get_label()]


def window():
    for w in Gtk.Window.list_toplevels():
        if hasattr(w, "lab_pick_view") and w.get_mapped():
            return w
    return None


def report():
    print(json.dumps(seen), flush=True)
    for w in Gtk.Window.list_toplevels():
        app = w.get_application() if hasattr(w, "get_application") else None
        if app:
            app.quit()
            break
    return False


def press(win, button):
    seen["before"] = {"view": getattr(win, "lab_view", None), "intent": getattr(win, "lab_intent", None)}
    button.emit("clicked")
    GLib.timeout_add(300, after, win)


def after(win):
    seen["after"] = {"view": getattr(win, "lab_view", None), "intent": getattr(win, "lab_intent", None),
                     "labels": labels(win),
                     "host_this_left": any(isinstance(w, Gtk.Button) and w.get_label() == "Host this" for w in walk(win))}
    return report()


def find():
    win = window()
    if not win or getattr(win, "lab_view", None) != "pick":
        return True                                        # not drawn yet: look again
    if PICKED != win.lab_intent:                           # the person picked the other tile first
        for w in walk(win):
            if isinstance(w, Gtk.ToggleButton) and any(
                    isinstance(x, Gtk.Label) and x.get_label() == ("Make this computer a lab" if PICKED == "self-hosted"
                                                                   else "Get a hosted lab") for x in walk(w)):
                w.set_active(True)
    seen["picked"] = win.lab_intent
    found = [w for w in walk(win) if isinstance(w, Gtk.Button) and w.get_label() == "Host this"]
    seen["found"] = len(found)
    if not found:
        return report()
    b = found[0]
    seen["mapped"] = b.get_mapped()
    seen["sensitive"] = b.is_sensitive()
    seen["tooltip"] = b.get_tooltip_text() or ""
    seen["pill"] = b.has_css_class("pill")
    # where it is: under the hosted tile, in the same column of the tiles' grid
    grid = b.get_parent()
    seen["in_grid"] = isinstance(grid, Gtk.Grid)
    if seen["in_grid"]:
        col = grid.query_child(b)[0]
        tile = grid.get_child_at(col, 0)
        seen["under"] = [x.get_label() for x in walk(tile) if isinstance(x, Gtk.Label) and x.get_label()][:1] \
            if tile else []
        seen["row"] = grid.query_child(b)[1]
    press(win, b)
    return False


os.environ["BROMIGOS_WELCOME_ONLY"] = "none-such"         # draw no pictures: the window stays on its step
GLib.timeout_add(100, find)
sys.exit(mod.main(["--render", OUT, "--step", "lab"]))
