//! The window: tabs along the top, one screen each.
mod checklist;
mod collect;
mod data;
mod games;
mod events;
mod wall;
mod live;
mod stream;
pub mod theme;
mod train;
pub mod twin;

use crate::audio::Player;
use crate::library::{Library, write_json};
use crate::session::Session;
use crate::thumbs::Thumbs;
use crate::friend::{self, Friend};
use crate::session::Ask;
use crate::transcribe::{Event, Transcriber};
use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tab {
    Checklist,
    Collect,
    Data,
    Train,
    Games,
    Live,
    Twin,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Settings {
    pub mic_id: String,
    pub camera_id: String,
    /// Record the voice only.
    pub no_camera: bool,
    /// Answer the fake live chat instead of talking with a friend.
    pub fake_chat: bool,
    /// In a talk, start and stop every answer with a key.
    pub keys_only: bool,
    /// The outfit group worn last.
    pub outfit: String,
    pub mute_headphones: bool,
    /// The TikTok name whose LIVE sends gifts and comments, as the owner typed it.
    pub tiktok: String,
    /// The program whose music goes to the stream.
    pub music: String,
    /// 0 to 1.
    pub music_volume: f32,
    /// Makes the voice hurry. Version 1 needs it; later ones learned the owner's pace.
    pub fast_voice: bool,
    /// The trained voice in use. Empty means the newest.
    pub voice: String,
    /// For the 3D body, as the owner typed it.
    pub height: String,
}

/// Music at this volume stays well under the voice.
const MUSIC: f32 = 0.3;

pub struct HubApp {
    pub lib: Library,
    pub tab: Tab,
    pub session: Option<Session>,
    settings: Settings,
    player: Player,
    /// The clip that is playing.
    playing: String,
    thumbs: Thumbs,
    transcriber: Option<Transcriber>,
    transcript_failures: usize,
    /// Who the owner talks with while they record.
    friend: Option<Friend>,
    /// The number of the last thing it was asked. Older answers do not matter any more.
    friend_ask: u64,
    checklist: checklist::ChecklistState,
    collect: collect::CollectState,
    data: data::DataState,
    live: live::LiveState,
    stream: stream::StreamState,
    train: train::TrainState,
    games: games::GamesState,
    twin: twin::TwinState,
    /// Shown along the bottom until dismissed or replaced.
    notice: Option<Notice>,
}

struct Notice {
    text: String,
    is_error: bool,
}

impl HubApp {
    pub fn new(ctx: &egui::Context, lib: Library) -> Self {
        theme::apply(ctx);
        let mut settings: Settings = std::fs::read(lib.dir().join("settings.json"))
            .ok()
            .and_then(|b| serde_json::from_slice(&b).ok())
            .unwrap_or_default();
        if settings.music.is_empty() {
            settings.music_volume = MUSIC; // never set yet
        }
        let notice = (!lib.problems().is_empty())
            .then(|| Notice { text: lib.problems().join("\n"), is_error: true });
        let real = !settings.tiktok.trim().is_empty();
        Self {
            thumbs: Thumbs::new(ctx.clone(), lib.dir().join("thumbs")),
            lib,
            tab: Tab::Checklist,
            session: None,
            settings,
            player: Player::default(),
            transcriber: None,
            transcript_failures: 0,
            playing: String::new(),
            friend: None,
            friend_ask: 0,
            checklist: Default::default(),
            collect: Default::default(),
            data: Default::default(),
            live: Default::default(),
            stream: stream::StreamState::new(real),
            train: Default::default(),
            games: Default::default(),
            twin: Default::default(),
            notice,
        }
    }

    pub fn show(&mut self, ui: &mut egui::Ui) {
        egui::Panel::top("tabs")
            .frame(egui::Frame::new().fill(theme::PANEL).inner_margin(egui::Margin::symmetric(16, 10)))
            .show(ui, |ui| self.tabs(ui));
        self.run_import(ui.ctx());
        self.run_transcripts(ui.ctx());
        self.run_friend();
        self.run_voice(ui.ctx());
        self.run_brain(ui.ctx());
        self.run_stream(ui.ctx());
        self.run_twin(ui.ctx());
        self.run_training(ui.ctx());
        self.run_game_train(ui.ctx());
        self.run_session(ui);
        self.notice_bar(ui);
        match self.tab {
            Tab::Checklist => self.checklist_tab(ui),
            Tab::Collect => self.collect_tab(ui),
            Tab::Data => self.data_tab(ui),
            Tab::Train => self.train_tab(ui),
            Tab::Games => self.games_tab(ui),
            Tab::Live => self.live_tab(ui),
            Tab::Twin => self.twin_tab(ui),
        }
    }

    fn tabs(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            ui.label(theme::bold("lurostream").size(17.5).color(theme::ACCENT));
            ui.add_space(12.0);
            for (tab, name) in [(Tab::Checklist, "Checklist"), (Tab::Collect, "Collect"), (Tab::Data, "Data"), (Tab::Train, "Train"), (Tab::Games, "Games"), (Tab::Live, "Live"), (Tab::Twin, "Twin")] {
                let selected = self.tab == tab;
                let text = if selected {
                    theme::bold(name).color(theme::TEXT)
                } else {
                    theme::muted(name)
                };
                if ui.selectable_label(selected, text).clicked() {
                    self.tab = tab;
                }
            }
            if let Some(s) = &self.session {
                let (seconds, answering) = (s.input.seconds(), s.is_answering());
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui.add_enabled(!answering, egui::Button::new("End session")).clicked() {
                        self.end_session();
                    }
                    ui.label(theme::small(theme::clock(seconds)));
                    theme::pill(ui, "Session running", theme::RED);
                });
            } else if self.stream.collector.is_some() {
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    theme::pill(ui, "Live collecting", theme::ACCENT);
                });
            } else if self.stream.talk.is_some() {
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    theme::pill(ui, "Live streaming", theme::ACCENT);
                });
            }
        });
    }

    fn notice_bar(&mut self, ui: &mut egui::Ui) {
        let Some(notice) = &self.notice else { return };
        let mut close = false;
        egui::Panel::bottom("notice")
            .frame(egui::Frame::new().fill(theme::CARD).inner_margin(egui::Margin::symmetric(16, 8)))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        close = ui.button("Dismiss").clicked();
                        ui.with_layout(egui::Layout::left_to_right(egui::Align::Center), |ui| {
                            let color = if notice.is_error { theme::WARN } else { theme::TEXT };
                            ui.add(egui::Label::new(egui::RichText::new(&notice.text).color(color)).wrap());
                        });
                    });
                });
            });
        if close {
            self.notice = None;
        }
    }

    fn say(&mut self, text: impl Into<String>) {
        self.notice = Some(Notice { text: text.into(), is_error: false });
    }

    /// Shows a problem in the bar along the bottom.
    fn check<T>(&mut self, result: anyhow::Result<T>) -> Option<T> {
        result.map_err(|e| self.notice = Some(Notice { text: format!("{e:#}"), is_error: true })).ok()
    }

    /// Lines that still need their text written out.
    fn lines_without_text(&self) -> Vec<(String, std::path::PathBuf)> {
        self.lib.items()
            .filter(|i| i.status == crate::model::Status::Kept)
            .filter(|i| i.line.as_ref().is_some_and(|l| !l.has_text()))
            .map(|i| (i.id.clone(), self.lib.path_of(i)))
            .collect()
    }

    fn start_transcripts(&mut self) {
        let started = Transcriber::start(self.lines_without_text(), self.lib.dir().join("transcribe.log"));
        self.transcriber = self.check(started);
        self.transcript_failures = 0;
    }

    fn run_transcripts(&mut self, ctx: &egui::Context) {
        let Some(t) = &mut self.transcriber else { return };
        let events = t.poll();
        let done = t.done;
        for event in events {
            match event {
                Event::Text { id, text } => {
                    // Text typed in the meantime wins.
                    let untouched = self.lib.item(&id).and_then(|i| i.line.as_ref()).is_some_and(|l| l.text.is_empty());
                    if untouched {
                        let result = self.lib.set_text(&id, &text, false);
                        self.check(result);
                    }
                }
                Event::Failed { .. } => self.transcript_failures += 1,
                Event::Finished => {
                    self.transcriber = None;
                    let good = done - self.transcript_failures;
                    self.say(match self.transcript_failures {
                        0 => format!("Wrote out {good} lines. Give them a quick read and fix any mistakes."),
                        n => format!("Wrote out {good} lines. {n} could not be read."),
                    });
                }
                Event::Crashed(why) => {
                    self.transcriber = None;
                    self.check::<()>(Err(anyhow::anyhow!("Writing out lines stopped after {done}. {why}")));
                }
            }
        }
        ctx.request_repaint_after(std::time::Duration::from_millis(200));
    }

    /// Passes answers to the friend, and what it says to the session.
    fn run_friend(&mut self) {
        let Some(f) = &mut self.friend else { return };
        let Some(s) = &mut self.session else {
            self.friend = None;
            return;
        };
        let mut sent = Ok(());
        for ask in s.asks() {
            self.friend_ask += 1;
            let clip = if let Ask::Answer(id) = &ask { self.lib.item(id).map(|i| self.lib.path_of(i)) } else { None };
            sent = sent.and(match (ask, clip) {
                (Ask::Again, _) => f.again(self.friend_ask),
                (_, Some(clip)) => std::path::absolute(clip).map_err(Into::into).and_then(|c| f.answer(self.friend_ask, &c)),
                _ => f.open(self.friend_ask),
            });
        }
        let mut gone = None;
        for event in f.poll() {
            match event {
                friend::Event::Ready { thinks: true } => {}
                friend::Event::Ready { .. } => self.notice = Some(Notice {
                    text: "There is no room on the graphics card, so your friend only has set questions. Close the stream and games for a real talk.".into(),
                    is_error: false,
                }),
                friend::Event::Heard { id, text } if id == self.friend_ask && !text.is_empty() => s.heard(text),
                friend::Event::Says { id, user, text, mood } if id == self.friend_ask => s.says(user, text, &mood),
                friend::Event::Sayings(found) => self.collect.learned(found),
                friend::Event::Failed { id, why } if id == self.friend_ask => {
                    self.notice = Some(Notice { text: format!("Your friend did not get that. {why}"), is_error: true });
                    s.reopen();
                }
                friend::Event::Crashed(why) => gone = Some(why),
                _ => {}
            }
        }
        if self.check(sent).is_none() || gone.is_some() {
            self.end_session();
            let why = gone.unwrap_or_default();
            self.check::<()>(Err(anyhow::anyhow!("The talk stopped, and your answers are saved. {why}")));
        }
    }

    /// For tests: talks with this friend instead of the real one.
    pub fn use_friend(&mut self, friend: Friend) {
        self.friend = Some(friend);
    }

    fn save_settings(&mut self) {
        let result = write_json(&self.lib.dir().join("settings.json"), &self.settings);
        self.check(result);
    }

    /// Plays a clip, or stops it if it is the one playing.
    fn toggle_play(&mut self, id: &str) {
        if let Some(path) = self.lib.item(id).map(|i| self.lib.path_of(i)) {
            self.toggle_file(id, &path);
        }
    }

    fn toggle_file(&mut self, id: &str, path: &std::path::Path) {
        if self.is_playing(id) {
            self.player.stop();
            return;
        }
        let result = self.player.play(path);
        if self.check(result).is_some() {
            self.playing = id.to_owned();
        }
    }

    fn is_playing(&self, id: &str) -> bool {
        self.playing == id && self.player.is_playing()
    }
}

impl eframe::App for HubApp {
    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        self.show(ui);
    }

    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {
        if let Some(s) = self.session.take() {
            let _ = s.stop();
        }
    }
}

/// Opens a file in whatever Windows uses for it.
fn open_path(path: &std::path::Path) {
    let _ = std::process::Command::new("explorer").arg(path).spawn();
}

/// True on the first press only, not while a key is held. The key is used up, so a button cannot also react to it.
fn pressed(ui: &egui::Ui, wanted: egui::Key) -> bool {
    ui.input_mut(|i| {
        let mut hit = false;
        i.events.retain(|e| match e {
            egui::Event::Key { key, pressed: true, repeat, modifiers, .. } if *key == wanted && modifiers.is_none() => {
                hit |= !repeat;
                false
            }
            _ => true,
        });
        hit
    })
}
