//! Colours, fonts, and clean reusable dashboard widgets (bars, rings, pie/donut & bar charts, tooltips).
pub use crate::checklist::clock;
use egui::{
    Align, Align2, Color32, CornerRadius, FontData, FontDefinitions, FontFamily, FontId, Layout, Mesh, Rect,
    RichText, Sense, Shape, Stroke, StrokeKind, TextStyle, Ui, pos2, vec2,
};
use std::f32::consts::{FRAC_PI_2, TAU};
use std::sync::Arc;

pub const BG: Color32 = Color32::from_rgb(14, 16, 22);
pub const PANEL: Color32 = Color32::from_rgb(20, 23, 31);
pub const CARD: Color32 = Color32::from_rgb(27, 31, 42);
pub const CARD_ALT: Color32 = Color32::from_rgb(34, 39, 53);
pub const BUTTON: Color32 = Color32::from_rgb(44, 50, 66);
pub const LINE: Color32 = Color32::from_rgb(44, 50, 66);
pub const BORDER: Color32 = Color32::from_rgb(54, 62, 82);
pub const TEXT: Color32 = Color32::from_rgb(234, 237, 245);
pub const MUTED: Color32 = Color32::from_rgb(148, 156, 174);
pub const ACCENT: Color32 = Color32::from_rgb(79, 209, 181);
pub const BLUE: Color32 = Color32::from_rgb(91, 156, 246);
pub const VIOLET: Color32 = Color32::from_rgb(167, 139, 250);
pub const WARN: Color32 = Color32::from_rgb(242, 181, 90);
pub const RED: Color32 = Color32::from_rgb(240, 106, 115);

pub const CHART_PALETTE: [Color32; 9] = [
    ACCENT,
    BLUE,
    VIOLET,
    WARN,
    Color32::from_rgb(56, 189, 248), // sky
    Color32::from_rgb(244, 114, 182), // pink
    Color32::from_rgb(163, 230, 53),  // lime
    Color32::from_rgb(251, 146, 60),  // orange
    RED,
];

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
            (TextStyle::Heading, FontId::new(22.0, FontFamily::Name("bold".into()))),
            (TextStyle::Body, FontId::new(14.5, FontFamily::Proportional)),
            (TextStyle::Button, FontId::new(14.0, FontFamily::Proportional)),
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
        v.window_stroke = Stroke::new(1.0, BORDER);
        v.extreme_bg_color = Color32::from_rgb(11, 13, 18);
        v.faint_bg_color = PANEL;
        v.selection.bg_fill = Color32::from_rgb(31, 74, 68);
        v.selection.stroke = Stroke::new(1.0, ACCENT);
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
        w.inactive.weak_bg_fill = BUTTON;
        w.inactive.bg_fill = BUTTON;
        w.hovered.weak_bg_fill = Color32::from_rgb(58, 65, 86);
        w.hovered.bg_fill = Color32::from_rgb(58, 65, 86);
        w.hovered.bg_stroke = Stroke::new(1.0, Color32::from_rgb(92, 104, 132));
        w.active.weak_bg_fill = Color32::from_rgb(68, 76, 98);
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

pub fn card(_ui: &Ui) -> egui::Frame {
    egui::Frame::new()
        .fill(CARD)
        .stroke(Stroke::new(1.0, BORDER))
        .corner_radius(CornerRadius::same(12))
        .inner_margin(16)
}

pub fn subtle_card(_ui: &Ui) -> egui::Frame {
    egui::Frame::new()
        .fill(CARD_ALT)
        .stroke(Stroke::new(1.0, LINE))
        .corner_radius(CornerRadius::same(10))
        .inner_margin(12)
}

pub fn primary(text: impl Into<String>) -> egui::Button<'static> {
    egui::Button::new(bold(text).color(Color32::from_rgb(8, 28, 23))).fill(ACCENT)
}

/// A centred column, so a wide window does not stretch everything.
pub fn page(ui: &mut Ui, width: f32, add: impl FnOnce(&mut Ui)) {
    let space = ui.available_rect_before_wrap();
    let side = ((space.width() - width) / 2.0).max(0.0);
    ui.scope_builder(egui::UiBuilder::new().max_rect(space.shrink2(vec2(side, 0.0))), add);
}

/// Compact pill badge for statuses, tiers, and counts.
pub fn pill(ui: &mut Ui, text: impl Into<String>, color: Color32) -> egui::Response {
    let text = text.into();
    egui::Frame::new()
        .fill(color.gamma_multiply(0.16))
        .stroke(Stroke::new(1.0, color.gamma_multiply(0.45)))
        .corner_radius(CornerRadius::same(20))
        .inner_margin(egui::Margin::symmetric(8, 2))
        .show(ui, |ui| {
            ui.label(RichText::new(text).size(11.5).color(color));
        })
        .response
}

/// Compact circular `(?)` help badge that keeps explanatory details tucked cleanly into hover notes.
pub fn help_tip(ui: &mut Ui, tip: &str) -> egui::Response {
    let (rect, resp) = ui.allocate_exact_size(vec2(17.0, 17.0), Sense::hover());
    if ui.is_rect_visible(rect) {
        let hovered = resp.hovered();
        let bg = if hovered { BORDER } else { LINE };
        let fg = if hovered { TEXT } else { MUTED };
        let p = ui.painter();
        p.circle_filled(rect.center(), 8.0, bg);
        p.text(rect.center(), Align2::CENTER_CENTER, "?", FontId::proportional(11.0), fg);
    }
    resp.on_hover_text(tip)
}

/// Clean pill progress bar with subtle highlight sheen.
pub fn progress(ui: &mut Ui, share: f32, width: f32) {
    progress_colored(ui, share, width, 7.0, ACCENT);
}

pub fn progress_colored(ui: &mut Ui, share: f32, width: f32, height: f32, color: Color32) {
    let width = width.max(24.0);
    let (rect, _) = ui.allocate_exact_size(vec2(width, height), Sense::hover());
    if !ui.is_rect_visible(rect) {
        return;
    }
    let radius = height * 0.5;
    let p = ui.painter();
    p.rect_filled(rect, radius, Color32::from_rgb(16, 19, 27));
    p.rect_stroke(rect, radius, Stroke::new(1.0, LINE), StrokeKind::Inside);
    let clamped = share.clamp(0.0, 1.0);
    if clamped > 0.0 {
        let mut done = rect.shrink(1.0);
        done.set_width(((rect.width() - 2.0) * clamped).max(height - 2.0));
        p.rect_filled(done, radius, color);
        let mut sheen = done;
        sheen.max.y = (sheen.min.y + height * 0.36).min(done.max.y);
        p.rect_filled(sheen, radius, Color32::from_white_alpha(28));
    }
}

/// Progress bar with vertical threshold milestone ticks and interactive hover details.
pub fn milestone_bar(
    ui: &mut Ui,
    share: f32,
    width: f32,
    color: Color32,
    milestones: &[(f32, &str)],
    hover_summary: &str,
) {
    let width = width.max(24.0);
    let height = 9.0;
    let (rect, resp) = ui.allocate_exact_size(vec2(width, height + 2.0), Sense::hover());
    if ui.is_rect_visible(rect) {
        let bar = Rect::from_min_max(pos2(rect.left(), rect.top() + 1.0), pos2(rect.right(), rect.bottom() - 1.0));
        let radius = height * 0.5;
        let p = ui.painter();
        p.rect_filled(bar, radius, Color32::from_rgb(16, 19, 27));
        p.rect_stroke(bar, radius, Stroke::new(1.0, LINE), StrokeKind::Inside);
        let clamped = share.clamp(0.0, 1.0);
        if clamped > 0.0 {
            let mut done = bar.shrink(1.0);
            done.set_width(((bar.width() - 2.0) * clamped).max(height - 2.0));
            p.rect_filled(done, radius, color);
            let mut sheen = done;
            sheen.max.y = (sheen.min.y + height * 0.35).min(done.max.y);
            p.rect_filled(sheen, radius, Color32::from_white_alpha(30));
        }
        for &(pos, _) in milestones {
            if pos > 0.01 && pos < 0.99 {
                let x = bar.left() + bar.width() * pos;
                let reached = clamped >= pos;
                let tick_col = if reached { Color32::from_rgb(14, 16, 22) } else { BORDER };
                p.line_segment([pos2(x, bar.top() + 1.0), pos2(x, bar.bottom() - 1.0)], Stroke::new(1.5, tick_col));
            }
        }
    }
    resp.on_hover_ui_at_pointer(|ui| {
        ui.label(bold(hover_summary));
        for &(pos, label) in milestones {
            let hit = share >= pos;
            let color = if hit { ACCENT } else { MUTED };
            let mark = if hit { "✓" } else { "○" };
            ui.label(RichText::new(format!("{mark} {label}")).size(12.0).color(color));
        }
    });
}

#[derive(Clone, Debug)]
pub struct ChartSlice {
    pub label: String,
    pub value: f32,
    pub color: Color32,
    pub detail: String,
}

/// Interactive radial pie or donut chart using watertight triangle meshes (`0`..`TAU` without concavity glitches).
pub fn sector_chart(
    ui: &mut Ui,
    size: f32,
    inner_ratio: f32,
    center_top: &str,
    center_bottom: &str,
    slices: &[ChartSlice],
) {
    let (rect, resp) = ui.allocate_exact_size(vec2(size, size), Sense::hover());
    if !ui.is_rect_visible(rect) {
        return;
    }
    let p = ui.painter_at(rect.expand(6.0));
    let center = rect.center();
    let outer_r = size * 0.5 - 6.0;
    let inner_r = (outer_r * inner_ratio.clamp(0.0, 0.85)).max(0.0);
    let total: f32 = slices.iter().map(|s| s.value.max(0.0)).sum();

    if total <= 0.0001 {
        if inner_r > 0.0 {
            p.circle_stroke(center, (outer_r + inner_r) * 0.5, Stroke::new((outer_r - inner_r).max(4.0), LINE));
        } else {
            p.circle_filled(center, outer_r, LINE);
        }
        p.text(
            center + vec2(0.0, -5.0),
            Align2::CENTER_CENTER,
            center_top,
            FontId::new(14.0, FontFamily::Name("bold".into())),
            MUTED,
        );
        if !center_bottom.is_empty() {
            p.text(center + vec2(0.0, 9.0), Align2::CENTER_CENTER, center_bottom, FontId::proportional(11.0), MUTED);
        }
        return;
    }

    let hover_angle_dist = resp.hover_pos().map(|pos| {
        let d = pos - center;
        let dist = d.length();
        let mut ang = d.y.atan2(d.x) + FRAC_PI_2;
        if ang < 0.0 {
            ang += TAU;
        }
        (ang, dist)
    });

    let mut hovered_slice: Option<&ChartSlice> = None;
    let mut start = -FRAC_PI_2;
    let non_zero_count = slices.iter().filter(|s| s.value > 0.0).count();
    let gap = if non_zero_count > 1 { 0.016 } else { 0.0 };

    for slice in slices {
        let val = slice.value.max(0.0);
        if val <= 0.0 {
            continue;
        }
        let sweep = (val / total) * TAU;
        let draw_start = start + gap * 0.5;
        let draw_sweep = (sweep - gap).max(0.01);

        let rel_start = start + FRAC_PI_2;
        let rel_end = rel_start + sweep;
        let is_hovered = hover_angle_dist.is_some_and(|(ang, dist)| {
            dist >= inner_r.max(4.0) - 4.0 && dist <= outer_r + 6.0 && ang >= rel_start && ang < rel_end
        });
        if is_hovered {
            hovered_slice = Some(slice);
        }

        let r_out = if is_hovered { outer_r + 3.5 } else { outer_r };
        let steps = (draw_sweep * 22.0).ceil().max(6.0) as usize;
        let mut mesh = Mesh::default();
        if inner_r > 0.5 {
            for j in 0..=steps {
                let a = draw_start + draw_sweep * (j as f32 / steps as f32);
                let (sin, cos) = a.sin_cos();
                let vo = center + vec2(cos, sin) * r_out;
                let vi = center + vec2(cos, sin) * inner_r;
                mesh.colored_vertex(vo, slice.color);
                mesh.colored_vertex(vi, slice.color);
                if j < steps {
                    let base = (j * 2) as u32;
                    mesh.add_triangle(base, base + 2, base + 1);
                    mesh.add_triangle(base + 2, base + 3, base + 1);
                }
            }
        } else {
            mesh.colored_vertex(center, slice.color);
            for j in 0..=steps {
                let a = draw_start + draw_sweep * (j as f32 / steps as f32);
                let (sin, cos) = a.sin_cos();
                mesh.colored_vertex(center + vec2(cos, sin) * r_out, slice.color);
                if j < steps {
                    mesh.add_triangle(0, (j + 1) as u32, (j + 2) as u32);
                }
            }
        }
        p.add(Shape::mesh(mesh));
        start += sweep;
    }

    if inner_r > 12.0 {
        p.circle_filled(center, inner_r - 0.5, CARD);
        if let Some(h) = hovered_slice {
            let pct = (h.value / total) * 100.0;
            p.text(
                center + vec2(0.0, -6.0),
                Align2::CENTER_CENTER,
                format!("{pct:.0}%"),
                FontId::new(15.0, FontFamily::Name("bold".into())),
                h.color,
            );
            p.text(center + vec2(0.0, 9.0), Align2::CENTER_CENTER, &h.label, FontId::proportional(10.5), MUTED);
        } else {
            p.text(
                center + vec2(0.0, if center_bottom.is_empty() { 0.0 } else { -6.0 }),
                Align2::CENTER_CENTER,
                center_top,
                FontId::new(15.0, FontFamily::Name("bold".into())),
                TEXT,
            );
            if !center_bottom.is_empty() {
                p.text(center + vec2(0.0, 9.0), Align2::CENTER_CENTER, center_bottom, FontId::proportional(10.5), MUTED);
            }
        }
    }

    if let Some(h) = hovered_slice {
        let pct = (h.value / total) * 100.0;
        let label = h.label.clone();
        let detail = h.detail.clone();
        resp.on_hover_ui_at_pointer(|ui| {
            ui.label(bold(format!("{label} ({pct:.0}%)")));
            ui.label(small(detail));
        });
    }
}

/// Compact mini radial gauge ring for hero tiles.
pub fn mini_ring(ui: &mut Ui, size: f32, share: f32, center_text: &str, color: Color32) {
    let slice = ChartSlice {
        label: String::new(),
        value: share.clamp(0.0, 1.0),
        color,
        detail: String::new(),
    };
    let rest = ChartSlice {
        label: String::new(),
        value: (1.0 - share.clamp(0.0, 1.0)).max(0.0),
        color: LINE,
        detail: String::new(),
    };
    sector_chart(ui, size, 0.72, center_text, "", &[slice, rest]);
}

/// Compact legend rows beside or beneath a pie/donut chart.
pub fn chart_legend(ui: &mut Ui, slices: &[ChartSlice]) {
    ui.vertical(|ui| {
        ui.spacing_mut().item_spacing.y = 4.0;
        for slice in slices {
            ui.horizontal(|ui| {
                let (dot, _) = ui.allocate_exact_size(vec2(10.0, 10.0), Sense::hover());
                ui.painter().circle_filled(dot.center(), 4.5, slice.color);
                ui.label(RichText::new(&slice.label).size(12.5).color(TEXT));
                if !slice.detail.is_empty() {
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(small(&slice.detail));
                    });
                }
            });
        }
    });
}

#[derive(Clone, Debug)]
pub struct BarEntry {
    pub label: String,
    pub share: f32,
    pub value_label: String,
    pub color: Color32,
    pub tooltip: String,
}

/// Vertical goal-normalized bar graph (`0%..100%` of each item's goal) with hover readout.
pub fn vertical_bar_chart(ui: &mut Ui, height: f32, entries: &[BarEntry]) {
    if entries.is_empty() {
        return;
    }
    let width = ui.available_width().max(120.0);
    let (rect, resp) = ui.allocate_exact_size(vec2(width, height), Sense::hover());
    if !ui.is_rect_visible(rect) {
        return;
    }
    let plot = Rect::from_min_max(pos2(rect.left() + 30.0, rect.top() + 10.0), pos2(rect.right() - 8.0, rect.bottom() - 22.0));
    let p = ui.painter_at(rect);
    let small_font = FontId::proportional(10.5);

    // Subtle horizontal gridlines (0%, 50%, 100% goal line)
    for (pct, label, color) in [(0.0, "0%", LINE), (0.5, "50%", LINE), (1.0, "Goal", ACCENT.gamma_multiply(0.45))] {
        let y = plot.bottom() - plot.height() * pct;
        p.hline(plot.x_range(), y, Stroke::new(1.0, color));
        p.text(pos2(plot.left() - 6.0, y), Align2::RIGHT_CENTER, label, small_font.clone(), MUTED);
    }

    let n = entries.len() as f32;
    let slot_w = plot.width() / n;
    let bar_w = (slot_w * 0.56).clamp(10.0, 34.0);
    let mut hovered_entry: Option<&BarEntry> = None;

    for (idx, entry) in entries.iter().enumerate() {
        let cx = plot.left() + slot_w * (idx as f32 + 0.5);
        let track = Rect::from_min_max(pos2(cx - bar_w * 0.5, plot.top()), pos2(cx + bar_w * 0.5, plot.bottom()));
        let is_hover = resp.hover_pos().is_some_and(|m| m.x >= cx - slot_w * 0.5 && m.x <= cx + slot_w * 0.5 && rect.contains(m));
        if is_hover {
            hovered_entry = Some(entry);
        }
        p.rect_filled(track, 4.0, Color32::from_rgb(18, 21, 30));
        if is_hover {
            p.rect_stroke(track, 4.0, Stroke::new(1.0, BORDER), StrokeKind::Outside);
        }
        let clamped = entry.share.clamp(0.0, 1.0);
        if clamped > 0.0 {
            let h = (plot.height() * clamped).max(4.0);
            let bar = Rect::from_min_max(pos2(track.left(), plot.bottom() - h), track.max);
            let fill = if is_hover { entry.color.gamma_multiply(1.15) } else { entry.color };
            p.rect_filled(bar, 4.0, fill);
        }
        p.text(
            pos2(cx, plot.bottom() + 12.0),
            Align2::CENTER_CENTER,
            &entry.label,
            FontId::proportional(11.0),
            if is_hover { TEXT } else { MUTED },
        );
    }

    if let Some(entry) = hovered_entry {
        let title = format!("{}: {}", entry.label, entry.value_label);
        let tip = entry.tooltip.clone();
        resp.on_hover_ui_at_pointer(|ui| {
            ui.label(bold(title));
            if !tip.is_empty() {
                ui.label(small(tip));
            }
        });
    }
}

/// "hype" becomes "Hype".
pub fn title_case(s: &str) -> String {
    let mut c = s.chars();
    c.next().map_or(String::new(), |f| f.to_uppercase().collect::<String>() + c.as_str())
}
