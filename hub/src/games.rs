//! The game players: what the nonstop training is doing, turning it on and off, and watching one play.
use crate::thumbs::hide_console;
use crate::worker::{kill_tree, script};
use anyhow::{Context, Result};
use serde::Deserialize;
use std::collections::BTreeMap;
use std::path::Path;
use std::process::{Child, Command, Stdio};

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
    /// For each step, how much of its play with no viewers is left. 1 is all of it.
    pub kept: BTreeMap<String, f32>,
    /// For each crowd, the scores of the player from the first day and of the best one now, on the same tries.
    pub since_start: BTreeMap<String, [f32; 2]>,
    pub streak: BTreeMap<String, Streak>,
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

/// The best player so far in the real game, in a window of its own. The window closes when this is dropped.
pub struct Watching(Child);

impl Watching {
    pub fn start(game: &str, crowd: &str) -> Result<Self> {
        let mut cmd = Command::new("node");
        cmd.arg(script("games", "watch.mjs")?).args([game, "--crowd", crowd]).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
        hide_console(&mut cmd);
        Ok(Self(cmd.spawn().context("Could not open the game. It needs Node")?))
    }
}

impl Drop for Watching {
    fn drop(&mut self) {
        kill_tree(&mut self.0);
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
