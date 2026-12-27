//! The camera, with made-up pictures and sound. The real webcam is never opened here.
use hub::camera::*;
use std::path::Path;
use std::process::Command;
use std::time::{Duration, Instant};

const DEVICES: &str = r#"[in#0 @ 000001d526eb3a00] "EMEET STUDIO Virtual Camera" (video)
[in#0 @ 000001d526eb3a00]   Alternative name "@device_sw_{860BB310}\{4A197D07}"
[in#0 @ 000001d526eb3a00] "EMEET PIXY" (video)
[in#0 @ 000001d526eb3a00]   Alternative name "@device_pnp_\\?\usb#vid_328f&pid_00c0#{65e8773d}\global"
I2026-12-27 08:09:33.441061 ( 4724) [INFO] [VCAMDS] ffmpeg.exe
[in#0 @ 000001d526eb3a00] "OBS Virtual Camera" (none)
[in#0 @ 000001d526eb3a00]   Alternative name "@device_sw_{860BB310}\{A3FCE0F5}"
[in#0 @ 000001d526eb3a00] "Microphone (HyperX Cloud III)" (audio)
[in#0 @ 000001d526eb3a00]   Alternative name "@device_cm_{33D9A762}\wave_{078250E4}"
Error opening input file dummy."#;

const OPTIONS: &str = "[in#0 @ 0]   pixel_format=yuyv422  min s=640x360 fps=30 max s=640x360 fps=30
[in#0 @ 0]   vcodec=mjpeg  min s=1920x1080 fps=30 max s=1920x1080 fps=60.0002 (pc, bt470bg/bt709/unknown, center)
[in#0 @ 0]   vcodec=mjpeg  min s=2560x1440 fps=30 max s=2560x1440 fps=30 (pc, bt470bg/bt709/unknown, center)
[in#0 @ 0]   vcodec=mjpeg  min s=3840x2160 fps=30 max s=3840x2160 fps=30
[in#0 @ 0]   vcodec=mjpeg  min s=2048x1536 fps=30 max s=2048x1536 fps=30";

fn made_up() -> Vec<String> {
    ["-re", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30[out0];sine=frequency=440:sample_rate=48000[out1]"].map(String::from).into()
}

fn wait(camera: &Camera) {
    let end = Instant::now() + Duration::from_secs(15);
    while camera.rolling() == Rolling::Starting && Instant::now() < end {
        std::thread::sleep(Duration::from_millis(20));
    }
}

fn probe(file: &Path, what: &str) -> String {
    let out = Command::new("ffprobe").args(["-v", "error", "-show_entries", what, "-of", "csv=p=0"]).arg(file).output().unwrap();
    String::from_utf8(out.stdout).unwrap()
}

#[test]
fn webcams_and_their_best_size_are_read_from_the_list() {
    let found = parse_webcams(DEVICES);
    assert_eq!(found.iter().map(|c| (c.name.as_str(), c.looks_processed())).collect::<Vec<_>>(),
        [("EMEET STUDIO Virtual Camera", true), ("EMEET PIXY", false)]);
    assert_eq!(found[1].id, r"@device_pnp_\\?\usb#vid_328f&pid_00c0#{65e8773d}\global");
    assert_eq!(best_size(OPTIONS), Some([2560, 1440]));
    assert_eq!(best_size("nothing useful"), None);
    assert_eq!(microphone("wasapi:{0.0.1.00000000}.{078250e4-8e9a}").unwrap(),
        r"@device_cm_{33D9A762-90C8-11D0-BD43-00A0C911CE86}\wave_{078250E4-8E9A}");
}

#[test]
fn a_recording_has_picture_and_sound_and_a_preview() {
    let dir = tempfile::tempdir().unwrap();
    let file = dir.path().join("s.mkv");
    let camera = Camera::start(&made_up(), Some(&file)).unwrap();
    wait(&camera);
    assert_eq!(camera.rolling(), Rolling::Yes);
    std::thread::sleep(Duration::from_secs(2));
    let (number, pixels) = camera.picture().unwrap();
    assert!(number > 10, "{number}");
    assert_eq!(pixels.len(), PREVIEW[0] * PREVIEW[1] * 4);
    assert_eq!((camera.file().as_deref(), camera.lost()), (Some("s.mkv"), 0));
    Box::new(camera).stop().unwrap();
    let kinds = probe(&file, "stream=codec_name,width,color_space");
    assert!(kinds.contains("h264,1280,bt709") && kinds.contains("pcm_s16le"), "{kinds}");
    let seconds: f32 = probe(&file, "format=duration").trim().parse().unwrap();
    assert!(seconds > 1.8, "{seconds}");
}

#[test]
fn looking_only_writes_nothing() {
    let dir = tempfile::tempdir().unwrap();
    let camera = Camera::start(&made_up(), None).unwrap();
    wait(&camera);
    assert_eq!((camera.rolling(), camera.file()), (Rolling::Yes, None));
    drop(camera);
    assert_eq!(std::fs::read_dir(dir.path()).unwrap().count(), 0);
}

#[test]
fn a_camera_that_does_not_open_says_why() {
    let camera = Camera::start(&["-f", "lavfi", "-i", "nonsense"].map(String::from), None).unwrap();
    let end = Instant::now() + Duration::from_secs(15);
    while !matches!(camera.rolling(), Rolling::No(_)) && Instant::now() < end {
        std::thread::sleep(Duration::from_millis(20));
    }
    assert!(matches!(camera.rolling(), Rolling::No(why) if why.starts_with("The camera stopped.")));
    let said = |t: &str| why(&[t.to_owned()]);
    assert!(said("[dshow] Could not run graph (sometimes caused by a device already in use by other application)").starts_with("Another app"));
    assert_eq!(said("Could not find video device with name [x] among source devices of type video."), "The camera is not connected.");
}

/// Run by the test below in a process of its own, which then dies without tidying up.
#[test]
#[ignore]
fn dies_while_filming() {
    let Ok(file) = std::env::var("HUB_TEST_FILM") else { return };
    let camera = Camera::start(&made_up(), Some(Path::new(&file))).unwrap();
    wait(&camera);
    std::thread::sleep(Duration::from_secs(1));
    std::process::abort();
}

#[test]
fn a_crash_of_the_hub_turns_the_camera_off_and_keeps_the_video() {
    let dir = tempfile::tempdir().unwrap();
    let file = dir.path().join("s.mkv");
    let gone = Command::new(std::env::current_exe().unwrap()).args(["--ignored", "--exact", "dies_while_filming"]).env("HUB_TEST_FILM", &file).output().unwrap();
    assert!(!gone.status.success());
    std::thread::sleep(Duration::from_millis(700));
    // Only possible once ffmpeg has let go of it.
    let kept = dir.path().join("kept.mkv");
    std::fs::rename(&file, &kept).expect("ffmpeg is still running");
    assert!(probe(&kept, "stream=codec_name").contains("h264"));
}
