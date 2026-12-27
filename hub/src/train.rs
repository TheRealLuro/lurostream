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
#[serde(default)]
pub struct Comparison {
    /// The folder the sound files are in.
    #[serde(skip)]
    pub dir: PathBuf,
    /// The scores of each voice from 0 (somebody else) to 1 (the owner), by the names in `PARTS`.
    pub voices: BTreeMap<String, BTreeMap<String, f32>>,
    /// Plain cosine similarity to the owner, also for "you" and "somebody else".
    pub cosine: BTreeMap<String, f32>,
    /// How much a score varies by chance.
    pub give: BTreeMap<String, f32>,
    pub lines: Vec<Line>,
}

/// What `voice_score.py` scores, and what each means.
pub const PARTS: [(&str, &str, &str); 8] = [
    ("all", "Overall", "The average of the scores to the right."),
    ("voice", "Voice", "Whether it is you who is speaking."),
    ("range", "Range", "How high and low the pitch goes, and how often."),
    ("melody", "Melody", "How the pitch glides up and down from moment to moment."),
    ("energy", "Energy", "How loudness moves, from quiet to loud."),
    ("pace", "Pace", "Your speed on the same lines. 0.90 is 10% off."),
    ("pauses", "Pauses", "Whether it pauses in the same places as you. 1 is all of them and nowhere else."),
    ("words", "Words", "How clearly the words come out, next to your own recordings."),
];

/// One line next to the owner's recording of it. Speed 0.1 is 10% faster, pitch 1 is a semitone higher.
#[derive(Clone, Copy, Debug, Default, Deserialize)]
#[serde(default)]
pub struct Beside {
    pub speed: f32,
    pub pitch: f32,
}

impl Beside {
    pub fn describe(self) -> String {
        let mut found = Vec::new();
        let percent = (self.speed.abs() * 100.0).round();
        if percent >= 5.0 {
            found.push(format!("{percent}% {}", if self.speed > 0.0 { "faster" } else { "slower" }));
        }
        if self.pitch.abs() >= 1.0 {
            found.push(format!("{:.0} semitones {}", self.pitch.abs(), if self.pitch > 0.0 { "higher" } else { "lower" }).replace("1 semitones", "1 semitone"));
        }
        if found.is_empty() { "about the same speed and pitch as you".into() } else { found.join(", ") + " than you" }
    }
}

#[derive(Clone, Debug, Default, Deserialize)]
pub struct Line {
    pub mood: String,
    pub text: String,
    /// The owner saying it, when this is one of their own answers.
    pub real: Option<String>,
    pub takes: BTreeMap<String, String>,
    #[serde(default)]
    pub beside: BTreeMap<String, Beside>,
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
