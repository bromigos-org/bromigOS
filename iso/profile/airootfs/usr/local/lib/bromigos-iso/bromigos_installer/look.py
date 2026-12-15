"""The graphical installer's look: the rounded Ghost UI (docs/DRIFTGLASS.md, "Shape and type"),
the same tokens as the desktop's welcome (bromigos-welcome). Colours from the world's (bromigos_ghostui.tokens), radii,
spacing and type by the Ghost UI's names (RADIUS, SPACE, TYPE). No GTK here, so the stylesheet
can be read and tested without a display.

  installer_css(c, high_contrast)   the installer's own parts, and DRIFTGLASS's (bromigos_glass.css)
                                    in the Ghost UI's shapes: load it after glass.css
  fallback_css(c)                   the window's base when the Settings stylesheet isn't there
  window_css(c, hc, settings, glass_css, server)
                                    the window's whole sheet: the Ghost UI's for the desktop
                                    edition; bromigOS Server keeps its square look (square_css,
                                    square_fallback_css, loaded before glass.css as before #262)
  welcome_card_css(c, settings)     the live welcome card's sheet, square as before #262
  window_colors(c, hc)              the world's colours as the window uses them: high contrast
                                    lifts the muted ones
  ghostui()                         the bromigos_ghostui module, or None when it can't be imported

bromigos_ghostui ships with bromigos-desktop in /usr/lib/bromigos/lib, beside bromigos_glass.
It is imported only when a Ghost UI sheet is built: the welcome card and bromigOS Server never
need it, and without it the desktop edition falls back to the square sheet (one line on stderr).
"""
import sys

LIB = "/usr/lib/bromigos/lib"
_ghostui = []   # [module or None], once imported


def ghostui():
    """bromigos_ghostui, imported on first use; None (and one line on stderr) when it can't be."""
    if not _ghostui:
        if LIB not in sys.path:
            sys.path.append(LIB)
        try:
            import bromigos_ghostui
        except ImportError as e:
            print(f"bromigos-installer: no Ghost UI ({e}); the square look instead", file=sys.stderr)
            bromigos_ghostui = None
        _ghostui.append(bromigos_ghostui)
    return _ghostui[0]


def _need():
    G = ghostui()
    if G is None:
        raise ImportError("bromigos_ghostui isn't installed")
    return G


def _type(G, role, em=True):
    """A type role as CSS: its family, size (in em of the body's size by default, so Larger text
    still scales it), weight and letter spacing."""
    px, weight, _lh, ls, mono = G.TYPE[role]
    size = f"{px / G.TYPE['body'][0]:.3g}em" if em else f"{px}px"
    return (f"font-family: {G.MONO if mono else G.FAMILY}; font-size: {size}; font-weight: {weight};"
            f" letter-spacing: {ls}em;")


def _alpha(h, al):
    h = h.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{al})"


def installer_css(c, high_contrast=False):
    """The installer's own parts in the Ghost UI's shapes (ImportError without bromigos_ghostui)."""
    G = _need()
    R, S = G.RADIUS, G.SPACE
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
.bi-rail-title {{ {_type(G, 'caption')} color: {t['ink3']}; margin: {S['x6']}px {S['x14']}px {S['x14']}px {S['x14']}px; }}
.dg-railrow {{ padding: {S['x6']}px {S['x14']}px; margin: 1px {S['x4']}px; border-radius: {R['md']}px; }}
.dg-railrow image, .dg-railrow label {{ color: {t['ink3']}; letter-spacing: 0; }}
.dg-railrow.done image, .dg-railrow.done label {{ color: {t['ink2']}; }}
.dg-railrow.now {{ background-image: none; background-color: {t['s1']}; box-shadow: {ring}; border: {edge}; }}
.dg-railrow.now label {{ color: {t['ink']}; font-weight: 600; }}
.dg-railrow.now image {{ color: {t['accent']}; -gtk-icon-shadow: none; }}
.dg-tick {{ color: {t['done']}; }}
.dg-guide {{ {card} margin: {S['x10']}px; padding: {S['x12']}px; }}
.dg-guide-name {{ {_type(G, 'callsign')} color: {t['accentText']}; }}
.dg-guide-line {{ color: {t['ink2']}; }}
.bi-heading {{ {_type(G, 'display')} color: {t['ink']}; text-shadow: none; }}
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
.dg-phase.todo, .dg-phase.todo image {{ color: {t['ink'] if hc else t['ink3']}; }}
.dg-phase.done, .dg-phase.done image {{ color: {t['ink'] if hc else t['ink2']}; }}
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
.boxed-list, list.boxed-list {{ border: {edge}; border-radius: {R['card']}px; background-color: {t['s1']}; box-shadow: {ring}; }}
row .title, row.combo label {{ color: {t['ink']}; }}
row .subtitle {{ color: {t['ink'] if hc else t['ink2']}; opacity: 1; }}
row.combo image {{ color: {t['ink'] if hc else t['ink2']}; }}
.dg-card:hover {{ background-color: {t['s2']}; border-color: {t['ink3'] if hc else 'transparent'}; }}
.dg-card:checked {{ background-color: {t['accentTint']}; box-shadow: inset 0 0 0 {'2px' if hc else '1.5px'} {t['accent']}; }}
.dg-card.dg-danger:checked {{ background-color: {t['redTint']}; box-shadow: inset 0 0 0 {'2px' if hc else '1.5px'} {t['red']}; }}
.dg-card:focus-visible {{ outline: 2px solid {t['accentText']}; outline-offset: 3px; }}
.dg-card-title {{ font-size: 1.15em; font-weight: 600; letter-spacing: 0; color: {t['ink']}; }}
.dg-card-text {{ color: {t['ink2']}; }}
.dg-card image.dg-card-icon {{ color: {t['accent']}; }}
.dg-section {{ {_type(G, 'caption')} color: {t['ink2']}; }}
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
.dg-check-fix-key, .dg-brief-key, .dg-dossier-key, .dg-mok-cap {{ {_type(G, 'caption')} }}
.dg-note {{ border-left: none; border-radius: {R['md']}px; background-color: {t['amberTint']}; color: {t['ink']}; }}
.dg-note.danger {{ background-color: {t['redTint']}; }}
.dg-dossier-head, .dg-brief-head {{ border-radius: {R['cardLarge']}px {R['cardLarge']}px 0 0; border-bottom: none;
  background-color: {t['s2']}; }}
.dg-dossier-head label, .dg-brief-head label {{ {_type(G, 'caption')} color: {t['ink2']}; }}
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
switch {{ border: {edge}; border-radius: {R['pill']}px; background-color: {t['s3']};
  box-shadow: inset 0 0 0 1px {t['ink3']}; }}
switch:checked {{ background-color: {t['accent']}; box-shadow: none; }}
switch > slider {{ border-radius: {R['pill']}px; background-color: {t['ink']}; box-shadow: none; }}
switch:checked > slider {{ background-color: {t['onAccent']}; }}
"""


def fallback_css(c):
    """The window's base without the Settings stylesheet: the Ghost UI's surfaces, pills and
    fields; the square one when bromigos_ghostui can't be imported."""
    G = ghostui()
    if G is None:
        return square_fallback_css(c)
    R = G.RADIUS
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


def square_fallback_css(c):
    """bromigOS Server's base without the Settings stylesheet, as before #262."""
    return f"""* {{ font-family: "Geist Mono", monospace; }}
window, window.background {{ background-color: {c['background']}; color: {c['text']}; }}
button, entry, row, list {{ border-radius: 0; }}
button.suggested-action {{ background-color: {c['primary']}; color: {c['void']}; }}
"""


def square_css(c, high_contrast=False):
    """bromigOS Server's own parts in the square DRIFTGLASS look, as before #262; its rows' helper
    text undimmed in the text colour (libadwaita dims it to 0.55, 2.5:1 in the Wick; #543)."""
    def a(h, al):
        h = h.lstrip("#")
        return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{al})"
    hc = high_contrast
    return f"""
.bi-rail {{ background-color: {c['panel']}; border-right: 1px solid {a(c['dim'], .55)}; padding: 18px 0; min-width: 210px; }}
.bi-rail-title {{ color: {c['dim']}; font-size: 0.78em; font-weight: 700; letter-spacing: 0.2em; margin: 6px 22px 14px 22px; }}
.bi-step {{ padding: 7px 22px; color: {c['faint'] if not hc else c['text']}; letter-spacing: 0.08em; }}
.bi-step.done {{ color: {c['soft']}; }}
.bi-step.now {{ color: {c['primary']}; font-weight: 700; background-color: {a(c['primary'], .13)};
  box-shadow: inset 3px 0 {c['primary']}; }}
.bi-heading {{ font-size: 1.9em; font-weight: 700; letter-spacing: 0.14em; color: {c['primary']};
  text-shadow: 0 0 8px {a(c['primary'], .25 if not hc else 0)}; }}
.bi-intro {{ color: {c['muted'] if not hc else c['text']}; font-size: 1.05em; }}
.bi-bar {{ border-top: 1px solid {a(c['dim'], .45)}; padding: 12px 24px; background-color: {a(c['panel'], .7)}; }}
.bi-error {{ color: {c['danger']}; font-weight: 600; }}
.bi-warn {{ color: {c['warn']}; }}
.bi-danger {{ color: {c['danger']}; }}
.bi-card {{ border: 1px solid {a(c['dim'], .55 if not hc else 1)}; background-color: {a(c['panel'], .85)}; padding: 14px 18px; }}
.bi-status {{ font-size: 1.15em; color: {c['soft']}; }}
.bi-big {{ font-size: 1.15em; padding: 10px 26px; letter-spacing: 0.08em; }}
.bi-split {{ font-weight: 700; letter-spacing: 0.06em; }}
.bi-split.them {{ color: {c.get('cyan', c['soft'])}; }}
.bi-split.us {{ color: {c['primary']}; }}
.bi-limit {{ font-size: 0.85em; }}
.bi-limit.them {{ color: {c.get('cyan', c['soft'])}; }}
.bi-limit.us {{ color: {c['primary']}; }}
.bi-splitbar:focus-visible {{ outline: 2px solid {c['primary']}; outline-offset: 2px; }}
progressbar > trough {{ min-height: 10px; background-color: {a(c['dim'], .3)}; border-radius: 0; }}
progressbar > trough > progress {{ min-height: 10px; background-color: {c['primary']}; border-radius: 0;
  box-shadow: 0 0 8px {a(c['primary'], .45 if not hc else 0)}; }}
textview, textview text {{ background-color: {c['void']}; color: {c['muted']}; font-size: 0.85em; }}
row .subtitle {{ color: {c['text']}; opacity: 1; }}
"""


def welcome_card_css(c, settings):
    """The live desktop's welcome card (welcome.py), outside #262: its sheet as before, the
    Settings stylesheet (else the square fallback) and the square parts, never the Ghost UI's."""
    return settings + square_css(c)


def window_colors(c, hc):
    """The world's colours as the installer's window styles with them: high contrast shows the
    muted, faint and dim roles stronger (gui.Window.restyle; the cascade test draws with it)."""
    if hc:
        return dict(c, muted=c["text"], faint=c["soft"], dim=c["primary"])
    return c


def window_css(c, hc, settings, glass_css, server=False):
    """The window's whole sheet. The desktop edition: the Ghost UI's shapes last, over
    DRIFTGLASS's square ones (as bromigos-welcome does). bromigOS Server: its square sheet before
    glass.css, as before #262 (settings is then settings_css with the square fallback). Without
    bromigos_ghostui the desktop edition gets the square sheet too."""
    if server or ghostui() is None:
        return settings + square_css(c, hc) + glass_css
    return settings + glass_css + installer_css(c, hc)
