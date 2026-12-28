//! The faceless stream: the real game with the keyboard, mouse and goals on top, and the owner's voice talking over it.
use super::{HubApp, theme};
use crate::games::{GAMES, Picture, STREAM_LINK};
use crate::talk::{Event, Said, Talk};
use egui::{Color32, RichText, Ui, vec2};
use std::time::Duration;

const SHOWN: usize = 12;

pub struct StreamState {
    pub(super) talk: Option<Talk>,
    game: usize,
    /// How many gifts come in. The same list as when watching.
    crowd: usize,
    pub(super) picture: Picture,
    /// The voice goes through the virtual cable as a microphone, instead of coming out of the page with the game's sound.
    mic: bool,
    no_comments: bool,
    said: Vec<Said>,
    comment: String,
    trouble: String,
}

impl Default for StreamState {
    fn default() -> Self {
        // A typical live. Without any viewers there would be little to talk about.
        Self { talk: None, game: 0, crowd: 1, picture: Picture { tall: true, buttons: false, elsewhere: false }, mic: false, no_comments: false, said: Vec::new(), comment: String::new(), trouble: String::new() }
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
        let (mut start, mut stop) = (false, false);
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            let on = self.stream.talk.is_some();
            ui.add_enabled_ui(!on, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label("Game:");
                    for (i, (_, name)) in GAMES.iter().enumerate() {
                        ui.radio_value(&mut self.stream.game, i, *name);
                    }
                });
                ui.horizontal_wrapped(|ui| {
                    ui.label("Viewers:");
                    Self::crowd_picker(ui, &mut self.stream.crowd);
                    let mut comments = !self.stream.no_comments;
                    if ui.checkbox(&mut comments, "Fake chat comments").on_hover_text("People ask and say things, and it answers the best ones.").changed() {
                        self.stream.no_comments = !comments;
                    }
                });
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
                    start = ui.add_enabled(!busy, theme::primary("Start the stream").min_size(vec2(150.0, 34.0))).on_disabled_hover_text("Wait until the voice training is done.").clicked();
                    ui.label(theme::small("Uses about 7 GB of graphics memory. Nothing goes online: OBS decides that."));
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
            if self.stream.picture.elsewhere {
                ui.add_space(4.0);
                ui.label("In OBS, add these two links as two browser sources, and tick \"Control audio via OBS\" for both. Then the game and your voice each have their own volume, and you can add music next to them.");
                for (name, link) in [("Game", format!("{STREAM_LINK}?sound=game")), ("Voice", STREAM_LINK.replace("/stream", "/voice"))] {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(name);
                        ui.monospace(&link);
                        if ui.button("Copy").on_hover_text(format!("Copy the link for: {name}")).clicked() {
                            ui.ctx().copy_text(link.clone());
                        }
                    });
                }
                ui.label(theme::small(format!("Only one input possible? {STREAM_LINK} carries everything together.")));
                ui.label(theme::small(if self.stream.picture.tall { "Size: 1080 wide, 1920 high" } else { "Size: 1920 wide, 1080 high" }));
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
        if start {
            self.start_stream();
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

    pub(super) fn start_stream(&mut self) {
        // The talker brings its own Luro and voice, and two of each would not fit on the graphics card.
        self.turn_voice_off();
        self.live.brain = None;
        let Some(voice) = self.voice_file() else {
            return self.say("Train your voice first. The stream talks with your own voice.");
        };
        let mic = self.stream.mic && self.has_cable();
        let outputs: &[&str] = if mic { &["CABLE Input"] } else { &[] };
        let chat = if self.stream.no_comments { None } else {
            let file = self.chat_file();
            self.check(file)
        };
        self.stream.said.clear();
        self.stream.trouble.clear();
        let started = Talk::start(self.lib.dir(), &voice, outputs, mic && !self.settings.mute_headphones, chat.as_deref());
        self.stream.talk = self.check(started);
        if self.stream.talk.is_some() {
            self.watch_stream(GAMES[self.stream.game].0, self.stream.crowd, self.stream.picture);
        }
    }

    pub(super) fn stop_stream(&mut self) {
        self.stream.talk = None;
        self.close_game();
    }

    pub(super) fn run_stream(&mut self, ctx: &egui::Context) {
        let Some(talk) = &mut self.stream.talk else { return };
        let ready = talk.ready;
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
