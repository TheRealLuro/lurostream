use hub::audio::Speaker;
use hub::voice::{Event, Voice, trained};
use std::process::Command;
use std::time::{Duration, Instant};

/// Collects events until `enough` says so.
fn wait(v: &mut Voice, limit: u64, enough: impl Fn(&Event) -> bool) -> Vec<Event> {
    let start = Instant::now();
    let mut all = Vec::new();
    while start.elapsed() < Duration::from_secs(limit) {
        all.extend(v.poll());
        if all.last().is_some_and(&enough) {
            break;
        }
        std::thread::sleep(Duration::from_millis(5));
    }
    all
}

fn python(code: &str) -> Command {
    let mut c = Command::new("python");
    c.args(["-I", "-c", code]);
    c
}

#[test]
fn sound_arrives_in_order_and_failures_name_their_line() {
    let dir = tempfile::tempdir().unwrap();
    let code = "import sys,json,base64\np=lambda **k: print(json.dumps(k),flush=True)\np(ready=True)\nprint('noise',flush=True)\nfor l in sys.stdin:\n r=json.loads(l)\n if r['mood']=='bad': p(id=r['id'],error='no such mood')\n else:\n  p(id=r['id'],rate=24000,pcm=base64.b64encode(bytes([0,64,0,192])).decode())\n  p(id=r['id'],done=True,first=0.5,seconds=2)";
    let mut v = Voice::start_with(python(code), dir.path().join("log")).unwrap();
    v.say(1, "hi", "hype", "fast").unwrap();
    v.say(2, "hi", "bad", "fast").unwrap();
    let got = wait(&mut v, 20, |e| matches!(e, Event::Failed { .. }));
    assert_eq!(got, vec![
        Event::Ready,
        Event::Sound { id: 1, rate: 24000, samples: vec![0.5, -0.5] },
        Event::Done { id: 1, first: 0.5, seconds: 2.0 },
        Event::Failed { id: 2, why: "no such mood".into() },
    ]);
    assert!(v.ready);
}

#[test]
fn a_crash_is_reported_with_its_reason() {
    let dir = tempfile::tempdir().unwrap();
    let mut v = Voice::start_with(python("raise SystemExit('out of graphics memory')"), dir.path().join("log")).unwrap();
    assert_eq!(wait(&mut v, 20, |_| true), vec![Event::Crashed("out of graphics memory".into())]);
}

#[test]
fn only_the_playing_end_of_the_cable_counts() {
    let is = |name: &str| Speaker { id: String::new(), name: name.into(), is_default: false }.is_cable();
    assert!(is("CABLE Input (VB-Audio Virtual Cable)") && is("CABLE Input"));
    assert!(!is("Headphones (HyperX Cloud III)") && !is("Speakers (Steam Streaming Microphone)"));
}

fn on_the_card() -> i32 {
    let out = Command::new("nvidia-smi").args(["--query-gpu=memory.used", "--format=csv,noheader,nounits"]).output().unwrap();
    String::from_utf8_lossy(&out.stdout).trim().parse().unwrap()
}

#[test]
fn trained_voices_are_listed_newest_first() {
    let dir = tempfile::tempdir().unwrap();
    assert!(trained(dir.path()).is_empty());
    let voices = dir.path().join("voices");
    std::fs::create_dir_all(voices.join("try1")).unwrap();
    for (name, age) in [("old.gguf", 60), ("new.gguf", 0), ("notes.txt", 0)] {
        let file = std::fs::File::create(voices.join(name)).unwrap();
        file.set_modified(std::time::SystemTime::now() - Duration::from_secs(age)).unwrap();
    }
    assert_eq!(trained(dir.path()), [voices.join("new.gguf"), voices.join("old.gguf")]);
}

/// The real voice on the graphics card: cargo test --test voice -- --ignored --nocapture
#[test]
#[ignore]
fn the_real_voice_speaks_stops_and_leaves_the_card() {
    let dir = tempfile::tempdir().unwrap();
    let before = on_the_card();
    let mine = trained(std::path::Path::new("../data"));
    println!("voice: {:?}", mine.first());
    let mut v = Voice::start(dir.path().join("log"), mine.first().map(|p| p.as_path())).unwrap();
    assert_eq!(wait(&mut v, 240, |_| true), vec![Event::Ready]);
    let during = on_the_card();
    v.say(1, "No way! A galaxy? You are insane!", "hype", "fast").unwrap();
    let got = wait(&mut v, 30, |e| matches!(e, Event::Done { .. } | Event::Failed { .. }));
    let Some(Event::Done { first, seconds, .. }) = got.last() else { panic!("{:?}", got.last()) };
    let loudest = got.iter().filter_map(|e| if let Event::Sound { samples, .. } = e { Some(samples) } else { None })
        .flatten().fold(0f32, |a, s| a.max(s.abs()));
    println!("first sound {first} s, {seconds} s long, loudest {loudest:.2}, {} MiB", during - before);
    assert!(*seconds > 1.0 && *seconds < 15.0 && loudest > 0.05);

    v.say(2, &"This is a very long story that nobody asked for. ".repeat(8), "chill", "fast").unwrap();
    v.say(3, "This one is waiting.", "chill", "fast").unwrap();
    wait(&mut v, 10, |e| matches!(e, Event::Sound { .. }));
    let asked = Instant::now();
    v.stop().unwrap();
    wait(&mut v, 10, |e| matches!(e, Event::Done { .. }));
    println!("stopped after {:?}", asked.elapsed());
    assert!(asked.elapsed() < Duration::from_secs(1));
    assert!(wait(&mut v, 2, |_| true).is_empty(), "the waiting line was dropped too");

    drop(v);
    std::thread::sleep(Duration::from_secs(2));
    println!("left on the card: {} MiB", on_the_card() - before);
    assert!(on_the_card() - before < 400);
}
