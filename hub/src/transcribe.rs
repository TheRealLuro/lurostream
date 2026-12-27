//! Runs the transcript worker (Python) and passes clips to it one at a time.
use crate::thumbs::hide_console;
use crate::worker::{kill_tree, last_words, worker};
use anyhow::{Context, Result};
use serde::Deserialize;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{Receiver, Sender, TryRecvError, channel};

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
    /// Open while more clips may come.
    more: Option<Sender<(String, PathBuf)>>,
    answers: Receiver<Answer>,
    log: PathBuf,
    pub total: usize,
    pub done: usize,
    pub ready: bool,
    over: bool,
}

impl Transcriber {
    pub fn start(clips: Vec<(String, PathBuf)>, log: PathBuf) -> Result<Self> {
        let mut cmd = Command::new("uv");
        cmd.args(["run", "--no-project", "--quiet", "--script"]).arg(worker("transcribe.py")?);
        Self::start_with(cmd, clips, log)
    }

    /// Stays awake for clips given later with `add`. Uses a smaller model, because someone is waiting for the answer.
    pub fn listen(log: PathBuf) -> Result<Self> {
        let mut cmd = Command::new("uv");
        cmd.args(["run", "--no-project", "--quiet", "--script"]).arg(worker("transcribe.py")?).arg("small.en");
        Self::listen_with(cmd, log)
    }

    pub fn listen_with(cmd: Command, log: PathBuf) -> Result<Self> {
        let mut me = Self::open(cmd, log)?;
        me.total = usize::MAX;
        Ok(me)
    }

    pub fn add(&mut self, id: String, clip: PathBuf) {
        if let Some(more) = &self.more {
            let _ = more.send((id, clip));
        }
    }

    pub fn start_with(cmd: Command, clips: Vec<(String, PathBuf)>, log: PathBuf) -> Result<Self> {
        let mut me = Self::open(cmd, log)?;
        me.total = clips.len();
        for (id, path) in clips {
            me.add(id, path);
        }
        // Closing the input at the end tells the worker there is nothing more to do.
        me.more = None;
        Ok(me)
    }

    fn open(mut cmd: Command, log: PathBuf) -> Result<Self> {
        hide_console(&mut cmd);
        let mut child = cmd
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(std::fs::File::create(&log)?)
            .spawn()
            .context("Could not start the transcript worker. It needs uv")?;
        let mut stdin = child.stdin.take().context("no input")?;
        let stdout = child.stdout.take().context("no output")?;
        let (more, clips) = channel::<(String, PathBuf)>();
        std::thread::spawn(move || {
            for (id, path) in clips {
                let line = serde_json::json!({ "id": id, "path": path }).to_string();
                if writeln!(stdin, "{line}").and_then(|_| stdin.flush()).is_err() {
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
        Ok(Self { child, more: Some(more), answers, log, total: 0, done: 0, ready: false, over: false })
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
                    events.push(Event::Crashed(last_words(&self.log)));
                }
            }
        }
        events
    }
}

impl Drop for Transcriber {
    fn drop(&mut self) {
        kill_tree(&mut self.child);
    }
}
