"""The Ghost UI on the bromigOS desktop: the rounded DRIFTGLASS of the approved Ghost Shift
design, for the GTK 4 surfaces (package bromigos-desktop, /usr/lib/bromigos/lib;
docs/DRIFTGLASS.md, "Shape and type"). BRODEC's docs/GHOST_UI.md is the spec; the names
here are its names (lib/src/design/ghost_tokens.dart), so one spec has one vocabulary on
every renderer.

  tokens(p)              the Ghost UI colours for the world in force, from its roles (p: the
                         theme's resolved colours, as bromigos_popup.palette() gives them):
                         surfaces from `panel` with a little of the world's `white`, ink from
                         `white`, `text` and `muted` (the static), the accent and its tints
                         from `primary`, `soft`, `warn` and `danger`. Never the Wick's hexes.
  RADIUS, SPACE, TYPE    radii, spacing and type roles, by GHOST_UI.md's names
  css(p, hc, still)      the GTK 4 stylesheet: @define-color ghost_<token> for every colour,
                         the type roles as .ghost-<role>, and the components as classes
                         (.ghost-card, button.ghost-pill, .ghost-chip, .ghost-row, …)
  face_path(id, px)      a cast ghost's portrait file (`<id>-64.webp` or `-128.webp`), or None
                         (no portrait yet, or an id outside the cast)
  role(id)               a cast ghost's job in words ("Builder", "CI Doctor"), or ""
  monogram(face)         the job's letters ("B", "CD") a portrait-less ghost shows with its job
                         icon's name (cast.json `icon`), never a blank
  GhostAvatar(id, …)     a round face (Adw.Avatar) with its presence: a ring and a corner dot
                         in the state's colour, and the state's motion (working: a sweep down
                         the face; needs you: an amber pulse; done: one spark). Reduced motion
                         keeps the colours and shapes and drops every loop.

Mono is for data only (ids, times, counts, paths): .ghost-data. Everything else is Geist,
sentence case. Green is an accent and a state, never the text colour.
"""
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
_src = os.path.normpath(os.path.join(HERE, "..", "..", "lib"))
if os.path.exists(os.path.join(_src, "bromigos_ghostwords.py")):     # a source checkout reads its own cast first
    if _src in sys.path:
        sys.path.remove(_src)
    sys.path.insert(0, _src)
elif os.path.exists("/usr/lib/bromigos/lib/bromigos_ghostwords.py") and "/usr/lib/bromigos/lib" not in sys.path:
    sys.path.append("/usr/lib/bromigos/lib")
try:
    import bromigos_ghostwords as W
except ImportError:                       # no bromigos-core: no faces, only plain marks
    W = None

# ------------------------------------------------------------------ colour
WICK = {
    "background": "#000500", "void": "#000500", "panel": "#001300", "selection": "#003b00",
    "primary": "#39ff14", "soft": "#9cff8a", "dim": "#159b09", "text": "#c4f5bb",
    "muted": "#7e927e", "faint": "#4e6b4e", "warn": "#d4af37", "danger": "#ff766f",
    "warn_surface": "#4a3a0a", "danger_surface": "#1a0503", "danger_text": "#ffd9d6",
    "cyan": "#3fe0c5", "gold": "#f0d36a", "white": "#e8ffe0",
}

# How each token comes from the world's roles: (from, towards, amount) is a mix in sRGB,
# a bare name is that role as it is. docs/DRIFTGLASS.md, "Shape and type", has the table.
RECIPE = {
    "canvas": ("background", "white", 0.025),
    "side": ("background", "white", 0.04),
    "s1": ("panel", "white", 0.05),
    "s2": ("panel", "white", 0.09),
    "s3": ("panel", "white", 0.15),
    "ink": "white",
    "ink2": "text",
    "ink3": "muted",
    "accent": "primary",
    "accentText": "soft",
    "onAccent": "background",
    "accentTint": ("canvas", "primary", 0.12),
    "done": ("primary", "muted", 0.45),
    "amber": "warn",
    "amberText": ("warn", "white", 0.35),
    "onAmber": ("warn", "#000000", 0.88),
    "amberTint": ("canvas", "warn", 0.10),
    "red": "danger",
    "redText": "danger_text",
    "redTint": ("canvas", "danger", 0.12),
    "info": "cyan",
    "tipBg": "white",
    "tipFg": "background",
    "stage": ("void", "#000000", 0.4),
}
# tokens with an alpha: (token or role, alpha)
ALPHA = {"ring": ("accentText", 0.09), "lineSoft": ("ink", 0.20), "scrim": ("#000000", 0.5)}
# text that must read on a surface, lifted toward the ink until it does (GHOST_UI.md's
# floors: 4.5:1 for text, 3:1 for the state colours on the floor)
FLOORS = (("ink", "s3", 4.5), ("ink2", "s3", 4.5), ("ink3", "s2", 4.5), ("accentText", "s2", 4.5),
          ("amberText", "amberTint", 4.5), ("redText", "redTint", 4.5), ("info", "s2", 4.5),
          ("amber", "canvas", 3.0), ("done", "canvas", 3.0), ("red", "canvas", 3.0),
          ("onAccent", "accent", 4.5), ("onAmber", "amber", 4.5), ("tipFg", "tipBg", 4.5))


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(c):
    return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in c)


def mix(a, b, t):
    """`a` with `t` of `b`, in sRGB (as GTK's mix() does)."""
    ca, cb = _rgb(a), _rgb(b)
    return _hex(tuple(x + (y - x) * t for x, y in zip(ca, cb)))


def luminance(h):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in _rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def lift(fg, bg, ratio, toward=None):
    """`fg`, moved toward `toward` (white or black, whichever is further from `bg`) in small
    steps until it reads on `bg` at `ratio`."""
    toward = toward or ("#ffffff" if luminance(bg) < 0.4 else "#000000")
    for _ in range(40):
        if contrast(fg, bg) >= ratio:
            break
        fg = mix(fg, toward, 0.05)
    return fg


def tokens(p=None):
    """The Ghost UI colours for a world: {token: "#rrggbb"} (the ALPHA tokens as
    "rgba(r,g,b,a)"). `p` is the theme's resolved colours; missing roles are the Wick's."""
    roles = dict(WICK)
    roles.update({k: v for k, v in (p or {}).items() if isinstance(v, str) and v.startswith("#") and len(v) == 7})
    out = {}

    def get(name):
        if name.startswith("#"):
            return name
        return out.get(name) or roles[name]
    for name, how in RECIPE.items():
        out[name] = get(how) if isinstance(how, str) else mix(get(how[0]), get(how[1]), how[2])
    for fg, bg, ratio in FLOORS:
        out[fg] = lift(out[fg], out[bg], ratio)
    for name, (src, a) in ALPHA.items():
        r, g, b = _rgb(get(src))
        out[name] = f"rgba({r},{g},{b},{a})"
    return out


def rgba(tok, name):
    """A token as (r, g, b, a) in 0..1, for Cairo."""
    v = tok[name]
    if v.startswith("rgba("):
        r, g, b, a = (float(x) for x in v[5:-1].split(","))
        return r / 255, g / 255, b / 255, a
    r, g, b = _rgb(v)
    return r / 255, g / 255, b / 255, 1.0


# ------------------------------------------------------------------ shape, space and type
RADIUS = {"xs": 10, "sm": 12, "md": 14, "row": 16, "card": 20, "cardLarge": 22, "composer": 24, "sheet": 26,
          "pill": 999}
SPACE = {"x2": 2, "x4": 4, "x6": 6, "x8": 8, "x10": 10, "x12": 12, "x14": 14, "x16": 16, "x20": 20, "x24": 24,
         "x32": 32, "card": 14, "inCard": 10, "between": 14, "gutter": 16}
FAMILY = '"Geist", "Inter", "Noto Sans", sans-serif'
MONO = '"Geist Mono", monospace'
# role: (px, weight, line height, letter spacing in em, mono)
TYPE = {
    "display": (24, 700, 1.1, -0.01, False),
    "title": (18, 600, 1.3, 0, False),
    "cardTitle": (16, 600, 1.3, 0, False),
    "rowTitle": (14, 600, 1.3, 0, False),
    "body": (14, 400, 1.5, 0, False),
    "secondary": (13, 400, 1.45, 0, False),
    "small": (12.5, 400, 1.35, 0, False),
    "label": (13.5, 600, 1.2, 0, False),
    "section": (13, 600, 1.3, 0, False),
    "caption": (12, 600, 1.3, 0.04, False),
    "callsign": (12, 600, 1.25, 0.07, False),
    "micro": (11, 600, 1.2, 0.04, False),
    "data": (12, 400, 1.5, 0, True),
}
# motion (seconds): GHOST_UI.md "Motion"
MOTION = {"sweep": 2.8, "pulse": 2.2, "spark": 1.3, "fold": 0.15, "hint": 0.12, "sheet": 0.24}
STATES = ("idle", "working", "needsYou", "done", "waiting", "off")
# a lane of the shift (bromigos_homelab.shift LANES) as an avatar's state
LANE_STATE = {"needs_you": "needsYou", "working": "working", "waiting": "waiting", "finished": "done"}


def _type_css():
    out = []
    for role, (px, weight, lh, ls, mono) in TYPE.items():
        cls = f".ghost-{role}" if role != "data" else ".ghost-data"
        out.append(f"{cls} {{ font-family: {MONO if mono else FAMILY}; font-size: {px}px; font-weight: {weight};"
                   f" letter-spacing: {ls}em; }}")
    return "\n".join(out)


def css(p=None, hc=False, still=False):
    """The Ghost UI stylesheet for GTK 4: the tokens as @define-color ghost_<name>, then the
    components. `hc`: high contrast (solid 2 px edges, no translucency); `still`: reduced
    motion (no loops, no spark)."""
    t = tokens(p)
    colours = "".join(f"@define-color ghost_{k} {v};\n" for k, v in t.items())
    edge = "2px solid @ghost_ink3" if hc else "none"
    ring = "inset 0 0 0 2px @ghost_ink3" if hc else "inset 0 0 0 1px @ghost_ring"
    r = RADIUS
    motion = "" if still else """
@keyframes ghost-pulse { 0% { box-shadow: 0 0 0 0 alpha(@ghost_amber, 0.55); }
                         70% { box-shadow: 0 0 0 7px alpha(@ghost_amber, 0); }
                         100% { box-shadow: 0 0 0 0 alpha(@ghost_amber, 0); } }
@keyframes ghost-spark { 0% { box-shadow: 0 0 0 0 alpha(@ghost_done, 0.9); }
                         100% { box-shadow: 0 0 0 14px alpha(@ghost_done, 0); } }
@keyframes ghost-sweep { from { background-position: 0 -100%; } to { background-position: 0 200%; } }
.ghost-face-halo.needsYou { animation: ghost-pulse """ + f"{MOTION['pulse']}s" + """ ease-in-out infinite; }
.ghost-face-halo.done.spark { animation: ghost-spark """ + f"{MOTION['spark']}s" + """ ease-out 1; }
.ghost-face-sweep.working { background-image: linear-gradient(to bottom, transparent 0%,
      alpha(@ghost_accentText, 0.0) 30%, alpha(@ghost_accentText, 0.28) 50%, alpha(@ghost_accentText, 0.0) 70%,
      transparent 100%);
      background-size: 100% 60%; background-repeat: no-repeat;
      animation: ghost-sweep """ + f"{MOTION['sweep']}s" + """ linear infinite; }
"""
    return colours + _type_css() + f"""
.ghost-win, window.ghost-win {{ background-color: @ghost_canvas; color: @ghost_ink; }}
.ghost-win label, .ghost-surface label {{ font-family: {FAMILY}; }}
.ghost-surface {{ color: @ghost_ink; font-family: {FAMILY}; }}
.ghost-ink2 {{ color: @ghost_ink2; }}
.ghost-ink3 {{ color: @ghost_ink3; }}
.ghost-accent-text {{ color: @ghost_accentText; }}
.ghost-amber-text {{ color: @ghost_amberText; }}
.ghost-red-text {{ color: @ghost_red; }}
.ghost-info-text {{ color: @ghost_info; }}
.ghost-callsign {{ color: @ghost_ink2; }}
.ghost-panel {{ background-color: @ghost_side; border-radius: {r['sheet']}px; border: {edge}; }}
.ghost-card {{ background-color: @ghost_s1; border-radius: {r['cardLarge']}px; padding: {SPACE['card']}px;
              box-shadow: {ring}; border: {edge}; }}
.ghost-card.small {{ border-radius: {r['card']}px; }}
.ghost-card.inner {{ background-color: @ghost_s2; border-radius: {r['md']}px; padding: 10px 12px; box-shadow: none; }}
.ghost-card.glow.amber {{ background-color: @ghost_amberTint; box-shadow: inset 0 0 0 1px alpha(@ghost_amber, 0.25); }}
.ghost-card.glow.done, .ghost-card.glow.accent {{ background-color: @ghost_accentTint;
              box-shadow: inset 0 0 0 1px alpha(@ghost_accent, 0.20); }}
.ghost-card.glow.red {{ background-color: @ghost_redTint; box-shadow: inset 0 0 0 1px alpha(@ghost_red, 0.30); }}
.ghost-card.flare {{ box-shadow: 0 0 24px alpha(@ghost_accent, 0.18), inset 0 0 0 1px alpha(@ghost_accent, 0.35); }}
.ghost-section {{ color: @ghost_ink2; }}
.ghost-section-count {{ color: @ghost_ink3; font-family: {MONO}; font-size: 12px; }}
.ghost-section-icon {{ color: @ghost_ink2; }}
.ghost-section-icon.amber {{ color: @ghost_amber; }}
.ghost-section-icon.accent {{ color: @ghost_accentText; }}
.ghost-section-icon.info {{ color: @ghost_info; }}
.ghost-row, button.ghost-row, row.ghost-row {{ background: transparent; border-radius: {r['row']}px; padding: 8px;
              min-height: 40px; border: none; box-shadow: none; color: @ghost_ink; }}
.ghost-row:hover, button.ghost-row:hover, row.ghost-row:hover {{ background-color: alpha(@ghost_s1, 0.6); }}
.ghost-row:selected, .ghost-row.selected, button.ghost-row.selected, row.ghost-row:selected {{
              background-color: @ghost_s1; }}
.ghost-row:focus-visible {{ outline: 2px solid @ghost_accentText; outline-offset: -2px; }}
.ghost-row-title {{ color: @ghost_ink; font-size: 14px; font-weight: 600; }}
.ghost-row-status {{ color: @ghost_ink2; font-size: 12.5px; }}
.ghost-row-status.amber {{ color: @ghost_amberText; font-weight: 600; }}
.ghost-row-status.accent {{ color: @ghost_accentText; font-weight: 600; }}
.ghost-row-status.done {{ color: @ghost_done; }}
.ghost-row-meta {{ color: @ghost_ink3; font-family: {MONO}; font-size: 12px; }}
button.ghost-pill, menubutton.ghost-pill > button, button.ghost-chip, button.ghost-row, button.ghost-send,
.ghost-seg button {{ background-image: none; text-shadow: none; -gtk-icon-shadow: none; }}
button.ghost-pill, menubutton.ghost-pill > button {{ background-color: @ghost_s3; color: @ghost_ink;
              border-radius: {r['pill']}px; border: {edge}; box-shadow: none; min-height: 34px; padding: 0 16px;
              font-family: {FAMILY}; font-size: 13.5px; font-weight: 600; letter-spacing: 0; }}
button.ghost-pill label {{ font-size: 13.5px; font-weight: 600; }}
button.ghost-row label {{ font-weight: inherit; }}
button.ghost-pill:hover {{ background-color: mix(@ghost_s3, @ghost_ink, 0.08); }}
button.ghost-pill:focus-visible {{ outline: 2px solid @ghost_accentText; outline-offset: 2px; }}
button.ghost-pill.primary {{ background-color: @ghost_accent; color: @ghost_onAccent; }}
button.ghost-pill.primary:hover {{ background-color: mix(@ghost_accent, @ghost_ink, 0.15); }}
button.ghost-pill.amber {{ background-color: @ghost_amber; color: @ghost_onAmber; }}
button.ghost-pill.line {{ background: transparent; box-shadow: inset 0 0 0 1.5px @ghost_lineSoft; }}
button.ghost-pill.quiet {{ background: transparent; color: @ghost_ink2; }}
button.ghost-pill.quiet:hover {{ color: @ghost_ink; background-color: alpha(@ghost_s3, 0.6); }}
button.ghost-pill.danger {{ background-color: @ghost_redTint; color: @ghost_redText; }}
button.ghost-pill.small {{ min-height: 28px; padding: 0 12px; }}
button.ghost-pill.small label {{ font-size: 12.5px; }}
button.ghost-pill:disabled {{ background-color: @ghost_s2; color: @ghost_ink3; }}
button.ghost-pill.icon {{ min-width: 34px; min-height: 34px; padding: 0; }}
button.ghost-pill.icon.plain, button.ghost-pill.icon.plain image {{ background: transparent; color: @ghost_ink2; }}
button.ghost-pill.icon.plain:hover {{ background-color: @ghost_s2; color: @ghost_ink; }}
button.ghost-pill.icon.checked, button.ghost-pill.icon:checked {{ background-color: @ghost_s2; color: @ghost_ink; }}
.ghost-chip, button.ghost-chip {{ background-color: @ghost_s2; color: @ghost_ink; border-radius: {r['pill']}px;
              padding: 4px 11px; font-size: 12.5px; font-weight: 600; border: none; box-shadow: none; min-height: 0; }}
button.ghost-chip:hover {{ background-color: @ghost_s3; }}
.ghost-chip.face {{ background-color: @ghost_s3; padding: 2px 10px 2px 2px; }}
.ghost-chip.ok {{ background-color: @ghost_accentTint; color: @ghost_accentText; }}
.ghost-chip.pending {{ color: @ghost_ink2; }}
.ghost-chip.failed {{ background-color: @ghost_redTint; color: @ghost_redText; }}
.ghost-chip.amber {{ background-color: @ghost_amberTint; color: @ghost_amberText; }}
.ghost-chip.info {{ color: @ghost_info; }}
.ghost-chip.mono {{ font-family: {MONO}; font-weight: 400; font-size: 12px; }}
.ghost-chip.selected, button.ghost-chip.selected {{ background-color: @ghost_accent; color: @ghost_onAccent; }}
.ghost-count {{ background-color: @ghost_amber; color: @ghost_onAmber; border-radius: {r['pill']}px;
              font-size: 11px; font-weight: 700; padding: 0 6px; min-width: 10px; }}
.ghost-emblem {{ background-color: @ghost_s3; color: @ghost_ink; border-radius: 6px; font-size: 11px;
              font-weight: 700; min-width: 18px; min-height: 18px; }}
.ghost-seg {{ background-color: @ghost_s1; border-radius: {r['pill']}px; padding: 4px; }}
.ghost-seg button, .ghost-seg togglebutton {{ background: transparent; color: @ghost_ink2; border-radius: {r['pill']}px;
              border: none; box-shadow: none; min-height: 28px; padding: 0 12px; font-family: {FAMILY};
              font-size: 13px; font-weight: 600; letter-spacing: 0; }}
.ghost-seg button:checked, .ghost-seg button.selected {{ background-color: @ghost_s3; color: @ghost_ink; }}
.ghost-seg button:hover {{ color: @ghost_ink; }}
entry.ghost-field, .ghost-composer {{ background-color: @ghost_s2; color: @ghost_ink; border-radius: {r['composer']}px;
              border: {edge}; box-shadow: none; min-height: 40px; padding: 0 6px 0 14px; font-family: {FAMILY};
              font-size: 13.5px; letter-spacing: 0; }}
entry.ghost-field {{ border-radius: {r['md']}px; }}
entry.ghost-field:focus-within, .ghost-composer:focus-within {{ box-shadow: inset 0 0 0 1.5px @ghost_accentText; }}
.ghost-composer entry, .ghost-composer text {{ background: transparent; border: none; box-shadow: none;
              color: @ghost_ink; font-family: {FAMILY}; font-size: 13.5px; letter-spacing: 0; }}
button.ghost-send {{ background-color: @ghost_accent; color: @ghost_onAccent; border-radius: {r['pill']}px;
              min-width: 30px; min-height: 30px; padding: 0; border: none; box-shadow: none; }}
.ghost-rule {{ background-color: alpha(@ghost_ink, 0.06); min-height: 1px; }}
.ghost-face {{ border-radius: 50%; background-color: @ghost_stage; }}
.ghost-face-scan {{ border-radius: 50%; background-image: repeating-linear-gradient(to bottom, transparent 0px,
              transparent 2px, alpha(black, 0.16) 2px, alpha(black, 0.16) 3px); }}
.ghost-face-ring {{ border-radius: 50%; border: 2px solid @ghost_ink3; }}
.ghost-face-ring.small {{ border-width: 1.5px; }}
.ghost-face-ring.working {{ border-color: alpha(@ghost_accent, 0.55); }}
.ghost-face-ring.needsYou {{ border-color: @ghost_amber; }}
.ghost-face-ring.done {{ border-color: alpha(@ghost_done, 0.6); }}
.ghost-face-ring.waiting {{ border-color: @ghost_s3; }}
.ghost-face-ring.off {{ border-color: @ghost_s2; }}
.ghost-face-ring.talking {{ border-color: @ghost_accent; box-shadow: 0 0 8px alpha(@ghost_accent, 0.6); }}
.ghost-face-halo {{ border-radius: 50%; }}
.ghost-face-sweep {{ border-radius: 50%; }}
.ghost-face-dim.waiting {{ background-color: alpha(@ghost_canvas, 0.38); border-radius: 50%; }}
.ghost-face-dim.off {{ background-color: alpha(@ghost_canvas, 0.5); border-radius: 50%; }}
.ghost-face-dot {{ border-radius: 50%; background-color: @ghost_ink3; box-shadow: 0 0 0 2px @ghost_canvas; }}
.ghost-face-dot.working {{ background-color: @ghost_canvas; border: 2px dotted @ghost_accentText; }}
.ghost-face-dot.needsYou {{ background-color: @ghost_amber; }}
.ghost-face-dot.done {{ background-color: @ghost_done; }}
.ghost-face-dot.waiting {{ background-color: @ghost_ink3; }}
.ghost-face-mark {{ color: @ghost_ink2; font-size: 16px; }}
.ghost-face-job {{ color: @ghost_accent; font-weight: 600; font-size: 14px; }}
.ghost-check {{ border-radius: 50%; min-width: 22px; min-height: 22px; font-size: 12px; font-weight: 700; }}
.ghost-check.passed {{ background-color: @ghost_accentTint; color: @ghost_accentText; }}
.ghost-check.failed {{ background-color: @ghost_redTint; color: @ghost_red; }}
.ghost-check.claimed {{ background-color: @ghost_amberTint; color: @ghost_amberText; }}
.ghost-check.pending {{ box-shadow: inset 0 0 0 1.5px @ghost_ink3; color: @ghost_ink3; }}
.ghost-surface tooltip, tooltip.ghost-tip {{ background-color: @ghost_tipBg; color: @ghost_tipFg; border-radius: 10px;
              border: none; box-shadow: 0 6px 20px alpha(black, 0.35); }}
.ghost-surface tooltip label {{ color: @ghost_tipFg; font-family: {FAMILY}; font-size: 13px; font-weight: 500; }}
""" + motion


# ------------------------------------------------------------------ faces
def face_dirs():
    env = os.environ.get("BROMIGOS_GHOST_FACES")
    return [d for d in (env, os.path.normpath(os.path.join(HERE, "..", "art", "ghosts", "faces")),
                        "/usr/share/bromigos/ghosts/faces") if d]


def known(ghost, kind=None, role=None):
    """The face of a session's ghost (bromigos_ghostwords.face): its `ghost` record, a bare id,
    the name a shift row prints ("Builder · Max") or an old lore callsign (REDLINE). `kind`
    and `role` are the context a record that names no ghost is shown by."""
    if W is None:
        return {"known": False, "id": None, "callsign": None, "job": "", "name": "", "handle": "", "icon": "",
                "role": "", "inferred": False}
    if isinstance(ghost, str) and ghost not in W.ROSTER:
        gid = next((k for k, v in W.ROSTER.items() if v == ghost), None)
        old = ghost.strip().lower().replace(" ", "_").replace("-", "_")
        if gid:
            ghost = gid
        elif old in W.LEGACY or old == "lynx":
            ghost = old if old != "lynx" else "revolver_lynx"
    return W.face(ghost, kind, role)


def who(ghost, kind="fleet_task", role=None):
    """A ghost's name for a sentence ("Builder · Max asks"): its cast name, else the ghost its
    job or kind implies, else the job word. Never "a ghost"."""
    f = known(ghost, kind, role)
    if f["callsign"]:
        return f["callsign"]
    return (W.role_word(role, kind) if W else "") or "Builder"


def monogram(f):
    """A portrait-less ghost's mark: its job's initials ("B" for Builder, "CD" for CI Doctor)."""
    job = (f or {}).get("job") or ""
    return "".join(w[0] for w in job.split()[:2]).upper() or (W.PLAIN_MARK if W else "◇")


def face_path(ghost, px=64):
    """The face file of a public ghost, the size that covers `px` device pixels (64 or 128),
    or None: an id outside the public roster never has one."""
    f = known(ghost)
    if not f["known"]:
        return None
    for d in face_dirs():
        for size in ((64, 128) if px <= 64 else (128, 64)):
            p = os.path.join(d, f"{f['id']}-{size}.webp")
            if os.path.exists(p):
                return p
    return None


def role(ghost):
    """A cast ghost's job in words ("Builder", "Reviewer", "CI Doctor"), or "" for any other id."""
    f = known(ghost)
    return f["job"] if f["known"] else ""


def roster_faces():
    """{id: path to its 128 portrait} for every cast ghost with a portrait file."""
    out = {}
    if W is None:
        return out
    for gid in W.ROSTER:
        p = face_path(gid, 128)
        if p:
            out[gid] = p
    return out


_textures = {}


def _texture(path):
    if path not in _textures:
        try:
            from gi.repository import Gdk
            _textures[path] = Gdk.Texture.new_from_filename(path)
        except Exception:
            _textures[path] = None
    return _textures[path]


_adw_ready = []


def _adw():
    """libadwaita, initialised once (its avatar is the face), in the dark scheme every
    bromigOS world is drawn in; None without it."""
    try:
        import gi
        gi.require_version("Adw", "1")
        from gi.repository import Adw
    except (ImportError, ValueError):
        return None
    if not _adw_ready:
        try:
            Adw.init()
            Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        except Exception:
            pass
        _adw_ready.append(True)
    return Adw


class GhostAvatar:
    """A ghost's round face with its presence (GHOST_UI.md, "Ghost avatar"): `widget` is a
    Gtk.Overlay of the face (Adw.Avatar with the face as its custom image; the plain mark ◇
    for a ghost outside the public roster), the scanlines, the ring, the motion layer and the
    status dot.

      state    idle, working, needsYou, done, waiting or off (STATES; LANE_STATE maps a lane)
      size     px: 20 in a chip (no dot), 40 in a row, 56 in a strip, 112 on a profile
      still    reduced motion: the state's colours and shapes, no sweep, pulse or spark
      spark    done: play the one spark when it appears

    The face is decorative: a row names the ghost in words. set_state() changes it in place."""

    def __init__(self, Gtk, ghost, state="idle", size=40, still=False, spark=False, talking=False, kind=None, role=None):
        self.Gtk = Gtk
        self.ghost = ghost
        self.size = size
        self.still = still
        f = known(ghost, kind, role)
        self.face = f
        self.callsign = f["callsign"] or ((W.role_word(role, kind) if W else "") or (W.PLAIN_MARK if W else "◇")
                                          if ghost or kind or role else "you")
        ov = Gtk.Overlay()
        ov.set_size_request(size, size)
        ov.set_halign(Gtk.Align.CENTER)
        ov.set_valign(Gtk.Align.CENTER)
        ov.set_overflow(Gtk.Overflow.VISIBLE)
        ov.add_css_class("ghost-avatar")
        base = self._face(f)
        ov.set_child(base)
        self.halo = self._layer("ghost-face-halo")
        ov.add_overlay(self.halo)
        if f["known"]:
            ov.add_overlay(self._layer("ghost-face-scan"))
        self.sweep = self._layer("ghost-face-sweep")
        self.sweep.set_overflow(Gtk.Overflow.HIDDEN)
        ov.add_overlay(self.sweep)
        self.dim = self._layer("ghost-face-dim")
        ov.add_overlay(self.dim)
        self.ring = self._layer("ghost-face-ring")
        if size < 24:
            self.ring.add_css_class("small")
        ov.add_overlay(self.ring)
        self.dot = None
        if size >= 24:
            d = max(10, min(18, round(size * 0.3)))
            self.dot = Gtk.Box()
            self.dot.add_css_class("ghost-face-dot")
            self.dot.set_size_request(d, d)
            self.dot.set_halign(Gtk.Align.END)
            self.dot.set_valign(Gtk.Align.END)
            self.dot.set_can_target(False)
            ov.add_overlay(self.dot)
        self.widget = ov
        self.state = None
        self.talking = talking
        self.set_state(state, spark=spark)

    def _layer(self, cls):
        b = self.Gtk.Box()
        b.add_css_class(cls)
        b.set_can_target(False)
        b.set_hexpand(True)
        b.set_vexpand(True)
        return b

    def _face(self, f):
        Gtk = self.Gtk
        path = face_path(self.ghost, self.size * 2)
        tex = _texture(path) if path else None
        Adw = _adw()
        if tex is not None and Adw is not None:
            av = Adw.Avatar.new(self.size, self.callsign, False)
            av.set_custom_image(tex)
            av.add_css_class("ghost-face")
            av.set_can_target(False)
            return av
        if tex is not None:                      # no libadwaita: the texture, clipped round
            pic = Gtk.Picture.new_for_paintable(tex)
            pic.set_content_fit(Gtk.ContentFit.COVER)
            pic.set_size_request(self.size, self.size)
            pic.add_css_class("ghost-face")
            pic.set_overflow(Gtk.Overflow.HIDDEN)
            return pic
        if f["known"]:                           # a cast ghost with no portrait yet: its job icon
            mark = self._job_icon(f)
            mark.set_tooltip_text(f["callsign"])
        elif not self.ghost:                     # no ghost at all: your own session, a person
            mark = Gtk.Image.new_from_icon_name("avatar-default-symbolic")
            mark.set_pixel_size(max(10, round(self.size * 0.5)))
        else:                                    # an id outside the cast and no context: the plain mark
            mark = Gtk.Label(label=(W.PLAIN_MARK if W else "◇"))
        mark.add_css_class("ghost-face")
        mark.add_css_class("ghost-face-mark")
        mark.set_size_request(self.size, self.size)
        return mark

    def _job_icon(self, f):
        """The job's icon (cast.json `icon`, a Material Symbols name) when the icon theme has it,
        else the job's monogram: never a blank."""
        Gtk = self.Gtk
        try:
            from gi.repository import Gdk
            theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
            if f.get("icon") and theme.has_icon(f["icon"]):
                img = Gtk.Image.new_from_icon_name(f["icon"])
                img.set_pixel_size(max(10, round(self.size * 0.55)))
                img.add_css_class("ghost-face-job")
                return img
        except Exception:
            pass
        lab = Gtk.Label(label=monogram(f))
        lab.add_css_class("ghost-face-job")
        return lab

    def set_state(self, state, spark=False):
        state = state if state in STATES else "idle"
        for w in (self.ring, self.halo, self.sweep, self.dim) + ((self.dot,) if self.dot else ()):
            for s in STATES + ("spark", "talking"):
                w.remove_css_class(s)
            w.add_css_class(state)
        if self.talking:
            self.ring.add_css_class("talking")
        if state == "done" and spark and not self.still:
            self.halo.add_css_class("spark")
        if self.dot is not None:
            self.dot.set_visible(state != "off")
        self.state = state


def icon(Gtk, name, px=16, cls=None, tip=None):
    """A symbolic icon (Adwaita's names, which GTK 4 always has) at px, in the text's colour."""
    img = Gtk.Image.new_from_icon_name(name)
    img.set_pixel_size(px)
    for c in (cls or "").split():
        img.add_css_class(c)
    if tip:
        img.set_tooltip_text(tip)
    return img


def install(Gtk, display, p=None, hc=False, still=False, priority_offset=3):
    """Load the Ghost UI stylesheet for a display (above the popups' own); returns the
    provider so a theme change can replace it."""
    prov = Gtk.CssProvider()
    text = css(p, hc, still)
    prov.load_from_string(text) if hasattr(prov, "load_from_string") else prov.load_from_data(text.encode())
    Gtk.StyleContext.add_provider_for_display(display, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + priority_offset)
    return prov
