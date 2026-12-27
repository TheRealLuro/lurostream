//! Checks a recording for problems that would hurt training. The limits are starting estimates.

pub const MIN_SECONDS: f32 = 1.0;
pub const MAX_SECONDS: f32 = 25.0;
const CLIP_LEVEL: f32 = 0.99;
const QUIET_DB: f32 = -36.0;
const QUIET_WHISPER_DB: f32 = -50.0;
const NOISE_DB: f32 = -50.0;

#[derive(Clone, Debug, PartialEq)]
pub struct Report {
    pub seconds: f32,
    pub peak_db: f32,
    /// Loudness of the louder parts, so pauses do not drag it down.
    pub speech_db: f32,
    /// Loudness of the quietest parts: what the room sounds like between words.
    pub noise_db: f32,
    pub warnings: Vec<String>,
}

pub fn db(level: f32) -> f32 {
    20.0 * level.max(1e-5).log10()
}

pub fn check(samples: &[f32], sample_rate: u32, whispering: bool) -> Report {
    let seconds = samples.len() as f32 / sample_rate.max(1) as f32;
    let peak = samples.iter().fold(0.0f32, |m, s| m.max(s.abs()));
    let frame = (sample_rate as usize / 50).max(1);
    let mut loudness: Vec<f32> = samples
        .chunks(frame)
        .filter(|c| c.len() == frame)
        .map(|c| db((c.iter().map(|s| s * s).sum::<f32>() / c.len() as f32).sqrt()))
        .collect();
    loudness.sort_by(f32::total_cmp);
    let at = |share: f32| {
        loudness.get(((loudness.len() as f32 - 1.0) * share).max(0.0) as usize).copied().unwrap_or(-100.0)
    };
    let (speech_db, noise_db) = (at(0.9), at(0.05));

    let mut warnings = Vec::new();
    if samples.iter().filter(|s| s.abs() >= CLIP_LEVEL).count() >= 3 {
        warnings.push("Too loud: it distorts. Move back or turn the mic down.".to_owned());
    }
    if speech_db < if whispering { QUIET_WHISPER_DB } else { QUIET_DB } {
        warnings.push("Too quiet. Move closer or turn the mic up.".to_owned());
    } else if noise_db > NOISE_DB {
        warnings.push("Background noise between words.".to_owned());
    }
    if seconds < MIN_SECONDS {
        warnings.push("Very short.".to_owned());
    } else if seconds > MAX_SECONDS {
        warnings.push("Longer than 25 seconds. It will be split up.".to_owned());
    }
    Report { seconds, peak_db: db(peak), speech_db, noise_db, warnings }
}
