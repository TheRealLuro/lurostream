//! A recording session: which message is up, what mood it is, and saving each answer into the right groups.
use crate::audio::Recorder;
use crate::chat::{ChatEvent, Planner, Scene};
use crate::library::{Library, LineInfo};
use crate::model::*;
use crate::quality::{self, Report};
use anyhow::{Context, Result};
use std::collections::VecDeque;

const ANSWERS_PER_SCENE: u32 = 6;
const FEED_LENGTH: usize = 40;
const SECONDS_BETWEEN_MESSAGES: f64 = 2.5;
/// Anything shorter is a slip of the finger.
const SLIP_SECONDS: f32 = 0.7;
/// A forgotten take is ended here.
pub const TAKE_LIMIT_SECONDS: f32 = 90.0;

/// Where sound comes from. The microphone in the app, made-up sound in tests.
pub trait Input {
    fn sample_rate(&self) -> u32;
    fn level(&self) -> f32;
    fn seconds(&self) -> f32;
    fn error(&self) -> Option<String>;
    fn begin_take(&self);
    fn end_take(&self) -> Option<Vec<f32>>;
    fn take_seconds(&self) -> Option<f32>;
    fn stop(self: Box<Self>) -> Result<()>;
}

impl Input for Recorder {
    fn sample_rate(&self) -> u32 {
        self.sample_rate
    }
    fn level(&self) -> f32 {
        Recorder::level(self)
    }
    fn seconds(&self) -> f32 {
        Recorder::seconds(self)
    }
    fn error(&self) -> Option<String> {
        Recorder::error(self)
    }
    fn begin_take(&self) {
        Recorder::begin_take(self)
    }
    fn end_take(&self) -> Option<Vec<f32>> {
        Recorder::end_take(self)
    }
    fn take_seconds(&self) -> Option<f32> {
        Recorder::take_seconds(self)
    }
    fn stop(self: Box<Self>) -> Result<()> {
        Recorder::stop(*self)
    }
}

#[derive(Clone, Debug)]
pub struct Saved {
    pub item_id: String,
    pub event: ChatEvent,
    pub mood: String,
    pub report: Report,
}

pub struct Session {
    pub id: String,
    pub input: Box<dyn Input>,
    pub scene: Scene,
    pub up_next: ChatEvent,
    /// Newest last.
    pub feed: VecDeque<ChatEvent>,
    pub last: Option<Saved>,
    pub saved_count: u32,
    planner: Planner,
    answers_in_scene: u32,
    next_message_at: f64,
}

impl Session {
    pub fn new(id: String, input: Box<dyn Input>, mut planner: Planner, lib: &Library) -> Self {
        let scene = planner.next_scene(lib, None);
        let up_next = planner.next_event(lib);
        let feed = (0..6).map(|_| planner.next_event(lib)).collect();
        Self {
            id,
            input,
            scene,
            up_next,
            feed,
            last: None,
            saved_count: 0,
            planner,
            answers_in_scene: 0,
            next_message_at: 0.0,
        }
    }

    pub fn is_answering(&self) -> bool {
        self.input.take_seconds().is_some()
    }

    /// Keeps the chat moving. `now` is in seconds.
    pub fn tick(&mut self, now: f64, lib: &mut Library) -> Result<()> {
        if self.next_message_at == 0.0 {
            self.next_message_at = now + SECONDS_BETWEEN_MESSAGES;
        }
        if now >= self.next_message_at {
            self.next_message_at = now + SECONDS_BETWEEN_MESSAGES;
            self.feed.push_back(self.planner.next_event(lib));
            while self.feed.len() > FEED_LENGTH {
                self.feed.pop_front();
            }
        }
        if self.input.take_seconds().is_some_and(|s| s > TAKE_LIMIT_SECONDS) {
            self.finish(lib)?;
        }
        Ok(())
    }

    /// Starts an answer, or finishes and saves the running one.
    pub fn toggle(&mut self, lib: &mut Library) -> Result<()> {
        if self.is_answering() {
            self.finish(lib)
        } else {
            self.input.begin_take();
            Ok(())
        }
    }

    fn finish(&mut self, lib: &mut Library) -> Result<()> {
        let samples = self.input.end_take().context("nothing was being recorded")?;
        let rate = self.input.sample_rate();
        if (samples.len() as f32) < SLIP_SECONDS * rate as f32 {
            return Ok(());
        }
        let mood = self.scene.mood.clone();
        let report = quality::check(&samples, rate, mood == "whisper");
        let item_id = lib.add_line(&samples, rate, LineInfo {
            groups: vec![mood_group_id(&mood), self.up_next.reaction.group_id()],
            chat_user: self.up_next.user.clone(),
            chat_message: self.up_next.text.clone(),
            session: self.id.clone(),
            warnings: report.warnings.clone(),
        })?;
        self.last = Some(Saved { item_id, event: self.up_next.clone(), mood, report });
        self.saved_count += 1;
        self.answers_in_scene += 1;
        if self.answers_in_scene >= ANSWERS_PER_SCENE {
            self.new_scene(lib);
        }
        self.up_next = self.planner.next_event(lib);
        Ok(())
    }

    /// Rejects the last answer and puts its message and mood back up.
    pub fn redo(&mut self, lib: &mut Library) -> Result<()> {
        if self.is_answering() {
            // Drop the running take; the message stays up.
            self.input.end_take();
            return Ok(());
        }
        if let Some(last) = self.last.take() {
            lib.set_status(&last.item_id, Status::Rejected)?;
            self.up_next = last.event;
            if self.scene.mood != last.mood {
                self.scene = self.planner.scene_for(&last.mood);
            }
            self.saved_count = self.saved_count.saturating_sub(1);
        }
        Ok(())
    }

    pub fn skip(&mut self, lib: &Library) {
        if !self.is_answering() {
            self.up_next = self.planner.next_event(lib);
        }
    }

    /// Answers a message picked from the feed.
    pub fn pick(&mut self, index: usize) {
        if !self.is_answering()
            && let Some(event) = self.feed.remove(index)
        {
            self.up_next = event;
        }
    }

    pub fn new_scene(&mut self, lib: &Library) {
        self.scene = self.planner.next_scene(lib, Some(&self.scene.mood));
        self.answers_in_scene = 0;
    }

    pub fn set_mood(&mut self, mood: &str) {
        if self.scene.mood != mood {
            self.scene = self.planner.scene_for(mood);
            self.answers_in_scene = 0;
        }
    }
}
