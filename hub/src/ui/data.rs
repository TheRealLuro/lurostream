//! The Data screen: every group, what is in it, and what is still missing.
use super::{HubApp, theme};
use crate::library::{Counts, ImportReport};
use crate::model::*;
use crate::thumbs::Thumb;
use egui::{Align, Color32, Layout, RichText, ScrollArea, Sense, Ui, vec2};
use std::collections::{HashSet, VecDeque};
use std::path::PathBuf;

#[derive(Clone, Debug, Default, PartialEq)]
pub enum View {
    #[default]
    Overview,
    Group(String),
    Ungrouped,
}

#[derive(Default)]
pub struct DataState {
    pub view: View,
    item: Option<String>,
    show_rejected: bool,
    /// Sections of the group list that are closed.
    folded: HashSet<GroupKind>,
    /// The clip whose text is being edited, and the text so far.
    text: (String, String),
    editor: Option<Editor>,
    import: Option<Import>,
}

struct Editor {
    group: Group,
    is_new: bool,
}

struct Import {
    waiting: VecDeque<PathBuf>,
    total: usize,
    group: String,
    report: ImportReport,
}

impl HubApp {
    pub fn open_group(&mut self, id: &str) {
        self.data.view = View::Group(id.to_owned());
        self.data.item = None;
    }

    pub fn open_item(&mut self, id: &str) {
        self.data.item = Some(id.to_owned());
    }

    pub(super) fn data_tab(&mut self, ui: &mut Ui) {
        self.dropped_files(ui);
        let frame = |fill| egui::Frame::new().fill(fill).inner_margin(16);
        egui::Panel::left("data-groups").exact_size(290.0).resizable(false).frame(frame(theme::PANEL))
            .show(ui, |ui| self.group_list(ui));
        if self.data.item.as_ref().is_some_and(|id| self.lib.item(id).is_some()) {
            egui::Panel::right("data-item").exact_size(330.0).resizable(false).frame(frame(theme::PANEL))
                .show(ui, |ui| ScrollArea::vertical().show(ui, |ui| self.item_details(ui)));
        }
        egui::CentralPanel::default().frame(frame(theme::BG)).show(ui, |ui| match self.data.view.clone() {
            View::Overview => self.overview(ui),
            View::Group(id) => match self.lib.group(&id).cloned() {
                Some(g) => self.group_view(ui, &g),
                None => self.data.view = View::Overview,
            },
            View::Ungrouped => {
                ui.heading("Not in a group");
                ui.label(theme::muted("Open an item and tick a group for it."));
                let items: Vec<Item> = self.lib.ungrouped().into_iter().cloned().collect();
                self.item_sections(ui, &items);
            }
        });
        self.group_editor(ui);
    }

    // ---- left: groups ----

    fn group_list(&mut self, ui: &mut Ui) {
        ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
            if ui.selectable_label(self.data.view == View::Overview, "Overview").clicked() {
                self.data.view = View::Overview;
                self.data.item = None;
            }
            let loose = self.lib.ungrouped().len();
            if loose > 0
                && ui.selectable_label(self.data.view == View::Ungrouped, format!("Not in a group ({loose})")).clicked()
            {
                self.data.view = View::Ungrouped;
            }
            for kind in GroupKind::ALL {
                ui.add_space(10.0);
                let folded = self.data.folded.contains(&kind);
                ui.horizontal(|ui| {
                    let mark = if folded { "▸" } else { "▾" };
                    let title = ui.add(egui::Button::new(theme::bold(format!("{mark} {}", kind.title()))).frame(false));
                    if title.on_hover_text(if folded { "Show" } else { "Hide" }).clicked() && !self.data.folded.remove(&kind) {
                        self.data.folded.insert(kind);
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui.small_button("Add").on_hover_text(format!("New {}", kind.singular())).clicked() {
                            self.data.editor = Some(Editor { group: Group::new(kind, "", kind.default_targets()), is_new: true });
                        }
                    });
                });
                if folded {
                    continue;
                }
                let groups: Vec<Group> = self.lib.groups().iter().filter(|g| g.kind == kind).cloned().collect();
                if groups.is_empty() {
                    ui.label(theme::small(format!("No {} yet", kind.title().to_lowercase())));
                }
                for g in groups {
                    self.group_row(ui, &g);
                }
            }
        });
    }

    fn group_row(&mut self, ui: &mut Ui, g: &Group) {
        let selected = self.data.view == View::Group(g.id.clone());
        let counts = self.lib.counts(&g.id);
        let fill = if selected { theme::CARD } else { Color32::TRANSPARENT };
        let row = egui::Frame::new().fill(fill).corner_radius(8).inner_margin(egui::Margin::symmetric(8, 4)).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.spacing_mut().item_spacing.y = 1.0;
            ui.spacing_mut().interact_size.y = 18.0;
            ui.horizontal(|ui| {
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.add(egui::Label::new(theme::small(summary(&counts, &g.targets))).selectable(false));
                    ui.with_layout(Layout::left_to_right(Align::Center), |ui| {
                        ui.add(egui::Label::new(group_name(g)).truncate().selectable(false));
                    });
                });
            });
            if let Some(p) = self.lib.progress(&g.id) {
                theme::progress(ui, p, ui.available_width());
            }
        });
        let click = row.response.interact(Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand);
        click.widget_info(|| egui::WidgetInfo::selected(egui::Role::Button, true, selected, format!("Open {}", group_name(g))));
        if click.clicked() {
            self.open_group(&g.id);
        }
    }

    // ---- middle ----

    fn overview(&mut self, ui: &mut Ui) {
        ui.horizontal(|ui| {
            ui.heading("Overview");
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                let todo = self.lines_without_text().len();
                match &self.transcriber {
                    Some(t) if !t.ready => {
                        ui.label(theme::small("Getting ready. The first time downloads what it needs."));
                        ui.spinner();
                    }
                    Some(t) => {
                        ui.label(theme::small(format!("Writing out line {} of {}", (t.done + 1).min(t.total), t.total)));
                        ui.spinner();
                    }
                    None if todo > 0 => {
                        let label = format!("Write out {todo} {}", if todo == 1 { "line" } else { "lines" });
                        if ui.button(label).on_hover_text("Turns your spoken lines into text on this PC.").clicked() {
                            self.start_transcripts();
                        }
                    }
                    None => {}
                }
            });
        });
        ui.label(theme::muted("What you have, against what each group needs."));
        ui.add_space(6.0);
        let mut open = None;
        ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
            egui::Grid::new("overview").num_columns(6).spacing(vec2(26.0, 9.0)).min_col_width(70.0).show(ui, |ui| {
                for kind in GroupKind::ALL {
                    let groups: Vec<&Group> = self.lib.groups().iter().filter(|g| g.kind == kind).collect();
                    ui.label(theme::bold(kind.title()).size(15.5));
                    for h in ["Lines", "Minutes", "Photos", "Videos", "Progress"] {
                        ui.label(theme::small(if groups.is_empty() { "" } else { h }));
                    }
                    ui.end_row();
                    if groups.is_empty() {
                        ui.label(theme::small("None yet. Use Add on the left."));
                        ui.end_row();
                    }
                    for g in groups {
                        let c = self.lib.counts(&g.id);
                        let t = g.targets;
                        if ui.add(egui::Button::new(group_name(g)).frame(false)).on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {
                            open = Some(g.id.clone());
                        }
                        amount(ui, c.lines as f32, t.lines as f32, 0);
                        amount(ui, c.seconds / 60.0, t.minutes, 1);
                        amount(ui, c.photos as f32, t.photos as f32, 0);
                        amount(ui, c.videos as f32, t.videos as f32, 0);
                        match self.lib.progress(&g.id) {
                            Some(p) => {
                                ui.horizontal(|ui| {
                                    theme::progress(ui, p, 90.0);
                                    ui.label(theme::small(format!("{:.0}%", (p * 100.0).floor())));
                                });
                            }
                            None => drop(ui.label("")),
                        }
                        ui.end_row();
                    }
                    ui.label("");
                    ui.end_row();
                }
            });
        });
        if let Some(id) = open {
            self.open_group(&id);
        }
    }

    fn group_view(&mut self, ui: &mut Ui, g: &Group) {
        let counts = self.lib.counts(&g.id);
        ui.horizontal(|ui| {
            ui.heading(group_name(g));
            ui.label(theme::small(g.kind.title()));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ui.add(theme::primary("Add files")).clicked() {
                    let picked = rfd::FileDialog::new()
                        .set_title(format!("Add to {}", group_name(g)))
                        .add_filter("Photos, videos and WAV", &[
                            "jpg", "jpeg", "png", "webp", "heic", "heif", "mp4", "mov", "mkv", "webm", "avi", "m4v", "wav",
                        ])
                        .pick_files();
                    self.start_import(picked.unwrap_or_default(), &g.id);
                }
                if ui.button("Edit").clicked() {
                    self.data.editor = Some(Editor { group: g.clone(), is_new: false });
                }
                if counts.rejected > 0 {
                    ui.checkbox(&mut self.data.show_rejected, format!("Show rejected ({})", counts.rejected));
                }
            });
        });
        if !g.notes.is_empty() {
            ui.add(egui::Label::new(theme::muted(&g.notes)).wrap());
        }
        ui.add_space(4.0);
        ui.horizontal(|ui| {
            tile(ui, "Lines", counts.lines as f32, g.targets.lines as f32, 0);
            tile(ui, "Minutes", counts.seconds / 60.0, g.targets.minutes, 1);
            tile(ui, "Photos", counts.photos as f32, g.targets.photos as f32, 0);
            tile(ui, "Videos", counts.videos as f32, g.targets.videos as f32, 0);
        });
        ui.add_space(4.0);
        let show_rejected = self.data.show_rejected;
        let items: Vec<Item> = self.lib.items_in(&g.id).into_iter()
            .filter(|i| show_rejected || i.status == Status::Kept).cloned().collect();
        if items.is_empty() {
            theme::card(ui).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.label(theme::bold("Nothing here yet"));
                let how = match g.kind {
                    GroupKind::Voice | GroupKind::Reaction => "Lines you record in Collect land here. You can also drop photos, videos or WAV files on this window.",
                    _ => "Drop photos and videos on this window, or use Add files. Your originals are copied, never moved.",
                };
                ui.add(egui::Label::new(theme::muted(how)).wrap());
            });
            return;
        }
        self.item_sections(ui, &items);
    }

    fn item_sections(&mut self, ui: &mut Ui, items: &[Item]) {
        let of = |kind| items.iter().filter(|i| i.kind == kind).collect::<Vec<_>>();
        ScrollArea::vertical().auto_shrink(false).show(ui, |ui| {
            for (title, kind) in [("Photos", MediaKind::Photo), ("Videos", MediaKind::Video)] {
                let list = of(kind);
                if !list.is_empty() {
                    ui.label(theme::bold(title));
                    ui.horizontal_wrapped(|ui| {
                        for item in list {
                            self.picture_card(ui, item);
                        }
                    });
                    ui.add_space(8.0);
                }
            }
            let lines = of(MediaKind::Line);
            if !lines.is_empty() {
                ui.label(theme::bold("Lines"));
                for item in lines {
                    self.line_row(ui, item);
                }
            }
        });
    }

    fn picture_card(&mut self, ui: &mut Ui, item: &Item) {
        let selected = self.data.item.as_deref() == Some(&item.id);
        let (rect, response) = ui.allocate_exact_size(vec2(148.0, 148.0), Sense::click());
        response.widget_info(|| egui::WidgetInfo::labeled(egui::Role::Button, true, format!("Open {}", item.original_name)));
        if !ui.is_rect_visible(rect) {
            return;
        }
        let p = ui.painter_at(rect);
        p.rect_filled(rect, 8.0, theme::CARD);
        let dim = item.status == Status::Rejected;
        let source = self.lib.path_of(item);
        match self.thumbs.get(ui.ctx(), item, source) {
            Thumb::Ready(t) => {
                let inside = rect.shrink(5.0);
                let size = t.resolution_vec2();
                let fit = size * (inside.width() / size.x).min(inside.height() / size.y);
                let tint = if dim { Color32::from_white_alpha(70) } else { Color32::WHITE };
                egui::Image::from_texture((t.id(), fit)).tint(tint).corner_radius(5).paint_at(ui, egui::Rect::from_center_size(rect.center(), fit));
            }
            Thumb::Loading => drop(p.text(rect.center(), egui::Align2::CENTER_CENTER, "Loading", egui::FontId::proportional(12.5), theme::MUTED)),
            Thumb::Failed(why) => {
                let why = why.clone();
                p.text(rect.center(), egui::Align2::CENTER_CENTER, "No preview", egui::FontId::proportional(12.5), theme::WARN);
                response.clone().on_hover_text(why);
            }
        }
        if dim {
            p.text(rect.center(), egui::Align2::CENTER_CENTER, "Rejected", egui::FontId::proportional(14.0), theme::TEXT);
        }
        if selected || response.hovered() {
            let color = if selected { theme::ACCENT } else { theme::MUTED };
            ui.painter().rect_stroke(rect, 8.0, egui::Stroke::new(2.0, color), egui::StrokeKind::Inside);
        }
        if response.on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {
            self.open_item(&item.id);
        }
    }

    fn line_row(&mut self, ui: &mut Ui, item: &Item) {
        let Some(line) = &item.line else { return };
        let selected = self.data.item.as_deref() == Some(&item.id);
        let mut play = false;
        let fill = if selected { theme::CARD } else { theme::PANEL };
        let row = egui::Frame::new().fill(fill).corner_radius(8).inner_margin(egui::Margin::symmetric(10, 6)).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                play = ui.add_sized([58.0, 28.0], egui::Button::new(if self.is_playing(&item.id) { "Stop" } else { "Play" })).clicked();
                ui.add_sized([44.0, 18.0], egui::Label::new(theme::small(format!("{:.1} s", line.seconds))).selectable(false));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if item.status == Status::Rejected {
                        ui.label(RichText::new("Rejected").size(12.5).color(theme::RED));
                    }
                    if !line.warnings.is_empty() {
                        ui.label(RichText::new("Check sound").size(12.5).color(theme::WARN)).on_hover_text(line.warnings.join("\n"));
                    }
                    if line.held_out {
                        ui.label(theme::small("For testing")).on_hover_text("Kept out of training, so the finished voice can be tested fairly.");
                    }
                    ui.with_layout(Layout::left_to_right(Align::Center), |ui| {
                        let text = if !line.text.is_empty() {
                            RichText::new(&line.text)
                        } else if !line.chat_message.is_empty() {
                            theme::muted(format!("Answer to: {}", line.chat_message))
                        } else {
                            theme::muted(&item.original_name)
                        };
                        ui.add(egui::Label::new(text).truncate().selectable(false));
                    });
                });
            });
        });
        let click = row.response.interact(Sense::click());
        click.widget_info(|| egui::WidgetInfo::labeled(egui::Role::Button, true, format!("Open line {}", item.id)));
        if play {
            self.toggle_play(&item.id);
        } else if click.clicked() {
            self.open_item(&item.id);
        }
    }

    // ---- right: one item ----

    fn item_details(&mut self, ui: &mut Ui) {
        let Some(item) = self.data.item.as_ref().and_then(|id| self.lib.item(id)).cloned() else { return };
        ui.horizontal(|ui| {
            ui.label(theme::bold(match item.kind {
                MediaKind::Line => "Line",
                MediaKind::Photo => "Photo",
                MediaKind::Video => "Video",
            }));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ui.button("Close").clicked() {
                    self.data.item = None;
                }
            });
        });
        if item.kind != MediaKind::Line {
            let source = self.lib.path_of(&item);
            if let Thumb::Ready(t) = self.thumbs.get(ui.ctx(), &item, source) {
                let size = t.resolution_vec2();
                let fit = size * (ui.available_width() / size.x).min(260.0 / size.y);
                ui.add(egui::Image::from_texture((t.id(), fit)).corner_radius(8));
            }
            ui.add(egui::Label::new(theme::small(&item.original_name)).wrap());
        }
        if let Some(line) = &item.line {
            if !line.chat_message.is_empty() {
                ui.label(theme::small("Answering"));
                ui.add(egui::Label::new(format!("{}: {}", line.chat_user, line.chat_message)).wrap());
            }
            let said = ui.label(theme::small("What you said"));
            if self.data.text.0 != item.id {
                self.data.text = (item.id.clone(), line.text.clone());
            }
            ui.add(egui::TextEdit::multiline(&mut self.data.text.1).desired_rows(3).desired_width(f32::INFINITY)
                .hint_text("Not written out yet")).labelled_by(said.id);
            let typed = self.data.text.1.trim().to_owned();
            let changed = typed != line.text;
            if ui.add_enabled(changed, egui::Button::new("Save text")).clicked() {
                let result = self.lib.set_text(&item.id, &typed, true);
                self.check(result);
            }
            for w in &line.warnings {
                ui.add(egui::Label::new(RichText::new(w).color(theme::WARN)).wrap());
            }
        }
        ui.horizontal(|ui| {
            if item.kind == MediaKind::Line {
                if ui.button(if self.is_playing(&item.id) { "Stop" } else { "Play" }).clicked() {
                    self.toggle_play(&item.id);
                }
            } else if ui.button("Open file").clicked() {
                super::open_path(&self.lib.path_of(&item));
            }
            let (word, next) = match item.status {
                Status::Kept => ("Reject", Status::Rejected),
                Status::Rejected => ("Restore", Status::Kept),
            };
            if ui.button(word).clicked() {
                let result = self.lib.set_status(&item.id, next);
                self.check(result);
            }
        });
        ui.separator();
        ui.label(theme::bold("Groups"));
        let mut groups = item.groups.clone();
        for kind in GroupKind::ALL {
            let all: Vec<Group> = self.lib.groups().iter().filter(|g| g.kind == kind).cloned().collect();
            if all.is_empty() || (kind == GroupKind::Voice && item.kind != MediaKind::Line) {
                continue;
            }
            // A spoken line has one mood and answers one kind of message.
            let only_one = item.kind == MediaKind::Line && matches!(kind, GroupKind::Voice | GroupKind::Reaction);
            let title = ui.label(theme::small(kind.title()));
            if only_one {
                let now = all.iter().find(|g| groups.contains(&g.id));
                egui::ComboBox::from_id_salt(kind.title()).width(ui.available_width() - 4.0)
                    .selected_text(now.map_or("None".into(), group_name)).show_ui(ui, |ui| {
                        for g in &all {
                            if ui.selectable_label(groups.contains(&g.id), group_name(g)).clicked() {
                                groups.retain(|id| !all.iter().any(|a| a.id == *id));
                                groups.push(g.id.clone());
                            }
                        }
                    }).response.labelled_by(title.id);
            } else {
                for g in &all {
                    let mut on = groups.contains(&g.id);
                    if ui.checkbox(&mut on, group_name(g)).changed() {
                        if on { groups.push(g.id.clone()) } else { groups.retain(|id| *id != g.id) }
                    }
                }
            }
        }
        if groups != item.groups {
            let result = self.lib.set_groups(&item.id, groups);
            self.check(result);
        }
    }

    // ---- new and edit ----

    fn group_editor(&mut self, ui: &mut Ui) {
        let Some(mut e) = self.data.editor.take() else { return };
        let (mut save, mut close, mut remove) = (false, false, false);
        let is_empty = !e.is_new && self.lib.items_in(&e.group.id).is_empty();
        let modal = egui::Modal::new(egui::Id::unique("group-editor"))
            .frame(egui::Frame::popup(ui.style()).inner_margin(20)).show(ui.ctx(), |ui| {
            ui.set_width(380.0);
            ui.heading(if e.is_new { format!("New {}", e.group.kind.singular()) } else { format!("Edit {}", group_name(&e.group)) });
            ui.add_space(6.0);
            let name_label = ui.label("Name");
            let name = ui.add(egui::TextEdit::singleline(&mut e.group.name).desired_width(f32::INFINITY)).labelled_by(name_label.id);
            if e.is_new && e.group.name.is_empty() && ui.memory(|m| m.focused().is_none()) {
                name.request_focus();
            }
            ui.add_space(4.0);
            ui.label("How many to collect");
            ui.label(theme::small("Leave at 0 for no target."));
            egui::Grid::new("targets").num_columns(4).spacing(vec2(12.0, 8.0)).show(ui, |ui| {
                let t = &mut e.group.targets;
                let l = ui.label("Lines");
                ui.add(egui::DragValue::new(&mut t.lines).range(0..=5000)).labelled_by(l.id);
                let l = ui.label("Minutes");
                ui.add(egui::DragValue::new(&mut t.minutes).range(0.0..=600.0).speed(0.1).max_decimals(1)).labelled_by(l.id);
                ui.end_row();
                let l = ui.label("Photos");
                ui.add(egui::DragValue::new(&mut t.photos).range(0..=5000)).labelled_by(l.id);
                let l = ui.label("Videos");
                ui.add(egui::DragValue::new(&mut t.videos).range(0..=500)).labelled_by(l.id);
                ui.end_row();
            });
            ui.add_space(4.0);
            let l = ui.label("Notes");
            ui.add(egui::TextEdit::multiline(&mut e.group.notes).desired_rows(2).desired_width(f32::INFINITY)).labelled_by(l.id);
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                let ready = !e.group.name.trim().is_empty();
                save = ui.add_enabled(ready, theme::primary(if e.is_new { "Create" } else { "Save" })).clicked()
                    || (ready && name.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)));
                close = ui.button("Cancel").clicked();
                if is_empty {
                    remove = ui.button("Remove group").clicked();
                }
            });
        });
        if save {
            let result = if e.is_new {
                self.lib.add_group(e.group.kind, &e.group.name, e.group.targets).and_then(|id| {
                    let notes = e.group.notes.trim().to_owned();
                    if !notes.is_empty() {
                        let mut g = self.lib.group(&id).cloned().unwrap();
                        g.notes = notes;
                        self.lib.update_group(g)?;
                    }
                    Ok(id)
                })
            } else {
                let id = e.group.id.clone();
                e.group.name = e.group.name.trim().to_owned();
                self.lib.update_group(e.group.clone()).map(|()| id)
            };
            match self.check(result) {
                Some(id) => return self.open_group(&id),
                None => return self.data.editor = Some(e),
            }
        }
        if remove {
            let result = self.lib.remove_group(&e.group.id);
            self.check(result);
            return;
        }
        if !close && !modal.should_close() {
            self.data.editor = Some(e);
        }
    }

    // ---- adding files ----

    pub fn start_import(&mut self, files: Vec<PathBuf>, group: &str) {
        if files.is_empty() {
            return;
        }
        match &mut self.data.import {
            Some(i) if i.group == group => {
                i.total += files.len();
                i.waiting.extend(files);
            }
            Some(_) => self.say("Wait for the current files to finish, then add these."),
            None => {
                self.data.import = Some(Import {
                    total: files.len(),
                    waiting: files.into(),
                    group: group.to_owned(),
                    report: ImportReport::default(),
                });
            }
        }
    }

    /// Copies one file per frame, so the window keeps responding.
    pub(super) fn run_import(&mut self, ctx: &egui::Context) {
        let Some(mut i) = self.data.import.take() else { return };
        if let Some(path) = i.waiting.pop_front() {
            let one = self.lib.import_files(&[path], std::slice::from_ref(&i.group));
            i.report.added.extend(one.added);
            i.report.duplicates += one.duplicates;
            i.report.failed.extend(one.failed);
            self.say(format!("Adding {} of {}", i.total - i.waiting.len(), i.total));
            self.data.import = Some(i);
            ctx.request_repaint();
            return;
        }
        let name = self.lib.group(&i.group).map(group_name).unwrap_or_default();
        let files = |n: usize| if n == 1 { "1 file".to_owned() } else { format!("{n} files") };
        let mut text = format!("Added {} to {name}.", files(i.report.added.len()));
        if i.report.duplicates > 0 {
            text += &format!(" {} already in the library, now in this group too.", files(i.report.duplicates));
        }
        if i.report.failed.is_empty() {
            self.say(text);
        } else {
            let failed = i.report.failed.join("\n");
            self.check::<()>(Err(anyhow::anyhow!("{text}\nCould not add:\n{failed}")));
        }
    }

    fn dropped_files(&mut self, ui: &Ui) {
        let (dropped, hovering) = ui.input(|i| {
            let files: Vec<PathBuf> = i.raw.dropped_files.iter().map(|f| f.path().to_owned()).filter(|p| !p.as_os_str().is_empty()).collect();
            (files, !i.raw.hovered_files.is_empty())
        });
        let target = match &self.data.view {
            View::Group(id) => self.lib.group(id).map(|g| (g.id.clone(), group_name(g))),
            _ => None,
        };
        if hovering {
            self.say(match &target {
                Some((_, name)) => format!("Drop to add to {name}"),
                None => "Open a group first, then drop the files".to_owned(),
            });
        }
        if !dropped.is_empty() {
            match target {
                Some((id, _)) => self.start_import(dropped, &id),
                None => self.say("Open a group first, then drop the files on it."),
            }
        }
    }
}

fn group_name(g: &Group) -> String {
    theme::title_case(&g.name)
}

/// "5/12 photos, 1/1 video". Things with neither a count nor a target are left out.
fn summary(c: &Counts, t: &Targets) -> String {
    let mut parts = Vec::new();
    let mut add = |have: u32, want: u32, one: &str, many: &str| match (have, want) {
        (0, 0) => {}
        (h, 0) => parts.push(format!("{h} {}", if h == 1 { one } else { many })),
        (h, w) => parts.push(format!("{h}/{w} {}", if w == 1 { one } else { many })),
    };
    if t.minutes > 0.0 {
        return format!("{:.1}/{:.1} min", c.seconds / 60.0, t.minutes);
    }
    add(c.lines, t.lines, "line", "lines");
    add(c.photos, t.photos, "photo", "photos");
    add(c.videos, t.videos, "video", "videos");
    if parts.is_empty() { "Empty".into() } else { parts.join(", ") }
}

fn figure(have: f32, want: f32, decimals: usize) -> String {
    if want > 0.0 { format!("{have:.decimals$} / {want:.decimals$}") } else { format!("{have:.decimals$}") }
}

fn amount(ui: &mut Ui, have: f32, want: f32, decimals: usize) {
    if have == 0.0 && want == 0.0 {
        ui.label("");
    } else {
        let color = if want > 0.0 && have >= want { theme::ACCENT } else { theme::TEXT };
        ui.label(RichText::new(figure(have, want, decimals)).color(color));
    }
}

fn tile(ui: &mut Ui, name: &str, have: f32, want: f32, decimals: usize) {
    if have == 0.0 && want == 0.0 {
        return;
    }
    theme::card(ui).inner_margin(egui::Margin::symmetric(14, 9)).show(ui, |ui| {
        ui.vertical(|ui| {
            ui.set_min_width(82.0);
            ui.label(theme::small(name));
            let color = if want > 0.0 && have >= want { theme::ACCENT } else { theme::TEXT };
            ui.label(theme::bold(figure(have, want, decimals)).size(18.0).color(color));
        });
    });
}
