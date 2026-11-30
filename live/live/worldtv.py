"""A world's TV: Den TV on a screen that belongs in the scene (docs/theming.md, "A world's TV").

A world opts in with a `[tv]` table in its live/world.toml. The live layer draws the set
(an optional cut-out), then Den TV's picture on its glass: a quad given by its four
corners in plate pixels, so a set seen at an angle shows its picture in perspective. The
channels, the remote, the hover menu, the guide and the CLI are Den TV's own (live/tv.py):
the world's screen is the den's big monitor, and the den's two small screens aren't there.

  [tv]
  glass = [[x, y], [x, y], [x, y], [x, y]]   # the glass: top-left, top-right, bottom-right, bottom-left
  depth = 41                # where it sits among the layers (and moves with them)
  kind = "crt"              # "crt": a tube's curve and scanlines; "flat": a panel
  set = "live/actors/tv-set.webp"   # optional: the set's art, cut out, drawn at `rect`
  rect = [x, y, w, h]
  name = "the porch set"    # what the hover menu and the CLI call it
  host = "keeper"           # who hosts the guide here: "static" (the default) or "keeper"
  tint = 0.2                # how far the picture leans to `light`
  light = [r, g, b]         # the world's light (default: the theme's primary)
  spill = 0.35              # the light the playing glass throws round it
  fog = 0.35                # under a split world's surface: how much fog reaches it

On its own channel the glass isn't drawn at all, so the scene is as painted. Without a
`[tv]` table a world has no TV, and Den TV plays only in the den.
"""
import os

import numpy as np
from OpenGL import GL

from . import glkit

SCREEN = "big"               # the world's screen is the den's big monitor (lib/bromigos_tv.py SCREENS)


def homography(corners):
    """The 3x3 matrix taking the unit square's (0,0) (1,0) (1,1) (0,1) to `corners`."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = corners
    dx1, dx2, dx3 = x1 - x2, x3 - x2, x0 - x1 + x2 - x3
    dy1, dy2, dy3 = y1 - y2, y3 - y2, y0 - y1 + y2 - y3
    if abs(dx3) < 1e-9 and abs(dy3) < 1e-9:              # a parallelogram: affine
        g = h = 0.0
    else:
        den = dx1 * dy2 - dx2 * dy1
        g = (dx3 * dy2 - dx2 * dy3) / den
        h = (dx1 * dy3 - dx3 * dy1) / den
    a, b, c = x1 - x0 + g * x1, x3 - x0 + h * x3, x0
    d, e, f = y1 - y0 + g * y1, y3 - y0 + h * y3, y0
    return np.array([[a, b, c], [d, e, f], [g, h, 1.0]], dtype=np.float64)


def check(t):
    """The [tv] table's problems, as messages (empty when it's fine)."""
    out = []
    g = t.get("glass")
    if not (isinstance(g, list) and len(g) == 4 and all(isinstance(p, list) and len(p) == 2 for p in g)):
        out.append("glass: four [x, y] corners (top-left, top-right, bottom-right, bottom-left)")
    if t.get("kind", "crt") not in ("crt", "flat"):
        out.append('kind: "crt" or "flat"')
    if t.get("host", "static") not in ("static", "keeper"):
        out.append('host: "static" or "keeper"')
    if t.get("set") and not (isinstance(t.get("rect"), list) and len(t["rect"]) == 4):
        out.append("set needs rect = [x, y, w, h]")
    return out


class Prop:
    """The set and its glass, drawn among the world's layers at `depth`."""

    is_tv = True

    def __init__(self, world, t):
        bad = check(t)
        if bad:
            raise ValueError("[tv] " + "; ".join(bad))
        self.world = world
        self.t = t
        self.depth = float(t.get("depth", 40.5))
        self.glass = [tuple(float(v) for v in p) for p in t["glass"]]
        self.crt = t.get("kind", "crt") == "crt"
        self.name = str(t.get("name") or "the set")
        self.host = t.get("host", "static")
        self.set_tex = None
        self.rect = None
        if t.get("set"):
            from .world import load_rgba
            px, w, h = load_rgba(os.path.join(world.root, t["set"]))
            self.set_tex = glkit.texture_rgba(np.ascontiguousarray(px), w, h, GL.GL_RGBA)
            self.rect = tuple(float(v) for v in t["rect"])
        self.prog = glkit.program("world_tv.vert", "world_tv.frag")
        self.prog.cache = {}
        self.vao = GL.glGenVertexArrays(1)
        self.vbo = GL.glGenBuffers(1)
        GL.glBindVertexArray(self.vao)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo)
        quad = np.array([0, 0, 1, 0, 0, 1, 1, 1], dtype=np.float32)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, quad.nbytes, quad, GL.GL_STATIC_DRAW)
        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, 0, None)
        GL.glBindVertexArray(0)
        self.blank = glkit.texture_rgba(np.zeros((2, 2, 4), np.uint8), 2, 2, GL.GL_RGBA)

    # ---- where it is, in render px (the frame's, top-left origin), with its parallax
    def _px(self, pts):
        w = self.world
        ox, oy = w._par(self.depth)
        return [(x * w.sx + ox, y * w.sy + oy) for x, y in pts]

    def glass_px(self):
        return self._px(self.glass)

    def bbox_px(self):
        """The glass's box in render px: Den TV's pointer and hover menu (TV.layout)."""
        c = self.glass_px()
        xs, ys = [p[0] for p in c], [p[1] for p in c]
        return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

    # ---- drawing (the world's GL context; the target the world is drawing into)
    def _quad(self, p, corners, grow=0.0):
        for k, c in zip(("u_c0", "u_c1", "u_c2", "u_c3"), corners):
            p.f(k, float(c[0]), float(c[1]))
        p.f("u_grow", float(grow))
        inv = np.linalg.inv(homography(corners)).astype(np.float32)
        GL.glUniformMatrix3fv(p.loc("u_inv"), 1, GL.GL_TRUE, inv)
        GL.glBindVertexArray(self.vao)
        GL.glDrawArrays(GL.GL_TRIANGLE_STRIP, 0, 4)
        GL.glBindVertexArray(0)

    def draw(self, t, tvu):
        w = self.world
        p = self.prog
        p.use()
        p.f("u_res", float(w.w), float(w.h))
        p.f("u_grade", *w.grade)
        p.f("u_lift", *w.lift)
        p.f("u_flash", float(w.flash))
        p.f("u_time", float(t))
        p.f("u_calm", 1.0 if w.calm else 0.0)
        wt = w.water
        p.f("u_fog", w.surface_y * w.sy, float(wt.get("fog_distance", 260)) * w.sy, 1.0 if w.split else 0.0,
            float(self.t.get("fog", wt.get("fog_actors", 0.6))))
        p.f("u_fogcol", *[float(x) for x in wt.get("fog", glkit.T.rgb("panel"))])
        p.f("u_alpha", 1.0)
        p.i("u_tex", 0)
        p.i("u_osd", 1)
        # the set: art, lit by the hour like the layers
        if self.set_tex is not None:
            x, y, rw, rh = self.rect
            p.i("u_mode", 0)
            GL.glActiveTexture(GL.GL_TEXTURE0)
            GL.glBindTexture(GL.GL_TEXTURE_2D, self.set_tex)
            self._quad(p, self._px([(x, y), (x + rw, y), (x + rw, y + rh), (x, y + rh)]))
        if not tvu or SCREEN not in tvu["tv"]:
            return
        tv, tune = tvu["tv"][SCREEN], tvu["tune"][SCREEN]   # (on, picture, aspect, tint), (static, osd, -, -)
        if tv[0] < 0.5 and tune[0] <= 0.0 and tune[1] < 0.5:
            return                                        # its own channel: the set as painted
        corners = self.glass_px()
        gx = np.hypot(corners[1][0] - corners[0][0], corners[1][1] - corners[0][1])
        gy = np.hypot(corners[3][0] - corners[0][0], corners[3][1] - corners[0][1])
        p.f("u_size", float(gx), float(gy))
        light = self.t.get("light") or glkit.T.rgb("primary")
        p.f("u_tint", *[float(v) for v in light])
        p.f("u_tv", float(tv[0]), float(tv[1]), float(tv[2]), float(self.t.get("tint", 0.2)) if tv[0] > 0.5 else 0.0)
        p.f("u_tune", *[float(v) for v in tune])
        p.i("u_crt", 1 if self.crt else 0)
        p.f("u_spill", float(self.t.get("spill", 0.35)))
        GL.glActiveTexture(GL.GL_TEXTURE0)
        GL.glBindTexture(GL.GL_TEXTURE_2D, tvu["tvtex"].get(SCREEN) or self.blank)
        GL.glActiveTexture(GL.GL_TEXTURE1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, tvu["osd"].get(SCREEN) or self.blank)
        GL.glActiveTexture(GL.GL_TEXTURE0)
        p.i("u_mode", 1)
        self._quad(p, corners)
        if tv[1] > 0.5 and float(self.t.get("spill", 0.35)) > 0.0 and not w.calm:
            GL.glBlendFunc(GL.GL_ONE, GL.GL_ONE)
            p.i("u_mode", 2)
            self._quad(p, corners, grow=max(gx, gy) * 0.9)
            GL.glBlendFunc(GL.GL_ONE, GL.GL_ONE_MINUS_SRC_ALPHA)

    # ---- the hover menu, over the finished frame (as the den draws it: live/scene.py)
    def draw_hint(self, fbo, tv):
        got = tv.hint_texture(self.world.sf)
        if not got:
            return
        from .scene import Background
        w = self.world
        if getattr(self, "_hint_prog", None) is None:
            self._hint_prog = glkit.Program(Background._HINT_VS, Background._HINT_FS)
        tex, (x, y, rw, rh) = got
        vx, vy = w.view
        sf = w.sf
        hp = self._hint_prog
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, fbo)
        GL.glViewport(0, 0, w.w, w.h)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_ONE, GL.GL_ONE_MINUS_SRC_ALPHA)
        hp.use()
        hp.f("u_rect", x * sf + vx, y * sf + vy, rw * sf, rh * sf)
        hp.f("u_res", float(w.w), float(w.h))
        GL.glActiveTexture(GL.GL_TEXTURE0)
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        hp.i("u_tex", 0)
        GL.glBindVertexArray(self.vao)                     # the same unit quad, a_pos at location 0
        GL.glDrawArrays(GL.GL_TRIANGLE_STRIP, 0, 4)
        GL.glBindVertexArray(0)
        GL.glDisable(GL.GL_BLEND)
