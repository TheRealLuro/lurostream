//! Which events viewers can set off, for how many coins, and how busy a chat to train for.
use super::{HubApp, theme};
use crate::games::{GAMES, seconds_between, trolls};
use egui::{Slider, Ui};

const ADDRESS: &str = "http://127.0.0.1:7410/tiktok";

pub(super) fn coins(n: u32) -> String {
    match n {
        0 => "Off".into(),
        1 => "1 coin".into(),
        n => format!("{n} coins"),
    }
}

impl HubApp {
    pub(super) fn events_page(&mut self, ui: &mut Ui) {
        let Some(prices) = self.games.prices.clone() else { return };
        let old = self.games.chat.clone().unwrap_or_default();
        let mut chat = old.clone();
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(theme::bold("How busy your chat gets").size(16.0));
            ui.label(theme::muted("Practice starts easy and works up to this. Trolls pick the gifts that hurt most, and sometimes one sends the same gift again and again. A typical TikTok live gets a gift about every 15 seconds."));
            ui.add_space(4.0);
            egui::Grid::new("busy").num_columns(3).spacing([16.0, 8.0]).show(ui, |ui| {
                ui.label("Busiest chat to train for");
                ui.add(Slider::new(&mut chat.goal, 1..=10).show_value(false));
                ui.label(format!("A gift every {:.0} seconds, {:.0}% from trolls", seconds_between(chat.goal), trolls(chat.goal)));
                ui.end_row();
                ui.label("Most events at once");
                ui.add(Slider::new(&mut chat.most, 1..=10).show_value(false));
                ui.label(if chat.most == 1 { "1. The next one waits its turn".to_owned() } else { format!("{}. Any more wait their turn", chat.most) });
                ui.end_row();
            });
        });
        ui.add_space(10.0);
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(theme::bold("What a gift does").size(16.0));
                ui.add_space(10.0);
                for (i, (_, name)) in GAMES.iter().enumerate() {
                    ui.selectable_value(&mut self.games.event_game, i, *name);
                }
            });
            ui.label(theme::muted("Viewers send any gift they like. Its coins pick the row, and one event from that row happens. Click an event to change its price or turn it off."));
            let game = GAMES[self.games.event_game].0;
            let empty = Default::default();
            let events = prices.events.get(game).unwrap_or(&empty);
            let mine = chat.coins.entry(game.to_owned()).or_default();
            let price = |name: &String, mine: &std::collections::BTreeMap<String, u32>| mine.get(name).copied().unwrap_or(events[name].coins);
            let mut change = None;
            for row in prices.share.keys().copied().chain([0]) {
                let here: Vec<_> = events.keys().filter(|e| price(e, mine) == row).collect();
                if row == 0 && here.is_empty() {
                    continue;
                }
                ui.add_space(6.0);
                ui.separator();
                ui.horizontal(|ui| {
                    ui.label(theme::bold(coins(row)));
                    if let (Some(gifts), Some(share)) = (prices.gifts.get(&row), prices.share.get(&row)) {
                        ui.label(theme::small(format!("Such as {}. About {share:.0} of every 100 gifts.", gifts.iter().take(3).cloned().collect::<Vec<_>>().join(", "))));
                    }
                });
                if here.is_empty() {
                    ui.label(theme::small("No event here, so these gifts get one from the row above."));
                }
                for (kind, title) in [("help", "Helps"), ("hinder", "Makes it harder")] {
                    let names: Vec<_> = here.iter().filter(|e| events[**e].kind == kind).collect();
                    if names.is_empty() {
                        continue;
                    }
                    ui.horizontal_wrapped(|ui| {
                        ui.label(theme::small(title));
                        for name in names {
                            ui.menu_button(name.as_str(), |ui| {
                                for to in prices.share.keys().copied().chain([0]) {
                                    if ui.selectable_label(to == row, coins(to)).clicked() {
                                        change = Some(((*name).clone(), to));
                                        ui.close();
                                    }
                                }
                            });
                        }
                    });
                }
            }
            if let Some((name, to)) = change {
                if to == events[&name].coins { mine.remove(&name) } else { mine.insert(name, to) };
            }
            let changed = !mine.is_empty();
            ui.add_space(8.0);
            if changed && ui.button("Back to the usual prices").clicked() {
                mine.clear();
            }
            chat.coins.retain(|_, c| !c.is_empty());
        });
        ui.add_space(10.0);
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(theme::bold("Use real TikTok gifts").size(16.0));
            ui.label("In Hype My Stream, open Webhooks, add one for any gift, and send it to this address:");
            ui.horizontal(|ui| {
                ui.label(egui::RichText::new(ADDRESS).monospace());
                if ui.button("Copy").clicked() {
                    ui.ctx().copy_text(ADDRESS.to_owned());
                }
            });
            ui.label(theme::small("It works while a game is open in 3D from here. Don't also tie gifts to events in the app, or they would count twice."));
        });
        ui.add_space(6.0);
        ui.label(theme::small("Practice uses your changes from its next round, and then finds its step again."));
        if chat != old {
            let saved = chat.save(self.lib.dir());
            self.check(saved);
        }
        self.games.chat = Some(chat);
    }
}
