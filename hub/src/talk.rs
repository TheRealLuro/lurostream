//! Runs the talker (Python), which talks over the real game: Luro writes the lines, the owner's voice says them.
use crate::thumbs::hide_console;
use crate::worker::{kill_tree, last_words, worker};
use anyhow::{Context, Result};
use serde::Deserialize;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{Receiver, TryRecvError, channel};

/// Something it said, and why.
#[derive(Clone, Debug, Default, Deserialize, PartialEq)]
#[serde(default)]
pub struct Said {
    pub mood: String,
    pub text: String,
    /// gift, streak over, chat, just talking and so on.
    pub about: String,
    /// What happened, as Luro was told.
    pub to: String,
}

#[derive(Debug, PartialEq)]
pub enum Event {
    Ready,
    Said(Said),
    /// One line went wrong. It goes on.
    Trouble(String),
    /// It is gone.
    Crashed(String),
}

pub struct Talk {
    child: Child,
    stdin: ChildStdin,
    events: Receiver<Event>,
    log: PathBuf,
    pub ready: bool,
    over: bool,
}

impl Talk {
    /// `outputs` are parts of the names of the sound outputs. Without any, and without `hear`, the voice plays inside the page of the game. `chat` is the fake chat it should answer.
    pub fn start(data: &Path, voice: &Path, outputs: &[&str], hear: bool, chat: Option<&Path>) -> Result<Self> {
        let mut cmd = Command::new("uv");
        cmd.args(["run", "--no-project", "--quiet", "--script"]).arg(worker("talker.py")?).arg(std::path::absolute(data)?).arg(std::path::absolute(voice)?);
        for out in outputs {
            cmd.args(["--out", out]);
        }
        if hear {
            cmd.arg("--hear");
        } else if outputs.is_empty() {
            cmd.arg("--page");
        }
        if let Some(chat) = chat {
            cmd.arg("--chat").arg(std::path::absolute(chat)?);
        }
        Self::start_with(cmd, data.join("talk.log"))
    }

    pub fn start_with(mut cmd: Command, log: PathBuf) -> Result<Self> {
        hide_console(&mut cmd);
        let mut child = cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(std::fs::File::create(&log)?).spawn()
            .context("Could not start the talking. It needs uv")?;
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

    /// Silence at once.
    pub fn hush(&mut self) -> Result<()> {
        self.send(serde_json::json!({ "hush": true }))
    }

    /// A chat comment, as if a viewer wrote it.
    pub fn comment(&mut self, user: &str, text: &str) -> Result<()> {
        self.send(serde_json::json!({ "chat": { "user": user, "text": text } }))
    }

    fn send(&mut self, request: serde_json::Value) -> Result<()> {
        writeln!(self.stdin, "{request}").and_then(|_| self.stdin.flush()).context("The talking has stopped")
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
                    out.push(Event::Crashed(last_words(&self.log)));
                }
            }
        }
        out
    }
}

impl Drop for Talk {
    fn drop(&mut self) {
        kill_tree(&mut self.child);
    }
}

fn read(line: &str) -> Option<Event> {
    let v: serde_json::Value = serde_json::from_str(line).ok()?;
    Some(if v.get("ready").is_some() {
        Event::Ready
    } else if let Some(why) = v.get("error") {
        Event::Trouble(why.as_str().unwrap_or_default().to_owned())
    } else {
        Event::Said(serde_json::from_value(v.get("said")?.clone()).ok()?)
    })
}
