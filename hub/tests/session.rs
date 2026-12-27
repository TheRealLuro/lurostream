use hub::camera::{Film, Rolling};
use hub::chat::{BUNDLED, ChatBank, ChatEvent, Planner, Turn};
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
    let mut s = Session::new("test".into(), Box::new(mic.clone()), planner, &lib);
    s.turn = Turn::new(vec![event("gg", Reaction::Gift)]);
    (dir, lib, mic, s)
}

fn event(text: &str, reaction: Reaction) -> ChatEvent {
    ChatEvent { user: "lunaa".into(), text: text.into(), reaction }
}

fn three() -> Turn {
    Turn::new(vec![event("a", Reaction::Normal), event("b", Reaction::Opinion), event("c", Reaction::Troll)])
}

fn answer(s: &mut Session, lib: &mut Library) {
    s.turn.chosen = s.turn.chosen.or(Some(0));
    s.toggle(lib).unwrap();
    s.toggle(lib).unwrap();
}

#[test]
fn an_answer_is_saved_under_its_mood_and_reaction() {
    let (_d, mut lib, _mic, mut s) = setup();
    s.set_mood("hype");
    let turn = s.turn.clone();
    answer(&mut s, &mut lib);
    let event = turn.event().unwrap();
    let item = lib.item(&s.last.as_ref().unwrap().item_id).unwrap();
    assert_eq!(item.groups, vec![mood_group_id("hype"), event.reaction.group_id()]);
    let line = item.line.as_ref().unwrap();
    assert_eq!((line.chat_message.as_str(), line.chat_user.as_str()), (event.text.as_str(), event.user.as_str()));
    assert!(line.passed_over.is_empty());
    assert_ne!(s.turn, turn);
}

#[test]
fn a_slip_of_the_finger_saves_nothing_and_keeps_the_message() {
    let (_d, mut lib, mic, mut s) = setup();
    mic.seconds.set(0.4);
    let turn = s.turn.clone();
    answer(&mut s, &mut lib);
    assert_eq!(lib.items().count(), 0);
    assert_eq!(s.turn, turn);
}

#[test]
fn redo_rejects_the_answer_and_brings_the_message_and_mood_back() {
    let (_d, mut lib, _mic, mut s) = setup();
    s.set_mood("annoyed");
    let turn = s.turn.clone();
    answer(&mut s, &mut lib);
    let id = s.last.as_ref().unwrap().item_id.clone();
    s.set_mood("chill");
    s.redo(&mut lib).unwrap();
    assert_eq!(lib.item(&id).unwrap().status, Status::Rejected);
    assert_eq!((s.turn.clone(), s.scene.mood.as_str()), (turn, "annoyed"));
}

#[test]
fn redo_during_an_answer_drops_it_without_touching_the_previous_one() {
    let (_d, mut lib, _mic, mut s) = setup();
    answer(&mut s, &mut lib);
    let id = s.last.as_ref().unwrap().item_id.clone();
    s.turn = three();
    s.choose(0);
    s.redo(&mut lib).unwrap();
    assert!(!s.is_answering());
    assert_eq!(lib.items().count(), 1);
    assert_eq!(lib.item(&id).unwrap().status, Status::Kept);
}

#[test]
fn the_situation_changes_after_six_answers() {
    let (_d, mut lib, _mic, mut s) = setup();
    let first = s.scene.mood.clone();
    for _ in 0..5 {
        s.turn = three();
        answer(&mut s, &mut lib);
    }
    assert_eq!(s.scene.mood, first);
    s.turn = three();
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
    let turn = s.turn.clone();
    s.toggle(&mut lib).unwrap();
    s.skip(&lib);
    s.choose(0);
    assert_eq!(s.turn, turn);
}

#[test]
fn the_messages_not_chosen_are_remembered() {
    let (_d, mut lib, _mic, mut s) = setup();
    s.turn = three();
    // Nothing is chosen yet, so there is nothing to answer.
    s.toggle(&mut lib).unwrap();
    assert!(!s.is_answering());
    s.choose(1);
    assert!(s.is_answering());
    s.toggle(&mut lib).unwrap();
    let item = lib.item(&s.last.as_ref().unwrap().item_id).unwrap();
    assert!(item.groups.contains(&Reaction::Opinion.group_id()));
    let line = item.line.as_ref().unwrap();
    assert_eq!((line.chat_message.as_str(), line.passed_over.clone()), ("b", vec!["a".to_owned(), "c".to_owned()]));
    // It is still there after a restart.
    let again = Library::open(lib.dir()).unwrap();
    assert_eq!(again.item(&item.id).unwrap().line.as_ref().unwrap().passed_over.len(), 2);
}

#[test]
fn a_slip_lets_the_owner_choose_again() {
    let (_d, mut lib, mic, mut s) = setup();
    mic.seconds.set(0.3);
    s.turn = three();
    s.choose(2);
    s.toggle(&mut lib).unwrap();
    assert_eq!((s.turn.clone(), lib.items().count()), (three(), 0));
}

#[test]
fn a_game_moment_brings_its_own_mood_and_leaves_the_situation_alone() {
    let (_d, mut lib, _mic, mut s) = setup();
    s.set_mood("serious");
    s.turn = Turn { mood: Some("shocked".into()), ..Turn::new(vec![event("reset the entire game", Reaction::GameBad)]) };
    assert_eq!(s.mood(), "shocked");
    s.set_mood("annoyed");
    answer(&mut s, &mut lib);
    let item = lib.item(&s.last.as_ref().unwrap().item_id).unwrap();
    assert_eq!(item.groups, vec![mood_group_id("annoyed"), Reaction::GameBad.group_id()]);
    assert_eq!(s.scene.mood, "serious");
    s.redo(&mut lib).unwrap();
    assert_eq!((s.mood(), s.scene.mood.as_str()), ("annoyed", "serious"));
}

struct FakeFilm(Rc<Cell<bool>>);

impl Film for FakeFilm {
    fn rolling(&self) -> Rolling { if self.0.get() { Rolling::Yes } else { Rolling::No("gone".into()) } }
    fn picture(&self) -> Option<(u64, Vec<u8>)> { None }
    fn file(&self) -> Option<String> { Some("test.mkv".into()) }
    fn speed(&self) -> Option<f32> { Some(30.0) }
    fn lost(&self) -> u32 { 0 }
    fn stop(self: Box<Self>) -> anyhow::Result<()> { Ok(()) }
}

#[test]
fn only_an_answer_filmed_from_start_to_end_goes_with_the_outfit() {
    let (_d, mut lib, _mic, mut s) = setup();
    let suit = lib.add_group(GroupKind::Outfit, "Suit", GroupKind::Outfit.default_targets()).unwrap();
    let on = Rc::new(Cell::new(true));
    s.film = Some(Box::new(FakeFilm(on.clone())));
    s.outfit = Some(suit.clone());
    let saved = |s: &Session, lib: &Library| lib.item(&s.last.as_ref().unwrap().item_id).unwrap().clone();

    answer(&mut s, &mut lib);
    let first = saved(&s, &lib);
    assert!(first.groups.contains(&suit));
    assert_eq!(first.line.unwrap().filmed, "test.mkv");
    assert!(s.last.as_ref().unwrap().filmed);

    // The camera goes away half way, and comes back half way.
    for (begin, end) in [(true, false), (false, true)] {
        on.set(begin);
        s.turn.chosen = s.turn.chosen.or(Some(0));
        s.toggle(&mut lib).unwrap();
        on.set(end);
        s.toggle(&mut lib).unwrap();
        let line = saved(&s, &lib);
        assert!(!line.groups.contains(&suit) && line.line.unwrap().filmed.is_empty());
    }
    assert_eq!(lib.counts(&suit).filmed, 3.0);
    // An answer that is done again does not count twice.
    on.set(true);
    answer(&mut s, &mut lib);
    assert_eq!(lib.counts(&suit).filmed, 6.0);
    s.redo(&mut lib).unwrap();
    assert_eq!(lib.counts(&suit).filmed, 3.0);
}
