"""The probe test_gui_cascade.py runs in a headless weston: the installer's sheets loaded as its
window loads them (gui.settings_css, then glass.css, then look.installer_css, through
look.window_css and a provider at the application's priority), a card, a button, the progress
bar and an off switch drawn with them, and what was drawn written out as JSON.

  python3 gui_cascade_probe.py settings|fallback COLORS.json SETTINGS_DIR OUT.json [hc]

hc: high contrast, as the window does it (look.window_colors, then the same sheets with hc).

settings: gui.settings_css imports bromigos_settings from SETTINGS_DIR, as from
/usr/lib/bromigos/settings on the medium. fallback: bromigos_settings can't be imported (an empty
SETTINGS_DIR and the module blocked, so an installed copy isn't picked up either).
"""
import json
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Graphene, Gtk  # noqa: E402

mode, colors, settings_dir, out = sys.argv[1:5]
hc = sys.argv[5:6] == ["hc"]
if mode == "fallback":
    sys.modules["bromigos_settings"] = None        # import fails, wherever a copy is installed

from bromigos_installer import gui, look  # noqa: E402
import bromigos_glass as glass  # noqa: E402


def read(win, wid):
    """The widget drawn on its own: its size and its pixels as (r, g, b, a) rows."""
    paint = Gtk.WidgetPaintable.new(wid)           # its whole box: padding and border too
    w, h = paint.get_intrinsic_width(), paint.get_intrinsic_height()
    snap = Gtk.Snapshot()
    paint.snapshot(snap, w, h)
    tex = win.get_renderer().render_texture(snap.to_node(), Graphene.Rect().init(0, 0, w, h))
    dl = Gdk.TextureDownloader.new(tex)
    dl.set_format(Gdk.MemoryFormat.R8G8B8A8)
    data, stride = dl.download_bytes()
    data = data.get_data()
    rows = [[list(data[y * stride + 4 * x:y * stride + 4 * x + 4]) for x in range(w)] for y in range(h)]
    return {"w": w, "h": h, "rows": rows}


def color(wid):
    """The text colour GTK computed for a widget, as #rrggbb."""
    rgba = wid.get_color()
    return "#" + "".join(f"{round(v * 255):02x}" for v in (rgba.red, rgba.green, rgba.blue))


def subtitle(row):
    """An Adw.ActionRow's subtitle label (its .subtitle child)."""
    todo = [row]
    while todo:
        w = todo.pop()
        if isinstance(w, Gtk.Label) and w.has_css_class("subtitle"):
            return w
        ch = w.get_first_child()
        while ch:
            todo.append(ch)
            ch = ch.get_next_sibling()
    raise LookupError("no subtitle in the row")


def main():
    c = look.window_colors(json.loads(open(colors).read()), hc)   # gui.Window.restyle's palette
    gui.SETTINGS = settings_dir
    settings = gui.settings_css(c)
    mod = sys.modules.get("bromigos_settings")
    style = sys.modules.get("bromigos_settings.style")
    report = {
        "mode": mode,
        "hc": hc,
        "colors": c,
        "settings_from": getattr(style, "__file__", None) if mod else None,
        "settings_is_fallback": settings == look.fallback_css(c),
        "ghostui_from": getattr(look.ghostui(), "__file__", None),
    }
    Gtk.init()
    Adw.init()
    prov = Gtk.CssProvider()
    prov.load_from_string(look.window_css(c, hc, settings, glass.css(c, hc)))
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    win = Gtk.Window(default_width=900, default_height=600)
    col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin_top=24, margin_start=24,
                  margin_end=24, halign=Gtk.Align.START)
    win.set_child(Gtk.ScrolledWindow(child=col))  # taller than the kiosk's screen is fine: each part is drawn on its own
    parts = {}
    parts["card"] = Gtk.Box(css_classes=["bi-card"], width_request=320, height_request=120)
    parts["choice"] = Gtk.Button(css_classes=["dg-card"], width_request=320, height_request=120)
    parts["button"] = Gtk.Button(label="Next", css_classes=["bi-big", "suggested-action"])
    parts["trough"] = Gtk.ProgressBar(fraction=0.0, width_request=320)
    parts["progress"] = Gtk.ProgressBar(fraction=1.0, width_request=320)
    holder = Gtk.Box(css_classes=["bi-card"])
    parts["switch"] = Gtk.Switch(active=False, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
    holder.append(parts["switch"])
    for k in ("card", "choice", "button", "trough", "progress"):
        col.append(parts[k])
    col.append(holder)
    text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["bi-card"])
    labels = {"intro": Gtk.Label(label="Intro", css_classes=["bi-intro"]),
              "muted": Gtk.Label(label="Muted", css_classes=["dg-muted"]),
              "card_text": Gtk.Label(label="Card text", css_classes=["dg-card-text"])}
    for w in labels.values():
        text.append(w)
    rows = Gtk.ListBox(css_classes=["boxed-list"])
    row = Adw.ActionRow(title="Title", subtitle="Helper text")
    rows.append(row)
    text.append(rows)
    col.append(text)
    loop = GLib.MainLoop()
    tries = [0]

    def done():
        tries[0] += 1
        if any(p.get_width() == 0 for p in parts.values()) and tries[0] < 50:
            return True
        report["parts"] = {k: read(win, p) for k, p in parts.items()}
        report["text"] = {k: color(w) for k, w in labels.items()}
        report["text"]["subtitle"] = color(subtitle(row))
        loop.quit()
        return False
    win.present()
    GLib.timeout_add(200, done)
    loop.run()
    with open(out, "w") as f:
        json.dump(report, f)


main()
