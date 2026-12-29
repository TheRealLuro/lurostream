//! Loads, saves and counts everything in the data folder. Files on disk are the only source of truth.
use crate::model::*;
use anyhow::{Context, Result, bail};
use serde::{Serialize, de::DeserializeOwned};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fs;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

/// One line in this many, per mood, is kept aside for testing.
const HELD_OUT_EVERY: usize = 11;

pub struct Library {
    dir: PathBuf,
    groups: Vec<Group>,
    items: BTreeMap<String, Item>,
    problems: Vec<String>,
}

/// What is known about a spoken line when it is saved.
#[derive(Clone, Debug, Default)]
pub struct LineInfo {
    pub groups: Vec<String>,
    pub chat_user: String,
    pub chat_message: String,
    pub passed_over: Vec<String>,
    pub session: String,
    pub filmed: String,
    pub warnings: Vec<String>,
    pub needs_review: bool,
    pub live_session: bool,
    pub clip_offset_ms: Option<[u64; 2]>,
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Counts {
    pub lines: u32,
    pub seconds: f32,
    /// Seconds of talking that are on video.
    pub filmed: f32,
    pub photos: u32,
    pub videos: u32,
    pub rejected: u32,
}

#[derive(Debug, Default)]
pub struct ImportReport {
    pub added: Vec<String>,
    /// Already in the library. They are still put in the chosen groups.
    pub duplicates: usize,
    pub failed: Vec<String>,
}

impl Library {
    pub fn open(dir: &Path) -> Result<Self> {
        for sub in ["groups", "lines", "photos", "videos", "sessions", "thumbs"] {
            let path = dir.join(sub);
            fs::create_dir_all(&path).with_context(|| format!("cannot create {}", path.display()))?;
        }
        let mut lib = Self {
            dir: dir.to_owned(),
            groups: Vec::new(),
            items: BTreeMap::new(),
            problems: Vec::new(),
        };
        lib.groups = read_folder(&dir.join("groups"), &mut lib.problems)?;
        for kind in [MediaKind::Line, MediaKind::Photo, MediaKind::Video] {
            let found: Vec<Item> = read_folder(&dir.join(kind.folder()), &mut lib.problems)?;
            for item in found {
                if !lib.path_of(&item).exists() {
                    lib.problems.push(format!("{} is missing its file {}", item.id, item.file));
                }
                lib.items.insert(item.id.clone(), item);
            }
        }
        // Only a brand new library gets every starter group, so removed ones do not come back. Moods and message types
        // are fixed, so one that is missing is always added.
        if lib.problems.is_empty() {
            let new = lib.groups.is_empty();
            for group in starter_groups() {
                let fixed = matches!(group.kind, GroupKind::Voice | GroupKind::Reaction);
                if new || (fixed && lib.group(&group.id).is_none()) {
                    lib.save_group(&group)?;
                    lib.groups.push(group);
                }
            }
            lib.retire_moods()?;
        }
        lib.sort_groups();
        Ok(lib)
    }

    /// Moods the owner does not use any more. One with answers stays, so they are not lost, but asks for nothing.
    fn retire_moods(&mut self) -> Result<()> {
        let old = |g: &&Group| g.kind == GroupKind::Voice && !MOODS.iter().any(|m| mood_group_id(m) == g.id);
        for group in self.groups.iter().filter(old).cloned().collect::<Vec<_>>() {
            if !self.items.values().any(|i| i.groups.contains(&group.id)) {
                fs::remove_file(self.dir.join("groups").join(format!("{}.json", group.id)))?;
                self.groups.retain(|g| g.id != group.id);
            } else if group.targets != Targets::default() {
                self.update_group(Group { targets: Targets::default(), notes: "Not used for your voice any more.".into(), ..group })?;
            }
        }
        Ok(())
    }

    pub fn dir(&self) -> &Path {
        &self.dir
    }

    /// Reloads all items and groups from disk after an external worker (like live_ingest) updates metadata.
    pub fn reload(&mut self) -> Result<()> {
        *self = Self::open(&self.dir)?;
        Ok(())
    }

    pub fn problems(&self) -> &[String] {
        &self.problems
    }

    // ---- groups ----

    pub fn groups(&self) -> &[Group] {
        &self.groups
    }

    pub fn group(&self, id: &str) -> Option<&Group> {
        self.groups.iter().find(|g| g.id == id)
    }

    pub fn add_group(&mut self, kind: GroupKind, name: &str, targets: Targets) -> Result<String> {
        if name.trim().is_empty() {
            bail!("The group needs a name");
        }
        let mut group = Group::new(kind, name, targets);
        let base = group.id.clone();
        let mut n = 2;
        while self.group(&group.id).is_some() {
            group.id = format!("{base}-{n}");
            n += 1;
        }
        self.save_group(&group)?;
        let id = group.id.clone();
        self.groups.push(group);
        self.sort_groups();
        Ok(id)
    }

    /// Changes the name, targets or notes. The id stays the same, so items keep their group.
    pub fn update_group(&mut self, group: Group) -> Result<()> {
        if group.name.trim().is_empty() {
            bail!("The group needs a name");
        }
        self.save_group(&group)?;
        let slot = self.groups.iter_mut().find(|g| g.id == group.id).context("unknown group")?;
        *slot = group;
        self.sort_groups();
        Ok(())
    }

    /// Only for empty groups, so nothing can be lost.
    pub fn remove_group(&mut self, id: &str) -> Result<()> {
        if !self.items_in(id).is_empty() {
            bail!("Only an empty group can be removed");
        }
        fs::remove_file(self.dir.join("groups").join(format!("{id}.json")))?;
        self.groups.retain(|g| g.id != id);
        Ok(())
    }

    fn save_group(&self, group: &Group) -> Result<()> {
        write_json(&self.dir.join("groups").join(format!("{}.json", group.id)), group)
    }

    /// Starter moods and reactions keep their set order; everything else is by name.
    fn sort_groups(&mut self) {
        let order: Vec<String> = starter_groups().into_iter().map(|g| g.id).collect();
        self.groups.sort_by_cached_key(|g| {
            let place = order.iter().position(|id| *id == g.id).unwrap_or(usize::MAX);
            (g.kind, place, g.name.to_lowercase())
        });
    }

    // ---- items ----

    pub fn item(&self, id: &str) -> Option<&Item> {
        self.items.get(id)
    }

    pub fn items(&self) -> impl Iterator<Item = &Item> {
        self.items.values()
    }

    /// Oldest first, rejected ones included.
    pub fn items_in(&self, group_id: &str) -> Vec<&Item> {
        self.items.values().filter(|i| i.groups.iter().any(|g| g == group_id)).collect()
    }

    /// Items whose groups are all gone or were all unticked.
    pub fn ungrouped(&self) -> Vec<&Item> {
        self.items.values().filter(|i| !i.groups.iter().any(|g| self.group(g).is_some())).collect()
    }

    pub fn path_of(&self, item: &Item) -> PathBuf {
        self.dir.join(item.kind.folder()).join(&item.file)
    }

    pub fn add_line(&mut self, samples: &[f32], sample_rate: u32, info: LineInfo) -> Result<String> {
        if samples.is_empty() {
            bail!("The recording is empty");
        }
        let id = self.new_id();
        let file = format!("{id}.wav");
        let path = self.dir.join("lines").join(&file);
        write_wav(&path, samples, sample_rate)?;
        let item = Item {
            id: id.clone(),
            kind: MediaKind::Line,
            file,
            added: now(),
            status: Status::Kept,
            sha256: hash_file(&path)?,
            original_name: String::new(),
            line: Some(LineDetails {
                seconds: samples.len() as f32 / sample_rate as f32,
                sample_rate,
                chat_user: info.chat_user,
                chat_message: info.chat_message,
                passed_over: info.passed_over,
                held_out: self.next_is_held_out(&info.groups),
                session: info.session,
                filmed: info.filmed,
                warnings: info.warnings,
                needs_review: info.needs_review,
                live_session: info.live_session,
                clip_offset_ms: info.clip_offset_ms,
                ..Default::default()
            }),
            groups: info.groups,
        };
        self.save_item(&item)?;
        self.items.insert(id.clone(), item);
        Ok(id)
    }

    /// Copies files in. The originals are never touched.
    pub fn import_files(&mut self, paths: &[PathBuf], groups: &[String]) -> ImportReport {
        let mut report = ImportReport::default();
        for path in paths {
            if let Err(e) = self.import_one(path, groups, &mut report) {
                let name = path.file_name().unwrap_or(path.as_os_str()).to_string_lossy();
                report.failed.push(format!("{name}: {e:#}"));
            }
        }
        report
    }

    fn import_one(&mut self, path: &Path, groups: &[String], report: &mut ImportReport) -> Result<()> {
        let ext = path.extension().unwrap_or_default().to_string_lossy().to_ascii_lowercase();
        let kind = MediaKind::from_extension(&ext).context("this file type is not supported")?;
        let sha256 = hash_file(path)?;
        if let Some(found) = self.items.values().find(|i| i.sha256 == sha256) {
            let (id, mut all) = (found.id.clone(), found.groups.clone());
            all.extend(groups.iter().cloned());
            self.set_groups(&id, all)?;
            report.duplicates += 1;
            return Ok(());
        }
        let line = match kind {
            MediaKind::Line => {
                let spec = hound::WavReader::open(path).context("not a readable WAV file")?;
                Some(LineDetails {
                    seconds: spec.duration() as f32 / spec.spec().sample_rate as f32,
                    sample_rate: spec.spec().sample_rate,
                    held_out: self.next_is_held_out(groups),
                    session: "imported".into(),
                    ..Default::default()
                })
            }
            _ => None,
        };
        let id = self.new_id();
        let file = format!("{id}.{ext}");
        fs::copy(path, self.dir.join(kind.folder()).join(&file)).context("could not copy it")?;
        let item = Item {
            id: id.clone(),
            kind,
            file,
            added: now(),
            groups: unique(groups.to_vec()),
            status: Status::Kept,
            sha256,
            original_name: path.file_name().unwrap_or_default().to_string_lossy().into_owned(),
            line,
        };
        self.save_item(&item)?;
        self.items.insert(id.clone(), item);
        report.added.push(id);
        Ok(())
    }

    pub fn set_groups(&mut self, id: &str, groups: Vec<String>) -> Result<()> {
        self.change(id, |item| item.groups = unique(groups))
    }

    pub fn set_status(&mut self, id: &str, status: Status) -> Result<()> {
        self.change(id, |item| {
            item.status = status;
            if let Some(line) = &mut item.line {
                line.needs_review = false;
            }
        })
    }

    pub fn set_text(&mut self, id: &str, text: &str, checked: bool) -> Result<()> {
        self.change(id, |item| {
            if let Some(line) = &mut item.line {
                line.text = text.trim().to_owned();
                line.text_checked = checked;
                if checked {
                    line.needs_review = false;
                }
            }
        })
    }

    /// Marks an auto-collected live clip as reviewed without changing its text.
    pub fn mark_reviewed(&mut self, id: &str) -> Result<()> {
        self.change(id, |item| {
            if let Some(line) = &mut item.line {
                line.needs_review = false;
            }
        })
    }

    /// The owner listened to a line with warnings and is happy with it.
    pub fn keep_despite_warnings(&mut self, id: &str) -> Result<()> {
        self.change(id, |item| {
            if let Some(line) = &mut item.line {
                line.sound_ok = true;
                line.needs_review = false;
            }
        })
    }

    /// Saves the changed copy first, so a failed write leaves memory and disk agreeing.
    fn change(&mut self, id: &str, edit: impl FnOnce(&mut Item)) -> Result<()> {
        let mut item = self.items.get(id).context("unknown item")?.clone();
        edit(&mut item);
        self.save_item(&item)?;
        self.items.insert(id.to_owned(), item);
        Ok(())
    }

    fn save_item(&self, item: &Item) -> Result<()> {
        write_json(&self.dir.join(item.kind.folder()).join(format!("{}.json", item.id)), item)
    }

    fn next_is_held_out(&self, groups: &[String]) -> bool {
        let Some(mood) = groups.iter().find(|g| g.starts_with("voice-")) else { return false };
        let lines = self.items_in(mood).iter().filter(|i| i.kind == MediaKind::Line).count();
        lines % HELD_OUT_EVERY == HELD_OUT_EVERY - 1
    }

    fn new_id(&self) -> String {
        let stamp = chrono::Local::now().format("%Y%m%d-%H%M%S");
        (1..).map(|n| format!("{stamp}-{n:03}")).find(|id| !self.items.contains_key(id)).unwrap()
    }

    // ---- counting ----

    pub fn counts(&self, group_id: &str) -> Counts {
        let mut c = Counts::default();
        for item in self.items.values().filter(|i| i.groups.iter().any(|g| g == group_id)) {
            if item.status == Status::Rejected {
                c.rejected += 1;
                continue;
            }
            match item.kind {
                MediaKind::Photo => c.photos += 1,
                MediaKind::Video => c.videos += 1,
                MediaKind::Line => {
                    c.lines += 1;
                    let (seconds, filmed) = item.line.as_ref().map_or((0.0, false), |l| (l.seconds, !l.filmed.is_empty()));
                    c.seconds += seconds;
                    c.filmed += if filmed { seconds } else { 0.0 };
                }
            }
        }
        c
    }

    /// 0 to 1, averaged over the targets that are set. None when the group has no target.
    pub fn progress(&self, group_id: &str) -> Option<f32> {
        let Group { targets, kind, .. } = *self.group(group_id)?;
        let c = self.counts(group_id);
        let seconds = if kind == GroupKind::Outfit { c.filmed } else { c.seconds };
        let parts: Vec<f32> = [
            (c.lines as f32, targets.lines as f32),
            (seconds / 60.0, targets.minutes),
            (c.photos as f32, targets.photos as f32),
            (c.videos as f32, targets.videos as f32),
        ]
        .into_iter()
        .filter(|(_, want)| *want > 0.0)
        .map(|(have, want)| (have / want).min(1.0))
        .collect();
        (!parts.is_empty()).then(|| parts.iter().sum::<f32>() / parts.len() as f32)
    }
}

fn now() -> String {
    chrono::Local::now().to_rfc3339_opts(chrono::SecondsFormat::Secs, false)
}

fn unique(groups: Vec<String>) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    for g in groups {
        if !out.contains(&g) {
            out.push(g);
        }
    }
    out
}

fn read_folder<T: DeserializeOwned>(dir: &Path, problems: &mut Vec<String>) -> Result<Vec<T>> {
    let mut paths: Vec<PathBuf> = fs::read_dir(dir)?
        .filter_map(|e| Some(e.ok()?.path()))
        .filter(|p| p.extension().is_some_and(|e| e == "json"))
        .collect();
    paths.sort();
    let mut out = Vec::new();
    for path in paths {
        let parsed = fs::read(&path)
            .map_err(anyhow::Error::from)
            .and_then(|bytes| Ok(serde_json::from_slice(&bytes)?));
        match parsed {
            Ok(value) => out.push(value),
            Err(e) => problems.push(format!("Could not read {}: {e}", path.display())),
        }
    }
    Ok(out)
}

/// Writes to a temporary file and renames it, so a crash cannot leave half a file.
pub fn write_json<T: Serialize>(path: &Path, value: &T) -> Result<()> {
    let tmp = path.with_extension("json.tmp");
    let mut f = fs::File::create(&tmp).with_context(|| format!("cannot write {}", tmp.display()))?;
    f.write_all(&serde_json::to_vec_pretty(value)?)?;
    f.sync_all()?;
    drop(f);
    fs::rename(&tmp, path).with_context(|| format!("cannot write {}", path.display()))
}

pub fn wav_spec(sample_rate: u32) -> hound::WavSpec {
    hound::WavSpec {
        channels: 1,
        sample_rate,
        bits_per_sample: 24,
        sample_format: hound::SampleFormat::Int,
    }
}

pub fn to_24_bit(sample: f32) -> i32 {
    (sample.clamp(-1.0, 1.0) * 8_388_607.0) as i32
}

pub fn write_wav(path: &Path, samples: &[f32], sample_rate: u32) -> Result<()> {
    let mut w = hound::WavWriter::create(path, wav_spec(sample_rate))?;
    for s in samples {
        w.write_sample(to_24_bit(*s))?;
    }
    Ok(w.finalize()?)
}

fn hash_file(path: &Path) -> Result<String> {
    let mut f = fs::File::open(path).context("could not open it")?;
    let mut hasher = Sha256::new();
    let mut buf = vec![0u8; 1 << 20];
    loop {
        let n = f.read(&mut buf)?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
    }
    Ok(hasher.finalize().iter().map(|b| format!("{b:02x}")).collect())
}
