//! Small preview pictures, made in the background and kept in data/thumbs.
use crate::model::{Item, MediaKind};
use anyhow::{Context, Result, bail};
use image::{DynamicImage, ImageDecoder, ImageReader};
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::mpsc::{Receiver, Sender, channel};

pub const SIZE: u32 = 320;

pub enum Thumb {
    Loading,
    Ready(egui::TextureHandle),
    Failed(String),
}

struct Job {
    id: String,
    source: PathBuf,
    kind: MediaKind,
}

pub struct Thumbs {
    jobs: Sender<Job>,
    done: Receiver<(String, Result<egui::ColorImage>)>,
    cache: HashMap<String, Thumb>,
}

impl Thumbs {
    pub fn new(ctx: egui::Context, folder: PathBuf) -> Self {
        let (jobs, job_rx) = channel::<Job>();
        let (done_tx, done) = channel();
        std::thread::spawn(move || {
            for job in job_rx {
                let picture = make(&job.source, job.kind, &folder.join(format!("{}.jpg", job.id)));
                if done_tx.send((job.id, picture)).is_err() {
                    return;
                }
                ctx.request_repaint();
            }
        });
        Self { jobs, done, cache: HashMap::new() }
    }

    pub fn get(&mut self, ctx: &egui::Context, item: &Item, source: PathBuf) -> &Thumb {
        while let Ok((id, picture)) = self.done.try_recv() {
            let thumb = match picture {
                Ok(p) => Thumb::Ready(ctx.load_texture(&id, p, egui::TextureOptions::LINEAR)),
                Err(e) => Thumb::Failed(format!("{e:#}")),
            };
            self.cache.insert(id, thumb);
        }
        self.cache.entry(item.id.clone()).or_insert_with(|| {
            let _ = self.jobs.send(Job { id: item.id.clone(), source, kind: item.kind });
            Thumb::Loading
        })
    }
}

fn make(source: &Path, kind: MediaKind, thumb: &Path) -> Result<egui::ColorImage> {
    if !thumb.exists() {
        let ext = source.extension().unwrap_or_default().to_string_lossy().to_lowercase();
        if kind == MediaKind::Video {
            // Half a second in skips black first frames; very short clips fall back to the start.
            if ffmpeg(source, thumb, "0.5").is_err() || !thumb.exists() {
                ffmpeg(source, thumb, "0")?;
            }
        } else if ext == "heic" || ext == "heif" {
            ffmpeg(source, thumb, "0")?;
        } else {
            open_upright(source)?.thumbnail(SIZE, SIZE).to_rgb8().save(thumb)?;
        }
    }
    let picture = ImageReader::open(thumb)?.with_guessed_format()?.decode()?.to_rgba8();
    let size = [picture.width() as usize, picture.height() as usize];
    Ok(egui::ColorImage::from_rgba_unmultiplied(size, picture.as_raw()))
}

/// Phones store photos sideways with a note about which way is up.
fn open_upright(source: &Path) -> Result<DynamicImage> {
    let mut decoder = ImageReader::open(source)?.with_guessed_format()?.into_decoder()?;
    let orientation = decoder.orientation()?;
    let mut picture = DynamicImage::from_decoder(decoder)?;
    picture.apply_orientation(orientation);
    Ok(picture)
}

fn ffmpeg(source: &Path, thumb: &Path, at: &str) -> Result<()> {
    let mut cmd = Command::new("ffmpeg");
    cmd.args(["-v", "error", "-nostdin", "-y", "-ss", at, "-i"]).arg(source);
    cmd.args(["-frames:v", "1", "-vf", &format!("scale={SIZE}:{SIZE}:force_original_aspect_ratio=decrease")]);
    cmd.arg(thumb);
    hide_console(&mut cmd);
    let out = cmd.output().context("ffmpeg is needed for this preview and was not found")?;
    if !out.status.success() {
        bail!("{}", String::from_utf8_lossy(&out.stderr).lines().last().unwrap_or("ffmpeg failed").to_owned());
    }
    Ok(())
}

/// Stops a black console window flashing up.
pub fn hide_console(cmd: &mut Command) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    #[cfg(not(windows))]
    let _ = cmd;
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_video_gets_a_preview_even_when_it_is_very_short() {
        let dir = tempfile::tempdir().unwrap();
        for (name, seconds) in [("long.mp4", "2"), ("short.mp4", "0.2")] {
            let video = dir.path().join(name);
            let made = Command::new("ffmpeg")
                .args(["-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30", "-t", seconds, "-pix_fmt", "yuv420p"])
                .arg(&video).status().unwrap();
            assert!(made.success());
            let picture = make(&video, MediaKind::Video, &dir.path().join(format!("{name}.jpg"))).unwrap();
            assert_eq!(picture.resolution(), [320, 180], "{name}");
        }
    }

    #[test]
    fn a_sideways_phone_photo_is_turned_upright() {
        let dir = tempfile::tempdir().unwrap();
        let plain = dir.path().join("plain.jpg");
        image::RgbImage::new(400, 200).save(&plain).unwrap();
        let jpeg = std::fs::read(&plain).unwrap();
        // A minimal EXIF block that says "rotate 90 degrees", placed right after the start marker.
        let tiff = [b"MM\0\x2a\0\0\0\x08\0\x01\x01\x12\0\x03\0\0\0\x01\0\x06\0\0\0\0\0\0".as_slice()].concat();
        let body = [b"Exif\0\0".as_slice(), &tiff].concat();
        let mut turned = jpeg[..2].to_vec();
        turned.extend([0xFF, 0xE1]);
        turned.extend(((body.len() + 2) as u16).to_be_bytes());
        turned.extend(&body);
        turned.extend(&jpeg[2..]);
        let phone = dir.path().join("phone.jpg");
        std::fs::write(&phone, turned).unwrap();
        let picture = make(&phone, MediaKind::Photo, &dir.path().join("t.jpg")).unwrap();
        assert_eq!(picture.resolution(), [160, 320]);
    }

    #[test]
    fn a_broken_photo_gives_a_reason() {
        let dir = tempfile::tempdir().unwrap();
        let bad = dir.path().join("bad.jpg");
        std::fs::write(&bad, "not a photo").unwrap();
        assert!(make(&bad, MediaKind::Photo, &dir.path().join("t.jpg")).is_err());
    }
}
