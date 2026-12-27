//! Draws the avatar with OpenGL inside the hub's own window. Small on purpose: one mesh, one shader, one shadow.
use crate::avatar::{Avatar, Frame};
use anyhow::{Context, Result, anyhow, ensure};
use eframe::glow::{self, HasContext};
use std::path::{Path, PathBuf};

type Gl = glow::Context;
const SHADOW: i32 = 2048;
const SAMPLES: i32 = 8;
/// Dots along one side of the picture that holds the light on the skin.
const UNDER: i32 = 1024;
/// Bytes for each hair in the avatar file.
const STRAND: i32 = 48;
/// Points along one hair, two for each side.
const HAIR_POINTS: i32 = 8;

const VERTEX: &str = r#"#version 330 core
layout(location=0) in vec3 at; layout(location=1) in vec3 facing; layout(location=2) in vec2 uv_in; layout(location=3) in uvec4 b0; layout(location=4) in uvec4 b1;
layout(location=5) in vec4 w0; layout(location=6) in vec4 w1; layout(location=7) in vec4 tint_in; layout(location=8) in vec2 kind_in; layout(location=9) in vec4 open_in;
uniform vec4 bones[381]; uniform mat4 view; uniform mat4 lamp;
out vec3 P; out vec3 N; out vec2 uv; out vec4 tint; out vec2 kind; out vec4 L; out vec4 open;
void main() {
  vec4 r0 = vec4(0), r1 = vec4(0), r2 = vec4(0);
  for (int i = 0; i < 4; i++) {
    int a = int(b0[i]) * 3, b = int(b1[i]) * 3;
    r0 += w0[i] * bones[a] + w1[i] * bones[b]; r1 += w0[i] * bones[a + 1] + w1[i] * bones[b + 1]; r2 += w0[i] * bones[a + 2] + w1[i] * bones[b + 2];
  }
  vec4 q = vec4(at, 1); P = vec3(dot(r0, q), dot(r1, q), dot(r2, q)); N = vec3(dot(r0.xyz, facing), dot(r1.xyz, facing), dot(r2.xyz, facing));
  uv = uv_in; tint = tint_in; kind = kind_in; open = open_in; L = lamp * vec4(P + normalize(N) * .22, 1); gl_Position = view * vec4(P, 1);
}"#;

/// The light on the skin, laid out flat like the skin picture, so it can be spread the way it spreads under real skin.
const GLOW_F: &str = r#"
in vec3 P; in vec3 N; in vec2 uv; in vec4 tint; in vec2 kind; in vec4 L; in vec4 open; uniform vec3 collar; out vec4 color;
void main() {
  vec3 n = normalize(N); float s = lit(L), ao = open.x * open.x * .35 + open.x * .65; vec3 sum = room(n, collar) * ao;
  for (int i = 0; i < 4; i++) sum += lamp_[i] * max(dot(n, dir[i]), 0.) * (i == 0 ? s : open[i]) / 1.6;
  color = vec4(sum * lights, 1);
}"#;
/// How far light travels inside skin, measured by NVIDIA (d'Eon and Luebke, GPU Gems 3): red far, green less, blue hardly.
const SPREAD_F: &str = r#"#version 330 core
in vec2 uv; uniform sampler2D image; uniform vec2 dots; uniform float mm; out vec4 color;
const vec4 p[6] = vec4[6](vec4(.0064, .233, .455, .649), vec4(.0484, .100, .336, .344), vec4(.187, .118, .198, 0.), vec4(.567, .113, .007, .007), vec4(1.99, .358, .004, 0.), vec4(7.41, .078, 0., 0.));
void main() {
  vec3 sum = vec3(0), all = vec3(0); float any = 0.;
  for (int i = -10; i <= 10; i++) {
    vec4 t = texture(image, uv + dots * float(i)); float r = float(i) / mm; vec3 w = vec3(0); for (int k = 0; k < 6; k++) { float v = p[k].x + .09; w += p[k].yzw * exp(-r * r / (2. * v)) / sqrt(v); }
    sum += w * t.rgb * t.a; all += w * t.a; any = max(any, t.a);
  }
  color = any > 0. ? vec4(sum / max(all, vec3(1e-5)), 1) : vec4(0);
}"#;

/// One hair: rooted in a triangle of the skin, read from the points the face has already moved.
const STRAND_V: &str = r#"#version 330 core
layout(location=0) in uvec3 root; layout(location=1) in vec3 shape; layout(location=2) in vec3 lean; layout(location=3) in vec3 extra;
uniform usamplerBuffer body; uniform int stride; uniform vec4 bones[381]; uniform mat4 view; uniform mat4 lamp; uniform vec3 eye; uniform float dot_size; uniform float stout;
out vec3 P; out vec3 T; out vec3 N; out vec4 L; out float along; flat out float luck; flat out vec2 uv; flat out float beard; flat out vec3 reach;
uint word(int i) { return texelFetch(body, i).r; }
vec3 three(int i) { return uintBitsToFloat(uvec3(word(i), word(i + 1), word(i + 2))); }
void main() {
  ivec3 r = ivec3(root) * stride; vec3 w = vec3(1. - shape.x - shape.y, shape.xy);
  vec3 p = w.x * three(r.x) + w.y * three(r.y) + w.z * three(r.z), n = normalize(w.x * three(r.x + 3) + w.y * three(r.y + 3) + w.z * three(r.z + 3));
  vec4 r0 = vec4(0), r1 = vec4(0), r2 = vec4(0);
  for (int k = 0; k < 2; k++) { uint b = word(r.x + 8 + k), v = word(r.x + 10 + k); for (int i = 0; i < 4; i++) { int a = int((b >> (8 * i)) & 255u) * 3; float g = float((v >> (8 * i)) & 255u) / 255.; r0 += g * bones[a]; r1 += g * bones[a + 1]; r2 += g * bones[a + 2]; } }
  uint o = word(r.x + 15); reach = vec3((o >> 8) & 255u, (o >> 16) & 255u, (o >> 24) & 255u) / 255.;
  float t = float(gl_VertexID / 2) / 3., side = float(gl_VertexID & 1) * 2. - 1.; vec3 from = normalize(n + lean), q = p + shape.z * (from * t + (lean - from) * t * t * .5), d = from + (lean - from) * t;
  vec4 h = vec4(q, 1); P = vec3(dot(r0, h), dot(r1, h), dot(r2, h)); T = normalize(vec3(dot(r0.xyz, d), dot(r1.xyz, d), dot(r2.xyz, d))); N = normalize(vec3(dot(r0.xyz, n), dot(r1.xyz, n), dot(r2.xyz, n)));
  beard = floor(extra.x * .5); luck = fract(extra.x); vec3 v = eye - P; float px = length(v) * dot_size; float thick = (beard > 1.5 ? .013 : mix(.021, .017, beard)) * (1. - .7 * t) * stout;
  P += normalize(cross(T, v)) * side * .5 * max(thick, .42 * px); along = t; uv = extra.yz; L = lamp * vec4(P + N * .3, 1); gl_Position = view * vec4(P, 1);
}"#;

/// The room: one big soft lamp in front, the screen on the other side, two coloured lights behind.
const LIGHT: &str = r#"#version 330 core
uniform sampler2DShadow shade; uniform vec3 eye; uniform float lights;
const vec3 dir[4] = vec3[4](vec3(-.538, .478, .694), vec3(.743, .131, .656), vec3(.651, .390, -.651), vec3(-.755, .330, -.566));
const vec3 lamp_[4] = vec3[4](vec3(2.05, 1.97, 1.88), vec3(.44, .47, .56), vec3(.80, .54, 1.12), vec3(.40, .62, 1.10));
const vec2 disc[16] = vec2[16](vec2(-.94, -.40), vec2(.95, -.77), vec2(-.09, -.93), vec2(.34, .29), vec2(-.92, .46), vec2(-.82, -.88), vec2(-.38, .28), vec2(.97, .76), vec2(.44, -.98), vec2(.54, -.47), vec2(-.26, -.42), vec2(.79, .19), vec2(-.24, .997), vec2(-.81, .91), vec2(.20, .79), vec2(.14, -.14));
float luck_(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(.06711056, .00583715)))); }
float lit(vec4 L) { vec3 q = L.xyz / L.w * .5 + .5; float a = luck_(gl_FragCoord.xy) * 6.2832, c = cos(a), z = sin(a), s = 0.; mat2 turn = mat2(c, z, -z, c); for (int i = 0; i < 16; i++) s += texture(shade, vec3(q.xy + turn * disc[i] * 4.2 / 2048., q.z - .0011)); return s / 16.; }
float shine(vec3 n, vec3 v, vec3 l, float rough) { vec3 h = normalize(v + l); float a = rough * rough, nh = max(dot(n, h), 0.), nv = max(dot(n, v), .05), nl = max(dot(n, l), 0.), d = nh * nh * (a * a - 1.) + 1.; float k = a * .5; return a * a / (3.1416 * d * d) * nl / (4. * (nv * (1. - k) + k) * (nl * (1. - k) + k)); }
vec3 around(vec3 r, float rough) { float w = mix(.05, .6, rough); vec2 a = r.xy / max(r.z, .2); float box = smoothstep(.55 + w, .55 - w, abs(a.x + .78)) * smoothstep(.6 + w, .6 - w, abs(a.y - .72)) * step(0., r.z), screen = smoothstep(.45 + w, .45 - w, abs(a.x - .95)) * smoothstep(.32 + w, .32 - w, abs(a.y - .1)) * step(0., r.z); return vec3(.05, .05, .06) * (1. + r.y) + box * vec3(2.6, 2.45, 2.3) + screen * vec3(.5, .6, .9); }
vec3 room(vec3 n, vec3 cloth) { return mix(vec3(.11, .10, .12) * .75 + pow(cloth, vec3(2.2)) * .35, vec3(.30, .31, .34), n.y * .5 + .5); }
vec3 film(vec3 x) { x *= .82; return pow(clamp((x * (2.51 * x + .03)) / (x * (2.43 * x + .59) + .14), 0., 1.), vec3(1. / 2.2)); }
"#;

const FRAGMENT: &str = r#"
in vec3 P; in vec3 N; in vec2 uv; in vec4 tint; in vec2 kind; in vec4 L; in vec4 open;
uniform sampler2D skin; uniform sampler2D cloth; uniform sampler2D relief; uniform sampler2D glow; uniform vec3 collar; uniform float clay; uniform vec3 iris[2];
out vec4 color;
vec2 any2(vec2 p) { return fract(sin(vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)))) * 43758.5453); }
/// Pores: a small dent at a random place in every square of about a millimetre.
float pore(vec2 q) { vec2 c = floor(q), f = q - c; float d = 9.; for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { vec2 g = vec2(x, y), o = any2(c + g); d = min(d, length(g + .15 + .7 * o - f) + .25 * any2(c + g + 7.).x); } return smoothstep(.12, .5, d); }
vec3 bump(vec3 n, sampler2D map, float deep) {
  vec2 dx = dFdx(uv), dy = dFdy(uv); float h = texture(map, uv).r; vec3 px = dFdx(P), py = dFdy(P); vec3 a = cross(py, n), b = cross(n, px); float det = dot(px, a);
  vec3 g = sign(det) * ((texture(map, uv + dx).r - h) * a + (texture(map, uv + dy).r - h) * b) * deep; return normalize(abs(det) * n - g);
}
void main() {
  vec3 px = dFdx(P), py = dFdy(P); vec2 ux = dFdx(uv), uy = dFdy(uv); float det = ux.x * uy.y - ux.y * uy.x; vec3 tu = normalize((px * uy.y - py * ux.y) * sign(det) + 1e-9), tv = normalize((py * ux.x - px * uy.x) * sign(det) + 1e-9); vec2 cell = uv * 4096. / 62. * 9.; float tiny = max(length(dFdx(cell)), length(dFdy(cell)));
  vec3 n = normalize(N); if (!gl_FrontFacing) n = -n; vec3 v = normalize(eye - P), smooth_ = n, base; float rough = tint.a, fresnel = .04, fuzz = 0., is_skin = 0., wet = 0., dent = 1.; vec3 soak = vec3(0.);
  if (kind.x < .5) {
    base = pow(texture(skin, uv, -.6).rgb, vec3(2.2)); vec3 r = texture(relief, uv, -.4).rgb; float wide = textureLod(relief, uv, 5.).r; wet = r.b; rough = r.g; dent = clamp(1. + (r.r - wide) * 1.5, .55, 1.12);
    n = bump(n, relief, .045); fresnel = .028; is_skin = 1. - wet; soak = vec3(.16, .08, .05) * is_skin;
    float show = is_skin * smoothstep(1.1, .35, tiny) * smoothstep(.15, .6, dot(smooth_, v));
    if (show > .01) { float e = .12, h = pore(cell), a = pore(cell + vec2(e, 0)) - h, b = pore(cell + vec2(0, e)) - h; n = normalize(n - (tu * a + tv * b) * .32 * show); dent *= mix(1., .91 + .09 * h, show); }
    if (wet > .02 && iris[0].z > 0.) {
      // two layers, as in a real eye: a clear wet dome in front, the iris a little way behind it
      vec3 I = distance(uv, iris[0].xy) < distance(uv, iris[1].xy) ? iris[0] : iris[1]; vec2 q = (uv - I.xy) / I.z; float d = length(q), inside = smoothstep(1.06, .92, d);
      vec3 dome = normalize(smooth_ + (tu * q.x + tv * q.y) * .80 * smoothstep(1.35, .9, d)), ray = refract(-v, dome, 1. / 1.376); vec2 shift = vec2(dot(ray, tu), dot(ray, tv)) / max(-dot(ray, smooth_), .35) * .24 * inside, at = q + shift; float r_ = length(at);
      vec3 e = pow(texture(skin, I.xy + at * I.z, -1.).rgb, vec3(2.2)); vec2 to = vec2(dot(tu, dir[0]), dot(tv, dir[0]));
      e *= mix(1., 1. + .85 * clamp(.25 - dot(at, to), 0., 1.), inside); e *= mix(1., .10, smoothstep(.40, .31, r_) * inside); e *= 1. - .55 * smoothstep(.74, .98, r_) * smoothstep(1.25, 1.0, d);
      float lid = textureLod(relief, uv + vec2(0, -.0022), 4.6).b, rim = textureLod(relief, uv, 3.6).b; e *= mix(.38, 1., smoothstep(.30, .92, lid)) * mix(.62, 1., smoothstep(.45, .95, rim));
      base = mix(base, e, wet); n = normalize(mix(n, dome, wet)); smooth_ = n; rough = mix(rough, .16, wet);
    }
  } else if (kind.x < 1.5) { base = pow(texture(cloth, uv).rgb, vec3(2.2)); n = bump(n, cloth, .10); fuzz = .30; fresnel = .02; rough = .95; }
  else if (tint.r > .99) { base = pow(collar, vec3(2.2)); fuzz = .22; fresnel = .02; }
  else base = pow(tint.rgb, vec3(2.2));
  if (clay > .5) { base = vec3(.42, .45, .49) * (kind.x > .5 ? .55 : 1.); if (kind.x > 1.5 && tint.r < .5) base = vec3(.06); is_skin = 0.; wet = 0.; soak = vec3(.05); n = smooth_; dent = 1.; rough = .6; }
  float s = lit(L), ao = open.x * open.x * .35 + open.x * .65; vec3 cast = mix(vec3(s), vec3(mix(s, sqrt(s), .45), s, s), is_skin), sum = vec3(0), gloss = vec3(0), light = vec3(0);
  vec3 nr = normalize(mix(n, smooth_, .75)), ng = normalize(mix(n, smooth_, .35));
  for (int i = 0; i < 4; i++) {
    vec3 nl = is_skin > .5 ? vec3(dot(nr, dir[i]), dot(ng, dir[i]), dot(n, dir[i])) : vec3(dot(n, dir[i])); vec3 soft = max((nl + soak) / (1. + soak), 0.); soft *= i == 0 ? cast : vec3(open[i]);
    light += lamp_[i] * lights * soft / 1.6;
    float edge = fresnel + (1. - fresnel) * pow(1. - max(dot(v, normalize(v + dir[i])), 0.), 5.); float lobe = is_skin > .5 ? mix(shine(n, v, dir[i], rough), shine(ng, v, dir[i], rough * 1.55), .55) : shine(n, v, dir[i], max(rough, .14)); gloss += lamp_[i] * lights * edge * lobe * (i == 0 ? s : open[i] * (i > 1 ? 1. - .45 * is_skin : 1.)) * 1.5;
  }
  vec3 bounce = mix(vec3(ao), pow(vec3(ao), vec3(.7, 1., 1.1)), is_skin); light += room(n, collar) * bounce * lights;
  // the picture of the skin goes on after the light has spread, because it is a photo and already shows spread light
  if (is_skin > .01 && clay < .5) light = mix(light, texture(glow, uv).rgb, vec3(.85, .62, .45) * is_skin);
  sum += base * light; sum += base * fuzz * pow(1. - max(dot(n, v), 0.), 2.5) * 1.3 * ao * lights;
  if (rough < .5 || wet > .3) { vec3 m = wet > .3 ? smooth_ : n; float f = .04 + .96 * pow(1. - max(dot(m, v), 0.), 5.); gloss += around(reflect(-v, m), rough) * f * ao * (wet > .3 ? 4.5 * open.x : 1.) * lights; }
  color = vec4(film(sum * dent + gloss * mix(1., dent * dent, is_skin)), 1);
}"#;

const STRAND_F: &str = r#"
in vec3 P; in vec3 T; in vec3 N; in vec4 L; in float along; flat in float luck; flat in vec2 uv; flat in float beard; flat in vec3 reach;
uniform sampler2D skin; uniform float clay; out vec4 color;
void main() {
  vec3 t = normalize(T), n = normalize(N), v = normalize(eye - P); vec3 root = pow(textureLod(skin, uv, 5.).rgb, vec3(2.2)), base = beard > .5 ? mix(root * .75, vec3(.205, .108, .052), .62) : mix(root, vec3(.115, .072, .042), .66);
  if (beard > 1.5) base = beard > 2.5 ? mix(root * .55, vec3(.095, .055, .030), .5) : vec3(.040, .022, .013); base *= (.55 + .95 * luck * luck) * mix(vec3(.72, .66, .60), vec3(1.22, 1.20, 1.14), smoothstep(.05, .95, along)); if (clay > .5) base = vec3(.2); float s = lit(L), deep = mix(beard > .5 ? .66 : .30, 1., smoothstep(0., .8, along)); vec3 sum = vec3(0);
  for (int i = 0; i < 4; i++) {
    float tl = dot(t, dir[i]), kaj = sqrt(max(1. - tl * tl, 0.)), nl = clamp((dot(n, dir[i]) + .35) / 1.35, 0., 1.), c = i == 0 ? s : mix(reach[i - 1], 1., .25 * along); vec3 h = normalize(v + dir[i]); float th = dot(t, h) - .06 + .1 * (luck - .5), sh = pow(max(1. - th * th, 0.), 90.), sh2 = pow(max(1. - pow(dot(t, h) + .15 + .1 * (luck - .5), 2.), 0.), 22.), thru = pow(max(dot(-v, dir[i]), 0.), 3.) * .8;
    sum += lamp_[i] * lights * c * nl * (base * kaj * .85 + vec3(.024) * sh + base * sh2 * .34 + sqrt(base) * base * thru);
  }
  sum += base * mix(vec3(.10), vec3(.30, .31, .34), n.y * .5 + .5) * lights; color = vec4(film(sum * deep), 1);
}"#;

/// Soft coloured glow behind, far out of focus.
const BACK_F: &str = "#version 330 core\nin vec2 uv; uniform vec3 back; uniform float wide; out vec4 color; float glow(vec2 c, float r) { vec2 d = (uv - c) * vec2(wide, 1.); return exp(-dot(d, d) / (r * r)); } float luck(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(.06711056, .00583715)))); }\nvoid main() { if (back.g > .99) { color = vec4(back, 1); return; } vec3 c = back * back * .55; c += vec3(.16, .045, .24) * glow(vec2(.92, .78), .55) + vec3(.02, .07, .15) * glow(vec2(.06, .62), .6) + vec3(.05, .035, .03) * glow(vec2(.3, .1), .5); c *= 1. - .35 * dot(uv - .5, uv - .5); color = vec4(pow(c, vec3(1. / 2.2)) + (luck(gl_FragCoord.xy) - .5) / 200., 1); }";

const DEPTH: &str = "#version 330 core\nvoid main() {}";
const FLAT_V: &str = "#version 330 core\nout vec2 uv; void main() { uv = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(uv * 2. - 1., 0, 1); }";
const FLAT_F: &str = "#version 330 core\nin vec2 uv; uniform sampler2D image; out vec4 color; void main() { color = vec4(texture(image, uv).rgb, 1); }";

/// How the picture is framed.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Shot {
    /// Distance from the eyes in cm. The owner's webcam is about 78.
    pub far: f32,
    /// How far the camera has gone round, in radians.
    pub around: f32,
    pub back: [f32; 3],
    pub light: f32,
    /// Plain grey instead of skin and cloth.
    pub clay: bool,
}

impl Default for Shot {
    fn default() -> Self {
        Self { far: 68.0, around: 0.0, back: [0.17, 0.185, 0.21], light: 1.0, clay: false }
    }
}

struct Target {
    size: [i32; 2],
    many: glow::Framebuffer,
    buffers: [glow::Renderbuffer; 2],
    one: glow::Framebuffer,
    image: glow::Texture,
}

pub struct Stage {
    body: glow::Program,
    depth: glow::Program,
    flat: glow::Program,
    glow: glow::Program,
    spread: glow::Program,
    /// The light on the skin, spread: two pictures that take turns.
    under: [(glow::Framebuffer, glow::Texture); 2],
    strand: glow::Program,
    behind: glow::Program,
    hairs: (glow::VertexArray, i32),
    body_points: glow::Texture,
    relief: glow::Texture,
    array: glow::VertexArray,
    empty: glow::VertexArray,
    moving: glow::Buffer,
    skin: glow::Texture,
    cloth: Vec<(String, glow::Texture)>,
    shadow: (glow::Framebuffer, glow::Texture),
    target: Option<Target>,
    points: Vec<u8>,
    solid: Vec<(i32, i32)>,
}

fn program(gl: &Gl, vertex: &str, fragment: &str) -> Result<glow::Program> {
    unsafe {
        let p = gl.create_program().map_err(|e| anyhow!(e))?;
        for (kind, text) in [(glow::VERTEX_SHADER, vertex), (glow::FRAGMENT_SHADER, fragment)] {
            let s = gl.create_shader(kind).map_err(|e| anyhow!(e))?;
            gl.shader_source(s, text);
            gl.compile_shader(s);
            ensure!(gl.get_shader_compile_status(s), "Shader: {}", gl.get_shader_info_log(s));
            gl.attach_shader(p, s);
            gl.delete_shader(s);
        }
        gl.link_program(p);
        ensure!(gl.get_program_link_status(p), "Shader: {}", gl.get_program_info_log(p));
        Ok(p)
    }
}

fn picture(gl: &Gl, file: &Path) -> Result<glow::Texture> {
    let img = image::open(file).with_context(|| format!("Could not open {}", file.display()))?.flipv().to_rgba8();
    unsafe {
        let t = gl.create_texture().map_err(|e| anyhow!(e))?;
        gl.bind_texture(glow::TEXTURE_2D, Some(t));
        gl.pixel_store_i32(glow::UNPACK_ALIGNMENT, 4);
        gl.tex_image_2d(glow::TEXTURE_2D, 0, glow::RGBA8 as i32, img.width() as i32, img.height() as i32, 0, glow::RGBA, glow::UNSIGNED_BYTE, glow::PixelUnpackData::Slice(Some(&img)));
        gl.generate_mipmap(glow::TEXTURE_2D);
        gl.tex_parameter_i32(glow::TEXTURE_2D, glow::TEXTURE_MIN_FILTER, glow::LINEAR_MIPMAP_LINEAR as i32);
        gl.tex_parameter_i32(glow::TEXTURE_2D, glow::TEXTURE_MAG_FILTER, glow::LINEAR as i32);
        gl.tex_parameter_f32(glow::TEXTURE_2D, glow::TEXTURE_MAX_ANISOTROPY_EXT, 8.0);
        gl.bind_texture(glow::TEXTURE_2D, None);
        Ok(t)
    }
}

type M4 = [f32; 16];
fn times(a: M4, b: M4) -> M4 {
    std::array::from_fn(|i| (0..4).map(|k| a[k * 4 + i % 4] * b[i / 4 * 4 + k]).sum())
}
fn look(from: [f32; 3], to: [f32; 3]) -> M4 {
    let unit = |v: [f32; 3]| { let l = v.iter().map(|x| x * x).sum::<f32>().sqrt(); v.map(|x| x / l) };
    let cross = |a: [f32; 3], b: [f32; 3]| [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    let dot = |a: [f32; 3], b: [f32; 3]| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    let z = unit([from[0] - to[0], from[1] - to[1], from[2] - to[2]]);
    let x = unit(cross([0.0, 1.0, 0.0], z));
    let y = cross(z, x);
    [x[0], y[0], z[0], 0.0, x[1], y[1], z[1], 0.0, x[2], y[2], z[2], 0.0, -dot(x, from), -dot(y, from), -dot(z, from), 1.0]
}

impl Stage {
    /// Needs the drawing context, so it is made the first time something is drawn.
    pub fn new(gl: &Gl, avatar: &Avatar, dir: &Path) -> Result<Self> {
        unsafe {
            let make = || gl.create_buffer().map_err(|e| anyhow!(e));
            let (moving, still, index) = (make()?, make()?, make()?);
            let array = gl.create_vertex_array().map_err(|e| anyhow!(e))?;
            gl.bind_vertex_array(Some(array));
            let stride = avatar.stride as i32;
            gl.bind_buffer(glow::ARRAY_BUFFER, Some(moving));
            gl.buffer_data_u8_slice(glow::ARRAY_BUFFER, &avatar.points, glow::STREAM_DRAW);
            gl.vertex_attrib_pointer_f32(0, 3, glow::FLOAT, false, stride, 0);
            gl.vertex_attrib_pointer_f32(1, 3, glow::FLOAT, false, stride, 12);
            gl.bind_buffer(glow::ARRAY_BUFFER, Some(still));
            gl.buffer_data_u8_slice(glow::ARRAY_BUFFER, &avatar.points, glow::STATIC_DRAW);
            gl.vertex_attrib_pointer_f32(2, 2, glow::FLOAT, false, stride, 24);
            gl.vertex_attrib_pointer_i32(3, 4, glow::UNSIGNED_BYTE, stride, 32);
            gl.vertex_attrib_pointer_i32(4, 4, glow::UNSIGNED_BYTE, stride, 36);
            gl.vertex_attrib_pointer_f32(5, 4, glow::UNSIGNED_BYTE, true, stride, 40);
            gl.vertex_attrib_pointer_f32(6, 4, glow::UNSIGNED_BYTE, true, stride, 44);
            gl.vertex_attrib_pointer_f32(7, 4, glow::UNSIGNED_BYTE, true, stride, 48);
            gl.vertex_attrib_pointer_f32(8, 2, glow::FLOAT, false, stride, 52);
            gl.vertex_attrib_pointer_f32(9, 4, glow::UNSIGNED_BYTE, true, stride, 60);
            for i in 0..10 {
                gl.enable_vertex_attrib_array(i);
            }
            gl.bind_buffer(glow::ELEMENT_ARRAY_BUFFER, Some(index));
            let raw: Vec<u8> = avatar.index.iter().flat_map(|i| i.to_le_bytes()).collect();
            gl.buffer_data_u8_slice(glow::ELEMENT_ARRAY_BUFFER, &raw, glow::STATIC_DRAW);
            let (hairs, roots) = (gl.create_vertex_array().map_err(|e| anyhow!(e))?, make()?);
            gl.bind_vertex_array(Some(hairs));
            gl.bind_buffer(glow::ARRAY_BUFFER, Some(roots));
            gl.buffer_data_u8_slice(glow::ARRAY_BUFFER, &avatar.strands, glow::STATIC_DRAW);
            gl.vertex_attrib_pointer_i32(0, 3, glow::UNSIGNED_INT, STRAND, 0);
            for i in 1..4 {
                gl.vertex_attrib_pointer_f32(i, 3, glow::FLOAT, false, STRAND, i as i32 * 12);
            }
            for i in 0..4 {
                gl.enable_vertex_attrib_array(i);
                gl.vertex_attrib_divisor(i, 1);
            }
            gl.bind_vertex_array(None);
            let body_points = gl.create_texture().map_err(|e| anyhow!(e))?;
            gl.bind_texture(glow::TEXTURE_BUFFER, Some(body_points));
            gl.tex_buffer(glow::TEXTURE_BUFFER, glow::R32UI, Some(moving));
            gl.bind_texture(glow::TEXTURE_BUFFER, None);
            let map = gl.create_texture().map_err(|e| anyhow!(e))?;
            gl.bind_texture(glow::TEXTURE_2D, Some(map));
            gl.tex_image_2d(glow::TEXTURE_2D, 0, glow::DEPTH_COMPONENT24 as i32, SHADOW, SHADOW, 0, glow::DEPTH_COMPONENT, glow::UNSIGNED_INT, glow::PixelUnpackData::Slice(None));
            for (k, v) in [(glow::TEXTURE_MIN_FILTER, glow::LINEAR), (glow::TEXTURE_MAG_FILTER, glow::LINEAR), (glow::TEXTURE_WRAP_S, glow::CLAMP_TO_EDGE), (glow::TEXTURE_WRAP_T, glow::CLAMP_TO_EDGE), (glow::TEXTURE_COMPARE_MODE, glow::COMPARE_REF_TO_TEXTURE), (glow::TEXTURE_COMPARE_FUNC, glow::LEQUAL)] {
                gl.tex_parameter_i32(glow::TEXTURE_2D, k, v as i32);
            }
            let dark = gl.create_framebuffer().map_err(|e| anyhow!(e))?;
            gl.bind_framebuffer(glow::FRAMEBUFFER, Some(dark));
            gl.framebuffer_texture_2d(glow::FRAMEBUFFER, glow::DEPTH_ATTACHMENT, glow::TEXTURE_2D, Some(map), 0);
            gl.draw_buffer(glow::NONE);
            gl.read_buffer(glow::NONE);
            gl.bind_framebuffer(glow::FRAMEBUFFER, None);
            let mut under = Vec::new();
            for _ in 0..2 {
                let (f, t) = (gl.create_framebuffer().map_err(|e| anyhow!(e))?, gl.create_texture().map_err(|e| anyhow!(e))?);
                gl.bind_texture(glow::TEXTURE_2D, Some(t));
                gl.tex_image_2d(glow::TEXTURE_2D, 0, glow::RGBA16F as i32, UNDER, UNDER, 0, glow::RGBA, glow::FLOAT, glow::PixelUnpackData::Slice(None));
                for (k, v) in [(glow::TEXTURE_MIN_FILTER, glow::LINEAR), (glow::TEXTURE_MAG_FILTER, glow::LINEAR), (glow::TEXTURE_WRAP_S, glow::CLAMP_TO_EDGE), (glow::TEXTURE_WRAP_T, glow::CLAMP_TO_EDGE)] {
                    gl.tex_parameter_i32(glow::TEXTURE_2D, k, v as i32);
                }
                gl.bind_framebuffer(glow::FRAMEBUFFER, Some(f));
                gl.framebuffer_texture_2d(glow::FRAMEBUFFER, glow::COLOR_ATTACHMENT0, glow::TEXTURE_2D, Some(t), 0);
                ensure!(gl.check_framebuffer_status(glow::FRAMEBUFFER) == glow::FRAMEBUFFER_COMPLETE, "This graphics card cannot draw the avatar");
                under.push((f, t));
            }
            gl.bind_framebuffer(glow::FRAMEBUFFER, None);
            Ok(Self {
                glow: program(gl, &VERTEX.replace("gl_Position = view * vec4(P, 1);", "gl_Position = vec4(uv_in * 2. - 1., 0, 1);"), &[LIGHT, GLOW_F].concat())?,
                spread: program(gl, FLAT_V, SPREAD_F)?,
                under: [under[0], under[1]],
                body: program(gl, VERTEX, &[LIGHT, FRAGMENT].concat())?,
                strand: program(gl, STRAND_V, &[LIGHT, STRAND_F].concat())?,
                behind: program(gl, FLAT_V, BACK_F)?,
                hairs: (hairs, avatar.strands.len() as i32 / STRAND),
                body_points,
                relief: picture(gl, &dir.join("relief.jpg"))?,
                depth: program(gl, VERTEX, DEPTH)?,
                flat: program(gl, FLAT_V, FLAT_F)?,
                array,
                empty: gl.create_vertex_array().map_err(|e| anyhow!(e))?,
                moving,
                skin: picture(gl, &dir.join("skin.jpg"))?,
                cloth: avatar.outfits.iter().map(|(n, _)| Ok((n.clone(), picture(gl, &dir.join(format!("{n}.jpg")))?))).collect::<Result<_>>()?,
                shadow: (dark, map),
                target: None,
                points: avatar.points.clone(),
                // The old layer of scalp is still in the file but is not drawn: single hairs took its place.
                solid: avatar.parts.iter().filter(|p| p.name != "hair").map(|p| (p.count, p.first * 4)).collect(),
            })
        }
    }

    fn aim(&mut self, gl: &Gl, size: [i32; 2]) -> Result<()> {
        if self.target.as_ref().is_some_and(|t| t.size == size) {
            return Ok(());
        }
        unsafe {
            if let Some(t) = self.target.take() {
                gl.delete_framebuffer(t.many);
                gl.delete_framebuffer(t.one);
                gl.delete_texture(t.image);
                for b in t.buffers {
                    gl.delete_renderbuffer(b);
                }
            }
            let fail = |e: String| anyhow!(e);
            let (many, one, image) = (gl.create_framebuffer().map_err(fail)?, gl.create_framebuffer().map_err(fail)?, gl.create_texture().map_err(fail)?);
            let buffers = [gl.create_renderbuffer().map_err(fail)?, gl.create_renderbuffer().map_err(fail)?];
            gl.bind_framebuffer(glow::FRAMEBUFFER, Some(many));
            for (b, format, place) in [(buffers[0], glow::RGBA8, glow::COLOR_ATTACHMENT0), (buffers[1], glow::DEPTH_COMPONENT24, glow::DEPTH_ATTACHMENT)] {
                gl.bind_renderbuffer(glow::RENDERBUFFER, Some(b));
                gl.renderbuffer_storage_multisample(glow::RENDERBUFFER, SAMPLES, format, size[0], size[1]);
                gl.framebuffer_renderbuffer(glow::FRAMEBUFFER, place, glow::RENDERBUFFER, Some(b));
            }
            gl.bind_texture(glow::TEXTURE_2D, Some(image));
            gl.tex_image_2d(glow::TEXTURE_2D, 0, glow::RGBA8 as i32, size[0], size[1], 0, glow::RGBA, glow::UNSIGNED_BYTE, glow::PixelUnpackData::Slice(None));
            gl.tex_parameter_i32(glow::TEXTURE_2D, glow::TEXTURE_MIN_FILTER, glow::LINEAR as i32);
            gl.bind_framebuffer(glow::FRAMEBUFFER, Some(one));
            gl.framebuffer_texture_2d(glow::FRAMEBUFFER, glow::COLOR_ATTACHMENT0, glow::TEXTURE_2D, Some(image), 0);
            ensure!(gl.check_framebuffer_status(glow::FRAMEBUFFER) == glow::FRAMEBUFFER_COMPLETE, "This graphics card cannot draw the avatar");
            self.target = Some(Target { size, many, buffers, one, image });
        }
        Ok(())
    }

    /// Draws one frame into the avatar's own picture. `size` is in pixels.
    pub fn draw(&mut self, gl: &Gl, avatar: &Avatar, frame: &Frame, outfit: &str, shot: &Shot, size: [i32; 2]) -> Result<()> {
        self.aim(gl, size.map(|s| s.clamp(16, 4096)))?;
        let t = self.target.as_ref().context("no picture")?;
        avatar.show_face(&frame.face, &mut self.points);
        let bones: Vec<f32> = avatar.carry(&avatar.joints(&frame.body)).into_iter().flatten().flatten().collect();
        let e = avatar.eye;
        let mid = [0.0, e[1] - 6.5 - 0.05 * shot.far, 4.0];
        let (s, c) = shot.around.sin_cos();
        let from = [mid[0] + s * (shot.far + 6.0), mid[1] + 4.0, mid[2] + c * (shot.far + 6.0)];
        // The same lens as the owner's webcam, measured from their photos.
        let up = 1276.4 / 450.0;
        let wide = up * t.size[1] as f32 / t.size[0] as f32;
        let (near, far) = (8.0, 400.0);
        let lens = [wide, 0.0, 0.0, 0.0, 0.0, up, 0.0, 0.0, 0.0, 0.0, -(far + near) / (far - near), -1.0, 0.0, 0.0, -2.0 * far * near / (far - near), 0.0];
        let view = times(lens, look(from, mid));
        let (r, deep) = (52.0, 260.0);
        let flat = [1.0 / r, 0.0, 0.0, 0.0, 0.0, 1.0 / r, 0.0, 0.0, 0.0, 0.0, -2.0 / deep, 0.0, 0.0, 0.0, -1.0, 1.0];
        let lamp = times(flat, look([-62.0, e[1] - 18.0 + 62.0, 6.0 + 95.0], [0.0, e[1] - 18.0, 6.0]));
        let (_, cloth) = self.cloth.iter().find(|(n, _)| n == outfit).or(self.cloth.first()).context("no clothes")?;
        let collar = avatar.outfits.iter().find(|o| o.0 == outfit).map_or([0.1; 3], |o| o.1);
        unsafe {
            gl.bind_buffer(glow::ARRAY_BUFFER, Some(self.moving));
            gl.buffer_data_u8_slice(glow::ARRAY_BUFFER, &self.points, glow::STREAM_DRAW);
            gl.bind_vertex_array(Some(self.array));
            gl.disable(glow::SCISSOR_TEST);
            gl.disable(glow::BLEND);
            gl.disable(glow::CULL_FACE);
            gl.disable(glow::FRAMEBUFFER_SRGB);
            gl.enable(glow::DEPTH_TEST);
            gl.depth_func(glow::LEQUAL);
            gl.depth_mask(true);
            gl.color_mask(true, true, true, true);
            let set = |p, name: &str, v: f32| gl.uniform_1_f32(gl.get_uniform_location(p, name).as_ref(), v);
            let common = |p, view: &M4| {
                gl.use_program(Some(p));
                gl.uniform_4_f32_slice(gl.get_uniform_location(p, "bones").as_ref(), &bones);
                gl.uniform_matrix_4_f32_slice(gl.get_uniform_location(p, "view").as_ref(), false, view);
                gl.uniform_matrix_4_f32_slice(gl.get_uniform_location(p, "lamp").as_ref(), false, &lamp);
            };
            gl.bind_framebuffer(glow::FRAMEBUFFER, Some(self.shadow.0));
            gl.viewport(0, 0, SHADOW, SHADOW);
            gl.clear(glow::DEPTH_BUFFER_BIT);
            common(self.depth, &lamp);
            for (count, first) in &self.solid {
                gl.draw_elements(glow::TRIANGLES, *count, glow::UNSIGNED_INT, *first);
            }

            // the light on the skin, laid out flat, then spread once sideways and once up and down
            gl.disable(glow::DEPTH_TEST);
            gl.viewport(0, 0, UNDER, UNDER);
            gl.clear_color(0.0, 0.0, 0.0, 0.0);
            gl.active_texture(glow::TEXTURE0);
            gl.bind_sampler(0, None);
            gl.bind_texture(glow::TEXTURE_2D, Some(self.shadow.1));
            gl.bind_framebuffer(glow::FRAMEBUFFER, Some(self.under[0].0));
            gl.clear(glow::COLOR_BUFFER_BIT);
            common(self.glow, &view);
            gl.uniform_1_i32(gl.get_uniform_location(self.glow, "shade").as_ref(), 0);
            gl.uniform_3_f32_slice(gl.get_uniform_location(self.glow, "collar").as_ref(), &collar);
            set(self.glow, "lights", shot.light);
            let (count, first) = self.solid[0];
            gl.draw_elements(glow::TRIANGLES, count, glow::UNSIGNED_INT, first);
            gl.use_program(Some(self.spread));
            gl.uniform_1_i32(gl.get_uniform_location(self.spread, "image").as_ref(), 0);
            // the skin picture holds about 62 dots for each cm of face, and is four times as large as this one
            set(self.spread, "mm", 1.55);
            gl.bind_vertex_array(Some(self.empty));
            for (from, to, x, y) in [(0, 1, 1.0, 0.0), (1, 0, 0.0, 1.0)] {
                gl.bind_framebuffer(glow::FRAMEBUFFER, Some(self.under[to].0));
                gl.bind_texture(glow::TEXTURE_2D, Some(self.under[from].1));
                gl.uniform_2_f32(gl.get_uniform_location(self.spread, "dots").as_ref(), x / UNDER as f32, y / UNDER as f32);
                gl.draw_arrays(glow::TRIANGLES, 0, 3);
            }
            gl.enable(glow::DEPTH_TEST);
            gl.bind_vertex_array(Some(self.array));

            gl.bind_framebuffer(glow::FRAMEBUFFER, Some(t.many));
            gl.viewport(0, 0, t.size[0], t.size[1]);
            gl.clear(glow::COLOR_BUFFER_BIT | glow::DEPTH_BUFFER_BIT);
            gl.depth_mask(false);
            gl.use_program(Some(self.behind));
            gl.uniform_3_f32_slice(gl.get_uniform_location(self.behind, "back").as_ref(), &shot.back);
            set(self.behind, "wide", t.size[0] as f32 / t.size[1] as f32);
            gl.bind_vertex_array(Some(self.empty));
            gl.draw_arrays(glow::TRIANGLES, 0, 3);
            gl.depth_mask(true);
            for (i, (kind, tex)) in [(glow::TEXTURE_2D, self.skin), (glow::TEXTURE_2D, *cloth), (glow::TEXTURE_2D, self.shadow.1), (glow::TEXTURE_2D, self.relief), (glow::TEXTURE_BUFFER, self.body_points), (glow::TEXTURE_2D, self.under[0].1)].into_iter().enumerate() {
                gl.active_texture(glow::TEXTURE0 + i as u32);
                gl.bind_texture(kind, Some(tex));
                gl.bind_sampler(i as u32, None);
            }
            for p in [self.body, self.strand] {
                common(p, &view);
                for (i, name) in ["skin", "cloth", "shade", "relief", "body", "glow"].into_iter().enumerate() {
                    gl.uniform_1_i32(gl.get_uniform_location(p, name).as_ref(), i as i32);
                }
                gl.uniform_3_f32_slice(gl.get_uniform_location(p, "eye").as_ref(), &from);
                set(p, "lights", shot.light);
                set(p, "clay", shot.clay as u8 as f32);
                if p == self.body {
                    gl.uniform_3_f32_slice(gl.get_uniform_location(p, "iris").as_ref(), avatar.irises.as_flattened());
                    gl.uniform_3_f32_slice(gl.get_uniform_location(p, "collar").as_ref(), &collar);
                    gl.bind_vertex_array(Some(self.array));
                    for (count, first) in &self.solid {
                        gl.draw_elements(glow::TRIANGLES, *count, glow::UNSIGNED_INT, *first);
                    }
                } else {
                    gl.uniform_1_i32(gl.get_uniform_location(p, "stride").as_ref(), avatar.stride as i32 / 4);
                    set(p, "dot_size", 2.0 / (up * t.size[1] as f32));
                    gl.bind_vertex_array(Some(self.hairs.0));
                    // Hairs are stored in random order: from further away fewer are drawn, each a little thicker.
                    let share = (80.0 / shot.far).min(1.0);
                    set(p, "stout", 1.0 / share);
                    gl.draw_arrays_instanced(glow::TRIANGLE_STRIP, 0, HAIR_POINTS, (self.hairs.1 as f32 * share) as i32);
                }
            }
            gl.disable(glow::DEPTH_TEST);
            gl.bind_framebuffer(glow::READ_FRAMEBUFFER, Some(t.many));
            gl.bind_framebuffer(glow::DRAW_FRAMEBUFFER, Some(t.one));
            gl.blit_framebuffer(0, 0, t.size[0], t.size[1], 0, 0, t.size[0], t.size[1], glow::COLOR_BUFFER_BIT, glow::NEAREST);
            gl.bind_vertex_array(None);
            gl.active_texture(glow::TEXTURE0);
        }
        Ok(())
    }

    /// Puts the last drawn picture into the current view.
    pub fn show(&self, gl: &Gl) {
        let Some(t) = &self.target else { return };
        unsafe {
            gl.use_program(Some(self.flat));
            gl.active_texture(glow::TEXTURE0);
            gl.bind_texture(glow::TEXTURE_2D, Some(t.image));
            gl.uniform_1_i32(gl.get_uniform_location(self.flat, "image").as_ref(), 0);
            gl.bind_vertex_array(Some(self.empty));
            gl.draw_arrays(glow::TRIANGLES, 0, 3);
            gl.bind_vertex_array(None);
        }
    }

    /// The last drawn picture, for saving.
    pub fn pixels(&self, gl: &Gl) -> Option<image::RgbaImage> {
        let t = self.target.as_ref()?;
        let mut raw = vec![0u8; (t.size[0] * t.size[1] * 4) as usize];
        unsafe {
            gl.bind_framebuffer(glow::READ_FRAMEBUFFER, Some(t.one));
            gl.read_pixels(0, 0, t.size[0], t.size[1], glow::RGBA, glow::UNSIGNED_BYTE, glow::PixelPackData::Slice(Some(&mut raw)));
            gl.bind_framebuffer(glow::READ_FRAMEBUFFER, None);
        }
        raw.iter_mut().skip(3).step_by(4).for_each(|a| *a = 255);
        image::RgbaImage::from_raw(t.size[0] as u32, t.size[1] as u32, raw).map(|i| image::imageops::flip_vertical(&i))
    }
}

/// Where the built avatar lives.
pub fn folder(data: &Path) -> PathBuf {
    data.join("avatar/live")
}
