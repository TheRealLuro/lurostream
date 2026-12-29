//! Live gameplay voice + event collection: cleans/writes full session WAV, segments live turns,
//! correlates real/dry-run TikTok + game events, and optionally mixes clean mic audio into CABLE Input.
use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};
use std::collections::VecDeque;
use std::fs::{self, File, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering};
use std::sync::mpsc::{self, Receiver, SyncSender};
use std::sync::{Arc, Mutex};
use std::thread::JoinHandle;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use crate::audio::{Recorder, VoiceOut};
use crate::checklist::PICKS;
use crate::games::{CollectedGameStats, NEW_PLAY};
use crate::library::{Library, LineInfo};
use crate::model::{MOODS, Reaction, Status, mood_group_id};
use crate::quality;

const PRE_ROLL_S: f32 = 0.4;
const SILENCE_END_S: f32 = 1.2;
const MIN_SPEECH_S: f32 = 0.7;
const MAX_CLIP_S: f32 = 25.0;
const MIN_RMS_THRESH: f32 = 0.014;
const MIN_PEAK_THRESH: f32 = 0.025;
const SPEECH_FLOOR_MULT: f32 = 3.5;
const MAX_RECENT_EVENTS: usize = 250;

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct LiveEvent {
    pub timestamp_ms: u64,
    pub t_rel_ms: u64,
    pub what: String,
    #[serde(default)]
    pub user: String,
    #[serde(default)]
    pub text: String,
    #[serde(default)]
    pub gift: String,
    #[serde(default)]
    pub coins: u64,
    #[serde(default)]
    pub event: String,
    #[serde(default)]
    pub viewers: Option<u64>,
    #[serde(default)]
    pub raw: serde_json::Value,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct UtteranceRecord {
    pub clip_id: String,
    pub wav_file: String,
    pub t_start_ms: u64,
    pub t_end_ms: u64,
    pub duration_s: f32,
    pub sample_rate: u32,
    pub warnings: Vec<String>,
    pub candidate_chats: Vec<LiveEvent>,
    pub candidate_moments: Vec<LiveEvent>,
}

#[derive(Clone, Debug)]
pub struct Utterance {
    pub samples: Vec<f32>,
    pub start_ms: u64,
    pub end_ms: u64,
}

/// Real-time streaming VAD tuned for live commentary (short 1.2s pauses, 0.4s pre-roll, 0.7..25s clips).
pub struct LiveVad {
    sample_rate: u32,
    frame_len: usize,
    pre_roll_cap: usize,
    silence_end_samples: usize,
    min_speech_samples: usize,
    max_clip_samples: usize,
    noise_rms: f32,
    speaking: bool,
    active_start_sample: u64,
    cursor_sample: u64,
    silence_samples: usize,
    valley_idx: usize,
    valley_rms: f32,
    pre_roll: VecDeque<f32>,
    active: Vec<f32>,
    pending: Vec<f32>,
}

impl LiveVad {
    pub fn new(sample_rate: u32) -> Self {
        let rate = sample_rate.max(8_000);
        let frame_len = (rate as usize / 50).max(1);
        Self {
            sample_rate: rate,
            frame_len,
            pre_roll_cap: (PRE_ROLL_S * rate as f32) as usize,
            silence_end_samples: (SILENCE_END_S * rate as f32) as usize,
            min_speech_samples: (MIN_SPEECH_S * rate as f32) as usize,
            max_clip_samples: (MAX_CLIP_S * rate as f32) as usize,
            noise_rms: 0.004,
            speaking: false,
            active_start_sample: 0,
            cursor_sample: 0,
            silence_samples: 0,
            valley_idx: 0,
            valley_rms: f32::MAX,
            pre_roll: VecDeque::with_capacity(rate as usize),
            active: Vec::new(),
            pending: Vec::new(),
        }
    }

    pub fn push(&mut self, samples: &[f32]) -> Vec<Utterance> {
        self.pending.extend_from_slice(samples);
        let mut out = Vec::new();
        while self.pending.len() >= self.frame_len {
            let frame: Vec<f32> = self.pending.drain(..self.frame_len).collect();
            if let Some(u) = self.process_frame(&frame) {
                out.push(u);
            }
        }
        out
    }

    pub fn flush(&mut self) -> Option<Utterance> {
        if !self.pending.is_empty() {
            let tail = std::mem::take(&mut self.pending);
            if self.speaking {
                self.active.extend_from_slice(&tail);
                self.cursor_sample += tail.len() as u64;
            }
        }
        self.finish_active()
    }

    fn process_frame(&mut self, frame: &[f32]) -> Option<Utterance> {
        let rms = (frame.iter().map(|s| s * s).sum::<f32>() / frame.len() as f32).sqrt();
        let peak = frame.iter().fold(0.0f32, |m, s| m.max(s.abs()));
        let thresh = (self.noise_rms * SPEECH_FLOOR_MULT).max(MIN_RMS_THRESH);
        let is_speech = rms >= thresh && peak >= MIN_PEAK_THRESH;

        let mut emitted = None;
        if !self.speaking {
            if is_speech {
                self.speaking = true;
                self.silence_samples = 0;
                self.active.clear();
                self.active.extend(self.pre_roll.iter().copied());
                self.active_start_sample = self.cursor_sample.saturating_sub(self.pre_roll.len() as u64);
                self.active.extend_from_slice(frame);
                self.valley_idx = self.active.len();
                self.valley_rms = f32::MAX;
            } else {
                let alpha = if rms < self.noise_rms { 0.08 } else { 0.02 };
                self.noise_rms = (self.noise_rms * (1.0 - alpha) + rms * alpha).clamp(0.001, 0.03);
                for &s in frame {
                    if self.pre_roll.len() >= self.pre_roll_cap {
                        self.pre_roll.pop_front();
                    }
                    self.pre_roll.push_back(s);
                }
            }
        } else {
            self.active.extend_from_slice(frame);
            if is_speech {
                self.silence_samples = 0;
            } else {
                self.silence_samples += frame.len();
                if rms < self.valley_rms && self.active.len() > self.min_speech_samples {
                    self.valley_rms = rms;
                    self.valley_idx = self.active.len();
                }
            }

            if self.silence_samples >= self.silence_end_samples {
                // Keep a natural 0.25s tail after last voiced speech.
                let keep_tail = (0.25 * self.sample_rate as f32) as usize;
                let trim = self.silence_samples.saturating_sub(keep_tail);
                if trim > 0 && self.active.len() > trim {
                    self.active.truncate(self.active.len() - trim);
                }
                emitted = self.finish_active();
            } else if self.active.len() >= self.max_clip_samples {
                emitted = self.split_at_valley();
            }
        }

        self.cursor_sample += frame.len() as u64;
        emitted
    }

    fn split_at_valley(&mut self) -> Option<Utterance> {
        let split_at = if self.valley_idx >= self.min_speech_samples && self.valley_idx < self.active.len() {
            self.valley_idx
        } else {
            self.active.len()
        };
        let head: Vec<f32> = self.active.drain(..split_at).collect();
        let start_sample = self.active_start_sample;
        let end_sample = start_sample + head.len() as u64;
        self.active_start_sample = end_sample;
        self.silence_samples = 0;
        self.valley_idx = self.active.len();
        self.valley_rms = f32::MAX;
        if head.len() < self.min_speech_samples {
            return None;
        }
        Some(Utterance {
            samples: head,
            start_ms: start_sample * 1000 / self.sample_rate as u64,
            end_ms: end_sample * 1000 / self.sample_rate as u64,
        })
    }

    fn finish_active(&mut self) -> Option<Utterance> {
        if !self.speaking {
            return None;
        }
        self.speaking = false;
        self.silence_samples = 0;
        self.pre_roll.clear();
        let samples = std::mem::take(&mut self.active);
        if samples.len() < self.min_speech_samples {
            return None;
        }
        let start_ms = self.active_start_sample * 1000 / self.sample_rate as u64;
        let end_ms = start_ms + (samples.len() as u64 * 1000 / self.sample_rate as u64);
        Some(Utterance { samples, start_ms, end_ms })
    }
}

pub struct LiveCollectConfig {
    pub data_dir: PathBuf,
    pub mic_id: String,
    pub cable_speaker_id: Option<String>,
    pub cable_speaker_name: String,
    pub mix_to_cable: bool,
    pub mix_gain: f32,
    pub watch_port: u16,
}

#[derive(Clone, Debug, Default)]
pub struct LiveStats {
    pub session_id: String,
    pub session_seconds: f32,
    pub mic_level: f32,
    pub mixed_level: f32,
    pub mix_enabled: bool,
    pub mix_active: bool,
    pub mix_status: String,
    pub mixed_seconds: f32,
    pub clips_saved: u32,
    pub last_clip_id: String,
    pub events_seen: u32,
    pub chats_seen: u32,
    pub moments_seen: u32,
    pub gifts_seen: u32,
    pub sse_connected: bool,
    pub recent_feed: Vec<String>,
    pub errors: Vec<String>,
}

struct PendingClip {
    utterance: Utterance,
    sample_rate: u32,
    candidate_chats: Vec<LiveEvent>,
    candidate_moments: Vec<LiveEvent>,
}

struct SharedCollector {
    stop: AtomicBool,
    mix_enabled: AtomicBool,
    mix_gain_bits: AtomicU32,
    mix_active: AtomicBool,
    mixed_level_bits: AtomicU32,
    mixed_samples: AtomicU64,
    sse_connected: AtomicBool,
    events_seen: AtomicU32,
    chats_seen: AtomicU32,
    moments_seen: AtomicU32,
    gifts_seen: AtomicU32,
    mix_status: Mutex<String>,
    events: Mutex<VecDeque<LiveEvent>>,
    recent_feed: Mutex<VecDeque<String>>,
    errors: Mutex<Vec<String>>,
}

pub struct LiveCollector {
    pub session_id: String,
    data_dir: PathBuf,
    watch_port: u16,
    recorder: Option<Recorder>,
    sample_rate: u32,
    shared: Arc<SharedCollector>,
    clip_rx: Receiver<PendingClip>,
    vad_tx: Option<SyncSender<Vec<f32>>>,
    vad_thread: Option<JoinHandle<()>>,
    mix_thread: Option<JoinHandle<()>>,
    sse_thread: Option<JoinHandle<()>>,
    utterance_log: PathBuf,
    clips_saved: u32,
    last_clip_id: String,
}

impl LiveCollector {
    pub fn start(cfg: LiveCollectConfig) -> Result<Self> {
        let session_id = format!("live-{}", chrono::Local::now().format("%Y%m%d-%H%M%S"));
        Self::start_with_session_id(session_id, cfg)
    }

    pub fn start_with_session_id(session_id: String, cfg: LiveCollectConfig) -> Result<Self> {
        let sessions_dir = cfg.data_dir.join("sessions");
        fs::create_dir_all(&sessions_dir).context("Could not create data/sessions directory")?;

        let wav_path = sessions_dir.join(format!("{session_id}.wav"));
        let events_log = sessions_dir.join(format!("{session_id}.events.jsonl"));
        let utterance_log = sessions_dir.join(format!("{session_id}.utterances.jsonl"));
        let mix_log = sessions_dir.join(format!("{session_id}.mix.log"));

        let initial_mix_status = if !cfg.mix_to_cable {
            "Mic mixing off".to_owned()
        } else if cfg.cable_speaker_id.is_none() {
            "Mic mix requested, but no CABLE Input device found (logging dry-run)".to_owned()
        } else {
            format!("Opening {}...", cfg.cable_speaker_name)
        };

        let shared = Arc::new(SharedCollector {
            stop: AtomicBool::new(false),
            mix_enabled: AtomicBool::new(cfg.mix_to_cable),
            mix_gain_bits: AtomicU32::new(cfg.mix_gain.clamp(0.0, 2.0).to_bits()),
            mix_active: AtomicBool::new(false),
            mixed_level_bits: AtomicU32::new(0),
            mixed_samples: AtomicU64::new(0),
            sse_connected: AtomicBool::new(false),
            events_seen: AtomicU32::new(0),
            chats_seen: AtomicU32::new(0),
            moments_seen: AtomicU32::new(0),
            gifts_seen: AtomicU32::new(0),
            mix_status: Mutex::new(initial_mix_status),
            events: Mutex::new(VecDeque::with_capacity(MAX_RECENT_EVENTS)),
            recent_feed: Mutex::new(VecDeque::with_capacity(20)),
            errors: Mutex::new(Vec::new()),
        });

        let (vad_tx, vad_rx) = mpsc::sync_channel::<Vec<f32>>(64);
        let (mix_tx, mix_rx) = mpsc::sync_channel::<Vec<f32>>(24);
        let (clip_tx, clip_rx) = mpsc::channel::<PendingClip>();

        let vad_tx_rec = vad_tx.clone();
        let mix_tx_rec = mix_tx.clone();
        let shared_tap = shared.clone();
        let tap = Box::new(move |chunk: &[f32], _rate: u32| {
            let owned = chunk.to_vec();
            let _ = vad_tx_rec.try_send(owned.clone());
            if shared_tap.mix_enabled.load(Ordering::Relaxed) {
                let _ = mix_tx_rec.try_send(owned);
            }
        });

        let recorder = Recorder::start_with_tap(&cfg.mic_id, Some(&wav_path), Some(tap))?;
        let sample_rate = recorder.sample_rate;
        let started_instant = Instant::now();

        // VAD segmentation thread
        let shared_vad = shared.clone();
        let vad_thread = std::thread::spawn(move || {
            let mut vad = LiveVad::new(sample_rate);
            for chunk in vad_rx {
                for u in vad.push(&chunk) {
                    emit_pending_clip(u, sample_rate, &shared_vad, &clip_tx);
                }
            }
            if let Some(u) = vad.flush() {
                emit_pending_clip(u, sample_rate, &shared_vad, &clip_tx);
            }
        });

        // Mic-to-CABLE mixer & diagnostic logging thread
        let shared_mix = shared.clone();
        let cable_id = cfg.cable_speaker_id.clone();
        let cable_name = cfg.cable_speaker_name.clone();
        let mix_thread = std::thread::spawn(move || {
            run_mixer_loop(mix_rx, sample_rate, cable_id, cable_name, mix_log, shared_mix);
        });

        // SSE timeline thread
        let shared_sse = shared.clone();
        let port = cfg.watch_port;
        let sse_thread = std::thread::spawn(move || {
            run_sse_loop(port, started_instant, events_log, shared_sse);
        });

        Ok(Self {
            session_id,
            data_dir: cfg.data_dir,
            watch_port: cfg.watch_port,
            recorder: Some(recorder),
            sample_rate,
            shared,
            clip_rx,
            vad_tx: Some(vad_tx),
            vad_thread: Some(vad_thread),
            mix_thread: Some(mix_thread),
            sse_thread: Some(sse_thread),
            utterance_log,
            clips_saved: 0,
            last_clip_id: String::new(),
        })
    }

    pub fn set_mix_enabled(&self, enabled: bool) {
        self.shared.mix_enabled.store(enabled, Ordering::Relaxed);
    }

    pub fn set_mix_gain(&self, gain: f32) {
        self.shared.mix_gain_bits.store(gain.clamp(0.0, 2.0).to_bits(), Ordering::Relaxed);
    }

    /// Sends a manual simulated viewer chat message into watch.mjs for offline logging verification.
    pub fn send_test_comment(&self, user: &str, text: &str) -> Result<()> {
        send_comment_http(self.watch_port, user, text)
    }

    /// Sends a simulated viewer gift into watch.mjs so gift->response collection can be tested offline.
    pub fn send_test_gift(&self, user: &str, gift_name: &str) -> Result<()> {
        send_gift_http(self.watch_port, user, gift_name)
    }

    /// Drains newly completed speech clips on the UI thread and writes them into Library + utterance log.
    pub fn poll(&mut self, lib: &mut Library) -> Vec<String> {
        let mut added = Vec::new();
        while let Ok(clip) = self.clip_rx.try_recv() {
            if let Ok(id) = self.save_clip(clip, lib) {
                added.push(id);
            }
        }
        added
    }

    fn save_clip(&mut self, clip: PendingClip, lib: &mut Library) -> Result<String> {
        let report = quality::check(&clip.utterance.samples, clip.sample_rate);
        let id = lib.add_line(
            &clip.utterance.samples,
            clip.sample_rate,
            LineInfo {
                groups: vec![mood_group_id("chill")],
                session: self.session_id.clone(),
                warnings: report.warnings.clone(),
                needs_review: true,
                live_session: true,
                clip_offset_ms: Some([clip.utterance.start_ms, clip.utterance.end_ms]),
                ..Default::default()
            },
        )?;
        let record = UtteranceRecord {
            clip_id: id.clone(),
            wav_file: format!("lines/{id}.wav"),
            t_start_ms: clip.utterance.start_ms,
            t_end_ms: clip.utterance.end_ms,
            duration_s: report.seconds,
            sample_rate: clip.sample_rate,
            warnings: report.warnings,
            candidate_chats: clip.candidate_chats,
            candidate_moments: clip.candidate_moments,
        };
        if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(&self.utterance_log) {
            if let Ok(line) = serde_json::to_string(&record) {
                let _ = writeln!(file, "{line}");
            }
        }
        self.clips_saved += 1;
        self.last_clip_id = id.clone();
        Ok(id)
    }

    pub fn stats(&self) -> LiveStats {
        let rec_level = self.recorder.as_ref().map_or(0.0, Recorder::level);
        let rec_secs = self.recorder.as_ref().map_or(0.0, Recorder::seconds);
        let mut errors = self.shared.errors.lock().map(|e| e.clone()).unwrap_or_default();
        if let Some(err) = self.recorder.as_ref().and_then(Recorder::error) {
            errors.push(err);
        }
        LiveStats {
            session_id: self.session_id.clone(),
            session_seconds: rec_secs,
            mic_level: rec_level,
            mixed_level: f32::from_bits(self.shared.mixed_level_bits.load(Ordering::Relaxed)),
            mix_enabled: self.shared.mix_enabled.load(Ordering::Relaxed),
            mix_active: self.shared.mix_active.load(Ordering::Relaxed),
            mix_status: self.shared.mix_status.lock().map(|s| s.clone()).unwrap_or_default(),
            mixed_seconds: self.shared.mixed_samples.load(Ordering::Relaxed) as f32 / self.sample_rate.max(1) as f32,
            clips_saved: self.clips_saved,
            last_clip_id: self.last_clip_id.clone(),
            events_seen: self.shared.events_seen.load(Ordering::Relaxed),
            chats_seen: self.shared.chats_seen.load(Ordering::Relaxed),
            moments_seen: self.shared.moments_seen.load(Ordering::Relaxed),
            gifts_seen: self.shared.gifts_seen.load(Ordering::Relaxed),
            sse_connected: self.shared.sse_connected.load(Ordering::Relaxed),
            recent_feed: self.shared.recent_feed.lock().map(|q| q.iter().cloned().collect()).unwrap_or_default(),
            errors,
        }
    }

    pub fn data_dir(&self) -> &Path {
        &self.data_dir
    }

    pub fn stop(mut self, lib: &mut Library) -> LiveStats {
        self.shutdown(Some(lib));
        self.stats()
    }

    fn shutdown(&mut self, mut lib: Option<&mut Library>) {
        self.shared.stop.store(true, Ordering::Relaxed);
        if let Some(rec) = self.recorder.take() {
            let _ = rec.stop();
        }
        self.vad_tx.take();
        if let Some(t) = self.vad_thread.take() {
            let _ = t.join();
        }
        if let Some(l) = lib.as_mut() {
            self.poll(l);
        }
        if let Some(t) = self.mix_thread.take() {
            let _ = t.join();
        }
        if let Some(t) = self.sse_thread.take() {
            let _ = t.join();
        }
    }
}

impl Drop for LiveCollector {
    fn drop(&mut self) {
        self.shutdown(None);
    }
}

fn emit_pending_clip(
    utterance: Utterance,
    sample_rate: u32,
    shared: &SharedCollector,
    clip_tx: &mpsc::Sender<PendingClip>,
) {
    let chat_lo = utterance.start_ms.saturating_sub(25_000);
    let chat_hi = utterance.start_ms + 500;
    let mom_lo = utterance.start_ms.saturating_sub(25_000);
    let mom_hi = utterance.start_ms + 500;
    let mut candidate_chats = Vec::new();
    let mut candidate_moments = Vec::new();
    if let Ok(evts) = shared.events.lock() {
        for ev in evts.iter() {
            if ev.what == "chat" && ev.t_rel_ms >= chat_lo && ev.t_rel_ms <= chat_hi {
                candidate_chats.push(ev.clone());
            } else if ev.what != "chat" && ev.t_rel_ms >= mom_lo && ev.t_rel_ms <= mom_hi {
                candidate_moments.push(ev.clone());
            }
        }
    }
    let _ = clip_tx.send(PendingClip {
        utterance,
        sample_rate,
        candidate_chats,
        candidate_moments,
    });
}

fn run_mixer_loop(
    rx: Receiver<Vec<f32>>,
    rate: u32,
    cable_id: Option<String>,
    cable_name: String,
    mix_log: PathBuf,
    shared: Arc<SharedCollector>,
) {
    let mut log_file = OpenOptions::new().create(true).append(true).open(&mix_log).ok();
    let mut log_line = |msg: &str| {
        if let Some(f) = log_file.as_mut() {
            let _ = writeln!(f, "[{}] {msg}", chrono::Local::now().format("%H:%M:%S"));
        }
    };

    let mut out = match cable_id {
        Some(id) => match VoiceOut::open(&id) {
            Ok(v) => {
                shared.mix_active.store(true, Ordering::Relaxed);
                let msg = format!("Mixing clean mic -> {cable_name} ({rate} Hz)");
                *shared.mix_status.lock().unwrap() = msg.clone();
                log_line(&msg);
                Some(v)
            }
            Err(e) => {
                let msg = format!("Could not open {cable_name}: {e} (mic logging continues)");
                *shared.mix_status.lock().unwrap() = msg.clone();
                shared.errors.lock().unwrap().push(msg.clone());
                log_line(&msg);
                None
            }
        },
        None => {
            log_line("No CABLE Input selected; mic capture running unmixed");
            None
        }
    };

    let mut scaled = Vec::new();
    let mut last_log = Instant::now();
    while !shared.stop.load(Ordering::Relaxed) {
        match rx.recv_timeout(Duration::from_millis(80)) {
            Ok(chunk) => {
                if !shared.mix_enabled.load(Ordering::Relaxed) {
                    shared.mixed_level_bits.store(0, Ordering::Relaxed);
                    continue;
                }
                let gain = f32::from_bits(shared.mix_gain_bits.load(Ordering::Relaxed));
                scaled.clear();
                scaled.extend(chunk.iter().map(|&s| (s * gain).clamp(-1.0, 1.0)));
                let peak = scaled.iter().fold(0.0f32, |m, s| m.max(s.abs()));
                shared.mixed_level_bits.store(peak.to_bits(), Ordering::Relaxed);
                if let Some(v) = out.as_mut() {
                    v.play_live(rate, &scaled);
                    shared.mixed_samples.fetch_add(scaled.len() as u64, Ordering::Relaxed);
                }
                if last_log.elapsed() >= Duration::from_secs(5) {
                    last_log = Instant::now();
                    let secs = shared.mixed_samples.load(Ordering::Relaxed) as f32 / rate.max(1) as f32;
                    log_line(&format!("mix ok: mixed_seconds={secs:.1} peak={peak:.3} gain={gain:.2}"));
                }
            }
            Err(mpsc::RecvTimeoutError::Timeout) => {}
            Err(mpsc::RecvTimeoutError::Disconnected) => break,
        }
    }
    let total_secs = shared.mixed_samples.load(Ordering::Relaxed) as f32 / rate.max(1) as f32;
    log_line(&format!("Mixer stopped. Total mixed_seconds={total_secs:.2}"));
    shared.mix_active.store(false, Ordering::Relaxed);
}

fn run_sse_loop(port: u16, started: Instant, events_log: PathBuf, shared: Arc<SharedCollector>) {
    let mut log_file = OpenOptions::new().create(true).append(true).open(&events_log).ok();
    let addr: SocketAddr = ([127, 0, 0, 1], port).into();

    while !shared.stop.load(Ordering::Relaxed) {
        let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(600)) else {
            shared.sse_connected.store(false, Ordering::Relaxed);
            std::thread::sleep(Duration::from_millis(500));
            continue;
        };
        let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
        let req = format!("GET /_collect_events HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAccept: text/event-stream\r\nConnection: close\r\n\r\n");
        if stream.write_all(req.as_bytes()).is_err() {
            std::thread::sleep(Duration::from_millis(400));
            continue;
        }

        let mut reader = BufReader::new(stream);
        let mut line = String::new();
        // Skip HTTP headers
        let mut headers_ok = false;
        while !shared.stop.load(Ordering::Relaxed) {
            line.clear();
            match reader.read_line(&mut line) {
                Ok(0) => break,
                Ok(_) => {
                    if line == "\r\n" || line == "\n" {
                        headers_ok = true;
                        break;
                    }
                }
                Err(e) if e.kind() == std::io::ErrorKind::WouldBlock || e.kind() == std::io::ErrorKind::TimedOut => continue,
                Err(_) => break,
            }
        }
        if !headers_ok {
            std::thread::sleep(Duration::from_millis(400));
            continue;
        }
        shared.sse_connected.store(true, Ordering::Relaxed);

        while !shared.stop.load(Ordering::Relaxed) {
            line.clear();
            match reader.read_line(&mut line) {
                Ok(0) => break,
                Ok(_) => {
                    let trimmed = line.trim();
                    if let Some(payload) = trimmed.strip_prefix("data:") {
                        let json_str = payload.trim();
                        if let Ok(val) = serde_json::from_str::<serde_json::Value>(json_str) {
                            let what = val.get("what").and_then(|v| v.as_str()).unwrap_or("event").to_owned();
                            if what == "hello" {
                                continue;
                            }
                            let ts_ms = val.get("timestamp_ms").and_then(|v| v.as_u64()).unwrap_or_else(epoch_ms);
                            let t_rel_ms = started.elapsed().as_millis() as u64;
                            let user = val.get("user").and_then(|v| v.as_str()).unwrap_or("").to_owned();
                            let text = val.get("text").and_then(|v| v.as_str()).unwrap_or("").to_owned();
                            let gift = val.get("gift").and_then(|v| v.as_str()).unwrap_or("").to_owned();
                            let coins = val.get("coins").and_then(|v| v.as_u64()).unwrap_or(0);
                            let event = val.get("event").and_then(|v| v.as_str()).unwrap_or("").to_owned();
                            let viewers = val.get("viewers").and_then(|v| v.as_u64());

                            let ev = LiveEvent {
                                timestamp_ms: ts_ms,
                                t_rel_ms,
                                what: what.clone(),
                                user: user.clone(),
                                text: text.clone(),
                                gift: gift.clone(),
                                coins,
                                event: event.clone(),
                                viewers,
                                raw: val,
                            };

                            shared.events_seen.fetch_add(1, Ordering::Relaxed);
                            let summary = match what.as_str() {
                                "chat" => {
                                    shared.chats_seen.fetch_add(1, Ordering::Relaxed);
                                    format!("[chat] {user}: {text}")
                                }
                                "gift" => {
                                    shared.gifts_seen.fetch_add(1, Ordering::Relaxed);
                                    shared.moments_seen.fetch_add(1, Ordering::Relaxed);
                                    format!("[gift] {user} sent {gift} ({coins} coins)")
                                }
                                _ => {
                                    shared.moments_seen.fetch_add(1, Ordering::Relaxed);
                                    format!("[{what}] {event} {user}")
                                }
                            };
                            if let Some(f) = log_file.as_mut() {
                                if let Ok(s) = serde_json::to_string(&ev) {
                                    let _ = writeln!(f, "{s}");
                                    let _ = f.flush();
                                }
                            }
                            if let Ok(mut q) = shared.events.lock() {
                                if q.len() >= MAX_RECENT_EVENTS {
                                    q.pop_front();
                                }
                                q.push_back(ev);
                            }
                            if let Ok(mut feed) = shared.recent_feed.lock() {
                                if feed.len() >= 12 {
                                    feed.pop_front();
                                }
                                feed.push_back(summary);
                            }
                        }
                    }
                }
                Err(e) if e.kind() == std::io::ErrorKind::WouldBlock || e.kind() == std::io::ErrorKind::TimedOut => continue,
                Err(_) => break,
            }
        }
        shared.sse_connected.store(false, Ordering::Relaxed);
    }
}

/// Sends a simulated or manual viewer comment to watch.mjs `/comment` for live timeline testing.
pub fn send_comment_http(port: u16, user: &str, text: &str) -> Result<()> {
    let addr: SocketAddr = ([127, 0, 0, 1], port).into();
    let mut stream = TcpStream::connect_timeout(&addr, Duration::from_millis(800))
        .context("Game window is not listening for comments")?;
    let body = serde_json::json!({ "user": user, "text": text }).to_string();
    let req = format!(
        "POST /comment HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
        body.len(),
        body
    );
    stream.write_all(req.as_bytes())?;
    let mut resp = String::new();
    let _ = stream.read_to_string(&mut resp);
    if !resp.starts_with("HTTP/1.1 200") {
        anyhow::bail!("Could not deliver test comment");
    }
    Ok(())
}

/// Triggers a simulated viewer gift on watch.mjs `/gift` for dry-run gift-response testing.
pub fn send_gift_http(port: u16, user: &str, gift_name: &str) -> Result<()> {
    let addr: SocketAddr = ([127, 0, 0, 1], port).into();
    let mut stream = TcpStream::connect_timeout(&addr, Duration::from_millis(800))
        .context("Game window is not listening for gifts")?;
    let encode = |s: &str| -> String {
        s.bytes()
            .map(|b| match b {
                b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' => (b as char).to_string(),
                b' ' => "%20".to_owned(),
                _ => format!("%{b:02X}"),
            })
            .collect()
    };
    let req = format!(
        "GET /gift?username={}&giftName={}&count=1 HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n",
        encode(user),
        encode(gift_name)
    );
    stream.write_all(req.as_bytes())?;
    let mut resp = String::new();
    let _ = stream.read_to_string(&mut resp);
    if !resp.starts_with("HTTP/1.1 200") {
        anyhow::bail!("Could not deliver test gift");
    }
    Ok(())
}

fn epoch_ms() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_millis() as u64)
}

/// Runs `workers/live_ingest.py` in the background after stopping a live collection stream
/// (transcribes clips, tags reaction/mood/chat/passed_over, exports live_picks.jsonl & Parquet).
pub struct LiveIngestJob {
    child: std::process::Child,
    pub session_id: String,
    pub log_path: PathBuf,
    pub status_path: PathBuf,
}

#[derive(Clone, Debug, Default, Deserialize)]
#[serde(default)]
pub struct IngestStatus {
    pub state: String,
    pub message: String,
    pub transcribed: u32,
    pub attributed: u32,
    pub discarded: u32,
    pub picks: u32,
    pub comment_pairs: u32,
    pub gift_pairs: u32,
    pub tabular_rows: u32,
}

impl LiveIngestJob {
    pub fn start(data_dir: &Path, session_id: &str) -> Result<Self> {
        let sessions = data_dir.join("sessions");
        fs::create_dir_all(&sessions)?;
        let log_path = sessions.join(format!("{session_id}.ingest.log"));
        let status_path = sessions.join(format!("{session_id}.ingest.status.json"));
        let log = File::create(&log_path)?;
        let err = log.try_clone()?;

        let mut cmd = std::process::Command::new("uv");
        cmd.args(["run", "--no-project", "--quiet", "--script"])
            .arg(crate::worker::worker("live_ingest.py")?)
            .arg(std::path::absolute(data_dir)?)
            .args(["--session", session_id, "--status"])
            .arg(std::path::absolute(&status_path)?)
            .stdout(std::process::Stdio::from(log))
            .stderr(std::process::Stdio::from(err));
        crate::thumbs::hide_console(&mut cmd);
        let child = cmd.spawn().context("Could not start live session ingest worker")?;
        Ok(Self {
            child,
            session_id: session_id.to_owned(),
            log_path,
            status_path,
        })
    }

    /// Runs ingest across all un-processed live sessions + refreshes corpus, lingo, and tabular tables.
    pub fn start_all(data_dir: &Path) -> Result<Self> {
        Self::start(data_dir, "all")
    }

    pub fn try_wait(&mut self) -> Option<bool> {
        match self.child.try_wait() {
            Ok(Some(s)) => Some(s.success()),
            _ => None,
        }
    }

    pub fn status(&self) -> IngestStatus {
        fs::read_to_string(&self.status_path)
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_default()
    }
}

impl Drop for LiveIngestJob {
    fn drop(&mut self) {
        crate::worker::kill_tree(&mut self.child);
    }
}

const GAME_GOAL_MINUTES: f32 = 10.0;
const GAME_MASTERY_MINUTES: f32 = 30.0;
const COMMENT_PAIR_GOAL: u32 = 150;
const GIFT_PAIR_GOAL: u32 = 40;
/// Minimum own-style examples before `workers/brain.py` (`OWN = 6`) drops starter prompts.
const OWN_STYLE_MIN: u32 = 6;

#[derive(Clone, Debug, PartialEq)]
pub struct MoodProgress {
    pub mood: &'static str,
    pub examples: u32,
    pub seconds: f32,
    pub target_seconds: f32,
}

#[derive(Clone, Debug, PartialEq)]
pub struct ReactionProgress {
    pub name: &'static str,
    pub examples: u32,
    pub seconds: f32,
    pub target_examples: u32,
    pub tier: &'static str,
}

#[derive(Clone, Debug, PartialEq)]
pub struct PairSectionProgress {
    pub name: &'static str,
    pub examples: u32,
    pub target_examples: u32,
    pub detail: String,
    pub tier: &'static str,
}

#[derive(Clone, Debug, PartialEq)]
pub struct GameProgress {
    pub name: &'static str,
    pub sessions: u32,
    pub minutes: f32,
    pub target_minutes: f32,
    pub tier: &'static str,
}

/// Cumulative My Lives collection counts and performance-per-amount tiers across voice, text/chat/gifts, reactions, and games.
#[derive(Clone, Debug, PartialEq)]
pub struct LiveCollectionProgress {
    pub live_clips: u32,
    pub live_seconds: f32,
    pub voice_examples: u32,
    pub voice_seconds: f32,
    pub voice_target_seconds: f32,
    pub voice_tier: &'static str,
    pub moods: Vec<MoodProgress>,
    pub reaction_examples: u32,
    pub reaction_seconds: f32,
    pub reaction_target_examples: u32,
    pub reaction_own_unlocked: u32,
    pub reactions: Vec<ReactionProgress>,
    pub chat_gift_sections: Vec<PairSectionProgress>,
    pub games: Vec<GameProgress>,
    pub tabular_files: u32,
}

impl LiveCollectionProgress {
    /// Summarizes all currently collected data in `lib` and `data/` for the My Lives counters & goals card.
    pub fn read(lib: &Library) -> Self {
        let mut live_clips = 0;
        let mut live_seconds = 0.0_f32;
        let mut passed_over_items = 0_u32;
        for item in lib.items().filter(|i| i.status == Status::Kept) {
            if let Some(line) = &item.line {
                if line.live_session {
                    live_clips += 1;
                    live_seconds += line.seconds;
                }
                if !line.passed_over.is_empty() {
                    passed_over_items += 1;
                }
            }
        }

        let mut voice_examples = 0;
        let mut voice_seconds = 0.0_f32;
        let mut voice_target_seconds = 0.0_f32;
        let mut moods = Vec::with_capacity(MOODS.len());
        for &mood in MOODS.iter() {
            let gid = mood_group_id(mood);
            let counts = lib.counts(&gid);
            let target_seconds = lib
                .group(&gid)
                .map(|g| g.targets.minutes as f32 * 60.0)
                .filter(|&s| s > 0.0)
                .unwrap_or_else(|| fallback_mood_minutes(mood) * 60.0);
            voice_examples += counts.lines;
            voice_seconds += counts.seconds;
            voice_target_seconds += target_seconds;
            moods.push(MoodProgress {
                mood,
                examples: counts.lines,
                seconds: counts.seconds,
                target_seconds,
            });
        }

        let mut reaction_examples = 0;
        let mut reaction_seconds = 0.0_f32;
        let mut reaction_target_examples = 0;
        let mut reaction_own_unlocked = 0;
        let mut reactions = Vec::with_capacity(Reaction::ALL.len());
        for reaction in Reaction::ALL {
            let gid = reaction.group_id();
            let counts = lib.counts(&gid);
            let target = lib
                .group(&gid)
                .map(|g| g.targets.lines)
                .filter(|&t| t > 0)
                .unwrap_or_else(|| reaction.target_lines());
            reaction_examples += counts.lines;
            reaction_seconds += counts.seconds;
            reaction_target_examples += target;
            if counts.lines >= OWN_STYLE_MIN {
                reaction_own_unlocked += 1;
            }
            reactions.push(ReactionProgress {
                name: reaction.name(),
                examples: counts.lines,
                seconds: counts.seconds,
                target_examples: target,
                tier: reaction_tier(counts.lines, target),
            });
        }

        let data = lib.dir();
        let comment_pairs = count_nonempty_lines(&data.join("live_comment_pairs.jsonl"));
        let gift_pairs = count_nonempty_lines(&data.join("live_gift_pairs.jsonl"));
        let live_picks = count_nonempty_lines(&data.join("live_picks.jsonl"));
        let bandit_picks = count_nonempty_lines(&data.join("picked.jsonl"));
        let human_picks = live_picks.max(passed_over_items);
        let chat_gift_sections = vec![
            PairSectionProgress {
                name: "Live comment -> reply pairs",
                examples: comment_pairs,
                target_examples: COMMENT_PAIR_GOAL,
                detail: format!("{comment_pairs} attributed pairs in live_comment_pairs.jsonl"),
                tier: comment_pair_tier(comment_pairs),
            },
            PairSectionProgress {
                name: "Live gift -> thanks pairs",
                examples: gift_pairs,
                target_examples: GIFT_PAIR_GOAL,
                detail: format!("{gift_pairs} attributed pairs in live_gift_pairs.jsonl"),
                tier: gift_pair_tier(gift_pairs),
            },
            PairSectionProgress {
                name: "Comment picker choices",
                examples: human_picks,
                target_examples: PICKS,
                detail: if bandit_picks > 0 {
                    format!("{human_picks} live/labeled + {bandit_picks} stream bandit picks")
                } else {
                    format!("{human_picks} live & manual comment choices")
                },
                tier: picker_tier(human_picks),
            },
        ];

        let game_stats = CollectedGameStats::read(data);
        let games = vec![
            GameProgress {
                name: "Strimmer",
                sessions: game_stats.strimmer_sessions,
                minutes: game_stats.strimmer_minutes,
                target_minutes: GAME_GOAL_MINUTES,
                tier: game_tier(game_stats.strimmer_minutes),
            },
            GameProgress {
                name: "Leaf Blower",
                sessions: game_stats.leaf_blower_sessions,
                minutes: game_stats.leaf_blower_minutes,
                target_minutes: GAME_GOAL_MINUTES,
                tier: game_tier(game_stats.leaf_blower_minutes),
            },
        ];

        Self {
            live_clips,
            live_seconds,
            voice_examples,
            voice_seconds,
            voice_target_seconds,
            voice_tier: voice_tier(voice_seconds),
            moods,
            reaction_examples,
            reaction_seconds,
            reaction_target_examples,
            reaction_own_unlocked,
            reactions,
            chat_gift_sections,
            games,
            tabular_files: game_stats.tabular_files,
        }
    }
}

fn fallback_mood_minutes(mood: &str) -> f32 {
    match mood {
        "chill" => 16.0,
        "shocked" => 6.0,
        "serious" => 5.0,
        _ => 7.0,
    }
}

fn count_nonempty_lines(path: &Path) -> u32 {
    let Ok(file) = File::open(path) else { return 0 };
    BufReader::new(file)
        .lines()
        .map_while(Result::ok)
        .filter(|l| !l.trim().is_empty())
        .count() as u32
}

fn voice_tier(seconds: f32) -> &'static str {
    if seconds < 300.0 {
        "< 5m: Too short to train — collect 5:00+ to unlock voice cloning"
    } else if seconds < 1100.0 {
        "5m+: Trainable baseline — captures tone with narrower mood range"
    } else if seconds < 2200.0 {
        "18m+ (Part 1): Solid clone — natural cadence and everyday speech"
    } else if seconds < 3300.0 {
        "37m+ (Part 2): Expressive range — handles hype, laughs, and annoyed shifts"
    } else {
        "55m+: Full target — rich prosody across all 7 moods"
    }
}

fn reaction_tier(examples: u32, target: u32) -> &'static str {
    if examples < OWN_STYLE_MIN {
        "< 6: Uses starter prompts — reach 6 to use only your style"
    } else if examples < (target / 2).max(OWN_STYLE_MIN + 1) {
        "6+: Own-style active — skips starter lines, low variety so far"
    } else if examples < target {
        "50%+: Consistent phrasing with growing variety"
    } else {
        "100%: Goal met — rich variety without repeating comebacks"
    }
}

fn comment_pair_tier(pairs: u32) -> &'static str {
    if pairs < OWN_STYLE_MIN {
        "< 6: Falls back to starter prompts — collect 6+ chat Q&A pairs"
    } else if pairs < 25 {
        "6+: Own replies unlocked — few-shot works on basic chat"
    } else if pairs < 75 {
        "25+: Good conversational flow — matches teasing & slang"
    } else if pairs < COMMENT_PAIR_GOAL {
        "75+: Strong few-shot retrieval across diverse topics"
    } else {
        "150+: LoRA fine-tune ready — natural speaking style without crutches"
    }
}

fn gift_pair_tier(pairs: u32) -> &'static str {
    if pairs < OWN_STYLE_MIN {
        "< 6: Generic gift thanks — collect 6+ real gift responses"
    } else if pairs < 15 {
        "6+: Own thank-yous unlocked — authentic reactions to gifts"
    } else if pairs < GIFT_PAIR_GOAL {
        "15+: Good tier scaling — adapts energy from roses to big drops"
    } else {
        "40+: Full variety — rare repetition during fast gift streaks"
    }
}

fn picker_tier(picks: u32) -> &'static str {
    if picks < 20 {
        "< 20: Default heuristics — judge 20+ comments to teach your taste"
    } else if picks < 75 {
        "20+: Early taste — starts spotting topics and viewers you answer"
    } else if picks < PICKS {
        "75+: Calibrated filter — skips filler and elevates good chatters"
    } else {
        "200+: Full picker target — high precision in busy live chat"
    }
}

fn game_tier(minutes: f32) -> &'static str {
    if minutes < NEW_PLAY {
        "< 3m: RL self-play only — play 3m+ to imitate your obstacle dodging"
    } else if minutes < GAME_GOAL_MINUTES {
        "3m+: Imitation active — copies your wall, dip, and hazard spacing"
    } else if minutes < GAME_MASTERY_MINUTES {
        "10m+: Goal reached — strong dodging and event recovery"
    } else {
        "30m+: Mastery data — handles rare gift spikes and tight recoveries"
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sine_wave(rate: u32, seconds: f32, amp: f32) -> Vec<f32> {
        let n = (rate as f32 * seconds) as usize;
        (0..n).map(|i| (i as f32 * 0.04).sin() * amp).collect()
    }

    #[test]
    fn live_vad_segments_utterances_with_preroll_and_silence_gap() {
        let rate = 48_000;
        let mut vad = LiveVad::new(rate);
        let mut clips = Vec::new();
        // 0.6s silence -> 1.4s speech -> 1.4s silence -> 1.0s speech -> flush
        clips.extend(vad.push(&vec![0.0; (rate as f32 * 0.6) as usize]));
        clips.extend(vad.push(&sine_wave(rate, 1.4, 0.25)));
        clips.extend(vad.push(&vec![0.0; (rate as f32 * 1.4) as usize]));
        assert_eq!(clips.len(), 1, "expected 1 completed utterance after pause");
        assert!(clips[0].samples.len() as f32 / rate as f32 >= 1.2);
        clips.extend(vad.push(&sine_wave(rate, 1.0, 0.25)));
        if let Some(u) = vad.flush() {
            clips.push(u);
        }
        assert_eq!(clips.len(), 2, "expected second flushed utterance");
    }

    #[test]
    fn live_vad_discards_short_click_blips() {
        let rate = 48_000;
        let mut vad = LiveVad::new(rate);
        let mut clips = Vec::new();
        clips.extend(vad.push(&sine_wave(rate, 0.1, 0.4)));
        clips.extend(vad.push(&vec![0.0; (rate as f32 * 1.5) as usize]));
        assert_eq!(clips.len(), 0);
    }

    #[test]
    fn live_collection_progress_summarizes_counts_minutes_and_goal_tiers() {
        let dir = tempfile::tempdir().unwrap();
        let mut lib = Library::open(dir.path()).unwrap();
        let rate = 16_000;
        let clip = vec![0.05_f32; rate * 2];
        // Add 6 live clips to Normal chat to reach OWN = 6 cutoff, and 1 clip to Chill + Opinions.
        for idx in 0..6 {
            lib.add_line(
                &clip,
                rate as u32,
                LineInfo {
                    groups: vec![
                        mood_group_id("chill"),
                        Reaction::Normal.group_id(),
                    ],
                    passed_over: if idx == 0 { vec!["ignored filler".into()] } else { vec![] },
                    live_session: true,
                    needs_review: true,
                    ..Default::default()
                },
            )
            .unwrap();
        }
        lib.add_line(
            &clip,
            rate as u32,
            LineInfo {
                groups: vec![mood_group_id("hype"), Reaction::Opinion.group_id()],
                ..Default::default()
            },
        )
        .unwrap();

        fs::write(
            dir.path().join("live_comment_pairs.jsonl"),
            "{\"user\":\"a\",\"comment\":\"hi\",\"reply\":\"yo\"}\n{\"user\":\"b\",\"comment\":\"sup\",\"reply\":\"chillin\"}\n",
        )
        .unwrap();
        fs::write(
            dir.path().join("live_gift_pairs.jsonl"),
            "{\"user\":\"g\",\"gift\":\"Rose\",\"reply\":\"appreciate the rose\"}\n",
        )
        .unwrap();
        fs::write(
            dir.path().join("live_picks.jsonl"),
            "{\"picked\":\"hi\"}\n{\"picked\":\"sup\"}\n{\"picked\":\"yo\"}\n",
        )
        .unwrap();

        let mine = dir.path().join("games/mine");
        fs::create_dir_all(&mine).unwrap();
        fs::write(
            mine.join("strimmer-2026-01-01.json"),
            r#"{"senses":["a","b"],"hands":["x"]}"#,
        )
        .unwrap();
        // 3 senses+hands * 4 bytes = 12 bytes/step at 0.1s/step -> 2000 steps = 200s (3.33m >= NEW_PLAY 3.0m)
        fs::write(mine.join("strimmer-2026-01-01.bin"), vec![0_u8; 2000 * 12]).unwrap();
        let tab = dir.path().join("games/tabular/strimmer");
        fs::create_dir_all(&tab).unwrap();
        fs::write(tab.join("strimmer-2026-01-01.parquet"), b"PAR1").unwrap();

        let progress = LiveCollectionProgress::read(&lib);
        assert_eq!(progress.live_clips, 6);
        assert!((progress.live_seconds - 12.0).abs() < 0.2);
        assert_eq!(progress.voice_examples, 7);
        assert!((progress.voice_seconds - 14.0).abs() < 0.2);
        assert!((progress.voice_target_seconds - 55.0 * 60.0).abs() < 0.1);
        assert!(progress.voice_tier.starts_with("< 5m"));

        assert_eq!(progress.reaction_own_unlocked, 1);
        let normal = progress.reactions.iter().find(|r| r.name == "Normal chat").unwrap();
        assert_eq!(normal.examples, 6);
        assert_eq!(normal.target_examples, 120);
        assert!(normal.tier.starts_with("6+"));
        let opinion = progress.reactions.iter().find(|r| r.name == "Opinions").unwrap();
        assert_eq!(opinion.examples, 1);
        assert!(opinion.tier.starts_with("< 6"));

        assert_eq!(progress.chat_gift_sections[0].examples, 2);
        assert_eq!(progress.chat_gift_sections[1].examples, 1);
        assert_eq!(progress.chat_gift_sections[2].examples, 3);
        assert_eq!(progress.games.len(), 2);
        assert_eq!(progress.games[0].name, "Strimmer");
        assert_eq!(progress.games[0].sessions, 1);
        assert!(progress.games[0].minutes >= NEW_PLAY);
        assert!(progress.games[0].tier.starts_with("3m+"));
        assert_eq!(progress.games[1].name, "Leaf Blower");
        assert_eq!(progress.games[1].sessions, 0);
        assert_eq!(progress.tabular_files, 1);
    }
}
