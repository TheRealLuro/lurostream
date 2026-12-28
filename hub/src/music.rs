//! Music for the stream: listens to one program only, like Spotify, and plays it into VB-CABLE with its own volume. The owner still hears it as usual.
use crate::audio::Speaker;
use anyhow::{Context, Result, anyhow};
use std::collections::VecDeque;
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::{Arc, Mutex};
use std::thread::JoinHandle;
use std::time::{Duration, Instant};
use wasapi::{AudioClient, DeviceEnumerator, Direction, SampleType, SessionState, StreamMode, WaveFormat};

const RATE: usize = 48_000;
/// Bytes of one moment: two channels of 32-bit sound.
const FRAME: usize = 8;
/// Sound that waits before it is played, so that a small hiccup is not heard.
const AHEAD: usize = RATE * FRAME * 60 / 1000;
/// With more than this waiting, the music has fallen behind and skips ahead.
const MOST: usize = RATE * FRAME * 300 / 1000;

/// A program that can play sound right now.
#[derive(Clone, Debug, PartialEq)]
pub struct App {
    pub name: String,
    pub playing: bool,
    pid: u32,
}

/// Every program that Windows knows as playing sound, the ones that play right now first.
pub fn apps() -> Result<Vec<App>> {
    // Windows wants a thread of its own for this, because the window has set up its thread in another way.
    std::thread::spawn(find_apps).join().map_err(|_| anyhow!("The list of programs could not be read"))?
}

fn find_apps() -> Result<Vec<App>> {
    windows_core::init_mta().context("Windows sound did not start")?;
    let devices = DeviceEnumerator::new()?.get_device_collection(Direction::Render)?;
    let mut out: Vec<App> = Vec::new();
    for i in 0..devices.get_nbr_devices()? {
        // One device that does not answer must not hide the others.
        let Ok(sessions) = devices.get_device_at_index(i).and_then(|d| d.get_iaudiosessionmanager()).and_then(|m| m.get_audiosessionenumerator()) else { continue };
        for k in 0..sessions.get_count().unwrap_or(0) {
            let Ok(session) = sessions.get_session(k) else { continue };
            let (Ok(pid), Ok(state)) = (session.get_process_id(), session.get_state()) else { continue };
            if pid == 0 || pid == std::process::id() || state == SessionState::Expired {
                continue;
            }
            let Some(name) = program(pid) else { continue };
            let app = App { name, playing: state == SessionState::Active, pid };
            match out.iter_mut().find(|a| a.name == app.name) {
                Some(known) if app.playing && !known.playing => *known = app,
                Some(_) => {}
                None => out.push(app),
            }
        }
    }
    out.sort_by_key(|a| (!a.playing, a.name.to_lowercase()));
    Ok(out)
}

/// The name of a running program without its folder and ".exe".
fn program(pid: u32) -> Option<String> {
    use windows_sys::Win32::Foundation::CloseHandle;
    use windows_sys::Win32::System::Threading::{OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION, QueryFullProcessImageNameW};
    let (mut text, mut len) = ([0u16; 1024], 1024u32);
    // SAFETY: the handle is closed again, and Windows gets the real size of the buffer.
    let ok = unsafe {
        let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
        if process.is_null() {
            return None;
        }
        let ok = QueryFullProcessImageNameW(process, 0, text.as_mut_ptr(), &mut len);
        CloseHandle(process);
        ok
    };
    (ok != 0).then(|| title(&String::from_utf16_lossy(&text[..len as usize]))).filter(|n| !n.is_empty())
}

fn title(path: &str) -> String {
    let file = path.rsplit(['\\', '/']).next().unwrap_or_default();
    let name = file.strip_suffix(".exe").or_else(|| file.strip_suffix(".EXE")).unwrap_or(file);
    let mut letters = name.chars();
    letters.next().map(|c| c.to_uppercase().chain(letters).collect()).unwrap_or_default()
}

/// What the running music shares with the window.
#[derive(Default)]
struct Shared {
    stop: AtomicBool,
    volume: AtomicU32,
    level: AtomicU32,
    /// Why nothing is heard at the moment, or empty.
    why: Mutex<String>,
}

pub struct Music {
    shared: Arc<Shared>,
    thread: Option<JoinHandle<()>>,
}

impl Music {
    /// Sends the sound of the program with this name to a speaker, until this is dropped. It waits for the program if that is not open yet.
    pub fn start(app: &str, to: &Speaker, volume: f32) -> Self {
        let shared = Arc::new(Shared::default());
        shared.volume.store(volume.to_bits(), Ordering::Relaxed);
        let (inner, app, to) = (shared.clone(), app.to_owned(), to.name.clone());
        let thread = std::thread::spawn(move || {
            if let Err(e) = windows_core::init_mta() {
                return inner.say(format!("Windows sound did not start: {e}"));
            }
            while !inner.stop.load(Ordering::Relaxed) {
                let done = match find_apps().map(|all| all.into_iter().find(|a| a.name == app)) {
                    Ok(Some(found)) => pass_on(found.pid, &app, &to, &inner),
                    Ok(None) => Err(anyhow!("Waiting for {app}. Open it and press play")),
                    Err(e) => Err(e),
                };
                inner.level.store(0, Ordering::Relaxed);
                if let Err(e) = done {
                    inner.say(e.to_string());
                    for _ in 0..10 {
                        if !inner.stop.load(Ordering::Relaxed) {
                            std::thread::sleep(Duration::from_millis(100));
                        }
                    }
                }
            }
        });
        Self { shared, thread: Some(thread) }
    }

    pub fn set_volume(&self, volume: f32) {
        self.shared.volume.store(volume.to_bits(), Ordering::Relaxed);
    }

    /// How loud it is right now, 0 to 1.
    pub fn level(&self) -> f32 {
        f32::from_bits(self.shared.level.load(Ordering::Relaxed))
    }

    /// Why nothing is heard, or empty while all is well.
    pub fn why(&self) -> String {
        self.shared.why.lock().map(|w| w.clone()).unwrap_or_default()
    }
}

impl Drop for Music {
    fn drop(&mut self) {
        self.shared.stop.store(true, Ordering::Relaxed);
        if let Some(t) = self.thread.take() {
            let _ = t.join();
        }
    }
}

impl Shared {
    fn say(&self, why: impl Into<String>) {
        if let Ok(mut w) = self.why.lock() {
            *w = why.into();
        }
    }
}

/// Moves sound from the program to the speaker until it is told to stop, or the program is closed.
fn pass_on(pid: u32, app: &str, to: &str, shared: &Shared) -> Result<()> {
    let format = WaveFormat::new(32, 32, SampleType::Float, RATE, 2, None);
    let mode = || StreamMode::EventsShared { autoconvert: true, buffer_duration_hns: 0 };
    let mut from = AudioClient::new_application_loopback_client(pid, true).join().with_context(|| format!("Windows would not let me listen to {app}"))?;
    from.initialize_client(&format, Direction::Capture, mode(), None).with_context(|| format!("Windows would not let me listen to {app}"))?;
    let (heard, ears) = (from.set_get_eventhandle()?, from.get_audiocaptureclient()?);

    let devices = DeviceEnumerator::new()?.get_device_collection(Direction::Render)?;
    // Elsewhere in the hub the name can come without the part in brackets.
    let device = (0..devices.get_nbr_devices()?)
        .filter_map(|i| devices.get_device_at_index(i).ok())
        .find(|d| d.get_friendlyname().is_ok_and(|n| n.to_lowercase().starts_with(&to.to_lowercase())))
        .with_context(|| format!("{to} is not connected"))?;
    let mut out = device.get_iaudioclient()?;
    out.initialize_client(&format, Direction::Render, mode(), None).with_context(|| format!("Windows would not open {to}"))?;
    let (_free, mouth) = (out.set_get_eventhandle()?, out.get_audiorenderclient()?);

    let (mut new, mut waiting) = (VecDeque::<u8>::new(), VecDeque::<u8>::new());
    let (mut volume, mut flowing, mut looked) = (0.0, false, Instant::now());
    from.start_stream()?;
    out.start_stream()?;
    shared.say("");
    while !shared.stop.load(Ordering::Relaxed) {
        let _ = heard.wait_for_event(20);
        while ears.get_next_packet_size()?.unwrap_or(0) > 0 {
            ears.read_from_device_to_deque(&mut new)?;
        }
        let wanted = f32::from_bits(shared.volume.load(Ordering::Relaxed)).clamp(0.0, 1.0);
        let loudest = mix(&mut new, &mut waiting, &mut volume, wanted);
        let before = f32::from_bits(shared.level.load(Ordering::Relaxed));
        shared.level.store(loudest.max(before * 0.92).to_bits(), Ordering::Relaxed);
        if waiting.len() > MOST {
            waiting.drain(..waiting.len() - AHEAD);
        }
        flowing = if flowing { !waiting.is_empty() } else { waiting.len() >= AHEAD };
        let room = out.get_available_space_in_frames()? as usize * FRAME;
        let real = if flowing { room.min(waiting.len()) } else { 0 };
        let mut piece: Vec<u8> = waiting.drain(..real).collect();
        piece.resize(room, 0); // silence where there is no music
        if room > 0 {
            mouth.write_to_device(&piece, None)?;
        }
        if looked.elapsed() > Duration::from_secs(2) {
            looked = Instant::now();
            if program(pid).as_deref() != Some(app) {
                return Err(anyhow!("Waiting for {app}. Open it and press play"));
            }
        }
    }
    let _ = (from.stop_stream(), out.stop_stream());
    Ok(())
}

/// Takes the new sound at its volume into the line that waits. The volume glides, because a jump would click. Gives the loudest point.
fn mix(new: &mut VecDeque<u8>, waiting: &mut VecDeque<u8>, volume: &mut f32, wanted: f32) -> f32 {
    let (mut loudest, whole) = (0.0f32, new.len() / FRAME);
    let bytes: Vec<u8> = new.drain(..whole * FRAME).collect();
    for frame in bytes.chunks_exact(FRAME) {
        *volume += (wanted - *volume) * 0.001;
        for s in frame.chunks_exact(4) {
            let v = f32::from_le_bytes([s[0], s[1], s[2], s[3]]) * *volume;
            loudest = loudest.max(v.abs());
            waiting.extend(v.to_le_bytes());
        }
    }
    loudest
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_program_is_named_without_its_folder() {
        assert_eq!(title(r"C:\Program Files\WindowsApps\Spotify\Spotify.exe"), "Spotify");
        assert_eq!(title(r"C:\x\chrome.exe"), "Chrome");
        assert_eq!(title(""), "");
    }

    #[test]
    fn the_volume_glides_and_no_sound_is_lost() {
        let mut new: VecDeque<u8> = std::iter::repeat_n(0.5f32.to_le_bytes(), 2 * 9600).flatten().collect();
        new.extend([1, 2, 3]); // the start of the next moment has to wait
        let (mut waiting, mut volume) = (VecDeque::new(), 0.0);
        let loudest = mix(&mut new, &mut waiting, &mut volume, 0.4);
        let all: Vec<f32> = waiting.make_contiguous().chunks_exact(4).map(|s| f32::from_le_bytes([s[0], s[1], s[2], s[3]])).collect();
        assert_eq!((all.len(), new.len()), (2 * 9600, 3));
        assert!(all[0] < 0.001 && (all[all.len() - 1] - 0.2).abs() < 0.001 && (loudest - 0.2).abs() < 0.001);
        assert!(all.windows(2).all(|w| (w[1] - w[0]).abs() < 0.001));
    }
}
