//! Films the owner while they answer. ffmpeg runs the webcam: it writes the video, with the sound of the same microphone
//! so lips and voice share one clock, and hands small pictures back for the preview.
use crate::thumbs::hide_console;
use anyhow::{Context, Result, bail};
use std::collections::VecDeque;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// Size of the preview pictures.
pub const PREVIEW: [usize; 2] = [480, 270];
/// The part of the picture the twin is made from: left, top, width, height, as shares. The same as in workers/face/rebuild.sh.
pub const FRAME: [f32; 4] = [448.0 / 3840.0, 240.0 / 2160.0, 3392.0 / 3840.0, 1908.0 / 2160.0];
/// More than the twin needs after cutting, and a size most good webcams send evenly.
const WIDEST: u32 = 2560;
/// A camera that sends nothing for this long is gone.
const SILENCE: Duration = Duration::from_secs(4);
/// The speed is counted over this long.
const COUNTED: Duration = Duration::from_secs(2);
/// Below this many pictures a second the lips are hard to learn from.
pub const SLOW: f32 = 26.0;
/// Opening a webcam takes a moment.
const PATIENCE: Duration = Duration::from_secs(20);

#[derive(Clone, Debug, PartialEq)]
pub struct Webcam {
    pub id: String,
    pub name: String,
}

impl Webcam {
    /// True for software cameras, which change the picture or only pass another camera on.
    pub fn looks_processed(&self) -> bool {
        let name = self.name.to_lowercase();
        ["virtual", "nvidia broadcast", "obs", "snap camera"].iter().any(|w| name.contains(w))
    }
}

/// Real webcams first.
pub fn webcams() -> Result<Vec<Webcam>> {
    let mut found = parse_webcams(&ask(&["-list_devices", "true", "-f", "dshow", "-i", "dummy"])?);
    found.sort_by_key(|c| c.looks_processed());
    Ok(found)
}

pub fn parse_webcams(text: &str) -> Vec<Webcam> {
    let quoted = |l: &str| Some(l.split_once('"')?.1.rsplit_once('"')?.0.to_owned());
    let mut out = Vec::new();
    let mut name = None;
    for line in text.lines() {
        if line.trim_end().ends_with("(video)") {
            name = quoted(line);
        } else if line.contains("Alternative name") {
            if let (Some(name), Some(id)) = (name.take(), quoted(line)) {
                out.push(Webcam { id, name });
            }
        } else {
            name = None;
        }
    }
    out
}

/// The largest wide picture the camera sends 30 times a second, up to WIDEST.
pub fn best_size(options: &str) -> Option<[u32; 2]> {
    options.lines().filter(|l| l.contains("vcodec=mjpeg")).filter_map(|l| {
        let most = l.split_once("max s=")?.1;
        let (size, rest) = most.split_once(' ')?;
        let (w, h) = size.split_once('x')?;
        let rate: f32 = rest.trim().strip_prefix("fps=")?.split(' ').next()?.parse().ok()?;
        let size: [u32; 2] = [w.parse().ok()?, h.parse().ok()?];
        (rate > 29.0 && size[0] <= WIDEST && size[0] * 9 == size[1] * 16).then_some(size)
    }).max()
}

fn ask(args: &[&str]) -> Result<String> {
    let mut cmd = Command::new("ffmpeg");
    cmd.arg("-hide_banner").args(args).stdin(Stdio::null());
    hide_console(&mut cmd);
    let out = cmd.output().context("ffmpeg is needed for the camera and was not found")?;
    Ok(String::from_utf8_lossy(&out.stderr).into_owned())
}

/// What ffmpeg has to open. `mic_id` is the microphone as the Collect tab knows it; without one there is no sound.
pub fn webcam_input(camera_id: &str, mic_id: Option<&str>) -> Result<Vec<String>> {
    let options = ask(&["-f", "dshow", "-list_options", "true", "-i", &format!("video={camera_id}")])?;
    // In a dim room a webcam sends fewer pictures but still stamps them as 30 a second, so the PC's clock is used instead.
    // Otherwise the picture runs too fast and leaves the sound behind.
    let mut args: Vec<String> = ["-f", "dshow", "-rtbufsize", "1024M", "-use_video_device_timestamps", "0"].map(String::from).into();
    if let Some([w, h]) = best_size(&options) {
        args.extend(["-vcodec", "mjpeg", "-framerate", "30", "-video_size"].map(String::from));
        args.push(format!("{w}x{h}"));
    }
    let mut device = format!("video={camera_id}");
    if let Some(mic) = mic_id {
        args.extend(["-audio_buffer_size", "50", "-sample_rate", "48000", "-channels", "1"].map(String::from));
        device += &format!(":audio={}", microphone(mic).context("The camera cannot use that microphone")?);
    }
    args.extend(["-i".into(), device]);
    Ok(args)
}

/// The same microphone under the name ffmpeg uses for it.
pub fn microphone(mic_id: &str) -> Option<String> {
    let guid = mic_id.rsplit_once(".{")?.1.strip_suffix('}')?;
    Some(format!(r"@device_cm_{{33D9A762-90C8-11D0-BD43-00A0C911CE86}}\wave_{{{}}}", guid.to_uppercase()))
}

#[derive(Clone, Debug, PartialEq)]
pub enum Rolling {
    Starting,
    Yes,
    /// Why it stopped, in plain words.
    No(String),
}

/// Where the picture comes from. The webcam in the app, a made-up one in tests.
pub trait Film {
    fn rolling(&self) -> Rolling;
    /// The newest preview picture and its number.
    fn picture(&self) -> Option<(u64, Vec<u8>)>;
    /// The name of the video being written. None when only looking.
    fn file(&self) -> Option<String>;
    /// Pictures the camera really sends each second. None until it has been counted.
    fn speed(&self) -> Option<f32>;
    /// Pictures the PC was too slow to keep.
    fn lost(&self) -> u32;
    fn stop(self: Box<Self>) -> Result<()>;
}

#[derive(Default)]
struct Seen {
    number: u64,
    pixels: Vec<u8>,
    at: Option<Instant>,
    /// When the latest pictures came.
    times: VecDeque<Instant>,
    ended: bool,
    lost: u32,
    words: Vec<String>,
}

pub struct Camera {
    child: Child,
    seen: Arc<Mutex<Seen>>,
    started: Instant,
    file: Option<PathBuf>,
    _leash: Leash,
}

impl Camera {
    /// `input` opens the picture, and the sound when there is a file. Nothing is written to disk without a file.
    pub fn start(input: &[String], file: Option<&Path>) -> Result<Self> {
        let mut cmd = Command::new("ffmpeg");
        cmd.args(["-hide_banner", "-nostats", "-loglevel", "warning"]).args(input);
        if let Some(file) = file {
            // Colours the way video players expect them, and a full picture every second.
            cmd.args(["-map", "0:v", "-map", "0:a", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"]);
            cmd.args(["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]);
            cmd.args(["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "20", "-b:v", "0", "-g", "30", "-fps_mode", "passthrough"]);
            cmd.args(["-c:a", "pcm_s16le", "-f", "matroska", "-n"]).arg(file);
        }
        let [w, h] = PREVIEW;
        cmd.args(["-map", "0:v", "-vf", &format!("scale={w}:{h},format=rgba"), "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"]);
        cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
        hide_console(&mut cmd);
        let mut child = cmd.spawn().context("ffmpeg is needed for the camera and was not found")?;
        let leash = Leash::on(&child);
        let seen = Arc::new(Mutex::new(Seen::default()));

        let (mut out, err) = (child.stdout.take().unwrap(), child.stderr.take().unwrap());
        let s = seen.clone();
        std::thread::spawn(move || {
            let mut pixels = vec![0u8; w * h * 4];
            while out.read_exact(&mut pixels).is_ok() {
                let mut s = s.lock().unwrap();
                s.number += 1;
                let now = Instant::now();
                s.at = Some(now);
                s.times.push_back(now);
                while s.times.front().is_some_and(|t| now - *t > COUNTED) {
                    s.times.pop_front();
                }
                s.pixels.clone_from(&pixels);
            }
            s.lock().unwrap().ended = true;
        });
        let s = seen.clone();
        std::thread::spawn(move || {
            for line in BufReader::new(err).split(b'\n').map_while(Result::ok) {
                let line = String::from_utf8_lossy(&line).trim().to_owned();
                let mut s = s.lock().unwrap();
                if line.contains("frame dropped") {
                    s.lost += 1;
                } else if !line.is_empty() && s.words.len() < 200 {
                    s.words.push(line);
                }
            }
        });
        Ok(Self { child, seen, started: Instant::now(), file: file.map(Path::to_owned), _leash: leash })
    }

    fn finish(&mut self) -> Result<()> {
        if self.child.try_wait()?.is_none() {
            // The way to ask ffmpeg to close the file properly.
            if let Some(mut keys) = self.child.stdin.take() {
                let _ = keys.write_all(b"q\n");
                let _ = keys.flush();
                let end = Instant::now() + Duration::from_secs(8);
                while self.child.try_wait()?.is_none() && Instant::now() < end {
                    std::thread::sleep(Duration::from_millis(20));
                }
            }
        }
        if self.child.try_wait()?.is_none() {
            self.child.kill()?;
            self.child.wait()?;
            if self.file.is_some() {
                bail!("The camera had to be cut off. The video is kept, but its last second may be missing.");
            }
        }
        Ok(())
    }
}

impl Film for Camera {
    fn rolling(&self) -> Rolling {
        let s = self.seen.lock().unwrap();
        if s.ended {
            return Rolling::No(why(&s.words));
        }
        match s.at {
            Some(at) if at.elapsed() < SILENCE => Rolling::Yes,
            Some(_) => Rolling::No("The camera stopped sending a picture.".into()),
            None if self.started.elapsed() < PATIENCE => Rolling::Starting,
            None => Rolling::No("The camera sends no picture. Close other apps that use it, then try again.".into()),
        }
    }

    fn picture(&self) -> Option<(u64, Vec<u8>)> {
        let s = self.seen.lock().unwrap();
        (s.number > 0).then(|| (s.number, s.pixels.clone()))
    }

    fn file(&self) -> Option<String> {
        Some(self.file.as_ref()?.file_name()?.to_string_lossy().into_owned())
    }

    fn speed(&self) -> Option<f32> {
        let s = self.seen.lock().unwrap();
        let long = *s.times.back()? - *s.times.front()?;
        // The first seconds are uneven while the camera sets its light.
        (self.started.elapsed() > COUNTED * 2 && long > COUNTED / 2).then(|| (s.times.len() - 1) as f32 / long.as_secs_f32())
    }

    fn lost(&self) -> u32 {
        self.seen.lock().unwrap().lost
    }

    fn stop(mut self: Box<Self>) -> Result<()> {
        self.finish()
    }
}

impl Drop for Camera {
    fn drop(&mut self) {
        let _ = self.finish();
    }
}

/// ffmpeg's reason for stopping, in plain words.
pub fn why(words: &[String]) -> String {
    let all = words.join("\n");
    let has = |t: &str| all.contains(t);
    if has("already in use") || has("Could not run graph") || has("Could not RenderStream") {
        "Another app is using the camera. Close EMEET Studio, OBS, NVIDIA Broadcast or your browser, then try again.".into()
    } else if has("Could not find video device") || has("Could not enumerate video devices") {
        "The camera is not connected.".into()
    } else if has("Could not find audio") {
        "The camera could not open your microphone.".into()
    } else if has("nvenc") || has("NVENC") {
        format!("The graphics card could not save the video. {}", words.last().map_or("", |w| w.as_str()))
    } else {
        format!("The camera stopped. {}", words.last().map_or("", |w| w.as_str())).trim_end().to_owned()
    }
}

/// Ties the camera to the hub: when the hub is gone, even after a crash, Windows ends ffmpeg too and the camera goes off.
struct Leash(windows_sys::Win32::Foundation::HANDLE);

impl Leash {
    fn on(child: &Child) -> Self {
        use std::os::windows::io::AsRawHandle;
        use windows_sys::Win32::System::JobObjects::*;
        unsafe {
            let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
            let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
            limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            SetInformationJobObject(job, JobObjectExtendedLimitInformation, (&raw const limits).cast(), size_of_val(&limits) as u32);
            AssignProcessToJobObject(job, child.as_raw_handle());
            Self(job)
        }
    }
}

impl Drop for Leash {
    fn drop(&mut self) {
        unsafe { windows_sys::Win32::Foundation::CloseHandle(self.0) };
    }
}
