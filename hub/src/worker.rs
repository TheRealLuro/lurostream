//! What all Python workers share: where they are, why they stopped and how to stop them.
use anyhow::{Context, Result};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};

/// A worker script.
pub fn worker(name: &str) -> Result<PathBuf> {
    script("workers", name)
}

/// A script in one of the project's folders: beside the exe when installed, in the repo during development.
pub fn script(folder: &str, name: &str) -> Result<PathBuf> {
    let beside = std::env::current_exe().ok().and_then(|e| Some(e.parent()?.join(folder).join(name)));
    let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("..").join(folder).join(name);
    beside.into_iter().chain([repo]).find(|p| p.exists()).with_context(|| format!("{folder}/{name} is missing"))
}

/// The last thing a worker wrote before it stopped.
pub fn last_words(log: &Path) -> String {
    let log = std::fs::read(log).unwrap_or_default();
    let log = String::from_utf8_lossy(&log);
    log.lines().rev().map(str::trim).find(|l| !l.is_empty()).unwrap_or("no reason given").to_owned()
}

/// uv starts Python as a child of its own, so stopping uv alone would leave the work running on the graphics card.
pub fn kill_tree(child: &mut Child) {
    if !matches!(child.try_wait(), Ok(Some(_))) {
        let mut kill = Command::new("taskkill");
        kill.args(["/T", "/F", "/PID", &child.id().to_string()]).stdout(Stdio::null()).stderr(Stdio::null());
        crate::thumbs::hide_console(&mut kill);
        let _ = kill.status();
        let _ = child.kill();
    }
    let _ = child.wait();
}
