//! The Games screen: training that goes on until it is turned off, all the practice games at once, how far each player has come, and the events.
use super::{HubApp, theme, wall::Wall};
use crate::games::{self, Chat, CollectedGameStats, GAMES, GameTrainJob, Lane, Picture, Prices, Training, Watching};
use egui::{Align2, Color32, FontId, RichText, ScrollArea, Sense, Stroke, Ui, pos2, vec2};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

/// A typical TikTok live is close to this step, see games/README.md.
const TYPICAL: u32 = 4;
/// Minutes of the owner's own play for one game.
const ENOUGH: f32 = 10.0;
const CROWDS: [&str; 4] = ["No events", "A typical live", "Your busiest chat", "10 events at once"];

#[derive(Clone, Copy, Default, PartialEq)]
pub enum Page {
    #[default]
    Live,
    Progress,
    You,
    Events,
}

#[derive(Default)]
pub struct GamesState {
    now: Training,
    running: bool,
    read: Option<Instant>,
    /// The button was pressed and it has not happened yet.
    waiting: Option<(bool, Instant)>,
    /// Which of `CROWDS` to watch with.
    crowd: usize,
    watching: Option<Watching>,
    page: Page,
    /// Viewers' events while the owner plays.
    busy: bool,
    pub(super) wall: Wall,
    /// What the owner set, once it was read.
    pub(super) chat: Option<Chat>,
    pub(super) prices: Option<Prices>,
    /// Whose events are shown.
    pub(super) event_game: usize,
    pub(super) train_job: Option<GameTrainJob>,
    pub(super) train_seconds: u32,
    pub(super) train_note: String,
    stats_cache: Option<(Instant, CollectedGameStats)>,
}

impl HubApp {
    pub(super) fn train_budget_seconds(&self) -> u32 {
        if self.games.train_seconds == 0 { 120 } else { self.games.train_seconds }
    }

    pub(super) fn collected_game_stats(&mut self) -> CollectedGameStats {
        let stale = self.games.stats_cache.as_ref().is_none_or(|(t, _)| t.elapsed() > Duration::from_secs(2));
        if stale {
            let stats = CollectedGameStats::read(self.lib.dir());
            self.games.stats_cache = Some((Instant::now(), stats.clone()));
            return stats;
        }
        self.games.stats_cache.as_ref().map(|(_, s)| s.clone()).unwrap_or_default()
    }

    pub(super) fn start_game_train_job(&mut self, target: &str, seconds: u32) {
        if self.games.running {
            let _ = games::stop(self.lib.dir());
        }
        self.games.train_note.clear();
        let started = GameTrainJob::start(self.lib.dir(), target, seconds.max(30));
        self.games.train_job = self.check(started);
    }

    pub(super) fn run_game_train(&mut self, ctx: &egui::Context) {
        let Some(job) = &mut self.games.train_job else { return };
        if let Some(ok) = job.try_wait() {
            let st = job.status();
            self.games.train_job = None;
            self.games.stats_cache = None;
            if ok {
                self.games.train_note = if st.message.is_empty() { "Finished training game AIs from all collected data.".into() } else { st.message };
                self.say(self.games.train_note.clone());
            } else {
                let err = crate::worker::last_words(&self.lib.dir().join("games/train_all.log"));
                self.games.train_note = format!("Game training failed: {err}");
                self.check::<()>(Err(anyhow::anyhow!("{}", self.games.train_note)));
            }
            return;
        }
        ctx.request_repaint_after(Duration::from_millis(400));
    }
    pub(super) fn games_tab(&mut self, ui: &mut Ui) {
        if self.games.read.is_none_or(|t| t.elapsed() > Duration::from_secs(1)) {
            self.games.now = Training::read(self.lib.dir());
            self.games.running = self.games.now.is_running();
            self.games.read = Some(Instant::now());
        }
        if self.games.chat.is_none() {
            self.games.chat = Some(Chat::read(self.lib.dir()));
            let prices = Prices::read();
            self.games.prices = self.check(prices);
        }
        ui.ctx().request_repaint_after(Duration::from_secs(1));
        egui::CentralPanel::default().frame(egui::Frame::new().fill(theme::BG).inner_margin(16)).show(ui, |ui| {
            self.training_switch(ui);
            ui.add_space(8.0);
            match self.games.page {
                Page::Live => self.wall(ui),
                Page::Progress => self.scrolling(ui, |app, ui| {
                    for (id, name) in GAMES {
                        app.player_card(ui, id, name);
                        ui.add_space(10.0);
                    }
                }),
                Page::You => self.scrolling(ui, Self::you_play),
                Page::Events => self.scrolling(ui, Self::events_page),
            }
        });
    }

    fn scrolling(&mut self, ui: &mut Ui, add: impl FnOnce(&mut Self, &mut Ui)) {
        ScrollArea::vertical().auto_shrink(false).show(ui, |ui| theme::page(ui, 860.0, |ui| add(self, ui)));
    }

    pub(super) fn lane(&self, id: &str) -> Lane {
        self.games.now.games.get(id).cloned().unwrap_or_default()
    }

    pub(super) fn is_training(&self) -> bool {
        self.games.running
    }

    /// Opens the real game with the best player in it.
    pub(super) fn watch(&mut self, id: &str) {
        self.open_game(id, self.games.crowd, None, None);
    }

    /// The same, with everything viewers should see on top.
    pub(super) fn watch_stream(&mut self, id: &str, crowd: usize, picture: Picture, tiktok: Option<&str>) {
        self.open_game(id, crowd, Some(picture), tiktok);
    }

    /// Opens the game for live human collection with synced session metadata and tabular RL capture.
    pub(super) fn watch_live_collect(&mut self, id: &str, crowd: usize, picture: Picture, tiktok: Option<&str>, session_id: &str) -> bool {
        self.games.watching = None;
        if self.games.chat.is_none() {
            self.games.chat = Some(Chat::read(self.lib.dir()));
        }
        let chat = self.games.chat.clone().unwrap_or_default();
        let crowd = match crowd {
            0 => chat.crowd("none", id),
            1 => chat.crowd(&TYPICAL.to_string(), id),
            2 => chat.crowd(&chat.goal.to_string(), id),
            _ => "pile10".to_owned(),
        };
        let mine_dir = self.lib.dir().join("games/mine");
        let opened = Watching::start_with_session(id, &crowd, Some(&mine_dir), Some(picture), tiktok, Some(session_id));
        self.games.watching = self.check(opened);
        self.games.watching.is_some()
    }

    pub(super) fn close_game(&mut self) {
        self.games.watching = None;
    }

    pub(super) fn crowd_picker(ui: &mut Ui, crowd: &mut usize) {
        egui::ComboBox::from_id_salt("watch-crowd").selected_text(CROWDS[*crowd]).width(150.0).show_ui(ui, |ui| {
            for (i, name) in CROWDS.iter().enumerate() {
                ui.selectable_value(crowd, i, *name);
            }
        });
    }

    fn open_game(&mut self, id: &str, crowd: usize, stream: Option<Picture>, tiktok: Option<&str>) {
        self.games.watching = None; // both would use the same address
        if self.games.chat.is_none() {
            self.games.chat = Some(Chat::read(self.lib.dir()));
        }
        let chat = self.games.chat.clone().unwrap_or_default();
        let crowd = match crowd {
            0 => chat.crowd("none", id), // real gifts still come in, with the limits the owner set
            1 => chat.crowd(&TYPICAL.to_string(), id),
            2 => chat.crowd(&chat.goal.to_string(), id),
            _ => "pile10".to_owned(),
        };
        let opened = Watching::start(id, &crowd, None, stream, tiktok);
        self.games.watching = self.check(opened);
    }

    /// Opens the real game for the owner, and writes down everything they do in it.
    fn play_myself(&mut self, id: &str) {
        self.games.watching = None;
        let chat = self.games.chat.clone().unwrap_or_default();
        let crowd = chat.crowd(&if self.games.busy { TYPICAL.to_string() } else { "none".to_owned() }, id);
        let opened = Watching::start(id, &crowd, Some(&self.lib.dir().join("games/mine")), None, None);
        self.games.watching = self.check(opened);
    }

    fn you_play(&mut self, ui: &mut Ui) {
        ui.horizontal(|ui| {
            ui.label(theme::bold("Play yourself & train").size(16.0));
            theme::help_tip(ui, "Records your keys, mouse movement, map distances to walls/dips/obstacles, and live events.\nControls: WASD walk · Mouse turn · Shift run · Space or Left-Click use tool · Esc pause.");
        });
        ui.label(theme::muted("Record your own gameplay to teach obstacle avoidance and live event recovery."));
        ui.add_space(6.0);
        let stats = self.collected_game_stats();
        let secs = self.train_budget_seconds();
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal_wrapped(|ui| {
                ui.label(theme::bold("Train from all collected data").size(15.0));
                theme::help_tip(ui, "Exports labeled map tables and runs RL + behavioral cloning across collected gameplay.");
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    theme::pill(ui, format!("{} Parquet", stats.tabular_files), theme::ACCENT);
                    theme::pill(ui, format!("Leaf Blower: {} ({:.1}m)", stats.leaf_blower_sessions, stats.leaf_blower_minutes), theme::VIOLET);
                    theme::pill(ui, format!("Strimmer: {} ({:.1}m)", stats.strimmer_sessions, stats.strimmer_minutes), theme::BLUE);
                });
            });
            ui.add_space(6.0);
            if let Some(job) = &self.games.train_job {
                let st = job.status();
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label(if st.message.is_empty() { "Training game models from collected data..." } else { &st.message });
                });
                theme::progress_colored(ui, st.percent.clamp(0.05, 1.0), ui.available_width(), 8.0, theme::ACCENT);
            } else {
                ui.horizontal_wrapped(|ui| {
                    let mut budget = secs;
                    ui.label("Training time:");
                    ui.selectable_value(&mut budget, 60, "60s Quick");
                    ui.selectable_value(&mut budget, 120, "2m Balanced");
                    ui.selectable_value(&mut budget, 300, "5m Deep");
                    self.games.train_seconds = budget;
                    if ui.add(theme::primary("Train all game AIs from collected data")).clicked() {
                        self.start_game_train_job("all", budget);
                    }
                    if ui.button("Train Strimmer").clicked() {
                        self.start_game_train_job("strimmer", budget);
                    }
                    if ui.button("Train Leaf Blower").clicked() {
                        self.start_game_train_job("leaf-blower", budget);
                    }
                });
                if !self.games.train_note.is_empty() {
                    ui.label(theme::small(&self.games.train_note));
                }
            }
        });
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            ui.label("While you play:");
            ui.radio_value(&mut self.games.busy, false, "No events");
            ui.radio_value(&mut self.games.busy, true, "A typical live");
        });
        ui.add_space(8.0);
        for (id, name) in GAMES.into_iter().filter(|g| g.0 != "dropper") {
            let (played, learned) = (games::played(self.lib.dir(), id), self.lane(id).learned);
            let mut play = false;
            theme::card(ui).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(theme::bold(name).size(16.0));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        play = ui.add(theme::primary(&format!("Play {name}"))).clicked();
                    });
                });
                theme::milestone_bar(
                    ui,
                    (played / ENOUGH).min(1.0),
                    ui.available_width(),
                    if played >= games::NEW_PLAY { theme::ACCENT } else { theme::WARN },
                    &[(games::NEW_PLAY / ENOUGH, "3m: Imitation unlocked"), (1.0, "10m: Goal reached")],
                    &format!("{name}: {played:.1} / {ENOUGH:.0} min"),
                );
                ui.add_space(3.0);
                ui.label(if played >= ENOUGH { format!("{played:.1} minutes recorded. That is enough. More still helps.") } else { format!("{played:.1} of {ENOUGH:.0} minutes recorded.") });
                let next = if played - learned >= games::NEW_PLAY {
                    "Its next round of training learns from how you play."
                } else if learned > 0.0 {
                    "Your player has learned from this."
                } else {
                    "It starts to learn from you after 3 minutes."
                };
                ui.label(theme::small(next));
            });
            ui.add_space(10.0);
            if play {
                self.play_myself(id);
            }
        }
    }

    fn training_switch(&mut self, ui: &mut Ui) {
        let running = self.games.running;
        if self.games.waiting.is_some_and(|(want, since)| want == running || since.elapsed() > Duration::from_secs(90)) {
            self.games.waiting = None;
        }
        ui.horizontal(|ui| {
            ui.heading("Game players");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                match self.games.waiting {
                    Some((want, _)) => {
                        ui.label(theme::muted(if want { "Starting" } else { "Saving and stopping" }));
                        ui.spinner();
                    }
                    None => {
                        let button = if running { egui::Button::new("Stop training") } else { theme::primary("Start training") };
                        if ui.add(button.min_size(vec2(140.0, 32.0))).clicked() {
                            let done = if running { games::stop(self.lib.dir()) } else { games::start() };
                            if self.check(done).is_some() {
                                self.games.waiting = Some((!running, Instant::now()));
                            }
                        }
                    }
                }
            });
        });
        ui.label(theme::muted(if running {
            format!("{} practice games are running at once. They go on when you close the hub, until you press Stop.", self.games.now.games.values().map(|l| l.sessions).sum::<u32>())
        } else {
            "Training is off. What they learned is saved.".to_owned()
        }));
        ui.add_space(6.0);
        ui.horizontal(|ui| {
            for (page, name) in [(Page::Live, "Live view"), (Page::Progress, "Progress"), (Page::You, "You play"), (Page::Events, "Events")] {
                ui.selectable_value(&mut self.games.page, page, name);
            }
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if self.games.watching.is_some() && ui.button("Close the game").clicked() {
                    self.games.watching = None;
                }
                Self::crowd_picker(ui, &mut self.games.crowd);
                ui.label("Watch in 3D with");
            });
        });
    }

    fn player_card(&mut self, ui: &mut Ui, id: &str, name: &str) {
        let lane = self.lane(id);
        let running = self.games.running;
        let mut watch = false;
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(theme::bold(name).size(16.0));
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    watch = ui.button(format!("Watch {name}")).clicked();
                    if running {
                        ui.label(theme::small(doing(&lane)));
                    }
                });
            });
            if lane.step == 0 {
                ui.label(theme::muted("Has not trained yet."));
                return;
            }
            ui.add_space(6.0);
            steps(ui, &lane, self.games.now.steps);
            ui.add_space(6.0);
            for line in progress(id, &lane) {
                ui.label(line);
            }
            chart(ui, id, &lane);
            ui.label(theme::small(format!("{} games at once. Practised for {}. A better player took over {}.", lane.sessions, hours(lane.minutes), times(lane.better))));
            if !lane.problem.is_empty() {
                ui.add(egui::Label::new(RichText::new(format!("The last round failed and will be tried again. {}", lane.problem)).color(theme::WARN)).wrap());
            }
        });
        if watch {
            self.watch(id);
        }
    }
}

/// One box for each step from rare gifts to many, filled up to where it practises. It stops at the busiest chat the owner chose.
fn steps(ui: &mut Ui, lane: &Lane, all: u32) {
    ui.horizontal(|ui| {
        ui.label(theme::small("Few gifts"));
        ui.spacing_mut().item_spacing.x = 4.0;
        for step in 1..=all {
            let (rect, hover) = ui.allocate_exact_size(vec2(34.0, 12.0), egui::Sense::hover());
            let fill = if step < lane.step { theme::ACCENT.gamma_multiply(0.45) } else if step == lane.step { theme::ACCENT } else { theme::LINE };
            ui.painter().rect_filled(rect, 3.0, fill);
            if let Some(kept) = lane.kept.get(&step.to_string()) {
                hover.on_hover_text(format!("Step {step}, a gift every {:.0} seconds: plays {:.0}% as well as with no events", games::seconds_between(step), kept * 100.0));
            }
        }
        ui.label(theme::small("Many gifts"));
        ui.add_space(8.0);
        ui.label(format!("Step {} of {all}", lane.step));
    });
}

fn progress(id: &str, lane: &Lane) -> Vec<String> {
    let mut out = Vec::new();
    if let Some(kept) = lane.kept.get(&lane.step.to_string()) {
        // Some events bring more to do, so a score can even go up.
        out.push(if *kept >= 1.0 { "At this step it plays as well as with no events.".to_owned() } else { format!("At this step it plays {:.0}% as well as with no events.", kept * 100.0) });
    }
    let change = |crowd: &str| {
        let [then, now] = *lane.since_start.get(crowd)?;
        Some(if id == "dropper" { format!("{:.0}% to {:.0}% of levels", then * 100.0, now * 100.0) } else { format!("{:+.0}%", (now - then) / then.abs().max(1.0) * 100.0) })
    };
    if let (Some(normal), Some(storm)) = (change("normal"), change("worst")) {
        out.push(format!("Since the first day: {normal} in a typical live, {storm} in your busiest chat."));
    }
    if let (Some(normal), Some(worst)) = (lane.streak.get("normal"), lane.streak.get("worst")) {
        out.push(format!("Longest streak in three hours of play: {} levels in a typical live, {} in your busiest chat.", normal.best_streak, worst.best_streak));
    }
    out
}

/// How well the best player did after each round. Every round is on new tries, so the lines wobble a little.
fn chart(ui: &mut Ui, id: &str, lane: &Lane) {
    let mut lines = vec![("Typical live", TYPICAL, theme::BLUE)];
    if lane.goal != TYPICAL && lane.goal > 0 {
        lines.push(("Busiest chat", lane.goal, theme::WARN));
    }
    let rounds = &lane.history;
    if rounds.len() < 2 {
        ui.label(theme::small("A chart of how it is learning shows here after two rounds."));
        return;
    }
    let share = id == "dropper";
    let text = |v: f32| if share { format!("{:.0}%", v * 100.0) } else { format!("{v:.0}") };
    let score = |i: usize, step: u32| rounds[i].scores.get(&step.to_string()).copied();
    let top = if share { 1.0 } else { lines.iter().flat_map(|l| (0..rounds.len()).filter_map(|i| score(i, l.1))).fold(1.0, f32::max) * 1.1 };
    ui.add_space(6.0);
    ui.horizontal(|ui| {
        ui.label(theme::small(if share { "Levels finished, after each round of practice" } else { "Score, after each round of practice" }));
        theme::help_tip(ui, "Dots mark rounds where a stronger player took over. Lines wobble slightly because every round uses fresh tries.");
    });
    let (all, hover) = ui.allocate_exact_size(vec2(ui.available_width(), 144.0), Sense::hover());
    let bg = ui.painter_at(all);
    bg.rect_filled(all, 10.0, theme::BG);
    bg.rect_stroke(all, 10.0, Stroke::new(1.0, theme::LINE), egui::StrokeKind::Inside);
    let plot = egui::Rect::from_min_max(all.min + vec2(48.0, 14.0), all.max - vec2(104.0, 14.0));
    let (p, small) = (ui.painter_at(all), FontId::proportional(11.5));
    let at = |i: usize, v: f32| pos2(plot.left() + plot.width() * i as f32 / (rounds.len() - 1) as f32, plot.bottom() - plot.height() * (v / top).clamp(0.0, 1.0));
    for part in [0.0, 0.5, 1.0] {
        let y = plot.bottom() - plot.height() * part;
        p.hline(plot.x_range(), y, Stroke::new(1.0, theme::LINE));
        p.text(pos2(plot.left() - 8.0, y), Align2::RIGHT_CENTER, text(top * part), small.clone(), theme::MUTED);
    }
    let mut ends: Vec<f32> = Vec::new();
    for (idx_line, (name, step, color)) in lines.iter().enumerate() {
        let points: Vec<_> = (0..rounds.len()).filter_map(|i| Some((i, at(i, score(i, *step)?)))).collect();
        if idx_line == 0 && points.len() >= 2 {
            let mut area = egui::Mesh::default();
            let fill = color.gamma_multiply(0.16);
            for (k, &(_, pt)) in points.iter().enumerate() {
                area.colored_vertex(pt, fill);
                area.colored_vertex(pos2(pt.x, plot.bottom()), Color32::TRANSPARENT);
                if k + 1 < points.len() {
                    let b = (k * 2) as u32;
                    area.add_triangle(b, b + 2, b + 1);
                    area.add_triangle(b + 2, b + 3, b + 1);
                }
            }
            p.add(egui::Shape::mesh(area));
        }
        p.line(points.iter().map(|x| x.1).collect(), Stroke::new(2.2, *color));
        for (_, spot) in points.iter().filter(|(i, _)| rounds[*i].won) {
            p.circle(*spot, 4.5, *color, Stroke::new(2.0, theme::BG));
        }
        if let Some((_, spot)) = points.last() {
            let mut y = spot.y;
            if let Some(other) = ends.first().filter(|o| (y - **o).abs() < 15.0) {
                y = if y >= *other { other + 15.0 } else { other - 15.0 };
            }
            ends.push(y);
            p.text(pos2(plot.right() + 10.0, y), Align2::LEFT_CENTER, *name, small.clone(), *color);
        }
    }
    if let Some(mouse) = hover.hover_pos().filter(|m| plot.expand(12.0).contains(*m)) {
        let i = (((mouse.x - plot.left()) / plot.width()).clamp(0.0, 1.0) * (rounds.len() - 1) as f32).round() as usize;
        p.vline(at(i, 0.0).x, plot.y_range(), Stroke::new(1.0, theme::MUTED));
        hover.on_hover_ui_at_pointer(|ui| {
            ui.label(theme::bold(format!("Round {}", i + 1)));
            for (name, step, _) in &lines {
                if let Some(v) = score(i, *step) {
                    ui.label(format!("{name}: {}", text(v)));
                }
            }
            ui.label(theme::small(if rounds[i].won { "A better player took over." } else { "The old player stayed." }));
        });
    }
}

pub(super) fn doing(lane: &Lane) -> String {
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64());
    match lane.until {
        Some(end) if end > now => format!("{}, {} min left", lane.doing, ((end - now) / 60.0).ceil()),
        _ => lane.doing.clone(),
    }
}

fn hours(minutes: f32) -> String {
    if minutes < 90.0 { format!("{minutes:.0} minutes") } else { format!("{:.1} hours", minutes / 60.0) }
}

fn times(n: u32) -> String {
    match n {
        0 => "0 times so far".into(),
        1 => "once".into(),
        n => format!("{n} times"),
    }
}
