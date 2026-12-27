use hub::transcribe::{Event, Transcriber};
use std::path::PathBuf;
use std::process::Command;
use std::time::{Duration, Instant};

fn wait(t: &mut Transcriber, limit: u64) -> Vec<Event> {
    let start = Instant::now();
    let mut all = Vec::new();
    while start.elapsed() < Duration::from_secs(limit) {
        all.extend(t.poll());
        if matches!(all.last(), Some(Event::Finished | Event::Crashed(_))) {
            break;
        }
        std::thread::sleep(Duration::from_millis(20));
    }
    all
}

/// Stands in for the real worker.
fn python(code: &str) -> Command {
    let mut c = Command::new("python");
    c.args(["-I", "-c", code]);
    c
}

fn clips() -> Vec<(String, PathBuf)> {
    vec![("a".into(), "a.wav".into()), ("b".into(), "b.wav".into())]
}

#[test]
fn text_and_failures_come_back_for_the_right_clip() {
    let dir = tempfile::tempdir().unwrap();
    let code = "import sys,json\nprint(json.dumps({'ready':True}),flush=True)\nfor l in sys.stdin:\n r=json.loads(l)\n print(json.dumps({'id':r['id'],'text':'hi '+r['path']} if r['id']=='a' else {'id':r['id'],'error':'bad'}),flush=True)";
    let mut t = Transcriber::start_with(python(code), clips(), dir.path().join("log")).unwrap();
    assert_eq!(wait(&mut t, 20), vec![
        Event::Text { id: "a".into(), text: "hi a.wav".into() },
        Event::Failed { id: "b".into(), why: "bad".into() },
        Event::Finished,
    ]);
    assert!(t.ready);
}

#[test]
fn a_crash_is_reported_with_its_reason() {
    let dir = tempfile::tempdir().unwrap();
    let mut t = Transcriber::start_with(python("raise SystemExit('no model found')"), clips(), dir.path().join("log")).unwrap();
    assert_eq!(wait(&mut t, 20), vec![Event::Crashed("no model found".into())]);
}

#[test]
fn a_listener_stays_awake_for_clips_that_come_later() {
    let dir = tempfile::tempdir().unwrap();
    let code = "import sys,json\nprint(json.dumps({'ready':True}),flush=True)\nfor l in sys.stdin:\n r=json.loads(l)\n print(json.dumps({'id':r['id'],'text':r['path']}),flush=True)";
    let mut t = Transcriber::listen_with(python(code), dir.path().join("log")).unwrap();
    for name in ["first", "second"] {
        t.add(name.into(), format!("{name}.wav").into());
        let start = Instant::now();
        let mut got = Vec::new();
        while got.is_empty() && start.elapsed() < Duration::from_secs(20) {
            std::thread::sleep(Duration::from_millis(20));
            got = t.poll();
        }
        assert_eq!(got, vec![Event::Text { id: name.into(), text: format!("{name}.wav") }]);
    }
}

/// The real worker on a computer-made voice. Slow the first time: cargo test -- --ignored
#[test]
#[ignore]
fn the_real_worker_writes_out_speech() {
    let dir = tempfile::tempdir().unwrap();
    let wav = dir.path().join("say.wav");
    let script = format!("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SetOutputToWaveFile('{}'); $s.Speak('The kraken just smashed the ice around my ship.'); $s.Dispose()", wav.display());
    assert!(Command::new("powershell").args(["-NoProfile", "-Command", &script]).status().unwrap().success());
    let mut t = Transcriber::start(vec![("x".into(), wav)], dir.path().join("log")).unwrap();
    let events = wait(&mut t, 280);
    println!("{events:?}");
    let Event::Text { text, .. } = &events[0] else { panic!("{events:?}") };
    let text = text.to_lowercase();
    assert!(text.contains("smashed the ice around my ship"), "{text}");
}
