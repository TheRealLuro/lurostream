use hub::train::{Beside, Comparison, End, Training, next_name};
use std::path::Path;
use std::process::Command;
use std::time::{Duration, Instant};

fn python(code: &str) -> Command {
    let mut c = Command::new("python");
    c.args(["-I", "-c", code]);
    c
}

fn wait(t: &mut Training) -> End {
    let start = Instant::now();
    while start.elapsed() < Duration::from_secs(20) {
        if let Some(end) = t.poll() {
            return end;
        }
        std::thread::sleep(Duration::from_millis(5));
    }
    panic!("never ended");
}

#[test]
fn progress_arrives_and_the_end_is_known() {
    let dir = tempfile::tempdir().unwrap();
    let code = "print('noise');print('{\"share\":0.4,\"doing\":\"Learning\",\"left\":90}');print('{\"done\":true}')";
    let mut t = Training::start_with(python(code), "My voice 2", dir.path().join("log")).unwrap();
    assert_eq!(wait(&mut t), End::Done);
    assert_eq!((t.now.share, t.now.doing.as_str(), t.now.left), (0.4, "Learning", Some(90.0)));

    let mut t = Training::start_with(python("raise SystemExit('CUDA out of memory')"), "My voice 2", dir.path().join("log")).unwrap();
    assert_eq!(wait(&mut t), End::Failed("CUDA out of memory".into()));
}

#[test]
fn stopping_ends_the_work_too() {
    let dir = tempfile::tempdir().unwrap();
    let file = dir.path().join("alive");
    // Like uv, the worker starts the real work as a process of its own.
    let work = format!("import time\nwhile True:\n open(r'{}','a').write('x'); time.sleep(0.05)", file.display());
    let mut c = Command::new("python");
    c.args(["-I", "-c", "import subprocess,sys; subprocess.run([sys.executable,'-I','-c',sys.argv[1]])", &work]);
    let t = Training::start_with(c, "x", dir.path().join("log")).unwrap();
    let start = Instant::now();
    while !file.exists() && start.elapsed() < Duration::from_secs(20) {
        std::thread::sleep(Duration::from_millis(20));
    }
    drop(t);
    let size = |p: &Path| p.metadata().unwrap().len();
    let before = size(&file);
    std::thread::sleep(Duration::from_millis(400));
    assert_eq!(size(&file), before);
}

#[test]
fn new_voices_count_up() {
    let dir = tempfile::tempdir().unwrap();
    assert_eq!(next_name(dir.path()), "My voice 1");
    std::fs::create_dir_all(dir.path().join("voices/made")).unwrap();
    for name in ["My voice 1A", "My voice 1B", "My voice 12", "Loud me"] {
        std::fs::write(dir.path().join(format!("voices/{name}.gguf")), "x").unwrap();
    }
    assert_eq!(next_name(dir.path()), "My voice 13");
}

#[test]
fn the_newest_comparison_is_used_and_its_order_is_mixed_but_steady() {
    let dir = tempfile::tempdir().unwrap();
    assert!(Comparison::latest(dir.path()).is_none());
    for (name, age) in [("My voice 2", 0), ("My voice 1", 60)] {
        let at = dir.path().join("voices/made").join(name);
        std::fs::create_dir_all(&at).unwrap();
        let lines: Vec<_> = (0..40).map(|i| serde_json::json!({ "mood": "chill", "text": format!("Line number {i}"), "real": null,
            "takes": { "a": "listen/a/1.wav", "b": "listen/b/1.wav" } })).collect();
        let json = serde_json::json!({ "voices": { "a": { "all": 0.95 }, "b": {} }, "lines": lines });
        let file = std::fs::File::create(at.join("compare.json")).unwrap();
        serde_json::to_writer(&file, &json).unwrap();
        file.set_modified(std::time::SystemTime::now() - Duration::from_secs(age)).unwrap();
    }
    let c = Comparison::latest(dir.path()).unwrap();
    assert!(c.dir.ends_with("My voice 2") && c.voices["a"]["all"] == 0.95 && c.lines.len() == 40);
    let first_is_a = (0..40).filter(|i| c.pair(*i).unwrap()[0] == "a").count();
    assert!((10..=30).contains(&first_is_a), "{first_is_a} of 40");
    assert_eq!(c.pair(3), c.pair(3));
}

#[test]
fn a_line_says_how_it_differs_from_the_owner() {
    let say = |speed, pitch| Beside { speed, pitch }.describe();
    assert_eq!(say(-0.12, 1.2), "12% slower, 1 semitone higher than you");
    assert_eq!(say(0.3, -2.6), "30% faster, 3 semitones lower than you");
    assert_eq!(say(0.02, 0.4), "about the same speed and pitch as you");
}
