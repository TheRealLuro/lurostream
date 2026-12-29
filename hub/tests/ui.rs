//! Clicks through the real window without opening one. Set HUB_SHOTS to a folder to also save pictures.
use egui_kittest::{Harness, kittest::Queryable};
use hub::camera::{Film, PREVIEW, Rolling};
use hub::chat::{BUNDLED, ChatBank, ChatEvent, Planner, Turn};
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

struct FakeFilm(Rolling);

impl Film for FakeFilm {
    fn rolling(&self) -> Rolling { self.0.clone() }
    fn picture(&self) -> Option<(u64, Vec<u8>)> {
        let [w, h] = PREVIEW;
        Some((1, (0..w * h).flat_map(|i| [(i % w * 255 / w) as u8, 120, (i / w * 255 / h) as u8, 255]).collect()))
    }
    fn file(&self) -> Option<String> { Some("test.mkv".into()) }
    fn speed(&self) -> Option<f32> { Some(21.4) }
    fn lost(&self) -> u32 { 0 }
    fn stop(self: Box<Self>) -> anyhow::Result<()> { Ok(()) }
}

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
        ("hype", Reaction::GameGood, "You won with one second left", ""),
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
    let s = app.session.as_mut().unwrap();
    s.set_mood("hype");
    s.turn = Turn::new(vec![event("frostbyte", "sent a Galaxy", Reaction::Gift)]);
    h.run_steps(3);
}

fn event(user: &str, text: &str, reaction: Reaction) -> ChatEvent {
    ChatEvent { user: user.into(), text: text.into(), reaction }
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
fn an_answer_on_camera_counts_for_the_outfit() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    click(&mut h, "Collect");
    start_fake_session(&mut h);
    let film = |h: &mut Harness<'static, HubApp>, r| h.state_mut().session.as_mut().unwrap().film = Some(Box::new(FakeFilm(r)));
    h.state_mut().session.as_mut().unwrap().outfit = Some("outfit-suit".into());

    // Nothing starts while the camera is still opening.
    film(&mut h, Rolling::Starting);
    h.run_steps(2);
    assert!(h.query_by_label("Starting camera").is_some());
    h.key_press(egui::Key::Space);
    h.run_steps(2);
    assert!(!h.state().session.as_ref().unwrap().is_answering());

    film(&mut h, Rolling::Yes);
    h.key_press(egui::Key::Space);
    h.run_steps(2);
    assert!(h.query_by_label_contains("Only 21 pictures a second").is_some());
    shot(&mut h, "collect-filming");
    h.key_press(egui::Key::Space);
    h.run_steps(2);
    assert!(h.query_by_label("On video").is_some());
    assert!((h.state().lib.counts("outfit-suit").filmed - 4.2).abs() < 0.01);

    film(&mut h, Rolling::No("The camera is not connected.".into()));
    h.run_steps(2);
    shot(&mut h, "collect-camera-gone");
    h.state_mut().session = None;
    h.state_mut().tab = Tab::Checklist;
    h.run_steps(3);
    click(&mut h, "Show Outfits");
    h.get_by_label("Suit, talking").scroll_to_me();
    h.run_steps(8);
    h.get_by_label("0:04 / 5:00");
    shot(&mut h, "checklist-filmed");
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

    h.state_mut().session.as_mut().unwrap().turn = Turn {
        mood: Some("shocked".into()),
        ..Turn::new(vec![event("mia.plays", "reset the entire game", Reaction::GameBad)])
    };
    h.run_steps(2);
    shot(&mut h, "collect-game");

    // Of three messages, one is answered and the other two are remembered.
    h.state_mut().session.as_mut().unwrap().turn = Turn::new(vec![
        event("mia.plays", "whats a hill you will die on", Reaction::Opinion),
        event("cloudnine", "whats the plan for today", Reaction::Normal),
        event("bri.ann", "are microtransactions ruining games", Reaction::Opinion),
    ]);
    h.run_steps(2);
    shot(&mut h, "collect-choose");
    h.key_press(egui::Key::W);
    h.run_steps(2);
    assert!(h.state().session.as_ref().unwrap().is_answering());
    // The session goes on while another tab is open.
    h.state_mut().tab = Tab::Checklist;
    h.run_steps(2);
    h.state_mut().tab = Tab::Collect;
    h.run_steps(2);
    h.key_press(egui::Key::Space);
    h.run_steps(2);
    let id = h.state().session.as_ref().unwrap().last.as_ref().unwrap().item_id.clone();
    let line = h.state().lib.item(&id).unwrap().line.clone().unwrap();
    assert_eq!((line.chat_message.as_str(), line.passed_over.len()), ("whats the plan for today", 2));

    h.get_by_label("End session").click();
    h.run_steps(2);
    assert!(h.state().session.is_none());
}

#[test]
fn a_talk_with_a_friend_is_recorded_and_answered() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    click(&mut h, "Collect");
    h.get_by_label("Just talk");
    assert!(h.query_by_label("Edit chat messages").is_none());
    shot(&mut h, "talk-start");

    let code = "import sys,json\np=lambda **k: print(json.dumps(k),flush=True)\np(ready=True,thinks=True,sayings={'you know what':18,'oh my gosh':19,'whatever':8})\nfor l in sys.stdin:\n r=json.loads(l);i=r['id']\n if r.get('open'): p(id=i,user='kittycannon',say='which game made you the angriest and what happened',mood='annoyed')\n else: p(id=i,heard='Oh my gosh, the one with the hammer. I was at the top, and then I sneezed.'); p(sayings={'you know what':18,'oh my gosh':20,'whatever':8,'on my mama':3}); p(id=i,user='kittycannon',say='you lost it all because of a sneeze. what did you do in that second',mood='annoyed')";
    let mut cmd = std::process::Command::new("python");
    cmd.args(["-I", "-c", code]);
    let state = h.state_mut();
    state.use_friend(hub::friend::Friend::start_with(cmd, dir.path().join("friend.log")).unwrap());
    let planner = Planner::new(ChatBank::parse(BUNDLED).unwrap(), &state.lib, 42);
    state.session = Some(Session::talk("test".into(), Box::new(FakeMic(Default::default())), planner, &state.lib, false));
    h.run_steps(1);
    shot(&mut h, "talk-calling");
    let until = |h: &mut Harness<'static, HubApp>, label: &str| {
        for _ in 0..400 {
            if h.query_all_by_label(label).next().is_some() {
                return;
            }
            std::thread::sleep(std::time::Duration::from_millis(20));
            h.run_steps(1);
        }
        panic!("{label} never came up");
    };
    until(&mut h, "which game made you the angriest and what happened");
    h.key_press(egui::Key::Space);
    h.run_steps(3);
    h.get_by_label("Listening");
    shot(&mut h, "talk-listening");
    h.key_press(egui::Key::Space);
    h.run_steps(2);
    until(&mut h, "you lost it all because of a sneeze. what did you do in that second");
    h.get_by_label("on my mama  3");
    h.key_press(egui::Key::Num1);
    h.run_steps(3);
    let id = h.state().session.as_ref().unwrap().last.as_ref().unwrap().item_id.clone();
    assert_eq!(h.state().lib.item(&id).unwrap().groups, vec![mood_group_id(MOODS[0]), Reaction::Talk.group_id()]);
    shot(&mut h, "talk-answered");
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
    // The sample has four answers, so the mic test is done and part 1 is next.
    h.get_by_label("Record part 1 of 3");
    h.get_by_label("0:18 / 18:20");
    h.get_by_label("0:07 / 7:00");
    h.get_by_label("0:00 / 15:00, 7 / 36 photos, 0 / 3 videos");
    // The next step must not push the list out of sight.
    assert!(h.get_by_role_and_label(Role::Button, "Hide Voice and personality").rect().top() < 330.0);
    shot(&mut h, "checklist-voice");

    // A new answer shows up without pressing anything.
    let groups = vec![mood_group_id("hype"), Reaction::Normal.group_id()];
    h.state_mut().lib.add_line(&tone(5.0), 48_000, LineInfo { groups, ..Default::default() }).unwrap();
    h.run_steps(2);
    h.get_by_label("0:12 / 7:00");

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
    press(&mut h, Role::Button, "Hide Voice and personality");
    press(&mut h, Role::Button, "Show Face");
    shot(&mut h, "checklist-face");
    h.set_size(egui::vec2(1000.0, 640.0));
    h.run_steps(4);
    h.get_by_label("Laughing").scroll_to_me();
    h.run_steps(8);
    shot(&mut h, "checklist-small-window");
    h.set_size(egui::vec2(1320.0, 860.0));
    h.run_steps(4);

    press(&mut h, Role::Button, "Show Voice and personality");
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

    press(&mut h, egui::accesskit::Role::Button, "Show Outfits");
    press(&mut h, egui::accesskit::Role::Button, "New outfit");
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
    press(&mut h, egui::accesskit::Role::Button, "Show Outfits");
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

    // A trained voice shows up by itself and is picked first.
    std::fs::create_dir_all(dir.path().join("data/voices")).unwrap();
    std::fs::write(dir.path().join("data/voices/My voice 1.gguf"), "x").unwrap();
    h.state_mut().look_for_voices();
    h.run_steps(2);
    use egui::accesskit::Role;
    h.get_by_role_and_label(Role::ComboBox, "Voice");
    h.get_by_value("My voice 1");
    h.get_by_label("Talk faster").scroll_to_me();
    h.run_steps(3);
    h.get_by_label("Talk faster").click();
    h.run_steps(2);
    assert!(std::fs::read_to_string(dir.path().join("data/settings.json")).unwrap().contains("\"fast_voice\": true"));
    h.get_by_label("Talk faster").scroll_to_me();
    h.run_steps(3);
    h.get_by_label("Talk faster").click();
    h.run_steps(2);
    shot(&mut h, "live-trained");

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

#[test]
fn luro_reacts_to_the_fake_chat_and_the_voice_says_it() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    h.state_mut().use_for_live(Some(silent_voice(dir.path())), vec![speaker("Headphones (HyperX Cloud III)", true)]);
    click(&mut h, "Live");
    h.get_by_label("Start Luro");
    let code = "import sys,json\nprint(json.dumps({'ready':True}),flush=True)\nfor l in sys.stdin:\n r=json.loads(l)\n print(json.dumps({'id':r['id'],'mood':'annoyed','speed':'fast','text':'Bro... Are we serious?'}),flush=True)";
    let mut cmd = std::process::Command::new("python");
    cmd.args(["-I", "-c", code]);
    h.state_mut().use_for_reacting(Some(hub::brain::Brain::start_with(cmd, dir.path().join("luro.log")).unwrap()));
    let until = |h: &mut Harness<'_, HubApp>, label: &str| {
        for _ in 0..200 {
            std::thread::sleep(std::time::Duration::from_millis(20));
            h.run_steps(1);
            if h.query_by_label(label).is_some() { return; }
        }
        panic!("never saw {label}");
    };
    until(&mut h, "Ready");
    until(&mut h, "Answer it");
    click(&mut h, "Another one");
    click(&mut h, "Answer it");
    until(&mut h, "Bro... Are we serious?");
    until(&mut h, "3.4 s long, first sound after 0.02 s");
    shot(&mut h, "live-react");

    // Without the voice the answer is only shown.
    click(&mut h, "Turn voice off");
    click(&mut h, "Answer it");
    until(&mut h, "Start the voice to hear it");
    click(&mut h, "Turn Luro off");
    h.get_by_label("Start Luro");
}

#[test]
fn the_stream_shows_what_it_says_and_takes_comments() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    click(&mut h, "Live");
    h.get_by_label("Start the stream");
    h.get_by_label("Upright, for TikTok");
    // A stream program opens the picture itself, so it needs the link and the size.
    click(&mut h, "OBS or TikTok LIVE Studio");
    h.get_by_label(hub::games::TIKTOK_LINK);
    h.get_by_label("What each gift does");
    h.get_by_label("3. Turn on Custom resolution: 720 wide, 1280 high. Then pull its edges until it covers the whole picture.");
    // Made-up viewers have no place on a real live, so it says so.
    assert!(h.query_by_label_contains("These gifts and comments are made up").is_some());
    shot(&mut h, "stream-link");
    // Music has its own box. Without the cable it says what is missing, and without a program there is nothing to send.
    h.get_by_label_contains("Music needs the free VB-CABLE");
    h.state_mut().use_for_live(None, vec![speaker("CABLE Input (VB-Audio Virtual Cable)", false)]);
    h.run_steps(5);
    h.get_by_role_and_label(egui::accesskit::Role::Slider, "Volume");
    h.get_by_value("Pick a program");
    h.get_by_label("Send music to the stream").scroll_to_me();
    h.run_steps(20);
    shot(&mut h, "stream-music");
    click(&mut h, "Send music to the stream");
    assert!(h.query_by_label("Stop the music").is_none());
    click(&mut h, "Use OBS instead");
    h.run_steps(20);
    h.get_by_label(&format!("{}?sound=game", hub::games::STREAM_LINK));
    h.get_by_label("http://127.0.0.1:7410/voice");
    click(&mut h, "A window");
    assert!(h.query_by_label("http://127.0.0.1:7410/voice").is_none());
    // With real viewers it needs the owner's name, and says nothing about made-up ones.
    click(&mut h, "Real, from my TikTok LIVE");
    assert!(h.query_by_label_contains("These gifts and comments are made up").is_none() && h.query_by_label("Fake chat comments").is_none());
    h.get_by_label("Your TikTok name:");
    shot(&mut h, "stream-real");
    click(&mut h, "Made up, to practice");
    // One click sets everything for TikTok.
    click(&mut h, "Quick start for TikTok");
    h.get_by_label("Train your voice first. The stream talks with your own voice.");
    click(&mut h, "Dismiss");
    h.get_by_label("1. Click Add source, then Link.");
    h.get_by_label("Your TikTok name:"); // never made-up viewers in a LIVE
    click(&mut h, "Made up, to practice");
    click(&mut h, "A window");
    // Without a trained voice it says so, and opens nothing.
    click(&mut h, "Start the stream");
    h.get_by_label("Train your voice first. The stream talks with your own voice.");
    click(&mut h, "Dismiss");
    let code = "import sys,json\np=lambda **k: print(json.dumps(k),flush=True)\np(ready=True)\np(said=dict(id=1,mood='shocked',text='Mia! Are we serious right now?',about='gift',to='Mia sent a Doughnut'))\np(said=dict(id=2,mood='laughing',text='That did nothing, bro.',about='survived',to='Push ran out'))\np(error='it was cut off')\nfor l in sys.stdin:\n c=json.loads(l)['chat']\n p(said=dict(id=3,mood='chill',text='You said '+c['text'],about='chat',to=c['user']))";
    let mut cmd = std::process::Command::new("python");
    cmd.args(["-I", "-c", code]);
    h.state_mut().use_for_talking(Some(hub::talk::Talk::start_with(cmd, dir.path().join("talk.log")).unwrap()));
    let until = |h: &mut Harness<'_, HubApp>, label: &str| {
        for _ in 0..200 {
            std::thread::sleep(std::time::Duration::from_millis(20));
            h.run_steps(1);
            if h.query_by_label(label).is_some() { return; }
        }
        panic!("never saw {label}");
    };
    until(&mut h, "Mia! Are we serious right now?");
    until(&mut h, "That did nothing, bro.");
    until(&mut h, "One line did not work out. it was cut off");
    h.get_by_label("Write a comment as a viewer").focus();
    h.run_steps(2);
    h.get_by_label("Write a comment as a viewer").type_text("hi bro");
    h.run_steps(2);
    h.key_press(egui::Key::Enter);
    until(&mut h, "You said hi bro");
    shot(&mut h, "stream");
    click(&mut h, "Stop the stream");
    h.get_by_label("Start the stream");
}

/// Answers like a worker: reads a JSON request a line and writes what `reply` makes of it.
fn worker(reply: &str) -> std::process::Command {
    let mut cmd = std::process::Command::new("python");
    cmd.args(["-I", "-c", &format!("import sys,json,base64\nprint(json.dumps({{'ready':True}}),flush=True)\nfor l in sys.stdin:\n r=json.loads(l)\n {reply}")]);
    cmd
}

#[test]
fn the_twin_needs_its_body_first() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    click(&mut h, "Twin");
    h.get_by_label("Your 3D body has not been built on this PC yet.");
}

/// Uses the owner's own body. Skipped where it has not been built.
#[test]
fn the_twin_hears_answers_and_moves() {
    let body = Path::new(env!("CARGO_MANIFEST_DIR")).join("../data/avatar/live/avatar.bin");
    if !body.exists() { return; }
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    std::fs::create_dir_all(dir.path().join("data/avatar/live")).unwrap();
    std::fs::copy(body, dir.path().join("data/avatar/live/avatar.bin")).unwrap();
    // It speaks with the owner's voice, even if the Live screen was never opened.
    std::fs::create_dir_all(dir.path().join("data/voices")).unwrap();
    std::fs::write(dir.path().join("data/voices/My voice 1.gguf"), "x").unwrap();
    click(&mut h, "Twin");
    h.get_by_label("Starts My voice 1 and Luro. They use about 10 GB of graphics memory.");
    h.get_by_label("Wake it up");
    for label in ["Black", "Tan", "Grey", "Shocked", "Hands up", "Grey model", "Green screen", "Copy my talking video", "Reset view"] {
        click(&mut h, label);
    }
    assert_eq!(h.state().twin_is(), "asleep");

    // Two seconds of a tone for every line, so the mouth has something to follow.
    let voice = "if 'id' in r: print(json.dumps({'id':r['id'],'rate':24000,'pcm':base64.b64encode(b'\\x00\\x20\\x00\\xe0'*24000).decode()}),flush=True); print(json.dumps({'id':r['id'],'done':True,'first':0.02,'seconds':2.0}),flush=True)";
    h.state_mut().use_for_live(Some(Voice::start_with(worker(voice), dir.path().join("voice.log")).unwrap()), vec![]);
    let luro = "print(json.dumps({'id':r['id'],'mood':'hype','speed':'fast','text':'You said '+r['message']}),flush=True)";
    h.state_mut().use_for_reacting(Some(hub::brain::Brain::start_with(worker(luro), dir.path().join("luro.log")).unwrap()));
    let ears = "print(json.dumps({'id':r['id'],'text':'what a night'}),flush=True)";
    h.state_mut().use_for_hearing(Some(hub::transcribe::Transcriber::listen_with(worker(ears), dir.path().join("ears.log")).unwrap()));
    let until = |h: &mut Harness<'_, HubApp>, what: &str| {
        for _ in 0..300 {
            std::thread::sleep(std::time::Duration::from_millis(15));
            h.run_steps(1);
            if h.state().twin_is() == what || h.query_by_label(what).is_some() { return; }
        }
        panic!("never saw {what}, it is {}", h.state().twin_is());
    };
    until(&mut h, "awake");
    h.state_mut().tell("hello there");
    until(&mut h, "You said hello there");
    until(&mut h, "talking");
    shot(&mut h, "twin-talking");

    // Something newer cuts it off at once.
    let clip = dir.path().join("data/heard.wav");
    std::fs::write(&clip, "x").unwrap();
    h.state_mut().listen_to(clip.clone());
    until(&mut h, "You said what a night");
    assert!(!clip.exists(), "what the owner said is not kept");
    until(&mut h, "awake");

    // The fake chat is answered without being asked, until that is turned off.
    click(&mut h, "Answer fake chat");
    until(&mut h, "talking");
    click(&mut h, "Sleep");
    assert_eq!(h.state().twin_is(), "asleep");
    h.get_by_label("Wake it up");
}

/// Sends pictures the way the live worker does: a new one for each that was shown, and a first one for each line.
const PICTURES: &str = "import sys,json,struct
o=sys.stdout.buffer
n=0; turn=0; seen=open(sys.argv[1],'a')
def s(k,d): o.write(k+struct.pack('<I',len(d))+d); o.flush()
def p():
 global n
 s(b'P',struct.pack('<II',n,turn)+struct.pack('<72f',*[.5]*72)+bytes([40*(n%6),120,200])*(16*9)); n+=1
s(b'J',json.dumps({'ready':True,'size':[16,9]}).encode())
for i in range(5): p()
known=set()
for l in sys.stdin:
 r=json.loads(l)
 if 'shown' in r: p()
 elif 'stop' in r: turn+=1; n=r['stop']+1; [p() for i in range(5)]
 elif 'pcm' in r and r['id'] not in known: known.add(r['id']); s(b'J',json.dumps({'id':r['id'],'starts':n,'turn':turn}).encode())
 if 'shown' not in r: r.pop('pcm',0); print(json.dumps(r),file=seen,flush=True)
";

#[test]
fn the_real_picture_speaks_with_the_voice() {
    let dir = tempfile::tempdir().unwrap();
    let live = dir.path().join("data/avatar/real/live");
    std::fs::create_dir_all(&live).unwrap();
    for (name, long) in [("grey", 9), ("tan", 1)] {
        std::fs::write(live.join(format!("{name}.frames")), vec![0; long]).unwrap();
        std::fs::write(live.join(format!("{name}.npz")), "x").unwrap();
        image::RgbImage::from_pixel(32, 18, image::Rgb([90, 60, 200])).save(live.join(format!("{name}.jpg"))).unwrap();
    }
    let mut h = app(dir.path());
    click(&mut h, "Twin");
    // Seen before anything runs, and no 3D body is needed for it.
    h.get_by_label("Your twin");
    h.get_by_label_contains("Luro and the live picture.");
    assert!(h.query_by_label("Gesture").is_none());
    click(&mut h, "3D model");
    h.get_by_label("Your 3D body has not been built on this PC yet.");
    click(&mut h, "Back to the real me");
    shot(&mut h, "twin-real-asleep");

    let told = dir.path().join("told");
    let mut pictures = std::process::Command::new("python");
    pictures.args(["-I", "-c", PICTURES]).arg(&told);
    h.state_mut().use_for_picture(Some(hub::face::Face::start_with(pictures, dir.path().join("face.log")).unwrap()));
    let voice = "if 'id' in r: print(json.dumps({'id':r['id'],'rate':24000,'pcm':base64.b64encode(b'\\x00\\x20\\x00\\xe0'*12000).decode()}),flush=True); print(json.dumps({'id':r['id'],'done':True,'first':0.02,'seconds':1.0}),flush=True)";
    h.state_mut().use_for_live(Some(Voice::start_with(worker(voice), dir.path().join("voice.log")).unwrap()), vec![]);
    let luro = "print(json.dumps({'id':r['id'],'mood':'hype','speed':'fast','text':'You said '+r['message']}),flush=True)";
    h.state_mut().use_for_reacting(Some(hub::brain::Brain::start_with(worker(luro), dir.path().join("luro.log")).unwrap()));
    let until = |h: &mut Harness<'_, HubApp>, what: &str| {
        // Starting the three helpers takes a while when the PC is busy.
        let end = std::time::Instant::now() + std::time::Duration::from_secs(20);
        while std::time::Instant::now() < end {
            std::thread::sleep(std::time::Duration::from_millis(10));
            h.run_steps(1);
            if h.state().twin_is() == what { return; }
        }
        panic!("never {what}, it is {}", h.state().twin_is());
    };
    until(&mut h, "awake");
    click(&mut h, "Tan");
    h.state_mut().tell("hello there");
    until(&mut h, "talking");
    // Something newer cuts it off, and is answered in its place.
    h.state_mut().tell("wait");
    assert_ne!(h.state().twin_is(), "talking");
    until(&mut h, "talking");
    // Not sooner: on a busy PC a picture takes longer than the first answer, and then there is nothing left to cut off.
    shot(&mut h, "twin-real");
    until(&mut h, "awake");
    for part in [r#"{"look": "tan"}"#, r#""mood": "hype""#, r#""done": true"#, r#"{"stop": "#] {
        // The helper writes these down in its own time, which is late when the PC is busy.
        let end = std::time::Instant::now() + std::time::Duration::from_secs(20);
        while !std::fs::read_to_string(&told).unwrap().contains(part) {
            assert!(std::time::Instant::now() < end, "{part} is missing in {}", std::fs::read_to_string(&told).unwrap());
            std::thread::sleep(std::time::Duration::from_millis(20));
        }
    }

    // On another screen the voice does not wait for a picture nobody sees.
    click(&mut h, "Live");
    h.state_mut().tell("still there");
    until(&mut h, "talking");
    assert_eq!(std::fs::read_to_string(dir.path().join("told")).unwrap().matches("\"id\": 2").count(), 0);
    click(&mut h, "Twin");
    // Without the live picture the voice goes on.
    h.state_mut().use_for_picture(None);
    until(&mut h, "awake");
    h.state_mut().tell("again");
    until(&mut h, "talking");
}

#[test]
fn a_new_voice_is_trained_and_compared_without_names() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    let data = dir.path().join("data");
    h.get_by_label("Train").click();
    h.run_steps(3);
    h.get_by_label("Train My voice 1");
    h.get_by_label("2 answers have no text yet and will be left out.");
    assert!(h.query_by_label("Which one sounds more like you?").is_none());

    let mut worker = std::process::Command::new("python");
    worker.args(["-I", "-c", "import time;print('{\"share\":0.45,\"doing\":\"Learning your voice, round 6 of 12\",\"left\":410}',flush=True);time.sleep(60)"]);
    let running = hub::train::Training::start_with(worker, "My voice 2", data.join("training.log")).unwrap();
    h.state_mut().use_for_training(Some(running));
    let start = std::time::Instant::now();
    while h.query_by_label("about 7 min left").is_none() && start.elapsed().as_secs() < 20 {
        std::thread::sleep(std::time::Duration::from_millis(50));
        h.run_steps(1);
    }
    h.get_by_label("Learning your voice, round 6 of 12");
    shot(&mut h, "train-running");
    h.get_by_label("Stop training").click();
    h.run_steps(3);
    assert!(h.query_by_label("Stop training").is_none());

    let made = data.join("voices/made/My voice 2");
    std::fs::create_dir_all(&made).unwrap();
    let takes = serde_json::json!({ "My voice 1B": "a.wav", "My voice 2": "b.wav" });
    let line = |mood: &str, text: &str, real: Option<&str>| serde_json::json!({ "mood": mood, "text": text, "real": real, "takes": takes,
        "beside": if real.is_some() { serde_json::json!({ "My voice 1B": { "speed": 0.11, "pitch": 2.0 }, "My voice 2": { "speed": -0.02, "pitch": 0.3 } }) } else { serde_json::json!({}) } });
    std::fs::write(made.join("compare.json"), serde_json::json!({
        "voices": { "My voice 1B": { "all": 0.88, "voice": 0.95, "range": 0.71, "melody": 0.93, "energy": 0.9, "pace": 0.85, "pauses": 0.31, "words": 0.97 },
                    "My voice 2": { "all": 0.93, "voice": 0.98, "range": 0.86, "melody": 0.95, "energy": 0.91, "pace": 0.88, "pauses": 0.62, "words": 0.99 } },
        "cosine": { "you": 0.86, "somebody else": 0.2, "My voice 1B": 0.83, "My voice 2": 0.85 },
        "give": { "voice": 0.05, "range": 0.09, "melody": 0.1, "energy": 0.08 },
        "lines": [line("hype", "Let's go! We actually did it!", None), line("chill", "Honestly, it depends on the game.", None),
                  line("annoyed", "Mods, ban that guy.", Some("c.wav"))] }).to_string()).unwrap();
    h.state_mut().use_for_training(None);
    h.run_steps(3);
    assert!(h.query_by_label("My voice 1B").is_none(), "the names must stay hidden");
    h.get_by_label("Play the real you");
    for line in 1..=3 {
        h.get_by_label(&format!("Line {line}: the first is more like me")).click();
        h.run_steps(2);
    }
    h.get_by_label("Line 2: the second is more like me").click();
    h.run_steps(2);
    h.get_by_label("3 of 3 picked");
    shot(&mut h, "train-compare");
    h.get_by_label("Show the result").click();
    h.run_steps(20);
    assert!(std::fs::read_to_string(made.join("picks.json")).unwrap().contains("Mods, ban that guy."));
    h.get_by_label("My voice 1B: 11% faster, 2 semitones higher than you");
    h.get_by_label("Use My voice 2").click();
    h.run_steps(3);
    h.get_by_label("My voice 2 is in use");
    shot(&mut h, "train-result");
    assert!(std::fs::read_to_string(data.join("settings.json")).unwrap().contains("My voice 2"));
}

/// A training folder in which every player practises, as this very program.
fn training(h: &Harness<HubApp>, pid: u32) -> std::path::PathBuf {
    let games = h.state().lib.dir().join("games");
    std::fs::create_dir_all(&games).unwrap();
    let lane = r#""sessions":64,"doing":"Practising","minutes":130.4,"better":3,"goal":8,"kept":{"8":0.49},"since_start":{"normal":[0.9,0.96],"worst":[0.27,0.41]}"#;
    let rounds = |top: f32| {
        let all: Vec<_> = (0..9).map(|i| format!(r#"{{"won":{},"scores":{{"none":{top},"4":{},"8":{}}}}}"#, i % 3 == 1, top * (0.7 + 0.03 * i as f32), top * (0.3 + 0.045 * i as f32))).collect();
        all.join(",")
    };
    std::fs::write(games.join("training.json"), format!(
        r#"{{"running":true,"pid":{pid},"steps":10,"games":{{"dropper":{{"step":8,{lane},"history":[{}],"streak":{{"normal":{{"best_streak":41,"usual_streak":12.5}},"worst":{{"best_streak":4,"usual_streak":0.8}}}}}},"strimmer":{{"step":8,{lane},"history":[{}]}}}}}}"#,
        rounds(1.0), rounds(1200.0))).unwrap();
    games
}

#[test]
fn the_games_tab_shows_each_player_and_can_stop_the_training() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    // A program that has long gone does not count as running, whatever the file says.
    training(&h, u32::MAX - 3);
    click(&mut h, "Games");
    assert!(h.query_by_label("Start training").is_some());
    assert!(h.query_by_label("Training is off. Press Start training and the games show up here.").is_some());

    let games = training(&h, std::process::id());
    std::thread::sleep(std::time::Duration::from_millis(1100));
    h.run_steps(3);
    click(&mut h, "Progress");
    assert_eq!(h.query_all_by_label("Step 8 of 10").count(), 2);
    assert!(h.query_by_label("Since the first day: 90% to 96% of levels in a typical live, 27% to 41% of levels in your busiest chat.").is_some());
    assert!(h.query_by_label("Longest streak in three hours of play: 41 levels in a typical live, 4 in your busiest chat.").is_some());
    assert!(h.query_by_label("Has not trained yet.").is_some());
    shot(&mut h, "games");
    click(&mut h, "Stop training");
    assert!(games.join("stop").exists());
    assert!(h.query_by_label("Saving and stopping").is_some());
}

#[test]
fn the_owner_can_play_and_sees_how_much_is_recorded() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    let mine = training(&h, u32::MAX - 3).join("mine");
    std::fs::create_dir_all(&mine).unwrap();
    // Two senses and five things the hands do, ten times a second for four minutes, and a game that was closed at once.
    std::fs::write(mine.join("strimmer-20261227180000.json"), r#"{"senses":["a","b"],"hands":["walk","side","run","turn","blow"]}"#).unwrap();
    std::fs::write(mine.join("strimmer-20261227180000.bin"), vec![0u8; 4 * 7 * 2400]).unwrap();
    std::fs::write(mine.join("strimmer-20261227180500.json"), "{").unwrap();
    click(&mut h, "Games");
    click(&mut h, "You play");
    assert!(h.query_by_label("4.0 of 10 minutes recorded.").is_some());
    assert!(h.query_by_label("0.0 of 10 minutes recorded.").is_some());
    assert!(h.query_by_label("Its next round of training learns from how you play.").is_some());
    assert!(h.query_by_label("It starts to learn from you after 3 minutes.").is_some());
    assert!(h.query_by_label("Play Strimmer").is_some() && h.query_by_label("Play Leaf Blower").is_some() && h.query_by_label("Play Dropper").is_none());
    shot(&mut h, "you-play");
}

/// With `LIVE_FROM` set to the folder of a training that runs, the picture shows the real thing.
#[test]
fn the_live_view_shows_every_practice_game_at_once() {
    use base64::Engine;
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    let games = training(&h, std::process::id());
    click(&mut h, "Games");
    assert!(h.query_by_label("All games").is_some());
    let resting = "Still going. After each round the games stop for a few minutes while the new player is tested against the best one. They come back by themselves.";
    assert_eq!(h.query_all_by_label(resting).count(), 2);
    shot(&mut h, "live-resting");
    let port = || std::fs::read_to_string(games.join("live.port")).ok().and_then(|p| p.parse::<u16>().ok());
    let port = port().expect("the hub did not ask for pictures");
    let real = std::env::var_os("LIVE_FROM").map(std::path::PathBuf::from);
    let send = std::net::UdpSocket::bind("127.0.0.1:0").unwrap();
    let feed = |h: &mut Harness<HubApp>, turn: u64| {
        for (game, seed, count, side) in [("dropper", 1, 64, 20), ("dropper", 2, 64, 20), ("strimmer", 1, 16, 24), ("leaf-blower", 1, 10, 24)] {
            let views: Vec<_> = (0..count).map(|i| {
                let cells: Vec<u8> = (0..side * side).map(|c| if game == "dropper" { 1 + ((c / side + i) % 5 == 0) as u8 } else { (10 + (c * 7 + i * 13 + turn as usize) % 240) as u8 }).collect();
                let just = ["", "", "won", "", "crashed", ""][i % 6];
                format!(r#"{{"side":{side},"cells":"{}","x":0.4,"z":0.6,"way":[0.2,0.1],"dots":[[0.2,0.3]],"title":"Level {i}","note":"Ring 3 of 9","on":[{}],"just":"{just}","said":[{}]}}"#,
                    base64::engine::general_purpose::STANDARD.encode(cells), if i % 3 == 0 { r#""Blur","Push""# } else { "" },
                    if i == 3 { format!(r#"[{},"nightbus","Doughnut",30,"Push",1]"#, turn + 1) } else { String::new() })
            }).collect();
            // In two parts, as the practice programs send them.
            for (from, part) in [(0, &views[..count / 2]), (count / 2, &views[count / 2..])] {
                send.send_to(format!(r#"{{"game":"{game}","seed":{seed},"from":{from},"of":{count},"views":[{}]}}"#, part.join(",")).as_bytes(), ("127.0.0.1", port)).unwrap();
            }
        }
        send.send_to(b"nonsense", ("127.0.0.1", port)).unwrap();
        std::thread::sleep(std::time::Duration::from_millis(60));
        h.run_steps(2);
    };
    for turn in 0..if real.is_some() { 20 } else { 3 } {
        if let Some(real) = &real {
            std::fs::write(real.join("live.port"), port.to_string()).unwrap();
            std::thread::sleep(std::time::Duration::from_millis(150));
            h.run_steps(2);
        } else {
            feed(&mut h, turn);
        }
    }
    if real.is_none() {
        assert!(h.query_by_label("Dropper   128 games. Practising").is_some());
        assert!(h.query_by_label("Dropper game 128").is_some() && h.query_by_label("Strimmer game 16").is_some());
        assert!(h.query_all_by_label("nightbus sent Doughnut (30 coins)").next().is_some(), "no gift in the chat");
        shot(&mut h, "live-all");
    }
    if real.is_some() {
        shot(&mut h, "live-all");
        for name in ["Dropper", "Strimmer", "Leaf Blower"] {
            click(&mut h, name);
            for _ in 0..12 {
                std::fs::write(real.as_ref().unwrap().join("live.port"), port.to_string()).unwrap();
                std::thread::sleep(std::time::Duration::from_millis(250));
                h.run_steps(1);
            }
            shot(&mut h, &format!("live-{name}"));
        }
        return;
    }
    feed(&mut h, 3); // pictures older than three seconds are not shown
    // The square, and not the link in the chat.
    h.query_all_by_label("Dropper game 4").next().unwrap().click();
    h.run_steps(3);
    assert!(h.query_by_label("Watch Dropper in 3D").is_some() && h.query_by_label("Gifts in this game").is_some());
    shot(&mut h, "live");
    if real.is_none() {
        assert!(h.query_by_label("Level 3").is_some() && h.query_by_label("Blur, Push").is_some());
        feed(&mut h, 4);
        click(&mut h, "Close");
        feed(&mut h, 5);
        assert!(h.query_by_label("Watch Dropper in 3D").is_none());
        click(&mut h, "Strimmer");
        feed(&mut h, 6);
        assert!(h.query_by_label("Dropper game 1").is_none() && h.query_by_label("Strimmer game 1").is_some());
    }
}

#[test]
fn events_can_be_priced_in_coins_or_turned_off() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    click(&mut h, "Games");
    click(&mut h, "Events");
    assert!(h.query_by_label("30 coins").is_some() && h.query_by_label("Off").is_none());
    shot(&mut h, "events");
    let file = h.state().lib.dir().join("games/events.json");
    assert!(!file.exists(), "nothing was changed yet");
    click(&mut h, "Push");
    click(&mut h, "Off");
    let saved = hub::games::Chat::read(h.state().lib.dir());
    assert_eq!(saved.coins["dropper"]["Push"], 0);
    assert_eq!(saved.crowd("4", "dropper"), "4:10:Push=0");
    assert!(h.query_by_label("No event here, so these gifts get one from the row above.").is_some());
    click(&mut h, "Back to the usual prices");
    assert!(hub::games::Chat::read(h.state().lib.dir()).coins.is_empty());
}

#[test]
fn live_collection_mode_excludes_dropper_and_shows_unified_training_buttons() {
    let dir = tempfile::tempdir().unwrap();
    let mut h = app(dir.path());
    std::fs::write(
        h.state().lib.dir().join("live_comment_pairs.jsonl"),
        "{\"user\":\"viewer1\",\"comment\":\"how's the game?\",\"reply\":\"super fun\"}\n",
    )
    .unwrap();
    std::fs::write(
        h.state().lib.dir().join("live_gift_pairs.jsonl"),
        "{\"user\":\"gifter1\",\"gift\":\"Rose\",\"reply\":\"yo thanks for the rose!\"}\n",
    )
    .unwrap();
    h.state_mut().use_for_live(None, vec![speaker("CABLE Input (VB-Audio Virtual Cable)", false)]);

    // 1. Live -> Stream -> "Me (Go Live & Collect Data)" hides Dropper, offers mic mixing, and shows My Lives counters & goals
    click(&mut h, "Live");
    assert!(h.query_by_label("My Lives Collection Progress & Goals").is_none());
    click(&mut h, "Me (Go Live & Collect Data)");
    assert!(h.query_by_label("Strimmer").is_some());
    assert!(h.query_by_label("Leaf Blower").is_some());
    assert!(h.query_by_label("Dropper").is_none());
    assert!(h.query_by_label("Mix my mic into stream audio (CABLE Input)").is_some());
    assert!(h.query_by_label("Start live collection stream").is_some());
    assert!(h.query_by_label("My Lives Collection Progress & Goals").is_some());
    assert!(h.query_by_label("Collection Mix & Readiness").is_some());
    assert!(h.query_by_label("Voice Moods vs Goal").is_some());
    assert!(h.query_all_by_label("Voice & Moods").next().is_some());
    assert!(h.query_by_label("4 examples  ·  0:18 / 55:00").is_some());
    // Toggle between Donut and Pie view & expand the 7-mood dropdown
    click(&mut h, "Pie");
    assert!(h.query_by_label("Mood breakdown (7 moods)").is_some());
    click(&mut h, "Mood breakdown (7 moods)");
    assert!(h.query_by_label("Live comment -> reply pairs").is_some());
    assert!(h.query_by_label("1 / 150 examples").is_some());
    assert!(h.query_by_label("Live gift -> thanks pairs").is_some());
    assert!(h.query_by_label("1 / 40 examples").is_some());
    assert!(h.query_by_label("Comment picker choices").is_some());
    assert!(h.query_by_label("All 9 reaction categories").is_some());
    assert!(h.query_by_label("1 / 120 ex  ·  0:05").is_some());
    assert!(h.query_by_label("Strimmer (RL & maps)").is_some());
    assert!(h.query_by_label("Leaf Blower (RL & maps)").is_some());

    // Refresh counters updates immediately after new library items are added
    let clip_id = h.state_mut().lib.add_line(&tone(2.0), 48_000, LineInfo {
        groups: vec!["voice-chill".into(), "reaction-normal-chat".into()],
        needs_review: true,
        live_session: true,
        clip_offset_ms: Some([1000, 3000]),
        ..Default::default()
    }).unwrap();
    click(&mut h, "Refresh counters");
    assert!(h.query_by_label("5 examples  ·  0:20 / 55:00").is_some());
    assert!(h.query_by_label("2 / 120 ex  ·  0:07").is_some());

    // 2. Games -> You play shows "Train all game AIs from collected data" without Dropper
    click(&mut h, "Games");
    click(&mut h, "You play");
    assert!(h.query_by_label("Train all game AIs from collected data").is_some());
    assert!(h.query_by_label("Play Strimmer").is_some());
    assert!(h.query_by_label("Play Leaf Blower").is_some());
    assert!(h.query_by_label("Play Dropper").is_none());

    // 3. Train tab exposes unified all-collected-data buttons
    click(&mut h, "Train");
    assert!(h.query_by_label("Train EVERYTHING (Voice + Chat + Games)").is_some());
    assert!(h.query_by_label("Train Game AIs from collected data").is_some());

    // 4. Data -> Needs review queue works end-to-end
    click(&mut h, "Data");
    press(&mut h, egui::accesskit::Role::Button, "Needs review");
    press(&mut h, egui::accesskit::Role::Button, &format!("Open line {clip_id}"));
    click(&mut h, "Looks good (mark reviewed)");
    assert!(h.query_by_label("No unreviewed live clips.").is_some());
}
