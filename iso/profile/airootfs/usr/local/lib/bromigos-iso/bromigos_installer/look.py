"""The graphical installer's look: the rounded Ghost UI (docs/DRIFTGLASS.md, "Shape and type"),
the same tokens as the desktop's welcome (bromigos-welcome). Colours from the world's (bromigos_ghostui.tokens), radii,
spacing and type by the Ghost UI's names (RADIUS, SPACE, TYPE). No GTK here, so the stylesheet
can be read and tested without a display.

  installer_css(c, high_contrast)   the installer's own parts, and DRIFTGLASS's (bromigos_glass.css)
                                    in the Ghost UI's shapes: load it after glass.css
  fallback_css(c)                   the window's base when the Settings stylesheet isn't there

bromigos_ghostui ships with bromigos-desktop in /usr/lib/bromigos/lib, beside bromigos_glass,
which the installer already needs on the live medium.
"""
import sys

if "/usr/lib/bromigos/lib" not in sys.path:
    sys.path.append("/usr/lib/bromigos/lib")
import bromigos_ghostui as G  # noqa: E402

R, S = G.RADIUS, G.SPACE
BODY_PX = G.TYPE["body"][0]


def _type(role, em=True):
    """A type role as CSS: its family, size (in em of the body's size by default, so Larger text
    still scales it), weight and letter spacing."""
    px, weight, _lh, ls, mono = G.TYPE[role]
    size = f"{px / BODY_PX:.3g}em" if em else f"{px}px"
    return (f"font-family: {G.MONO if mono else G.FAMILY}; font-size: {size}; font-weight: {weight};"
            f" letter-spacing: {ls}em;")


def _alpha(h, al):
    r, g, b = G._rgb(h)
    return f"rgba({r},{g},{b},{al})"


def installer_css(c, high_contrast=False):
    t = G.tokens(c)
    hc = high_contrast
    edge = f"2px solid {t['ink3']}" if hc else "none"
    ring = "none" if hc else f"inset 0 0 0 1px {t['ring']}"
    glow = (lambda col, al: "none") if hc else (lambda col, al: f"0 0 18px {_alpha(col, al)}")
    card = f"border: {edge}; border-radius: {R['cardLarge']}px; background-color: {t['s1']}; box-shadow: {ring};"
    return f"""
window, window.background {{ background-color: {t['canvas']}; color: {t['ink']}; }}
window label, window button, window entry {{ font-family: {G.FAMILY}; }}
.bi-rail {{ background-color: {t['side']}; border-right: none; padding: {S['x16']}px {S['x8']}px 0 {S['x8']}px; min-width: 210px; }}
.bi-rail-title {{ {_type('caption')} color: {t['ink3']}; margin: {S['x6']}px {S['x14']}px {S['x14']}px {S['x14']}px; }}
.dg-railrow {{ padding: {S['x6']}px {S['x14']}px; margin: 1px {S['x4']}px; border-radius: {R['md']}px; }}
.dg-railrow image, .dg-railrow label {{ color: {t['ink3']}; letter-spacing: 0; }}
.dg-railrow.done image, .dg-railrow.done label {{ color: {t['ink2']}; }}
.dg-railrow.now {{ background-image: none; background-color: {t['s1']}; box-shadow: {ring}; border: {edge}; }}
.dg-railrow.now label {{ color: {t['ink']}; font-weight: 600; }}
.dg-railrow.now image {{ color: {t['accent']}; -gtk-icon-shadow: none; }}
.dg-tick {{ color: {t['done']}; }}
.dg-guide {{ {card} margin: {S['x10']}px; padding: {S['x12']}px; }}
.dg-guide-name {{ {_type('callsign')} color: {t['accentText']}; }}
.dg-guide-line {{ color: {t['ink2']}; }}
.bi-heading {{ {_type('display')} font-size: 1.9em; color: {t['ink']}; text-shadow: none; }}
.bi-intro {{ color: {t['ink2']}; font-size: 1.05em; }}
.bi-bar {{ border-top: none; padding: {S['x12']}px {S['x24']}px; background-color: {t['canvas']}; }}
.bi-error {{ color: {t['red']}; font-weight: 600; }}
.bi-warn {{ color: {t['amberText']}; }}
.bi-danger {{ color: {t['red']}; }}
.bi-card {{ {card} padding: {S['card']}px {S['x20']}px; }}
.dg-panel, .dg-brief, .dg-dossier, .dg-slide, .dg-keycard {{ {card} }}
.dg-fail {{ border: {edge}; border-radius: {R['cardLarge']}px; background-color: {t['redTint']};
  box-shadow: {'none' if hc else 'inset 0 0 0 1px ' + _alpha(t['red'], .3)}; padding: {S['card']}px {S['x20']}px; }}
.bi-status {{ font-size: 1.15em; color: {t['ink2']}; }}
.bi-big {{ font-size: 1.1em; font-weight: 600; padding: {S['x10']}px {S['x24']}px; letter-spacing: 0;
  border-radius: {R['pill']}px; }}
button.bi-big {{ border: {edge}; }}
button.suggested-action {{ background-color: {t['accent']}; color: {t['onAccent']}; }}
.bi-split {{ font-weight: 600; letter-spacing: 0; }}
.bi-split.them {{ color: {t['info']}; }}
.bi-split.us {{ color: {t['accentText']}; }}
.bi-limit {{ font-size: 0.85em; }}
.bi-limit.them {{ color: {t['info']}; }}
.bi-limit.us {{ color: {t['accentText']}; }}
.bi-splitbar:focus-visible {{ outline: 2px solid {t['accentText']}; outline-offset: 2px; }}
.dg-card {{ {card} }}
.dg-card:hover {{ background-color: {t['s2']}; border-color: {t['ink3'] if hc else 'transparent'}; }}
.dg-card:checked {{ background-color: {t['accentTint']}; box-shadow: inset 0 0 0 {'2px' if hc else '1.5px'} {t['accent']}; }}
.dg-card.dg-danger:checked {{ background-color: {t['redTint']}; box-shadow: inset 0 0 0 {'2px' if hc else '1.5px'} {t['red']}; }}
.dg-card:focus-visible {{ outline: 2px solid {t['accentText']}; outline-offset: 3px; }}
.dg-card-title {{ font-size: 1.15em; font-weight: 600; letter-spacing: 0; color: {t['ink']}; }}
.dg-card-text {{ color: {t['ink2']}; }}
.dg-card image.dg-card-icon {{ color: {t['accent']}; }}
.dg-section {{ {_type('caption')} color: {t['ink2']}; }}
.dg-muted {{ color: {t['ink3'] if not hc else t['ink']}; }}
.dg-strong {{ color: {t['ink']}; font-weight: 600; }}
.dg-pct {{ letter-spacing: 0; color: {t['accentText']}; }}
.dg-chip, .dg-badge {{ border: {edge}; border-radius: {R['pill']}px; background-color: {t['s2']}; color: {t['ink']};
  padding: {S['x4']}px 11px; font-size: 0.9em; font-weight: 600; letter-spacing: 0; }}
.dg-chip.warn, .dg-badge.warn {{ background-color: {t['amberTint']}; color: {t['amberText']}; }}
.dg-chip.danger, .dg-badge.danger {{ background-color: {t['redTint']}; color: {t['redText']}; }}
.dg-chip.quiet {{ color: {t['ink2']}; }}
.dg-check-card {{ border: {edge}; border-radius: {R['card']}px; background-color: {t['amberTint']};
  box-shadow: {'none' if hc else 'inset 0 0 0 1px ' + _alpha(t['amber'], .25)}; padding: {S['x12']}px {S['x16']}px; }}
.dg-check-card .dg-check-title {{ letter-spacing: 0; font-weight: 600; color: {t['amberText']}; }}
.dg-check-fix-key, .dg-brief-key, .dg-dossier-key, .dg-mok-cap {{ {_type('caption')} }}
.dg-note {{ border-left: none; border-radius: {R['md']}px; background-color: {t['amberTint']}; color: {t['ink']}; }}
.dg-note.danger {{ background-color: {t['redTint']}; }}
.dg-dossier-head, .dg-brief-head {{ border-radius: {R['cardLarge']}px {R['cardLarge']}px 0 0; border-bottom: none;
  background-color: {t['s2']}; }}
.dg-dossier-head label, .dg-brief-head label {{ {_type('caption')} color: {t['ink2']}; }}
.dg-dossier-name {{ letter-spacing: 0; color: {t['ink']}; }}
.dg-brief-row {{ border-bottom: 1px solid {_alpha(t['ink'], .06)}; }}
button.dg-edit {{ border: {edge}; border-radius: {R['pill']}px; background-color: {t['s2']}; color: {t['ink']};
  letter-spacing: 0; font-weight: 600; padding: 2px {S['x12']}px; }}
.dg-keycap {{ border-radius: {R['xs'] // 2}px; letter-spacing: 0; }}
.dg-mok-code {{ border-radius: {R['card']}px; }}
levelbar.dg-meter block {{ border-radius: {R['pill']}px; }}
.dg-meter-word {{ letter-spacing: 0; font-weight: 600; }}
progressbar > trough {{ min-height: {S['x10']}px; background-color: {t['s3']}; border-radius: {R['pill']}px; border: {edge}; }}
progressbar > trough > progress {{ min-height: {S['x10']}px; background-color: {t['accent']}; border-radius: {R['pill']}px;
  box-shadow: {glow(t['accent'], .35)}; }}
textview, textview text {{ background-color: {t['s1']}; color: {t['ink2']}; font-family: {G.MONO}; font-size: 0.85em; }}
"""


def fallback_css(c):
    """The window's base without the Settings stylesheet: the Ghost UI's surfaces, pills and fields."""
    t = G.tokens(c)
    return f"""* {{ font-family: {G.FAMILY}; }}
window, window.background {{ background-color: {t['canvas']}; color: {t['ink']}; }}
button {{ border-radius: {R['pill']}px; border: none; background-color: {t['s3']}; color: {t['ink']}; }}
button.suggested-action {{ background-color: {t['accent']}; color: {t['onAccent']}; }}
button.destructive-action {{ background-color: {t['redTint']}; color: {t['redText']}; }}
entry, spinbutton, dropdown > button {{ border-radius: {R['md']}px; border: none; background-color: {t['s2']}; }}
list, list.boxed-list, .boxed-list {{ border-radius: {R['card']}px; border: none; background-color: {t['s1']}; }}
row {{ border-radius: {R['row']}px; }}
switch {{ border-radius: {R['pill']}px; }}
switch > slider {{ border-radius: {R['pill']}px; }}
"""
