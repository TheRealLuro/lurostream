//! Draws the avatar without the hub, for pictures, videos and speed checks.
//! twin_shot <data folder> <out folder> stills
//! twin_shot <data folder> <out folder> look <mood> <pose> <distance> <around> ...   (close stills, as many as wanted; TWIN_GREEN=1 for a green screen)
//! twin_shot <data folder> <out folder> hub       (the whole window; use a copy of the data folder)
//! twin_shot <data folder> <out folder> talk <line or .wav> ...  (starts the real voice and Luro, without sound)
//!   hub and talk show the real picture, or the 3D model with TWIN_MODEL=1
//! twin_shot <data folder> <out folder> say <voice.wav> <mood> <outfit>
//! twin_shot <data folder> <out folder> act <clip.mp4.face> <outfit> <picture>=<mood> ...   (the face controls try_live.py saved; 50 pictures a second. TWIN_HEIGHT=2160 draws it in 4K, TWIN_ONLY=400 saves one picture)
use eframe::glow::HasContext;
use hub::avatar::{Avatar, Performer, mood_pose, mouth};
use hub::stage::{Shot, Stage, folder};
use std::time::Instant;

struct App(Vec<String>);

impl eframe::App for App {
    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        let gl = frame.gl().unwrap().clone();
        let (dir, out) = (folder(self.0[0].as_ref()), std::path::PathBuf::from(&self.0[1]));
        std::fs::create_dir_all(&out).unwrap();
        let a = Avatar::load(&dir.join("avatar.bin")).unwrap();
        let mut stage = Stage::new(&gl, &a, &dir).unwrap();
        let mut p = Performer::new(&a);
        if self.0[2] == "stills" {
            let shots = [("desk", "chill", "greytshirt", 0.0, 86.0, false), ("desk", "serious", "blacktshirt", 0.6, 86.0, false), ("shocked", "shocked", "greytshirt", 0.0, 115.0, false), ("win", "laughing", "tanshirt", 0.0, 115.0, false), ("point", "hype", "blacktshirt", 0.0, 115.0, false), ("desk", "chill", "greytshirt", -0.5, 86.0, true)];
            for (i, (pose, mood, outfit, around, far, clay)) in shots.into_iter().enumerate() {
                p.gesture(pose, 99.0);
                p.mood = mood.into();
                let f = (0..150).map(|_| p.step(&a, 1.0 / 60.0, None)).last().unwrap();
                stage.draw(&gl, &a, &f, outfit, &Shot { far, around, clay, ..Default::default() }, [1280, 720]).unwrap();
                stage.pixels(&gl).unwrap().save(out.join(format!("{i}.png"))).unwrap();
            }
            for size in [[1280, 720], [1920, 1080], [3840, 2160]] {
                unsafe { gl.finish() };
                let start = Instant::now();
                for _ in 0..240 {
                    let f = p.step(&a, 1.0 / 60.0, None);
                    stage.draw(&gl, &a, &f, "greytshirt", &Shot::default(), size).unwrap();
                    unsafe { gl.finish() };
                }
                println!("{}x{}: {:.2} ms a frame", size[0], size[1], start.elapsed().as_secs_f32() * 1000.0 / 240.0);
            }
        } else if self.0[2] == "look" {
            for (i, q) in self.0[3..].as_chunks::<4>().0.iter().enumerate() {
                p.gesture(&q[1], 99.0);
                p.mood = q[0].clone();
                let f = (0..150).map(|_| p.step(&a, 1.0 / 60.0, None)).last().unwrap();
                let mut shot = Shot { far: q[2].parse().unwrap(), around: q[3].parse().unwrap(), ..Default::default() };
                if std::env::var_os("TWIN_GREEN").is_some() { shot.back = [0.0, 1.0, 0.0] }
                stage.draw(&gl, &a, &f, "greytshirt", &shot, [1600, 1000]).unwrap();
                stage.pixels(&gl).unwrap().save(out.join(format!("look{i}.png"))).unwrap();
            }
        } else if self.0[2] == "act" {
            let raw = std::fs::read(&self.0[3]).unwrap();
            let faces: Vec<std::sync::Arc<[f32]>> = raw.chunks_exact(72 * 4).map(|c| c.as_chunks::<4>().0.iter().map(|b| f32::from_le_bytes(*b)).collect()).collect();
            let turns: Vec<(usize, &str)> = self.0[5..].iter().map(|t| t.split_once('=').unwrap()).map(|(n, m)| (n.parse().unwrap(), m)).collect();
            let set = |k: &str| std::env::var(k).ok().and_then(|v| v.parse::<usize>().ok());
            let (tall, only) = (set("TWIN_HEIGHT").unwrap_or(1080) as i32, set("TWIN_ONLY"));
            for i in 0..only.map_or(faces.len() * 2, |n| n + 1) {
                if let Some((_, mood)) = turns.iter().find(|t| t.0 * 2 == i) {
                    p.mood = mood.to_string();
                    p.gesture(mood_pose(mood), 2.2);
                }
                p.follow = Some(faces[i / 2].clone());
                let f = p.step(&a, 1.0 / 50.0, None);
                if only.is_some_and(|n| n != i) { continue; }
                stage.draw(&gl, &a, &f, &self.0[4], &Shot::default(), [tall * 16 / 9, tall]).unwrap();
                image::DynamicImage::from(stage.pixels(&gl).unwrap()).to_rgb8().save(out.join(format!("{i:05}.jpg"))).unwrap();
            }
            println!("{} frames", faces.len() * 2);
        } else {
            let mut wav = hound::WavReader::open(&self.0[3]).unwrap();
            let rate = wav.spec().sample_rate;
            let sound: Vec<f32> = wav.samples::<i16>().map(|s| s.unwrap() as f32 / 32768.0).collect();
            p.mood = self.0[4].clone();
            p.gesture(mood_pose(&self.0[4]), 1.8);
            let n = (sound.len() as f32 / rate as f32 * 30.0) as usize + 20;
            for i in 0..n {
                let at = i * rate as usize / 30;
                let now = sound.get(at.min(sound.len())..(at + rate as usize / 25).min(sound.len())).filter(|s| s.len() > 64).map(|s| mouth(s, rate));
                let f = (0..2).map(|_| p.step(&a, 1.0 / 60.0, now)).last().unwrap();
                stage.draw(&gl, &a, &f, &self.0[5], &Shot::default(), [1280, 720]).unwrap();
                stage.pixels(&gl).unwrap().save(out.join(format!("{i:04}.jpg"))).unwrap_or_else(|_| stage.pixels(&gl).map(|i| image::DynamicImage::from(i).to_rgb8()).unwrap().save(out.join(format!("{i:04}.jpg"))).unwrap());
            }
            println!("{n} frames");
        }
        ui.ctx().send_viewport_cmd(egui::ViewportCommand::Close);
        std::process::exit(0);
    }
}

/// The hub itself on its Twin screen, photographed after a second.
struct Window(hub::ui::HubApp, u32, std::path::PathBuf);

impl eframe::App for Window {
    fn ui(&mut self, ui: &mut egui::Ui, _: &mut eframe::Frame) {
        self.0.tab = hub::ui::Tab::Twin;
        self.0.show(ui);
        self.1 += 1;
        if self.1 == 60 {
            let file = self.2.join("hub.png");
            ui.ctx().request_screenshot(move |i| {
                let raw = i.pixels().iter().flat_map(|p| p.to_array()).collect();
                image::RgbaImage::from_raw(i.resolution()[0] as u32, i.resolution()[1] as u32, raw).unwrap().save(file).unwrap();
                std::process::exit(0);
            });
        }
        ui.ctx().request_repaint();
    }
}

/// The real thing: wakes the twin, talks to it and times it. Makes no sound.
struct Talk { app: hub::ui::HubApp, args: Vec<String>, step: usize, since: Instant, was: &'static str, frames: u32, slow: f32, last: Instant, shot: bool }

impl eframe::App for Talk {
    fn ui(&mut self, ui: &mut egui::Ui, _: &mut eframe::Frame) {
        self.app.tab = hub::ui::Tab::Twin;
        self.app.show(ui);
        let now = Instant::now();
        (self.frames, self.slow) = (self.frames + 1, self.slow.max((now - self.last).as_secs_f32() * 1000.0));
        self.last = now;
        let is = self.app.twin_is();
        if is != self.was {
            println!("{:6.2} s {is} | pictures shown, skipped {:?} | {:.0} frames a second, slowest {:.0} ms | {}", (now - self.since).as_secs_f32(), self.app.pictures_seen(), self.frames as f32 / (now - self.since).as_secs_f32().max(0.001), self.slow, self.app.last_line());
            if is == "awake" {
                let Some(next) = self.args.get(2 + self.step).cloned() else { std::process::exit(0) };
                self.step += 1;
                println!("--- {next}");
                if next.ends_with(".wav") { self.app.listen_to(next.into()) } else { self.app.tell(&next) }
            }
            (self.was, self.since, self.frames, self.slow, self.shot) = (if is == "awake" { "told" } else { is }, now, 0, 0.0, false);
        }
        if is == "talking" && !self.shot && (now - self.since).as_secs_f32() > 1.2 {
            self.shot = true;
            let file = std::path::PathBuf::from(&self.args[1]).join(format!("talk{}.png", self.step));
            ui.ctx().request_screenshot(move |i| {
                let raw = i.pixels().iter().flat_map(|p| p.to_array()).collect();
                image::RgbaImage::from_raw(i.resolution()[0] as u32, i.resolution()[1] as u32, raw).unwrap().save(file).unwrap();
            });
        }
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args[2] == "talk" {
        let options = eframe::NativeOptions { renderer: eframe::Renderer::Glow, viewport: egui::ViewportBuilder::default().with_inner_size([1320.0, 860.0]), ..Default::default() };
        let lib = hub::library::Library::open(args[0].as_ref()).unwrap();
        let args = [&args[..2], &args[3..]].concat();
        eframe::run_native("twin_shot", options, Box::new(move |cc| {
            let mut app = hub::ui::HubApp::new(&cc.egui_ctx, lib);
            app.use_for_live(None, vec![]);
            app.wake();
            if std::env::var_os("TWIN_MODEL").is_some() { app.show_model() }
            let now = Instant::now();
            Ok(Box::new(Talk { app, args, step: 0, since: now, was: "asleep", frames: 0, slow: 0.0, last: now, shot: false }))
        })).unwrap();
        return;
    }
    if args[2] == "hub" {
        let options = eframe::NativeOptions { renderer: eframe::Renderer::Glow, viewport: egui::ViewportBuilder::default().with_inner_size([1320.0, 860.0]), ..Default::default() };
        let lib = hub::library::Library::open(args[0].as_ref()).unwrap();
        eframe::run_native("twin_shot", options, Box::new(move |cc| {
            let mut app = hub::ui::HubApp::new(&cc.egui_ctx, lib);
            if std::env::var_os("TWIN_MODEL").is_some() { app.show_model() }
            Ok(Box::new(Window(app, 0, args[1].clone().into())))
        })).unwrap();
        return;
    }
    eframe::run_native("twin_shot", eframe::NativeOptions { renderer: eframe::Renderer::Glow, viewport: egui::ViewportBuilder::default().with_inner_size([320.0, 200.0]), ..Default::default() }, Box::new(|_| Ok(Box::new(App(args))))).unwrap();
}
