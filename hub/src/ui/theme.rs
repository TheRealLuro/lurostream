//! Colours, fonts and the few shared widgets.
pub use crate::checklist::clock;
use egui::{Color32, CornerRadius, FontData, FontDefinitions, FontFamily, FontId, RichText, Stroke, TextStyle, Ui, vec2};
use std::sync::Arc;

pub const BG: Color32 = Color32::from_rgb(18, 19, 23);
pub const PANEL: Color32 = Color32::from_rgb(24, 26, 31);
pub const CARD: Color32 = Color32::from_rgb(33, 36, 43);
pub const BUTTON: Color32 = Color32::from_rgb(49, 53, 64);
pub const LINE: Color32 = Color32::from_rgb(50, 54, 64);
pub const TEXT: Color32 = Color32::from_rgb(230, 232, 238);
pub const MUTED: Color32 = Color32::from_rgb(154, 160, 174);
pub const ACCENT: Color32 = Color32::from_rgb(92, 200, 176);
pub const WARN: Color32 = Color32::from_rgb(240, 184, 92);
pub const RED: Color32 = Color32::from_rgb(236, 92, 96);

pub fn apply(ctx: &egui::Context) {
    let mut fonts = FontDefinitions::default();
    for (name, file, family) in [
        ("segoe", r"C:\Windows\Fonts\segoeui.ttf", FontFamily::Proportional),
        ("segoe-bold", r"C:\Windows\Fonts\seguisb.ttf", FontFamily::Name("bold".into())),
    ] {
        let fallback = fonts.families[&FontFamily::Proportional].clone();
        let list = fonts.families.entry(family).or_insert(fallback);
        if let Ok(bytes) = std::fs::read(file) {
            list.insert(0, name.to_owned());
            fonts.font_data.insert(name.to_owned(), Arc::new(FontData::from_owned(bytes)));
        }
    }
    // Symbols and emoji, used when the main font has no such character.
    if let Ok(bytes) = std::fs::read(r"C:\Windows\Fonts\seguisym.ttf") {
        fonts.font_data.insert("symbols".to_owned(), Arc::new(FontData::from_owned(bytes)));
        for list in fonts.families.values_mut() {
            list.push("symbols".to_owned());
        }
    }
    ctx.set_fonts(fonts);
    ctx.set_theme(egui::Theme::Dark);
    ctx.all_styles_mut(|style| {
        style.text_styles = [
            (TextStyle::Heading, FontId::new(21.0, FontFamily::Name("bold".into()))),
            (TextStyle::Body, FontId::new(14.5, FontFamily::Proportional)),
            (TextStyle::Button, FontId::new(14.5, FontFamily::Proportional)),
            (TextStyle::Small, FontId::new(12.5, FontFamily::Proportional)),
            (TextStyle::Monospace, FontId::new(13.5, FontFamily::Monospace)),
        ]
        .into();
        style.spacing.item_spacing = vec2(8.0, 7.0);
        style.spacing.button_padding = vec2(12.0, 6.0);
        style.spacing.interact_size.y = 28.0;
        let v = &mut style.visuals;
        v.panel_fill = BG;
        v.window_fill = PANEL;
        v.window_stroke = Stroke::new(1.0, LINE);
        v.extreme_bg_color = Color32::from_rgb(14, 15, 18);
        v.faint_bg_color = PANEL;
        v.selection.bg_fill = Color32::from_rgb(38, 78, 72);
        v.selection.stroke = Stroke::new(1.0, TEXT);
        v.warn_fg_color = WARN;
        v.error_fg_color = RED;
        v.window_corner_radius = CornerRadius::same(12);
        let w = &mut v.widgets;
        for state in [&mut w.noninteractive, &mut w.inactive, &mut w.hovered, &mut w.active, &mut w.open] {
            state.corner_radius = CornerRadius::same(8);
            state.fg_stroke.color = TEXT;
            state.expansion = 0.0;
        }
        w.noninteractive.bg_stroke = Stroke::new(1.0, LINE);
        // One step lighter than a card, so buttons stand out on cards too.
        w.inactive.weak_bg_fill = BUTTON;
        w.inactive.bg_fill = BUTTON;
        w.hovered.weak_bg_fill = Color32::from_rgb(62, 67, 80);
        w.hovered.bg_fill = Color32::from_rgb(62, 67, 80);
        w.hovered.bg_stroke = Stroke::new(1.0, Color32::from_rgb(92, 99, 116));
        w.active.weak_bg_fill = Color32::from_rgb(72, 78, 93);
        w.open.weak_bg_fill = BUTTON;
    });
}

pub fn bold(text: impl Into<String>) -> RichText {
    RichText::new(text).family(FontFamily::Name("bold".into()))
}

pub fn muted(text: impl Into<String>) -> RichText {
    RichText::new(text).color(MUTED)
}

pub fn small(text: impl Into<String>) -> RichText {
    RichText::new(text).size(12.5).color(MUTED)
}

pub fn card(ui: &Ui) -> egui::Frame {
    let _ = ui;
    egui::Frame::new().fill(CARD).corner_radius(CornerRadius::same(10)).inner_margin(14)
}

pub fn primary(text: impl Into<String>) -> egui::Button<'static> {
    egui::Button::new(bold(text).color(Color32::from_rgb(10, 32, 28))).fill(ACCENT)
}

/// A centred column, so a wide window does not stretch everything.
pub fn page(ui: &mut Ui, width: f32, add: impl FnOnce(&mut Ui)) {
    let space = ui.available_rect_before_wrap();
    let side = ((space.width() - width) / 2.0).max(0.0);
    ui.scope_builder(egui::UiBuilder::new().max_rect(space.shrink2(vec2(side, 0.0))), add);
}

/// A thin progress line.
pub fn progress(ui: &mut Ui, share: f32, width: f32) {
    let (rect, _) = ui.allocate_exact_size(vec2(width, 4.0), egui::Sense::hover());
    let p = ui.painter();
    p.rect_filled(rect, 2.0, LINE);
    if share > 0.0 {
        let mut done = rect;
        done.set_width((rect.width() * share.min(1.0)).max(4.0));
        p.rect_filled(done, 2.0, ACCENT);
    }
}

/// "hype" becomes "Hype".
pub fn title_case(s: &str) -> String {
    let mut c = s.chars();
    c.next().map_or(String::new(), |f| f.to_uppercase().collect::<String>() + c.as_str())
}
