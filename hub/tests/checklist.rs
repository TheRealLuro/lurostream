use hub::checklist::*;
use hub::library::{Library, LineInfo};
use hub::model::*;
use std::path::PathBuf;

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

fn next_title(lib: &Library) -> &'static str {
    let all = sections(lib, Facts::default());
    all[next(&all).unwrap()].title
}

fn photos(dir: &tempfile::TempDir, from: u32, n: u32) -> Vec<PathBuf> {
    (from..from + n).map(|i| {
        let path = dir.path().join(format!("{i}.jpg"));
        std::fs::write(&path, i.to_string()).unwrap();
        path
    }).collect()
}

#[test]
fn an_empty_library_starts_with_a_mic_test_and_lists_everything() {
    let dir = tempfile::tempdir().unwrap();
    let lib = open(&dir);
    assert_eq!(next_title(&lib), "Get ready");
    let all: Vec<String> = totals(&lib).iter().map(|(n, need)| format!("{n} {}", need.text())).collect();
    assert_eq!(all, ["Speech 0:00 / 55:00", "Photos 0 / 144 photos", "Videos 0 / 3 videos", "Outfits 0 / 3 outfits"]);
    assert_eq!(task(&lib, "First recording session", "chill").amount(), "0:00 / 5:20");
    assert_eq!(task(&lib, "First recording session", "hype").amount(), "0:00 / 2:20");
    assert_eq!(task(&lib, "Two more recording sessions", "chill").amount(), "0:00 / 16:00");
    // 12 expressions of 5, the neutral set, and the optional video, which does not count.
    assert_eq!(section(&lib, "Face").progress(), (0, 13));
}

#[test]
fn counts_follow_every_answer_and_rejection() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let id = say(&mut lib, "hype", 8.0);
    assert_eq!(task(&lib, "First recording session", "hype").amount(), "0:08 / 2:20");
    assert_eq!(task(&lib, "Get ready", "Test answers").amount(), "1 / 3 answers");
    assert_eq!(task(&lib, "Answers by type", "Normal chat").amount(), "1 / 240 lines");
    lib.set_status(&id, Status::Rejected).unwrap();
    assert_eq!(task(&lib, "First recording session", "hype").amount(), "0:00 / 2:20");
    assert_eq!(task(&lib, "Get ready", "Test answers").amount(), "0 / 3 answers");
}

#[test]
fn next_moves_on_as_each_part_is_finished() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    for _ in 0..3 {
        say(&mut lib, "chill", 2.0);
    }
    assert_eq!(next_title(&lib), "First recording session");
    assert!(voice_goals(&lib).0);
    for goal in voice_goals(&lib).1 {
        say(&mut lib, goal.mood, goal.want);
    }
    assert!(section(&lib, "First recording session").done());
    // From here the recorder aims for the full amount.
    let (first, goals) = voice_goals(&lib);
    assert!(!first && goals[0].want == 16.0 * 60.0);

    assert_eq!(next_title(&lib), "Check your answers");
    let ids: Vec<String> = lib.items().map(|i| i.id.clone()).collect();
    for id in ids {
        lib.set_text(&id, "hello", false).unwrap();
    }
    // The other sessions wait for the first trained voice, so photos come next.
    assert_eq!(next_title(&lib), "Face");
}

#[test]
fn sound_warnings_are_cleared_by_keeping_or_rejecting() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let noisy = |lib: &mut Library| lib.add_line(&[0.1; 300], 100, LineInfo {
        groups: vec![mood_group_id("chill")], warnings: vec!["Too quiet.".into()], ..Default::default()
    }).unwrap();
    let (a, b) = (noisy(&mut lib), noisy(&mut lib));
    assert_eq!(task(&lib, "Check your answers", "Sound warnings").amount(), "2 left");
    lib.keep_despite_warnings(&a).unwrap();
    lib.set_status(&b, Status::Rejected).unwrap();
    let lib = open(&dir);
    assert!(task(&lib, "Check your answers", "Sound warnings").done());
    assert_eq!(lib.item(&a).unwrap().line.as_ref().unwrap().warnings.len(), 1);
}

#[test]
fn outfits_count_their_own_photos_and_extras_do_not_cover_for_others() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let hoodie = lib.add_group(GroupKind::Outfit, "Black hoodie", GroupKind::Outfit.default_targets()).unwrap();
    lib.import_files(&photos(&dir, 0, 7), &[hoodie.clone()]);
    assert_eq!(task(&lib, "Outfits", "Black hoodie").amount(), "7 / 12 photos, 0 / 1 video");
    assert_eq!(task(&lib, "Outfits", "Choose your outfits").amount(), "1 / 3 outfits");
    lib.import_files(&photos(&dir, 100, 20), &[hoodie]);
    assert_eq!(totals(&lib)[1].1.text(), "12 / 144 photos");
}

#[test]
fn everything_collected_leaves_nothing_to_do() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    for g in lib.groups().to_vec() {
        lib.update_group(Group { targets: Targets::default(), ..g }).unwrap();
    }
    for n in 0..3 {
        lib.add_group(GroupKind::Outfit, &format!("Outfit {n}"), Targets::default()).unwrap();
        let id = say(&mut lib, "chill", 2.0);
        lib.set_text(&id, "hello", true).unwrap();
    }
    assert!(next(&sections(&lib, Facts { height: true, obs_microphone: false })).is_none());
}
