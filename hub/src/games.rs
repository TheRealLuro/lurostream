//! The game players: what the nonstop training is doing, turning it on and off, and watching one play.
use crate::thumbs::hide_console;
use crate::worker::{kill_tree, script};
use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::net::UdpSocket;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

pub const GAMES: [(&str, &str); 3] = [("dropper", "Dropper"), ("strimmer", "Strimmer"), ("leaf-blower", "Leaf Blower")];
/// What `games/nonstop.py` writes down.
#[derive(Clone, Debug, Default, Deserialize)]
#[serde(default)]
pub struct Training {
    running: bool,
    pid: u32,
    /// How many steps the viewers' events build up in.
    pub steps: u32,
    pub games: BTreeMap<String, Lane>,
}

#[derive(Clone, Debug, Default, Deserialize)]
#[serde(default)]
pub struct Lane {
    pub step: u32,
    /// How many copies of the game it practises in at once.
    pub sessions: u32,
    pub doing: String,
    /// When this practice ends, in seconds since 1970.
    pub until: Option<f64>,
    pub problem: String,
    pub minutes: f32,
    /// How often a better player took over.
    pub better: u32,
    /// How many minutes of the owner's own play it has copied.
    pub learned: f32,
    /// For each step, how much of its play with no viewers is left. 1 is all of it.
    pub kept: BTreeMap<String, f32>,
    /// For each crowd, the scores of the player from the first day and of the best one now, on the same tries.
    pub since_start: BTreeMap<String, [f32; 2]>,
    pub streak: BTreeMap<String, Streak>,
    /// The busiest step it trains for.
    pub goal: u32,
    /// Every round so far with the events as they are set now.
    pub history: Vec<Round>,
}

/// One round of practice, and how the player that came out on top did in each chat.
#[derive(Clone, Debug, Default, Deserialize)]
#[serde(default)]
pub struct Round {
    /// The new player beat the old one.
    pub won: bool,
    pub scores: BTreeMap<String, f32>,
}

/// Dropper's endless levels: how many in a row it finishes before a crash.
#[derive(Clone, Debug, Default, Deserialize)]
#[serde(default)]
pub struct Streak {
    pub best_streak: u32,
    pub usual_streak: f32,
}

impl Training {
    /// Nothing there yet is the same as never started.
    pub fn read(data: &Path) -> Self {
        std::fs::read(data.join("games/training.json")).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default()
    }

    /// What it says about itself is not enough, because the PC may have been switched off in the middle.
    pub fn is_running(&self) -> bool {
        self.running && alive(self.pid)
    }
}

/// Goes on when the hub is closed.
pub fn start() -> Result<()> {
    let mut cmd = Command::new("pythonw");
    cmd.arg(script("games", "nonstop.py")?).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
    hide_console(&mut cmd);
    cmd.spawn().context("Could not start the training. It needs Python")?;
    Ok(())
}

/// It saves first, which takes a few seconds.
pub fn stop(data: &Path) -> Result<()> {
    std::fs::write(data.join("games/stop"), "").context("Could not stop the training")
}

/// Minutes of new play that make the next round copy the owner. The same as `NEW_PLAY` in games/nonstop.py.
pub const NEW_PLAY: f32 = 3.0;

/// How many minutes the owner has played a game themselves, with everything written down. Ten moments a second.
pub fn played(data: &Path, game: &str) -> f32 {
    #[derive(Deserialize)]
    struct About {
        senses: Vec<String>,
        hands: Vec<String>,
    }
    let moments = |about: PathBuf| -> Option<u64> {
        let name = about.file_stem()?.to_str()?;
        // The date at the end keeps two games apart when one's name starts with the other's.
        let when = name.strip_prefix(game)?.strip_prefix('-')?;
        if about.extension()? != "json" || !when.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
        let a: About = serde_json::from_slice(&std::fs::read(&about).ok()?).ok()?;
        Some(std::fs::metadata(about.with_extension("bin")).ok()?.len() / (4 * (a.senses.len() + a.hands.len()).max(1) as u64))
    };
    let files = std::fs::read_dir(data.join("games/mine")).into_iter().flatten().flatten();
    files.filter_map(|f| moments(f.path())).sum::<u64>() as f32 / 600.0
}

/// How viewers see the game.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Picture {
    pub tall: bool,
    /// Stand-ins for TikTok's own buttons and comments, to see what they cover.
    pub buttons: bool,
    /// No window: OBS or TikTok LIVE Studio opens `STREAM_LINK` itself.
    pub elsewhere: bool,
}

/// Always leads to the stream that is running, with all its sound. See `Door`.
pub const STREAM_LINK: &str = "http://127.0.0.1:7410/stream";
/// The same page for TikTok LIVE Studio, which refuses links with numbers or localhost. This public name leads back to the PC that asks for it.
pub const TIKTOK_LINK: &str = "http://localtest.me:7410/stream";

/// Keeps `STREAM_LINK` open as long as the hub is, whether a game runs or not. A stream program opens its link once, and stays black for good if
/// nothing answers then.
pub struct Door(Child);

impl Door {
    pub fn open() -> Result<Self> {
        let mut cmd = Command::new("node");
        // It ends by itself when the pipe closes, even if the hub crashes.
        cmd.arg(script("games", "door.mjs")?).arg("--with-parent").stdin(Stdio::piped()).stdout(Stdio::null()).stderr(Stdio::null());
        hide_console(&mut cmd);
        Ok(Self(cmd.spawn().context("Could not open the link for stream programs. It needs Node")?))
    }
}

impl Drop for Door {
    fn drop(&mut self) {
        kill_tree(&mut self.0);
    }
}

pub const WATCH_PORT: u16 = 7412;

/// Summary of collected human game data and tabular exports on disk.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct CollectedGameStats {
    pub strimmer_sessions: u32,
    pub strimmer_minutes: f32,
    pub leaf_blower_sessions: u32,
    pub leaf_blower_minutes: f32,
    pub tabular_files: u32,
}

impl CollectedGameStats {
    pub fn read(data: &Path) -> Self {
        let mut out = Self::default();
        let mine = data.join("games/mine");
        if let Ok(entries) = std::fs::read_dir(&mine) {
            for entry in entries.flatten() {
                let name = entry.file_name().to_string_lossy().into_owned();
                if let Some(game) = name.strip_suffix(".json").and_then(|s| {
                    if s.starts_with("strimmer-") {
                        Some("strimmer")
                    } else if s.starts_with("leaf-blower-") {
                        Some("leaf-blower")
                    } else {
                        None
                    }
                }) {
                    let secs = std::fs::metadata(mine.join(format!("{}.bin", name.trim_end_matches(".json"))))
                        .ok()
                        .and_then(|_| {
                            let val: serde_json::Value = serde_json::from_str(&std::fs::read_to_string(entry.path()).ok()?).ok()?;
                            let wide = val.get("senses")?.as_array()?.len() + val.get("hands")?.as_array()?.len();
                            let bytes = std::fs::metadata(mine.join(format!("{}.bin", name.trim_end_matches(".json")))).ok()?.len() as usize;
                            let steps = bytes / (4 * wide.max(1));
                            Some(steps as f32 * 0.1)
                        })
                        .unwrap_or(0.0);
                    if game == "strimmer" {
                        out.strimmer_sessions += 1;
                        out.strimmer_minutes += secs / 60.0;
                    } else {
                        out.leaf_blower_sessions += 1;
                        out.leaf_blower_minutes += secs / 60.0;
                    }
                }
            }
        }
        let tab = data.join("games/tabular");
        if let Ok(dirs) = std::fs::read_dir(&tab) {
            for d in dirs.flatten() {
                if let Ok(files) = std::fs::read_dir(d.path()) {
                    out.tabular_files += files.flatten().filter(|f| f.path().extension().is_some_and(|e| e == "parquet")).count() as u32;
                }
            }
        }
        out
    }
}

/// Runs `workers/train_all_games.py` in the background so one click trains bots using all collected human + tabular data.
pub struct GameTrainJob {
    child: Child,
    pub log_path: PathBuf,
    pub status_path: PathBuf,
}

#[derive(Clone, Debug, Default, Deserialize)]
#[serde(default)]
pub struct GameTrainStatus {
    pub state: String,
    pub game: String,
    pub message: String,
    pub percent: f32,
}

impl GameTrainJob {
    pub fn start(data: &Path, target: &str, seconds: u32) -> Result<Self> {
        let log_path = data.join("games/train_all.log");
        let status_path = data.join("games/train_all.status.json");
        std::fs::create_dir_all(data.join("games"))?;
        let log = std::fs::File::create(&log_path)?;
        let err = log.try_clone()?;
        let mut cmd = Command::new("uv");
        cmd.args(["run", "--no-project", "--quiet", "--script"])
            .arg(crate::worker::worker("train_all_games.py")?)
            .arg(std::path::absolute(data)?)
            .args(["--game", target, "--seconds", &seconds.to_string(), "--status"])
            .arg(std::path::absolute(&status_path)?)
            .stdout(Stdio::from(log))
            .stderr(Stdio::from(err));
        hide_console(&mut cmd);
        let child = cmd.spawn().context("Could not start game training from collected data")?;
        Ok(Self { child, log_path, status_path })
    }

    pub fn try_wait(&mut self) -> Option<bool> {
        match self.child.try_wait() {
            Ok(Some(s)) => Some(s.success()),
            _ => None,
        }
    }

    pub fn status(&self) -> GameTrainStatus {
        std::fs::read_to_string(&self.status_path)
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_default()
    }
}

impl Drop for GameTrainJob {
    fn drop(&mut self) {
        kill_tree(&mut self.child);
    }
}

/// The real game in a window of its own, with the best player so far or with the owner playing. The window closes when this is dropped.
pub struct Watching(Child);

impl Watching {
    /// With `folder` the owner plays, and what they do is written down there.
    /// With `stream` the picture is made for viewers.
    /// With `tiktok` the gifts and comments of that LIVE come in.
    pub fn start(game: &str, crowd: &str, folder: Option<&Path>, stream: Option<Picture>, tiktok: Option<&str>) -> Result<Self> {
        Self::start_with_session(game, crowd, folder, stream, tiktok, None)
    }

    /// Launches the game configured for live human stream collection with synced session metadata.
    pub fn start_with_session(game: &str, crowd: &str, folder: Option<&Path>, stream: Option<Picture>, tiktok: Option<&str>, session_id: Option<&str>) -> Result<Self> {
        let mut cmd = Command::new("node");
        cmd.arg(script("games", "watch.mjs")?).args([game, "--crowd", crowd]);
        if let Some(folder) = folder {
            cmd.arg("--mine").arg(folder);
        }
        if let Some(sid) = session_id {
            cmd.args(["--live", "1", "--session", sid]);
        }
        if let Some(p) = stream {
            cmd.args(["--stream", if p.tall { "tall" } else { "wide" }]);
            if p.elsewhere {
                cmd.args(["--noopen", "1"]);
            } else if p.tall && p.buttons {
                cmd.args(["--phone", "1"]);
            }
        }
        if let Some(name) = tiktok {
            cmd.args(["--tiktok", name]);
        }
        cmd.stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
        hide_console(&mut cmd);
        Ok(Self(cmd.spawn().context("Could not open the game. It needs Node")?))
    }
}

impl Drop for Watching {
    fn drop(&mut self) {
        kill_tree(&mut self.0);
    }
}

/// How the connection to the owner's real LIVE is doing. games/tiktok.mjs writes it down.
#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct TikTok {
    /// "connecting", "waiting", "live" or "trouble".
    pub state: String,
    pub why: String,
    pub gifts: u32,
    pub comments: u32,
}

impl TikTok {
    pub fn file(data: &Path) -> std::path::PathBuf {
        data.join("games/tiktok.json")
    }

    pub fn read(data: &Path) -> Option<Self> {
        serde_json::from_slice(&std::fs::read(Self::file(data)).ok()?).ok()
    }

    pub fn told(&self) -> String {
        match self.state.as_str() {
            "live" => format!("Connected to your LIVE: {} gifts, {} comments", self.gifts, self.comments),
            "connecting" => "Connecting to TikTok".into(),
            _ => self.why.clone(),
        }
    }
}

/// How often gifts come at a step, in seconds. The same sum as `gapAt` in games/play/viewers.mjs.
pub fn seconds_between(step: u32) -> f32 {
    40.0 * (3.0f32 / 40.0).powf((step.max(1) - 1) as f32 / 9.0)
}

/// Out of 100 viewers' gifts at a step, how many are sent by someone who wants the player to lose. The same as `trollsAt` there.
pub fn trolls(step: u32) -> f32 {
    100.0 * (0.1 + 0.5 * (step.max(1) - 1) as f32 / 9.0)
}

/// What the owner decides about viewers' events. The training and the games on screen read the same file.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Chat {
    /// The busiest step to train for.
    pub goal: u32,
    /// How many events may run at once.
    pub most: u32,
    /// Per game, the events whose price in coins was changed. 0 is off.
    pub coins: BTreeMap<String, BTreeMap<String, u32>>,
}

impl Default for Chat {
    fn default() -> Self {
        Self { goal: 8, most: 10, coins: BTreeMap::new() }
    }
}

impl Chat {
    fn file(data: &Path) -> PathBuf {
        data.join("games/events.json")
    }

    pub fn read(data: &Path) -> Self {
        std::fs::read(Self::file(data)).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default()
    }

    pub fn save(&self, data: &Path) -> Result<()> {
        let file = Self::file(data);
        let part = file.with_extension("part");
        std::fs::create_dir_all(file.parent().context("no folder")?)?;
        std::fs::write(&part, serde_json::to_vec_pretty(self)?)?;
        std::fs::rename(part, file).context("Could not save the events")
    }

    /// A crowd as games/play/viewers.mjs wants it, such as "7:4:Push=0,Blur=99".
    pub fn crowd(&self, name: &str, game: &str) -> String {
        let changes: Vec<_> = self.coins.get(game).into_iter().flatten().map(|(event, coins)| format!("{event}={coins}")).collect();
        format!("{name}:{}:{}", self.most, changes.join(","))
    }
}

/// games/play/prices.mjs: which gifts there are, and what every event costs unless the owner changed it.
#[derive(Clone, Debug, Default, Deserialize)]
pub struct Prices {
    /// Out of 100 gifts, how many cost this much.
    pub share: BTreeMap<u32, f32>,
    /// Well-known gifts at each price.
    pub gifts: BTreeMap<u32, Vec<String>>,
    pub events: BTreeMap<String, BTreeMap<String, Price>>,
}

#[derive(Clone, Debug, Default, Deserialize)]
pub struct Price {
    pub coins: u32,
    /// "help" or "hinder".
    pub kind: String,
}

impl Prices {
    pub fn read() -> Result<Self> {
        let text = std::fs::read_to_string(script("games/play", "prices.mjs")?)?;
        let (_, rest) = text.split_once("/*json*/").context("prices.mjs has no list")?;
        let (list, _) = rest.split_once("/*end*/").context("prices.mjs has no end")?;
        serde_json::from_str(list).context("prices.mjs could not be read")
    }
}

/// What one practice game looks like right now, from above.
#[derive(Clone, Debug, Default, Deserialize)]
#[serde(default)]
pub struct View {
    pub side: usize,
    #[serde(deserialize_with = "unpack")]
    pub cells: Vec<u8>,
    /// Where the player is, from 0 to 1.
    pub x: f32,
    pub z: f32,
    pub way: [f32; 2],
    pub dots: Vec<[f32; 2]>,
    pub title: String,
    pub note: String,
    /// The events that are on.
    pub on: Vec<String>,
    /// "won", "crashed" or "missed" for a moment after a try ended.
    pub just: String,
    /// Gifts that came in since the last picture.
    pub said: Vec<Said>,
}

/// A viewer's gift: its number, who sent it, the TikTok gift, its coins, the event, and 1 if that does harm.
#[derive(Clone, Debug, Default, Deserialize)]
pub struct Said(pub u64, pub String, pub String, pub u32, pub String, pub u8);

fn unpack<'de, D: serde::Deserializer<'de>>(d: D) -> std::result::Result<Vec<u8>, D::Error> {
    use base64::Engine;
    let text = String::deserialize(d)?;
    base64::engine::general_purpose::STANDARD.decode(text).map_err(serde::de::Error::custom)
}

/// The games of one practice program.
#[derive(Clone, Debug, Deserialize)]
pub struct Batch {
    game: String,
    seed: u32,
    /// The pictures come in parts: this one starts at game `from`, out of `of`.
    #[serde(default)]
    from: usize,
    #[serde(default)]
    of: usize,
    pub views: Vec<View>,
    #[serde(skip)]
    came: Option<Instant>,
    /// Goes up with every new picture.
    #[serde(skip)]
    pub number: u64,
}

impl Batch {
    fn sound(&self) -> bool {
        let side = self.views.first().map_or(0, |v| v.side);
        (1..=64).contains(&side) && self.of <= 1024 && self.from + self.views.len() <= self.of && self.views.iter().all(|v| v.side == side && v.cells.len() == side * side)
    }
}

type Batches = Arc<Mutex<BTreeMap<(String, u32), Batch>>>;

/// Pictures of all the practice games. They are only made while this exists and `look` is called.
pub struct Feed {
    batches: Batches,
    port: u16,
    asked: Option<Instant>,
}

impl Feed {
    pub fn open(ctx: egui::Context) -> Result<Self> {
        let door = UdpSocket::bind("127.0.0.1:0").context("Could not open the live view")?;
        door.set_read_timeout(Some(Duration::from_millis(500)))?;
        let port = door.local_addr()?.port();
        let batches = Batches::default();
        let shared = Arc::downgrade(&batches);
        std::thread::spawn(move || {
            let (mut buffer, mut number) = (vec![0; 65536], 0);
            // Ends by itself once the feed is dropped.
            while let Some(batches) = shared.upgrade() {
                let Ok((n, _)) = door.recv_from(&mut buffer) else { continue };
                let Ok(part) = serde_json::from_slice::<Batch>(&buffer[..n]) else { continue };
                if !part.sound() {
                    continue;
                }
                number += 1;
                let mut batches = batches.lock().unwrap();
                let whole = batches.entry((part.game.clone(), part.seed)).or_insert_with(|| Batch { views: Vec::new(), ..part.clone() });
                if whole.views.len() != part.of || whole.views[0].side != part.views[0].side {
                    let blank = View { side: part.views[0].side, cells: vec![0; part.views[0].side.pow(2)], ..View::default() };
                    whole.views = vec![blank; part.of];
                }
                for (old, mut new) in whole.views[part.from..].iter_mut().zip(part.views) {
                    // Gifts nobody has read yet are kept.
                    let mut said = std::mem::take(&mut old.said);
                    said.append(&mut new.said);
                    said.drain(..said.len().saturating_sub(3));
                    *old = View { said, ..new };
                }
                (whole.came, whole.number) = (Some(Instant::now()), number);
                drop(batches);
                ctx.request_repaint();
            }
        });
        Ok(Self { batches, port, asked: None })
    }

    /// Keeps the pictures coming, and gives the newest of each program, in a steady order.
    pub fn look(&mut self, data: &Path) -> Vec<(String, Batch)> {
        if self.asked.is_none_or(|t| t.elapsed() > Duration::from_secs(1)) {
            self.asked = Some(Instant::now());
            let _ = std::fs::write(data.join("games/live.port"), self.port.to_string());
        }
        let mut batches = self.batches.lock().unwrap();
        batches.retain(|_, b| b.came.is_some_and(|t| t.elapsed() < Duration::from_secs(3)));
        let newest = batches.iter().map(|((game, _), b)| (game.clone(), b.clone())).collect();
        batches.values_mut().flat_map(|b| &mut b.views).for_each(|v| v.said.clear());
        newest
    }
}

fn alive(pid: u32) -> bool {
    use windows_sys::Win32::Foundation::{CloseHandle, STILL_ACTIVE};
    use windows_sys::Win32::System::Threading::{GetExitCodeProcess, OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION};
    // SAFETY: the handle is checked before use and closed once.
    unsafe {
        let handle = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
        if handle.is_null() {
            return false;
        }
        let mut code = 0;
        let known = GetExitCodeProcess(handle, &mut code);
        CloseHandle(handle);
        known != 0 && code == STILL_ACTIVE as u32
    }
}
