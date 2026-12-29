//! The Collect screen: answer a fake live chat out loud.
use super::{HubApp, pressed, theme};
use crate::audio::{Mic, Recorder, mics};
use crate::camera::{Camera, FRAME, Film, PREVIEW, Rolling, SLOW, Webcam, webcam_input, webcams};
use crate::checklist::{PARTS, voice_goals};
use crate::chat::{BUNDLED, ChatBank, ChatEvent, Planner};
use crate::model::*;
use crate::quality::db;
use crate::friend::Friend;
use crate::session::{Input, PAUSE, Session, TAKE_LIMIT_SECONDS};
use egui::{Align, Color32, Key, Layout, RichText, ScrollArea, Ui, vec2};
use std::time::Duration;

#[derive(Default)]
pub struct CollectState {
    pub(super) mics: Option<Vec<Mic>>,
    /// Open only while "Test mic" is on. Never written to disk.
    pub(super) test: Option<Box<dyn Input>>,
    /// Slowly falling peak, so the meter is readable.
    held_level: f32,
    cameras: Option<Vec<Webcam>>,
    /// Open only while the owner checks the picture. Never written to disk.
    pub looking: Option<Box<dyn Film>>,
    preview: Option<(u64, egui::TextureHandle)>,
    /// The owner's own sayings that the twin knows, the most used first.
    sayings: Vec<(String, u32)>,
    /// How many of them were known when the talk began.
    known: Option<Vec<String>>,
}

impl CollectState {
    pub fn learned(&mut self, found: Vec<(String, u32)>) {
        self.known.get_or_insert_with(|| found.iter().map(|(s, _)| s.clone()).collect());
        self.sayings = found;
    }
}

/// One for each message to choose from.
const CHOICE_KEYS: [(Key, &str); 3] = [(Key::Q, "Q"), (Key::W, "W"), (Key::E, "E")];

const DIGITS: [Key; 7] =
    [Key::Num1, Key::Num2, Key::Num3, Key::Num4, Key::Num5, Key::Num6, Key::Num7];

impl HubApp {
    pub(super) fn collect_tab(&mut self, ui: &mut Ui) {
        if self.session.is_some() {
            self.session_keys(ui);
        }
        let frame = |fill| egui::Frame::new().fill(fill).inner_margin(16);
        if self.session.is_some() {
            egui::Panel::left("collect-left").exact_size(300.0).resizable(false).frame(frame(theme::PANEL)).show(ui, |ui| {
                ScrollArea::vertical().show(ui, |ui| {
                    ui.label(theme::bold("Microphone"));
                    self.mic_level(ui);
                    ui.add_space(12.0);
                    self.filming(ui);
                    self.progress_section(ui);
                });
            });
            egui::Panel::right("collect-chat").exact_size(330.0).resizable(false).frame(frame(theme::PANEL))
                .show(ui, |ui| self.chat_feed(ui));
        }
        egui::CentralPanel::default().frame(frame(theme::BG)).show(ui, |ui| {
            ScrollArea::vertical().show(ui, |ui| match self.session {
                Some(_) => self.stage(ui),
                None => self.before_session(ui),
            });
        });
    }

    fn session_keys(&mut self, ui: &Ui) {
        let Some(s) = &mut self.session else { return };
        let mut result = Ok(());
        if pressed(ui, Key::Space) {
            result = s.toggle(&mut self.lib);
        }
        if pressed(ui, Key::R) {
            result = result.and(s.redo(&mut self.lib));
        }
        if pressed(ui, Key::N) {
            s.skip(&self.lib);
        }
        if pressed(ui, Key::S) && s.talk.is_none() {
            s.new_scene(&self.lib);
        }
        for (i, (key, _)) in CHOICE_KEYS.into_iter().enumerate() {
            if s.turn.options.len() > 1 && pressed(ui, key) {
                s.choose(i);
            }
        }
        for (key, mood) in DIGITS.into_iter().zip(MOODS) {
            if pressed(ui, key) {
                if s.talk.is_some() {
                    result = std::mem::replace(&mut result, Ok(())).and(s.relabel(&mut self.lib, mood));
                } else {
                    s.set_mood(mood);
                }
            }
        }
        self.check(result);
    }

    /// Keeps the chat and the recording going, whichever tab is open.
    pub(super) fn run_session(&mut self, ui: &Ui) {
        let Some(s) = &mut self.session else { return };
        let result = s.tick(ui.input(|i| i.time), &mut self.lib);
        let broken = s.input.error();
        self.check(result);
        if let Some(e) = broken {
            self.end_session();
            self.check::<()>(Err(anyhow::anyhow!("{e}. The session was saved up to that point.")));
        }
        ui.ctx().request_repaint_after(Duration::from_millis(50));
    }

    fn mic_section(&mut self, ui: &mut Ui) {
        let title = ui.label(theme::bold("Microphone"));
        if self.collect.mics.is_none() {
            let found = self.check(mics()).unwrap_or_default();
            if !found.iter().any(|m| m.id == self.settings.mic_id) {
                self.settings.mic_id = found.first().map(|m| m.id.clone()).unwrap_or_default();
            }
            self.collect.mics = Some(found);
        }
        let list = self.collect.mics.clone().unwrap_or_default();
        let chosen = list.iter().find(|m| m.id == self.settings.mic_id).cloned();

        let before = self.settings.mic_id.clone();
        ui.horizontal(|ui| {
            let name = chosen.as_ref().map_or("No microphone found", |m| m.name.as_str());
            egui::ComboBox::from_id_salt("mic").width(340.0).truncate().selected_text(name).show_ui(ui, |ui| {
                for m in &list {
                    ui.selectable_value(&mut self.settings.mic_id, m.id.clone(), &m.name);
                }
            }).response.labelled_by(title.id);
            let testing = self.collect.test.is_some();
            if ui.button(if testing { "Stop test" } else { "Test mic" }).clicked() {
                self.collect.test = None;
                if !testing {
                    let opened = Recorder::start(&self.settings.mic_id, None);
                    self.collect.test = self.check(opened).map(|r| Box::new(r) as Box<dyn Input>);
                }
            }
            if ui.button("Refresh").on_hover_text("Look for microphones again").clicked() {
                self.collect.mics = None;
            }
        });
        if before != self.settings.mic_id {
            self.collect.test = None;
            self.save_settings();
        }
        if chosen.as_ref().is_some_and(Mic::looks_processed) {
            ui.add(egui::Label::new(RichText::new(
                "This is a software microphone. It usually changes your voice, so pick the real one.",
            ).size(12.5).color(theme::WARN)).wrap());
        }

        self.mic_level(ui);
    }

    fn camera_section(&mut self, ui: &mut Ui) {
        let title = ui.label(theme::bold("Camera"));
        let mut film = !self.settings.no_camera;
        if ui.checkbox(&mut film, "Film me while I answer").changed() {
            self.settings.no_camera = !film;
            self.collect.looking = None;
            self.save_settings();
        }
        if !film {
            ui.add(egui::Label::new(theme::small("Only your voice is recorded. Video of you talking is what makes your twin's face better.")).wrap());
            return;
        }
        if self.collect.cameras.is_none() {
            let found = self.check(webcams()).unwrap_or_default();
            if !found.iter().any(|c| c.id == self.settings.camera_id) {
                self.settings.camera_id = found.first().map(|c| c.id.clone()).unwrap_or_default();
            }
            self.collect.cameras = Some(found);
        }
        let list = self.collect.cameras.clone().unwrap_or_default();
        let chosen = list.iter().find(|c| c.id == self.settings.camera_id).cloned();
        let before = (self.settings.camera_id.clone(), self.settings.outfit.clone());
        ui.horizontal(|ui| {
            let name = chosen.as_ref().map_or("No camera found", |c| c.name.as_str());
            egui::ComboBox::from_id_salt("camera").width(340.0).truncate().selected_text(name).show_ui(ui, |ui| {
                for c in &list {
                    ui.selectable_value(&mut self.settings.camera_id, c.id.clone(), &c.name);
                }
            }).response.labelled_by(title.id);
            let looking = self.collect.looking.is_some();
            if ui.add_enabled(chosen.is_some(), egui::Button::new(if looking { "Hide camera" } else { "Show camera" })).clicked() {
                self.collect.looking = None;
                self.collect.preview = None;
                if !looking {
                    let opened = webcam_input(&self.settings.camera_id, None).and_then(|input| Camera::start(&input, None));
                    self.collect.looking = self.check(opened).map(|c| Box::new(c) as Box<dyn Film>);
                }
            }
            if ui.button("Refresh").on_hover_text("Look for cameras again").clicked() {
                self.collect.cameras = None;
            }
        });
        let outfits: Vec<Group> = self.lib.groups().iter().filter(|g| g.kind == GroupKind::Outfit).cloned().collect();
        let worn = outfits.iter().find(|g| g.id == self.settings.outfit);
        ui.horizontal(|ui| {
            let title = ui.label("Wearing");
            egui::ComboBox::from_id_salt("outfit").width(200.0).selected_text(worn.map_or("Choose your outfit", |g| g.name.as_str())).show_ui(ui, |ui| {
                for g in &outfits {
                    ui.selectable_value(&mut self.settings.outfit, g.id.clone(), &g.name);
                }
            }).response.labelled_by(title.id);
            if let Some(g) = worn {
                let c = self.lib.counts(&g.id);
                ui.label(theme::small(format!("{} / {} filmed", theme::clock(c.filmed), theme::clock(g.targets.minutes * 60.0))));
            }
        });
        if before != (self.settings.camera_id.clone(), self.settings.outfit.clone()) {
            if before.0 != self.settings.camera_id {
                self.collect.looking = None;
            }
            self.save_settings();
        }
        if chosen.as_ref().is_some_and(Webcam::looks_processed) {
            ui.add(egui::Label::new(RichText::new("This is a software camera. It can change your face, so pick the real one.")
                .size(12.5).color(theme::WARN)).wrap());
        }
        ui.label(theme::small("Saved on this PC only, about 200 MB a minute."));
        if self.collect.looking.is_some() {
            self.camera_picture(ui, 480.0);
            self.too_dark(ui);
            ui.add(egui::Label::new(theme::small("Only the bright part is used. Keep your whole head, your headset and your shoulders in it, and nobody else.")).wrap());
        }
    }

    /// During a session: the picture, and whether it is being kept.
    fn filming(&mut self, ui: &mut Ui) {
        let Some(s) = &self.session else { return };
        let Some(film) = &s.film else { return };
        let outfit = s.outfit.as_ref().and_then(|id| self.lib.group(id)).map(|g| g.name.clone()).unwrap_or_default();
        let (rolling, lost) = (film.rolling(), film.lost());
        ui.label(theme::bold("Camera"));
        match &rolling {
            Rolling::Starting => drop(ui.label(theme::small("Starting the camera"))),
            Rolling::Yes => drop(ui.label(RichText::new(format!("Filming: {outfit}")).size(12.5).color(theme::RED))),
            Rolling::No(why) => {
                ui.add(egui::Label::new(RichText::new(format!("Not filming. {why} Your voice is still saved. To film again, end the session and start a new one."))
                    .size(12.5).color(theme::WARN)).wrap());
            }
        }
        if rolling == Rolling::Yes {
            self.camera_picture(ui, 268.0);
            self.too_dark(ui);
            if lost > 0 {
                ui.add(egui::Label::new(RichText::new(format!("{lost} pictures were lost. Close games and other heavy apps.")).size(12.5).color(theme::WARN)).wrap());
            }
        }
        ui.add_space(12.0);
    }

    fn too_dark(&self, ui: &mut Ui) {
        let film = self.session.as_ref().and_then(|s| s.film.as_ref()).or(self.collect.looking.as_ref());
        if let Some(speed) = film.and_then(|f| f.speed()).filter(|s| *s < SLOW) {
            ui.add(egui::Label::new(RichText::new(format!(
                "Only {speed:.0} pictures a second, and your lips need 30. The room is probably too dark for the camera: put more light on your face.",
            )).size(12.5).color(theme::WARN)).wrap());
        }
    }

    fn camera_picture(&mut self, ui: &mut Ui, width: f32) {
        let film = self.session.as_ref().and_then(|s| s.film.as_ref()).or(self.collect.looking.as_ref());
        let Some(film) = film else { return };
        let (rect, _) = ui.allocate_exact_size(vec2(width, width * 9.0 / 16.0), egui::Sense::hover());
        ui.painter().rect_filled(rect, 4.0, theme::LINE);
        ui.ctx().request_repaint_after(Duration::from_millis(80));
        match (film.rolling(), film.picture()) {
            (Rolling::No(why), _) => {
                ui.put(rect.shrink(12.0), egui::Label::new(RichText::new(why).color(theme::WARN)).wrap());
            }
            (_, None) => drop(ui.put(rect, egui::Spinner::new())),
            (_, Some((number, pixels))) => {
                if self.collect.preview.as_ref().is_none_or(|p| p.0 != number) {
                    let image = egui::ColorImage::from_rgba_unmultiplied(PREVIEW, &pixels);
                    match &mut self.collect.preview {
                        Some(p) => {
                            p.1.set(image, egui::TextureOptions::LINEAR);
                            p.0 = number;
                        }
                        p => *p = Some((number, ui.ctx().load_texture("camera", image, egui::TextureOptions::LINEAR))),
                    }
                }
                let Some((_, texture)) = &self.collect.preview else { return };
                let paint = ui.painter();
                let whole = egui::Rect::from_min_max(egui::pos2(0.0, 0.0), egui::pos2(1.0, 1.0));
                let [x, y, w, h] = FRAME;
                let used = egui::Rect::from_min_size(rect.min + rect.size() * vec2(x, y), rect.size() * vec2(w, h));
                paint.image(texture.id(), rect, whole, Color32::from_gray(90));
                paint.image(texture.id(), used, egui::Rect::from_min_size(egui::pos2(x, y), vec2(w, h)), Color32::WHITE);
                paint.rect_stroke(used, 0.0, egui::Stroke::new(1.0, theme::ACCENT), egui::StrokeKind::Inside);
            }
        }
    }

    /// The level of the session, or of the test. Nothing when the mic is not open.
    fn mic_level(&mut self, ui: &mut Ui) {
        let level = self.session.as_ref().map(|s| s.input.level())
            .or_else(|| self.collect.test.as_ref().map(|t| t.level()));
        if let Some(level) = level {
            self.collect.held_level = level.max(self.collect.held_level * 0.93);
            level_meter(ui, self.collect.held_level);
            ui.ctx().request_repaint_after(Duration::from_millis(50));
        }
    }

    fn progress_section(&mut self, ui: &mut Ui) {
        let current = self.session.as_ref().map(|s| s.mood().to_owned());
        let (part, goals) = voice_goals(&self.lib);
        self.lingo(ui);
        ui.label(theme::bold(format!("Part {part} of {PARTS}")));
        let mut pick = None;
        for (n, goal) in goals.iter().enumerate() {
            let is_current = current.as_deref() == Some(goal.mood);
            let done = goal.have >= goal.want;
            ui.horizontal(|ui| {
                ui.add_sized([14.0, 18.0], egui::Label::new(theme::small((n + 1).to_string())));
                let name = RichText::new(theme::title_case(goal.mood)).color(if is_current { theme::ACCENT } else { theme::TEXT });
                if current.is_none() {
                    ui.label(name);
                } else if ui.add(egui::Button::new(name).frame(false)).clicked() {
                    pick = Some(goal.mood);
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    let amount = format!("{} / {}", theme::clock(goal.have), theme::clock(goal.want));
                    ui.label(theme::small(amount).color(if done { theme::ACCENT } else { theme::MUTED }));
                });
            });
            theme::progress_colored(ui, goal.have / goal.want.max(1.0), ui.available_width(), 7.0, theme::CHART_PALETTE[n % theme::CHART_PALETTE.len()]);
        }
        if let Some(s) = &mut self.session {
            if let Some(mood) = pick {
                s.set_mood(mood);
            }
            ui.add_space(10.0);
            ui.label(theme::small(format!("{} saved this session", s.saved_count)));
        }
    }

    /// What the twin picked up of how the owner talks.
    fn lingo(&mut self, ui: &mut Ui) {
        if self.session.as_ref().is_none_or(|s| s.talk.is_none()) {
            return;
        }
        ui.label(theme::bold("Your lingo"));
        let known = self.collect.known.as_deref().unwrap_or_default();
        if self.collect.sayings.is_empty() {
            ui.add(egui::Label::new(theme::small("Sayings you use a lot show up here, and your twin starts using them.")).wrap());
        } else {
            ui.horizontal_wrapped(|ui| {
                ui.spacing_mut().item_spacing = vec2(6.0, 4.0);
                let new = self.collect.sayings.iter().filter(|s| !known.contains(&s.0));
                for (saying, times) in new.chain(self.collect.sayings.iter().filter(|s| known.contains(&s.0))).take(16) {
                    let color = if known.contains(saying) { theme::TEXT } else { theme::ACCENT };
                    let text = RichText::new(format!("{saying}  {times}")).size(12.5).color(color);
                    ui.add(egui::Button::new(text).fill(theme::LINE).corner_radius(8).min_size(vec2(0.0, 24.0)).sense(egui::Sense::hover()).wrap_mode(egui::TextWrapMode::Extend));
                }
            });
        }
        ui.add_space(12.0);
    }

    /// The two ways to record.
    fn way_section(&mut self, ui: &mut Ui) {
        let mut chat = self.settings.fake_chat;
        ui.label(theme::bold("How you want to record"));
        for (is_chat, name, how) in [
            (false, "Just talk", "A friend asks you something, listens, and follows up on what you said. Best for your lingo and how you really talk."),
            (true, "Live chat", "A pretend chat sends you messages, gifts and game moments. Best for your reactions."),
        ] {
            ui.radio_value(&mut chat, is_chat, theme::bold(name));
            ui.horizontal(|ui| {
                ui.add_space(24.0);
                ui.add(egui::Label::new(theme::small(how)).wrap());
            });
        }
        if chat != self.settings.fake_chat {
            self.settings.fake_chat = chat;
            self.save_settings();
        }
    }

    fn before_session(&mut self, ui: &mut Ui) {
        theme::page(ui, 640.0, |ui| {
            ui.add_space(24.0);
            ui.heading(format!("Record part {} of {PARTS}", voice_goals(&self.lib).0));
            ui.add_space(8.0);
            theme::card(ui).show(ui, |ui| {
                ui.set_width(ui.available_width());
                self.way_section(ui);
            });
            ui.add_space(4.0);
            theme::card(ui).show(ui, |ui| {
                ui.set_width(ui.available_width());
                self.mic_section(ui);
            });
            ui.add_space(4.0);
            theme::card(ui).show(ui, |ui| {
                ui.set_width(ui.available_width());
                self.camera_section(ui);
            });
            ui.add_space(4.0);
            theme::card(ui).show(ui, |ui| {
                ui.set_width(ui.available_width());
                let how = if self.settings.fake_chat {
                    "React naturally, 2-10s replies with occasional longer stories."
                } else {
                    "Talk like you do with a friend — exaggerate, argue, tell stories."
                };
                ui.horizontal(|ui| {
                    ui.label(theme::bold("Before you start"));
                    theme::pill(ui, "Headphones on · No noise filter", theme::MUTED);
                    theme::help_tip(ui, how);
                });
                let on_camera: &[&str] = if self.settings.no_camera { &[] } else { &[
                    "Chest up, headset on, with plenty of light on your face. A dim room makes the camera slow.",
                    "Hands away from your face while you talk, and nobody else in the picture.",
                    "Turn off tracking and beauty effects in EMEET Studio, then close it. The picture has to hold still.",
                ] };
                egui::CollapsingHeader::new("Recording tips").default_open(false).show(ui, |ui| {
                    for tip in [
                        "Headphones on, and the same distance from the mic every time.",
                        "No music, game sound, NVIDIA Broadcast or noise removal.",
                        how,
                    ].iter().chain(on_camera) {
                        ui.horizontal_top(|ui| {
                            ui.label(RichText::new("•").color(theme::ACCENT));
                            ui.add(egui::Label::new(*tip).wrap());
                        });
                    }
                });
            });
            ui.add_space(10.0);
            ui.horizontal(|ui| {
                let film = !self.settings.no_camera;
                let dressed = self.lib.group(&self.settings.outfit).is_some();
                let ready = !self.settings.mic_id.is_empty() && (!film || (dressed && !self.settings.camera_id.is_empty()));
                if ui.add_enabled(ready, theme::primary("Start session").min_size(vec2(150.0, 40.0))).clicked() {
                    self.start_session();
                }
                if film && !dressed {
                    ui.label(theme::muted("Choose the outfit you are wearing first."));
                }
                if self.settings.fake_chat && ui.add(egui::Button::new("Edit chat messages").min_size(vec2(0.0, 40.0))).clicked() {
                    let path = self.chat_file();
                    if let Some(path) = self.check(path) {
                        super::open_path(&path);
                    }
                }
            });
        });
    }

    /// The owner's editable copy of the chat.
    pub(super) fn chat_file(&self) -> anyhow::Result<std::path::PathBuf> {
        let path = self.lib.dir().join("chat.txt");
        if !path.exists() {
            std::fs::write(&path, BUNDLED)?;
        }
        Ok(path)
    }

    fn start_session(&mut self) {
        self.collect.test = None;
        // The camera can only be open once.
        self.collect.looking = None;
        self.collect.preview = None;
        let started = (|| {
            let bank = ChatBank::parse(&std::fs::read_to_string(self.chat_file()?)?)
                .map_err(|e| anyhow::anyhow!("There is a mistake in chat.txt. {e}"))?;
            let now = chrono::Local::now();
            let id = now.format("%Y%m%d-%H%M%S").to_string();
            let file = self.lib.dir().join("sessions").join(format!("{id}.wav"));
            let film = if self.settings.no_camera { None } else {
                let input = webcam_input(&self.settings.camera_id, Some(&self.settings.mic_id))?;
                Some(Box::new(Camera::start(&input, Some(&file.with_extension("mkv")))?) as Box<dyn Film>)
            };
            let input = Recorder::start(&self.settings.mic_id, Some(&file))?;
            let planner = Planner::new(bank, &self.lib, now.timestamp_millis() as u64);
            let mut session = if self.settings.fake_chat {
                Session::new(id, Box::new(input), planner, &self.lib)
            } else {
                self.friend = Some(Friend::start(self.lib.dir())?);
                self.collect.known = None;
                Session::talk(id, Box::new(input), planner, &self.lib, !self.settings.keys_only)
            };
            session.outfit = film.is_some().then(|| self.settings.outfit.clone());
            session.film = film;
            Ok(session)
        })();
        self.session = self.check(started);
        if self.session.is_some() {
            self.notice = None;
        }
    }

    pub(super) fn end_session(&mut self) {
        let Some(s) = self.session.take() else { return };
        let count = s.saved_count;
        let result = s.stop();
        // The friend only listened quickly. Luro learns from the careful text.
        if self.friend.take().is_some() && count > 0 && self.transcriber.is_none() {
            self.start_transcripts();
        }
        if self.check(result).is_some() {
            self.say(match count {
                0 => "Session ended. No answers were saved.".to_owned(),
                1 => "Session ended. 1 answer saved.".to_owned(),
                n => format!("Session ended. {n} answers saved."),
            });
        }
    }

    /// A talk: what the friend said, and whether the microphone is listening.
    fn talk_stage(&mut self, ui: &mut Ui) {
        let Some(s) = &mut self.session else { return };
        let Some(talk) = &mut s.talk else { return };
        let (waiting, mut hands_free) = (talk.waiting, talk.hands_free);
        let (answering, is_ready) = (s.input.take_seconds(), s.is_ready());
        let friend = s.feed.iter().rev().find(|e| !e.user.is_empty()).map(|e| e.user.clone());
        let heard = s.feed.back().is_some_and(|e| e.user.is_empty());
        let mut result = Ok(());

        let stroke = if answering.is_some() { theme::RED } else { theme::LINE };
        theme::card(ui).stroke(egui::Stroke::new(1.5, stroke)).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.set_min_height(190.0);
            match s.turn.event().cloned() {
                Some(e) => {
                    ui.label(theme::bold(&e.user).size(15.0).color(name_color(&e.user)));
                    ui.add(egui::Label::new(theme::bold(&e.text).size(25.0)).wrap());
                }
                None => {
                    ui.horizontal(|ui| {
                        ui.add(egui::Spinner::new());
                        ui.label(theme::muted(match &friend {
                            None => "Calling a friend. This takes about half a minute.".to_owned(),
                            Some(name) if heard => format!("{name} is typing"),
                            Some(name) => format!("{name} is listening to that"),
                        }));
                    });
                }
            }
            ui.add_space(14.0);
            if let Some(seconds) = answering {
                ui.horizontal(|ui| {
                    ui.label(theme::bold("Listening").size(18.0).color(theme::RED));
                    ui.label(theme::small(format!("{seconds:.0} s")));
                });
                ui.label(theme::small(if hands_free { format!("Just talk. When you are quiet for {PAUSE:.0} seconds, your friend answers.") } else { "Press Space when you are done.".into() }));
            } else if !waiting {
                ui.label(theme::small(if !is_ready { "Starting the camera" } else if hands_free { "Your turn" } else { "Press Space and talk." }));
            }
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                if answering.is_some() {
                    let done = egui::Button::new(theme::bold("Done (Space)").color(Color32::WHITE)).fill(Color32::from_rgb(176, 52, 58)).min_size(vec2(150.0, 42.0));
                    if ui.add(done).clicked() {
                        result = s.toggle(&mut self.lib);
                    }
                    if ui.add(egui::Button::new("Start over (R)").min_size(vec2(120.0, 42.0))).clicked() {
                        result = s.redo(&mut self.lib);
                    }
                } else if ui.add_enabled(!waiting && is_ready, theme::primary("Answer (Space)").min_size(vec2(150.0, 42.0))).clicked() {
                    result = s.toggle(&mut self.lib);
                }
                if ui.add_enabled(!waiting, egui::Button::new("Something else (N)").min_size(vec2(140.0, 42.0))).clicked() {
                    s.skip(&self.lib);
                }
            });
            ui.add_space(6.0);
            if ui.checkbox(&mut hands_free, "Listen by itself, without pressing anything").changed() {
                if let Some(talk) = &mut s.talk {
                    talk.hands_free = hands_free;
                }
                self.settings.keys_only = !hands_free;
            }
        });
        if self.settings.keys_only == hands_free {
            self.settings.keys_only = !hands_free;
        }
        ui.add_space(4.0);
        self.check(result);
        self.last_answer(ui, answering.is_some());
    }

    /// The answer that was just saved in a talk, and how it was said.
    fn last_answer(&mut self, ui: &mut Ui, busy: bool) {
        let Some(s) = &mut self.session else { return };
        let Some(last) = s.last.clone() else { return };
        let (mut result, mut play) = (Ok(()), false);
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(theme::bold("Your last answer"));
                ui.label(theme::small(format!("{:.0} s", last.report.seconds)));
                if last.report.warnings.is_empty() {
                    ui.label(RichText::new("Sounds clean").color(theme::ACCENT));
                }
                if last.filmed {
                    ui.label(RichText::new("On video").color(theme::ACCENT));
                }
            });
            for w in &last.report.warnings {
                ui.add(egui::Label::new(RichText::new(w).color(theme::WARN)).wrap());
            }
            ui.label(theme::small("How did you say it? Click the right one, or press 1 to 7."));
            ui.horizontal_wrapped(|ui| {
                for (n, mood) in MOODS.into_iter().enumerate() {
                    if ui.selectable_label(mood == last.mood, format!("{} {}", n + 1, theme::title_case(mood))).clicked() {
                        result = s.relabel(&mut self.lib, mood);
                    }
                }
            });
            ui.horizontal(|ui| {
                ui.add_enabled_ui(!busy, |ui| {
                    let playing = self.playing == last.item_id && self.player.is_playing();
                    play = ui.button(if playing { "Stop" } else { "Play" }).clicked();
                });
                if ui.button("Take it back (R)").clicked() {
                    result = s.redo(&mut self.lib);
                }
            });
        });
        self.check(result);
        if play {
            self.toggle_play(&last.item_id);
        }
    }

    fn stage(&mut self, ui: &mut Ui) {
        if self.session.as_ref().is_some_and(|s| s.talk.is_some()) {
            return self.talk_stage(ui);
        }
        let Some(s) = &mut self.session else { return };
        let mut result = Ok(());
        let answering = s.input.take_seconds();
        let is_ready = s.is_ready();
        let mut play = None;

        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(theme::small(if s.turn.mood.is_some() { "How you react" } else { "Situation" }));
                if s.turn.mood.is_some() {
                    return;
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if ui.add_enabled(answering.is_none(), egui::Button::new("New situation (S)")).clicked() {
                        s.new_scene(&self.lib);
                    }
                });
            });
            ui.label(theme::bold(theme::title_case(s.mood())).size(24.0).color(theme::ACCENT));
            let about = match s.turn.options[0].reaction {
                Reaction::GameBad => "Everything just went wrong. Be dramatic, and blame whoever did it.",
                Reaction::GameGood => "That went your way. Go wild, and hype up whoever did it.",
                Reaction::Tease => "Keep the stream alive. Talk to chat like you would while you play.",
                _ => &s.scene.situation,
            };
            ui.add(egui::Label::new(RichText::new(about).size(16.0)).wrap());
        });
        ui.add_space(4.0);

        let stroke = if answering.is_some() { theme::RED } else { theme::LINE };
        theme::card(ui).stroke(egui::Stroke::new(1.5, stroke)).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.set_min_height(150.0);
            let event = s.turn.event().cloned();
            match &event {
                Some(e) => {
                    ui.label(theme::small(e.reaction.name()));
                    if !e.user.is_empty() {
                        ui.label(theme::bold(&e.user).size(15.0).color(name_color(&e.user)));
                    }
                    ui.add(egui::Label::new(theme::bold(&e.text).size(23.0)).wrap());
                }
                None => {
                    ui.label(theme::small("Answer the one you would pick live"));
                    let mut chosen = None;
                    for (i, (e, (_, key))) in s.turn.options.iter().zip(CHOICE_KEYS).enumerate() {
                        if choice(ui, key, e).clicked() {
                            chosen = Some(i);
                        }
                    }
                    if let Some(i) = chosen {
                        s.choose(i);
                    }
                }
            }
            ui.add_space(12.0);
            ui.horizontal(|ui| match answering {
                None => {
                    let word = if is_ready { "Answer (Space)" } else { "Starting camera" };
                    if event.is_some() && ui.add_enabled(is_ready, theme::primary(word).min_size(vec2(170.0, 42.0))).clicked() {
                        result = s.toggle(&mut self.lib);
                    }
                    if ui.add(egui::Button::new(if event.is_some() { "Skip (N)" } else { "None of these (N)" }).min_size(vec2(90.0, 42.0))).clicked() {
                        s.skip(&self.lib);
                    }
                }
                Some(seconds) => {
                    let stop = egui::Button::new(theme::bold("Done (Space)").color(Color32::WHITE))
                        .fill(Color32::from_rgb(176, 52, 58)).min_size(vec2(170.0, 42.0));
                    if ui.add(stop).clicked() {
                        result = s.toggle(&mut self.lib);
                    }
                    if ui.add(egui::Button::new("Start over (R)").min_size(vec2(120.0, 42.0))).clicked() {
                        result = s.redo(&mut self.lib);
                    }
                    ui.label(theme::bold(format!("{seconds:.1} s")).size(18.0).color(theme::RED));
                    if seconds > crate::quality::MAX_SECONDS {
                        ui.label(theme::small(format!("Stops at {TAKE_LIMIT_SECONDS:.0} s")));
                    }
                }
            });
        });
        ui.add_space(4.0);

        if let Some(last) = s.last.clone() {
            theme::card(ui).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(theme::bold("Last answer"));
                    ui.label(theme::small(format!(
                        "{:.1} s, saved to {} and {}",
                        last.report.seconds, theme::title_case(&last.mood), last.reaction.name(),
                    )));
                });
                ui.horizontal(|ui| {
                    if last.report.warnings.is_empty() {
                        ui.label(RichText::new("Sounds clean").color(theme::ACCENT));
                    }
                    if last.filmed {
                        ui.label(RichText::new("On video").color(theme::ACCENT));
                    }
                });
                for w in &last.report.warnings {
                    ui.add(egui::Label::new(RichText::new(w).color(theme::WARN)).wrap());
                }
                ui.horizontal(|ui| {
                    ui.add_enabled_ui(answering.is_none(), |ui| {
                        let playing = self.playing == last.item_id && self.player.is_playing();
                        if ui.button(if playing { "Stop" } else { "Play" }).clicked() {
                            play = Some(last.item_id.clone());
                        }
                        if ui.button("Redo (R)").clicked() {
                            result = s.redo(&mut self.lib);
                        }
                    });
                });
            });
        }

        self.check(result);
        if let Some(id) = play {
            self.toggle_play(&id);
        }
    }

    fn chat_feed(&mut self, ui: &mut Ui) {
        let Some(s) = &self.session else { return };
        ui.label(theme::bold(if s.talk.is_some() { "Your talk" } else { "Live chat" }));
        ui.separator();
        ScrollArea::vertical().stick_to_bottom(true).auto_shrink(false).show(ui, |ui| {
            for e in &s.feed {
                let mut job = egui::text::LayoutJob::default();
                let font = egui::FontId::proportional(14.0);
                let mut add = |text: &str, color| job.append(text, 0.0, egui::TextFormat::simple(font.clone(), color));
                if !e.user.is_empty() {
                    add(&e.user, name_color(&e.user));
                    add("  ", theme::TEXT);
                } else if e.reaction == Reaction::Talk {
                    add("You  ", theme::ACCENT);
                }
                add(&e.text, match e.reaction {
                    Reaction::GameBad => theme::RED,
                    Reaction::GameGood => theme::ACCENT,
                    Reaction::Gift => theme::WARN,
                    _ => theme::TEXT,
                });
                job.wrap.max_width = ui.available_width();
                ui.add(egui::Label::new(job).wrap().selectable(false));
                ui.add_space(2.0);
            }
        });
    }
}

fn level_meter(ui: &mut Ui, level: f32) {
    let loud = db(level);
    let (word, color) = match loud {
        l if l > -3.0 => ("Too loud", theme::RED),
        l if l > -24.0 => ("Good", theme::ACCENT),
        l if l > -45.0 => ("Quiet", theme::WARN),
        _ => ("Silence", theme::MUTED),
    };
    theme::progress_colored(ui, ((loud + 60.0) / 60.0).clamp(0.0, 1.0), ui.available_width(), 8.0, color);
    ui.add_space(2.0);
    theme::pill(ui, word, color);
}

/// Each chatter keeps the same colour.
fn name_color(name: &str) -> Color32 {
    const COLORS: [Color32; 6] = [
        Color32::from_rgb(130, 178, 255), Color32::from_rgb(255, 158, 128), Color32::from_rgb(196, 160, 255),
        Color32::from_rgb(140, 214, 140), Color32::from_rgb(255, 150, 190), Color32::from_rgb(120, 210, 224),
    ];
    COLORS[name.bytes().fold(7usize, |h, b| h.wrapping_mul(31).wrapping_add(b as usize)) % COLORS.len()]
}

/// One message of a few to choose from. The whole row is the button.
fn choice(ui: &mut Ui, key: &str, e: &ChatEvent) -> egui::Response {
    let mut job = egui::text::LayoutJob::default();
    let mut add = |text: &str, size, color| job.append(text, 0.0, egui::TextFormat::simple(egui::FontId::proportional(size), color));
    add(key, 15.0, theme::MUTED);
    add("    ", 15.0, theme::MUTED);
    add(&e.user, 15.0, name_color(&e.user));
    add("   ", 15.0, theme::TEXT);
    add(&e.text, 18.0, theme::TEXT);
    job.wrap.max_width = ui.available_width() - 28.0;
    let size = vec2(ui.available_width(), 46.0);
    ui.allocate_ui_with_layout(size, Layout::left_to_right(Align::Center).with_main_justify(true).with_main_align(Align::Min), |ui| {
        ui.add(egui::Button::new(job).min_size(size))
    }).inner
}
