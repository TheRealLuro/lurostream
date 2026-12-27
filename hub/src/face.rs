//! Runs the live picture of the owner (Python): their real video, saying what the voice says.
//! The sound of a line waits for its first picture, so lips and voice start together.
use crate::thumbs::hide_console;
use crate::worker::{kill_tree, last_words, worker};
use anyhow::{Context, Result, ensure};
use base64::Engine;
use egui::ColorImage;
use serde::Deserialize;
use std::collections::VecDeque;
use std::io::{BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::Arc;
use std::sync::mpsc::{Receiver, TryRecvError, channel};
use std::time::{Duration, Instant};

const PER_SECOND: f32 = 25.0;
/// Windows plays sound a little after it is handed over.
const SPEAKER_DELAY: Duration = Duration::from_millis(60);
/// Pictures that must be ready behind the first one before a line starts.
const SPARE: u32 = 3;
/// A line is heard without its picture rather than not at all.
const PATIENCE: Duration = Duration::from_secs(6);

/// What comes before the colours of a picture: its number, its turn and the mesh's face controls.
const HEAD: usize = 8 + crate::avatar::FACE * 4;

/// A piece of the voice, ready to be played.
#[derive(Clone, Debug, PartialEq)]
pub struct Sound {
    pub id: u64,
    pub rate: u32,
    pub samples: Vec<f32>,
}

/// One picture of the owner, and the face controls of the 3D mesh it was drawn from.
#[derive(Clone)]
pub struct Picture {
    pub image: Arc<ColorImage>,
    pub face: Arc<[f32]>,
}

struct Line {
    id: u64,
    came: Instant,
    /// The picture this line begins with.
    starts: Option<u32>,
    sound: Vec<Sound>,
    done: bool,
    playing: bool,
}

/// Decides which picture is on screen, and when each line may be heard.
#[derive(Default)]
pub struct Sync {
    pictures: VecDeque<(u32, Picture)>,
    /// How often it was told to be quiet. Anything made before the last time is dropped.
    turn: u32,
    /// The picture to show next.
    next: u32,
    /// A picture, and when it is due. The others follow from it.
    clock: Option<(u32, Instant)>,
    lines: VecDeque<Line>,
    heard_until: Option<Instant>,
    /// Pictures shown, and those that came too late to be shown.
    pub seen: (u32, u32),
}

impl Sync {
    pub fn picture(&mut self, number: u32, turn: u32, picture: Picture) {
        if turn == self.turn && number >= self.next {
            self.pictures.push_back((number, picture));
        }
    }

    pub fn starts(&mut self, id: u64, number: u32, turn: u32) {
        if turn == self.turn
            && let Some(l) = self.lines.iter_mut().find(|l| l.id == id)
        {
            l.starts = Some(number);
        }
    }

    pub fn hear(&mut self, sound: Sound, now: Instant) {
        if self.lines.back().is_none_or(|l| l.id != sound.id) {
            self.lines.push_back(Line { id: sound.id, came: now, starts: None, sound: vec![], done: false, playing: false });
        }
        self.lines.back_mut().unwrap().sound.push(sound);
    }

    pub fn done(&mut self, id: u64) {
        if let Some(l) = self.lines.iter_mut().find(|l| l.id == id) {
            l.done = true;
        }
    }

    /// Something has been made that is not being heard yet.
    pub fn is_waiting(&self) -> bool {
        self.lines.iter().any(|l| !l.playing)
    }

    /// Forgets everything that has not been shown or heard, and gives the number of the last picture shown.
    pub fn stop(&mut self) -> i64 {
        self.turn += 1;
        self.pictures.clear();
        self.lines.clear();
        (self.clock, self.heard_until) = (None, None);
        self.next as i64 - 1
    }

    /// Gives up on the pictures: all the sound that was waiting for them.
    pub fn release(&mut self) -> Vec<Sound> {
        self.lines.iter_mut().flat_map(|l| std::mem::take(&mut l.sound)).collect()
    }

    /// The sound to play now, and the picture to show if it is a new one.
    pub fn step(&mut self, now: Instant) -> (Vec<Sound>, Option<(u32, Picture)>) {
        let newest = self.pictures.back().map(|p| p.0);
        let mut last = u32::MAX;
        if let Some(l) = self.lines.iter_mut().find(|l| !l.playing) {
            match l.starts {
                Some(s) if self.next >= s && newest.is_some_and(|n| n >= s + SPARE) => {
                    l.playing = true;
                    self.clock = Some((s, now + SPEAKER_DELAY));
                }
                // The line before it keeps its own pictures.
                Some(s) => last = s.saturating_sub(1),
                None => {}
            }
            l.playing |= now.saturating_duration_since(l.came) > PATIENCE;
        }
        let mut out = Vec::new();
        for l in self.lines.iter_mut().filter(|l| l.playing) {
            out.append(&mut l.sound);
        }
        for s in &out {
            let from = self.heard_until.map_or(now, |t| t.max(now));
            self.heard_until = Some(from + Duration::from_secs_f32(s.samples.len() as f32 / s.rate.max(1) as f32));
        }
        while self.lines.front().is_some_and(|l| l.playing && l.done) {
            self.lines.pop_front();
        }

        let (first, at) = *self.clock.get_or_insert((self.next, now));
        if now < at {
            return (out, None);
        }
        let due = first + ((now - at).as_secs_f32() * PER_SECOND) as u32;
        let mut shown = None;
        while self.pictures.front().is_some_and(|p| p.0 <= due.min(last)) {
            self.seen.1 += shown.is_some() as u32;
            shown = self.pictures.pop_front();
        }
        self.seen.0 += shown.is_some() as u32;
        if let Some((n, _)) = &shown {
            self.next = n + 1;
        }
        // While it is quiet a late picture is waited for. While it speaks the voice goes on, and late pictures are skipped.
        if due >= self.next && self.heard_until.is_none_or(|t| t <= now) {
            self.clock = Some((self.next, now));
        }
        (out, shown)
    }
}

enum Message {
    Ready,
    Starts { id: u64, number: u32, turn: u32 },
    Picture { number: u32, turn: u32, picture: Picture },
    Problem(String),
}

#[derive(Default, Deserialize)]
#[serde(default)]
struct Note {
    ready: bool,
    id: u64,
    starts: Option<u32>,
    turn: u32,
    error: Option<String>,
}

pub struct Face {
    child: Child,
    stdin: ChildStdin,
    messages: Receiver<Message>,
    log: PathBuf,
    pub ready: bool,
    /// Why it is gone.
    pub over: Option<String>,
    sync: Sync,
}

/// Where the owner's looks are kept, one `.frames`, `.npz` and `.jpg` each.
pub fn folder(data: &Path) -> PathBuf {
    data.join("avatar/real/live")
}

/// The outfits that can be shown, the filmed one first.
pub fn looks(data: &Path) -> Vec<String> {
    let mut found: Vec<_> = std::fs::read_dir(folder(data)).into_iter().flatten().flatten().map(|f| f.path())
        .filter(|p| p.extension().is_some_and(|e| e == "frames") && p.with_extension("npz").exists())
        .filter_map(|p| Some((std::cmp::Reverse(p.metadata().ok()?.len()), p.file_stem()?.to_string_lossy().into_owned()))).collect();
    found.sort();
    found.into_iter().map(|(_, n)| n).collect()
}

impl Face {
    pub fn start(data: &Path, log: PathBuf) -> Result<Self> {
        let script = worker("face/live.py")?;
        let root = script.ancestors().nth(3).context("no project folder")?;
        let parts = [root.join("tools/ditto"), root.join("models/ditto"), std::path::absolute(folder(data))?, std::path::absolute(data.join("avatar/real/you.npz"))?];
        for p in &parts {
            ensure!(p.exists(), "Part of the live picture is missing: {}", p.display());
        }
        let mut cmd = Command::new("uv");
        cmd.args(["run", "--no-project", "--quiet", "--script"]).arg(&script).args(&parts);
        Self::start_with(cmd, log)
    }

    pub fn start_with(mut cmd: Command, log: PathBuf) -> Result<Self> {
        hide_console(&mut cmd);
        let mut child = cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(std::fs::File::create(&log)?).spawn()
            .context("Could not start the live picture. It needs uv")?;
        let stdin = child.stdin.take().context("no input")?;
        let mut from = BufReader::with_capacity(1 << 20, child.stdout.take().context("no output")?);
        let (tx, messages) = channel();
        std::thread::spawn(move || {
            let mut size = [0; 2];
            while let Some(m) = read(&mut from, &mut size) {
                if m.is_some_and(|m| tx.send(m).is_err()) {
                    return;
                }
            }
        });
        Ok(Self { child, stdin, messages, log, ready: false, over: None, sync: Sync::default() })
    }

    fn send(&mut self, request: serde_json::Value) {
        // If it is gone, `poll` says why.
        let _ = writeln!(self.stdin, "{request}").and_then(|_| self.stdin.flush());
    }

    /// The voice has made more of line `id`. It is played when `step` gives it back.
    pub fn hear(&mut self, id: u64, mood: &str, rate: u32, samples: Vec<f32>) {
        let bytes: Vec<u8> = samples.iter().flat_map(|s| ((s.clamp(-1.0, 1.0) * 32767.0) as i16).to_le_bytes()).collect();
        let pcm = base64::engine::general_purpose::STANDARD.encode(bytes);
        self.send(serde_json::json!({ "id": id, "mood": mood, "rate": rate, "pcm": pcm }));
        self.sync.hear(Sound { id, rate, samples }, Instant::now());
    }

    pub fn done(&mut self, id: u64) {
        self.send(serde_json::json!({ "id": id, "done": true }));
        self.sync.done(id);
    }

    pub fn look(&mut self, name: &str) {
        self.send(serde_json::json!({ "look": name }));
    }

    /// The mood it has while it says nothing.
    pub fn mood(&mut self, name: &str) {
        self.send(serde_json::json!({ "mood": name }));
    }

    pub fn stop(&mut self) {
        let shown = self.sync.stop();
        self.send(serde_json::json!({ "stop": shown }));
    }

    pub fn is_waiting(&self) -> bool {
        self.sync.is_waiting()
    }

    /// Pictures shown so far, and those skipped because they came too late.
    pub fn seen(&self) -> (u32, u32) {
        self.sync.seen
    }

    pub fn release(&mut self) -> Vec<Sound> {
        let sound = self.sync.release();
        self.stop();
        sound
    }

    /// Call often. Gives the sound to play now and the picture to show, if there is a new one.
    pub fn step(&mut self, now: Instant) -> (Vec<Sound>, Option<Picture>) {
        while self.over.is_none() {
            match self.messages.try_recv() {
                Ok(Message::Ready) => self.ready = true,
                Ok(Message::Starts { id, number, turn }) => self.sync.starts(id, number, turn),
                Ok(Message::Picture { number, turn, picture }) => self.sync.picture(number, turn, picture),
                Ok(Message::Problem(why)) => self.over = Some(why),
                Err(TryRecvError::Empty) => break,
                Err(TryRecvError::Disconnected) => self.over = Some(last_words(&self.log)),
            }
        }
        let (sound, picture) = self.sync.step(now);
        if let Some((n, _)) = &picture {
            self.send(serde_json::json!({ "shown": n }));
        }
        (sound, picture.map(|p| p.1))
    }
}

impl Drop for Face {
    fn drop(&mut self) {
        kill_tree(&mut self.child);
    }
}

/// One message: its kind, its size and its data. The inner None is a message that means nothing here.
fn read(from: &mut impl Read, size: &mut [usize; 2]) -> Option<Option<Message>> {
    let mut head = [0; 5];
    from.read_exact(&mut head).ok()?;
    let long = u32::from_le_bytes(head[1..].try_into().unwrap()) as usize;
    // No message is larger than a 4K picture. Anything else means the stream is broken.
    if long > 3840 * 2160 * 3 + HEAD {
        return None;
    }
    let mut data = vec![0; long];
    from.read_exact(&mut data).ok()?;
    if head[0] == b'P' {
        let number = |i: usize| Some(u32::from_le_bytes(data.get(i..i + 4)?.try_into().ok()?));
        let (n, turn) = (number(0)?, number(4)?);
        let Some(rgb) = data.get(HEAD..) else { return Some(None) };
        let face = data[8..HEAD].as_chunks::<4>().0.iter().map(|b| f32::from_le_bytes(*b)).collect();
        if size[0] * size[1] * 3 != rgb.len() || rgb.is_empty() {
            return Some(None);
        }
        let picture = Picture { image: Arc::new(ColorImage::from_rgb(*size, rgb)), face };
        return Some(Some(Message::Picture { number: n, turn, picture }));
    }
    let Ok(note) = serde_json::from_slice::<Note>(&data) else { return Some(None) };
    if note.ready {
        let v: serde_json::Value = serde_json::from_slice(&data).ok()?;
        *size = [0, 1].map(|i| v["size"][i].as_u64().unwrap_or(0) as usize);
        return Some(Some(Message::Ready));
    }
    Some(match (note.error, note.starts) {
        (Some(why), _) => Some(Message::Problem(why)),
        (_, Some(number)) => Some(Message::Starts { id: note.id, number, turn: note.turn }),
        _ => None,
    })
}
