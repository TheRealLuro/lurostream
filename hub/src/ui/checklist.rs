//! The Checklist screen: what to do next, and how much of everything there is.
use super::{HubApp, Tab, theme};
use crate::checklist::{Action, Facts, Need, Section, Step, Task, amount, next_step, sections, share};
use crate::model::GroupKind;
use egui::{Align, Color32, Layout, RichText, ScrollArea, Sense, Stroke, Ui, vec2};
use std::collections::HashMap;

/// Height of one task.
const ROW: f32 = 30.0;
const PAGE: f32 = 1060.0;

#[derive(Default)]
pub struct ChecklistState {
    /// Sections the owner opened or closed. The rest follow the next step.
    open: HashMap<&'static str, bool>,
}

impl HubApp {
    pub(super) fn checklist_tab(&mut self, ui: &mut Ui) {
        self.dropped_files(ui, false);
        let facts = Facts { obs_microphone: self.has_cable(), height: !self.settings.height.trim().is_empty() };
        let list = sections(&self.lib, facts);
        let step = next_step(&self.lib, &list);
        let mut act = Action::None;
        egui::CentralPanel::default().frame(egui::Frame::new().fill(theme::BG).inner_margin(20)).show(ui, |ui| {
            ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
                theme::page(ui, PAGE, |ui| {
                    let overall = overall_share(&list);
                    self.next_card(ui, step.as_ref(), overall, &mut act);
                    ui.add_space(8.0);
                    for section in &list {
                        self.section_card(ui, section, step.as_ref().is_some_and(|s| s.section == section.title), &mut act);
                    }
                    ui.add_space(10.0);
                    overview_charts(ui, &list, overall);
                });
            });
        });
        self.group_editor(ui);
        self.perform(act);
    }

    fn next_card(&mut self, ui: &mut Ui, step: Option<&Step>, overall: f32, act: &mut Action) {
        theme::card(ui).stroke(Stroke::new(1.5, theme::ACCENT)).inner_margin(18).show(ui, |ui| {
            ui.set_width(ui.available_width());
            let Some(s) = step else {
                ui.horizontal(|ui| {
                    theme::mini_ring(ui, 64.0, 1.0, "100%", theme::ACCENT);
                    ui.add_space(10.0);
                    ui.label(theme::bold("Everything is collected").size(20.0));
                });
                return;
            };
            ui.allocate_ui_with_layout(vec2(ui.available_width(), 96.0), Layout::right_to_left(Align::Center), |ui| {
                let word = match s.action {
                    Action::Record if self.session.is_some() => "Go back",
                    Action::Record => "Record",
                    Action::WriteOut => "Write out",
                    Action::Listen => "Listen",
                    _ => "",
                };
                if s.action == Action::WriteOut && self.transcriber.is_some() {
                    ui.spinner();
                } else if !word.is_empty() && ui.add(theme::primary(word).min_size(vec2(120.0, 40.0))).clicked() {
                    *act = s.action.clone();
                }
                ui.add_space(12.0);
                ui.with_layout(Layout::left_to_right(Align::Center), |ui| {
                    theme::mini_ring(ui, 72.0, overall, &format!("{:.0}%", overall * 100.0), theme::ACCENT);
                    ui.add_space(10.0);
                    ui.with_layout(Layout::top_down(Align::Min), |ui| {
                        ui.label(theme::small("Next"));
                        ui.label(theme::bold(&s.title).size(20.0));
                        let about = match &self.transcriber {
                            Some(t) if s.action == Action::WriteOut && !t.ready => "Getting ready. The first time downloads what it needs.",
                            _ => s.about,
                        };
                        ui.add(egui::Label::new(theme::muted(about)).wrap());
                        ui.add_space(4.0);
                        ui.horizontal(|ui| {
                            if let Some(share) = share(&s.need) {
                                theme::progress(ui, share, 240.0);
                            }
                            ui.label(amount(&s.need));
                        });
                    });
                });
            });
        });
    }

    fn section_card(&mut self, ui: &mut Ui, s: &Section, is_next: bool, act: &mut Action) {
        let open = *self.checklist.open.get(s.title).unwrap_or(&is_next);
        theme::card(ui).inner_margin(egui::Margin::symmetric(18, 10)).show(ui, |ui| {
            ui.set_width(ui.available_width());
            let head = ui.allocate_ui_with_layout(vec2(ui.available_width(), ROW), Layout::right_to_left(Align::Center), |ui| {
                let quiet = |text: RichText| egui::Label::new(text).selectable(false);
                slot(ui, 18.0, Align::Max, |ui| drop(ui.add(quiet(theme::muted(if open { "▾" } else { "▸" })))));
                slot(ui, 270.0, Align::Max, |ui| {
                    let color = if s.done() { theme::ACCENT } else { theme::TEXT };
                    ui.add(quiet(RichText::new(amount(&s.total)).color(color)));
                });
                slot(ui, 160.0, Align::Min, |ui| theme::progress(ui, share(&s.total).unwrap_or(0.0), 160.0));
                ui.with_layout(Layout::left_to_right(Align::Center), |ui| {
                    tick(ui, s.done());
                    ui.add(quiet(theme::bold(s.title).size(16.0)));
                });
            });
            let click = head.response.interact(Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand);
            let verb = if open { "Hide" } else { "Show" };
            click.widget_info(|| egui::WidgetInfo::labeled(egui::Role::Button, true, format!("{verb} {}", s.title)));
            if click.clicked() {
                self.checklist.open.insert(s.title, !open);
            }
            if !open {
                return;
            }
            if !s.about.is_empty() {
                ui.add(egui::Label::new(theme::muted(s.about)).wrap());
            }
            ui.add_space(4.0);
            ui.spacing_mut().item_spacing.y = 4.0;
            let buttons = s.tasks.iter().any(|t| t.action != Action::None);
            for task in &s.tasks {
                self.task_row(ui, task, buttons, act);
            }
        });
    }

    fn task_row(&mut self, ui: &mut Ui, t: &Task, buttons: bool, act: &mut Action) {
        ui.allocate_ui_with_layout(vec2(ui.available_width(), ROW), Layout::right_to_left(Align::Center), |ui| {
            if buttons {
                slot(ui, 100.0, Align::Max, |ui| self.task_button(ui, t, act));
            }
            slot(ui, 172.0, Align::Max, |ui| {
                let color = if t.done() { theme::ACCENT } else { theme::TEXT };
                ui.label(RichText::new(amount(&t.needs)).color(color));
            });
            slot(ui, 80.0, Align::Min, |ui| {
                if let Some(share) = share(&t.needs) {
                    theme::progress(ui, share, 80.0);
                }
            });
            ui.with_layout(Layout::left_to_right(Align::Center), |ui| {
                tick(ui, t.done());
                slot(ui, 160.0, Align::Min, |ui| {
                    let name = theme::title_case(&t.name);
                    match &t.group {
                        Some(id) => {
                            let link = ui.add(egui::Label::new(name).truncate().selectable(false).sense(Sense::click()));
                            if link.on_hover_cursor(egui::CursorIcon::PointingHand).on_hover_text("See what you have").clicked() {
                                self.open_group(id);
                                self.tab = Tab::Data;
                            }
                        }
                        None => drop(ui.add(egui::Label::new(name).truncate())),
                    }
                });
                let how = if t.optional { format!("Optional. {}", t.how) } else { t.how.clone() };
                ui.add(egui::Label::new(theme::small(how)).wrap());
            });
        });
    }

    fn task_button(&mut self, ui: &mut Ui, t: &Task, act: &mut Action) {
        let (word, about) = match &t.action {
            Action::AddFiles(_) => ("Add files", t.name.clone()),
            Action::NewOutfit => ("New outfit", String::new()),
            Action::MessageTypes => ("See types", String::new()),
            Action::ObsMicrophone if !t.done() => ("Show me", String::new()),
            Action::Listen if !t.done() => ("Listen", String::new()),
            Action::WriteOut if self.transcriber.is_some() => {
                ui.spinner();
                return;
            }
            Action::WriteOut if !t.done() => ("Write out", String::new()),
            Action::Height => {
                let edit = ui.add(egui::TextEdit::singleline(&mut self.settings.height).desired_width(92.0).hint_text("5'10\" or cm"));
                edit.widget_info(|| egui::WidgetInfo::labeled(egui::Role::TextInput, true, "Your height"));
                if edit.lost_focus() {
                    self.save_settings();
                }
                return;
            }
            _ => return,
        };
        let button = ui.button(word);
        if !about.is_empty() {
            button.widget_info(|| egui::WidgetInfo::labeled(egui::Role::Button, true, format!("{word} to {about}")));
        }
        if button.clicked() {
            *act = t.action.clone();
        }
    }

    fn perform(&mut self, act: Action) {
        match act {
            Action::Record => self.tab = Tab::Collect,
            Action::AddFiles(group) => self.pick_files(&group),
            Action::NewOutfit => self.new_group(GroupKind::Outfit),
            Action::WriteOut => self.start_transcripts(),
            Action::Listen => {
                self.show_sound_warnings();
                self.tab = Tab::Data;
            }
            Action::MessageTypes => {
                self.show_kind(GroupKind::Reaction);
                self.tab = Tab::Data;
            }
            Action::ObsMicrophone => self.tab = Tab::Live,
            Action::Height | Action::None => {}
        }
    }
}

/// One figure with its target.
pub(super) fn total(ui: &mut Ui, name: &str, need: &Need, width: f32) {
    theme::card(ui).inner_margin(egui::Margin::symmetric(14, 9)).show(ui, |ui| {
        ui.vertical(|ui| {
            ui.set_width(width - 28.0);
            ui.label(theme::small(name));
            let figures = match need {
                Need::Count { have, want, .. } => format!("{have} / {want}"),
                other => other.text(),
            };
            let color = if need.met() { theme::ACCENT } else { theme::TEXT };
            ui.label(theme::bold(figures).size(18.0).color(color));
            theme::progress(ui, need.share().unwrap_or(0.0), width - 28.0);
        });
    });
}

/// A fixed column, so rows line up.
fn slot(ui: &mut Ui, width: f32, align: Align, add: impl FnOnce(&mut Ui)) {
    let layout = if align == Align::Max { Layout::right_to_left(Align::Center) } else { Layout::left_to_right(Align::Center) };
    ui.allocate_ui_with_layout(vec2(width, ROW), layout, |ui| {
        ui.set_width(width);
        add(ui);
    });
}

fn tick(ui: &mut Ui, done: bool) {
    let (rect, response) = ui.allocate_exact_size(vec2(18.0, 18.0), Sense::hover());
    response.on_hover_text(if done { "Done" } else { "Not done yet" });
    let (p, c) = (ui.painter(), rect.center());
    if done {
        p.circle_filled(c, 8.0, theme::ACCENT);
        let stroke = Stroke::new(2.0, Color32::from_rgb(10, 32, 28));
        p.line_segment([c + vec2(-3.6, 0.2), c + vec2(-1.0, 2.9)], stroke);
        p.line_segment([c + vec2(-1.0, 2.9), c + vec2(3.8, -2.7)], stroke);
    } else {
        p.circle_stroke(c, 7.5, Stroke::new(1.5, theme::MUTED));
    }
}

fn overall_share(list: &[Section]) -> f32 {
    if list.is_empty() {
        return 0.0;
    }
    let sum: f32 = list.iter().map(|s| share(&s.total).unwrap_or_else(|| if s.done() { 1.0 } else { 0.0 })).sum();
    (sum / list.len() as f32).clamp(0.0, 1.0)
}

fn overview_charts(ui: &mut Ui, list: &[Section], overall: f32) {
    if list.is_empty() {
        return;
    }
    theme::card(ui).show(ui, |ui| {
        ui.set_width(ui.available_width());
        ui.horizontal(|ui| {
            ui.label(theme::bold("Collection Analytics & Progress Graph").size(16.0));
            theme::help_tip(ui, "Visual breakdown of completed vs remaining targets across each checklist section.");
        });
        ui.add_space(6.0);
        let slices: Vec<_> = list
            .iter()
            .enumerate()
            .map(|(i, s)| {
                let sh = share(&s.total).unwrap_or_else(|| if s.done() { 1.0 } else { 0.0 }).clamp(0.0, 1.0);
                theme::ChartSlice {
                    label: s.title.to_owned(),
                    value: sh.max(0.02),
                    color: theme::CHART_PALETTE[i % theme::CHART_PALETTE.len()],
                    detail: format!("{:.0}% · {}", sh * 100.0, amount(&s.total)),
                }
            })
            .collect();
        let bars: Vec<_> = list
            .iter()
            .enumerate()
            .map(|(i, s)| {
                let sh = share(&s.total).unwrap_or_else(|| if s.done() { 1.0 } else { 0.0 }).clamp(0.0, 1.0);
                let short = match s.title {
                    "Voice and personality" => "Voice",
                    "What you answer" => "Answers",
                    "Picking comments" => "Picker",
                    "Before you start" => "Setup",
                    other => other,
                };
                theme::BarEntry {
                    label: short.into(),
                    share: sh,
                    value_label: format!("{:.0}% ({})", sh * 100.0, amount(&s.total)),
                    color: if s.done() { theme::ACCENT } else { theme::CHART_PALETTE[i % theme::CHART_PALETTE.len()] },
                    tooltip: s.about.into(),
                }
            })
            .collect();
        ui.columns(2, |cols| {
            theme::subtle_card(&cols[0]).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.label(theme::bold("Overall Mix"));
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    theme::sector_chart(ui, 126.0, 0.58, &format!("{:.0}%", overall * 100.0), "COMPLETE", &slices);
                    ui.add_space(8.0);
                    theme::chart_legend(ui, &slices);
                });
            });
            theme::subtle_card(&cols[1]).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.label(theme::bold("Section Goals"));
                ui.add_space(4.0);
                theme::vertical_bar_chart(ui, 126.0, &bars);
            });
        });
    });
}
