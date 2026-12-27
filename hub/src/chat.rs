//! The fake live chat, and the planner that decides what is still needed.
use crate::library::Library;
use crate::model::*;
use anyhow::{Result, bail};
use std::collections::{HashMap, HashSet};

pub const BUNDLED: &str = include_str!("../assets/chat.txt");

#[derive(Clone, Debug, Default)]
pub struct ChatBank {
    pub names: Vec<String>,
    pub messages: HashMap<Reaction, Vec<String>>,
    pub scenes: HashMap<String, Vec<String>>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct ChatEvent {
    pub user: String,
    pub text: String,
    pub reaction: Reaction,
}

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
                "gift" => bank.messages.entry(Reaction::Gift).or_default(),
                "game" => bank.messages.entry(Reaction::Game).or_default(),
                "suggestion" => bank.messages.entry(Reaction::Suggestion).or_default(),
                "troll" => bank.messages.entry(Reaction::Troll).or_default(),
                "politics" => bank.messages.entry(Reaction::Politics).or_default(),
                h => match h.strip_prefix("scene ") {
                    Some(mood) if MOODS.contains(&mood) => bank.scenes.entry(mood.to_owned()).or_default(),
                    _ => bail!("Line {}: unknown heading [{heading}]", n + 1),
                },
            };
            list.push(line.to_owned());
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
    seen: HashSet<(Reaction, String)>,
    seen_scenes: HashSet<String>,
    rng: Rng,
}

impl Planner {
    pub fn new(bank: ChatBank, lib: &Library, seed: u64) -> Self {
        let mut seen = HashSet::new();
        for item in lib.items().filter(|i| i.status == Status::Kept) {
            let Some(line) = &item.line else { continue };
            for r in Reaction::ALL {
                if item.groups.contains(&r.group_id()) {
                    seen.insert((r, line.chat_message.clone()));
                }
            }
        }
        Self { bank, seen, seen_scenes: HashSet::new(), rng: Rng(seed | 1) }
    }

    /// The next chat message. Types that need more answers come up more often.
    pub fn next_event(&mut self, lib: &Library) -> ChatEvent {
        let missing: Vec<f32> = Reaction::ALL
            .iter()
            .map(|r| {
                let want = lib.group(&r.group_id()).map_or(r.target_lines(), |g| g.targets.lines);
                want.saturating_sub(lib.counts(&r.group_id()).lines) as f32
            })
            .collect();
        let usual: Vec<f32> = Reaction::ALL.iter().map(|r| r.target_lines() as f32).collect();
        let reaction = Reaction::ALL[self.rng.weighted(&missing).or_else(|| self.rng.weighted(&usual)).unwrap_or(0)];

        let all = &self.bank.messages[&reaction];
        let mut fresh: Vec<&String> = all.iter().filter(|m| !self.seen.contains(&(reaction, (*m).clone()))).collect();
        if fresh.is_empty() {
            self.seen.retain(|(r, _)| *r != reaction);
            fresh = all.iter().collect();
        }
        let text = fresh[self.rng.below(fresh.len())].clone();
        self.seen.insert((reaction, text.clone()));
        let user = self.bank.names[self.rng.below(self.bank.names.len())].clone();
        ChatEvent { user, text, reaction }
    }

    /// A new mood and situation. Moods missing the most minutes come up more often.
    pub fn next_scene(&mut self, lib: &Library, current_mood: Option<&str>) -> Scene {
        let missing: Vec<f32> = MOODS
            .iter()
            .map(|mood| {
                if Some(*mood) == current_mood {
                    return 0.0;
                }
                let id = mood_group_id(mood);
                let want = lib.group(&id).map_or(0.0, |g| g.targets.minutes);
                (want - lib.counts(&id).seconds / 60.0).max(0.0)
            })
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
