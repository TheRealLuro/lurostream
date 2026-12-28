//! Runs Luro (Python worker plus llama-server), which writes what the twin says from the owner's own answers.
use crate::chat::ChatEvent;
use crate::model::Reaction;
use crate::thumbs::hide_console;
use crate::worker::{kill_tree, last_words, worker};
use anyhow::{Context, Result};
use serde::Deserialize;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{Receiver, TryRecvError, channel};

#[derive(Clone, Debug, Default, Deserialize, PartialEq)]
#[serde(default)]
pub struct Reply {
    pub id: u64,
    pub mood: String,
    pub speed: String,
    pub text: String,
}

#[derive(Debug, PartialEq)]
pub enum Event {
    Ready,
    Reply(Reply),
    Failed { id: u64, why: String },
    /// The worker is gone.
    Crashed(String),
}

pub struct Brain {
    child: Child,
    stdin: ChildStdin,
    events: Receiver<Event>,
    log: PathBuf,
    pub ready: bool,
    over: bool,
}

impl Brain {
    pub fn start(data: &Path, log: PathBuf) -> Result<Self> {
        let mut cmd = Command::new("uv");
        cmd.args(["run", "--no-project", "--quiet", "--script"]).arg(worker("brain.py")?).arg(std::path::absolute(data)?);
        Self::start_with(cmd, log)
    }

    pub fn start_with(mut cmd: Command, log: PathBuf) -> Result<Self> {
        hide_console(&mut cmd);
        let mut child = cmd
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(std::fs::File::create(&log)?)
            .spawn()
            .context("Could not start Luro. It needs uv")?;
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

    /// Asks for a reaction. The answer comes from `poll`.
    pub fn react(&mut self, id: u64, event: &ChatEvent) -> Result<()> {
        let kind = match event.reaction {
            Reaction::Gift => "gift",
            Reaction::GameBad => "bad moment",
            Reaction::GameGood => "good moment",
            Reaction::Tease => "quiet",
            _ => "chat",
        };
        let request = serde_json::json!({ "id": id, "kind": kind, "user": event.user, "message": event.text });
        writeln!(self.stdin, "{request}").and_then(|_| self.stdin.flush()).context("Luro has stopped")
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

impl Drop for Brain {
    fn drop(&mut self) {
        kill_tree(&mut self.child);
    }
}

fn read(line: &str) -> Option<Event> {
    let v: serde_json::Value = serde_json::from_str(line).ok()?;
    Some(if v.get("ready").is_some() {
        Event::Ready
    } else if let Some(why) = v.get("error") {
        Event::Failed { id: v.get("id")?.as_u64()?, why: why.as_str().unwrap_or_default().to_owned() }
    } else {
        Event::Reply(serde_json::from_value(v).ok()?)
    })
}
