use hub::audio::{LEAD_IN_SECONDS, Mic, TakeBuffer, to_mono};
use hub::quality::check;

const RATE: u32 = 48_000;

/// Bursts of tone with near-silent gaps, roughly how speech looks to a level meter.
fn speech(seconds: f32, loudness: f32, noise: f32) -> Vec<f32> {
    let mut seed = 1u32;
    (0..(RATE as f32 * seconds) as usize)
        .map(|i| {
            seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
            let hiss = (seed as f32 / u32::MAX as f32 * 2.0 - 1.0) * noise;
            let talking = i % 24_000 < 18_000;
            hiss + if talking { (i as f32 * 0.05).sin() * loudness } else { 0.0 }
        })
        .collect()
}

fn warned(samples: &[f32], whispering: bool, word: &str) -> bool {
    check(samples, RATE, whispering).warnings.iter().any(|w| w.contains(word))
}

#[test]
fn a_clean_recording_has_no_warnings() {
    assert_eq!(check(&speech(4.0, 0.3, 0.0005), RATE, false).warnings, Vec::<String>::new());
}

#[test]
fn each_problem_is_named() {
    let loud: Vec<f32> = speech(4.0, 1.6, 0.0005).iter().map(|s| s.clamp(-1.0, 1.0)).collect();
    assert!(warned(&loud, false, "Too loud"));
    assert!(warned(&speech(4.0, 0.01, 0.0001), false, "Too quiet"));
    assert!(warned(&speech(4.0, 0.3, 0.03), false, "Background noise"));
    assert!(warned(&speech(0.5, 0.3, 0.0005), false, "Very short"));
    assert!(warned(&speech(26.0, 0.3, 0.0005), false, "25 seconds"));
    assert!(warned(&[], false, "Very short"));
}

#[test]
fn a_whisper_is_allowed_to_be_quiet() {
    let soft = speech(4.0, 0.01, 0.0001);
    assert!(!warned(&soft, true, "Too quiet"));
}

#[test]
fn a_take_includes_the_moment_before_the_key_was_pressed() {
    let mut b = TakeBuffer::new(1000);
    b.push(&vec![0.1; 5000]);
    b.push(&vec![0.2; 100]);
    b.begin();
    b.push(&vec![0.3; 500]);
    let take = b.end().unwrap();
    let lead = (1000.0 * LEAD_IN_SECONDS) as usize;
    assert_eq!(take.len(), lead + 500);
    assert_eq!((take[0], take[lead - 1], take[lead]), (0.1, 0.2, 0.3));
    assert!(b.end().is_none());
    assert!(b.take_len().is_none());
}

#[test]
fn stereo_becomes_mono() {
    assert_eq!(to_mono(&[0.2, 0.4, -1.0, 1.0], 2), vec![0.3, 0.0]);
    assert_eq!(to_mono(&[0.2, 0.4], 1), vec![0.2, 0.4]);
}

#[test]
fn software_microphones_are_spotted() {
    let mic = |name: &str| Mic { id: String::new(), name: name.into(), is_default: false };
    assert!(!mic("Microphone (HyperX Cloud III)").looks_processed());
    assert!(mic("Microphone (NVIDIA Broadcast)").looks_processed());
    assert!(mic("NGENUITY - Stream (HyperX Virtual Audio Device)").looks_processed());
}
