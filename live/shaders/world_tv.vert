#version 330 core
// A quad in the frame, given by its four corners in render px (top-left origin):
// a world's TV set, its glass, or the light the glass spills around it.
layout(location = 0) in vec2 a_corner;    // (0,0) (1,0) (0,1) (1,1): which corner
uniform vec2 u_c0;   // top-left
uniform vec2 u_c1;   // top-right
uniform vec2 u_c2;   // bottom-right
uniform vec2 u_c3;   // bottom-left
uniform vec2 u_res;
uniform float u_grow;    // px added round the quad's box (the spill)
out vec2 v_px;
void main() {
    vec2 lo = min(min(u_c0, u_c1), min(u_c2, u_c3)) - u_grow;
    vec2 hi = max(max(u_c0, u_c1), max(u_c2, u_c3)) + u_grow;
    vec2 p = mix(lo, hi, a_corner);
    v_px = p;
    gl_Position = vec4(p.x / u_res.x * 2.0 - 1.0, 1.0 - p.y / u_res.y * 2.0, 0.0, 1.0);
}
