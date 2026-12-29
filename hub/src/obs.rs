//! OBS as the camera for TikTok LIVE Studio. Opened as a link there, the picture stutters. As OBS's camera it is smooth, and the sound goes through the cable.
use crate::thumbs::hide_console;
use anyhow::{Context, Result};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

/// The profile and the scenes in OBS that belong to this stream.
const NAME: &str = "lurostream";

fn program() -> Option<PathBuf> {
    let file = PathBuf::from(std::env::var_os("ProgramFiles")?).join("obs-studio/bin/64bit/obs64.exe");
    file.exists().then_some(file)
}

/// OBS is installed and set up for the stream of this data folder.
pub fn ready(data: &Path) -> bool {
    let Some(home) = std::env::var_os("APPDATA").map(|a| PathBuf::from(a).join("obs-studio/basic")) else { return false };
    program().is_some() && set_up(&home, data)
}

fn set_up(home: &Path, data: &Path) -> bool {
    let plain = |s: &str| s.replace('\\', "/").trim_start_matches("//?/").to_lowercase();
    let Ok(data) = std::path::absolute(data) else { return false };
    let profile = std::fs::read_to_string(home.join("profiles").join(NAME).join("basic.ini")).unwrap_or_default();
    home.join("scenes").join(format!("{NAME}.json")).exists() && plain(&profile).contains(&format!("filepath={}/", plain(&data.to_string_lossy())))
}

pub fn running() -> bool {
    let mut list = Command::new("tasklist");
    list.args(["/FI", "IMAGENAME eq obs64.exe", "/NH"]).stdin(Stdio::null()).stderr(Stdio::null());
    hide_console(&mut list);
    list.output().is_ok_and(|o| String::from_utf8_lossy(&o.stdout).contains("obs64.exe"))
}

/// Opens OBS in the background with its camera on. One that is open already is left alone. Returns whether it was opened.
pub fn open() -> Result<bool> {
    if running() {
        return Ok(false);
    }
    let file = program().context("OBS was not found.")?;
    Command::new(&file).current_dir(file.parent().context("OBS has no folder.")?)
        .args(["--profile", NAME, "--collection", NAME, "--startvirtualcam", "--minimize-to-tray", "--disable-shutdown-check"])
        .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null())
        .spawn().context("OBS could not be opened.")?;
    Ok(true)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_the_setup_for_this_data_folder_counts() {
        let dir = tempfile::tempdir().unwrap();
        let (home, data) = (dir.path().join("obs"), dir.path().join("data"));
        std::fs::create_dir_all(home.join("profiles").join(NAME)).unwrap();
        std::fs::create_dir_all(home.join("scenes")).unwrap();
        assert!(!set_up(&home, &data));
        std::fs::write(home.join("scenes/lurostream.json"), "{}").unwrap();
        std::fs::write(home.join("profiles/lurostream/basic.ini"), format!("[SimpleOutput]\nFilePath={}/stream\n", data.display().to_string().replace('\\', "/"))).unwrap();
        assert!(set_up(&home, &data) && !set_up(&home, &dir.path().join("other")));
    }
}
