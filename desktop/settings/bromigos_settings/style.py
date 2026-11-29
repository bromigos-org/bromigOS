"""The window in the theme's colours and the Ghost UI's shapes (docs/DRIFTGLASS.md, "Shape and
type"): libadwaita's colour variables set from the Ghost UI's tokens for the theme in force
(palette.json, through bromigos_theme and bromigos_ghostui), then the house style over its
shapes: rounded borderless cards on a deep floor, pill buttons, toggles and fields, Geist in
sentence case with Geist Mono for data, and green only for the accent and a state. Rebuilt
when the theme changes."""
import os
import sys

_HERE = os.path.dirname(os.path.realpath(__file__))
for _p in ("/usr/lib/bromigos/lib", os.path.normpath(os.path.join(_HERE, "..", "..", "lib"))):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)
try:
    import bromigos_theme as T
except ImportError:              # no bromigos-core: the Wick's colours
    T = None
try:
    import bromigos_ghostui as G
except ImportError:              # an older bromigos-desktop: the tokens made here, the same way
    G = None

WICK = {
    "background": "#000500", "void": "#000500", "panel": "#001300", "selection": "#003b00",
    "primary": "#39ff14", "soft": "#9cff8a", "dim": "#159b09", "text": "#c4f5bb",
    "muted": "#7e927e", "faint": "#4e6b4e", "warn": "#d4af37", "danger": "#ff766f",
    "warn_surface": "#4a3a0a", "danger_surface": "#1a0503", "danger_text": "#ffd9d6",
    "cyan": "#3fe0c5", "gold": "#f0d36a", "white": "#e8ffe0",
}


def colors():
    """The theme's roles, resolved."""
    if T is None:
        return dict(WICK), "dark", "wick"
    T.version()
    c = dict(WICK)
    c.update(T.colors())
    return c, T._doc.get("mode", "dark"), T.name()


def version():
    return T.version() if T is not None else 0


def palette_path():
    """The palette.json a theme switch rewrites (watched for a restyle), or None."""
    return getattr(T, "PATH", None) if T is not None else None


def _rgba(h, a):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{a})"


def tokens(c):
    """The Ghost UI's colours for these roles (bromigos_ghostui.tokens)."""
    if G is not None:
        return G.tokens(c)
    w = c.get("white", "#e8ffe0")

    def mix(a, b, t):
        ca, cb = (tuple(int(x.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for x in (a, b))
        return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in zip(ca, cb))
    return {"canvas": mix(c["background"], w, .025), "side": mix(c["background"], w, .04),
            "s1": mix(c["panel"], w, .05), "s2": mix(c["panel"], w, .09), "s3": mix(c["panel"], w, .15),
            "ink": w, "ink2": c["text"], "ink3": c["muted"], "accent": c["primary"], "accentText": c["soft"],
            "onAccent": c["background"], "accentTint": mix(c["background"], c["primary"], .12),
            "amber": c["warn"], "amberText": mix(c["warn"], w, .35), "amberTint": mix(c["background"], c["warn"], .1),
            "red": c["danger"], "redText": c["danger_text"], "redTint": mix(c["background"], c["danger"], .12),
            "info": c.get("cyan", "#3fe0c5"), "done": mix(c["primary"], c["muted"], .45), "onAmber": "#1a1400"}


def css(c, high_contrast=False):
    a = _rgba
    t = tokens(c)
    edge = f"2px solid {t['ink3']}" if high_contrast else "none"
    ring = a(t["accentText"], .09)
    return f"""
:root {{
  --window-bg-color: {t['canvas']};
  --window-fg-color: {t['ink']};
  --view-bg-color: {t['canvas']};
  --view-fg-color: {t['ink']};
  --headerbar-bg-color: {t['canvas']};
  --headerbar-fg-color: {t['ink']};
  --headerbar-border-color: transparent;
  --headerbar-backdrop-color: {t['canvas']};
  --headerbar-shade-color: transparent;
  --sidebar-bg-color: {t['side']};
  --sidebar-fg-color: {t['ink']};
  --sidebar-backdrop-color: {t['side']};
  --sidebar-border-color: transparent;
  --sidebar-shade-color: transparent;
  --secondary-sidebar-bg-color: {t['side']};
  --secondary-sidebar-fg-color: {t['ink']};
  --card-bg-color: {t['s1']};
  --card-fg-color: {t['ink']};
  --card-shade-color: {ring};
  --popover-bg-color: {t['s1']};
  --popover-fg-color: {t['ink']};
  --popover-shade-color: {a('#000000', .4)};
  --dialog-bg-color: {t['side']};
  --dialog-fg-color: {t['ink']};
  --thumbnail-bg-color: {t['s1']};
  --thumbnail-fg-color: {t['ink']};
  --accent-bg-color: {t['accent']};
  --accent-fg-color: {t['onAccent']};
  --accent-color: {t['accentText']};
  --destructive-bg-color: {t['redTint']};
  --destructive-fg-color: {t['redText']};
  --destructive-color: {t['red']};
  --success-bg-color: {t['accent']};
  --success-fg-color: {t['onAccent']};
  --success-color: {t['accentText']};
  --warning-bg-color: {t['amber']};
  --warning-fg-color: {t['onAmber']};
  --warning-color: {t['amberText']};
  --error-bg-color: {t['red']};
  --error-fg-color: {t['onAccent']};
  --error-color: {t['red']};
  --border-color: {ring};
  --shade-color: {a('#000000', .4)};
  --window-radius: 14px;
}}

* {{ font-family: "Geist", "Inter", "Noto Sans", sans-serif; }}
.monospace, .bromigos-mono, textview.monospace text {{ font-family: "Geist Mono", monospace; }}

/* the Ghost UI's shapes: borderless tonal cards, pills, round fields */
.boxed-list, list.boxed-list, .card {{ border-radius: 20px; border: {edge}; box-shadow: inset 0 0 0 1px {ring};
  background-color: {t['s1']}; }}
.boxed-list > row {{ border-bottom: 1px solid {a(t['ink'], .05)}; }}
.boxed-list > row:first-child {{ border-top-left-radius: 20px; border-top-right-radius: 20px; }}
.boxed-list > row:last-child {{ border-bottom: none; border-bottom-left-radius: 20px; border-bottom-right-radius: 20px; }}
button, dropdown > button, menubutton > button, splitbutton > button {{ border-radius: 999px; border: {edge};
  background-image: none; box-shadow: none; }}
button {{ background-color: {t['s3']}; color: {t['ink']}; font-weight: 600; padding: 5px 16px; min-height: 26px; }}
button:hover {{ background-color: {t['s3']}; box-shadow: inset 0 0 0 100px {a(t['ink'], .06)}; }}
button.flat, button.image-button.flat, headerbar button {{ background: none; color: {t['ink2']}; }}
button.flat:hover, headerbar button:hover {{ background-color: {t['s2']}; color: {t['ink']}; }}
button.suggested-action {{ background-color: {t['accent']}; color: {t['onAccent']}; }}
button.destructive-action {{ background-color: {t['redTint']}; color: {t['redText']}; }}
button:disabled, button.suggested-action:disabled {{ background-color: {t['s2']}; color: {t['ink3']}; }}
button.circular, button.image-button {{ padding: 6px; }}
entry, spinbutton, dropdown > button, .bromigos-field {{ border-radius: 14px; }}
entry, spinbutton {{ background-color: {t['s2']}; color: {t['ink']}; border: {edge}; box-shadow: none; }}
entry:focus-within, spinbutton:focus-within {{ box-shadow: inset 0 0 0 1.5px {t['accentText']}; }}
popover > contents {{ border-radius: 16px; }}
toast {{ border-radius: 999px; background-color: {t['s3']}; color: {t['ink']}; border: none; }}
toast button {{ color: {t['accentText']}; background: none; }}
tooltip {{ border-radius: 10px; background-color: {t['ink']}; color: {t['canvas']}; border: none; }}
tooltip label {{ color: {t['canvas']}; }}
dialog.alert .dialog-contents, dialog > sheet, floating-sheet > sheet, dialog.alert > sheet {{ border-radius: 22px; }}
headerbar {{ box-shadow: none; }}
banner > revealer > widget {{ border-radius: 16px; }}

/* headings: sentence case, quiet; the accent only for state */
preferencesgroup > box > box > box > label.heading,
preferencesgroup .heading {{ color: {t['ink2']}; letter-spacing: 0; font-weight: 600; font-size: 1.0em; }}
preferencesgroup .description, row .subtitle {{ color: {t['ink3']}; }}
row .title {{ color: {t['ink']}; }}
headerbar .title {{ letter-spacing: 0; font-weight: 600; color: {t['ink']}; }}

/* the sidebar */
.navigation-sidebar {{ background-color: {t['side']}; }}
.navigation-sidebar > row {{ padding: 6px 10px; margin: 1px 8px; border-radius: 14px; }}
.navigation-sidebar > row:selected {{ background-color: {t['s1']}; color: {t['ink']}; box-shadow: none; }}
.navigation-sidebar > row:selected image {{ color: {t['accentText']}; }}
.navigation-sidebar > row:hover:not(:selected) {{ background-color: {a(t['s1'], .6)}; }}
.navigation-sidebar .page-title {{ letter-spacing: 0; font-weight: 600; }}
.navigation-sidebar .page-summary {{ color: {t['ink3']}; font-size: 0.85em; }}

/* controls */
switch {{ border: {edge}; border-radius: 999px; background-color: {t['s3']}; }}
switch:checked {{ background-color: {t['accent']}; }}
switch > slider {{ border-radius: 999px; background-color: {t['ink']}; box-shadow: none; }}
switch:checked > slider {{ background-color: {t['onAccent']}; }}
scale > trough {{ background-color: {t['s3']}; min-height: 4px; border-radius: 999px; }}
scale > trough > highlight {{ background-color: {t['accent']}; border-radius: 999px; }}
scale > trough > slider {{ background-color: {t['ink']}; border: none; border-radius: 999px;
  min-width: 16px; min-height: 16px; margin: -7px; box-shadow: 0 1px 4px {a('#000000', .4)}; }}
scale:disabled > trough > highlight, scale:disabled > trough > slider {{ background-color: {t['s3']}; box-shadow: none; }}
scale marks label {{ color: {t['ink3']}; font-size: 0.8em; }}
toggle-group {{ border: {edge}; border-radius: 999px; background-color: {t['s1']}; padding: 3px; }}
toggle-group > toggle {{ border-radius: 999px; padding: 4px 14px; letter-spacing: 0; color: {t['ink2']}; }}
toggle-group > toggle:checked {{ background-color: {t['s3']}; color: {t['ink']}; box-shadow: none; }}
checkbutton check, radiobutton radio {{ border-radius: 6px; }}
checkbutton.radio check, radio {{ border-radius: 50%; }}

/* the live summary: what the desktop will do, in plain words */
.bromigos-summary {{ font-size: 1.25em; font-weight: 600; color: {t['ink']}; }}
.bromigos-state {{ color: {t['ink2']}; }}
.bromigos-value {{ color: {t['ink']}; font-weight: 600; min-width: 5.5em; font-family: "Geist Mono", monospace; }}
.bromigos-value.off {{ color: {t['ink3']}; }}
row.bromigos-warn {{ background-color: {t['amberTint']}; }}
row.bromigos-warn image {{ color: {t['amber']}; }}
row.bromigos-warn .title {{ color: {t['amberText']}; }}
row.bromigos-note image {{ color: {t['info']}; }}
row.bromigos-note .title {{ color: {t['ink']}; }}
row.bromigos-error {{ background-color: {t['redTint']}; }}
row.bromigos-error image, row.bromigos-error .title {{ color: {t['red']}; }}
.bromigos-awake {{ color: {t['amberText']}; font-weight: 600; }}
.bromigos-swatch {{ min-width: 26px; min-height: 26px; border-radius: 8px; box-shadow: inset 0 0 0 1px {ring}; }}
.bromigos-placeholder .description {{ color: {t['ink3']}; }}

/* the page's header: its title, what it's for, Reset to defaults */
.bromigos-page-header {{ padding-bottom: 8px; }}
.bromigos-page-title {{ font-size: 1.7em; font-weight: 700; letter-spacing: -0.01em; color: {t['ink']}; }}
.bromigos-page-intro {{ color: {t['ink2']}; }}
button.bromigos-reset {{ font-size: 0.9em; padding: 4px 14px; background-color: transparent; color: {t['ink2']};
  box-shadow: inset 0 0 0 1.5px {a(t['ink'], .2)}; }}
button.bromigos-reset:disabled {{ color: {t['ink3']}; box-shadow: inset 0 0 0 1.5px {a(t['ink'], .08)}; }}

/* the sidebar's groups and the search's results */
.bromigos-group-title {{ color: {t['ink3']}; font-size: 0.85em; font-weight: 600; letter-spacing: 0;
  margin: 14px 18px 4px 18px; }}
.bromigos-results > row .page-summary {{ color: {t['ink3']}; }}

/* a row's Advanced disclosure: what it writes and runs */
button.bromigos-adv-toggle {{ background: none; color: {t['ink3']}; min-width: 24px; padding: 2px; }}
button.bromigos-adv-toggle:hover, button.bromigos-adv-toggle:checked {{ color: {t['accentText']}; background: none; }}
row.bromigos-advanced {{ background-color: {t['s2']}; }}
row.bromigos-advanced .title {{ font-size: 0.82em; color: {t['ink3']}; font-family: "Geist Mono", monospace; }}
row.bromigos-loading .title {{ color: {t['ink3']}; }}

/* a search result's row, found: lit for a moment */
.bromigos-found {{ box-shadow: inset 0 0 0 1.5px {t['accentText']}; background-color: {t['accentTint']}; }}

/* narrow windows: tighter margins */
window.narrow .bromigos-page > viewport > clamp > box {{ margin-left: 10px; margin-right: 10px; }}
window.narrow .bromigos-page-title {{ font-size: 1.3em; }}
"""
