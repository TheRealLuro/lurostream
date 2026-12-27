//! The Live screen. For now: type a line, hear it, and send it to OBS as a microphone.
use super::{HubApp, pressed, theme};
use crate::audio::{Speaker, VoiceOut, speakers};
use crate::model::MOODS;
use crate::voice::{Event, Voice, trained};
use egui::{Key, RichText, ScrollArea, Ui, vec2};
use std::path::{Path, PathBuf};
use std::time::Duration;

const CABLE_PAGE: &str = "https://vb-audio.com/Cable/#DownloadCable";

#[derive(Default)]
pub struct LiveState {
    voice: Option<Voice>,
    /// The owner's trained voices, newest first, and the one picked. None is the stock voice.
    trained: Option<Vec<PathBuf>>,
    picked: Option<PathBuf>,
    speakers: Option<Vec<Speaker>>,
    /// Open while the voice runs: the cable to OBS, then the headphones.
    outputs: Vec<VoiceOut>,
    text: String,
    mood: usize,
    said: Vec<Said>,
}

struct Said {
    text: String,
    mood: &'static str,
    result: String,
}

impl HubApp {
    /// Tests use this to run without sound devices or a graphics card.
    pub fn use_for_live(&mut self, voice: Option<Voice>, speakers: Vec<Speaker>) {
        self.live.voice = voice;
        self.live.speakers = Some(speakers);
    }

    /// Looks again for trained voices, after training has made one.
    pub fn look_for_voices(&mut self) {
        self.live.trained = None;
    }

    pub(super) fn live_tab(&mut self, ui: &mut Ui) {
        if pressed(ui, Key::Escape) {
            self.hush();
        }
        let frame = |fill| egui::Frame::new().fill(fill).inner_margin(16);
        egui::Panel::left("live-left").exact_size(340.0).resizable(false).frame(frame(theme::PANEL)).show(ui, |ui| {
            ScrollArea::vertical().show(ui, |ui| {
                self.voice_section(ui);
                ui.add_space(16.0);
                self.obs_section(ui);
            });
        });
        egui::CentralPanel::default().frame(frame(theme::BG)).show(ui, |ui| {
            ScrollArea::vertical().show(ui, |ui| self.say_section(ui));
        });
    }

    fn voice_section(&mut self, ui: &mut Ui) {
        let title = ui.label(theme::bold("Voice"));
        if self.live.trained.is_none() {
            let found = trained(self.lib.dir());
            let wanted = found.iter().find(|p| p.file_stem().is_some_and(|n| n.to_string_lossy() == self.settings.voice));
            self.live.picked = wanted.or(found.first()).cloned();
            self.live.trained = Some(found);
        }
        match &self.live.voice {
            None => {
                let list = self.live.trained.clone().unwrap_or_default();
                if list.is_empty() {
                    ui.label(theme::small("A stock voice, until yours is trained."));
                } else {
                    let name = |p: Option<&Path>| p.and_then(Path::file_stem).map_or("Stock voice".into(), |n| n.to_string_lossy().into_owned());
                    egui::ComboBox::from_id_salt("voice").width(ui.available_width() - 4.0).selected_text(name(self.live.picked.as_deref()))
                        .show_ui(ui, |ui| {
                            for p in list.iter().map(|p| Some(p.clone())).chain([None]) {
                                let label = name(p.as_deref());
                                ui.selectable_value(&mut self.live.picked, p, label);
                            }
                        }).response.labelled_by(title.id);
                }
                ui.label(theme::small("Uses about 3.4 GB of graphics memory."));
                let training = self.train.running.is_some();
                if ui.add_enabled(!training, theme::primary("Start voice")).on_disabled_hover_text("Wait until the training is done.").clicked() {
                    self.start_voice();
                }
            }
            Some(v) if !v.ready => {
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label("Warming up");
                });
                ui.label(theme::small("The first time can take a few minutes, because it downloads what it needs."));
                if ui.button("Cancel").clicked() {
                    self.live.voice = None;
                }
            }
            Some(_) => {
                ui.label(RichText::new("Ready").color(theme::ACCENT));
                if ui.button("Turn voice off").clicked() {
                    self.turn_voice_off();
                }
            }
        }
    }

    pub(super) fn turn_voice_off(&mut self) {
        self.live.voice = None;
        self.live.outputs.clear();
    }

    /// True once the driver that carries the voice to OBS is installed.
    pub(super) fn has_cable(&mut self) -> bool {
        if self.live.speakers.is_none() {
            let found = speakers();
            self.live.speakers = Some(self.check(found).unwrap_or_default());
        }
        self.live.speakers.iter().flatten().any(Speaker::is_cable)
    }

    fn obs_section(&mut self, ui: &mut Ui) {
        ui.label(theme::bold("Microphone for OBS"));
        if self.has_cable() {
            ui.label(RichText::new("Connected").color(theme::ACCENT));
            ui.label("In OBS, add an Audio Input Capture and pick:");
            ui.label(theme::bold("CABLE Output"));
        } else {
            ui.label(RichText::new("Not set up yet").color(theme::WARN));
            ui.label("Windows needs a small free driver to show the voice as a microphone.");
            for step in ["1. Download the Windows version and unzip it.", "2. Right-click VBCABLE_Setup_x64 and pick Run as administrator.",
                "3. Restart the PC."] {
                ui.add(egui::Label::new(step).wrap());
            }
            ui.horizontal(|ui| {
                if ui.button("Download VB-CABLE").clicked() {
                    ui.ctx().open_url(egui::OpenUrl::new_tab(CABLE_PAGE));
                }
                if ui.button("Check again").clicked() {
                    self.live.speakers = None;
                }
            });
        }
        ui.add_space(6.0);
        let mut hear = !self.settings.mute_headphones;
        if ui.checkbox(&mut hear, "Play in my headphones too").changed() {
            self.settings.mute_headphones = !hear;
            self.save_settings();
            self.live.outputs.clear();
        }
    }

    fn say_section(&mut self, ui: &mut Ui) {
        ui.heading("Try the voice");
        ui.label(theme::muted("Type a line and pick a mood. Your twin will read the chat by itself here once Luro is connected."));
        ui.add_space(8.0);
        let ready = self.live.voice.as_ref().is_some_and(|v| v.ready);
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            let label = ui.label(theme::small("Line"));
            ui.add(egui::TextEdit::multiline(&mut self.live.text).desired_rows(3).desired_width(f32::INFINITY)
                .char_limit(400)).labelled_by(label.id);
            ui.horizontal_wrapped(|ui| {
                for (i, mood) in MOODS.iter().enumerate() {
                    if ui.selectable_label(self.live.mood == i, theme::title_case(mood)).clicked() {
                        self.live.mood = i;
                    }
                }
            });
            let mut fast = !self.settings.slow_voice;
            if ui.checkbox(&mut fast, "Talk faster").on_hover_text("Your first voice talks slower than you do. This brings it close to your pace.").changed() {
                self.settings.slow_voice = !fast;
                self.save_settings();
            }
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                let can = ready && !self.live.text.trim().is_empty();
                let speak = ui.add_enabled(can, theme::primary("Speak").min_size(vec2(120.0, 34.0)));
                if speak.on_disabled_hover_text(if ready { "Type a line first." } else { "Start the voice first." }).clicked() {
                    self.speak();
                }
                if ui.add_enabled(ready, egui::Button::new("Stop talking (Esc)").min_size(vec2(0.0, 34.0))).clicked() {
                    self.hush();
                }
            });
        });
        ui.add_space(10.0);
        for s in self.live.said.iter().rev().take(20) {
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new(theme::title_case(s.mood)).color(theme::ACCENT));
                ui.label(&s.text);
                ui.label(theme::small(&s.result));
            });
        }
    }

    fn start_voice(&mut self) {
        let started = Voice::start(self.lib.dir().join("voice.log"), self.live.picked.as_deref());
        self.live.voice = self.check(started);
    }

    fn speak(&mut self) {
        let mood = MOODS[self.live.mood];
        let text = self.live.text.trim().to_owned();
        let id = self.live.said.len() as u64;
        let Some(voice) = &mut self.live.voice else { return };
        let sent = voice.say(id, &text, mood, !self.settings.slow_voice);
        if self.check(sent).is_some() {
            self.live.said.push(Said { text, mood, result: "Speaking".into() });
        }
    }

    /// Silence at once, whatever is playing or waiting.
    pub(super) fn hush(&mut self) {
        for out in &mut self.live.outputs {
            out.stop();
        }
        if let Some(voice) = &mut self.live.voice
            && voice.ready
        {
            let sent = voice.stop();
            for s in self.live.said.iter_mut().filter(|s| s.result == "Speaking") {
                s.result = "Stopped".into();
            }
            self.check(sent);
        }
    }

    fn open_outputs(&mut self) {
        let list = self.live.speakers.clone().unwrap_or_default();
        let cable = list.iter().find(|s| s.is_cable());
        let own = list.iter().find(|s| s.is_default && !s.is_cable()).filter(|_| !self.settings.mute_headphones);
        for s in cable.into_iter().chain(own) {
            let opened = VoiceOut::open(&s.id);
            let opened = self.check(opened);
            self.live.outputs.extend(opened);
        }
    }

    pub(super) fn run_voice(&mut self, ctx: &egui::Context) {
        let Some(voice) = &mut self.live.voice else { return };
        for event in voice.poll() {
            match event {
                Event::Ready => {}
                Event::Sound { id, rate, samples } => {
                    // Pieces still on their way when Stop was pressed are not played.
                    if self.live.said.get(id as usize).is_none_or(|s| s.result != "Speaking") {
                        continue;
                    }
                    if self.live.outputs.is_empty() {
                        self.open_outputs();
                    }
                    for out in &mut self.live.outputs {
                        out.play(rate, &samples);
                    }
                }
                Event::Done { id, first, seconds } => {
                    if let Some(s) = self.live.said.get_mut(id as usize).filter(|s| s.result == "Speaking") {
                        s.result = format!("{seconds:.1} s long, first sound after {first:.2} s");
                    }
                }
                Event::Failed { id, why } => {
                    if let Some(s) = self.live.said.get_mut(id as usize) {
                        s.result = format!("Could not say this. {why}");
                    }
                }
                Event::Crashed(why) => {
                    self.live.voice = None;
                    self.live.outputs.clear();
                    self.check::<()>(Err(anyhow::anyhow!("The voice stopped. {why}")));
                    return;
                }
            }
        }
        ctx.request_repaint_after(Duration::from_millis(if self.live.voice.as_ref().is_some_and(|v| v.ready) { 30 } else { 200 }));
    }
}
