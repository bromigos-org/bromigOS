#version 330 core
// A world's TV (live/worldtv.py): Den TV's picture on a screen that belongs in the scene.
// u_mode 0: the set itself (art, graded by the clock like a layer).
// u_mode 1: the glass: the picture through a tube (crt) or a panel (flat), snow until
//           there's a frame, the channel change's static and the OSD over it. It gives
//           light, so the hour doesn't dim it.
// u_mode 2: the light the playing glass spills round it, added.
in vec2 v_px;
out vec4 o;
uniform int u_mode;
uniform mat3 u_inv;          // render px -> the quad's uv (a homography: the glass in perspective)
uniform vec2 u_size;         // the glass's size in render px (scanlines, feathering)
uniform sampler2D u_tex;     // the set's art, or the picture
uniform sampler2D u_osd;     // the OSD (premultiplied), when u_tune.y > 0.5
uniform vec4 u_tv;           // on, has a picture, aspect over the glass's, tint amount
uniform vec4 u_tune;         // static 0..1, has an OSD, -, -
uniform vec3 u_tint;         // the colour the picture leans to (the world's light)
uniform int u_crt;           // 1: a tube (curve, scanlines); 0: a flat panel
uniform float u_spill;       // how much light the glass spills
uniform vec4 u_grade;        // the hour's light (r, g, b, twilight)
uniform vec3 u_lift;
uniform float u_flash;
uniform float u_time;
uniform float u_calm;
uniform vec4 u_fog;          // surface y px, fog distance px, on, how much reaches the TV
uniform vec3 u_fogcol;
uniform float u_alpha;       // fades the glass in and out
#include world_common

vec2 quad_uv(vec2 px) {
    vec3 h = u_inv * vec3(px, 1.0);
    return h.xy / h.z;
}

vec3 fogged(vec3 c, float a, vec2 px) {
    if (u_fog.z > 0.5 && px.y > u_fog.x) {
        float f = 1.0 - exp(-(px.y - u_fog.x) / u_fog.y);
        c = mix(c, u_fogcol * a, f * u_fog.w);
    }
    return c;
}

vec3 picture(vec2 uv, vec2 px, out float inside) {
    vec2 q = uv * 2.0 - 1.0;
    if (u_crt == 1) q *= 1.0 + dot(q, q) * 0.06;        // the tube bulges
    vec2 t = q * 0.5 + 0.5;
    if (u_tv.z < 1.0) t.x = (t.x - 0.5) / u_tv.z + 0.5;  // fitted, never stretched
    else if (u_tv.z > 1.0) t.y = (t.y - 0.5) * u_tv.z + 0.5;
    inside = step(0.0, t.x) * step(t.x, 1.0) * step(0.0, t.y) * step(t.y, 1.0);
    vec3 v;
    if (u_tv.y > 0.5) {
        v = texture(u_tex, clamp(t, 0.0, 1.0)).rgb * inside;
        v += textureLod(u_tex, clamp(t, 0.0, 1.0), 3.0).rgb * 0.12 * inside;
    } else {
        vec2 cell = floor(uv * u_size * 0.7);
        v = vec3(w_hash2(cell + w_hwrap(floor(u_time * 24.0)) * (1.0 - u_calm) * 17.0) * 0.32);
        inside = 1.0;
    }
    float l = dot(v, vec3(0.3, 0.59, 0.11));
    v = mix(v, u_tint * l * 1.15, u_tv.w);
    if (u_crt == 1) {
        float sl = 0.86 + 0.14 * cos(uv.y * u_size.y * 3.14159);     // a dark line every other row
        float vig = clamp(1.0 - dot(q * q, vec2(0.22, 0.3)), 0.0, 1.0);
        v *= sl * (0.68 + 0.32 * vig);
    } else {
        v *= 0.96 + 0.04 * (1.0 - uv.y);                            // a panel's faint sheen
    }
    return v * 1.35;                // a lit screen in a night scene: brighter than what's round it
}

void main() {
    vec2 px = v_px;
    vec2 uv = quad_uv(px);
    if (u_mode == 0) {
        if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) discard;
        vec4 s = texture(u_tex, uv);
        vec3 c = (s.rgb * u_grade.rgb + u_lift * s.a) * (1.0 + u_flash);
        o = vec4(fogged(c, s.a, px), s.a);
        return;
    }
    // how far outside the glass, in its own px (0 inside)
    vec2 out_px = max(abs(uv - 0.5) - 0.5, 0.0) * u_size;
    float edge = length(out_px);
    if (u_mode == 2) {
        if (u_tv.y < 0.5) discard;
        vec3 avg = textureLod(u_tex, vec2(0.5), 8.0).rgb;
        float r = max(u_size.x, u_size.y);
        float g = exp(-edge / (r * 0.3)) * smoothstep(0.0, 2.0, edge);
        g *= 1.0 - smoothstep(0.45, 0.8, edge / r);           // gone well inside the quad's box
        o = vec4(fogged(avg * g * u_spill * u_alpha, 0.0, px), 0.0);
        return;
    }
    // the glass, feathered across its edge (inner < 0 outside it)
    vec2 inner = min(uv, 1.0 - uv) * u_size;
    float m = smoothstep(-1.0, 1.0, min(inner.x, inner.y));
    if (m <= 0.0) discard;
    vec2 uc = clamp(uv, 0.0, 1.0);
    float inside;
    vec3 c = vec3(0.0);
    float a = 0.0;
    if (u_tv.x > 0.5) {
        c = picture(uc, px, inside);
        a = 1.0;
    }
    if (u_tune.x > 0.0) {                                   // changing channel: static
        float n = w_hash2(floor(uc * u_size * vec2(0.6, 1.0)) + w_hwrap(floor(u_time * 30.0)) * 7.0);
        c = mix(c, u_tint * (0.15 + n * 0.85) * 0.8, u_tune.x);
        a = max(a, u_tune.x);
    }
    if (u_tune.y > 0.5) {                                   // the OSD: the channel, the volume
        vec4 os = texture(u_osd, uc);
        c = c * (1.0 - os.a) + os.rgb * 1.1;
        a = max(a, os.a);
    }
    a *= m * u_alpha;
    c *= m * u_alpha;
    // the glass gives light: only fog (under water) dims it, and only partly
    o = vec4(fogged(c, a, px), a);
}
