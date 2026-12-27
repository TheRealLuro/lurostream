//! The Checklist screen: what to collect, how much is there, and what to do next.
use super::{HubApp, Tab, theme};
use crate::checklist::{Action, Facts, Need, Section, Task, next, sections, totals};
use crate::model::GroupKind;
use egui::{Align, Color32, Layout, RichText, ScrollArea, Sense, Stroke, Ui, vec2};
use std::collections::HashMap;

/// Height of one task.
const ROW: f32 = 30.0;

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
        let now = next(&list);
        let mut act = Action::None;
        egui::CentralPanel::default().frame(egui::Frame::new().fill(theme::BG).inner_margin(20)).show(ui, |ui| {
            ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
                // Long rows are hard to follow, so the page stops growing on wide windows.
                let width = (ui.available_width() - 12.0).min(1200.0);
                ui.set_max_width(width);
                ui.horizontal(|ui| {
                    for (name, need) in totals(&self.lib) {
                        total(ui, name, &need, (width - 3.0 * 8.0) / 4.0);
                    }
                });
                ui.add_space(4.0);
                next_card(ui, now.map(|i| &list[i]), &mut act);
                ui.add_space(4.0);
                for (i, section) in list.iter().enumerate() {
                    self.section_card(ui, section, now == Some(i), &mut act);
                }
            });
        });
        self.group_editor(ui);
        self.perform(act);
    }

    fn section_card(&mut self, ui: &mut Ui, s: &Section, is_next: bool, act: &mut Action) {
        let open = *self.checklist.open.get(s.title).unwrap_or(&is_next);
        theme::card(ui).inner_margin(egui::Margin::symmetric(14, 10)).show(ui, |ui| {
            ui.set_width(ui.available_width());
            let (done, all) = s.progress();
            let head = ui.horizontal(|ui| {
                tick(ui, s.done());
                ui.add(egui::Label::new(theme::bold(s.title).size(15.5)).selectable(false));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.add(egui::Label::new(theme::muted(if open { "▾" } else { "▸" })).selectable(false));
                    ui.add(egui::Label::new(theme::small(format!("{done} of {all} done"))).selectable(false));
                });
            });
            let click = head.response.interact(Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand);
            let verb = if open { "Hide" } else { "Show" };
            click.widget_info(|| egui::WidgetInfo::labeled(egui::Role::Button, true, format!("{verb} {}", s.title)));
            if click.clicked() {
                self.checklist.open.insert(s.title, !open);
            }
            if open {
                // The card at the top already says this about the next step.
                if !is_next {
                    ui.add(egui::Label::new(theme::muted(s.about)).wrap());
                }
                let buttons = s.tasks.iter().any(|t| t.action != Action::None);
                ui.spacing_mut().item_spacing.y = 3.0;
                for task in &s.tasks {
                    ui.separator();
                    self.task_row(ui, task, buttons, act);
                }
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
                ui.label(RichText::new(t.amount()).color(color));
            });
            slot(ui, 100.0, Align::Min, |ui| {
                if let Some(share) = t.share() {
                    theme::progress(ui, share, 100.0);
                }
            });
            ui.with_layout(Layout::left_to_right(Align::Center), |ui| {
                tick(ui, t.done());
                slot(ui, 186.0, Align::Min, |ui| {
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
            Action::ObsMicrophone => self.tab = Tab::Live,
            Action::Height | Action::None => {}
        }
    }
}

fn next_card(ui: &mut Ui, section: Option<&Section>, act: &mut Action) {
    theme::card(ui).stroke(Stroke::new(1.5, theme::ACCENT)).show(ui, |ui| {
        ui.set_width(ui.available_width());
        let Some(s) = section else {
            ui.label(theme::bold("Everything is collected").size(19.0));
            return;
        };
        ui.horizontal(|ui| {
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if s.start == Action::Record && ui.add(theme::primary("Record").min_size(vec2(110.0, 38.0))).clicked() {
                    *act = Action::Record;
                }
                ui.with_layout(Layout::left_to_right(Align::Center), |ui| {
                    ui.vertical(|ui| {
                        ui.label(theme::small("Next"));
                        ui.label(theme::bold(s.title).size(19.0));
                        ui.add(egui::Label::new(theme::muted(s.about)).wrap());
                    });
                });
            });
        });
    });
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
