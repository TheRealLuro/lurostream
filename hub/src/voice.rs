//! Runs the voice worker (Python) and hands its sound to the hub piece by piece.
use crate::thumbs::hide_console;
use crate::transcribe::worker;
use anyhow::{Context, Result, ensure};
use base64::Engine;
use serde::Deserialize;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{Receiver, TryRecvError, channel};

#[derive(Debug, PartialEq)]
pub enum Event {
    Ready,
    Sound { id: u64, rate: u32, samples: Vec<f32> },
    /// `first` is how long the first sound took, `seconds` how long the line is.
    Done { id: u64, first: f32, seconds: f32 },
    Failed { id: u64, why: String },
    /// The worker is gone.
    Crashed(String),
}

#[derive(Default, Deserialize)]
#[serde(default)]
struct Answer {
    ready: bool,
    id: u64,
    rate: u32,
    pcm: String,
    done: bool,
    first: f32,
    seconds: f32,
    error: Option<String>,
}

pub struct Voice {
    child: Child,
    stdin: ChildStdin,
    events: Receiver<Event>,
    log: PathBuf,
    pub ready: bool,
    over: bool,
}

/// The owner's trained voices, newest first. Each is one file in `data/voices`.
pub fn trained(data: &Path) -> Vec<PathBuf> {
    let mut found: Vec<_> = std::fs::read_dir(data.join("voices")).into_iter().flatten().flatten()
        .map(|f| f.path()).filter(|p| p.extension().is_some_and(|e| e == "gguf"))
        .map(|p| (p.metadata().and_then(|m| m.modified()).ok(), p)).collect();
    found.sort_by(|a, b| b.cmp(a));
    found.into_iter().map(|(_, p)| p).collect()
}

impl Voice {
    /// Starts the owner's trained voice, or a stock one.
    pub fn start(log: PathBuf, trained: Option<&Path>) -> Result<Self> {
        let script = worker("voice.py")?;
        let dir = script.parent().and_then(Path::parent).context("no project folder")?.join("models/qwen3-tts-gguf");
        let (talker, speaker) = match trained {
            Some(file) => (std::path::absolute(file)?, "me"),
            None => (dir.join("qwen-talker-1.7b-customvoice-Q8_0.gguf"), "ryan"),
        };
        let files = [talker, dir.join("qwen-tokenizer-12hz-Q8_0.gguf")];
        for f in &files {
            ensure!(f.exists(), "The voice file is missing: {}", f.display());
        }
        let mut cmd = Command::new("uv");
        cmd.args(["run", "--no-project", "--quiet", "--script"]).arg(&script).args(&files).arg(speaker);
        Self::start_with(cmd, log)
    }

    pub fn start_with(mut cmd: Command, log: PathBuf) -> Result<Self> {
        hide_console(&mut cmd);
        let mut child = cmd
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(std::fs::File::create(&log)?)
            .spawn()
            .context("Could not start the voice. It needs uv")?;
        let stdin = child.stdin.take().context("no input")?;
        let stdout = child.stdout.take().context("no output")?;
        let (tx, events) = channel();
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if let Some(event) = read(&line)
                    && tx.send(event).is_err()
                {
                    return;
                }
            }
        });
        Ok(Self { child, stdin, events, log, ready: false, over: false })
    }

    pub fn say(&mut self, id: u64, text: &str, mood: &str, fast: bool) -> Result<()> {
        self.send(serde_json::json!({ "id": id, "text": text, "mood": mood, "fast": fast }))
    }

    /// Drops the line being said and everything waiting.
    pub fn stop(&mut self) -> Result<()> {
        self.send(serde_json::json!({ "stop": true }))
    }

    fn send(&mut self, request: serde_json::Value) -> Result<()> {
        writeln!(self.stdin, "{request}").and_then(|_| self.stdin.flush()).context("The voice has stopped")
    }

    /// Call often. Returns what has happened since the last call.
    pub fn poll(&mut self) -> Vec<Event> {
        let mut out = Vec::new();
        while !self.over {
            match self.events.try_recv() {
                Ok(event) => {
                    self.ready |= event == Event::Ready;
                    out.push(event);
                }
                Err(TryRecvError::Empty) => break,
                Err(TryRecvError::Disconnected) => {
                    self.over = true;
                    let log = std::fs::read(&self.log).unwrap_or_default();
                    let log = String::from_utf8_lossy(&log);
                    let last = log.lines().rev().find(|l| !l.trim().is_empty()).unwrap_or("no reason given");
                    out.push(Event::Crashed(last.to_owned()));
                }
            }
        }
        out
    }
}

impl Drop for Voice {
    fn drop(&mut self) {
        // uv starts Python as a child of its own, so stopping uv alone would leave the voice on the graphics card.
        let mut kill = Command::new("taskkill");
        kill.args(["/T", "/F", "/PID", &self.child.id().to_string()]).stdout(Stdio::null()).stderr(Stdio::null());
        hide_console(&mut kill);
        let _ = kill.status();
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

fn read(line: &str) -> Option<Event> {
    let a: Answer = serde_json::from_str(line).ok()?;
    Some(if a.ready {
        Event::Ready
    } else if let Some(why) = a.error {
        Event::Failed { id: a.id, why }
    } else if a.done {
        Event::Done { id: a.id, first: a.first, seconds: a.seconds }
    } else {
        let bytes = base64::engine::general_purpose::STANDARD.decode(a.pcm).ok()?;
        let samples = bytes.chunks_exact(2).map(|b| i16::from_le_bytes([b[0], b[1]]) as f32 / 32768.0).collect();
        Event::Sound { id: a.id, rate: a.rate, samples }
    })
}
