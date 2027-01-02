"""The probe test_gui_ghost.py runs in a headless weston: the real graphical installer (gui.py, the
fake back end on a recorded disk), its Kind step and bromigOS Server's Run step shown the way a
person gets to them, the Ghost controls looked up in the window's widgets, switched by their own
toggles, and what the window showed and the answers held after each written out as JSON.

  python3 gui_ghost_probe.py OUT.json

Nothing here draws a picture or reaches the desktop: weston's socket is the test's own.
"""
import json
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

os.environ["BROMIGOS_INSTALLER_FAKE"] = "1"       # as gui.main does for --fake
from bromigos_installer import backend, common, gui, server  # noqa: E402

backend.FAKE = True
OUT = sys.argv[1]
report = {"desktop": {}, "server": {}, "errors": []}


def walk(w):
    yield w
    c = w.get_first_child()
    while c is not None:
        yield from walk(c)
        c = c.get_next_sibling()


def on_screen(w, win):
    """Shown to a person: mapped (it and every parent visible), with a size, inside the window."""
    if not w.get_mapped():
        return False
    ok, r = w.compute_bounds(win)
    return bool(ok and r.get_width() > 0 and r.get_height() > 0)


def labels(w):
    return [x.get_label() for x in walk(w) if isinstance(x, Gtk.Label)]


def ghost_rows(win):
    return [w for w in walk(win) if isinstance(w, Adw.SwitchRow) and w.get_title() == common.GHOST_OPTION]


def ghost_tiles(win, title):
    return [w for w in walk(win) if isinstance(w, Gtk.ToggleButton) and title in labels(w)]


def card(win, title):
    return next(w for w in walk(win) if isinstance(w, Gtk.ToggleButton) and (w.get_tooltip_text() or "").startswith(
        f"Install {title}:"))


def plan(a):
    """The server's package plan, as the installer hands it to the back end (test_server.py's way)."""
    return common.backend_answers(a, {"options": {}})["server"]["packages"]


def steps(win):
    d, s = report["desktop"], report["server"]
    ghost = next(x for x in server.presets()["services"] if x["id"] == "ghost")
    s["title"] = ghost["title"]
    roles = [r["id"] for r in server.roles()]

    def kind():
        win.a["edition"] = "desktop"
        win.show_step("edition")

    def kind_look():
        rows = ghost_rows(win)
        d["rows"] = len(rows)
        d["in_steps"] = "edition" in win.steps()
        if len(rows) != 1:
            return
        row = rows[0]
        d["on_screen"] = on_screen(row, win)
        d["active"] = row.get_active()
        row.set_active(False)                         # the person turns it off
        d["after_off"] = win.a["install_ghost"]
        row.set_active(True)
        d["after_on"] = win.a["install_ghost"]
        card(win, "bromigOS Server").set_active(True)  # the Server card: the switch goes
        d["server_card_hides"] = not row.get_visible() and not row.get_mapped()
        card(win, "bromigOS (desktop)").set_active(True)

    def kind_back():
        rows = ghost_rows(win)
        d["desktop_card_shows"] = len(rows) == 1 and rows[0].get_visible() and on_screen(rows[0], win)

    def run(role):
        def go():
            win.a.update(edition="server", disk="/dev/nvme0n1", mode="erase", user="admin", password="tester-pass",
                         password2="tester-pass", hostname="srv-1", locale="en_US", timezone="UTC", keyboard="us")
            server.set_roles(win.a, [role])
            server.srv(win.a).update(interface="enp3s0", unlock="passphrase")
            win.show_step("services")

        def look():
            tiles = ghost_tiles(win, ghost["title"])
            got = s.setdefault("roles", {})[role] = {"tiles": len(tiles), "step": win.step,
                                                     "in_steps": "services" in win.steps()}
            if len(tiles) != 1:
                return
            t = tiles[0]
            got["on_screen"] = on_screen(t, win)
            got["active"] = t.get_active()
            got["plan_before"] = "bromigos-ghost" in plan(win.a)
            t.set_active(True)                        # the person turns it on
            got["answer_on"] = server.srv(win.a)["services"].get("ghost")
            got["plan_on"] = "bromigos-ghost" in plan(win.a)
            t.set_active(False)
            got["answer_off"] = server.srv(win.a)["services"].get("ghost")
            got["plan_off"] = "bromigos-ghost" in plan(win.a)
        return [go, look]

    todo = [kind, kind_look, kind_back] + [f for r in roles for f in run(r)]

    def tick():
        if not todo:
            with open(OUT, "w") as f:
                json.dump(report, f)
            win.get_application().quit()
            return False
        f = todo.pop(0)
        try:
            f()
        except Exception as e:                        # said in the report, and the test fails on it
            report["errors"].append(f"{f.__name__}: {type(e).__name__}: {e}")
        return True

    GLib.timeout_add(400, tick)
    return False


class Probe(gui.App):
    def do_activate(self):
        super().do_activate()
        win = self.get_active_window()
        win.probe = backend.probe()
        win._probed(win.probe)
        GLib.timeout_add(600, steps, win)


sys.exit(Probe({"windowed": True, "size": (1280, 800)}).run([]))
