use hub::library::{Library, LineInfo};
use hub::model::*;
use std::fs;
use std::path::PathBuf;

fn open(dir: &tempfile::TempDir) -> Library {
    Library::open(&dir.path().join("data")).unwrap()
}

fn tone(seconds: f32) -> Vec<f32> {
    (0..(48_000.0 * seconds) as usize).map(|i| (i as f32 * 0.03).sin() * 0.2).collect()
}

fn line(mood: &str, reaction: Reaction) -> LineInfo {
    LineInfo {
        groups: vec![mood_group_id(mood), reaction.group_id()],
        chat_user: "mia".into(),
        chat_message: "hi".into(),
        ..Default::default()
    }
}

fn file(dir: &tempfile::TempDir, name: &str, bytes: &[u8]) -> PathBuf {
    let path = dir.path().join(name);
    fs::write(&path, bytes).unwrap();
    path
}

#[test]
fn starter_groups_appear_once_and_survive_reopening() {
    let dir = tempfile::tempdir().unwrap();
    let first = open(&dir).groups().len();
    assert_eq!(first, 7 + 10 + 14 + 1);
    let mut lib = open(&dir);
    assert_eq!(lib.groups().len(), first);
    let id = lib.add_group(GroupKind::Outfit, "Black hoodie", GroupKind::Outfit.default_targets()).unwrap();
    assert_eq!(id, "outfit-black-hoodie");
    let lib = open(&dir);
    assert_eq!(lib.group(&id).unwrap().targets.photos, 12);
}

#[test]
fn a_missing_message_type_is_added_but_a_removed_photo_set_stays_removed() {
    let dir = tempfile::tempdir().unwrap();
    let groups = open(&dir).dir().join("groups");
    for id in [Reaction::Opinion.group_id(), "face-smirk".to_owned()] {
        std::fs::remove_file(groups.join(format!("{id}.json"))).unwrap();
    }
    let lib = open(&dir);
    assert_eq!(lib.group(&Reaction::Opinion.group_id()).unwrap().targets.lines, 80);
    assert!(lib.group("face-smirk").is_none());
}

#[test]
fn two_groups_with_the_same_name_do_not_overwrite_each_other() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let a = lib.add_group(GroupKind::Outfit, "Suit", Targets::default()).unwrap();
    let b = lib.add_group(GroupKind::Outfit, "Suit", Targets::default()).unwrap();
    assert_ne!(a, b);
    assert!(lib.add_group(GroupKind::Outfit, "   ", Targets::default()).is_err());
}

#[test]
fn a_line_in_two_groups_counts_in_both_and_is_stored_once() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    lib.add_line(&tone(3.0), 48_000, line("hype", Reaction::Gift)).unwrap();
    let lib = open(&dir);
    for id in [mood_group_id("hype"), Reaction::Gift.group_id()] {
        let c = lib.counts(&id);
        assert_eq!(c.lines, 1);
        assert!((c.seconds - 3.0).abs() < 0.01);
    }
    let wavs = fs::read_dir(dir.path().join("data/lines")).unwrap()
        .filter(|e| e.as_ref().unwrap().path().extension().unwrap() == "wav").count();
    assert_eq!(wavs, 1);
}

#[test]
fn rejected_items_stay_on_disk_but_are_not_counted() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let id = lib.add_line(&tone(2.0), 48_000, line("chill", Reaction::Normal)).unwrap();
    lib.set_status(&id, Status::Rejected).unwrap();
    let mut lib = open(&dir);
    assert_eq!(lib.counts(&mood_group_id("chill")).lines, 0);
    assert_eq!(lib.counts(&mood_group_id("chill")).rejected, 1);
    assert!(lib.path_of(lib.item(&id).unwrap()).exists());
    lib.set_status(&id, Status::Kept).unwrap();
    assert_eq!(lib.counts(&mood_group_id("chill")).lines, 1);
}

#[test]
fn importing_copies_and_leaves_the_original_alone() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let outfit = lib.add_group(GroupKind::Outfit, "Suit", Targets::default()).unwrap();
    let photo = file(&dir, "front.JPG", b"photo bytes");
    let video = file(&dir, "spin.mp4", b"video bytes");
    let report = lib.import_files(&[photo.clone(), video], &[outfit.clone()]);
    assert_eq!((report.added.len(), report.duplicates, report.failed.len()), (2, 0, 0));
    assert_eq!(fs::read(&photo).unwrap(), b"photo bytes");
    let c = lib.counts(&outfit);
    assert_eq!((c.photos, c.videos, c.lines), (1, 1, 0));
    let item = lib.item(&report.added[0]).unwrap();
    assert_eq!(item.original_name, "front.JPG");
    assert_eq!(fs::read(lib.path_of(item)).unwrap(), b"photo bytes");
}

#[test]
fn the_same_photo_twice_is_one_file_in_both_groups() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let a = lib.add_group(GroupKind::Outfit, "A", Targets::default()).unwrap();
    let b = lib.add_group(GroupKind::Outfit, "B", Targets::default()).unwrap();
    let photo = file(&dir, "x.png", b"same");
    let copy = file(&dir, "copy of x.png", b"same");
    lib.import_files(&[photo], &[a.clone()]);
    let report = lib.import_files(&[copy], &[b.clone()]);
    assert_eq!((report.added.len(), report.duplicates), (0, 1));
    assert_eq!((lib.counts(&a).photos, lib.counts(&b).photos), (1, 1));
    assert_eq!(lib.items_in(&a)[0].id, lib.items_in(&b)[0].id);
}

#[test]
fn unsupported_and_missing_files_are_reported() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let doc = file(&dir, "notes.docx", b"x");
    let report = lib.import_files(&[doc, dir.path().join("gone.jpg")], &[]);
    assert_eq!((report.added.len(), report.failed.len()), (0, 2));
    assert!(report.failed[0].contains("notes.docx"));
}

#[test]
fn one_line_in_eleven_per_mood_is_held_out() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    for _ in 0..22 {
        lib.add_line(&tone(0.1), 48_000, line("hype", Reaction::Normal)).unwrap();
    }
    lib.add_line(&tone(0.1), 48_000, line("chill", Reaction::Normal)).unwrap();
    let held = |g: &str| lib.items_in(g).iter()
        .filter(|i| i.line.as_ref().unwrap().held_out).count();
    assert_eq!(held(&mood_group_id("hype")), 2);
    assert_eq!(held(&mood_group_id("chill")), 0);
}

#[test]
fn moving_a_line_to_another_mood_keeps_its_reaction() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let id = lib.add_line(&tone(1.0), 48_000, line("hype", Reaction::Gift)).unwrap();
    lib.set_groups(&id, vec![mood_group_id("shocked"), Reaction::Gift.group_id()]).unwrap();
    let lib = open(&dir);
    assert_eq!(lib.counts(&mood_group_id("hype")).lines, 0);
    assert_eq!(lib.counts(&mood_group_id("shocked")).lines, 1);
    assert_eq!(lib.counts(&Reaction::Gift.group_id()).lines, 1);
}

#[test]
fn a_damaged_file_is_reported_and_the_rest_still_load() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let bad = lib.add_line(&tone(1.0), 48_000, line("chill", Reaction::Normal)).unwrap();
    lib.add_line(&tone(1.0), 48_000, line("chill", Reaction::Normal)).unwrap();
    fs::write(dir.path().join(format!("data/lines/{bad}.json")), "{ not json").unwrap();
    let lib = open(&dir);
    assert_eq!(lib.counts(&mood_group_id("chill")).lines, 1);
    assert_eq!(lib.problems().len(), 1);
    assert!(lib.problems()[0].contains(&bad));
}

#[test]
fn progress_follows_the_targets_that_are_set() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let g = lib.add_group(GroupKind::Outfit, "Suit",
        Targets { photos: 2, videos: 2, ..Default::default() }).unwrap();
    assert_eq!(lib.progress(&g), Some(0.0));
    let a = file(&dir, "a.jpg", b"a");
    let b = file(&dir, "b.jpg", b"b");
    let c = file(&dir, "c.jpg", b"c");
    lib.import_files(&[a, b, c], &[g.clone()]);
    // Extra photos do not make up for missing videos.
    assert_eq!(lib.progress(&g), Some(0.5));
    let free = lib.add_group(GroupKind::Outfit, "Free", Targets::default()).unwrap();
    assert_eq!(lib.progress(&free), None);
}

#[test]
fn only_empty_groups_can_be_removed() {
    let dir = tempfile::tempdir().unwrap();
    let mut lib = open(&dir);
    let a = lib.add_group(GroupKind::Outfit, "Typo", Targets::default()).unwrap();
    lib.remove_group(&a).unwrap();
    assert!(open(&dir).group(&a).is_none());
    let id = lib.add_line(&tone(1.0), 48_000, line("chill", Reaction::Normal)).unwrap();
    assert!(lib.remove_group(&mood_group_id("chill")).is_err());
    lib.set_groups(&id, vec![]).unwrap();
    assert_eq!(lib.ungrouped().len(), 1);
}

#[test]
fn a_mood_that_is_no_longer_used_goes_away_unless_it_has_answers() {
    let dir = tempfile::tempdir().unwrap();
    let whisper = || Group::new(GroupKind::Voice, "whisper", Targets { minutes: 2.0, ..Default::default() });
    let save = || std::fs::write(dir.path().join("groups/voice-whisper.json"), serde_json::to_string(&whisper()).unwrap()).unwrap();
    drop(Library::open(dir.path()).unwrap());
    save();
    let mut lib = Library::open(dir.path()).unwrap();
    assert!(lib.group("voice-whisper").is_none() && !dir.path().join("groups/voice-whisper.json").exists());

    let info = LineInfo { groups: vec!["voice-whisper".into(), Reaction::Normal.group_id()], ..Default::default() };
    save();
    lib = { drop(lib); let mut l = Library::open(dir.path()).unwrap(); l.add_group(GroupKind::Voice, "whisper", Targets { minutes: 2.0, ..Default::default() }).unwrap(); l };
    let id = lib.add_line(&[0.1; 100], 100, info).unwrap();
    for _ in 0..2 {
        lib = Library::open(dir.path()).unwrap();
        assert_eq!(lib.group("voice-whisper").unwrap().targets, Targets::default());
        assert_eq!(lib.item(&id).unwrap().groups, ["voice-whisper".to_owned(), Reaction::Normal.group_id()]);
        assert_eq!(lib.counts(&Reaction::Normal.group_id()).lines, 1);
    }
}
