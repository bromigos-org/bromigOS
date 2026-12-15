"""This computer's own pages: what a browser sees on 127.0.0.1 after a sign-in, a connection or
VECTOR's delegation (bromigos login, bromigos connect google, bromigos connect github, bromigos
vector connect).

They look like the Bromigos account pages the browser was just on (platform identity/ui: the
bromigos.org design system's dossier gate): the phosphor palette on void, Big Shoulders for the
heading, Geist for words and Geist Mono for labels, the emblem in a scanlined frame, a glass panel.
Self-contained: the styles and the emblem are inline, the fonts are the ones installed here (with
fallbacks), and a Content-Security-Policy lets the page load nothing else. Every word is escaped."""

import html
import re

from bromigos_localpage_logo import BIG_SHOULDERS_WOFF2_B64, LOGO_PNG_B64

# The site's tokens (bromigos.org app/ui/system.css, as synced into platform identity/ui/brand).
STYLE = """
@font-face{font-family:"Big Shoulders Inline";font-style:normal;font-weight:100 900;font-display:swap;
src:url(data:font/woff2;base64,__BIG_SHOULDERS__) format("woff2")}
:root{--bg:#000500;--surface:#001300;--raise:#003b00;--accent:#39ff14;--accent-soft:#9cff8a;--accent-dim:#159b09;
--text:#c4f5bb;--muted:#8fa58f;--warn:#d4af37;--danger:#ff766f;--on-accent:#000500;
--line:color-mix(in srgb,var(--accent-dim) 55%,transparent);--line-faint:color-mix(in srgb,var(--accent-dim) 26%,transparent);
--glow:0 0 18px color-mix(in srgb,var(--accent) 38%,transparent);--notch:12px;
--font-display:"Big Shoulders Inline","Big Shoulders Display","Big Shoulders Variable","Big Shoulders","Arial Narrow",Impact,sans-serif;
--font-body:"Geist","Geist Variable",system-ui,-apple-system,"Segoe UI",sans-serif;
--font-mono:"Geist Mono","Geist Mono Variable",ui-monospace,"SFMono-Regular",Menlo,monospace}
*,::before,::after{box-sizing:border-box}
html{background:var(--bg);color-scheme:dark}
body{margin:0;min-height:100vh;display:grid;place-items:center;padding:clamp(20px,5vw,64px);color:var(--text);
font-family:var(--font-body);font-size:1.0625rem;line-height:1.65;-webkit-font-smoothing:antialiased;
background:radial-gradient(ellipse at 30% 20%,color-mix(in srgb,var(--accent) 9%,transparent),transparent 55%),var(--bg)}
.gate{width:min(980px,100%);display:grid;grid-template-columns:minmax(160px,300px) minmax(0,1fr);gap:clamp(24px,5vw,56px);
align-items:center;padding:clamp(20px,4vw,40px);border:1px solid var(--line);position:relative;
background:color-mix(in srgb,var(--surface) 72%,transparent);backdrop-filter:blur(10px);box-shadow:var(--glow);
clip-path:polygon(0 0,calc(100% - 22px) 0,100% 22px,100% 100%,22px 100%,0 calc(100% - 22px))}
.frame{position:relative;aspect-ratio:1;border:1px solid var(--line);background:var(--surface);overflow:hidden}
.frame img{width:100%;height:100%;object-fit:contain;padding:14%;filter:drop-shadow(var(--glow))}
.frame::after{content:"";position:absolute;inset:0;pointer-events:none;
background:repeating-linear-gradient(0deg,rgba(0,0,0,.18) 0 1px,transparent 1px 3px),
radial-gradient(ellipse at center,transparent 55%,color-mix(in srgb,var(--bg) 70%,transparent) 100%)}
.frame::before{content:"";position:absolute;inset:8px;border:1px solid var(--line-faint);z-index:1}
.body{display:grid;gap:18px;min-width:0}
.label{margin:0;color:var(--accent-soft);font-family:var(--font-mono);font-size:.72rem;font-weight:600;letter-spacing:.18em;
text-transform:uppercase;display:flex;align-items:center;gap:10px}
.label::before{content:"";width:8px;height:8px;background:var(--accent);box-shadow:var(--glow)}
.bad .label{color:var(--danger)} .bad .label::before{background:var(--danger);box-shadow:0 0 14px var(--danger)}
h1{margin:0;font-family:var(--font-display);font-weight:800;text-transform:uppercase;letter-spacing:.01em;
font-size:clamp(2.2rem,3.4vw + 1rem,4.2rem);line-height:.95;overflow-wrap:anywhere;text-shadow:0 0 22px color-mix(in srgb,var(--accent) 30%,transparent)}
p{margin:0;max-width:56ch}
.lede{font-size:clamp(1.05rem,.45vw + .98rem,1.28rem)}
.muted{color:var(--muted);font-size:.95rem}
code{font-family:var(--font-mono);font-size:.92em;color:var(--accent-soft)}
.btn,form button{display:inline-flex;align-items:center;min-height:48px;padding:0 22px;font-family:var(--font-mono);font-size:.72rem;
font-weight:700;letter-spacing:.16em;text-transform:uppercase;cursor:pointer;background:var(--accent);color:var(--on-accent);
border:1px solid var(--accent);clip-path:polygon(0 0,calc(100% - var(--notch)) 0,100% var(--notch),100% 100%,var(--notch) 100%,0 calc(100% - var(--notch)))}
.foot{border-top:1px solid var(--line-faint);padding-top:14px;color:var(--muted);font-family:var(--font-mono);font-size:.64rem;
letter-spacing:.18em;text-transform:uppercase}
@media (max-width:720px){.gate{grid-template-columns:1fr}.frame{max-width:160px}}
"""

# Inline styles, the inline emblem, nothing else (a page that posts a form adds its target).
CSP = "default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"


def _style(face):
    if face:
        return STYLE.replace("__BIG_SHOULDERS__", BIG_SHOULDERS_WOFF2_B64)
    return re.sub(r"@font-face\{[^}]*\}\n", "", STYLE, count=1)


def page(title, heading, words=(), ok=True, label="Bromigos · this computer", note=None, form=None, csp=CSP, face=True):
    """A whole page, as bytes. `words`: paragraphs (the first is the lede); `note`: a muted line;
    `form`: trusted markup of this program's own (escape what goes in it); everything else is
    escaped here. `face`: embed the display face (off for a page that is gone in a moment and whose
    text a check reads, like the GitHub hand-off; the heading then uses the installed fallbacks)."""
    e = html.escape
    paras = "".join(f'<p class="{"lede" if i == 0 else ""}">{e(w)}</p>' for i, w in enumerate(words))
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'><meta name=referrer content=no-referrer>"
            f"<meta http-equiv=Content-Security-Policy content=\"{csp.replace(chr(34), '')}\">"
            f"<title>{e(title)}</title><style>{_style(face)}</style></head>"
            f"<body><main class=\"gate{'' if ok else ' bad'}\">"
            f"<div class=frame><img alt=\"Bromigos\" src=\"data:image/png;base64,{LOGO_PNG_B64}\"></div>"
            f"<div class=body><p class=label>{e(label)}</p><h1>{e(heading)}</h1>{paras}"
            + (form or "")
            + (f"<p class=muted>{e(note)}</p>" if note else "")
            + "<p class=foot>Served by this computer, on 127.0.0.1 · not by the internet</p>"
            "</div></main></body></html>").encode("utf-8")
