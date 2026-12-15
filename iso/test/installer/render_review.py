"""Three installer screens drawn offscreen for a before-and-after review: the desktop's
Welcome step, the desktop's Install step (its progress, half way) and bromigOS Server's
Welcome step. render-review.sh runs it, once per revision. The Install step's numbers are
made up, so its picture carries a "Sample data" chip.

It takes the window from whichever bromigos_installer is on PYTHONPATH and swaps gui.py's
render_all (every step, 48 pictures) for a plan of these three, so the same pictures come
from an older checkout too. The Install step is filled the way render_all fills it. The
network is always "not connected", the usual case on a USB stick: the real check
(common.online: nmcli, else a name lookup that can take four seconds) would make the Welcome
step's network row depend on the machine and on how fast it answers.

On the medium, the Welcome step's emblem takes its ring and flame from
/usr/share/plymouth/themes/bromigos. Here they come from the checkout being drawn
(BROMIGOS_REVIEW_SRC), from where bromigos-settings takes them: themes/wick/emblem/lock.
With --welcome-only, load the revision's Settings stylesheet as on the medium. Its CSS
variables need GTK 4.16 or newer, so on an older GTK it draws nothing and exits 1. The
three-screen review uses the fallback sheet.

    python3 render_review.py OUTDIR [--size 1280x800] [--welcome-only]
"""
import os
import sys

from bromigos_installer import common, gui

PLAN = ("desktop-welcome", "desktop-progress", "server-welcome")
SAMPLE = "Sample data for review: not a live install"


def sample_badge(win):
    """A chip above the Install step's status, so nobody reads the made-up 41 % and 52 % as a
    real install's. Only these pictures have it: the installer itself never shows it."""
    chip = gui.Gtk.Label(label=SAMPLE, halign=gui.Gtk.Align.START)
    chip.add_css_class("dg-chip")
    chip.add_css_class("warn")
    win.status.get_parent().prepend(chip)


def render_review(win, out, plan=PLAN):
    """Draw each requested screen to OUT/NAME.png, then quit."""
    os.makedirs(out, exist_ok=True)
    win.probe = gui.backend.probe()
    win._probed(win.probe)
    win.a.update(disk=win.probe["disks"][0]["path"], mode=None)
    todo = list(plan)

    def step():
        if not todo:
            win.get_application().quit()
            return False
        name = todo.pop(0)
        if name == "desktop-welcome":
            win.a.update(edition="desktop")
            win.show_step("welcome")
        elif name == "desktop-progress":
            win.a.update(edition="desktop")
            win.show_step("install")
            sample_badge(win)
            win._stage(41, "Copying bromigOS onto the disk (52%)")
            for t in ("Creating partitions: /dev/nvme0n1", "luks2 formatting mapper dev: /dev/mapper/root",
                      "Copying the live system: 52%"):
                win._line(t)
        elif name == "server-welcome":
            win.a.update(edition="server")    # the window restyles for the Server's edition
            win.show_step("welcome")
        gui.GLib.timeout_add(500, lambda: (gui.snapshot(win, os.path.join(out, f"{name}.png")),
                                           print(f"rendered {name}.png"), False)[-1])
        return True
    gui.GLib.timeout_add(1300, step)
    return False


def main(argv):
    if not argv or argv[0].startswith("-"):
        print(__doc__.strip().splitlines()[-1].strip(), file=sys.stderr)
        return 2
    gui.render_all = render_review
    common.online = lambda timeout=4: False     # one of the real check's answers, every time
    src = os.environ.get("BROMIGOS_REVIEW_SRC") or os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
    gui.ART = os.path.join(src, "themes/wick/emblem/lock")
    if "--welcome-only" in argv:
        gtk = (gui.Gtk.get_major_version(), gui.Gtk.get_minor_version())
        if gtk < (4, 16):
            # an older GTK ignores the sheet's CSS variables (--window-bg-color and the rest): a
            # picture unlike the medium's, which mustn't pass for a review render
            print(f"render_review: --welcome-only needs GTK 4.16 or newer, not {gtk[0]}.{gtk[1]}",
                  file=sys.stderr)
            return 1
        argv = [arg for arg in argv if arg != "--welcome-only"]
        gui.SETTINGS = os.path.join(src, "desktop/settings")
        gui.render_all = lambda win, out: render_review(win, out, ("desktop-welcome", "server-welcome"))
    return gui.main(["--render", *argv])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
