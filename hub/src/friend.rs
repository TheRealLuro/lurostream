//! Runs the friend (Python): somebody to talk to while the owner records. It hears each answer and follows up on it.
use crate::thumbs::hide_console;
use crate::worker::{kill_tree, last_words, worker};
use anyhow::{Context, Result};
use serde::Deserialize;
use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{Receiver, TryRecvError, channel};

#[derive(Debug, PartialEq)]
pub enum Event {
    /// Whether it follows up by itself. Without room for the language model it only has set questions.
    Ready { thinks: bool },
    Heard { id: u64, text: String },
    Says { id: u64, user: String, text: String, mood: String },
    /// Everything it knows of the owner's own sayings, and in how many answers each one was. The most used first.
    Sayings(Vec<(String, u32)>),
    Failed { id: u64, why: String },
    /// It is gone.
    Crashed(String),
}

#[derive(Default, Deserialize)]
#[serde(default)]
struct Line {
    ready: bool,
    thinks: bool,
    sayings: Option<HashMap<String, u32>>,
    id: u64,
    heard: Option<String>,
    user: String,
    say: Option<String>,
    mood: String,
    error: Option<String>,
}

pub struct Friend {
    child: Child,
    stdin: ChildStdin,
    events: Receiver<Event>,
    log: PathBuf,
    over: bool,
}

impl Friend {
    pub fn start(data: &Path) -> Result<Self> {
        let mut cmd = Command::new("uv");
        cmd.args(["run", "--no-project", "--quiet", "--script"]).arg(worker("friend.py")?).arg(std::path::absolute(data)?);
        Self::start_with(cmd, data.join("friend.log"))
    }

    pub fn start_with(mut cmd: Command, log: PathBuf) -> Result<Self> {
        hide_console(&mut cmd);
        let mut child = cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(std::fs::File::create(&log)?).spawn()
            .context("Could not start the talk. It needs uv")?;
        let stdin = child.stdin.take().context("no input")?;
        let stdout = child.stdout.take().context("no output")?;
        let (tx, events) = channel();
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                for event in read(&line) {
                    if tx.send(event).is_err() {
                        return;
                    }
                }
            }
        });
        Ok(Self { child, stdin, events, log, over: false })
    }

    /// Asks for a new topic.
    pub fn open(&mut self, id: u64) -> Result<()> {
        self.send(serde_json::json!({ "id": id, "open": true }))
    }

    pub fn answer(&mut self, id: u64, clip: &Path) -> Result<()> {
        self.send(serde_json::json!({ "id": id, "path": clip }))
    }

    /// The last answer does not count, so it asks the same thing again.
    pub fn again(&mut self, id: u64) -> Result<()> {
        self.send(serde_json::json!({ "id": id, "again": true }))
    }

    fn send(&mut self, request: serde_json::Value) -> Result<()> {
        writeln!(self.stdin, "{request}").and_then(|_| self.stdin.flush()).context("The talk has stopped")
    }

    /// Call often. Returns what has happened since the last call.
    pub fn poll(&mut self) -> Vec<Event> {
        let mut out = Vec::new();
        while !self.over {
            match self.events.try_recv() {
                Ok(event) => out.push(event),
                Err(TryRecvError::Empty) => break,
                Err(TryRecvError::Disconnected) => {
                    self.over = true;
                    out.push(Event::Crashed(last_words(&self.log)));
                }
            }
        }
        out
    }
}

impl Drop for Friend {
    fn drop(&mut self) {
        kill_tree(&mut self.child);
    }
}

fn read(line: &str) -> Vec<Event> {
    let Ok(l) = serde_json::from_str::<Line>(line) else { return Vec::new() };
    let mut out = Vec::new();
    if l.ready {
        out.push(Event::Ready { thinks: l.thinks });
    }
    if let Some(found) = l.sayings {
        let mut found: Vec<_> = found.into_iter().collect();
        found.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));
        out.push(Event::Sayings(found));
    }
    if let Some(why) = l.error {
        out.push(Event::Failed { id: l.id, why });
    } else if let Some(text) = l.heard {
        out.push(Event::Heard { id: l.id, text });
    } else if let Some(text) = l.say {
        out.push(Event::Says { id: l.id, user: l.user, text, mood: l.mood });
    }
    out
}
