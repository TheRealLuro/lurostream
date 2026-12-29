//! The faceless stream: the real game with the keyboard, mouse and goals on top, and the owner's voice talking over it.
use super::{HubApp, theme};
use crate::games::{GAMES, Picture, STREAM_LINK, TIKTOK_LINK, TikTok};
use crate::talk::{Event, Said, Talk};
use egui::{Color32, RichText, Ui, vec2};
use std::time::Duration;

const SHOWN: usize = 12;

pub struct StreamState {
    pub(super) talk: Option<Talk>,
    game: usize,
    /// The gifts and comments come from the owner's own LIVE, and nothing is made up.
    real: bool,
    tiktok: Option<TikTok>,
    looked: Option<std::time::Instant>,
    /// How many made-up gifts come in. The same list as when watching.
    crowd: usize,
    pub(super) picture: Picture,
    /// The voice goes through the virtual cable as a microphone, instead of coming out of the page with the game's sound.
    mic: bool,
    no_comments: bool,
    said: Vec<Said>,
    comment: String,
    trouble: String,
    music: Option<crate::music::Music>,
    /// What can be picked for music. None until somebody looked.
    apps: Option<Vec<crate::music::App>>,
}

impl Default for StreamState {
    fn default() -> Self {
        // A typical live. Without any viewers there would be little to talk about.
        Self { talk: None, game: 0, real: false, tiktok: None, looked: None, crowd: 1, picture: Picture { tall: true, buttons: false, elsewhere: false }, mic: false, no_comments: false, said: Vec::new(), comment: String::new(), trouble: String::new(), music: None, apps: None }
    }
}

impl StreamState {
    /// Real viewers from the start, once the owner has typed their TikTok name.
    pub(super) fn new(real: bool) -> Self {
        Self { real, ..Default::default() }
    }
}

impl HubApp {
    /// Tests use this to run without a graphics card.
    pub fn use_for_talking(&mut self, talk: Option<Talk>) {
        self.stream.talk = talk;
    }

    pub(super) fn stream_section(&mut self, ui: &mut Ui) {
        ui.heading("Stream");
        ui.label(theme::muted("The game with your keyboard, mouse and goals on screen, and your voice talking over it. No camera needed."));
        ui.add_space(8.0);
        let (mut start, mut stop, mut quick) = (false, false, false);
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            let on = self.stream.talk.is_some();
            if !on {
                let free = self.train.running.is_none();
                quick = ui.add_enabled(free, theme::primary("Quick start for TikTok").min_size(vec2(220.0, 40.0))).on_disabled_hover_text("Wait until the voice training is done.").clicked();
                ui.label(theme::small("Starts the game you pick below with your voice, your real viewers and the music you picked, and copies the link for TikTok LIVE Studio. Nothing goes online until you press Go LIVE there."));
                ui.add_space(6.0);
            }
            ui.add_enabled_ui(!on, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label("Game:");
                    for (i, (_, name)) in GAMES.iter().enumerate() {
                        ui.radio_value(&mut self.stream.game, i, *name);
                    }
                });
                ui.horizontal_wrapped(|ui| {
                    ui.label("Viewers:");
                    ui.radio_value(&mut self.stream.real, false, "Made up, to practice");
                    ui.radio_value(&mut self.stream.real, true, "Real, from my TikTok LIVE");
                });
                ui.horizontal_wrapped(|ui| {
                    if self.stream.real {
                        let label = ui.label("Your TikTok name:");
                        let field = ui.add(egui::TextEdit::singleline(&mut self.settings.tiktok).desired_width(180.0).char_limit(80)).labelled_by(label.id);
                        if field.lost_focus() {
                            self.save_settings();
                        }
                    } else {
                        Self::crowd_picker(ui, &mut self.stream.crowd);
                        let mut comments = !self.stream.no_comments;
                        if ui.checkbox(&mut comments, "Fake chat comments").on_hover_text("People ask and say things, and Luro answers the ones everybody would react to.").changed() {
                            self.stream.no_comments = !comments;
                        }
                    }
                });
                if self.stream.real {
                    ui.label(theme::small("Every gift sets off an event by its coins, and Luro answers the comments that everybody would react to. No password needed. The connection goes through Euler Stream, a free service that only gets this name."));
                }
                ui.horizontal_wrapped(|ui| {
                    ui.label("Shape:");
                    ui.radio_value(&mut self.stream.picture.tall, true, "Upright, for TikTok");
                    ui.radio_value(&mut self.stream.picture.tall, false, "Wide");
                });
                ui.horizontal_wrapped(|ui| {
                    ui.label("Show it in:");
                    ui.radio_value(&mut self.stream.picture.elsewhere, false, "A window");
                    ui.radio_value(&mut self.stream.picture.elsewhere, true, "OBS or TikTok LIVE Studio");
                    if self.stream.picture.tall && !self.stream.picture.elsewhere {
                        ui.checkbox(&mut self.stream.picture.buttons, "Show where TikTok's buttons go");
                    }
                });
                if self.has_cable() {
                    ui.checkbox(&mut self.stream.mic, "Send my voice as a separate mic").on_hover_text("Only needed if your stream program does not play the sound of a web page. Pick \"CABLE Output\" as the microphone there.");
                }
            });
            ui.add_space(4.0);
            ui.horizontal(|ui| match &self.stream.talk {
                None => {
                    let busy = self.train.running.is_some();
                    start = ui.add_enabled(!busy, egui::Button::new("Start the stream").min_size(vec2(150.0, 34.0))).on_disabled_hover_text("Wait until the voice training is done.").clicked();
                    ui.label(theme::small("Uses about 10 GB of graphics memory, so close other games first. Nothing goes online by itself."));
                }
                Some(t) => {
                    if t.ready {
                        ui.label(RichText::new("Talking").color(theme::ACCENT));
                    } else {
                        ui.spinner();
                        ui.label("Luro and your voice are waking up");
                    }
                    stop = ui.add(egui::Button::new("Stop the stream").min_size(vec2(0.0, 34.0))).clicked();
                }
            });
            if let Some(t) = self.stream.tiktok.as_ref().filter(|_| on && self.stream.real) {
                let color = if t.state == "live" { theme::ACCENT } else if t.state == "trouble" { theme::WARN } else { theme::MUTED };
                ui.label(RichText::new(t.told()).color(color));
            }
            if self.stream.picture.elsewhere {
                self.stream_steps(ui);
            }
            if self.stream.talk.as_ref().is_some_and(|t| t.ready) {
                let label = ui.label(theme::small("Write a comment as a viewer"));
                let field = ui.add(egui::TextEdit::singleline(&mut self.stream.comment).desired_width(f32::INFINITY).char_limit(150)).labelled_by(label.id);
                if field.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) && !self.stream.comment.trim().is_empty() {
                    let text = std::mem::take(&mut self.stream.comment);
                    let sent = self.stream.talk.as_mut().map(|t| t.comment("you", text.trim()));
                    self.check(sent.transpose());
                    field.request_focus();
                }
            }
            if !self.stream.trouble.is_empty() {
                ui.label(RichText::new(&self.stream.trouble).color(theme::WARN));
            }
        });
        ui.add_space(8.0);
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            self.music_section(ui);
        });
        if quick {
            self.stream.picture = Picture { tall: true, buttons: false, elsewhere: true };
            self.stream.mic = false; // one link carries everything
            self.stream.real = true; // made-up gifts and comments have no place in a LIVE
            ui.ctx().copy_text(TIKTOK_LINK.into());
        }
        if start || quick {
            self.start_stream();
        }
        if quick && self.stream.talk.is_some() && crate::obs::ready(self.lib.dir()) {
            let opened = crate::obs::open();
            self.check(opened);
        }
        if quick && self.stream.talk.is_some() && self.stream.music.is_none() && !self.settings.music.is_empty() && self.has_cable() {
            self.play_music();
        }
        if stop {
            self.stop_stream();
        }
        ui.add_space(8.0);
        for s in self.stream.said.iter().rev().take(SHOWN) {
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new(about(&s.about)).color(color(&s.about))).on_hover_text(&s.to);
                ui.label(&s.text);
            });
        }
    }

    /// How to get the running stream into TikTok LIVE Studio or OBS.
    fn stream_steps(&self, ui: &mut Ui) {
        let size = if self.stream.picture.tall { "720 wide, 1280 high" } else { "1920 wide, 1080 high" };
        ui.add_space(6.0);
        ui.label(theme::bold("In TikTok LIVE Studio"));
        if crate::obs::ready(self.lib.dir()) {
            ui.label(theme::small("OBS passes the picture on, which is smoother than a link. Quick start opens it for you. Steps 1 and 2 are only needed once."));
            ui.label("1. Click Add source, then Camera, and pick OBS Virtual Camera with 1080x1920 and 60 FPS. Pull its edges until it covers the whole picture.");
            ui.label("2. Pick CABLE Output as the microphone, and turn noise reduction off. It carries the game, your voice and your music.");
            ui.label("3. Turn on the AI-generated label, because the voice is a clone. Then press Go LIVE when you are ready.");
            ui.label(theme::small("No picture? Press Start Virtual Camera in OBS. Do not add the link as well, or everything is there twice."));
            self.gift_list(ui);
            egui::CollapsingHeader::new("Use a link instead").show(ui, |ui| self.link_steps(ui, size));
        } else {
            self.link_steps(ui, size);
            self.gift_list(ui);
        }
        if !self.stream.real && (self.stream.crowd > 0 || !self.stream.no_comments) {
            ui.label(RichText::new("These gifts and comments are made up. Before you go live, set Viewers to Real.").color(theme::WARN));
        }
        egui::CollapsingHeader::new("Use OBS instead").show(ui, |ui| {
            ui.label("Add these two links as two browser sources, and tick \"Control audio via OBS\" for both. Then the game and your voice each have their own volume, and you can add music next to them.");
            for (name, link) in [("Game", format!("{STREAM_LINK}?sound=game")), ("Voice", STREAM_LINK.replace("/stream", "/voice"))] {
                ui.horizontal_wrapped(|ui| {
                    ui.label(name);
                    copy_row(ui, name, &link);
                });
            }
            ui.label(theme::small(format!("Size: {size}")));
        });
    }

    fn gift_list(&self, ui: &mut Ui) {
        ui.horizontal_wrapped(|ui| {
            ui.label("For your viewer wishes:");
            ui.hyperlink_to("What each gift does", STREAM_LINK.replace("/stream", "/gifts"));
        });
    }

    fn link_steps(&self, ui: &mut Ui, size: &str) {
        ui.label(theme::small("Steps 1 to 4 are only needed once. The link works as long as this hub is open, and shows whichever game you start here."));
        ui.label("1. Click Add source, then Link.");
        ui.horizontal_wrapped(|ui| {
            ui.label("2. Paste this link:");
            copy_row(ui, "TikTok LIVE Studio", TIKTOK_LINK);
        });
        ui.label(format!("3. Turn on Custom resolution: {size}. Then pull its edges until it covers the whole picture."));
        ui.label("4. Mute the microphone there, or viewers hear your room too. For music, pick CABLE Output as the microphone instead.");
        ui.label("5. Turn on the AI-generated label, because the voice is a clone. Then press Go LIVE when you are ready.");
        ui.label(theme::small("Picture black? Nothing is running yet: press Quick start, and it appears by itself. If it stays black, remove the link there and add it once more."));
    }

    /// Music from one program, like Spotify, on the cable's microphone. The owner sets how loud it is.
    fn music_section(&mut self, ui: &mut Ui) {
        ui.label(theme::bold("Music"));
        if !self.has_cable() {
            ui.label("Music needs the free VB-CABLE. You can set it up on the left, under Microphone for OBS.");
            return;
        }
        ui.label(theme::muted("Pick the program that plays your music. Only that program goes to the stream, and you still hear it yourself."));
        if self.stream.apps.is_none() {
            let found = crate::music::apps();
            self.stream.apps = Some(self.check(found).unwrap_or_default());
        }
        let (mut save, mut again) = (false, false);
        ui.horizontal_wrapped(|ui| {
            let name = if self.settings.music.is_empty() { "Pick a program" } else { &self.settings.music };
            egui::ComboBox::from_id_salt("music").width(200.0).selected_text(name.to_owned()).show_ui(ui, |ui| {
                for a in self.stream.apps.iter().flatten() {
                    let shown = if a.playing { format!("{} (playing)", a.name) } else { a.name.clone() };
                    save |= ui.selectable_value(&mut self.settings.music, a.name.clone(), shown).changed();
                }
            });
            again = ui.button("Look again").on_hover_text("Open your music and press play first. Then it is in the list.").clicked();
            let label = ui.label("Volume");
            let mut percent = self.settings.music_volume * 100.0;
            let slider = ui.add(egui::Slider::new(&mut percent, 0.0..=100.0).suffix("%").fixed_decimals(0)).labelled_by(label.id);
            if slider.changed() {
                self.settings.music_volume = percent / 100.0;
                if let Some(m) = &self.stream.music {
                    m.set_volume(self.settings.music_volume);
                }
            }
            save |= slider.drag_stopped() || slider.lost_focus();
        });
        if again {
            self.stream.apps = None;
        }
        if save {
            self.save_settings();
            if self.stream.music.is_some() {
                self.play_music(); // another program was picked while it plays
            }
        }
        match self.stream.music.as_ref().map(|m| (m.why(), m.level())) {
            None => {
                if ui.add_enabled(!self.settings.music.is_empty(), egui::Button::new("Send music to the stream").min_size(vec2(190.0, 34.0))).on_disabled_hover_text("Pick a program first.").clicked() {
                    self.play_music();
                }
            }
            Some((why, level)) => {
                ui.horizontal_wrapped(|ui| {
                    if ui.add(egui::Button::new("Stop the music").min_size(vec2(0.0, 34.0))).clicked() {
                        self.stream.music = None;
                    }
                    if why.is_empty() {
                        ui.add(egui::ProgressBar::new(level.clamp(0.0, 1.0).sqrt()).desired_width(160.0).fill(theme::ACCENT));
                        ui.label(if level > 0.0005 { "Going to the stream" } else { "Connected, but it is silent. Press play there" });
                    } else {
                        ui.spinner();
                        ui.label(RichText::new(why).color(theme::WARN));
                    }
                });
                ui.ctx().request_repaint_after(Duration::from_millis(80));
            }
        }
        ui.label("In TikTok LIVE Studio, pick CABLE Output as the microphone, unmute it, and turn its noise reduction off, or it eats the music.");
        ui.label(theme::small("Music in a browser tab works too, but then everything that browser plays is heard. TikTok can mute or end a live for music you have no rights to."));
    }

    fn play_music(&mut self) {
        self.stream.music = None; // the old one lets go of the cable first
        let cable = crate::audio::speakers();
        let cable = self.check(cable).and_then(|all| all.into_iter().find(crate::audio::Speaker::is_cable));
        match cable {
            Some(to) => self.stream.music = Some(crate::music::Music::start(&self.settings.music, &to, self.settings.music_volume)),
            None => self.say("VB-CABLE is not connected."),
        }
    }

    pub(super) fn start_stream(&mut self) {
        // The talker brings its own Luro and voice, and two of each would not fit on the graphics card.
        self.turn_voice_off();
        self.live.brain = None;
        let Some(voice) = self.voice_file() else {
            return self.say("Train your voice first. The stream talks with your own voice.");
        };
        let name = self.settings.tiktok.trim().to_owned();
        if self.stream.real && name.is_empty() {
            return self.say("Type your TikTok name first, so your viewers' gifts and comments can come in.");
        }
        self.save_settings();
        self.stream.tiktok = None;
        let _ = std::fs::remove_file(TikTok::file(self.lib.dir())); // from the last stream
        let mic = self.stream.mic && self.has_cable();
        let outputs: &[&str] = if mic { &["CABLE Input"] } else { &[] };
        let chat = if self.stream.no_comments || self.stream.real { None } else {
            let file = self.chat_file();
            self.check(file)
        };
        self.stream.said.clear();
        self.stream.trouble.clear();
        let started = Talk::start(self.lib.dir(), &voice, outputs, mic && !self.settings.mute_headphones, chat.as_deref());
        self.stream.talk = self.check(started);
        if self.stream.talk.is_some() {
            let (crowd, real) = if self.stream.real { (0, Some(name.as_str())) } else { (self.stream.crowd, None) };
            self.watch_stream(GAMES[self.stream.game].0, crowd, self.stream.picture, real);
        }
    }

    pub(super) fn stop_stream(&mut self) {
        self.stream.talk = None;
        self.close_game();
    }

    pub(super) fn run_stream(&mut self, ctx: &egui::Context) {
        let Some(talk) = &mut self.stream.talk else { return };
        let ready = talk.ready;
        if self.stream.real && self.stream.looked.is_none_or(|t| t.elapsed() > Duration::from_secs(1)) {
            self.stream.looked = Some(std::time::Instant::now());
            self.stream.tiktok = TikTok::read(self.lib.dir()).or(self.stream.tiktok.take());
        }
        for event in talk.poll() {
            match event {
                Event::Ready => {}
                Event::Said(s) => {
                    self.stream.trouble.clear();
                    self.stream.said.push(s);
                }
                Event::Trouble(why) => self.stream.trouble = format!("One line did not work out. {why}"),
                Event::Crashed(why) => {
                    self.stream.talk = None;
                    self.check::<()>(Err(anyhow::anyhow!("The talking stopped. {why}")));
                    return;
                }
            }
        }
        ctx.request_repaint_after(Duration::from_millis(if ready { 100 } else { 300 }));
    }
}

fn about(what: &str) -> &str {
    match what {
        "gift" => "Gift",
        "streak over" => "Streak over",
        "crash" | "a shout" => "Crash",
        "record" => "Record",
        "level" => "Level",
        "survived" => "Survived",
        "pile" => "Many at once",
        "close" => "Almost out of time",
        "chat" => "Comment",
        "join" => "Welcome",
        "follow" => "Follow",
        _ => "Just talking",
    }
}

fn color(what: &str) -> Color32 {
    match what {
        "gift" => theme::WARN,
        "streak over" | "crash" | "a shout" | "pile" | "close" => theme::RED,
        "record" | "level" | "survived" => theme::ACCENT,
        _ => theme::MUTED,
    }
}

/// A link with a button that copies it.
fn copy_row(ui: &mut Ui, name: &str, link: &str) {
    ui.monospace(link);
    if ui.button("Copy").on_hover_text(format!("Copy the link for: {name}")).clicked() {
        ui.ctx().copy_text(link.into());
    }
}
