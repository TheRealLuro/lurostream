//! A recording session: which message is up, what mood it is, and saving each answer into the right groups.
use crate::audio::Recorder;
use crate::camera::{Film, Rolling};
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
    pub filmed: bool,
    pub item_id: String,
    pub turn: Turn,
    pub reaction: Reaction,
    pub mood: String,
    pub report: Report,
}

/// A silence this long means the answer is over.
pub const PAUSE: f32 = 2.0;
/// How much talking makes an answer. Less is a click or a cough.
const SPOKEN: f32 = 0.3;
/// When nobody talks, the take starts over after this long, so an answer never runs into the time limit because of it.
const QUIET_SECONDS: f32 = 20.0;
/// The next answer is recorded this long after a message came in.
const READING_SECONDS: f64 = 0.6;

/// Finds the talking in a running take, so nobody has to press a key.
#[derive(Default)]
struct Ear {
    floor: Option<f32>,
    first: Option<f32>,
    last: f32,
    spoken: f32,
    before: f32,
}

impl Ear {
    /// `loud` in dB, `at` in seconds since the take began. True once the owner has said something and then stopped.
    fn hear(&mut self, loud: f32, at: f32) -> bool {
        let dt = (at - self.before).clamp(0.0, 0.2);
        self.before = at;
        // Follows the room down at once and up only slowly, so a long story does not count as noise.
        let floor = self.floor.map_or(loud, |f| loud.min(f + 0.5 * dt)).clamp(-90.0, -44.0);
        self.floor = Some(floor);
        if loud > (floor + 12.0).clamp(-52.0, -32.0) {
            self.first.get_or_insert(at);
            self.last = at;
            self.spoken += dt;
        }
        if at - self.last < PAUSE {
            return false;
        }
        if self.spoken < SPOKEN {
            (self.first, self.spoken) = (None, 0.0);
        }
        self.first.is_some()
    }

    /// The part of the take with the talking in it, with a little room around it. None when nobody said anything.
    fn cut(&self, samples: Vec<f32>, rate: u32) -> Option<Vec<f32>> {
        let at = |seconds: f32| ((seconds.max(0.0) * rate as f32) as usize).min(samples.len());
        let (from, to) = (at(self.first? - 0.5), at(self.last + 0.7));
        (to > from).then(|| samples[from..to].to_vec())
    }
}

/// What the friend has to be told.
#[derive(Clone, Debug, PartialEq)]
pub enum Ask {
    Open,
    /// The item that was just saved.
    Answer(String),
    Again,
}

/// A talk with a friend in place of the fake chat.
pub struct Talk {
    /// Starts and ends the answers by itself.
    pub hands_free: bool,
    /// The friend is listening to the last answer, or writing.
    pub waiting: bool,
    asks: Vec<Ask>,
    ear: Ear,
    listen_at: Option<f64>,
}

pub struct Session {
    /// Set when the owner talks with a friend.
    pub talk: Option<Talk>,
    pub id: String,
    pub input: Box<dyn Input>,
    /// The camera, when the owner wants to be filmed.
    pub film: Option<Box<dyn Film>>,
    /// The outfit they are wearing. Filmed answers go into its group.
    pub outfit: Option<String>,
    pub scene: Scene,
    pub turn: Turn,
    /// Newest last.
    pub feed: VecDeque<ChatEvent>,
    pub last: Option<Saved>,
    pub saved_count: u32,
    /// Whether the camera was running when the answer began.
    began_on_film: bool,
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
            talk: None,
            id,
            input,
            film: None,
            outfit: None,
            began_on_film: false,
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

    /// A session where a friend asks and listens. Its messages come in through `says`.
    pub fn talk(id: String, input: Box<dyn Input>, planner: Planner, lib: &Library, hands_free: bool) -> Self {
        let mut s = Self::new(id, input, planner, lib);
        s.feed.clear();
        s.turn = Turn::new(Vec::new());
        s.talk = Some(Talk { hands_free, waiting: true, asks: vec![Ask::Open], ear: Ear::default(), listen_at: None });
        s
    }

    /// What the friend has to be told since the last call.
    pub fn asks(&mut self) -> Vec<Ask> {
        self.talk.as_mut().map(|t| std::mem::take(&mut t.asks)).unwrap_or_default()
    }

    /// The friend wrote something. It is the message to answer now.
    pub fn says(&mut self, user: String, text: String, mood: &str) {
        let Some(talk) = &mut self.talk else { return };
        (talk.waiting, talk.listen_at, talk.ear) = (false, None, Ear::default());
        let event = ChatEvent { user, text, reaction: Reaction::Talk };
        self.turn = Turn { mood: Some(mood.to_owned()).filter(|m| MOODS.contains(&m.as_str())).or(Some("chill".into())), ..Turn::new(vec![event.clone()]) };
        self.show(event);
    }

    /// What the friend understood. The name stays empty, because it is the owner.
    pub fn heard(&mut self, text: String) {
        self.show(ChatEvent { user: String::new(), text, reaction: Reaction::Talk });
    }

    fn wait_for(&mut self, ask: Ask) {
        let Some(talk) = &mut self.talk else { return };
        talk.asks.push(ask);
        talk.waiting = true;
        self.turn = Turn::new(Vec::new());
    }

    /// Asks for a new topic when the friend could not answer.
    pub fn reopen(&mut self) {
        if self.talk.as_ref().is_some_and(|t| t.waiting && t.asks.is_empty()) {
            self.wait_for(Ask::Open);
        }
    }

    /// Corrects how the last answer was said.
    pub fn relabel(&mut self, lib: &mut Library, mood: &str) -> Result<()> {
        let Some(last) = &mut self.last else { return Ok(()) };
        let item = lib.item(&last.item_id).context("the answer is gone")?;
        let mut groups = item.groups.clone();
        groups.retain(|g| *g != mood_group_id(&last.mood));
        groups.insert(0, mood_group_id(mood));
        lib.set_groups(&last.item_id, groups)?;
        last.mood = mood.to_owned();
        Ok(())
    }

    /// The mood for the message that is up.
    pub fn mood(&self) -> &str {
        self.turn.mood.as_deref().unwrap_or(&self.scene.mood)
    }

    fn on_film(&self) -> bool {
        self.film.as_ref().is_some_and(|f| f.rolling() == Rolling::Yes)
    }

    /// False while the camera is still opening, so no answer is missing from the video.
    pub fn is_ready(&self) -> bool {
        self.film.as_ref().is_none_or(|f| f.rolling() != Rolling::Starting)
    }

    fn begin(&mut self) {
        if self.is_ready() {
            self.began_on_film = self.on_film();
            if let Some(talk) = &mut self.talk {
                talk.ear = Ear::default();
            }
            self.input.begin_take();
        }
    }

    /// Stops the microphone and the camera, and finishes both files.
    pub fn stop(self) -> Result<()> {
        let film = self.film.map_or(Ok(()), |f| f.stop());
        self.input.stop().and(film)
    }

    pub fn is_answering(&self) -> bool {
        self.input.take_seconds().is_some()
    }

    /// Keeps the chat moving. `now` is in seconds.
    pub fn tick(&mut self, now: f64, lib: &mut Library) -> Result<()> {
        if let Some(talk) = &mut self.talk {
            if let Some(seconds) = self.input.take_seconds() {
                let over = talk.ear.hear(quality::db(self.input.level()), seconds);
                if (over && talk.hands_free) || seconds > TAKE_LIMIT_SECONDS {
                    self.finish(lib)?;
                } else if talk.hands_free && talk.ear.first.is_none() && seconds > QUIET_SECONDS {
                    self.input.end_take();
                    self.begin();
                }
            } else if talk.hands_free && !talk.waiting && self.turn.chosen.is_some() && now >= *talk.listen_at.get_or_insert(now + READING_SECONDS) {
                self.begin();
            }
            return Ok(());
        }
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
            self.begin();
        }
        Ok(())
    }

    /// Picks the message to answer and starts recording.
    pub fn choose(&mut self, index: usize) {
        if !self.is_answering() && self.is_ready() && index < self.turn.options.len() {
            self.turn.chosen = Some(index);
            self.begin();
        }
    }

    fn finish(&mut self, lib: &mut Library) -> Result<()> {
        let mut samples = self.input.end_take().context("nothing was being recorded")?;
        if let Some(talk) = &mut self.talk {
            let ear = std::mem::take(&mut talk.ear);
            talk.listen_at = None;
            if talk.hands_free {
                // Waiting in silence is no answer. The microphone listens again after a moment.
                samples = ear.cut(samples, self.input.sample_rate()).unwrap_or_default();
            }
        }
        let rate = self.input.sample_rate();
        if (samples.len() as f32) < SLIP_SECONDS * rate as f32 {
            let mood = self.turn.mood.take();
            self.turn = Turn { mood, ..Turn::new(std::mem::take(&mut self.turn.options)) };
            return Ok(());
        }
        let event = self.turn.event().context("no message was chosen")?.clone();
        let mood = self.mood().to_owned();
        let report = quality::check(&samples, rate);
        // Only counts as filmed when the camera ran from the first word to the last.
        let filmed = self.film.as_ref().filter(|_| self.began_on_film && self.on_film()).and_then(|f| f.file()).unwrap_or_default();
        let mut groups = vec![mood_group_id(&mood), event.reaction.group_id()];
        groups.extend(self.outfit.clone().filter(|_| !filmed.is_empty()));
        let item_id = lib.add_line(&samples, rate, LineInfo {
            groups,
            filmed: filmed.clone(),
            chat_user: event.user.clone(),
            chat_message: event.text.clone(),
            passed_over: self.turn.passed_over(),
            session: self.id.clone(),
            warnings: report.warnings.clone(),
            ..Default::default()
        })?;
        self.planner.set_answered(&event, true);
        self.last = Some(Saved { filmed: !filmed.is_empty(), item_id, turn: self.turn.clone(), reaction: event.reaction, mood, report });
        self.saved_count += 1;
        if self.talk.is_some() {
            let id = self.last.as_ref().map(|l| l.item_id.clone()).unwrap_or_default();
            self.wait_for(Ask::Answer(id));
            return Ok(());
        }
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
            if let Some(talk) = &mut self.talk {
                talk.listen_at = None;
            }
            return Ok(());
        }
        if let Some(last) = self.last.take() {
            lib.set_status(&last.item_id, Status::Rejected)?;
            if self.talk.is_some() {
                // The friend asks the same thing again, so it leaves the screen until then.
                while self.feed.back().is_some_and(|e| last.turn.event() != Some(e)) {
                    self.feed.pop_back();
                }
                self.feed.pop_back();
                self.saved_count = self.saved_count.saturating_sub(1);
                self.wait_for(Ask::Again);
                return Ok(());
            }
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
        if self.talk.as_ref().is_some_and(|t| !t.waiting) {
            self.input.end_take();
            self.wait_for(Ask::Open);
        } else if self.talk.is_none() && !self.is_answering() {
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
