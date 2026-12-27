//! Every practice game at once, seen from above, while they play.
use super::{HubApp, games::doing, theme};
use crate::games::{Batch, Feed, GAMES, Said, View};
use egui::{Align2, Color32, ColorImage, FontId, Rect, Sense, Stroke, StrokeKind, TextureHandle, TextureOptions, Ui, WidgetInfo, Role, pos2, vec2};
use std::collections::{HashMap, VecDeque};
use std::time::{Duration, Instant};

const GAP: f32 = 3.0;
const HEADER: f32 = 30.0;
const SIDE: f32 = 270.0;
/// Room for the line about a game that is between two rounds.
const REST: f32 = 50.0;
/// Practice is much faster than real time, so only as many gifts are shown as a person can read.
const READ: Duration = Duration::from_millis(600);
const LINES: usize = 40;
/// One practice game: which game it plays, its program and its place there.
type Spot = (usize, usize, usize);

#[derive(Default)]
pub struct Wall {
    feed: Option<Feed>,
    /// The pictures of each program, in one tall image, and which one it is.
    pictures: HashMap<(usize, usize), (u64, TextureHandle)>,
    /// Which game to show, or all of them.
    only: Option<usize>,
    /// The one that was clicked.
    chosen: Option<Spot>,
    /// The gifts that are shown, newest first, with where they went and that square's number.
    chat: VecDeque<(Spot, usize, Said)>,
    wrote: Option<Instant>,
    /// When something last hit each game, and whether it does harm.
    hits: HashMap<Spot, (Instant, bool)>,
}

impl HubApp {
    pub(super) fn wall(&mut self, ui: &mut Ui) {
        if self.games.wall.feed.is_none() {
            let feed = Feed::open(ui.ctx().clone());
            self.games.wall.feed = self.check(feed);
        }
        let Some(feed) = &mut self.games.wall.feed else { return };
        let batches = feed.look(self.lib.dir());
        let groups: Vec<Vec<Batch>> = GAMES.iter().map(|(id, _)| batches.iter().filter(|(g, _)| g == id).map(|(_, b)| b.clone()).collect()).collect();
        ui.horizontal(|ui| {
            ui.selectable_value(&mut self.games.wall.only, None, "All games");
            for (i, (_, name)) in GAMES.iter().enumerate() {
                ui.selectable_value(&mut self.games.wall.only, Some(i), *name);
            }
            ui.label(theme::small("Each square is one practice game from above, sped up. Click one to see it bigger."))
                .on_hover_text("The number is how many events are on. It lights up when a gift comes in: red if it does harm, green if it helps.\nA green frame is a finished level, a red one a crash.");
        });
        if !self.is_training() {
            ui.add_space(30.0);
            ui.vertical_centered(|ui| ui.label(theme::muted("Training is off. Press Start training and the games show up here.")));
            return;
        }
        let shown: Vec<usize> = (0..GAMES.len()).filter(|i| self.games.wall.only.is_none_or(|o| o == *i)).collect();
        let mut space = ui.available_rect_before_wrap();
        let chosen = self.games.wall.chosen.filter(|(g, b, v)| groups[*g].get(*b).is_some_and(|b| *v < b.views.len()));
        self.hear(&groups, chosen);
        let side = Rect::from_min_max(pos2(space.right() - SIDE, space.top()), space.max);
        space.max.x -= SIDE + 14.0;
        ui.scope_builder(egui::UiBuilder::new().max_rect(side), |ui| {
            if let Some((g, b, v)) = chosen {
                self.refresh(ui, g, b, &groups[g][b]);
                self.one(ui, (g, b, v), &groups[g][b]);
                ui.add_space(10.0);
            }
            self.chat(ui, chosen);
        });
        let counts: Vec<usize> = shown.iter().map(|g| groups[*g].iter().map(|b| b.views.len()).sum()).collect();
        let resting = counts.iter().filter(|n| **n == 0).count() as f32;
        let size = fit(space.width(), space.height() - shown.len() as f32 * HEADER - resting * REST, &counts);
        let columns = ((space.width() + GAP) / (size + GAP)).floor().max(1.0) as usize;
        let mut y = space.top();
        for (g, count) in shown.iter().zip(&counts) {
            let (id, name) = GAMES[*g];
            let line = format!("{name}   {}", if *count > 0 { format!("{count} games. {}", doing(&self.lane(id))) } else { doing(&self.lane(id)) });
            ui.put(Rect::from_min_size(pos2(space.left(), y), vec2(space.width(), HEADER - 6.0)), |ui: &mut Ui| {
                ui.with_layout(egui::Layout::left_to_right(egui::Align::Center), |ui| ui.label(theme::bold(line))).inner
            });
            y += HEADER;
            if *count == 0 {
                let why = if self.lane(id).sessions == 0 { "It has not started yet." } else { "Still going. After each round the games stop for a few minutes while the new player is tested against the best one. They come back by themselves." };
                ui.put(Rect::from_min_size(pos2(space.left(), y), vec2(space.width(), REST - 12.0)), |ui: &mut Ui| {
                    ui.with_layout(egui::Layout::left_to_right(egui::Align::Min), |ui| ui.add(egui::Label::new(theme::muted(why)).wrap())).inner
                });
                y += REST;
            }
            let mut place = 0;
            for (b, batch) in groups[*g].iter().enumerate() {
                self.refresh(ui, *g, b, batch);
                for (v, view) in batch.views.iter().enumerate() {
                    let spot = pos2(space.left() + (place % columns) as f32 * (size + GAP), y + (place / columns) as f32 * (size + GAP));
                    let rect = Rect::from_min_size(spot, vec2(size, size));
                    place += 1;
                    let tile = ui.interact(rect, ui.scope_id().with((g, b, v)), Sense::click());
                    tile.widget_info(|| WidgetInfo::labeled(Role::Button, true, format!("{name} game {place}")));
                    if !view.on.is_empty() && tile.hovered() {
                        tile.clone().on_hover_text(view.on.join(", "));
                    }
                    if tile.clicked() {
                        self.games.wall.chosen = if chosen == Some((*g, b, v)) { None } else { Some((*g, b, v)) };
                    }
                    self.draw(ui, rect, (*g, b, v), batch.views.len(), view);
                    if chosen == Some((*g, b, v)) || tile.hovered() {
                        ui.painter().rect_stroke(rect, 3.0, Stroke::new(2.0, theme::TEXT), StrokeKind::Outside);
                    }
                }
            }
            y += place.div_ceil(columns) as f32 * (size + GAP);
        }
        ui.allocate_rect(space, Sense::hover());
    }

    /// Notes every gift that came in, and picks one now and then for the chat. With a game chosen, only its own.
    fn hear(&mut self, groups: &[Vec<Batch>], chosen: Option<Spot>) {
        let wall = &mut self.games.wall;
        let mut fresh = Vec::new();
        for (g, batches) in groups.iter().enumerate() {
            let mut place = 0;
            for (b, batch) in batches.iter().enumerate() {
                for (v, view) in batch.views.iter().enumerate() {
                    place += 1;
                    for said in &view.said {
                        wall.hits.insert((g, b, v), (Instant::now(), said.5 == 1));
                        if chosen.map_or(wall.only.is_none_or(|o| o == g), |c| c == (g, b, v)) {
                            fresh.push(((g, b, v), place, said.clone()));
                        }
                    }
                }
            }
        }
        if fresh.is_empty() || chosen.is_none() && wall.wrote.is_some_and(|t| t.elapsed() < READ) {
            return;
        }
        // Not always the first game's gift.
        let keep = if chosen.is_some() { 0..fresh.len() } else { let i = fresh.iter().map(|f| f.2.0 as usize).sum::<usize>() % fresh.len(); i..i + 1 };
        for line in fresh.drain(keep) {
            wall.chat.push_front(line);
        }
        wall.chat.truncate(LINES);
        wall.wrote = Some(Instant::now());
    }

    /// The gifts viewers send: who, what, and which game it hit.
    fn chat(&mut self, ui: &mut Ui, chosen: Option<Spot>) {
        let wall = &self.games.wall;
        let mut go = None;
        theme::card(ui).show(ui, |ui| {
            ui.set_width(SIDE - 28.0);
            ui.label(theme::bold(if chosen.is_some() { "Gifts in this game" } else { "Chat" }).size(16.0));
            ui.label(theme::small("Made-up viewers. Practice is too fast to show every gift."));
            let shown: Vec<_> = wall.chat.iter().filter(|(spot, ..)| chosen.map_or(wall.only.is_none_or(|o| o == spot.0), |c| c == *spot)).collect();
            if shown.is_empty() {
                ui.label(theme::muted("Waiting for the first gift."));
            }
            for (spot, place, said) in shown {
                if ui.available_height() < 46.0 {
                    break;
                }
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 5.0;
                    let (dot, _) = ui.allocate_exact_size(vec2(8.0, 8.0), Sense::hover());
                    ui.painter().circle_filled(dot.center(), 4.0, if said.5 == 1 { theme::RED } else { theme::ACCENT });
                    ui.label(theme::bold(&said.4));
                    ui.label(theme::small(if said.5 == 1 { "harder" } else { "helps" }));
                });
                let line = format!("{} sent {} ({})", said.1, said.2, super::events::coins(said.3));
                ui.add(egui::Label::new(theme::small(line)).truncate());
                if chosen.is_none() && ui.link(theme::small(format!("{} game {place}", GAMES[spot.0].1))).clicked() {
                    go = Some(*spot);
                }
            }
        });
        if go.is_some() {
            self.games.wall.chosen = go;
        }
    }

    /// Puts the newest pictures of a program on the graphics card.
    fn refresh(&mut self, ui: &Ui, g: usize, b: usize, batch: &Batch) {
        let known = self.games.wall.pictures.get_mut(&(g, b));
        if known.as_ref().is_some_and(|k| k.0 == batch.number) || batch.views.is_empty() {
            return;
        }
        let side = batch.views[0].side;
        let pixels = batch.views.iter().flat_map(|v| v.cells.iter().map(|c| color(g, *c))).collect();
        let image = ColorImage::new([side, side * batch.views.len()], pixels);
        match known {
            Some(k) => {
                k.0 = batch.number;
                k.1.set(image, TextureOptions::NEAREST);
            }
            None => {
                let picture = ui.ctx().load_texture(format!("practice {g} {b}"), image, TextureOptions::NEAREST);
                self.games.wall.pictures.insert((g, b), (batch.number, picture));
            }
        }
    }

    fn draw(&self, ui: &Ui, rect: Rect, (g, b, v): (usize, usize, usize), of: usize, view: &View) {
        let p = ui.painter().with_clip_rect(rect.expand(2.0).intersect(ui.clip_rect()));
        p.rect_filled(rect, 3.0, theme::PANEL);
        if let Some((_, picture)) = self.games.wall.pictures.get(&(g, b)) {
            // A little inside its own part, so nothing of the next game shows at the edge.
            let edge = 0.02 / (of * view.side) as f32;
            let part = Rect::from_min_max(pos2(0.0, v as f32 / of as f32 + edge), pos2(1.0, (v + 1) as f32 / of as f32 - edge));
            p.image(picture.id(), rect, part, Color32::WHITE);
        }
        let at = |x: f32, z: f32| rect.min + vec2(x, z) * rect.size();
        let unit = rect.width() / 50.0;
        for d in &view.dots {
            p.rect_filled(Rect::from_center_size(at(d[0], d[1]), vec2(5.0, 5.0) * unit), 1.0, SHREDDER);
        }
        let (me, way) = (at(view.x, view.z), vec2(view.way[0], view.way[1]));
        // The pipe shows where it is drifting, the gardens which way it looks.
        let long = if g == 0 { (way.length() * 40.0).min(12.0) } else { 9.0 } * unit;
        p.line_segment([me, me + way.normalized() * long], Stroke::new((1.6 * unit).max(1.0), Color32::WHITE));
        p.circle(me, 2.8 * unit, Color32::WHITE, Stroke::new(unit.max(1.0), theme::BG));
        if !view.on.is_empty() && rect.width() >= 34.0 {
            let spot = Rect::from_min_size(pos2(rect.left() + 2.0, rect.bottom() - 16.0), vec2(15.0, 14.0));
            let hit = self.games.wall.hits.get(&(g, b, v)).filter(|h| h.0.elapsed() < READ);
            p.rect_filled(spot, 3.0, hit.map_or(theme::BG.gamma_multiply(0.85), |h| if h.1 { theme::RED } else { theme::ACCENT }));
            p.text(spot.center(), Align2::CENTER_CENTER, view.on.len(), FontId::proportional(11.5), if hit.is_some() { theme::BG } else { theme::TEXT });
        }
        let mark = match view.just.as_str() {
            "won" => Some((theme::ACCENT, "\u{2714}")),
            "crashed" | "missed" => Some((theme::RED, "\u{2716}")),
            _ => None,
        };
        if let Some((color, sign)) = mark {
            p.rect_stroke(rect, 3.0, Stroke::new(2.5, color), StrokeKind::Inside);
            p.text(rect.right_top() + vec2(-4.0, 2.0), Align2::RIGHT_TOP, sign, FontId::proportional((9.0 * unit).clamp(9.0, 18.0)), color);
        }
    }

    /// The chosen game, big, with what is going on in it.
    fn one(&mut self, ui: &mut Ui, chosen: Spot, batch: &Batch) {
        let (id, name) = GAMES[chosen.0];
        let view = &batch.views[chosen.2];
        let (mut watch, mut close) = (false, false);
        ui.scope(|ui| {
            theme::card(ui).show(ui, |ui| {
                ui.set_width(SIDE - 28.0);
                ui.horizontal(|ui| {
                    ui.label(theme::bold(name).size(16.0));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| close = ui.button("Close").clicked());
                });
                let (rect, _) = ui.allocate_exact_size(vec2(SIDE - 28.0, SIDE - 28.0), Sense::hover());
                self.draw(ui, rect, chosen, batch.views.len(), view);
                ui.label(theme::bold(&view.title));
                ui.label(theme::small(&view.note));
                ui.add_space(4.0);
                ui.label(theme::small("Events on now"));
                ui.label(if view.on.is_empty() { "None".to_owned() } else { view.on.join(", ") });
                ui.add_space(6.0);
                watch = ui.button(format!("Watch {name} in 3D")).clicked();
                ui.label(theme::small("Opens the real game with the best player so far."));
            });
        });
        if close {
            self.games.wall.chosen = None;
        }
        if watch {
            self.watch(id);
        }
    }
}

const SHREDDER: Color32 = Color32::from_rgb(92, 160, 255);

fn color(game: usize, cell: u8) -> Color32 {
    let mix = |a: [f32; 3], b: [f32; 3], t: f32| {
        let c = |i: usize| (a[i] + (b[i] - a[i]) * t) as u8;
        Color32::from_rgb(c(0), c(1), c(2))
    };
    let much = (cell.max(10) - 10) as f32 / 240.0;
    match (game, cell) {
        (_, 0) => Color32::TRANSPARENT,
        (0, 1) => Color32::from_rgb(98, 108, 132), // the ring that comes next
        (0, _) => Color32::from_rgb(22, 24, 30),   // its gaps
        (_, 1) => Color32::from_rgb(74, 80, 96),   // walls, trees and water
        (1, _) => mix([44.0, 50.0, 40.0], [84.0, 156.0, 66.0], much),
        _ => mix([40.0, 46.0, 40.0], [226.0, 138.0, 52.0], much.sqrt()),
    }
}

/// The largest square that lets every group fit, one below the other.
fn fit(width: f32, height: f32, counts: &[usize]) -> f32 {
    let mut size = 120.0;
    while size > 14.0 {
        let columns = ((width + GAP) / (size + GAP)).floor().max(1.0) as usize;
        if counts.iter().map(|n| n.div_ceil(columns) as f32 * (size + GAP)).sum::<f32>() <= height {
            break;
        }
        size -= 1.0;
    }
    size
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn squares_are_as_large_as_fits() {
        assert_eq!(fit(1000.0, 1000.0, &[1]), 120.0);
        for (w, h, counts) in [(1288.0, 560.0, vec![128, 80, 70]), (700.0, 400.0, vec![128, 80, 70]), (1288.0, 560.0, vec![70])] {
            let size = fit(w, h, &counts);
            let tall = |s: f32| counts.iter().map(|n| n.div_ceil(((w + GAP) / (s + GAP)).floor() as usize) as f32 * (s + GAP)).sum::<f32>();
            assert!(tall(size) <= h && (size == 120.0 || tall(size + 1.0) > h), "{size}");
        }
    }
}
