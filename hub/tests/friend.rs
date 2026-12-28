use hub::friend::{Event, Friend};
use std::path::Path;
use std::process::Command;
use std::time::{Duration, Instant};

fn python(code: &str) -> Command {
    let mut c = Command::new("python");
    c.args(["-I", "-c", code]);
    c
}

fn wait(f: &mut Friend, many: usize) -> Vec<Event> {
    let (start, mut all) = (Instant::now(), Vec::new());
    while start.elapsed() < Duration::from_secs(20) && all.len() < many {
        all.extend(f.poll());
        std::thread::sleep(Duration::from_millis(5));
    }
    all
}

#[test]
fn it_asks_listens_and_follows_up() {
    let dir = tempfile::tempdir().unwrap();
    let code = "import sys,json\np=lambda **k: print(json.dumps(k),flush=True)\np(ready=True,thinks=True,sayings={'on god':2,'bro':9})\nfor l in sys.stdin:\n r=json.loads(l);i=r['id']\n if r.get('open'): p(id=i,user='ana',say='what happened',mood='chill')\n elif r.get('again'): p(id=i,error='no idea')\n else: p(id=i,heard=r['path']); p(id=i,user='ana',say='no way',mood='hype')";
    let mut f = Friend::start_with(python(code), dir.path().join("log")).unwrap();
    f.open(1).unwrap();
    f.answer(2, Path::new("a.wav")).unwrap();
    f.again(3).unwrap();
    let says = |id, text: &str, mood: &str| Event::Says { id, user: "ana".into(), text: text.into(), mood: mood.into() };
    assert_eq!(wait(&mut f, 6), vec![
        Event::Ready { thinks: true },
        Event::Sayings(vec![("bro".into(), 9), ("on god".into(), 2)]),
        says(1, "what happened", "chill"),
        Event::Heard { id: 2, text: "a.wav".into() },
        says(2, "no way", "hype"),
        Event::Failed { id: 3, why: "no idea".into() },
    ]);
}

#[test]
fn a_crash_is_reported_with_its_reason() {
    let dir = tempfile::tempdir().unwrap();
    let mut f = Friend::start_with(python("raise SystemExit('no ears')"), dir.path().join("log")).unwrap();
    assert_eq!(wait(&mut f, 1), vec![Event::Crashed("no ears".into())]);
}
