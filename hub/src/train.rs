//! Makes new versions of the owner's voice, and reads the comparison each one leaves behind.
use crate::thumbs::hide_console;
use crate::voice::trained;
use crate::worker::{kill_tree, last_words, worker};
use anyhow::{Context, Result};
use serde::Deserialize;
use std::collections::BTreeMap;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{Receiver, TryRecvError, channel};

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Progress {
    /// From 0 to 1.
    pub share: f32,
    pub doing: String,
    /// Seconds.
    pub left: Option<f32>,
    pub done: bool,
}

#[derive(Debug, PartialEq)]
pub enum End {
    Done,
    Failed(String),
}

pub struct Training {
    child: Child,
    news: Receiver<Progress>,
    log: PathBuf,
    pub name: String,
    pub now: Progress,
}

impl Training {
    /// Compares the new voice with `older`, if there is one.
    pub fn start(data: &Path, name: &str, older: Option<&Path>) -> Result<Self> {
        let mut cmd = Command::new("uv");
        cmd.args(["run", "--no-project", "--quiet", "--script"]).arg(worker("voice_make.py")?)
            .arg(std::path::absolute(data)?).arg(name);
        if let Some(v) = older {
            cmd.arg(std::path::absolute(v)?);
        }
        Self::start_with(cmd, name, data.join("training.log"))
    }

    pub fn start_with(mut cmd: Command, name: &str, log: PathBuf) -> Result<Self> {
        hide_console(&mut cmd);
        let mut child = cmd.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(std::fs::File::create(&log)?).spawn()
            .context("Could not start the training. It needs uv")?;
        let stdout = child.stdout.take().context("no output")?;
        let (tx, news) = channel();
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if let Ok(p) = serde_json::from_str(&line)
                    && tx.send(p).is_err()
                {
                    return;
                }
            }
        });
        Ok(Self { child, news, log, name: name.to_owned(), now: Progress { doing: "Starting".into(), ..Default::default() } })
    }

    /// Call often. Says how it ended, once it has.
    pub fn poll(&mut self) -> Option<End> {
        loop {
            match self.news.try_recv() {
                Ok(p) if p.done => return Some(End::Done),
                Ok(p) => self.now = p,
                Err(TryRecvError::Empty) => return None,
                Err(TryRecvError::Disconnected) => return Some(End::Failed(last_words(&self.log))),
            }
        }
    }
}

impl Drop for Training {
    fn drop(&mut self) {
        kill_tree(&mut self.child);
    }
}

/// "My voice 3" when the highest number so far is 2.
pub fn next_name(data: &Path) -> String {
    let number = |p: &PathBuf| {
        let name = p.file_stem()?.to_string_lossy().into_owned();
        let digits: String = name.strip_prefix("My voice ")?.chars().take_while(char::is_ascii_digit).collect();
        digits.parse::<u32>().ok()
    };
    format!("My voice {}", trained(data).iter().filter_map(number).max().unwrap_or(0) + 1)
}

/// The same lines spoken by several voices.
#[derive(Clone, Debug, Default, Deserialize)]
pub struct Comparison {
    /// The folder the sound files are in.
    #[serde(skip)]
    pub dir: PathBuf,
    pub voices: BTreeMap<String, Score>,
    pub lines: Vec<Line>,
}

#[derive(Clone, Debug, Default, Deserialize)]
#[serde(default)]
pub struct Score {
    pub like: f32,
    pub wrong_words: f32,
    /// Syllables a second on the owner's own answers, and what the owner does.
    pub pace: f32,
    pub own_pace: f32,
}

#[derive(Clone, Debug, Default, Deserialize)]
pub struct Line {
    pub mood: String,
    pub text: String,
    /// The owner saying it, when this is one of their own answers.
    pub real: Option<String>,
    pub takes: BTreeMap<String, String>,
}

impl Comparison {
    /// The one made last.
    pub fn latest(data: &Path) -> Option<Self> {
        let files = std::fs::read_dir(data.join("voices/made")).ok()?.flatten().map(|d| d.path().join("compare.json"));
        let newest = files.filter_map(|f| Some((f.metadata().ok()?.modified().ok()?, f))).max()?.1;
        let found: Self = serde_json::from_slice(&std::fs::read(&newest).ok()?).ok()?;
        Some(Self { dir: newest.parent()?.to_owned(), ..found })
    }

    /// Two voices for one line, in an order that gives nothing away but stays the same.
    pub fn pair(&self, line: usize) -> Option<[&str; 2]> {
        let mut names = self.voices.keys();
        let (a, b) = (names.next()?.as_str(), names.next()?.as_str());
        let mixed = self.lines.get(line)?.text.bytes().fold(line as u32 + 7, |h, c| h.wrapping_mul(31).wrapping_add(c.into()));
        Some(if (mixed >> 5) & 1 == 0 { [a, b] } else { [b, a] })
    }
}
