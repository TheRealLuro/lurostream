//! The Live screen: Luro reacts to the fake chat in the owner's words and voice, or says a typed line. OBS hears it as a microphone.
use super::{HubApp, pressed, theme};
use crate::audio::{Speaker, VoiceOut, speakers};
use crate::brain::{self, Brain};
use crate::chat::{ChatBank, ChatEvent, Planner};
use crate::model::MOODS;
use crate::voice::{Event, Voice, trained};
use egui::{Key, RichText, ScrollArea, Ui, vec2};
use std::path::{Path, PathBuf};
use std::time::Duration;

const THINKING: &str = "Thinking";
const CABLE_PAGE: &str = "https://vb-audio.com/Cable/#DownloadCable";

#[derive(Default)]
pub struct LiveState {
    pub(super) voice: Option<Voice>,
    /// The owner's trained voices, newest first, and the one picked. None is the stock voice.
    trained: Option<Vec<PathBuf>>,
    picked: Option<PathBuf>,
    speakers: Option<Vec<Speaker>>,
    /// Open while the voice runs: the cable to OBS, then the headphones.
    outputs: Vec<VoiceOut>,
    text: String,
    mood: usize,
    said: Vec<Said>,
    pub(super) brain: Option<Brain>,
    /// Draws from the same fake chat as Collect.
    planner: Option<Planner>,
    pub(super) event: Option<ChatEvent>,
}

impl LiveState {
    /// What the last line answered, its text, and how it went.
    pub(super) fn last_said(&self) -> Option<(Option<String>, String, String)> {
        self.said.last().map(|s| (s.to.clone(), s.text.clone(), s.result.clone()))
    }

    /// Forgets an answer that Luro is still writing, because something newer came up.
    pub(super) fn drop_answer(&mut self) {
        for s in self.said.iter_mut().filter(|s| s.result == THINKING) {
            s.result = "Skipped".into();
        }
    }

    /// Thinking or speaking.
    pub(super) fn is_busy(&self) -> bool {
        self.said.last().is_some_and(|s| s.result == THINKING || s.result == "Speaking")
    }
}

struct Said {
    /// What it is a reaction to, when Luro wrote it.
    to: Option<String>,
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

    /// Tests use this to answer without a graphics card.
    pub fn use_for_reacting(&mut self, brain: Option<Brain>) {
        self.live.brain = brain;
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
            ScrollArea::vertical().show(ui, |ui| {
                self.stream_section(ui);
                ui.add_space(20.0);
                self.react_section(ui);
                ui.add_space(20.0);
                self.say_section(ui);
            });
        });
    }

    /// Finds the trained voices, and picks the one chosen last time.
    fn pick_voice(&mut self) {
        if self.live.trained.is_none() {
            let found = trained(self.lib.dir());
            let wanted = found.iter().find(|p| p.file_stem().is_some_and(|n| n.to_string_lossy() == self.settings.voice));
            self.live.picked = wanted.or(found.first()).cloned();
            self.live.trained = Some(found);
        }
    }

    /// The voice that will speak, by name.
    pub fn picked_voice(&mut self) -> Option<String> {
        self.pick_voice();
        self.live.picked.as_deref().and_then(Path::file_stem).map(|n| n.to_string_lossy().into_owned())
    }

    /// The file of that voice.
    pub(super) fn voice_file(&mut self) -> Option<PathBuf> {
        self.pick_voice();
        self.live.picked.clone().or_else(|| self.live.trained.as_ref()?.first().cloned())
    }

    fn voice_section(&mut self, ui: &mut Ui) {
        let title = ui.label(theme::bold("Voice"));
        self.pick_voice();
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
        self.find_speakers();
        self.live.speakers.iter().flatten().any(Speaker::is_cable)
    }

    fn find_speakers(&mut self) {
        if self.live.speakers.is_none() {
            let found = speakers();
            self.live.speakers = Some(self.check(found).unwrap_or_default());
        }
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

    pub(super) fn next_event(&mut self) {
        if self.live.planner.is_none() {
            let bank = self.chat_file().and_then(|f| ChatBank::parse(&std::fs::read_to_string(f)?));
            let Some(bank) = self.check(bank) else { return };
            self.live.planner = Some(Planner::new(bank, &self.lib, chrono::Local::now().timestamp_millis() as u64));
        }
        self.live.event = self.live.planner.as_mut().map(|p| p.next_event(&self.lib));
    }

    fn react_section(&mut self, ui: &mut Ui) {
        ui.heading("React like me");
        ui.label(theme::muted("Something happens in the fake chat, and Luro answers it the way you answered things like it."));
        ui.add_space(8.0);
        if self.live.event.is_none() {
            self.next_event();
        }
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            let Some(event) = &mut self.live.event else { return };
            ui.horizontal_wrapped(|ui| {
                ui.label(theme::small(event.reaction.name()));
                ui.label(RichText::new(&event.user).color(theme::ACCENT));
            });
            let label = ui.label(theme::small("What happens. You can change it."));
            ui.add(egui::TextEdit::singleline(&mut event.text).desired_width(f32::INFINITY).char_limit(200)).labelled_by(label.id);
            ui.add_space(4.0);
            ui.horizontal(|ui| match &self.live.brain {
                None => {
                    let training = self.train.running.is_some();
                    if ui.add_enabled(!training, theme::primary("Start Luro")).on_disabled_hover_text("Wait until the training is done.").clicked() {
                        let started = Brain::start(self.lib.dir(), self.lib.dir().join("luro.log"));
                        self.live.brain = self.check(started);
                    }
                    ui.label(theme::small("Uses about 3.5 GB of graphics memory."));
                }
                Some(b) if !b.ready => {
                    ui.spinner();
                    ui.label("Luro is waking up");
                    if ui.button("Cancel").clicked() {
                        self.live.brain = None;
                    }
                }
                Some(_) => {
                    let busy = self.live.said.last().is_some_and(|s| s.result == THINKING);
                    if ui.add_enabled(!busy, theme::primary("Answer it").min_size(vec2(120.0, 34.0))).clicked() {
                        self.react();
                    }
                    if ui.add(egui::Button::new("Another one").min_size(vec2(0.0, 34.0))).clicked() {
                        self.next_event();
                    }
                    if ui.add(egui::Button::new("Turn Luro off").min_size(vec2(0.0, 34.0))).clicked() {
                        self.live.brain = None;
                    }
                }
            });
        });
    }

    pub(super) fn react(&mut self) {
        let (Some(event), Some(brain)) = (self.live.event.clone(), &mut self.live.brain) else { return };
        let sent = brain.react(self.live.said.len() as u64, &event);
        if self.check(sent).is_some() {
            let to = match event.reaction {
                _ if event.user.is_empty() => event.text,
                _ => format!("{}: {}", event.user, event.text),
            };
            self.live.said.push(Said { to: Some(to), text: String::new(), mood: MOODS[0], result: THINKING.into() });
        }
    }

    pub(super) fn run_brain(&mut self, ctx: &egui::Context) {
        let Some(brain) = &mut self.live.brain else { return };
        for event in brain.poll() {
            match event {
                brain::Event::Ready => {}
                brain::Event::Reply(r) => {
                    let mood = MOODS.iter().copied().find(|m| *m == r.mood).unwrap_or(MOODS[0]);
                    // An answer that was cut off by something newer is not said.
                    let Some(s) = self.live.said.get_mut(r.id as usize).filter(|s| s.result == THINKING) else { continue };
                    (s.text, s.mood) = (r.text.clone(), mood);
                    let speed = if self.settings.fast_voice { "fast" } else { &r.speed };
                    let sent = match &mut self.live.voice {
                        Some(voice) if voice.ready => {
                            s.result = "Speaking".into();
                            voice.say(r.id, &r.text, mood, speed)
                        }
                        _ => {
                            s.result = "Start the voice to hear it".into();
                            Ok(())
                        }
                    };
                    self.check(sent);
                }
                brain::Event::Failed { id, why } => {
                    if let Some(s) = self.live.said.get_mut(id as usize) {
                        s.result = format!("No answer. {why}");
                    }
                }
                brain::Event::Crashed(why) => {
                    self.live.brain = None;
                    for s in self.live.said.iter_mut().filter(|s| s.result == THINKING) {
                        s.result = "No answer".into();
                    }
                    self.check::<()>(Err(anyhow::anyhow!("Luro stopped. {why}")));
                    return;
                }
            }
        }
        ctx.request_repaint_after(Duration::from_millis(if self.live.brain.as_ref().is_some_and(|b| b.ready) { 50 } else { 200 }));
    }

    fn say_section(&mut self, ui: &mut Ui) {
        ui.heading("Say a line");
        ui.label(theme::muted("Type a line and pick a mood. Write ... where it should pause."));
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
            if ui.checkbox(&mut self.settings.fast_voice, "Talk faster").on_hover_text("For voices 1A and 1B, which talk slower than you do.").changed() {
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
                if let Some(to) = &s.to {
                    ui.label(theme::muted(to));
                }
                if !s.text.is_empty() {
                    ui.label(RichText::new(theme::title_case(s.mood)).color(theme::ACCENT));
                    ui.label(&s.text);
                }
                ui.label(theme::small(&s.result));
            });
        }
    }

    pub(super) fn start_voice(&mut self) {
        self.pick_voice();
        let started = Voice::start(self.lib.dir().join("voice.log"), self.live.picked.as_deref());
        self.live.voice = self.check(started);
    }

    fn speak(&mut self) {
        let mood = MOODS[self.live.mood];
        let text = self.live.text.trim().to_owned();
        let id = self.live.said.len() as u64;
        let Some(voice) = &mut self.live.voice else { return };
        let sent = voice.say(id, &text, mood, if self.settings.fast_voice { "fast" } else { "normal" });
        if self.check(sent).is_some() {
            self.live.said.push(Said { to: None, text, mood, result: "Speaking".into() });
        }
    }

    /// Silence at once, whatever is playing or waiting.
    pub(super) fn hush(&mut self) {
        if let Some(talk) = &mut self.stream.talk {
            let sent = talk.hush();
            self.check(sent);
        }
        self.twin.quiet();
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
        self.find_speakers();
        let list = self.live.speakers.clone().unwrap_or_default();
        let cable = list.iter().find(|s| s.is_cable());
        let own = list.iter().find(|s| s.is_default && !s.is_cable()).filter(|_| !self.settings.mute_headphones);
        for s in cable.into_iter().chain(own) {
            let opened = VoiceOut::open(&s.id);
            let opened = self.check(opened);
            self.live.outputs.extend(opened);
        }
    }

    /// Lets a piece of the voice be heard, by OBS and the owner.
    pub(super) fn play_sound(&mut self, id: u64, rate: u32, samples: &[f32]) {
        if self.live.outputs.is_empty() {
            self.open_outputs();
        }
        for out in &mut self.live.outputs {
            out.play(rate, samples);
        }
        let mood = self.live.said.get(id as usize).map_or(MOODS[0], |s| s.mood);
        self.twin_hears(id, mood, rate, samples);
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
                    let mood = self.live.said.get(id as usize).map_or(MOODS[0], |s| s.mood);
                    if let Some(face) = self.twin.live_face() {
                        // It comes back when its picture is ready.
                        face.hear(id, mood, rate, samples);
                    } else {
                        self.play_sound(id, rate, &samples);
                    }
                }
                Event::Done { id, first, seconds } => {
                    if let Some(face) = self.twin.live_face() {
                        face.done(id);
                    }
                    if let Some(s) = self.live.said.get_mut(id as usize).filter(|s| s.result == "Speaking") {
                        s.result = format!("{seconds:.1} s long, first sound after {first:.2} s");
                    }
                }
                Event::Failed { id, why } => {
                    if let Some(face) = self.twin.live_face() {
                        face.done(id);
                    }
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
