use hub::chat::{BUNDLED, ChatBank, Planner};
use hub::library::Library;
use hub::model::*;
use hub::session::{Input, Session};
use std::cell::{Cell, RefCell};
use std::rc::Rc;

/// Pretends to be a microphone. The test sets how long the next answer is.
#[derive(Clone, Default)]
struct Fake {
    running: Rc<RefCell<bool>>,
    seconds: Rc<Cell<f32>>,
}

impl Input for Fake {
    fn sample_rate(&self) -> u32 { 8_000 }
    fn level(&self) -> f32 { 0.2 }
    fn seconds(&self) -> f32 { 0.0 }
    fn error(&self) -> Option<String> { None }
    fn begin_take(&self) { *self.running.borrow_mut() = true; }
    fn end_take(&self) -> Option<Vec<f32>> {
        std::mem::take(&mut *self.running.borrow_mut())
            .then(|| (0..(8_000.0 * self.seconds.get()) as usize).map(|i| (i as f32 * 0.3).sin() * 0.3).collect())
    }
    fn take_seconds(&self) -> Option<f32> { self.running.borrow().then(|| self.seconds.get()) }
    fn stop(self: Box<Self>) -> anyhow::Result<()> { Ok(()) }
}

fn setup() -> (tempfile::TempDir, Library, Fake, Session) {
    let dir = tempfile::tempdir().unwrap();
    let lib = Library::open(dir.path()).unwrap();
    let mic = Fake::default();
    mic.seconds.set(3.0);
    let planner = Planner::new(ChatBank::parse(BUNDLED).unwrap(), &lib, 11);
    let s = Session::new("test".into(), Box::new(mic.clone()), planner, &lib);
    (dir, lib, mic, s)
}

fn answer(s: &mut Session, lib: &mut Library) {
    s.toggle(lib).unwrap();
    s.toggle(lib).unwrap();
}

#[test]
fn an_answer_is_saved_under_its_mood_and_reaction() {
    let (_d, mut lib, _mic, mut s) = setup();
    s.set_mood("hype");
    let event = s.up_next.clone();
    answer(&mut s, &mut lib);
    let item = lib.item(&s.last.as_ref().unwrap().item_id).unwrap();
    assert_eq!(item.groups, vec![mood_group_id("hype"), event.reaction.group_id()]);
    let line = item.line.as_ref().unwrap();
    assert_eq!((line.chat_message.as_str(), line.chat_user.as_str()), (event.text.as_str(), event.user.as_str()));
    assert_ne!(s.up_next, event);
}

#[test]
fn a_slip_of_the_finger_saves_nothing_and_keeps_the_message() {
    let (_d, mut lib, mic, mut s) = setup();
    mic.seconds.set(0.4);
    let event = s.up_next.clone();
    answer(&mut s, &mut lib);
    assert_eq!(lib.items().count(), 0);
    assert_eq!(s.up_next, event);
}

#[test]
fn redo_rejects_the_answer_and_brings_the_message_and_mood_back() {
    let (_d, mut lib, _mic, mut s) = setup();
    s.set_mood("annoyed");
    let event = s.up_next.clone();
    answer(&mut s, &mut lib);
    let id = s.last.as_ref().unwrap().item_id.clone();
    s.set_mood("chill");
    s.redo(&mut lib).unwrap();
    assert_eq!(lib.item(&id).unwrap().status, Status::Rejected);
    assert_eq!((s.up_next.clone(), s.scene.mood.as_str()), (event, "annoyed"));
}

#[test]
fn redo_during_an_answer_drops_it_without_touching_the_previous_one() {
    let (_d, mut lib, _mic, mut s) = setup();
    answer(&mut s, &mut lib);
    let id = s.last.as_ref().unwrap().item_id.clone();
    s.toggle(&mut lib).unwrap();
    s.redo(&mut lib).unwrap();
    assert!(!s.is_answering());
    assert_eq!(lib.items().count(), 1);
    assert_eq!(lib.item(&id).unwrap().status, Status::Kept);
}

#[test]
fn the_situation_changes_after_six_answers() {
    let (_d, mut lib, _mic, mut s) = setup();
    let first = s.scene.mood.clone();
    for _ in 0..5 { answer(&mut s, &mut lib); }
    assert_eq!(s.scene.mood, first);
    answer(&mut s, &mut lib);
    assert_ne!(s.scene.mood, first);
}

#[test]
fn a_forgotten_answer_is_ended_and_saved() {
    let (_d, mut lib, mic, mut s) = setup();
    mic.seconds.set(91.0);
    s.toggle(&mut lib).unwrap();
    s.tick(1.0, &mut lib).unwrap();
    assert!(!s.is_answering());
    assert_eq!(lib.items().count(), 1);
}

#[test]
fn the_message_cannot_change_during_an_answer() {
    let (_d, mut lib, _mic, mut s) = setup();
    let event = s.up_next.clone();
    s.toggle(&mut lib).unwrap();
    s.skip(&lib);
    s.pick(0);
    assert_eq!(s.up_next, event);
}
