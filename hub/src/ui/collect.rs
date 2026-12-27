//! The Collect screen: answer a fake live chat out loud.
use super::{HubApp, pressed, theme};
use crate::audio::{Mic, Recorder, mics};
use crate::chat::{BUNDLED, ChatBank, Planner};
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
}

const DIGITS: [Key; 8] =
    [Key::Num1, Key::Num2, Key::Num3, Key::Num4, Key::Num5, Key::Num6, Key::Num7, Key::Num8];

impl HubApp {
    pub(super) fn collect_tab(&mut self, ui: &mut Ui) {
        if self.session.is_some() {
            self.session_keys(ui);
            self.session_tick(ui);
        }
        let frame = |fill| egui::Frame::new().fill(fill).inner_margin(16);
        egui::Panel::left("collect-left").exact_size(300.0).resizable(false).frame(frame(theme::PANEL)).show(ui, |ui| {
            ScrollArea::vertical().show(ui, |ui| {
                self.mic_section(ui);
                ui.add_space(12.0);
                self.progress_section(ui);
            });
        });
        if self.session.is_some() {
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
        for (key, mood) in DIGITS.into_iter().zip(MOODS) {
            if pressed(ui, key) {
                s.set_mood(mood);
            }
        }
        self.check(result);
    }

    fn session_tick(&mut self, ui: &Ui) {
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
        let running = self.session.is_some();

        let before = self.settings.mic_id.clone();
        ui.add_enabled_ui(!running, |ui| {
            let name = chosen.as_ref().map_or("No microphone found", |m| m.name.as_str());
            egui::ComboBox::from_id_salt("mic").width(ui.available_width()).truncate().selected_text(name).show_ui(ui, |ui| {
                for m in &list {
                    ui.selectable_value(&mut self.settings.mic_id, m.id.clone(), &m.name);
                }
            }).response.labelled_by(title.id);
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

        let level = self.session.as_ref().map(|s| s.input.level())
            .or_else(|| self.collect.test.as_ref().map(|t| t.level()));
        if let Some(level) = level {
            self.collect.held_level = level.max(self.collect.held_level * 0.93);
            level_meter(ui, self.collect.held_level);
            ui.ctx().request_repaint_after(Duration::from_millis(50));
        }
        if !running {
            ui.horizontal(|ui| {
                let testing = self.collect.test.is_some();
                if ui.button(if testing { "Stop test" } else { "Test mic" }).clicked() {
                    self.collect.test = None;
                    if !testing {
                        let opened = Recorder::start(&self.settings.mic_id, None);
                        self.collect.test = self.check(opened).map(|r| Box::new(r) as Box<dyn Input>);
                    }
                }
                if ui.button("Refresh list").clicked() {
                    self.collect.mics = None;
                }
            });
        }
    }

    fn progress_section(&mut self, ui: &mut Ui) {
        let current = self.session.as_ref().map(|s| s.scene.mood.clone());
        ui.label(theme::bold("Moods"));
        let mut pick = None;
        for (n, mood) in MOODS.iter().enumerate() {
            let id = mood_group_id(mood);
            let have = self.lib.counts(&id).seconds / 60.0;
            let want = self.lib.group(&id).map_or(0.0, |g| g.targets.minutes);
            let left = (want - have).max(0.0);
            let is_current = current.as_deref() == Some(*mood);
            ui.horizontal(|ui| {
                ui.add_sized([14.0, 18.0], egui::Label::new(theme::small((n + 1).to_string())));
                let name = RichText::new(theme::title_case(mood)).color(if is_current { theme::ACCENT } else { theme::TEXT });
                if current.is_none() {
                    ui.label(name);
                } else if ui.add(egui::Button::new(name).frame(false)).clicked() {
                    pick = Some(*mood);
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(theme::small(if left > 0.05 { format!("{left:.1} min left") } else { "Done".into() }));
                });
            });
            theme::progress(ui, if want > 0.0 { have / want } else { 1.0 }, ui.available_width());
        }
        if let (Some(mood), Some(s)) = (pick, &mut self.session) {
            s.set_mood(mood);
        }
        ui.add_space(12.0);
        ui.label(theme::bold("Reactions"));
        for r in Reaction::ALL {
            let id = r.group_id();
            let have = self.lib.counts(&id).lines;
            let want = self.lib.group(&id).map_or(0, |g| g.targets.lines);
            ui.horizontal(|ui| {
                ui.label(r.name());
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(theme::small(format!("{have} of {want}")));
                });
            });
            theme::progress(ui, if want > 0 { have as f32 / want as f32 } else { 1.0 }, ui.available_width());
        }
    }

    fn before_session(&mut self, ui: &mut Ui) {
        ui.add_space(24.0);
        ui.heading("Stream to a chat that isn't there");
        ui.add(egui::Label::new(theme::muted(
            "The chat shows you messages, gifts and game moments. Answer them out loud the way you would live. \
             Each answer is saved with its mood and what you were answering.",
        )).wrap());
        ui.add_space(10.0);
        for tip in [
            "Use your normal mic at the same distance every time, with headphones on.",
            "Turn off music, game sound, NVIDIA Broadcast and any noise removal.",
            "Stay in the situation shown. React, don't read.",
            "Answers of 2 to 10 seconds are best. Tell a longer story now and then.",
        ] {
            ui.horizontal_top(|ui| {
                ui.label(RichText::new("•").color(theme::ACCENT));
                ui.add(egui::Label::new(tip).wrap());
            });
        }
        ui.add_space(14.0);
        ui.horizontal(|ui| {
            let ready = !self.settings.mic_id.is_empty();
            if ui.add_enabled(ready, theme::primary("Start session").min_size(vec2(150.0, 38.0))).clicked() {
                self.start_session();
            }
            if ui.button("Edit chat messages").clicked() {
                let path = self.chat_file();
                if let Some(path) = self.check(path) {
                    super::open_path(&path);
                }
            }
        });
    }

    /// The owner's editable copy of the chat.
    fn chat_file(&self) -> anyhow::Result<std::path::PathBuf> {
        let path = self.lib.dir().join("chat.txt");
        if !path.exists() {
            std::fs::write(&path, BUNDLED)?;
        }
        Ok(path)
    }

    fn start_session(&mut self) {
        self.collect.test = None;
        let started = (|| {
            let bank = ChatBank::parse(&std::fs::read_to_string(self.chat_file()?)?)
                .map_err(|e| anyhow::anyhow!("There is a mistake in chat.txt. {e}"))?;
            let now = chrono::Local::now();
            let id = now.format("%Y%m%d-%H%M%S").to_string();
            let file = self.lib.dir().join("sessions").join(format!("{id}.wav"));
            let input = Recorder::start(&self.settings.mic_id, Some(&file))?;
            let planner = Planner::new(bank, &self.lib, now.timestamp_millis() as u64);
            Ok(Session::new(id, Box::new(input), planner, &self.lib))
        })();
        self.session = self.check(started);
        if self.session.is_some() {
            self.notice = None;
        }
    }

    fn end_session(&mut self) {
        let Some(s) = self.session.take() else { return };
        let count = s.saved_count;
        let result = s.input.stop();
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
        let mut play = None;
        let mut end = false;

        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(theme::small("Situation"));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if ui.add_enabled(answering.is_none(), egui::Button::new("New situation (S)")).clicked() {
                        s.new_scene(&self.lib);
                    }
                });
            });
            ui.label(theme::bold(theme::title_case(&s.scene.mood)).size(24.0).color(theme::ACCENT));
            ui.add(egui::Label::new(RichText::new(&s.scene.situation).size(16.0)).wrap());
        });
        ui.add_space(4.0);

        let stroke = if answering.is_some() { theme::RED } else { theme::LINE };
        theme::card(ui).stroke(egui::Stroke::new(1.5, stroke)).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.set_min_height(150.0);
            ui.horizontal(|ui| {
                ui.label(theme::small(s.up_next.reaction.name()));
            });
            if s.up_next.reaction == Reaction::Game {
                ui.add(egui::Label::new(theme::bold(&s.up_next.text).size(23.0)).wrap());
            } else {
                ui.label(theme::bold(&s.up_next.user).size(15.0).color(name_color(&s.up_next.user)));
                ui.add(egui::Label::new(theme::bold(&s.up_next.text).size(23.0)).wrap());
            }
            ui.add_space(12.0);
            ui.horizontal(|ui| match answering {
                None => {
                    if ui.add(theme::primary("Answer (Space)").min_size(vec2(170.0, 42.0))).clicked() {
                        result = s.toggle(&mut self.lib);
                    }
                    if ui.add(egui::Button::new("Skip (N)").min_size(vec2(90.0, 42.0))).clicked() {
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
                        last.report.seconds, theme::title_case(&last.mood), last.event.reaction.name(),
                    )));
                });
                if last.report.warnings.is_empty() {
                    ui.label(RichText::new("Sounds clean").color(theme::ACCENT));
                }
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
        ui.add_space(10.0);
        ui.horizontal(|ui| {
            end = ui.add_enabled(answering.is_none(), egui::Button::new("End session")).clicked();
            ui.label(theme::small(format!("{} saved this session", s.saved_count)));
        });

        self.check(result);
        if let Some(id) = play {
            self.toggle_play(&id);
        }
        if end {
            self.end_session();
        }
    }

    fn chat_feed(&mut self, ui: &mut Ui) {
        let Some(s) = &mut self.session else { return };
        ui.label(theme::bold("Live chat"));
        ui.label(theme::small("Click a message to answer that one instead."));
        ui.separator();
        let mut picked = None;
        ScrollArea::vertical().stick_to_bottom(true).auto_shrink(false).show(ui, |ui| {
            for (i, e) in s.feed.iter().enumerate() {
                let mut job = egui::text::LayoutJob::default();
                let font = egui::FontId::proportional(14.0);
                let mut add = |text: &str, color| job.append(text, 0.0, egui::TextFormat::simple(font.clone(), color));
                match e.reaction {
                    Reaction::Game => add(&e.text, theme::ACCENT),
                    r => {
                        add(&e.user, name_color(&e.user));
                        add("  ", theme::TEXT);
                        add(&e.text, if r == Reaction::Gift { theme::WARN } else { theme::TEXT });
                    }
                }
                job.wrap.max_width = ui.available_width();
                let label = egui::Label::new(job).wrap().selectable(false).sense(egui::Sense::click());
                if ui.add(label).on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {
                    picked = Some(i);
                }
                ui.add_space(2.0);
            }
        });
        if let Some(i) = picked {
            s.pick(i);
        }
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
