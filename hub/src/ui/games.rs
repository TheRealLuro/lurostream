//! The Games screen: training that goes on until it is turned off, how far each player has come, and watching them play.
use super::{HubApp, theme};
use crate::games::{self, GAMES, Lane, Training, Watching};
use egui::{RichText, ScrollArea, Ui, vec2};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const CROWDS: [(&str, &str); 5] = [("none", "No events"), ("normal", "Normal chat"), ("busy", "Busy chat"), ("storm", "Nonstop trolls"), ("10", "10 events at once")];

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
}

impl HubApp {
    pub(super) fn games_tab(&mut self, ui: &mut Ui) {
        if self.games.read.is_none_or(|t| t.elapsed() > Duration::from_secs(1)) {
            self.games.now = Training::read(self.lib.dir());
            self.games.running = self.games.now.is_running();
            self.games.read = Some(Instant::now());
        }
        ui.ctx().request_repaint_after(Duration::from_secs(1));
        egui::CentralPanel::default().frame(egui::Frame::new().fill(theme::BG).inner_margin(16)).show(ui, |ui| {
            ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
                theme::page(ui, 860.0, |ui| {
                    self.training_switch(ui);
                    ui.add_space(14.0);
                    for (id, name) in GAMES {
                        self.player_card(ui, id, name);
                        ui.add_space(10.0);
                    }
                });
            });
        });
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
            ui.label("Watch with");
            egui::ComboBox::from_id_salt("watch-crowd").selected_text(CROWDS[self.games.crowd].1).show_ui(ui, |ui| {
                for (i, (_, name)) in CROWDS.iter().enumerate() {
                    ui.selectable_value(&mut self.games.crowd, i, *name);
                }
            });
            if self.games.watching.is_some() && ui.button("Close the game").clicked() {
                self.games.watching = None;
            }
        });
    }

    fn player_card(&mut self, ui: &mut Ui, id: &str, name: &str) {
        let lane = self.games.now.games.get(id).cloned().unwrap_or_default();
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
            ui.label(theme::small(format!("{} games at once. Practised for {}. A better player took over {}.", lane.sessions, hours(lane.minutes), times(lane.better))));
            if !lane.problem.is_empty() {
                ui.add(egui::Label::new(RichText::new(format!("The last round failed and will be tried again. {}", lane.problem)).color(theme::WARN)).wrap());
            }
        });
        if watch {
            self.games.watching = None; // both would use the same address
            let opened = Watching::start(id, CROWDS[self.games.crowd].0);
            self.games.watching = self.check(opened);
        }
    }
}

/// One box for each step from rare events to ten at once, filled up to where it practises.
fn steps(ui: &mut Ui, lane: &Lane, all: u32) {
    ui.horizontal(|ui| {
        ui.label(theme::small("Rare events"));
        ui.spacing_mut().item_spacing.x = 4.0;
        for step in 1..=all {
            let (rect, hover) = ui.allocate_exact_size(vec2(34.0, 12.0), egui::Sense::hover());
            let fill = if step < lane.step { theme::ACCENT.gamma_multiply(0.45) } else if step == lane.step { theme::ACCENT } else { theme::LINE };
            ui.painter().rect_filled(rect, 3.0, fill);
            if let Some(kept) = lane.kept.get(&step.to_string()) {
                hover.on_hover_text(format!("Step {step}: plays {:.0}% as well as with no events", kept * 100.0));
            }
        }
        ui.label(theme::small("10 at once"));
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
        out.push(format!("Since the first day: {normal} in a normal chat, {storm} with 10 events at once."));
    }
    if let (Some(normal), Some(worst)) = (lane.streak.get("normal"), lane.streak.get("worst")) {
        out.push(format!("Longest streak without a crash: {} levels in a normal chat, {} with 10 events at once.", normal.best_streak, worst.best_streak));
    }
    out
}

fn doing(lane: &Lane) -> String {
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
