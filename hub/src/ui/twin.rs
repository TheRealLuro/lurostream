//! The Twin screen: the owner, live, as a real picture or a 3D body. It listens, answers in their voice, and moves as it speaks.
use super::{HubApp, Tab, theme};
use crate::audio::{Recorder, mics};
use crate::avatar::{Avatar, Mouth, Performer, mood_pose, mouth};
use crate::brain::Brain;
use crate::chat::ChatEvent;
use crate::face::{self, Face};
use crate::model::{MOODS, Reaction};
use crate::stage::{Shot, Stage, folder};
use crate::transcribe::{Event, Transcriber};
use crate::voice::Voice;
use eframe::egui_glow;
use egui::{Key, RichText, Sense, Ui, vec2};
use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

const SIZE: [i32; 2] = [2560, 1440];
const DARK: [f32; 3] = [0.17, 0.185, 0.21];
const GREEN: [f32; 3] = [0.0, 1.0, 0.0];
/// Windows plays sound a little after it is handed over.
const SPEAKER_DELAY: f32 = 0.06;
/// The jaw moves this long after the sound. Measured on the owner's own videos, where it fits best.
const JAW_DELAY: f32 = 0.066;

/// The voice as it is being heard, so the mouth can follow it.
#[derive(Default)]
pub struct Lips {
    rate: u32,
    samples: Vec<f32>,
    began: Option<Instant>,
}

impl Lips {
    pub fn hear(&mut self, rate: u32, samples: &[f32], now: Instant) {
        if self.rate != rate || self.is_over(now) {
            self.samples.clear();
            self.began = Some(now + Duration::from_secs_f32(SPEAKER_DELAY + JAW_DELAY));
            self.rate = rate;
        }
        self.samples.extend_from_slice(samples);
    }

    fn at(&self, now: Instant) -> f32 {
        self.began.map_or(0.0, |b| now.saturating_duration_since(b).as_secs_f32())
    }

    pub fn is_over(&self, now: Instant) -> bool {
        self.began.is_none() || self.at(now) * self.rate as f32 >= self.samples.len() as f32
    }

    pub fn stop(&mut self) {
        *self = Self::default();
    }

    pub fn mouth(&self, now: Instant) -> Option<Mouth> {
        if self.is_over(now) {
            return None;
        }
        let from = (self.at(now) * self.rate as f32) as usize;
        Some(mouth(&self.samples[from..(from + self.rate as usize / 25).min(self.samples.len())], self.rate))
    }
}

/// Shared with the drawing step, which runs after the screen has been laid out.
struct Canvas {
    stage: Option<Stage>,
    drawn: u64,
    problem: Option<String>,
}

struct Body {
    avatar: Arc<Avatar>,
    performer: Performer,
    dir: PathBuf,
    canvas: Arc<Mutex<Canvas>>,
    frame: Arc<crate::avatar::Frame>,
    number: u64,
    last: Instant,
}

/// The live picture made from the owner's own video.
#[derive(Default)]
struct Real {
    /// The outfits it can wear. None until looked for.
    looks: Option<Vec<String>>,
    look: String,
    /// The mood while it says nothing.
    mood: usize,
    face: Option<Face>,
    /// On the screen and running, so the voice waits for it.
    live: bool,
    /// The mesh's face controls in the picture that is shown now.
    acting: Option<Arc<[f32]>>,
    texture: Option<egui::TextureHandle>,
    /// The outfit in `texture` before the live picture runs.
    still: String,
}

#[derive(Default)]
pub struct TwinState {
    real: Real,
    /// Shows the 3D body in place of the real picture.
    model: bool,
    body: Option<Result<Body, String>>,
    outfit: String,
    shot: Shot,
    green: bool,
    pub(super) lips: Lips,
    speaking: Option<u64>,
    quiet_since: Option<Instant>,
    text: String,
    /// Reads the fake chat and answers without being asked.
    auto: bool,
    window: bool,
    mic: Option<Recorder>,
    ears: Option<Transcriber>,
    heard: usize,
    listening_since: Option<Instant>,
}

impl TwinState {
    /// The live picture, while the voice should wait for it.
    pub(super) fn live_face(&mut self) -> Option<&mut Face> {
        self.real.face.as_mut().filter(|_| self.real.live)
    }

    /// Stops at once, whatever it is saying or about to say.
    pub(super) fn quiet(&mut self) {
        let speaks = !self.lips.is_over(Instant::now());
        self.lips.stop();
        if let Some(f) = self.live_face()
            && (speaks || f.is_waiting())
        {
            f.stop();
        }
    }

    /// An answer is ready, but its picture is still being made.
    fn is_about_to_speak(&self) -> bool {
        self.real.live && self.real.face.as_ref().is_some_and(Face::is_waiting)
    }
}

impl HubApp {
    /// True while the real picture is the one to show.
    fn shows_real(&mut self) -> bool {
        let real = &mut self.twin.real;
        if real.looks.is_none() {
            let found = face::looks(self.lib.dir());
            real.look = found.first().cloned().unwrap_or_default();
            real.looks = Some(found);
        }
        !self.twin.model && !self.twin.real.look.is_empty()
    }

    /// Shows the 3D model in place of the real picture.
    pub fn show_model(&mut self) {
        self.twin.model = true;
    }

    /// Tests use this to show pictures without a graphics card.
    pub fn use_for_picture(&mut self, face: Option<Face>) {
        self.twin.real.face = face;
    }

    /// Shows the live picture and lets the voice be heard with it.
    /// `real` is whether the picture itself is on the screen. The 3D model needs it to run too, because it makes the same face.
    fn run_real(&mut self, ctx: &egui::Context, wanted: bool, real: bool) {
        let Some(f) = &mut self.twin.real.face else { return };
        let (sound, picture) = f.step(Instant::now());
        if let Some(why) = f.over.take() {
            // The voice goes on without a picture.
            let rest = f.release();
            self.twin.real.face = None;
            (self.twin.real.live, self.twin.real.acting) = (false, None);
            self.twin.real.still.clear();
            for s in sound.into_iter().chain(rest) {
                self.play_sound(s.id, s.rate, &s.samples);
            }
            self.check::<()>(Err(anyhow::anyhow!("The live picture stopped. {why}")));
            return;
        }
        let was = self.twin.real.live;
        self.twin.real.live = wanted && f.ready;
        let mut sound = sound;
        if was && !self.twin.real.live {
            sound.extend(f.release());
        }
        if !was && self.twin.real.live {
            f.look(&self.twin.real.look);
            f.mood(MOODS[self.twin.real.mood]);
        }
        for s in sound {
            self.play_sound(s.id, s.rate, &s.samples);
        }
        if let Some(p) = picture.filter(|_| wanted) {
            self.twin.real.acting = Some(p.face);
            if real {
                self.twin.real.still.clear();
                self.show_picture(ctx, p.image);
            }
        }
    }

    fn show_picture(&mut self, ctx: &egui::Context, picture: Arc<egui::ColorImage>) {
        match &mut self.twin.real.texture {
            Some(t) => t.set(picture, egui::TextureOptions::LINEAR),
            t => *t = Some(ctx.load_texture("real twin", picture, egui::TextureOptions::LINEAR)),
        }
    }

    /// The owner in the chosen outfit, until the live picture runs.
    fn show_still(&mut self, ctx: &egui::Context) {
        let real = &mut self.twin.real;
        if real.live || real.still == real.look {
            return;
        }
        real.still = real.look.clone();
        let file = face::folder(self.lib.dir()).join(format!("{}.jpg", real.look));
        if let Ok(i) = image::open(file) {
            let i = i.to_rgb8();
            let picture = egui::ColorImage::from_rgb([i.width() as usize, i.height() as usize], &i);
            self.show_picture(ctx, Arc::new(picture));
        }
    }

    fn load_body(&mut self) {
        if self.twin.body.is_some() {
            return;
        }
        let dir = folder(self.lib.dir());
        let file = dir.join("avatar.bin");
        if !file.exists() {
            self.twin.body = Some(Err("Your 3D body has not been built on this PC yet.".into()));
            return;
        }
        self.twin.body = Some(Avatar::load(&file).map_err(|e| format!("{e:#}")).map(|a| {
            self.twin.outfit = a.outfits[0].0.clone();
            let mut performer = Performer::new(&a);
            let frame = Arc::new(performer.step(&a, 0.0, None));
            Body { avatar: Arc::new(a), performer, dir, frame, number: 0, last: Instant::now(), canvas: Arc::new(Mutex::new(Canvas { stage: None, drawn: 0, problem: None })) }
        }));
    }

    /// The voice has made more sound for line `id`.
    pub(super) fn twin_hears(&mut self, id: u64, mood: &str, rate: u32, samples: &[f32]) {
        self.twin.lips.hear(rate, samples, Instant::now());
        if self.twin.speaking != Some(id) {
            self.twin.speaking = Some(id);
            if let Some(Ok(b)) = &mut self.twin.body {
                b.performer.mood = mood.into();
                b.performer.gesture(mood_pose(mood), 2.2);
            }
        }
    }

    /// Keeps the body moving, whichever screen is open.
    pub(super) fn run_twin(&mut self, ctx: &egui::Context) {
        self.run_ears(ctx);
        let on_screen = self.tab == Tab::Twin || self.twin.window;
        if self.twin.auto {
            self.answer_chat();
        }
        let real = self.shows_real();
        self.run_real(ctx, on_screen, real);
        if !on_screen {
            return;
        }
        if real {
            self.show_still(ctx);
            let now = Instant::now();
            let talks = !self.twin.lips.is_over(now);
            self.twin.quiet_since = if talks { None } else { self.twin.quiet_since.or(Some(now)) };
            if self.twin.window {
                self.stream_window(ctx);
            }
            ctx.request_repaint_after(Duration::from_millis(if self.twin.real.face.is_some() { 10 } else { 200 }));
            return;
        }
        self.load_body();
        let now = Instant::now();
        let talking = self.twin.lips.mouth(now);
        self.twin.quiet_since = if talking.is_some() { None } else { self.twin.quiet_since.or(Some(now)) };
        let Some(Ok(b)) = &mut self.twin.body else { return };
        if self.twin.speaking.is_some() && self.twin.quiet_since.is_some_and(|t| now - t > Duration::from_millis(1800)) {
            self.twin.speaking = None;
            b.performer.mood = MOODS[0].into();
        }
        b.performer.follow = self.twin.real.acting.clone().filter(|_| self.twin.real.live);
        b.frame = Arc::new(b.performer.step(&b.avatar, (now - b.last).as_secs_f32(), talking));
        b.last = now;
        b.number += 1;
        let problem = b.canvas.lock().unwrap().problem.take();
        if let Some(why) = problem {
            self.twin.body = Some(Err(why));
        }
        if self.twin.window {
            self.stream_window(ctx);
        }
        ctx.request_repaint_after(Duration::from_millis(15));
    }

    /// A window with only the twin in it, for OBS to capture.
    fn stream_window(&mut self, ctx: &egui::Context) {
        let options = egui::ViewportBuilder::default().with_title("lurostream twin").with_inner_size([1280.0, 720.0]);
        let mut open = true;
        ctx.show_viewport_immediate(egui::ViewportId::from_hash_of("twin"), options, |ui, _| {
            egui::CentralPanel::default().frame(egui::Frame::new().fill(egui::Color32::BLACK)).show(ui, |ui| self.picture(ui, false));
            open = !ui.ctx().input(|i| i.viewport().close_requested());
        });
        self.twin.window = open;
    }

    /// Draws the twin as large as fits, keeping the shape of a stream.
    fn picture(&mut self, ui: &mut Ui, turns: bool) {
        let room = ui.available_size();
        let width = room.x.min(room.y * 16.0 / 9.0).max(64.0);
        let real = self.shows_real();
        let (rect, got) = ui.allocate_exact_size(vec2(width, width * 9.0 / 16.0), if turns && !real { Sense::drag() } else { Sense::hover() });
        if real {
            got.widget_info(|| egui::WidgetInfo::labeled(egui::Role::Image, true, "Your twin"));
            if let Some(t) = &self.twin.real.texture {
                let all = egui::Rect::from_min_max(egui::pos2(0.0, 0.0), egui::pos2(1.0, 1.0));
                ui.painter().image(t.id(), rect, all, egui::Color32::WHITE);
            }
            return;
        }
        got.widget_info(|| egui::WidgetInfo::labeled(egui::Role::Image, true, "Your twin. Drag to look around it."));
        let shot = &mut self.twin.shot;
        if turns {
            shot.around = (shot.around - got.drag_delta().x * 0.008).clamp(-3.2, 3.2);
            if got.hovered() {
                shot.far = (shot.far - ui.input(|i| i.smooth_scroll_delta().y) * 0.08).clamp(45.0, 180.0);
            }
        }
        shot.back = if self.twin.green { GREEN } else { DARK };
        let (shot, outfit) = (*shot, self.twin.outfit.clone());
        let Some(Ok(b)) = &self.twin.body else { return };
        let (avatar, frame, canvas, dir, number) = (b.avatar.clone(), b.frame.clone(), b.canvas.clone(), b.dir.clone(), b.number);
        let draw = egui_glow::CallbackFn::new(move |info, painter| {
            let gl = painter.gl();
            let mut c = canvas.lock().unwrap();
            if c.drawn != number {
                c.drawn = number;
                let made = match c.stage.take() {
                    Some(s) => Ok(s),
                    None => Stage::new(gl, &avatar, &dir),
                };
                match made.and_then(|mut s| s.draw(gl, &avatar, &frame, &outfit, &shot, SIZE).map(|_| s)) {
                    Ok(s) => c.stage = Some(s),
                    Err(e) => c.problem = Some(format!("The 3D view stopped. {e:#}")),
                }
            }
            let (v, k) = (info.viewport_in_pixels(), info.clip_rect_in_pixels());
            unsafe {
                use eframe::glow::HasContext;
                gl.bind_framebuffer(eframe::glow::FRAMEBUFFER, painter.intermediate_fbo());
                gl.viewport(v.left_px, v.from_bottom_px, v.width_px, v.height_px);
                gl.enable(eframe::glow::SCISSOR_TEST);
                gl.scissor(k.left_px, k.from_bottom_px, k.width_px, k.height_px);
            }
            if let Some(s) = &c.stage {
                s.show(gl);
            }
        });
        ui.painter().add(egui::PaintCallback { rect, callback: Arc::new(draw) });
    }

    pub(super) fn twin_tab(&mut self, ui: &mut Ui) {
        let real = self.shows_real();
        if !real {
            self.load_body();
        }
        if let Some(Err(why)) = self.twin.body.as_ref().filter(|_| !real) {
            let why = why.clone();
            theme::page(ui, 560.0, |ui| {
                ui.heading("Your twin");
                ui.label(why);
                if self.twin.model && ui.button("Back to the real me").clicked() {
                    self.twin.model = false;
                }
            });
            return;
        }
        let frame = |fill| egui::Frame::new().fill(fill).inner_margin(16);
        egui::Panel::left("twin-left").exact_size(270.0).resizable(false).frame(frame(theme::PANEL)).show(ui, |ui| {
            egui::ScrollArea::vertical().show(ui, |ui| self.twin_controls(ui));
        });
        egui::Panel::bottom("twin-talk").resizable(false).frame(frame(theme::PANEL)).show(ui, |ui| self.twin_talk(ui));
        egui::CentralPanel::default().frame(frame(theme::BG)).show(ui, |ui| ui.vertical_centered(|ui| self.picture(ui, true)));
    }

    fn real_controls(&mut self, ui: &mut Ui) {
        let real = &mut self.twin.real;
        ui.label(theme::bold("Outfit"));
        ui.horizontal_wrapped(|ui| {
            for name in real.looks.iter().flatten() {
                if ui.selectable_label(real.look == *name, theme::title_case(name)).clicked() {
                    real.look = name.clone();
                    if let Some(f) = &mut real.face {
                        f.look(name);
                    }
                }
            }
        });
        ui.label(theme::small("Grey is your real video. The others are one photo each, so they move less."));
        ui.add_space(12.0);
        ui.label(theme::bold("Mood while quiet"));
        ui.horizontal_wrapped(|ui| {
            for (i, mood) in MOODS.iter().enumerate() {
                if ui.selectable_label(real.mood == i, theme::title_case(mood)).clicked() {
                    real.mood = i;
                    if let Some(f) = &mut real.face {
                        f.mood(mood);
                    }
                }
            }
        });
        ui.label(theme::small("When it speaks, it picks the mood itself."));
        ui.add_space(12.0);
        ui.label(theme::bold("View"));
        ui.checkbox(&mut self.twin.window, "Separate window for OBS");
    }

    fn twin_controls(&mut self, ui: &mut Ui) {
        if self.twin.real.looks.as_ref().is_some_and(|l| !l.is_empty()) {
            ui.horizontal(|ui| {
                ui.selectable_value(&mut self.twin.model, false, "Real me");
                ui.selectable_value(&mut self.twin.model, true, "3D model");
            });
            ui.add_space(12.0);
        }
        if self.shows_real() {
            self.real_controls(ui);
            return;
        }
        let Some(Ok(b)) = &mut self.twin.body else { return };
        ui.label(theme::bold("Outfit"));
        ui.horizontal_wrapped(|ui| {
            for (name, _) in &b.avatar.outfits {
                let shown = theme::title_case(["grey", "black", "tan"].into_iter().find(|c| name.starts_with(c)).unwrap_or(name));
                if ui.selectable_label(self.twin.outfit == *name, shown).clicked() {
                    self.twin.outfit = name.clone();
                }
            }
        });
        ui.add_space(12.0);
        ui.label(theme::bold("Mood"));
        ui.horizontal_wrapped(|ui| {
            for mood in MOODS {
                if ui.selectable_label(b.performer.mood == mood, theme::title_case(mood)).clicked() {
                    b.performer.mood = mood.into();
                    self.twin.real.mood = MOODS.iter().position(|m| *m == mood).unwrap_or(0);
                    if let Some(f) = &mut self.twin.real.face {
                        f.mood(mood);
                    }
                }
            }
        });
        ui.add_space(12.0);
        ui.label(theme::bold("Gesture"));
        ui.horizontal_wrapped(|ui| {
            for p in b.avatar.poses.iter().filter(|p| p.name != "desk") {
                let shown = match p.name.as_str() {
                    "headset" => "Hold headset".into(),
                    "shocked" => "Hands up".into(),
                    "win" => "Fists up".into(),
                    "chin" => "Think".into(),
                    other => theme::title_case(other),
                };
                if ui.selectable_label(b.performer.pose == p.name, shown).clicked() {
                    b.performer.gesture(&p.name, 3.0);
                }
            }
        });
        ui.add_space(12.0);
        ui.label(theme::bold("View"));
        ui.checkbox(&mut b.performer.replay, "Copy my talking video");
        ui.checkbox(&mut self.twin.shot.clay, "Grey model");
        ui.checkbox(&mut self.twin.green, "Green screen");
        ui.checkbox(&mut self.twin.window, "Separate window for OBS");
        if ui.button("Reset view").clicked() {
            self.twin.shot = Shot { clay: self.twin.shot.clay, ..Default::default() };
        }
        ui.label(theme::small("Drag the picture to turn it. Scroll to zoom."));
    }

    fn twin_talk(&mut self, ui: &mut Ui) {
        let voice = self.live.voice.as_ref().map(|v| v.ready);
        let brain = self.live.brain.as_ref().map(|b| b.ready);
        let picture = self.twin.real.face.as_ref().is_none_or(|f| f.ready);
        if voice != Some(true) || brain != Some(true) || !picture {
            ui.horizontal(|ui| {
                if voice.is_none() || brain.is_none() {
                    let training = self.train.running.is_some();
                    if ui.add_enabled(!training, theme::primary("Wake it up").min_size(vec2(130.0, 34.0))).on_disabled_hover_text("Wait until the training is done.").clicked() {
                        self.wake();
                    }
                    let who = self.picked_voice().unwrap_or("A stock voice".into());
                    ui.label(theme::small(if self.shows_real() {
                        format!("Starts {who}, Luro and the live picture. They use about 10 GB of graphics memory, so close games first.")
                    } else {
                        format!("Starts {who} and Luro. They use about 10 GB of graphics memory.")
                    }));
                } else {
                    ui.spinner();
                    ui.label("Waking up. This takes about 25 seconds, and up to 2 minutes after the PC was restarted.");
                    if ui.button("Cancel").clicked() {
                        self.sleep();
                    }
                }
            });
            return;
        }
        if let Some(s) = self.live.last_said() {
            ui.horizontal_wrapped(|ui| {
                if let Some(to) = &s.0 {
                    ui.label(theme::muted(to));
                }
                ui.label(if s.1.is_empty() { RichText::new(&s.2).color(theme::MUTED) } else { RichText::new(&s.1).color(theme::TEXT) });
            });
            ui.add_space(6.0);
        }
        ui.horizontal(|ui| {
            let talking = self.twin.mic.is_some();
            let label = if talking { "Done talking" } else { "Talk" };
            if ui.add(egui::Button::new(label).min_size(vec2(110.0, 34.0))).on_hover_text("Uses your microphone. It is written out on this PC.").clicked() {
                self.toggle_mic();
            }
            let hint = if talking { "Listening" } else if self.twin.listening_since.is_some() { "Writing out what you said" } else { "Or type something to it" };
            let field = ui.add(egui::TextEdit::singleline(&mut self.twin.text).hint_text(hint).char_limit(200).desired_width(ui.available_width() - 330.0));
            let enter = field.lost_focus() && ui.input(|i| i.key_pressed(Key::Enter));
            if (ui.add(theme::primary("Send").min_size(vec2(80.0, 34.0))).clicked() || enter) && !self.twin.text.trim().is_empty() {
                let text = std::mem::take(&mut self.twin.text);
                self.tell(&text);
                field.request_focus();
            }
            ui.checkbox(&mut self.twin.auto, "Answer fake chat");
            if ui.button("Sleep").clicked() {
                self.sleep();
            }
        });
    }

    /// Starts the voice, Luro and its hearing.
    pub fn wake(&mut self) {
        if self.live.voice.is_none() {
            self.start_voice();
        }
        if self.live.brain.is_none() {
            let started = Brain::start(self.lib.dir(), self.lib.dir().join("luro.log"));
            self.live.brain = self.check(started);
        }
        self.shows_real();
        if self.twin.real.face.is_none() && !self.twin.real.look.is_empty() {
            let started = Face::start(self.lib.dir(), self.lib.dir().join("face.log"));
            self.twin.real.face = self.check(started);
        }
        if self.twin.ears.is_none() {
            let started = Transcriber::listen(self.lib.dir().join("ears.log"));
            self.twin.ears = self.check(started);
        }
    }

    fn sleep(&mut self) {
        self.twin.auto = false;
        self.twin.lips.stop();
        (self.twin.real.face, self.twin.real.live, self.twin.real.acting) = (None, false, None);
        self.turn_voice_off();
        self.live.brain = None;
        self.twin.ears = None;
        self.twin.mic = None;
        self.twin.listening_since = None;
    }

    /// Says something to the twin, as the person in the room.
    pub fn tell(&mut self, text: &str) {
        self.hush();
        self.live.drop_answer();
        self.live.event = Some(ChatEvent { user: String::new(), text: text.trim().to_owned(), reaction: Reaction::Normal });
        self.react();
    }

    fn answer_chat(&mut self) {
        let ready = self.live.voice.as_ref().is_some_and(|v: &Voice| v.ready) && self.live.brain.as_ref().is_some_and(|b| b.ready);
        let rested = self.twin.lips.is_over(Instant::now()) && self.twin.quiet_since.is_none_or(|t| t.elapsed() > Duration::from_millis(1500));
        if ready && rested && self.twin.mic.is_none() && self.twin.listening_since.is_none() && !self.live.is_busy() && !self.twin.is_about_to_speak() {
            self.next_event();
            self.react();
        }
    }

    /// Writes out a recording and answers it.
    pub fn listen_to(&mut self, clip: PathBuf) {
        let Some(ears) = &mut self.twin.ears else { return };
        self.twin.heard += 1;
        ears.add(self.twin.heard.to_string(), clip);
        self.twin.listening_since = Some(Instant::now());
    }

    /// What the twin is doing right now.
    pub fn twin_is(&self) -> &'static str {
        let ready = self.live.voice.as_ref().map(|v| v.ready).zip(self.live.brain.as_ref().map(|b| b.ready));
        match ready {
            None => "asleep",
            Some(_) if self.twin.real.face.as_ref().is_some_and(|f| !f.ready) => "waking up",
            Some((true, true)) if self.twin.listening_since.is_some() => "writing out what you said",
            Some((true, true)) if self.twin.lips.mouth(Instant::now()).is_some() => "talking",
            Some((true, true)) if self.live.is_busy() || self.twin.is_about_to_speak() => "thinking",
            Some((true, true)) => "awake",
            _ => "waking up",
        }
    }

    /// Live pictures shown so far, and those skipped because they came too late.
    pub fn pictures_seen(&self) -> (u32, u32) {
        self.twin.real.face.as_ref().map(Face::seen).unwrap_or_default()
    }

    /// The last thing it said, with its mood.
    pub fn last_line(&self) -> String {
        self.live.last_said().map(|(_, text, how)| format!("{text} [{how}]")).unwrap_or_default()
    }

    /// Tests use this to hear without a speech model.
    pub fn use_for_hearing(&mut self, ears: Option<Transcriber>) {
        self.twin.ears = ears;
    }

    fn toggle_mic(&mut self) {
        if let Some(mic) = self.twin.mic.take() {
            let Some(take) = mic.end_take() else { return };
            let file = self.lib.dir().join("heard.wav");
            let saved = crate::library::write_wav(&file, &take, mic.sample_rate);
            if self.check(saved).is_some() {
                self.listen_to(file);
            }
            return;
        }
        self.hush();
        if self.settings.mic_id.is_empty() {
            let found = self.check(mics()).unwrap_or_default();
            self.settings.mic_id = found.first().map(|m| m.id.clone()).unwrap_or_default();
        }
        let opened = Recorder::start(&self.settings.mic_id, None);
        if let Some(mic) = self.check(opened) {
            mic.begin_take();
            self.twin.mic = Some(mic);
        }
    }

    fn run_ears(&mut self, ctx: &egui::Context) {
        let Some(ears) = &mut self.twin.ears else { return };
        for event in ears.poll() {
            // What was said is only kept until it has been written out.
            let _ = std::fs::remove_file(self.lib.dir().join("heard.wav"));
            match event {
                Event::Text { text, .. } => {
                    self.twin.listening_since = None;
                    if text.trim().is_empty() {
                        self.say("It did not catch that. Try again a bit closer to the mic.");
                    } else {
                        self.tell(&text);
                    }
                    return;
                }
                Event::Failed { why, .. } => {
                    self.twin.listening_since = None;
                    self.check::<()>(Err(anyhow::anyhow!("It could not hear that. {why}")));
                    return;
                }
                Event::Finished => {}
                Event::Crashed(why) => {
                    (self.twin.ears, self.twin.listening_since) = (None, None);
                    self.check::<()>(Err(anyhow::anyhow!("Its hearing stopped, but you can still type. {why}")));
                    return;
                }
            }
        }
        ctx.request_repaint_after(Duration::from_millis(100));
    }
}
