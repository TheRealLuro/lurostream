//! Runs the transcript worker (Python) and passes clips to it one at a time.
use crate::thumbs::hide_console;
use anyhow::{Context, Result};
use serde::Deserialize;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{Receiver, TryRecvError, channel};

#[derive(Debug, Default, Deserialize)]
#[serde(default)]
struct Answer {
    ready: bool,
    id: String,
    text: String,
    error: Option<String>,
}

#[derive(Debug, PartialEq)]
pub enum Event {
    Text { id: String, text: String },
    Failed { id: String, why: String },
    /// Every clip has been answered.
    Finished,
    /// The worker stopped early.
    Crashed(String),
}

pub struct Transcriber {
    child: Child,
    answers: Receiver<Answer>,
    log: PathBuf,
    pub total: usize,
    pub done: usize,
    pub ready: bool,
    over: bool,
}

/// A worker script: beside the exe when installed, in the repo during development.
pub fn worker(name: &str) -> Result<PathBuf> {
    let beside = std::env::current_exe().ok().and_then(|e| Some(e.parent()?.join("workers").join(name)));
    let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("../workers").join(name);
    beside.into_iter().chain([repo]).find(|p| p.exists()).with_context(|| format!("workers/{name} is missing"))
}

impl Transcriber {
    pub fn start(clips: Vec<(String, PathBuf)>, log: PathBuf) -> Result<Self> {
        let mut cmd = Command::new("uv");
        cmd.args(["run", "--no-project", "--quiet", "--script"]).arg(worker("transcribe.py")?);
        Self::start_with(cmd, clips, log)
    }

    pub fn start_with(mut cmd: Command, clips: Vec<(String, PathBuf)>, log: PathBuf) -> Result<Self> {
        hide_console(&mut cmd);
        let mut child = cmd
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(std::fs::File::create(&log)?)
            .spawn()
            .context("Could not start the transcript worker. It needs uv")?;
        let mut stdin = child.stdin.take().context("no input")?;
        let stdout = child.stdout.take().context("no output")?;
        let total = clips.len();
        // Closing the input at the end tells the worker there is nothing more to do.
        std::thread::spawn(move || {
            for (id, path) in clips {
                let line = serde_json::json!({ "id": id, "path": path }).to_string();
                if writeln!(stdin, "{line}").is_err() {
                    return;
                }
            }
        });
        let (tx, answers) = channel();
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if let Ok(answer) = serde_json::from_str(&line)
                    && tx.send(answer).is_err()
                {
                    return;
                }
            }
        });
        Ok(Self { child, answers, log, total, done: 0, ready: false, over: false })
    }

    /// Call often. Returns what has happened since the last call.
    pub fn poll(&mut self) -> Vec<Event> {
        let mut events = Vec::new();
        while !self.over {
            match self.answers.try_recv() {
                Ok(a) if a.ready => self.ready = true,
                Ok(a) => {
                    self.done += 1;
                    events.push(match a.error {
                        Some(why) => Event::Failed { id: a.id, why },
                        None => Event::Text { id: a.id, text: a.text },
                    });
                    if self.done >= self.total {
                        self.over = true;
                        events.push(Event::Finished);
                    }
                }
                Err(TryRecvError::Empty) => break,
                Err(TryRecvError::Disconnected) => {
                    self.over = true;
                    let log = std::fs::read_to_string(&self.log).unwrap_or_default();
                    let last = log.lines().rev().find(|l| !l.trim().is_empty()).unwrap_or("no reason given");
                    events.push(Event::Crashed(last.to_owned()));
                }
            }
        }
        events
    }
}

impl Drop for Transcriber {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
