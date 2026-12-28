//! The fake live chat, and the planner that decides what is still needed.
use crate::library::Library;
use crate::model::*;
use anyhow::{Result, bail};
use std::collections::{HashMap, HashSet};

/// Kinds of message that were added later, so an older chat file of the owner has none.
const LATER: [Reaction; 1] = [Reaction::Tease];

pub const BUNDLED: &str = include_str!("../assets/chat.txt");

#[derive(Clone, Debug, Default)]
pub struct ChatBank {
    pub names: Vec<String>,
    pub messages: HashMap<Reaction, Vec<String>>,
    pub scenes: HashMap<String, Vec<String>>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct ChatEvent {
    /// Empty when the game did it by itself.
    pub user: String,
    pub text: String,
    pub reaction: Reaction,
}

/// What is waiting for an answer: one message, or a few to choose from.
#[derive(Clone, Debug, PartialEq)]
pub struct Turn {
    pub options: Vec<ChatEvent>,
    pub chosen: Option<usize>,
    /// Set when the event calls for its own mood, whatever the situation is.
    pub mood: Option<String>,
}

impl Turn {
    pub fn new(options: Vec<ChatEvent>) -> Self {
        let chosen = (options.len() == 1).then_some(0);
        Self { options, chosen, mood: None }
    }

    /// The message being answered, once it is clear which.
    pub fn event(&self) -> Option<&ChatEvent> {
        self.options.get(self.chosen?)
    }

    pub fn passed_over(&self) -> Vec<String> {
        self.options.iter().enumerate().filter(|(i, _)| Some(*i) != self.chosen).map(|(_, e)| e.text.clone()).collect()
    }
}

/// Messages to choose from. Gifts and game moments always get a reaction, so there is nothing to choose.
const CHOICES: usize = 3;

#[derive(Clone, Debug, PartialEq)]
pub struct Scene {
    pub mood: String,
    pub situation: String,
}

impl ChatBank {
    pub fn parse(text: &str) -> Result<Self> {
        let mut bank = Self::default();
        let mut heading = String::new();
        for (n, line) in text.lines().map(str::trim).enumerate() {
            if line.is_empty() || line.starts_with('#') {
                continue;
            }
            if let Some(h) = line.strip_prefix('[').and_then(|l| l.strip_suffix(']')) {
                heading = h.trim().to_lowercase();
                continue;
            }
            let list = match heading.as_str() {
                "names" => &mut bank.names,
                "normal" => bank.messages.entry(Reaction::Normal).or_default(),
                "opinion" => bank.messages.entry(Reaction::Opinion).or_default(),
                "gift" => bank.messages.entry(Reaction::Gift).or_default(),
                "game bad" => bank.messages.entry(Reaction::GameBad).or_default(),
                "game good" => bank.messages.entry(Reaction::GameGood).or_default(),
                "tease" => bank.messages.entry(Reaction::Tease).or_default(),
                "suggestion" => bank.messages.entry(Reaction::Suggestion).or_default(),
                "troll" => bank.messages.entry(Reaction::Troll).or_default(),
                "politics" => bank.messages.entry(Reaction::Politics).or_default(),
                h => match h.strip_prefix("scene ") {
                    // A mood that is no longer used does no harm in the owner's file.
                    Some(mood) => bank.scenes.entry(mood.to_owned()).or_default(),
                    None => bail!("Line {}: unknown heading [{heading}]", n + 1),
                },
            };
            list.push(line.to_owned());
        }
        if text != BUNDLED && !bank.messages.is_empty() && LATER.iter().any(|r| !bank.messages.contains_key(r)) {
            let ours = Self::parse(BUNDLED)?;
            for r in LATER {
                bank.messages.entry(r).or_insert_with(|| ours.messages[&r].clone());
            }
        }
        for r in Reaction::ALL {
            if bank.messages.get(&r).is_none_or(Vec::is_empty) {
                bail!("There are no messages for {}", r.name());
            }
        }
        for mood in MOODS {
            if bank.scenes.get(mood).is_none_or(Vec::is_empty) {
                bail!("There are no situations for {mood}");
            }
        }
        if bank.names.is_empty() {
            bail!("There are no names");
        }
        Ok(bank)
    }
}

pub struct Planner {
    bank: ChatBank,
    /// Shown recently.
    seen: HashSet<(Reaction, String)>,
    /// Has a kept answer.
    answered: HashSet<(Reaction, String)>,
    seen_scenes: HashSet<String>,
    rng: Rng,
}

impl Planner {
    pub fn new(bank: ChatBank, lib: &Library, seed: u64) -> Self {
        let mut answered = HashSet::new();
        for item in lib.items().filter(|i| i.status == Status::Kept) {
            let Some(line) = &item.line else { continue };
            for r in Reaction::ALL {
                if item.groups.contains(&r.group_id()) {
                    answered.insert((r, line.chat_message.clone()));
                }
            }
        }
        Self { bank, seen: HashSet::new(), answered, seen_scenes: HashSet::new(), rng: Rng(seed | 1) }
    }

    /// The next chat message of any type.
    pub fn next_event(&mut self, lib: &Library) -> ChatEvent {
        self.draw(lib, &Reaction::ALL)
    }

    /// What to put in front of the owner next.
    pub fn next_turn(&mut self, lib: &Library) -> Turn {
        use Reaction::*;
        let first = self.next_event(lib);
        let mut options = vec![first];
        if matches!(options[0].reaction, Normal | Opinion | Suggestion) {
            for _ in 0..CHOICES * 3 {
                let other = self.draw(lib, &[Normal, Opinion, Suggestion, Troll]);
                if options.len() < CHOICES && options.iter().all(|o| o.text != other.text && o.user != other.user) {
                    options.push(other);
                }
                if options.len() == CHOICES {
                    break;
                }
            }
            // The one that is needed most should not always come first.
            let place = self.rng.below(options.len());
            options.swap(0, place);
        }
        let moods = options[0].reaction.moods();
        let mood = (options.len() == 1 && !moods.is_empty()).then(|| {
            let missing: Vec<f32> = crate::checklist::voice_goals(lib).1.iter()
                .filter(|g| moods.contains(&g.mood)).map(|g| (g.want - g.have).max(0.0)).collect();
            let any = vec![1.0; moods.len()];
            let i = self.rng.weighted(&missing).or_else(|| self.rng.weighted(&any)).unwrap_or(0);
            let mut fitting = MOODS.iter().filter(|m| moods.contains(m));
            fitting.nth(i).unwrap_or(&moods[0]).to_string()
        });
        Turn { mood, ..Turn::new(options) }
    }

    pub fn set_answered(&mut self, event: &ChatEvent, answered: bool) {
        let key = (event.reaction, event.text.clone());
        if answered {
            self.answered.insert(key);
        } else {
            self.answered.remove(&key);
        }
    }

    /// A message of one of these types. Types that need more answers come up more often.
    fn draw(&mut self, lib: &Library, kinds: &[Reaction]) -> ChatEvent {
        let missing: Vec<f32> = kinds
            .iter()
            .map(|r| {
                let want = lib.group(&r.group_id()).map_or(r.target_lines(), |g| g.targets.lines);
                want.saturating_sub(lib.counts(&r.group_id()).lines) as f32
            })
            .collect();
        let usual: Vec<f32> = kinds.iter().map(|r| r.target_lines() as f32).collect();
        let reaction = kinds[self.rng.weighted(&missing).or_else(|| self.rng.weighted(&usual)).unwrap_or(0)];

        // Not shown recently if possible, then at least not answered yet.
        let all = &self.bank.messages[&reaction];
        let is_new = |m: &&String| !self.answered.contains(&(reaction, (*m).clone()));
        let mut fresh: Vec<&String> =
            all.iter().filter(is_new).filter(|m| !self.seen.contains(&(reaction, (*m).clone()))).collect();
        if fresh.is_empty() {
            self.seen.retain(|(r, _)| *r != reaction);
            fresh = all.iter().filter(is_new).collect();
        }
        if fresh.is_empty() {
            fresh = all.iter().collect();
        }
        let text = fresh[self.rng.below(fresh.len())].clone();
        self.seen.insert((reaction, text.clone()));
        // "put you in jail" was done by a viewer, "You missed the last jump" was not.
        let by_itself = !reaction.moods().is_empty() && text.starts_with(char::is_uppercase);
        let user = if by_itself { String::new() } else { self.bank.names[self.rng.below(self.bank.names.len())].clone() };
        ChatEvent { user, text, reaction }
    }

    /// A new mood and situation. Moods missing the most minutes come up more often.
    pub fn next_scene(&mut self, lib: &Library, current_mood: Option<&str>) -> Scene {
        let missing: Vec<f32> = crate::checklist::voice_goals(lib).1
            .iter()
            .map(|g| if Some(g.mood) == current_mood { 0.0 } else { (g.want - g.have).max(0.0) })
            .collect();
        let any: Vec<f32> = MOODS.iter().map(|m| if Some(*m) == current_mood { 0.0 } else { 1.0 }).collect();
        let mood = MOODS[self.rng.weighted(&missing).or_else(|| self.rng.weighted(&any)).unwrap_or(0)];
        self.scene_for(mood)
    }

    pub fn scene_for(&mut self, mood: &str) -> Scene {
        let all = self.bank.scenes.get(mood).cloned().unwrap_or_default();
        if all.iter().all(|s| self.seen_scenes.contains(s)) {
            self.seen_scenes.retain(|s| !all.contains(s));
        }
        let fresh: Vec<&String> = all.iter().filter(|s| !self.seen_scenes.contains(*s)).collect();
        let situation = if fresh.is_empty() { String::new() } else { fresh[self.rng.below(fresh.len())].clone() };
        self.seen_scenes.insert(situation.clone());
        Scene { mood: mood.to_owned(), situation }
    }
}

/// Small random number generator (xorshift). Good enough for shuffling a chat.
struct Rng(u64);

impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        self.0
    }

    fn below(&mut self, n: usize) -> usize {
        (self.next() % n.max(1) as u64) as usize
    }

    /// Picks an index in proportion to its weight. None when every weight is zero.
    fn weighted(&mut self, weights: &[f32]) -> Option<usize> {
        let total: f32 = weights.iter().sum();
        if total <= 0.0 {
            return None;
        }
        let mut left = (self.next() % 1_000_000) as f32 / 1_000_000.0 * total;
        for (i, w) in weights.iter().enumerate() {
            if *w > 0.0 && left < *w {
                return Some(i);
            }
            left -= w;
        }
        weights.iter().rposition(|w| *w > 0.0)
    }
}
