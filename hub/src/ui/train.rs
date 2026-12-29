//! The Train screen: make a new version of the voice, then hear which one is closer without knowing which is which.
use super::{HubApp, theme};
use crate::games::CollectedGameStats;
use crate::library::write_json;
use crate::live_collect::LiveIngestJob;
use crate::model::{MOODS, Status, mood_group_id};
use crate::train::{PARTS, Comparison, End, Training, next_name};
use crate::voice::trained;
use egui::{RichText, ScrollArea, Ui, vec2};
use std::collections::BTreeMap;
use std::path::PathBuf;
use std::time::Duration;

/// Less than this cannot teach a voice.
const ENOUGH: f32 = 5.0 * 60.0;

#[derive(Clone, Copy, PartialEq)]
pub(super) enum AfterIngest {
    RefreshOnly,
    TrainVoiceAndChat,
    TrainEverything,
}

#[derive(Default)]
pub struct TrainState {
    pub(super) running: Option<Training>,
    /// None until looked for.
    compare: Option<Option<Comparison>>,
    /// The voice picked for each line.
    votes: BTreeMap<usize, String>,
    show_names: bool,
    /// Scroll down to the result, which has just been opened.
    jump: bool,
    pub(super) ingest_job: Option<LiveIngestJob>,
    pub(super) after_ingest: Option<AfterIngest>,
    pub(super) queued_games: bool,
    pub(super) ingest_note: String,
}

struct Material {
    lines: usize,
    seconds: f32,
    without_text: usize,
}

impl HubApp {
    /// Tests use this to run without training anything.
    pub fn use_for_training(&mut self, running: Option<Training>) {
        self.train.running = running;
        self.train.compare = None;
    }

    pub(super) fn train_tab(&mut self, ui: &mut Ui) {
        egui::CentralPanel::default().frame(egui::Frame::new().fill(theme::BG).inner_margin(16)).show(ui, |ui| {
            ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
                theme::page(ui, 860.0, |ui| {
                    self.make_section(ui);
                    ui.add_space(18.0);
                    self.compare_section(ui);
                    ui.add_space(14.0);
                    self.mood_readiness_chart(ui);
                    ui.add_space(12.0);
                    theme::card(ui).show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        self.all_collected_section(ui);
                    });
                });
            });
        });
    }

    fn material(&self) -> Material {
        let mut m = Material { lines: 0, seconds: 0.0, without_text: 0 };
        for item in self.lib.items().filter(|i| i.status == Status::Kept) {
            let Some(line) = &item.line else { continue };
            if !MOODS.iter().any(|mood| item.groups.contains(&mood_group_id(mood))) {
                continue;
            }
            if line.has_text() {
                m.lines += 1;
                m.seconds += line.seconds;
            } else {
                m.without_text += 1;
            }
        }
        m
    }

    fn make_section(&mut self, ui: &mut Ui) {
        ui.horizontal(|ui| {
            ui.heading("Make a new voice");
            theme::help_tip(ui, "Trains a custom voice clone using transcribed answers across your 7 moods. Needs at least 5:00 minutes.");
        });
        let m = self.material();
        ui.label(theme::muted(format!("{} answers are ready, {} of talking.", m.lines, theme::clock(m.seconds))));
        ui.add_space(6.0);
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            if let Some(t) = &self.train.running {
                let mut stop = false;
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label(theme::bold(&t.name));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        stop = ui.button("Stop training").clicked();
                        if let Some(left) = t.now.left {
                            ui.label(theme::muted(format!("about {} min left", (left / 60.0).ceil().max(1.0))));
                        }
                    });
                });
                ui.add_space(4.0);
                theme::progress(ui, t.now.share, ui.available_width());
                ui.add_space(4.0);
                ui.add(egui::Label::new(&t.now.doing).wrap());
                ui.label(theme::small("You can keep recording. The live voice stays off, because both do not fit on the graphics card."));
                if stop {
                    self.train.running = None;
                    self.say("Training stopped. Your other voices are still there.");
                }
                return;
            }
            // Compact voice readiness milestone bar
            let full_target = 55.0 * 60.0;
            theme::milestone_bar(
                ui,
                m.seconds / full_target,
                ui.available_width(),
                if m.seconds >= ENOUGH { theme::ACCENT } else { theme::WARN },
                &[(ENOUGH / full_target, "5:00 min to train"), (18.33 / 55.0, "18:20 solid tone"), (36.67 / 55.0, "36:40 expressive range"), (1.0, "55:00 full 7 moods")],
                &format!("Voice readiness: {} / 55:00", theme::clock(m.seconds)),
            );
            ui.add_space(4.0);
            if m.without_text > 0 {
                ui.horizontal(|ui| {
                    ui.label(RichText::new(format!("{} answers have no text yet and will be left out.", m.without_text)).color(theme::WARN));
                    match &self.transcriber {
                        Some(t) => drop(ui.label(theme::muted(format!("Writing out {} of {}", t.done, t.total)))),
                        None => {
                            if ui.button("Write out").clicked() {
                                self.start_transcripts();
                            }
                        }
                    }
                });
                ui.add_space(6.0);
            }
            let name = next_name(self.lib.dir());
            ui.horizontal(|ui| {
                let button = theme::primary(format!("Train {name}")).min_size(vec2(180.0, 34.0));
                let ready = m.seconds >= ENOUGH && self.transcriber.is_none();
                let why = if self.transcriber.is_some() { "Wait until the text is written out." } else { "Record at least 5 minutes first." };
                if ui.add_enabled(ready, button).on_disabled_hover_text(why).clicked() {
                    self.start_training(&name);
                }
                // Measured on an RTX 5070: about 40 s for each minute of talking, and 5 minutes around it.
                let minutes = (5.0 + m.seconds / 60.0 * 0.65).round();
                ui.label(theme::small(format!("~{minutes} min · 9 GB VRAM")));
                theme::help_tip(ui, "Takes about this many minutes and 9 GB of graphics memory. Close games before training.");
            });
        });
    }

    fn mood_readiness_chart(&self, ui: &mut Ui) {
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(theme::bold("Voice Material Breakdown (7 moods)"));
                theme::help_tip(ui, "Recorded seconds per mood compared to recommended targets (55:00 total).");
            });
            ui.add_space(4.0);
            let mood_bars: Vec<_> = MOODS
                .iter()
                .enumerate()
                .map(|(i, mood)| {
                    let counts = self.lib.counts(&mood_group_id(mood));
                    let target = self.lib.group(&mood_group_id(mood)).map_or(420.0, |g| g.targets.minutes as f32 * 60.0).max(60.0);
                    theme::BarEntry {
                        label: theme::title_case(&mood[..mood.len().min(5)]),
                        share: counts.seconds / target,
                        value_label: format!("{} / {}", theme::clock(counts.seconds), theme::clock(target)),
                        color: theme::CHART_PALETTE[i % theme::CHART_PALETTE.len()],
                        tooltip: format!("{} answers in {}", counts.lines, mood),
                    }
                })
                .collect();
            theme::vertical_bar_chart(ui, 92.0, &mood_bars);
        });
    }

    fn all_collected_section(&mut self, ui: &mut Ui) {
        let gstats = CollectedGameStats::read(self.lib.dir());
        let review_count = self.lib.items().filter(|i| i.status == Status::Kept && i.line.as_ref().is_some_and(|l| l.needs_review())).count();
        ui.horizontal_wrapped(|ui| {
            ui.label(theme::bold("All-in-one training from collected data"));
            theme::help_tip(ui, "Pipeline runs live transcription, attributes comment/gift pairs & picker rewards, exports Parquet tables, and trains Voice, Chat/Picker, and Game AIs.");
            theme::pill(ui, format!("{review_count} unreviewed"), if review_count > 0 { theme::WARN } else { theme::MUTED });
            theme::pill(ui, format!("Strimmer {}", gstats.strimmer_sessions), theme::BLUE);
            theme::pill(ui, format!("Leaf Blower {}", gstats.leaf_blower_sessions), theme::VIOLET);
            theme::pill(ui, format!("{} Parquet", gstats.tabular_files), theme::ACCENT);
        });
        ui.add_space(6.0);
        if let Some(job) = &self.train.ingest_job {
            let st = job.status();
            ui.horizontal(|ui| {
                ui.spinner();
                ui.label(if st.message.is_empty() { "Transcribing live clips, computing picker rewards, exporting Parquet..." } else { &st.message });
            });
            return;
        }
        let voice_free = self.train.running.is_none();
        let game_free = self.games.train_job.is_none();
        ui.horizontal_wrapped(|ui| {
            if ui.add_enabled(voice_free && game_free, theme::primary("Train EVERYTHING (Voice + Chat + Games)"))
                .on_hover_text("Ingests all new live recordings, updates corpus & chat pairs, then trains Voice and Strimmer/Leaf Blower AIs.").clicked()
            {
                self.start_all_ingest(AfterIngest::TrainEverything);
            }
            if ui.add_enabled(voice_free, egui::Button::new("Ingest live data & train Voice + Chat"))
                .on_hover_text("Transcribes & attributes live recordings and starts voice training without running game RL.").clicked()
            {
                self.start_all_ingest(AfterIngest::TrainVoiceAndChat);
            }
            if ui.add_enabled(game_free, egui::Button::new("Train Game AIs from collected data"))
                .on_hover_text("Trains Strimmer and Leaf Blower bots using all human recordings and tabular map Parquet exports.").clicked()
            {
                let secs = self.train_budget_seconds();
                self.start_game_train_job("all", secs);
            }
            if ui.button("Ingest & export only")
                .on_hover_text("Processes live WAVs, writes comment/gift pairs & live_picks.jsonl, and exports game Parquet tables without training.").clicked()
            {
                self.start_all_ingest(AfterIngest::RefreshOnly);
            }
        });
        if let Some(job) = &self.games.train_job {
            let st = job.status();
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.spinner();
                ui.label(if st.message.is_empty() { "Training Strimmer & Leaf Blower..." } else { &st.message });
            });
            theme::progress_colored(ui, st.percent.clamp(0.05, 1.0), ui.available_width(), 8.0, theme::ACCENT);
        }
        if !self.train.ingest_note.is_empty() {
            ui.label(theme::small(&self.train.ingest_note));
        }
    }

    pub(super) fn start_all_ingest(&mut self, next: AfterIngest) {
        self.train.after_ingest = Some(next);
        self.train.ingest_note.clear();
        let started = LiveIngestJob::start_all(self.lib.dir());
        self.train.ingest_job = self.check(started);
    }

    fn start_training(&mut self, name: &str) {
        self.turn_voice_off();
        let voices = trained(self.lib.dir());
        let older = voices.iter().find(|v| v.file_stem().is_some_and(|n| n.to_string_lossy() == self.settings.voice)).or(voices.first());
        let started = Training::start(self.lib.dir(), name, older.map(PathBuf::as_path));
        self.train.running = self.check(started);
    }

    pub(super) fn run_training(&mut self, ctx: &egui::Context) {
        if let Some(job) = &mut self.train.ingest_job {
            if let Some(ok) = job.try_wait() {
                let st = job.status();
                self.train.ingest_job = None;
                let after = self.train.after_ingest.take();
                if ok {
                    let _ = self.lib.reload();
                    self.train.ingest_note = if st.message.is_empty() { "All live sessions ingested and exported.".into() } else { st.message };
                    self.say(self.train.ingest_note.clone());
                    match after {
                        Some(AfterIngest::TrainVoiceAndChat) => {
                            let m = self.material();
                            if m.seconds >= ENOUGH {
                                let name = next_name(self.lib.dir());
                                self.start_training(&name);
                            } else {
                                self.say(format!("Ingest complete. Need {:.1} more min of kept voice clips to train voice ({:.1} / 5.0 min).", ((ENOUGH - m.seconds) / 60.0).max(0.0), m.seconds / 60.0));
                            }
                        }
                        Some(AfterIngest::TrainEverything) => {
                            let m = self.material();
                            if m.seconds >= ENOUGH {
                                self.train.queued_games = true;
                                let name = next_name(self.lib.dir());
                                self.start_training(&name);
                            } else {
                                let secs = self.train_budget_seconds();
                                self.start_game_train_job("all", secs);
                                self.say("Training game AIs from all collected data (record at least 5 min voice to also train a new voice).");
                            }
                        }
                        _ => {}
                    }
                } else {
                    self.train.ingest_note = "Live ingest failed. Check session logs in data/sessions.".into();
                }
            }
            ctx.request_repaint_after(Duration::from_millis(300));
        }
        let Some(t) = &mut self.train.running else { return };
        if let Some(end) = t.poll() {
            let name = t.name.clone();
            self.train.running = None;
            let run_games = std::mem::take(&mut self.train.queued_games);
            match end {
                End::Done => {
                    self.train.compare = None;
                    self.train.votes.clear();
                    self.train.show_names = false;
                    self.look_for_voices();
                    if run_games {
                        let secs = self.train_budget_seconds();
                        self.start_game_train_job("all", secs);
                        self.say(format!("{name} finished; now training game AIs from all collected data."));
                    } else {
                        self.say(format!("{name} is ready. Compare it in the Train tab."));
                    }
                }
                End::Failed(why) => drop(self.check::<()>(Err(anyhow::anyhow!("{name} could not be made. {why}")))),
            }
        }
        ctx.request_repaint_after(Duration::from_millis(500));
    }

    fn compare_section(&mut self, ui: &mut Ui) {
        if self.train.compare.is_none() {
            self.train.compare = Some(Comparison::latest(self.lib.dir()));
        }
        let Some(Some(c)) = self.train.compare.clone() else { return };
        if c.pair(0).is_none() {
            return;
        }
        ui.heading("Which one sounds more like you?");
        ui.label(theme::muted("Listen to both and pick one. The order is mixed, so you cannot tell which voice is which."));
        ui.add_space(6.0);
        for (i, line) in c.lines.iter().enumerate() {
            let Some(names) = c.pair(i) else { continue };
            theme::card(ui).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new(theme::title_case(&line.mood)).color(theme::ACCENT));
                    ui.label(&line.text);
                });
                ui.horizontal(|ui| {
                    for (label, name) in ["first", "second"].into_iter().zip(names) {
                        let shown = if self.train.show_names { name.to_owned() } else { label.to_owned() };
                        if let Some(file) = line.takes.get(name) {
                            self.play_button(ui, &shown, c.dir.join(file));
                        }
                        let picked = self.train.votes.get(&i).is_some_and(|v| v == name);
                        let pick = ui.selectable_label(picked, "More like me");
                        pick.widget_info(|| egui::WidgetInfo::selected(egui::Role::RadioButton, true, picked, format!("Line {}: the {label} is more like me", i + 1)));
                        if pick.clicked() {
                            self.train.votes.insert(i, name.to_owned());
                        }
                        ui.add_space(14.0);
                    }
                    if let Some(real) = &line.real {
                        self.play_button(ui, "the real you", c.dir.join(real));
                    }
                });
                if self.train.show_names {
                    for (name, beside) in &line.beside {
                        ui.label(theme::small(format!("{name}: {}", beside.describe())));
                    }
                }
            });
            ui.add_space(6.0);
        }
        self.result_section(ui, &c);
    }

    fn result_section(&mut self, ui: &mut Ui, c: &Comparison) {
        let voted = self.train.votes.len();
        if !self.train.show_names {
            ui.horizontal(|ui| {
                if ui.add_enabled(voted > 0, theme::primary("Show the result")).on_disabled_hover_text("Pick at least one first.").clicked() {
                    self.train.show_names = true;
                    self.train.jump = true;
                    let picks: Vec<_> = self.train.votes.iter().map(|(i, v)| (&c.lines[*i].text, v)).collect();
                    let saved = write_json(&c.dir.join("picks.json"), &picks);
                    self.check(saved);
                }
                ui.label(theme::muted(format!("{voted} of {} picked", c.lines.len())));
            });
            return;
        }
        let result = theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(theme::bold("Result").size(16.0));
                theme::help_tip(ui, "1.00 matches your own voice baseline; 0.00 is a completely different speaker.");
            });
            let score_bars: Vec<_> = c
                .voices
                .iter()
                .enumerate()
                .map(|(i, (name, scores))| {
                    let overall = scores.get("all").copied().or_else(|| c.cosine.get(name).copied()).unwrap_or(0.0);
                    let cos = c.cosine.get(name).copied().unwrap_or(0.0);
                    theme::BarEntry {
                        label: name.clone(),
                        share: overall,
                        value_label: format!("{overall:.2} overall (cos {cos:.2})"),
                        color: theme::CHART_PALETTE[i % theme::CHART_PALETTE.len()],
                        tooltip: format!("Picked {} times by you", self.train.votes.values().filter(|v| *v == name).count()),
                    }
                })
                .collect();
            if !score_bars.is_empty() {
                theme::subtle_card(ui).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.label(theme::small("Overall similarity graph"));
                    theme::vertical_bar_chart(ui, 82.0, &score_bars);
                });
                ui.add_space(6.0);
            }
            egui::Grid::new("scores").num_columns(PARTS.len() + 3).spacing(vec2(18.0, 8.0)).show(ui, |ui| {
                ui.label("");
                ui.label(theme::small("Your picks"));
                for (_, head, meaning) in PARTS {
                    ui.label(theme::small(head)).on_hover_text(meaning);
                }
                ui.label(theme::small("Cosine")).on_hover_text("Plain cosine similarity to your voice.");
                ui.end_row();
                let number = |ui: &mut Ui, n: Option<&f32>| ui.label(n.map_or("-".to_owned(), |n| format!("{n:.2}")));
                for (name, scores) in &c.voices {
                    ui.label(theme::bold(name));
                    ui.label(self.train.votes.values().filter(|v| *v == name).count().to_string());
                    for (part, ..) in PARTS {
                        number(ui, scores.get(part));
                    }
                    number(ui, c.cosine.get(name));
                    ui.end_row();
                }
                if !c.give.is_empty() {
                    ui.label(theme::small("Give or take")).on_hover_text("How much a score varies by chance. Smaller differences mean nothing.");
                    ui.label("");
                    for (part, ..) in PARTS {
                        ui.label(theme::small(c.give.get(part).map_or(String::new(), |n| format!("{n:.2}"))));
                    }
                    ui.end_row();
                }
            });
            if let (Some(you), Some(other)) = (c.cosine.get("you"), c.cosine.get("somebody else")) {
                ui.label(theme::small(format!("Your own recordings have a cosine of {you:.2}, and somebody else {other:.2}.")));
            }
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                for name in c.voices.keys() {
                    if self.settings.voice == *name {
                        ui.label(RichText::new(format!("{name} is in use")).color(theme::ACCENT));
                    } else if ui.button(format!("Use {name}")).clicked() {
                        self.settings.voice = name.clone();
                        self.save_settings();
                        self.look_for_voices();
                    }
                }
            });
            ui.label(theme::small("The scores also hear your mic and room, so your own picks count more."));
        });
        if std::mem::take(&mut self.train.jump) {
            result.response.scroll_to_me(Some(egui::Align::Max));
        }
    }

    fn play_button(&mut self, ui: &mut Ui, label: &str, file: PathBuf) {
        let id = file.to_string_lossy().into_owned();
        let playing = self.is_playing(&id);
        if ui.button(if playing { format!("Stop {label}") } else { format!("Play {label}") }).clicked() {
            self.toggle_file(&id, &file);
        }
    }
}
