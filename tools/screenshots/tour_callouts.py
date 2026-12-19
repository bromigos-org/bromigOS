"""Where the desktop tour's numbered callouts go, from where things are on the screen.

The manual's desktop-tour picture (tools/screenshots/manual-pictures.py, `desktop-tour`) puts
four numbered callouts over the Wick desktop: 1 the bar, 2 the panels, 3 a window (the
terminal), 4 the background. They are placed from the boxes the nested desktop reports
(`hyprctl layers -j` and `hyprctl clients -j`), never at fixed pixels, so the picture can be
made again after the layout changes. `check` says what is wrong with a placement; the
picture is not written when it finds anything.

A box is (x, y, w, h) in screen pixels. Standard library only: the tests run without a
compositor (tools/media/test_desktop_tour.py).
"""

R = 38              # a callout's radius; its black ring adds RING
RING = 4
DOT = 9             # the dot at a leader's end
GAP = 56            # from the panels' right edge to callout 1's centre
INSET = 24          # how far inside its thing a leader ends
CLEAR = 24          # the least room between a callout and what it must not cover


def boxes(layers, clients):
    """(bar, panels, window) from `hyprctl layers -j` and `hyprctl clients -j`.

    layers: {monitor: {"levels": {"0": [{"namespace", "x", "y", "w", "h", ...}, ...]}}}
    clients: [{"class", "mapped", "hidden", "visible", "at": [x, y], "size": [w, h], ...}, ...]
    (Hyprland's own templates for these answers, cut from Hyprland 0.57.2's binary, are in
    tools/media/fixtures/hyprctl-0.57.2.json; manual-pictures.py's _layer_box and
    live/live/hypr.py read the same shape.) The bar is waybar's layer, the panels are every
    `bromigos-widgets` layer with a size and an alpha above 0 (a layer fading in or out is
    drawn at its alpha; at 0 nothing of it shows), the window is the preview's terminal
    (class bromigos-preview) while it is mapped, not hidden and visible. Raises ValueError
    when one of them is missing."""
    bar, panels = None, []
    for mon in (layers or {}).values():
        for lvl in (mon.get("levels") or {}).values():
            for x in lvl:
                if not (x.get("w") and x.get("h")):
                    continue                    # not mapped (yet)
                if not float(x.get("alpha") or 0) > 0:
                    continue                    # fully transparent: nothing of it on screen
                b = (int(x["x"]), int(x["y"]), int(x["w"]), int(x["h"]))
                if x.get("namespace") == "waybar":
                    bar = b
                elif x.get("namespace") == "bromigos-widgets":
                    panels.append(b)
    term = next((c for c in clients or [] if c.get("class") == "bromigos-preview"
                 and c.get("mapped") is True and c.get("hidden") is False
                 and c.get("visible") is True), None)
    window = None
    if term and term.get("at") and term.get("size"):
        window = (int(term["at"][0]), int(term["at"][1]), int(term["size"][0]), int(term["size"][1]))
    missing = [n for n, v in (("the bar", bar), ("a panel", panels), ("the terminal window", window)) if not v]
    if missing:
        raise ValueError(f"the desktop showed no {', no '.join(missing)}")
    return bar, sorted(panels), window


def _inside(p, box, inset=0):
    x, y, w, h = box
    return x + inset <= p[0] <= x + w - inset and y + inset <= p[1] <= y + h - inset


def _hits(c, box, room=0):
    """Whether a callout centred at c (ring included, plus `room`) overlaps box."""
    x, y, w, h = box
    nx, ny = min(max(c[0], x), x + w), min(max(c[1], y), y + h)
    return (c[0] - nx) ** 2 + (c[1] - ny) ** 2 < (R + RING + room) ** 2


def place(size, bar, panels, window):
    """The four callouts: [{"n", "at": (x, y), "to": (x, y) or None}], numbered 1 to 4."""
    W, H = size
    bar_bottom = bar[1] + bar[3]
    right = max(x + w for x, y, w, h in panels)
    r = R + RING

    # 1: just right of the panels, under the bar, a leader up into its middle
    one = {"n": 1, "at": (right + GAP, bar_bottom + 90), "to": (right + GAP, bar[1] + bar[3] // 2)}

    # 2: under the panel with the most room below it, a leader up into its bottom edge; when
    # no panel has room under it, beside the lowest panel of the right-hand column
    def clear_below(p):                         # nothing under it in its middle, down to the bubble
        x, y, w, h = p
        cx = x + w // 2
        return not any(q is not p and q[0] <= cx <= q[0] + q[2] and q[1] >= y + h for q in panels) \
            and not any(q is not p and _hits((cx, H - CLEAR - r), q, CLEAR) for q in panels)
    below = [p for p in panels if H - (p[1] + p[3]) >= 2 * r + 2 * CLEAR and clear_below(p)]
    if below:
        x, y, w, h = max(below, key=lambda p: (H - (p[1] + p[3]), p[0]))
        two = {"n": 2, "at": (x + w // 2, H - CLEAR - r), "to": (x + w // 2, y + h - INSET)}
    else:
        col = [p for p in panels if p[0] + p[2] == right]
        x, y, w, h = max(col, key=lambda p: p[1])
        cy = y + h // 2
        two = {"n": 2, "at": (right + GAP, cy), "to": (x + w - INSET, cy)}

    # 3: inside the window, near its top right corner
    wx, wy, ww, wh = window
    three = {"n": 3, "at": (wx + ww - 80, wy + 80), "to": None}

    # 4: on open background: above the window, centred on it, near the top; else the middle
    # of the room between the panels and the screen's right edge
    four = {"n": 4, "at": (wx + ww // 2, bar_bottom + 146), "to": None}
    if any(_hits(four["at"], b, CLEAR) for b in [bar, window, *panels]) or _hits(four["at"], (*one["at"], 0, 0), CLEAR):
        four = {"n": 4, "at": ((right + W) // 2, (bar_bottom + wy) // 2), "to": None}
    return [one, two, three, four]


def _crosses(a, b, box):
    """Whether the leader from a to b passes over box (checked every 4 px)."""
    n = max(1, int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) // 4))
    return any(_inside((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n), box) for i in range(n + 1))


def check(callouts, size, bar, panels, window):
    """What is wrong with a placement, as a list of sentences (empty: nothing). Each callout
    is whole on the screen and clear of the others; 1's leader ends in the bar and 2's in a
    panel, each bubble clear of the bar, the panels and the window; 3 is whole inside the
    window; 4 covers nothing at all. A leader crosses nothing but the thing it ends on."""
    W, H = size
    r = R + RING
    by = {c["n"]: c for c in callouts}
    out = []
    if sorted(by) != [1, 2, 3, 4]:
        return [f"callouts {sorted(by)}, not 1 to 4"]
    for c in callouts:
        x, y = c["at"]
        if not (r <= x <= W - r and r <= y <= H - r):
            out.append(f"callout {c['n']} at {c['at']} runs off the {W}x{H} screen")
    for a in callouts:
        for b in callouts:
            if a["n"] < b["n"] and _hits(a["at"], (*b["at"], 0, 0), r + CLEAR):
                out.append(f"callouts {a['n']} and {b['n']} overlap")
    things = {"the bar": [bar], "a panel": panels, "the window": [window]}
    for n, name in ((1, "the bar"), (2, "a panel")):
        c = by[n]
        if not c.get("to") or not any(_inside(c["to"], b) for b in things[name]):
            out.append(f"callout {n}'s leader ends at {c.get('to')}, not on {name}")
        elif ((c["at"][0] - c["to"][0]) ** 2 + (c["at"][1] - c["to"][1]) ** 2) ** 0.5 < r + DOT + 8:
            out.append(f"callout {n}'s leader is too short to see")
        else:
            end = next(b for b in things[name] if _inside(c["to"], b))
            if any(b is not end and _crosses(c["at"], c["to"], b) for bs in things.values() for b in bs):
                out.append(f"callout {n}'s leader crosses something on its way")
        for what, bs in things.items():
            if any(_hits(c["at"], b) for b in bs):
                out.append(f"callout {n} covers {what}")
    if not _inside(by[3]["at"], window, r):
        out.append(f"callout 3 at {by[3]['at']} is not whole inside the window {window}")
    for what, bs in things.items():
        if any(_hits(by[4]["at"], b) for b in bs):
            out.append(f"callout 4 (the background) covers {what}")
    return out
