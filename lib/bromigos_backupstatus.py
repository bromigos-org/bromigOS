"""A backup's status as a desktop card: the words for each state, and the GTK card that shows them.

The backup feature's name and its status are props, given by whoever shows the card. Nothing
here names the feature or reads a service: the service and the name it will carry are
separate work (issue #878). The card has the shape of the welcome tour's health cards
(lib/bromigos_firstlook.py), so it reads and looks like them:

    c = card(name, status)        {"id": "backup", "title", "state", "word", "line", "command"}
    box = widget(Gtk, name, status)   the card as a Gtk.Box, with the health cards' style classes

`name` is what the person calls the feature; an empty one shows as "Backups". `status` is a dict:

  kind      ok          the copies are up to date                         Fine
            stale       no copy for a while                               Look at this
            full_copy   it needs a fresh full copy before it carries on   Needs you
            size_limit  it reached its size limit                         Needs you
            offline     it can't be reached, so nothing is copied         Look at this
            unknown     its status couldn't be read                       Can't tell
            (anything else, or none, is unknown: never shown as Fine)
  last      the last good copy, in seconds since the epoch (optional)
  used      bytes it holds, and
  limit     its size limit in bytes (size_limit; optional)
  why       one sentence from the service, added to the line (optional)
  command   the command that shows the same in full, for a terminal (optional)
"""
import time

KINDS = {"ok": "ok", "stale": "attention", "full_copy": "problem", "size_limit": "problem",
         "offline": "attention", "unknown": "unknown"}
WORDS = {"ok": "Fine", "attention": "Look at this", "problem": "Needs you", "unknown": "Can't tell"}
ICONS = {"ok": "object-select-symbolic", "attention": "dialog-information-symbolic",
         "problem": "dialog-warning-symbolic", "unknown": "dialog-question-symbolic"}
FALLBACK_NAME = "Backups"


def size(n):
    """Bytes in plain words: 1.2 TB, 512 GB, 3.4 GB, 800 MB."""
    for unit, scale in (("TB", 10 ** 12), ("GB", 10 ** 9), ("MB", 10 ** 6)):
        if n >= scale:
            v = n / scale
            return f"{v:.1f} {unit}" if v < 10 else f"{v:.0f} {unit}"
    return f"{n} bytes"


def span(seconds):
    """A length of time in plain words: 5 minutes, 3 hours, 2 days."""
    s = max(0, int(seconds))
    for unit, scale in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if s >= scale:
            n = s // scale
            return f"{n} {unit}{'' if n == 1 else 's'}"
    return "under a minute"


def _number(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None


def _name(name):
    return name.strip() if isinstance(name, str) and name.strip() else FALLBACK_NAME


def card(name, status, now=None):
    """The card for a feature called `name` with this `status` (see the module's docstring)."""
    title = _name(name)
    st = status if isinstance(status, dict) else {}
    kind = st.get("kind") if st.get("kind") in KINDS else "unknown"
    now = time.time() if now is None else now
    last = _number(st.get("last"))
    since = f"The last copy was {span(now - last)} ago." if last is not None else None
    if kind == "ok":
        line = since or "The copies are up to date."
    elif kind == "stale":
        line = (f"No copy for {span(now - last)}." if last is not None else "No copy for a while.") \
            + " The regular one hasn't run since."
    elif kind == "full_copy":
        line = f"{title} needs a fresh full copy before it can carry on." + (f" {since}" if since else "")
    elif kind == "size_limit":
        used, limit = _number(st.get("used")), _number(st.get("limit"))
        held = f": {size(used)} of its {size(limit)} limit" if used is not None and limit else ""
        line = f"{title} is at its size limit{held}. New files aren't copied until there's room."
    elif kind == "offline":
        line = f"{title} is offline, so nothing is copied until it's back." + (f" {since}" if since else "")
    else:
        line = f"Couldn't read the status of {title}."
    why = st.get("why")
    if isinstance(why, str) and why.strip():
        why = why.strip().rstrip(".")
        line += f" {why[0].upper()}{why[1:]}."
    state = KINDS[kind]
    command = st.get("command") if isinstance(st.get("command"), str) else ""
    return {"id": "backup", "title": title, "state": state, "word": WORDS[state], "line": line, "command": command}


def widget(Gtk, name, status, now=None):
    """The card as a Gtk.Box: the title, a chip with the state's word, the line and, when given,
    the command. It carries the welcome tour's health-card classes (bw-health, bw-health-title,
    bw-state, bw-health-line, bw-health-cmd, and the state), so the tour's stylesheet draws it.
    Hover or focus shows the whole card in words, which is also its accessible name."""
    c = card(name, status, now)

    def label(text, cls, wrap=True):
        lb = Gtk.Label(label=text, xalign=0, wrap=wrap)
        lb.add_css_class(cls)
        return lb

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True)
    box.add_css_class("bw-health")
    box.add_css_class(c["state"])
    top = Gtk.Box(spacing=10)
    icon = Gtk.Image.new_from_icon_name("drive-multidisk-symbolic")
    icon.set_pixel_size(22)
    icon.add_css_class("dg-row-icon")
    top.append(icon)
    top.append(label(c["title"], "bw-health-title", wrap=False))
    chip = Gtk.Box(spacing=4, hexpand=True, halign=Gtk.Align.END, valign=Gtk.Align.CENTER)
    chip.add_css_class("bw-state")
    chip.add_css_class(c["state"])
    mark = Gtk.Image.new_from_icon_name(ICONS[c["state"]])
    mark.set_pixel_size(12)
    chip.append(mark)
    chip.append(label(c["word"], "bw-state-word", wrap=False))
    top.append(chip)
    box.append(top)
    box.append(label(c["line"], "bw-health-line"))
    if c["command"]:
        cmd = label(c["command"], "bw-health-cmd", wrap=False)
        cmd.set_tooltip_text(f"In a terminal, {c['command']} shows this in full")
        box.append(cmd)
    words = f"{c['title']}: {c['word']}. {c['line']}"
    box.set_tooltip_text(words)
    box.update_property([Gtk.AccessibleProperty.LABEL], [f"{c['title']}: {c['word']}"])
    box.update_property([Gtk.AccessibleProperty.DESCRIPTION], [words])
    box.card = c
    return box
