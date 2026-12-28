use hub::chat::{BUNDLED, ChatBank, Planner};
use hub::library::{Library, LineInfo};
use hub::model::*;
use std::collections::HashSet;

fn setup() -> (tempfile::TempDir, Library, ChatBank) {
    let dir = tempfile::tempdir().unwrap();
    let lib = Library::open(dir.path()).unwrap();
    (dir, lib, ChatBank::parse(BUNDLED).unwrap())
}

fn target(lib: &mut Library, id: &str, change: impl FnOnce(&mut Targets)) {
    let mut g = lib.group(id).unwrap().clone();
    change(&mut g.targets);
    lib.update_group(g).unwrap();
}

#[test]
fn the_bundled_chat_covers_the_recording_plan() {
    let bank = ChatBank::parse(BUNDLED).unwrap();
    for r in Reaction::ALL {
        let list = &bank.messages[&r];
        assert!(list.len() >= r.target_lines() as usize, "{}: {}", r.name(), list.len());
        assert_eq!(list.iter().collect::<HashSet<_>>().len(), list.len(), "{} repeats", r.name());
    }
    assert_eq!(bank.scenes.len(), MOODS.len());
}

#[test]
fn mistakes_in_an_edited_chat_file_are_explained() {
    let e = ChatBank::parse("[names]\nbob\n[banana]\nhi").unwrap_err().to_string();
    assert!(e.contains("Line 4") && e.contains("banana"), "{e}");
    assert!(ChatBank::parse("[names]\nbob").is_err());
}

#[test]
fn an_older_chat_file_of_the_owner_gets_the_new_kinds() {
    let from = BUNDLED.find("[tease]").unwrap();
    let to = from + BUNDLED[from..].find("[suggestion]").unwrap();
    let older = format!("{}{}", &BUNDLED[..from], &BUNDLED[to..]);
    let bank = ChatBank::parse(&older).unwrap();
    assert_eq!(bank.messages[&Reaction::Tease], ChatBank::parse(BUNDLED).unwrap().messages[&Reaction::Tease]);
}

#[test]
fn only_reactions_that_are_still_needed_come_up() {
    let (_dir, mut lib, bank) = setup();
    for r in Reaction::ALL {
        let need = if r == Reaction::Troll { 5 } else { 0 };
        target(&mut lib, &r.group_id(), |t| t.lines = need);
    }
    let mut p = Planner::new(bank, &lib, 7);
    assert!((0..20).all(|_| p.next_event(&lib).reaction == Reaction::Troll));
}

#[test]
fn chat_continues_when_every_target_is_met() {
    let (_dir, mut lib, bank) = setup();
    for r in Reaction::ALL {
        target(&mut lib, &r.group_id(), |t| t.lines = 0);
    }
    let mut p = Planner::new(bank, &lib, 7);
    let kinds: HashSet<Reaction> = (0..200).map(|_| p.next_event(&lib).reaction).collect();
    assert!(kinds.len() > 1);
}

#[test]
fn messages_do_not_repeat_until_a_type_runs_out() {
    let (_dir, mut lib, bank) = setup();
    for r in Reaction::ALL {
        target(&mut lib, &r.group_id(), |t| t.lines = (r == Reaction::Gift) as u32);
    }
    let total = bank.messages[&Reaction::Gift].len();
    let mut p = Planner::new(bank, &lib, 3);
    let first: HashSet<String> = (0..total).map(|_| p.next_event(&lib).text).collect();
    assert_eq!(first.len(), total);
    p.next_event(&lib);
}

#[test]
fn answered_messages_stay_used_after_a_restart() {
    let (_dir, mut lib, bank) = setup();
    for r in Reaction::ALL {
        target(&mut lib, &r.group_id(), |t| t.lines = if r == Reaction::Suggestion { 100 } else { 0 });
    }
    let all = bank.messages[&Reaction::Suggestion].clone();
    let (kept_back, answered) = all.split_last().unwrap();
    for text in answered {
        lib.add_line(&[0.1; 480], 48_000, LineInfo {
            groups: vec![Reaction::Suggestion.group_id()],
            chat_message: text.clone(),
            ..Default::default()
        }).unwrap();
    }
    assert_eq!(&Planner::new(bank, &lib, 9).next_event(&lib).text, kept_back);
}

#[test]
fn the_next_scene_uses_a_different_mood_that_still_needs_minutes() {
    let (_dir, mut lib, bank) = setup();
    for m in MOODS {
        target(&mut lib, &mood_group_id(m), |t| t.minutes = if ["hype", "chill"].contains(&m) { 5.0 } else { 0.0 });
    }
    let mut p = Planner::new(bank, &lib, 5);
    for _ in 0..10 {
        let s = p.next_scene(&lib, Some("hype"));
        assert_eq!(s.mood, "chill");
        assert!(!s.situation.is_empty());
    }
}

#[test]
fn comments_come_three_at_a_time_and_gifts_alone() {
    let (_dir, lib, bank) = setup();
    let mut p = Planner::new(bank, &lib, 21);
    let mut firsts = HashSet::new();
    for _ in 0..300 {
        let turn = p.next_turn(&lib);
        let kinds: Vec<Reaction> = turn.options.iter().map(|o| o.reaction).collect();
        // A bad moment is never answered in a happy mood.
        match &turn.mood {
            Some(mood) => assert!(kinds[0].moods().contains(&mood.as_str())),
            None => assert!(kinds[0].moods().is_empty()),
        }
        for o in &turn.options {
            assert_eq!(o.user.is_empty(), !o.reaction.moods().is_empty() && o.text.starts_with(char::is_uppercase));
        }
        if turn.options.len() == 1 {
            assert_eq!(turn.chosen, Some(0));
            assert!(!matches!(kinds[0], Reaction::Normal | Reaction::Opinion | Reaction::Suggestion));
        } else {
            assert_eq!((turn.options.len(), turn.chosen), (3, None));
            assert!(!kinds.iter().any(|k| matches!(k, Reaction::Gift | Reaction::GameBad | Reaction::GameGood | Reaction::Politics)));
            assert_eq!(turn.options.iter().map(|o| &o.text).collect::<HashSet<_>>().len(), 3);
            firsts.insert(kinds[0]);
        }
    }
    assert!(firsts.len() > 2);
}

#[test]
fn only_what_is_missing_is_offered_at_the_end() {
    let (_dir, mut lib, bank) = setup();
    for r in Reaction::ALL {
        target(&mut lib, &r.group_id(), |t| t.lines = if r == Reaction::Opinion { 5 } else { 0 });
    }
    let mut p = Planner::new(bank, &lib, 2);
    assert!((0..20).all(|_| p.next_turn(&lib).options.iter().all(|o| o.reaction == Reaction::Opinion)));
}

#[test]
fn an_answered_message_does_not_come_back_while_others_are_left() {
    let (_dir, mut lib, bank) = setup();
    for r in Reaction::ALL {
        target(&mut lib, &r.group_id(), |t| t.lines = if r == Reaction::Suggestion { 100 } else { 0 });
    }
    let total = bank.messages[&Reaction::Suggestion].len();
    let mut p = Planner::new(bank, &lib, 4);
    let done = p.next_event(&lib);
    p.set_answered(&done, true);
    assert!((0..total * 3).all(|_| p.next_event(&lib).text != done.text));
}
