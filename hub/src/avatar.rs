//! The owner's 3D body: its shape, skeleton and face, and how it moves. Drawing is in `stage`.
use anyhow::{Context, Result, ensure};
use serde::Deserialize;
use std::collections::HashMap;
use std::path::Path;
use std::sync::Arc;

pub const JOINTS: usize = 127;
pub const PARAMS: usize = 204;
pub const FACE: usize = 72;
pub type Mat = [[f32; 4]; 3];

#[derive(Deserialize)]
struct Array {
    #[serde(rename = "type")]
    kind: String,
    shape: Vec<usize>,
    at: usize,
}

#[derive(Clone, Debug, Deserialize)]
pub struct Part {
    pub name: String,
    pub first: i32,
    pub count: i32,
}

#[derive(Deserialize)]
struct Header {
    stride: usize,
    parts: Vec<Part>,
    params: Vec<String>,
    poses: Vec<String>,
    arrays: HashMap<String, Array>,
    eye: [f32; 3],
    outfits: HashMap<String, [f32; 3]>,
    #[serde(default)]
    irises: [[f32; 3]; 2],
}

/// Position, turn (x y z w) and size of a joint.
#[derive(Clone, Copy, Debug)]
pub struct Joint {
    pub at: [f32; 3],
    pub turn: [f32; 4],
    pub size: f32,
}

pub struct Avatar {
    pub parts: Vec<Part>,
    pub stride: usize,
    pub points: Vec<u8>,
    pub index: Vec<u32>,
    /// Every hair, 48 bytes each: the triangle it grows from, where in it, how long, which way, a random number, its place on the skin picture.
    pub strands: Vec<u8>,
    pub eye: [f32; 3],
    /// Where each iris is on the skin picture, and its radius there. Zero in older files.
    pub irises: [[f32; 3]; 2],
    /// Collar colour of each outfit; its cloth is `<name>.jpg`.
    pub outfits: Vec<(String, [f32; 3])>,
    pub poses: Vec<Pose>,
    pub clip: Vec<Frame>,
    params: Vec<String>,
    parents: Vec<i32>,
    offsets: Vec<f32>,
    prerot: Vec<f32>,
    invbind: Vec<Joint>,
    /// Which body control moves which joint value, and by how much.
    links: Vec<(u32, u32, f32)>,
    morph_at: Vec<u32>,
    morph: Vec<f32>,
    morph_faces: Vec<u32>,
    morph_slot: HashMap<u32, u32>,
    rest: Vec<[f32; 3]>,
    rest_normal: Vec<[f32; 3]>,
    rest_facing: Vec<[f32; 3]>,
    test: Test,
}

#[derive(Clone)]
pub struct Frame {
    pub body: Vec<f32>,
    pub face: Vec<f32>,
}

#[derive(Clone)]
pub struct Pose {
    pub name: String,
    pub frame: Frame,
}

struct Test {
    params: Vec<f32>,
    face: Vec<f32>,
    joints: Vec<f32>,
    at: Vec<u32>,
    points: Vec<f32>,
}

fn cross(a: [f32; 3], b: [f32; 3]) -> [f32; 3] {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn sub(a: [f32; 3], b: [f32; 3]) -> [f32; 3] {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn unit(a: [f32; 3]) -> [f32; 3] {
    let l = (a[0] * a[0] + a[1] * a[1] + a[2] * a[2]).sqrt().max(1e-9);
    [a[0] / l, a[1] / l, a[2] / l]
}
fn turn(q: [f32; 4], v: [f32; 3]) -> [f32; 3] {
    let u = [q[0], q[1], q[2]];
    let t = cross(u, v).map(|x| 2.0 * x);
    let c = cross(u, t);
    [v[0] + q[3] * t[0] + c[0], v[1] + q[3] * t[1] + c[1], v[2] + q[3] * t[2] + c[2]]
}
fn mul(a: [f32; 4], b: [f32; 4]) -> [f32; 4] {
    [
        a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
        a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
        a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
        a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2],
    ]
}
/// Turns about x, then y, then z.
fn euler(r: [f32; 3]) -> [f32; 4] {
    let [(sx, cx), (sy, cy), (sz, cz)] = r.map(|a| (a * 0.5).sin_cos());
    mul(mul([0.0, 0.0, sz, cz], [0.0, sy, 0.0, cy]), [sx, 0.0, 0.0, cx])
}
fn chain(a: Joint, b: Joint) -> Joint {
    let t = turn(a.turn, b.at.map(|x| x * a.size));
    Joint { at: [a.at[0] + t[0], a.at[1] + t[1], a.at[2] + t[2]], turn: mul(a.turn, b.turn), size: a.size * b.size }
}

impl Avatar {
    pub fn load(file: &Path) -> Result<Self> {
        let raw = std::fs::read(file).with_context(|| format!("Could not read {}", file.display()))?;
        ensure!(raw.len() > 12 && &raw[..8] == b"LUROAV01", "This is not an avatar file");
        let n = u32::from_le_bytes(raw[8..12].try_into()?) as usize;
        let head: Header = serde_json::from_slice(raw.get(12..12 + n).context("The avatar file is cut short")?)?;
        let blob = &raw[12 + n..];
        let bytes = |name: &str, kind: &str, size: usize| slice(&head.arrays, blob, name, kind, size);
        let floats = |name: &str| -> Result<Vec<f32>> { Ok(bytes(name, "float32", 4)?.as_chunks::<4>().0.iter().map(|b| f32::from_le_bytes(*b)).collect()) };
        let ints = |name: &str| -> Result<Vec<u32>> { Ok(bytes(name, "uint32", 4)?.as_chunks::<4>().0.iter().map(|b| u32::from_le_bytes(*b)).collect()) };
        let points = bytes("verts", "uint8", 1)?.to_vec();
        let transform = floats("transform")?;
        let links = transform.iter().enumerate().filter(|(_, v)| **v != 0.0)
            .map(|(i, v)| ((i / PARAMS) as u32, (i % PARAMS) as u32, *v)).collect();
        let morph_at = ints("morph_at")?;
        let vec3 = |i: u32, from: usize| -> [f32; 3] {
            let o = i as usize * head.stride + from;
            std::array::from_fn(|k| f32::from_le_bytes(points[o + k * 4..o + k * 4 + 4].try_into().unwrap()))
        };
        let frames = |body: &str, face: &str| -> Result<Vec<Frame>> {
            let (b, f) = (floats(body)?, floats(face)?);
            Ok(b.chunks(PARAMS).zip(f.chunks(FACE)).map(|(b, f)| Frame { body: b.to_vec(), face: f.to_vec() }).collect())
        };
        let mut outfits: Vec<_> = head.outfits.clone().into_iter().collect();
        outfits.sort_by(|a, b| b.0.cmp(&a.0));
        outfits.sort_by_key(|o| o.0 != "greytshirt");
        let mut avatar = Self {
            rest: morph_at.iter().map(|i| vec3(*i, 0)).collect(),
            rest_normal: morph_at.iter().map(|i| vec3(*i, 12)).collect(),
            rest_facing: Vec::new(),
            morph_slot: morph_at.iter().enumerate().map(|(k, i)| (*i, k as u32)).collect(),
            index: ints("index")?,
            strands: bytes("strands", "uint32", 4)?.to_vec(),
            parents: bytes("parents", "int32", 4)?.as_chunks::<4>().0.iter().map(|b| i32::from_le_bytes(*b)).collect(),
            offsets: floats("offsets")?,
            prerot: floats("prerot")?,
            invbind: joints(&floats("invbind")?),
            links,
            morph: floats("morph")?,
            morph_faces: ints("morph_faces")?,
            poses: head.poses.iter().cloned().zip(frames("pose_params", "pose_face")?).map(|(name, frame)| Pose { name, frame }).collect(),
            clip: frames("clip_params", "clip_face")?,
            test: Test { params: floats("test_params")?, face: floats("test_face")?, joints: floats("test_joints")?, at: ints("test_at")?, points: floats("test_verts")? },
            morph_at,
            points,
            parts: head.parts,
            stride: head.stride,
            irises: head.irises,
            eye: head.eye,
            outfits,
            params: head.params,
        };
        ensure!(avatar.parents.len() == JOINTS && avatar.params.len() == PARAMS && !avatar.clip.is_empty() && !avatar.poses.is_empty(), "The avatar file does not fit this hub");
        // Faces only partly in the moving area are left out, so every corner has a slot.
        avatar.morph_faces = avatar.morph_faces.as_chunks::<3>().0.iter().filter(|t| t.iter().all(|i| avatar.morph_slot.contains_key(i)))
            .flat_map(|t| t.map(|i| avatar.morph_slot[&i])).collect();
        avatar.rest_facing = avatar.facing(&avatar.rest);
        Ok(avatar)
    }

    pub fn param(&self, name: &str) -> Option<usize> {
        self.params.iter().position(|p| p == name)
    }

    /// Where every joint is for these body controls.
    pub fn joints(&self, body: &[f32]) -> Vec<Joint> {
        let mut j = [0.0f32; JOINTS * 7];
        for &(row, col, v) in &self.links {
            j[row as usize] += v * body[col as usize];
        }
        let mut out: Vec<Joint> = Vec::with_capacity(JOINTS);
        for i in 0..JOINTS {
            let (p, o, r) = (&j[i * 7..], &self.offsets[i * 3..], &self.prerot[i * 4..]);
            let own = Joint {
                at: [o[0] + p[0], o[1] + p[1], o[2] + p[2]],
                turn: mul([r[0], r[1], r[2], r[3]], euler([p[3], p[4], p[5]])),
                size: p[6].exp2(),
            };
            out.push(if self.parents[i] < 0 { own } else { chain(out[self.parents[i] as usize], own) });
        }
        out
    }

    /// What each joint does to the points it carries.
    pub fn carry(&self, joints: &[Joint]) -> Vec<Mat> {
        joints.iter().zip(&self.invbind).map(|(j, i)| {
            let m = chain(*j, *i);
            let axes = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]].map(|a| turn(m.turn, a).map(|x| x * m.size));
            std::array::from_fn(|r| [axes[0][r], axes[1][r], axes[2][r], m.at[r]])
        }).collect()
    }

    fn facing(&self, at: &[[f32; 3]]) -> Vec<[f32; 3]> {
        let mut n = vec![[0.0f32; 3]; at.len()];
        for t in self.morph_faces.as_chunks::<3>().0 {
            let [a, b, c] = t.map(|i| at[i as usize]);
            let f = cross(sub(b, a), sub(c, a));
            for i in t {
                for k in 0..3 {
                    n[*i as usize][k] += f[k];
                }
            }
        }
        n.into_iter().map(unit).collect()
    }

    /// Writes the face into `points`: the place and facing of every point it moves.
    pub fn show_face(&self, face: &[f32], points: &mut [u8]) {
        let mut at = self.rest.clone();
        for (k, w) in face.iter().enumerate().filter(|(_, w)| w.abs() > 0.004) {
            for (p, d) in at.iter_mut().zip(self.morph[k * self.rest.len() * 3..].as_chunks::<3>().0) {
                for c in 0..3 {
                    p[c] += w * d[c];
                }
            }
        }
        let facing = self.facing(&at);
        for (s, i) in self.morph_at.iter().enumerate() {
            let n = unit(std::array::from_fn(|k| self.rest_normal[s][k] + facing[s][k] - self.rest_facing[s][k]));
            let o = *i as usize * self.stride;
            for (k, v) in at[s].iter().chain(&n).enumerate() {
                points[o + k * 4..o + k * 4 + 4].copy_from_slice(&v.to_le_bytes());
            }
        }
    }

    /// Largest difference in mm from the original body model, over its two saved poses: joints, then skin.
    pub fn check(&self) -> (f32, f32) {
        let (mut bone, mut skin) = (0.0f32, 0.0f32);
        let apart = |a: [f32; 3], b: &[f32]| (0..3).map(|k| (a[k] - b[k]).abs()).fold(0.0, f32::max) * 10.0;
        // The saved skin points are numbered as in the original; body points here keep its order of first use.
        for t in 0..2 {
            let joints = self.joints(&self.test.params[t * PARAMS..][..PARAMS]);
            for (j, want) in joints.iter().zip(self.test.joints[t * JOINTS * 8..].chunks(8)) {
                bone = bone.max(apart(j.at, want));
            }
            let mut points = self.points.clone();
            self.show_face(&self.test.face[t * FACE..][..FACE], &mut points);
            let carry = self.carry(&joints);
            let n = self.test.at.len();
            for (i, want) in self.test.at.iter().zip(self.test.points[t * n * 3..].as_chunks::<3>().0) {
                let o = *i as usize * self.stride;
                let f = |k: usize| f32::from_le_bytes(points[o + k * 4..o + k * 4 + 4].try_into().unwrap());
                let p = [f(0), f(1), f(2), 1.0];
                let mut q = [0.0f32; 3];
                for b in 0..8 {
                    let (m, w) = (carry[points[o + 32 + b] as usize], points[o + 40 + b] as f32 / 255.0);
                    for (r, q) in q.iter_mut().enumerate() {
                        *q += w * (0..4).map(|k| m[r][k] * p[k]).sum::<f32>();
                    }
                }
                skin = skin.max(apart(q, want));
            }
        }
        (bone, skin)
    }
}

fn slice<'a>(arrays: &HashMap<String, Array>, blob: &'a [u8], name: &str, kind: &str, size: usize) -> Result<&'a [u8]> {
    let a = arrays.get(name).with_context(|| format!("The avatar file has no {name}"))?;
    ensure!(a.kind == kind, "{name} has the wrong type");
    blob.get(a.at..a.at + a.shape.iter().product::<usize>() * size).context("The avatar file is cut short")
}

fn joints(raw: &[f32]) -> Vec<Joint> {
    raw.chunks(8).map(|s| Joint { at: [s[0], s[1], s[2]], turn: [s[3], s[4], s[5], s[6]], size: s[7] }).collect()
}

/// The face each mood shows: control number and strength.
pub fn mood_face(mood: &str) -> &'static [(usize, f32)] {
    match mood {
        "hype" => &[(32, 0.6), (33, 0.6), (4, 0.4), (5, 0.4), (22, 0.5), (23, 0.5), (66, 0.5), (67, 0.5), (68, 0.4), (69, 0.4)],
        "laughing" => &[(32, 0.9), (33, 0.9), (4, 0.75), (5, 0.75), (28, 0.4), (29, 0.4), (70, 0.3), (71, 0.3), (12, 0.2), (13, 0.2)],
        "annoyed" => &[(0, 0.8), (1, 0.8), (28, 0.45), (29, 0.45), (30, 0.4), (31, 0.4), (38, 0.25), (39, 0.25)],
        "sarcastic" => &[(33, 0.55), (5, 0.25), (66, 0.7), (1, 0.35), (28, 0.3), (29, 0.3)],
        "serious" => &[(0, 0.35), (1, 0.35), (28, 0.2), (29, 0.2), (38, 0.15), (39, 0.15)],
        "shocked" => &[(22, 0.9), (23, 0.9), (66, 0.8), (67, 0.8), (68, 0.8), (69, 0.8), (24, 0.25)],
        _ => &[(32, 0.18), (33, 0.18)],
    }
}

/// The gesture a mood starts with when it has something to say.
pub fn mood_pose(mood: &str) -> &'static str {
    match mood {
        "hype" => "win",
        "laughing" => "point",
        "annoyed" => "shrug",
        "sarcastic" => "chin",
        "shocked" => "shocked",
        _ => "desk",
    }
}

/// How the mouth is shaped by a moment of sound: how loud, and how much of it is hiss.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Mouth {
    pub open: f32,
    pub wide: f32,
    pub round: f32,
}

/// Reads the mouth from about 40 ms of voice. Low voices with little hiss round the lips, bright ones spread them.
pub fn mouth(samples: &[f32], rate: u32) -> Mouth {
    if samples.len() < 32 {
        return Mouth::default();
    }
    let power = |hz: f32| {
        let w = std::f32::consts::TAU * hz / rate as f32;
        let (mut a, mut b) = (0.0f32, 0.0f32);
        for (i, s) in samples.iter().enumerate() {
            let hann = 0.5 - 0.5 * (std::f32::consts::TAU * i as f32 / samples.len() as f32).cos();
            let (y, x) = (w * i as f32).sin_cos();
            a += s * hann * x;
            b += s * hann * y;
        }
        (a * a + b * b).sqrt() / samples.len() as f32
    };
    let band = |list: &[f32]| list.iter().map(|h| power(*h)).sum::<f32>() / list.len() as f32;
    let rms = (samples.iter().map(|s| s * s).sum::<f32>() / samples.len() as f32).sqrt();
    let loud = ((rms.max(1e-5).log10() * 20.0 + 42.0) / 26.0).clamp(0.0, 1.0);
    let (low, first, bright, hiss) = (band(&[250.0, 350.0, 450.0]), band(&[600.0, 750.0, 900.0]), band(&[1800.0, 2200.0, 2600.0]), band(&[5000.0, 6000.0, 7000.0]));
    let all = low + first + bright + hiss + 1e-6;
    let open = loud * (0.25 + 1.5 * first / all) * (1.0 - (2.5 * hiss / all).min(0.8));
    Mouth { open: open.clamp(0.0, 1.0), wide: (loud * 3.0 * (bright + hiss) / all).clamp(0.0, 1.0), round: (loud * (1.6 * low / all - 0.55)).clamp(0.0, 1.0) }
}

const SPRING: f32 = 9.0;

/// Turns moods, gestures and sound into body and face controls, a little at a time so nothing jumps.
pub struct Performer {
    pub mood: String,
    pub pose: String,
    /// Shows the recorded talking clip as it was.
    pub replay: bool,
    /// The face controls the live picture is drawn from. The mesh then makes the same face.
    pub follow: Option<Arc<[f32]>>,
    followed: Vec<f32>,
    time: f32,
    pose_ends: f32,
    arms: Vec<usize>,
    hands: Vec<f32>,
    rush: Vec<f32>,
    feel: [f32; FACE],
    lips: Mouth,
    lively: f32,
    blink: f32,
    seed: u32,
}

impl Performer {
    pub fn new(a: &Avatar) -> Self {
        let own = ["clavicle", "uparm", "elbow", "lowarm", "wrist", "thumb", "index", "middle", "ring", "pinky"];
        let arms: Vec<usize> = (0..PARAMS).filter(|i| own.iter().any(|k| a.params[*i].contains(k)) && !a.params[*i].contains("length")).collect();
        let hands = arms.iter().map(|i| a.poses[0].frame.body[*i]).collect();
        Self { mood: "chill".into(), pose: "desk".into(), replay: false, follow: None, followed: vec![], time: 0.0, pose_ends: f32::MAX, rush: vec![0.0; arms.len()], arms, hands, feel: [0.0; FACE], lips: Mouth::default(), lively: 0.4, blink: 2.0, seed: 7 }
    }

    /// Makes a gesture for a while, then goes back to the desk.
    pub fn gesture(&mut self, name: &str, seconds: f32) {
        self.pose = name.into();
        self.pose_ends = self.time + seconds;
    }

    fn chance(&mut self) -> f32 {
        self.seed = self.seed.wrapping_mul(1664525).wrapping_add(1013904223);
        (self.seed >> 8) as f32 / (1u32 << 24) as f32
    }

    /// Moves on by `dt` seconds. `voice` is the mouth right now, or None when silent.
    pub fn step(&mut self, a: &Avatar, dt: f32, voice: Option<Mouth>) -> Frame {
        let dt = dt.clamp(0.0, 0.1);
        self.time += dt;
        if self.time > self.pose_ends {
            (self.pose, self.pose_ends) = ("desk".into(), f32::MAX);
        }
        // The recorded movement runs forwards, then backwards, so it never jumps.
        let last = (a.clip.len() - 1) as f32;
        let at = if self.replay { (self.time * 30.0) % last } else { last - ((self.time * 24.0) % (2.0 * last) - last).abs() };
        let (i, part) = ((at as usize).min(a.clip.len() - 2), at.fract());
        let (now, next) = (&a.clip[i], &a.clip[i + 1]);
        let mix = |x: &[f32], y: &[f32]| x.iter().zip(y).map(|(x, y)| x + (y - x) * part).collect::<Vec<f32>>();
        let mut out = Frame { body: mix(&now.body, &next.body), face: mix(&now.face, &next.face) };
        if self.replay {
            return out;
        }
        let ease = |rate: f32| 1.0 - (-dt * rate).exp();
        self.lively += (if voice.is_some() { 1.0 } else { 0.45 } - self.lively) * ease(2.5);
        let calm = &a.poses[0].frame.body;
        for (v, c) in out.body.iter_mut().zip(calm) {
            *v = c + (*v - c) * self.lively;
        }
        let goal = a.poses.iter().find(|p| p.name == self.pose).unwrap_or(&a.poses[0]);
        for (k, i) in self.arms.iter().enumerate() {
            // A spring without bounce: it speeds up and slows down like an arm does.
            self.rush[k] += (SPRING * SPRING * (goal.frame.body[*i] - self.hands[k]) - 2.0 * SPRING * self.rush[k]) * dt;
            self.hands[k] += self.rush[k] * dt;
            out.body[*i] = self.hands[k] + if self.pose == "desk" { out.body[*i] - calm[*i] } else { 0.0 };
        }
        let mut want = [0.0f32; FACE];
        for (k, v) in mood_face(&self.mood) {
            want[*k] = *v;
        }
        for (f, w) in self.feel.iter_mut().zip(want) {
            *f += (w - *f) * ease(6.0);
        }
        let m = voice.unwrap_or_default();
        for (have, want) in [(&mut self.lips.open, m.open), (&mut self.lips.wide, m.wide), (&mut self.lips.round, m.round)] {
            *have += (want - *have) * ease(if want > *have { 32.0 } else { 20.0 });
        }
        self.blink -= dt;
        if self.blink < -0.16 {
            self.blink = 1.6 + 3.4 * self.chance();
        }
        let shut = if self.blink < 0.0 { 1.0 - ((self.blink + 0.08) / 0.08).abs() } else { 0.0 };
        let face = &mut out.face;
        face.copy_from_slice(&self.feel);
        let mut add = |k: usize, v: f32| face[k] = (face[k] + v).clamp(0.0, 1.0);
        let l = self.lips;
        add(24, 0.62 * l.open);
        for k in [42, 43] { add(k, 0.35 * l.wide); }
        for k in [70, 71] { add(k, 0.35 * l.open + 0.15 * l.wide); }
        for k in [51, 53] { add(k, 0.45 * l.open + 0.2 * l.wide); }
        for k in [34, 35, 36, 37] { add(k, 0.55 * l.round); }
        for k in [40, 41] { add(k, 0.45 * l.round); }
        for k in [66, 67] { add(k, 0.25 * l.open); }
        for k in [68, 69] { add(k, 0.32 * (1.0 - shut)); }
        for k in [12, 13] { add(k, shut); }
        match &self.follow {
            Some(to) if to.len() == FACE => {
                if self.followed.len() != FACE {
                    self.followed = out.face.clone();
                }
                // The controls come 25 times a second and the mesh is drawn more often, so it glides between them.
                for (f, t) in self.followed.iter_mut().zip(to.iter()) {
                    *f += (t - *f) * ease(40.0);
                }
                out.face.copy_from_slice(&self.followed);
            }
            _ => self.followed.clear(),
        }
        out
    }
}
