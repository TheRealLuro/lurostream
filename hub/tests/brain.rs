use hub::brain::{Brain, Event, Reply};
use hub::chat::ChatEvent;
use hub::model::Reaction;
use std::process::Command;
use std::time::{Duration, Instant};

fn python(code: &str) -> Command {
    let mut c = Command::new("python");
    c.args(["-I", "-c", code]);
    c
}

fn wait(b: &mut Brain, limit: u64, many: usize) -> Vec<Event> {
    let (start, mut all) = (Instant::now(), Vec::new());
    while start.elapsed() < Duration::from_secs(limit) && all.len() < many {
        all.extend(b.poll());
        std::thread::sleep(Duration::from_millis(5));
    }
    all
}

fn event(reaction: Reaction, text: &str) -> ChatEvent {
    ChatEvent { user: "lunaa".into(), text: text.into(), reaction }
}

#[test]
fn every_kind_of_event_gets_its_answer() {
    let dir = tempfile::tempdir().unwrap();
    let code = "import sys,json\np=lambda **k: print(json.dumps(k),flush=True)\np(ready=True,answers=3)\nfor l in sys.stdin:\n r=json.loads(l)\n if r['message']=='bad': p(id=r['id'],error='too long')\n else: p(id=r['id'],mood='hype',speed='fast',text=r['kind']+' by '+r['user'],like=['a'])";
    let mut b = Brain::start_with(python(code), dir.path().join("log")).unwrap();
    let all = [(Reaction::Gift, "gift"), (Reaction::GameBad, "bad moment"), (Reaction::GameGood, "good moment"), (Reaction::Tease, "quiet"), (Reaction::Troll, "chat")];
    for (id, (reaction, _)) in all.iter().enumerate() {
        b.react(id as u64, &event(*reaction, "hi")).unwrap();
    }
    b.react(9, &event(Reaction::Normal, "bad")).unwrap();
    let got = wait(&mut b, 20, 7);
    assert_eq!(got[0], Event::Ready);
    for (id, (_, kind)) in all.iter().enumerate() {
        let text = format!("{kind} by lunaa");
        assert_eq!(got[id + 1], Event::Reply(Reply { id: id as u64, mood: "hype".into(), speed: "fast".into(), text }));
    }
    assert_eq!(got[6], Event::Failed { id: 9, why: "too long".into() });
}

#[test]
fn a_crash_is_reported_with_its_reason() {
    let dir = tempfile::tempdir().unwrap();
    let mut b = Brain::start_with(python("raise SystemExit('Luro did not start')"), dir.path().join("log")).unwrap();
    assert_eq!(wait(&mut b, 20, 1), vec![Event::Crashed("Luro did not start".into())]);
}
