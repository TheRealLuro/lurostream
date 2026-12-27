//! Clicks through the real window without opening one. Set HUB_SHOTS to a folder to also save pictures.
use egui_kittest::{Harness, kittest::Queryable};
use hub::chat::{BUNDLED, ChatBank, Planner};
use hub::library::{Library, LineInfo};
use hub::model::*;
use hub::session::{Input, Session};
use hub::audio::Speaker;
use hub::ui::{HubApp, Tab};
use hub::voice::Voice;
use std::cell::Cell;
use std::path::{Path, PathBuf};
use std::rc::Rc;

struct FakeMic(Rc<Cell<bool>>);

impl Input for FakeMic {
    fn sample_rate(&self) -> u32 { 48_000 }
    fn level(&self) -> f32 { 0.25 }
    fn seconds(&self) -> f32 { 754.0 }
    fn error(&self) -> Option<String> { None }
    fn begin_take(&self) { self.0.set(true) }
    fn end_take(&self) -> Option<Vec<f32>> { self.0.take().then(|| tone(4.2)) }
    fn take_seconds(&self) -> Option<f32> { self.0.get().then_some(4.2) }
    fn stop(self: Box<Self>) -> anyhow::Result<()> { Ok(()) }
}

fn tone(seconds: f32) -> Vec<f32> {
    (0..(48_000.0 * seconds) as usize)
        .map(|i| if i % 24_000 < 18_000 { (i as f32 * 0.05).sin() * 0.3 } else { 0.0 }).collect()
}

fn photo(dir: &Path, n: u32) -> PathBuf {
    let path = dir.join(format!("IMG_{n:04}.jpg"));
    let (w, h) = if n % 3 == 0 { (800, 500) } else { (500, 800) };
    image::RgbImage::from_fn(w, h, |x, y| image::Rgb([(x * 255 / w) as u8, (n * 37 % 255) as u8, (y * 255 / h) as u8]))
        .save(&path).unwrap();
    path
}

fn sample_library(dir: &Path) -> Library {
    let mut lib = Library::open(&dir.join("data")).unwrap();
    let hoodie = lib.add_group(GroupKind::Outfit, "Black hoodie", GroupKind::Outfit.default_targets()).unwrap();
    lib.add_group(GroupKind::Outfit, "Suit", GroupKind::Outfit.default_targets()).unwrap();
    let photos: Vec<PathBuf> = (0..7).map(|n| photo(dir, n)).collect();
    assert_eq!(lib.import_files(&photos, &[hoodie]).added.len(), 7);
    for (i, (mood, reaction, message, text)) in [
        ("hype", Reaction::Gift, "sent a Galaxy", "No way! A galaxy? You are insane, thank you so much!"),
        ("hype", Reaction::Game, "You won with one second left", ""),
        ("chill", Reaction::Normal, "coffee or energy drinks", "Coffee. Always coffee."),
        ("annoyed", Reaction::Troll, "skill issue", ""),
    ].into_iter().enumerate() {
        let id = lib.add_line(&tone(3.0 + i as f32), 48_000, LineInfo {
            groups: vec![mood_group_id(mood), reaction.group_id()],
            chat_user: "lunaa".into(),
            chat_message: message.into(),
            warnings: if i == 1 { vec!["Background noise between words.".into()] } else { vec![] },
            ..Default::default()
        }).unwrap();
        lib.set_text(&id, text, false).unwrap();
    }
    lib
}

fn app(dir: &Path) -> Harness<'static, HubApp> {
    let lib = sample_library(dir);
    let mut h = Harness::builder().with_size([1320.0, 860.0]).wgpu()
        .build_eframe(move |cc| HubApp::new(&cc.egui_ctx, lib));
    h.state_mut().use_for_live(None, vec![speaker("Headphones (HyperX Cloud III)", true)]);
    h.run_steps(3);
    h
}

fn start_fake_session(h: &mut Harness<'static, HubApp>) {
    let app = h.state_mut();
    let planner = Planner::new(ChatBank::parse(BUNDLED).unwrap(), &app.lib, 42);
    app.session = Some(Session::new("test".into(), Box::new(FakeMic(Default::default())), planner, &app.lib));
    app.session.as_mut().unwrap().set_mood("hype");
    h.run_steps(3);
}

/// Scrolls to something if needed, then clicks it, as a person would.
fn click(h: &mut Harness<'static, HubApp>, label: &str) {
    h.get_by_label(label).scroll_to_me();
    h.run_steps(8);
    h.get_by_label(label).click();
    h.run_steps(3);
}

fn shot(h: &mut Harness<'static, HubApp>, name: &str) {
    let Ok(dir) = std::env::var("HUB_SHOTS") else { return };
    // Previews are made in the background.
    for _ in 0..20 {
        std::thread::sleep(std::time::Duration::from_millis(40));
        h.run_steps(1);
    }
    h.render().unwrap().save(Path::new(&dir).join(format!("{name}.png"))).unwrap();
}

#[test]
fn collect_records_answers_with_the_keyboard() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    click(&mut h, "Collect");
    shot(&mut h, "collect-start");
    start_fake_session(&mut h);
    let before = h.state().lib.items().count();

    h.key_press(egui::Key::Space);
    h.run_steps(2);
    assert!(h.state().session.as_ref().unwrap().is_answering());
    shot(&mut h, "collect-recording");
    h.key_press(egui::Key::Space);
    h.run_steps(2);
    assert_eq!(h.state().lib.items().count(), before + 1);
    assert!(h.query_by_label("Sounds clean").is_some());
    shot(&mut h, "collect-saved");

    h.key_press(egui::Key::Num4);
    h.run_steps(2);
    assert_eq!(h.state().session.as_ref().unwrap().scene.mood, "annoyed");

    h.key_press(egui::Key::R);
    h.run_steps(2);
    assert_eq!(h.state().session.as_ref().unwrap().scene.mood, "hype");
    assert_eq!(h.state().lib.items().filter(|i| i.status == Status::Rejected).count(), 1);

    h.get_by_label("End session").click();
    h.run_steps(2);
    assert!(h.state().session.is_none());
}

/// Presses a button that may be outside the visible part.
fn press(h: &mut Harness<'static, HubApp>, role: egui::accesskit::Role, label: &str) {
    h.get_by_role_and_label(role, label).scroll_to_me();
    h.run_steps(8);
    h.get_by_role_and_label(role, label).click();
    h.run_steps(3);
}

#[test]
fn the_checklist_leads_to_what_is_missing_and_counts_by_itself() {
    use egui::accesskit::Role;
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    assert_eq!(h.state().tab, Tab::Checklist);
    // The sample has four answers, so the mic test is done and the first session is next.
    h.get_by_label("0:07 / 2:20");
    h.get_by_label("7 / 144");
    shot(&mut h, "checklist-voice");

    // A new answer shows up without pressing anything.
    let groups = vec![mood_group_id("hype"), Reaction::Normal.group_id()];
    h.state_mut().lib.add_line(&tone(5.0), 48_000, LineInfo { groups, ..Default::default() }).unwrap();
    h.run_steps(2);
    h.get_by_label("0:12 / 2:20");

    press(&mut h, Role::Button, "Show Outfits");
    h.get_by_label("7 / 12 photos, 0 / 1 video");
    press(&mut h, Role::Button, "New outfit");
    h.get_by_label("Name").type_text("Red jacket");
    h.run_steps(2);
    press(&mut h, Role::Button, "Create");
    let id = "outfit-red-jacket";
    assert_eq!(h.state().lib.group(id).unwrap().name, "Red jacket");
    h.get_by_label("3 / 3 outfits");
    h.state_mut().start_import(vec![photo(dir.path(), 50), photo(dir.path(), 51)], id);
    h.run_steps(5);
    h.get_by_label("2 / 12 photos, 0 / 1 video");
    shot(&mut h, "checklist-outfits");

    press(&mut h, Role::Button, "Show Body");
    press(&mut h, Role::TextInput, "Your height");
    h.get_by_role_and_label(Role::TextInput, "Your height").type_text("180 cm");
    h.run_steps(2);
    h.key_press(egui::Key::Enter);
    h.run_steps(3);
    let saved = std::fs::read_to_string(dir.path().join("data/settings.json")).unwrap();
    assert!(saved.contains("180 cm"));

    press(&mut h, Role::Button, "Hide Outfits");
    press(&mut h, Role::Button, "Hide Body");
    press(&mut h, Role::Button, "Hide First recording session");
    press(&mut h, Role::Button, "Show Face");
    shot(&mut h, "checklist-face");
    h.set_size(egui::vec2(1000.0, 640.0));
    h.run_steps(4);
    h.get_by_label("Laughing").scroll_to_me();
    h.run_steps(8);
    shot(&mut h, "checklist-small-window");
    h.set_size(egui::vec2(1320.0, 860.0));
    h.run_steps(4);

    press(&mut h, Role::Button, "Show Check your answers");
    press(&mut h, Role::Button, "Listen");
    assert_eq!(h.state().tab, Tab::Data);
    let id = h.state().lib.items().find(|i| i.line.as_ref().is_some_and(|l| l.needs_listen())).unwrap().id.clone();
    press(&mut h, Role::Button, &format!("Open line {id}"));
    press(&mut h, Role::Button, "Sounds fine, keep it");
    h.get_by_label("None left.");

    click(&mut h, "Checklist");
    press(&mut h, Role::Button, "Record");
    assert_eq!(h.state().tab, Tab::Collect);
}

#[test]
fn a_new_outfit_can_be_made_and_filled() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    click(&mut h, "Data");
    assert_eq!(h.state().tab, Tab::Data);
    shot(&mut h, "data-everything");

    // Fold the two long sections, so Outfits is in view.
    click(&mut h, "▾ Voice moods");
    click(&mut h, "▾ Reactions");
    h.get_all_by_label("Add").next().unwrap().click();
    h.run_steps(3);
    assert!(h.query_by_label("New outfit").is_some());
    h.get_by_label("Name").type_text("Red jacket");
    h.run_steps(2);
    shot(&mut h, "data-new-outfit");
    h.get_by_label("Create").click();
    h.run_steps(3);
    let id = "outfit-red-jacket";
    assert_eq!(h.state().lib.group(id).unwrap().name, "Red jacket");

    let files = vec![photo(dir.path(), 50), photo(dir.path(), 51), dir.path().join("missing.jpg")];
    h.state_mut().start_import(files, id);
    h.run_steps(6);
    assert_eq!(h.state().lib.counts(id).photos, 2);
    assert!(h.query_by_label_contains("missing.jpg").is_some());
}

#[test]
fn photos_and_lines_open_and_can_be_regrouped_and_rejected() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    h.state_mut().tab = Tab::Data;
    h.run_steps(2);
    click(&mut h, "Open Black hoodie");
    click(&mut h, "Open IMG_0003.jpg");
    shot(&mut h, "data-outfit");
    h.get_by_role_and_label(egui::accesskit::Role::ComboBox, "Groups").click();
    h.run_steps(3);
    // The list on the left has a Suit too, so take the one in the menu.
    h.get_all_by_label("Suit").last().unwrap().click();
    h.run_steps(3);
    assert_eq!(h.state().lib.counts("outfit-suit").photos, 1);
    assert_eq!(h.state().lib.counts("outfit-black-hoodie").photos, 7);
    h.get_by_label("Reject").click();
    h.run_steps(2);
    assert_eq!(h.state().lib.counts("outfit-black-hoodie").photos, 6);

    h.state_mut().open_group("voice-hype");
    h.run_steps(2);
    let id = h.state().lib.items_in("voice-hype")[0].id.clone();
    h.get_by_label(&format!("Open line {id}")).click();
    h.run_steps(3);
    assert!(h.query_by_label("What you said").is_some());
    shot(&mut h, "data-lines");
}

/// Stands in for the voice: "speaks" at once and makes no sound.
fn silent_voice(dir: &Path) -> Voice {
    let code = "import sys,json\nprint(json.dumps({'ready':True}),flush=True)\nfor l in sys.stdin:\n r=json.loads(l)\n if 'id' in r: print(json.dumps({'id':r['id'],'done':True,'first':0.02,'seconds':3.4}),flush=True)";
    let mut cmd = std::process::Command::new("python");
    cmd.args(["-I", "-c", code]);
    Voice::start_with(cmd, dir.join("voice.log")).unwrap()
}

fn speaker(name: &str, is_default: bool) -> Speaker {
    Speaker { id: name.into(), name: name.into(), is_default }
}

#[test]
fn live_explains_the_obs_microphone_and_speaks_a_typed_line() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    h.state_mut().use_for_live(None, vec![speaker("Headphones (HyperX Cloud III)", true)]);
    click(&mut h, "Live");
    h.get_by_label("Not set up yet");
    shot(&mut h, "live-no-cable");

    h.state_mut().use_for_live(Some(silent_voice(dir.path())), vec![
        speaker("Headphones (HyperX Cloud III)", true),
        speaker("CABLE Input (VB-Audio Virtual Cable)", false),
    ]);
    for _ in 0..200 {
        std::thread::sleep(std::time::Duration::from_millis(20));
        h.run_steps(1);
        if h.query_by_label("Ready").is_some() { break; }
    }
    h.get_by_label("CABLE Output");
    h.get_by_label("Line").click();
    h.run_steps(2);
    h.get_by_label("Line").type_text("No way, a galaxy?");
    h.run_steps(2);
    click(&mut h, "Hype");
    click(&mut h, "Speak");
    for _ in 0..100 {
        std::thread::sleep(std::time::Duration::from_millis(20));
        h.run_steps(1);
        if h.query_by_label("3.4 s long, first sound after 0.02 s").is_some() { break; }
    }
    h.get_by_label("3.4 s long, first sound after 0.02 s");
    shot(&mut h, "live-spoken");
}
