//! Draws the avatar with OpenGL inside the hub's own window. Small on purpose: one mesh, one shader, one shadow.
use crate::avatar::{Avatar, Frame};
use anyhow::{Context, Result, anyhow, ensure};
use eframe::glow::{self, HasContext};
use std::path::{Path, PathBuf};

type Gl = glow::Context;
const SHADOW: i32 = 2048;
/// Layers of hair. More looks denser and costs more.
const LAYERS: i32 = 14;

const VERTEX: &str = r#"#version 330 core
layout(location=0) in vec3 at; layout(location=1) in vec3 facing; layout(location=2) in vec2 uv_in; layout(location=3) in uvec4 b0; layout(location=4) in uvec4 b1;
layout(location=5) in vec4 w0; layout(location=6) in vec4 w1; layout(location=7) in vec4 tint_in; layout(location=8) in vec2 kind_in; layout(location=9) in vec3 still;
uniform vec4 bones[381]; uniform mat4 view; uniform mat4 lamp; uniform float shell; uniform float layers;
out vec3 P; out vec3 N; out vec2 uv; out vec4 tint; out vec2 kind; out vec4 L; out vec3 S;
void main() {
  vec4 r0 = vec4(0), r1 = vec4(0), r2 = vec4(0);
  for (int i = 0; i < 4; i++) {
    int a = int(b0[i]) * 3, b = int(b1[i]) * 3;
    r0 += w0[i] * bones[a] + w1[i] * bones[b]; r1 += w0[i] * bones[a + 1] + w1[i] * bones[b + 1]; r2 += w0[i] * bones[a + 2] + w1[i] * bones[b + 2];
  }
  vec3 p = at;
  if (shell >= 0.0) { float k = shell / layers; p += facing * (kind_in.y * (shell + .3) / layers + .02 * step(.02, kind_in.y)) + vec3(0, 0, .35) * kind_in.y * k * k; }
  vec4 q = vec4(p, 1); P = vec3(dot(r0, q), dot(r1, q), dot(r2, q)); N = vec3(dot(r0.xyz, facing), dot(r1.xyz, facing), dot(r2.xyz, facing));
  uv = uv_in; tint = tint_in; kind = kind_in; S = still; L = lamp * vec4(P + normalize(N) * .25, 1); gl_Position = view * vec4(P, 1);
}"#;

const FRAGMENT: &str = r#"#version 330 core
in vec3 P; in vec3 N; in vec2 uv; in vec4 tint; in vec2 kind; in vec4 L; in vec3 S;
uniform sampler2D skin; uniform sampler2D cloth; uniform sampler2DShadow shade; uniform vec3 eye; uniform vec3 collar; uniform float shell; uniform float layers; uniform float lights; uniform float clay;
out vec4 color;
vec3 hash(vec3 p) { p = fract(p * vec3(.1031, .1030, .0973)); p += dot(p, p.yxz + 33.33); return fract((p.xxy + p.yxx) * p.zyx); }
float strand(vec3 p) { vec3 c = floor(p), f = p - c; float d = 9.; for (int x = -1; x < 2; x++) for (int y = -1; y < 2; y++) for (int z = -1; z < 2; z++) { vec3 g = vec3(x, y, z); vec3 r = g + hash(c + g + 200.) - f; d = min(d, dot(r, r)); } return sqrt(d); }
float lit() { vec3 q = L.xyz / L.w * .5 + .5; float s = 0.; for (int x = -1; x < 2; x++) for (int y = -1; y < 2; y++) s += texture(shade, vec3(q.xy + vec2(x, y) * 1.4 / 2048., q.z - .0012)); return s / 9.; }
float shine(vec3 n, vec3 v, vec3 l, float rough) { vec3 h = normalize(v + l); float a = rough * rough, nh = max(dot(n, h), 0.), nv = max(dot(n, v), .05), nl = max(dot(n, l), 0.), d = nh * nh * (a * a - 1.) + 1.; float k = a * .5; return a * a / (3.1416 * d * d) * nl / (4. * (nv * (1. - k) + k) * (nl * (1. - k) + k)); }
void main() {
  vec3 n = normalize(N); if (!gl_FrontFacing) n = -n; vec3 v = normalize(eye - P); vec3 base; float rough = tint.a, fresnel = .03, fuzz = 0., a = 1.; vec3 wrap = vec3(0.);
  if (shell >= 0.) {
    float k = shell / (layers - 1.), r = .62 - .38 * k; r *= mix(.55, 1., clamp((kind.y - .1) / .18, 0., 1.)); if (kind.y < .03 + .04 * k) discard;
    float d = strand(S * 5.2), w = fwidth(d) + .02; a = 1. - smoothstep(r - w, r + w, d); if (a < .03) discard;
    base = vec3(.225, .138, .074) * (.45 + .75 * k); rough = .7; wrap = vec3(.25); fresnel = .02;
  } else if (kind.x < .5) { base = pow(texture(skin, uv).rgb, vec3(2.2)); wrap = vec3(.38, .17, .11); }
  else if (kind.x < 1.5) { base = pow(texture(cloth, uv).rgb, vec3(2.2)); wrap = vec3(.12); fuzz = .22; fresnel = .006; }
  else if (tint.r > .99) { base = pow(collar, vec3(2.2)); wrap = vec3(.12); fuzz = .15; fresnel = .006; }
  else { base = pow(tint.rgb, vec3(2.2)); if (tint.r > .7 && tint.g < .3) { fresnel = .22; } }
  if (clay > .5) { base = vec3(.42, .45, .49) * (kind.x > .5 ? .55 : 1.); if (kind.x > 1.5 && tint.r < .5) base = vec3(.06); wrap = vec3(.1); }
  float s = lit(); vec3 sum = vec3(0);
  vec3 dir[4] = vec3[4](normalize(vec3(-.62, .62, .95)), normalize(vec3(.9, .25, .8)), normalize(vec3(.35, .8, -.85)), normalize(vec3(-.85, .3, -.6)));
  vec3 lamp[4] = vec3[4](vec3(1.75, 1.68, 1.58), vec3(.62, .66, .74), vec3(1.25, 1.25, 1.3), vec3(.75, .33, .28));
  for (int i = 0; i < 4; i++) {
    float nl = dot(n, dir[i]); vec3 soft = max((vec3(nl) + wrap) / (1. + wrap), 0.); float cast = i == 0 ? s : 1.;
    sum += lamp[i] * lights * (base * soft * mix(vec3(cast), vec3(1.), wrap * .35) / 1.55 + vec3(fresnel) * shine(n, v, dir[i], max(rough, .12)) * 5. * cast);
  }
  float up = n.y * .5 + .5; sum += base * mix(vec3(.16, .15, .16), vec3(.42, .43, .46), up) * mix(.72, 1., s) * lights; sum += base * fuzz * pow(1. - max(dot(n, v), 0.), 3.) * 1.6 * lights;
  sum = sum / (1. + max(sum - .72, 0.) * .55); color = vec4(pow(sum, vec3(1. / 2.2)), a);
}"#;

const DEPTH: &str = "#version 330 core\nin vec2 kind; uniform float shell; void main() { if (shell >= 0. && kind.y < .1) discard; }";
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
        Self { far: 86.0, around: 0.0, back: [0.17, 0.185, 0.21], light: 1.0, clay: false }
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
    array: glow::VertexArray,
    empty: glow::VertexArray,
    moving: glow::Buffer,
    skin: glow::Texture,
    cloth: Vec<(String, glow::Texture)>,
    shadow: (glow::Framebuffer, glow::Texture),
    target: Option<Target>,
    points: Vec<u8>,
    solid: (i32, i32),
    hair: (i32, i32),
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
            gl.vertex_attrib_pointer_f32(9, 3, glow::FLOAT, false, stride, 0);
            for i in 0..10 {
                gl.enable_vertex_attrib_array(i);
            }
            gl.bind_buffer(glow::ELEMENT_ARRAY_BUFFER, Some(index));
            let raw: Vec<u8> = avatar.index.iter().flat_map(|i| i.to_le_bytes()).collect();
            gl.buffer_data_u8_slice(glow::ELEMENT_ARRAY_BUFFER, &raw, glow::STATIC_DRAW);
            gl.bind_vertex_array(None);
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
            let hair = avatar.parts.iter().find(|p| p.name == "hair").context("The avatar has no hair")?;
            Ok(Self {
                body: program(gl, VERTEX, FRAGMENT)?,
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
                solid: (avatar.index.len() as i32, 0),
                hair: (hair.count, hair.first * 4),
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
                gl.renderbuffer_storage_multisample(glow::RENDERBUFFER, 4, format, size[0], size[1]);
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
                set(p, "layers", LAYERS as f32);
                set(p, "shell", -1.0);
            };
            gl.bind_framebuffer(glow::FRAMEBUFFER, Some(self.shadow.0));
            gl.viewport(0, 0, SHADOW, SHADOW);
            gl.clear(glow::DEPTH_BUFFER_BIT);
            common(self.depth, &lamp);
            gl.draw_elements(glow::TRIANGLES, self.solid.0, glow::UNSIGNED_INT, self.solid.1);

            gl.bind_framebuffer(glow::FRAMEBUFFER, Some(t.many));
            gl.viewport(0, 0, t.size[0], t.size[1]);
            gl.clear_color(shot.back[0], shot.back[1], shot.back[2], 1.0);
            gl.clear(glow::COLOR_BUFFER_BIT | glow::DEPTH_BUFFER_BIT);
            common(self.body, &view);
            for (i, (name, tex)) in [("skin", self.skin), ("cloth", *cloth), ("shade", self.shadow.1)].into_iter().enumerate() {
                gl.active_texture(glow::TEXTURE0 + i as u32);
                gl.bind_texture(glow::TEXTURE_2D, Some(tex));
                gl.bind_sampler(i as u32, None);
                gl.uniform_1_i32(gl.get_uniform_location(self.body, name).as_ref(), i as i32);
            }
            gl.uniform_3_f32_slice(gl.get_uniform_location(self.body, "eye").as_ref(), &from);
            gl.uniform_3_f32_slice(gl.get_uniform_location(self.body, "collar").as_ref(), &collar);
            set(self.body, "lights", shot.light);
            set(self.body, "clay", shot.clay as u8 as f32);
            gl.draw_elements(glow::TRIANGLES, self.solid.0, glow::UNSIGNED_INT, self.solid.1);
            // Hair edges are smoothed by the same four samples as everything else.
            gl.enable(glow::SAMPLE_ALPHA_TO_COVERAGE);
            for k in 0..LAYERS {
                set(self.body, "shell", k as f32);
                gl.draw_elements(glow::TRIANGLES, self.hair.0, glow::UNSIGNED_INT, self.hair.1);
            }
            gl.disable(glow::SAMPLE_ALPHA_TO_COVERAGE);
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
