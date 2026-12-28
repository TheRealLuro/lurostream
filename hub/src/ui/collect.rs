//! The Collect screen: answer a fake live chat out loud.
use super::{HubApp, pressed, theme};
use crate::audio::{Mic, Recorder, mics};
use crate::camera::{Camera, FRAME, Film, PREVIEW, Rolling, SLOW, Webcam, webcam_input, webcams};
use crate::checklist::{PARTS, voice_goals};
use crate::chat::{BUNDLED, ChatBank, ChatEvent, Planner};
use crate::model::*;
use crate::quality::db;
use crate::session::{Input, Session, TAKE_LIMIT_SECONDS};
use egui::{Align, Color32, Key, Layout, RichText, ScrollArea, Ui, vec2};
use std::time::Duration;

#[derive(Default)]
pub struct CollectState {
    mics: Option<Vec<Mic>>,
    /// Open only while "Test mic" is on. Never written to disk.
    test: Option<Box<dyn Input>>,
    /// Slowly falling peak, so the meter is readable.
    held_level: f32,
    cameras: Option<Vec<Webcam>>,
    /// Open only while the owner checks the picture. Never written to disk.
    pub looking: Option<Box<dyn Film>>,
    preview: Option<(u64, egui::TextureHandle)>,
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
        if pressed(ui, Key::S) {
            s.new_scene(&self.lib);
        }
        for (i, (key, _)) in CHOICE_KEYS.into_iter().enumerate() {
            if s.turn.options.len() > 1 && pressed(ui, key) {
                s.choose(i);
            }
        }
        for (key, mood) in DIGITS.into_iter().zip(MOODS) {
            if pressed(ui, key) {
                s.set_mood(mood);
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
            theme::progress(ui, goal.have / goal.want.max(1.0), ui.available_width());
        }
        if let Some(s) = &mut self.session {
            if let Some(mood) = pick {
                s.set_mood(mood);
            }
            ui.add_space(10.0);
            ui.label(theme::small(format!("{} saved this session", s.saved_count)));
        }
    }

    fn before_session(&mut self, ui: &mut Ui) {
        theme::page(ui, 640.0, |ui| {
            ui.add_space(24.0);
            ui.heading(format!("Record part {} of {PARTS}", voice_goals(&self.lib).0));
            ui.add(egui::Label::new(theme::muted(
                "A pretend live chat sends you messages, gifts and game moments. Answer them out loud the way you would on stream.",
            )).wrap());
            ui.add_space(8.0);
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
                ui.label(theme::bold("Before you start"));
                let on_camera: &[&str] = if self.settings.no_camera { &[] } else { &[
                    "Chest up, headset on, with plenty of light on your face. A dim room makes the camera slow.",
                    "Hands away from your face while you talk, and nobody else in the picture.",
                    "Turn off tracking and beauty effects in EMEET Studio, then close it. The picture has to hold still.",
                ] };
                for tip in [
                    "Headphones on, and the same distance from the mic every time.",
                    "No music, game sound, NVIDIA Broadcast or noise removal.",
                    "React, don't read. 2 to 10 seconds is best, with a longer story now and then.",
                ].iter().chain(on_camera) {
                    ui.horizontal_top(|ui| {
                        ui.label(RichText::new("•").color(theme::ACCENT));
                        ui.add(egui::Label::new(*tip).wrap());
                    });
                }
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
                if ui.add(egui::Button::new("Edit chat messages").min_size(vec2(0.0, 40.0))).clicked() {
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
            let mut session = Session::new(id, Box::new(input), planner, &self.lib);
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
        if self.check(result).is_some() {
            self.say(match count {
                0 => "Session ended. No answers were saved.".to_owned(),
                1 => "Session ended. 1 answer saved.".to_owned(),
                n => format!("Session ended. {n} answers saved."),
            });
        }
    }

    fn stage(&mut self, ui: &mut Ui) {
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
        ui.label(theme::bold("Live chat"));
        ui.separator();
        ScrollArea::vertical().stick_to_bottom(true).auto_shrink(false).show(ui, |ui| {
            for e in &s.feed {
                let mut job = egui::text::LayoutJob::default();
                let font = egui::FontId::proportional(14.0);
                let mut add = |text: &str, color| job.append(text, 0.0, egui::TextFormat::simple(font.clone(), color));
                if !e.user.is_empty() {
                    add(&e.user, name_color(&e.user));
                    add("  ", theme::TEXT);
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
    let (rect, _) = ui.allocate_exact_size(vec2(ui.available_width(), 8.0), egui::Sense::hover());
    ui.painter().rect_filled(rect, 4.0, theme::LINE);
    let mut bar = rect;
    bar.set_width(rect.width() * ((loud + 60.0) / 60.0).clamp(0.0, 1.0));
    ui.painter().rect_filled(bar, 4.0, color);
    ui.label(RichText::new(word).size(12.5).color(color));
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
