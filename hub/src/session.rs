//! A recording session: which message is up, what mood it is, and saving each answer into the right groups.
use crate::audio::Recorder;
use crate::chat::{ChatEvent, Planner, Scene, Turn};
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
    pub turn: Turn,
    pub reaction: Reaction,
    pub mood: String,
    pub report: Report,
}

pub struct Session {
    pub id: String,
    pub input: Box<dyn Input>,
    pub scene: Scene,
    pub turn: Turn,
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
        let turn = planner.next_turn(lib);
        let feed = (0..6).map(|_| planner.next_event(lib)).chain(turn.options.clone()).collect();
        Self {
            id,
            input,
            scene,
            turn,
            feed,
            last: None,
            saved_count: 0,
            planner,
            answers_in_scene: 0,
            next_message_at: 0.0,
        }
    }

    /// The mood for the message that is up.
    pub fn mood(&self) -> &str {
        self.turn.mood.as_deref().unwrap_or(&self.scene.mood)
    }

    /// Stops the microphone and finishes the file.
    pub fn stop(self) -> Result<()> {
        self.input.stop()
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
            let event = self.planner.next_event(lib);
            self.show(event);
        }
        if self.input.take_seconds().is_some_and(|s| s > TAKE_LIMIT_SECONDS) {
            self.finish(lib)?;
        }
        Ok(())
    }

    fn show(&mut self, event: ChatEvent) {
        self.feed.push_back(event);
        while self.feed.len() > FEED_LENGTH {
            self.feed.pop_front();
        }
    }

    fn next_turn(&mut self, lib: &Library) {
        self.turn = self.planner.next_turn(lib);
        for event in self.turn.options.clone() {
            self.show(event);
        }
    }

    /// Starts an answer, or finishes and saves the running one. Nothing happens until a message is chosen.
    pub fn toggle(&mut self, lib: &mut Library) -> Result<()> {
        if self.is_answering() {
            return self.finish(lib);
        }
        if self.turn.chosen.is_some() {
            self.input.begin_take();
        }
        Ok(())
    }

    /// Picks the message to answer and starts recording.
    pub fn choose(&mut self, index: usize) {
        if !self.is_answering() && index < self.turn.options.len() {
            self.turn.chosen = Some(index);
            self.input.begin_take();
        }
    }

    fn finish(&mut self, lib: &mut Library) -> Result<()> {
        let samples = self.input.end_take().context("nothing was being recorded")?;
        let rate = self.input.sample_rate();
        if (samples.len() as f32) < SLIP_SECONDS * rate as f32 {
            let mood = self.turn.mood.take();
            self.turn = Turn { mood, ..Turn::new(std::mem::take(&mut self.turn.options)) };
            return Ok(());
        }
        let event = self.turn.event().context("no message was chosen")?.clone();
        let mood = self.mood().to_owned();
        let report = quality::check(&samples, rate);
        let groups = vec![mood_group_id(&mood), event.reaction.group_id()];
        let item_id = lib.add_line(&samples, rate, LineInfo {
            groups,
            chat_user: event.user.clone(),
            chat_message: event.text.clone(),
            passed_over: self.turn.passed_over(),
            session: self.id.clone(),
            warnings: report.warnings.clone(),
        })?;
        self.planner.set_answered(&event, true);
        self.last = Some(Saved { item_id, turn: self.turn.clone(), reaction: event.reaction, mood, report });
        self.saved_count += 1;
        self.answers_in_scene += u32::from(self.turn.mood.is_none());
        if self.answers_in_scene >= ANSWERS_PER_SCENE {
            self.new_scene(lib);
        }
        self.next_turn(lib);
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
            if let Some(event) = last.turn.event() {
                self.planner.set_answered(event, false);
            }
            self.turn = last.turn;
            self.set_mood(&last.mood);
            self.saved_count = self.saved_count.saturating_sub(1);
        }
        Ok(())
    }

    pub fn skip(&mut self, lib: &Library) {
        if !self.is_answering() {
            self.next_turn(lib);
        }
    }

    pub fn new_scene(&mut self, lib: &Library) {
        self.scene = self.planner.next_scene(lib, Some(&self.scene.mood));
        self.answers_in_scene = 0;
    }

    pub fn set_mood(&mut self, mood: &str) {
        if let Some(own) = &mut self.turn.mood {
            *own = mood.to_owned();
        } else if self.scene.mood != mood {
            self.scene = self.planner.scene_for(mood);
            self.answers_in_scene = 0;
        }
    }
}
