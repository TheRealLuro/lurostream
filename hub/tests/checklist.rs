use hub::checklist::*;
use hub::library::{Library, LineInfo};
use hub::model::*;

fn open(dir: &tempfile::TempDir) -> Library {
    Library::open(&dir.path().join("data")).unwrap()
}

/// Quiet sound at a low rate, so minutes of it are quick to save.
fn say(lib: &mut Library, mood: &str, seconds: f32) -> String {
    let groups = vec![mood_group_id(mood), Reaction::Normal.group_id()];
    lib.add_line(&vec![0.1; (seconds * 100.0) as usize], 100, LineInfo { groups, ..Default::default() }).unwrap()
}

fn section(lib: &Library, title: &str) -> Section {
    sections(lib, Facts::default()).into_iter().find(|s| s.title == title).unwrap()
}

fn task(lib: &Library, title: &str, name: &str) -> Task {
    section(lib, title).tasks.into_iter().find(|t| t.name == name).unwrap()
}

fn next(lib: &Library, facts: Facts) -> Option<Step> {
    next_step(lib, &sections(lib, facts))
}

fn next_title(lib: &Library) -> String {
    next(lib, Facts::default()).unwrap().title
}

/// Says enough in every mood to finish the part being recorded.
fn finish_part(lib: &mut Library) {
    for goal in voice_goals(lib).1 {
        if goal.have < goal.want {
            say(lib, goal.mood, goal.want - goal.have + 0.1);
        }
    }
}

fn write_out(lib: &mut Library) {
    let ids: Vec<String> = lib.items().filter(|i| i.line.is_some()).map(|i| i.id.clone()).collect();
    for id in ids {
        lib.set_text(&id, "hello", false).unwrap();
    }
}

#[test]
fn an_empty_library_starts_with_a_mic_test_and_lists_everything() {
    let dir = tempfile::tempdir().unwrap();
    let lib = open(&dir);
    assert_eq!(next_title(&lib), "Test your mic");
    let all: Vec<String> = sections(&lib, Facts::default()).iter().map(|s| format!("{}: {}", s.title, amount(&s.total))).collect();
    assert_eq!(all, ["Set up: 0 / 3 answers", "Voice and personality: 0:00 / 55:00"]);
    assert_eq!(amount(&task(&lib, "Voice and personality", "chill").needs), "0:00 / 16:00");
}

#[test]
fn counts_follow_every_answer_and_rejection() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let id = say(&mut lib, "hype", 8.0);
    assert_eq!(amount(&task(&lib, "Voice and personality", "hype").needs), "0:08 / 7:00");
    assert_eq!(amount(&task(&lib, "Voice and personality", "Reactions").needs), "1 / 500 lines");
    assert_eq!(amount(&section(&lib, "Set up").total), "1 / 3 answers");
    lib.set_status(&id, Status::Rejected).unwrap();
    assert_eq!(amount(&task(&lib, "Voice and personality", "hype").needs), "0:00 / 7:00");
    assert_eq!(amount(&section(&lib, "Set up").total), "0 / 3 answers");
}

#[test]
fn the_next_step_moves_on_as_each_part_is_finished() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    for _ in 0..3 {
        say(&mut lib, "chill", 2.0);
    }
    let step = next(&lib, Facts::default()).unwrap();
    assert_eq!((step.title.as_str(), amount(&step.need).as_str()), ("Record part 1 of 3", "0:06 / 18:20"));
    finish_part(&mut lib);
    assert_eq!(voice_goals(&lib).0, 2);
    assert_eq!(next_title(&lib), "Record part 2 of 3");
    finish_part(&mut lib);
    assert_eq!(next_title(&lib), "Record part 3 of 3");
    finish_part(&mut lib);
    assert_eq!(next_title(&lib), "Write out your answers");
    write_out(&mut lib);
    let facts = Facts::default();
    // All the minutes are there, but only one kind of message was ever answered.
    assert_eq!(next(&lib, facts).unwrap().title, "Answer a few more messages");
    assert_eq!(amount(&task(&lib, "Voice and personality", "Your picks").needs), "0 / 200 picks");
    for r in Reaction::ALL.into_iter().chain([Reaction::Talk]) {
        let g = lib.group(&r.group_id()).unwrap().clone();
        lib.update_group(Group { targets: Targets::default(), ..g }).unwrap();
    }
    for _ in 0..PICKS {
        let groups = vec![mood_group_id("chill"), Reaction::Normal.group_id()];
        lib.add_line(&[0.1; 100], 100, LineInfo { groups, passed_over: vec!["hi".into()], ..Default::default() }).unwrap();
    }
    write_out(&mut lib);
    assert!(next(&lib, facts).is_none());
}

#[test]
fn sound_warnings_are_cleared_by_keeping_or_rejecting() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let noisy = |lib: &mut Library| lib.add_line(&[0.1; 300], 100, LineInfo {
        groups: vec![mood_group_id("chill")], warnings: vec!["Too quiet.".into()], ..Default::default()
    }).unwrap();
    let (a, b) = (noisy(&mut lib), noisy(&mut lib));
    assert_eq!(amount(&task(&lib, "Voice and personality", "Sound warnings").needs), "2 left");
    lib.keep_despite_warnings(&a).unwrap();
    lib.set_status(&b, Status::Rejected).unwrap();
    let lib = open(&dir);
    assert!(task(&lib, "Voice and personality", "Sound warnings").done());
    assert_eq!(lib.item(&a).unwrap().line.as_ref().unwrap().warnings.len(), 1);
}
