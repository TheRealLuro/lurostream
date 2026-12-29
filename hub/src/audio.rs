//! Microphone recording and playback. Nothing here changes the sound.
use crate::library::{to_24_bit, wav_spec};
use anyhow::{Context, Result, anyhow};
use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use cpal::{FromSample, SampleFormat, SizedSample};
use std::collections::VecDeque;
use std::fs::File;
use std::io::BufWriter;
use std::path::Path;
use std::sync::atomic::{AtomicU32, AtomicU64, Ordering};
use std::sync::mpsc::{Receiver, Sender, channel};
use std::sync::{Arc, Mutex};
use std::thread::JoinHandle;

/// Kept from before the start key, so the first word is never cut off.
pub const LEAD_IN_SECONDS: f32 = 0.3;
const WANTED_RATE: u32 = 48_000;

#[derive(Clone, Debug, PartialEq)]
pub struct Mic {
    pub id: String,
    pub name: String,
    pub is_default: bool,
}

impl Mic {
    /// True for software microphones, which usually change the sound.
    pub fn looks_processed(&self) -> bool {
        let name = self.name.to_lowercase();
        ["nvidia broadcast", "virtual", "ngenuity", "steam streaming", "krisp", "voicemeeter", "vb-audio", "cable output"]
            .iter()
            .any(|w| name.contains(w))
    }
}

/// Real microphones first, then the Windows default, then by name.
pub fn mics() -> Result<Vec<Mic>> {
    let host = cpal::default_host();
    let default = host.default_input_device().and_then(|d| d.id().ok()).map(|id| id.to_string());
    let mut out: Vec<Mic> = host
        .input_devices()
        .context("Windows did not list any microphones")?
        .filter_map(|d| {
            let id = d.id().ok()?.to_string();
            let name = d.description().ok()?.name().to_owned();
            Some(Mic { is_default: Some(&id) == default.as_ref(), id, name })
        })
        .collect();
    out.sort_by_key(|m| (m.looks_processed(), !m.is_default, m.name.clone()));
    Ok(out)
}

/// Remembers the last moments of sound, and a whole take while one is running.
pub struct TakeBuffer {
    lead_in: VecDeque<f32>,
    lead_in_len: usize,
    take: Option<Vec<f32>>,
}

impl TakeBuffer {
    pub fn new(sample_rate: u32) -> Self {
        let lead_in_len = (sample_rate as f32 * LEAD_IN_SECONDS) as usize;
        Self { lead_in: VecDeque::with_capacity(lead_in_len), lead_in_len, take: None }
    }

    pub fn push(&mut self, samples: &[f32]) {
        if let Some(take) = &mut self.take {
            take.extend_from_slice(samples);
        }
        self.lead_in.extend(samples);
        let extra = self.lead_in.len().saturating_sub(self.lead_in_len);
        self.lead_in.drain(..extra);
    }

    pub fn begin(&mut self) {
        self.take = Some(self.lead_in.iter().copied().collect());
    }

    pub fn end(&mut self) -> Option<Vec<f32>> {
        self.take.take()
    }

    pub fn take_len(&self) -> Option<usize> {
        self.take.as_ref().map(Vec::len)
    }
}

pub fn to_mono(data: &[f32], channels: usize) -> Vec<f32> {
    match channels {
        0 | 1 => data.to_vec(),
        n => data.chunks_exact(n).map(|f| f.iter().sum::<f32>() / n as f32).collect(),
    }
}

/// Optional callback receiving raw unmixed mono mic frames as they are recorded.
pub type AudioTap = Box<dyn FnMut(&[f32], u32) + Send>;

/// Records the whole session to one file while also cutting out single takes.
pub struct Recorder {
    stream: Option<cpal::Stream>,
    writer: Option<JoinHandle<Result<()>>>,
    buffer: Arc<Mutex<TakeBuffer>>,
    level: Arc<AtomicU32>,
    received: Arc<AtomicU64>,
    error: Arc<Mutex<Option<String>>>,
    pub sample_rate: u32,
}

impl Recorder {
    /// `session_file` is None when only the level is needed: then nothing is written to disk.
    pub fn start(mic_id: &str, session_file: Option<&Path>) -> Result<Self> {
        Self::start_with_tap(mic_id, session_file, None)
    }

    /// Starts recording raw mono audio to `session_file`, optionally forwarding copies of each clean chunk to `tap`.
    pub fn start_with_tap(mic_id: &str, session_file: Option<&Path>, tap: Option<AudioTap>) -> Result<Self> {
        let host = cpal::default_host();
        let id = mic_id.parse().map_err(|_| anyhow!("That microphone is no longer known to Windows"))?;
        let device = host.device_by_id(&id).context("That microphone is not connected")?;
        let config = best_config(&device)?;
        let (sample_rate, channels, format) =
            (config.sample_rate(), config.channels() as usize, config.sample_format());

        let (tx, rx) = channel::<Vec<f32>>();
        let buffer = Arc::new(Mutex::new(TakeBuffer::new(sample_rate)));
        let level = Arc::new(AtomicU32::new(0));
        let received = Arc::new(AtomicU64::new(0));
        let error = Arc::new(Mutex::new(None));

        let stream_config = config.config();
        let stream = match format {
            SampleFormat::F32 => open::<f32>(&device, stream_config, channels, tx, &error),
            SampleFormat::I16 => open::<i16>(&device, stream_config, channels, tx, &error),
            SampleFormat::I24 => open::<cpal::I24>(&device, stream_config, channels, tx, &error),
            SampleFormat::I32 => open::<i32>(&device, stream_config, channels, tx, &error),
            other => Err(anyhow!("This microphone uses a sound format the hub cannot read ({other})")),
        }?;

        let wav = match session_file {
            Some(path) => Some(hound::WavWriter::create(path, wav_spec(sample_rate))?),
            None => None,
        };
        let writer = {
            let (buffer, level, received) = (buffer.clone(), level.clone(), received.clone());
            std::thread::spawn(move || write_loop(rx, wav, buffer, level, received, sample_rate, tap))
        };
        stream.play().context("Windows would not start the microphone")?;
        Ok(Self { stream: Some(stream), writer: Some(writer), buffer, level, received, error, sample_rate })
    }

    /// Loudest sample of the most recent moment, 0 to 1.
    pub fn level(&self) -> f32 {
        f32::from_bits(self.level.load(Ordering::Relaxed))
    }

    pub fn seconds(&self) -> f32 {
        self.received.load(Ordering::Relaxed) as f32 / self.sample_rate as f32
    }

    pub fn error(&self) -> Option<String> {
        self.error.lock().unwrap().clone()
    }

    pub fn begin_take(&self) {
        self.buffer.lock().unwrap().begin();
    }

    pub fn end_take(&self) -> Option<Vec<f32>> {
        self.buffer.lock().unwrap().end()
    }

    pub fn take_seconds(&self) -> Option<f32> {
        let len = self.buffer.lock().unwrap().take_len()?;
        Some(len as f32 / self.sample_rate as f32)
    }

    /// Stops the mic and finishes the session file.
    pub fn stop(mut self) -> Result<()> {
        self.close()
    }

    fn close(&mut self) -> Result<()> {
        // Dropping the stream drops the sender, which ends the writer thread.
        self.stream.take();
        match self.writer.take() {
            Some(w) => w.join().map_err(|_| anyhow!("The recording thread crashed"))?,
            None => Ok(()),
        }
    }
}

impl Drop for Recorder {
    fn drop(&mut self) {
        let _ = self.close();
    }
}

fn best_config(device: &cpal::Device) -> Result<cpal::SupportedStreamConfig> {
    let default = device.default_input_config().context("This microphone is not available")?;
    if default.sample_rate() == WANTED_RATE {
        return Ok(default);
    }
    let wanted = device.supported_input_configs().ok().and_then(|mut all| {
        all.find(|c| {
            c.sample_format() == default.sample_format()
                && (c.min_sample_rate()..=c.max_sample_rate()).contains(&WANTED_RATE)
        })
    });
    Ok(wanted.map_or(default, |c| c.with_sample_rate(WANTED_RATE)))
}

fn open<T>(
    device: &cpal::Device,
    config: cpal::StreamConfig,
    channels: usize,
    tx: Sender<Vec<f32>>,
    error: &Arc<Mutex<Option<String>>>,
) -> Result<cpal::Stream>
where
    T: SizedSample + Send + 'static,
    f32: FromSample<T>,
{
    let error = error.clone();
    device
        .build_input_stream(
            config,
            move |data: &[T], _: &cpal::InputCallbackInfo| {
                let floats: Vec<f32> = data.iter().map(|s| f32::from_sample_(*s)).collect();
                let _ = tx.send(to_mono(&floats, channels));
            },
            move |e: cpal::Error| match e.kind() {
                // These recover on their own.
                cpal::ErrorKind::Xrun | cpal::ErrorKind::RealtimeDenied => {}
                _ => *error.lock().unwrap() = Some(format!("The microphone stopped: {e}")),
            },
            None,
        )
        .context("Could not open the microphone. Check Windows microphone privacy settings.")
}

fn write_loop(
    rx: Receiver<Vec<f32>>,
    mut wav: Option<hound::WavWriter<BufWriter<File>>>,
    buffer: Arc<Mutex<TakeBuffer>>,
    level: Arc<AtomicU32>,
    received: Arc<AtomicU64>,
    sample_rate: u32,
    mut tap: Option<AudioTap>,
) -> Result<()> {
    let mut since_flush = 0;
    for chunk in rx {
        buffer.lock().unwrap().push(&chunk);
        let peak = chunk.iter().fold(0.0f32, |m, s| m.max(s.abs()));
        level.store(peak.to_bits(), Ordering::Relaxed);
        received.fetch_add(chunk.len() as u64, Ordering::Relaxed);
        if let Some(w) = &mut wav {
            for s in &chunk {
                w.write_sample(to_24_bit(*s))?;
            }
            // Keeps the file playable up to the last few seconds if the PC loses power.
            since_flush += chunk.len();
            if since_flush > 5 * WANTED_RATE as usize {
                w.flush()?;
                since_flush = 0;
            }
        }
        if let Some(cb) = tap.as_mut() {
            cb(&chunk, sample_rate);
        }
    }
    if let Some(w) = wav {
        w.finalize()?;
    }
    Ok(())
}

/// Plays one clip at a time.
#[derive(Default)]
pub struct Player {
    output: Option<rodio::MixerDeviceSink>,
    current: Option<rodio::Player>,
}

impl Player {
    pub fn play(&mut self, path: &Path) -> Result<()> {
        self.stop();
        if self.output.is_none() {
            let mut sink = rodio::DeviceSinkBuilder::open_default_sink().context("No speakers or headphones found")?;
            sink.log_on_drop(false);
            self.output = Some(sink);
        }
        let player = rodio::Player::connect_new(self.output.as_ref().unwrap().mixer());
        player.append(rodio::Decoder::try_from(File::open(path)?)?);
        self.current = Some(player);
        Ok(())
    }

    pub fn stop(&mut self) {
        if let Some(p) = self.current.take() {
            p.stop();
        }
    }

    pub fn is_playing(&self) -> bool {
        self.current.as_ref().is_some_and(|p| !p.empty())
    }
}

/// Something Windows can play sound to.
#[derive(Clone, Debug, PartialEq)]
pub struct Speaker {
    pub id: String,
    pub name: String,
    pub is_default: bool,
}

impl Speaker {
    /// The playing end of VB-CABLE. What goes in here comes out of the "CABLE Output" microphone.
    pub fn is_cable(&self) -> bool {
        self.name.to_lowercase().starts_with("cable input")
    }
}

pub fn speakers() -> Result<Vec<Speaker>> {
    let host = cpal::default_host();
    let default = host.default_output_device().and_then(|d| d.id().ok()).map(|id| id.to_string());
    Ok(host
        .output_devices()
        .context("Windows did not list any speakers")?
        .filter_map(|d| {
            let id = d.id().ok()?.to_string();
            let name = d.description().ok()?.name().to_owned();
            Some(Speaker { is_default: Some(&id) == default.as_ref(), id, name })
        })
        .collect())
}

/// Plays sound that arrives in pieces, one after another without gaps.
pub struct VoiceOut {
    sink: rodio::MixerDeviceSink,
    queue: rodio::Player,
}

impl VoiceOut {
    pub fn open(speaker_id: &str) -> Result<Self> {
        let id = speaker_id.parse().map_err(|_| anyhow!("That output is no longer known to Windows"))?;
        let device = cpal::default_host().device_by_id(&id).context("That output is not connected")?;
        let mut sink = rodio::DeviceSinkBuilder::from_device(device)?.open_stream().context("Windows would not open that output")?;
        sink.log_on_drop(false);
        let queue = rodio::Player::connect_new(sink.mixer());
        Ok(Self { sink, queue })
    }

    pub fn play(&mut self, rate: u32, samples: &[f32]) {
        let (Some(one), Some(rate)) = (std::num::NonZero::new(1), std::num::NonZero::new(rate)) else { return };
        self.queue.append(rodio::buffer::SamplesBuffer::new(one, rate, samples.to_vec()));
    }

    /// Streams low-latency mic chunks, trimming excess queued buffers so latency stays small.
    pub fn play_live(&mut self, rate: u32, samples: &[f32]) {
        if self.queue.len() > 6 {
            self.stop();
        }
        self.play(rate, samples);
    }

    pub fn queue_len(&self) -> usize {
        self.queue.len()
    }

    /// Silence at once. The next piece starts a new queue.
    pub fn stop(&mut self) {
        self.queue.stop();
        self.queue = rodio::Player::connect_new(self.sink.mixer());
    }
}
