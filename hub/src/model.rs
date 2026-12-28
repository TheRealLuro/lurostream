//! The things the hub keeps track of: groups, and the lines, photos and videos in them.
use serde::{Deserialize, Serialize};

pub const MOODS: [&str; 7] = ["chill", "hype", "laughing", "annoyed", "sarcastic", "shocked", "serious"];

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum GroupKind {
    Voice,
    Reaction,
    /// Anything else the owner wants to keep together.
    Other,
}

impl GroupKind {
    pub const ALL: [GroupKind; 3] = [Self::Voice, Self::Reaction, Self::Other];

    pub fn title(self) -> &'static str {
        match self {
            Self::Voice => "Voice moods",
            Self::Reaction => "Reactions",
            Self::Other => "Your own groups",
        }
    }

    pub fn singular(self) -> &'static str {
        match self {
            Self::Voice => "voice mood",
            Self::Reaction => "reaction",
            Self::Other => "group",
        }
    }

    fn id_prefix(self) -> &'static str {
        match self {
            Self::Voice => "voice",
            Self::Reaction => "reaction",
            Self::Other => "other",
        }
    }

    pub fn default_targets(self) -> Targets {
        match self {
            Self::Voice => Targets { minutes: 5.0, ..Default::default() },
            Self::Reaction => Targets { lines: 30, ..Default::default() },
            Self::Other => Targets::default(),
        }
    }
}

/// What a group is aiming for. Zero means no target.
#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Targets {
    pub lines: u32,
    pub minutes: f32,
    pub photos: u32,
    pub videos: u32,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Group {
    pub id: String,
    pub kind: GroupKind,
    pub name: String,
    #[serde(default)]
    pub targets: Targets,
    #[serde(default)]
    pub notes: String,
}

impl Group {
    pub fn new(kind: GroupKind, name: &str, targets: Targets) -> Self {
        Self {
            id: format!("{}-{}", kind.id_prefix(), slug(name)),
            kind,
            name: name.trim().to_owned(),
            targets,
            notes: String::new(),
        }
    }
}

/// Lowercase words joined by dashes, safe as a file name.
pub fn slug(name: &str) -> String {
    let mut out = String::new();
    for c in name.chars() {
        if c.is_alphanumeric() {
            out.extend(c.to_lowercase());
        } else if !out.is_empty() && !out.ends_with('-') {
            out.push('-');
        }
    }
    let out = out.trim_end_matches('-');
    if out.is_empty() { "group".into() } else { out.into() }
}

pub fn mood_group_id(mood: &str) -> String {
    format!("voice-{}", slug(mood))
}

/// The kinds of chat message, in the amounts docs/DATA.md asks for.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Reaction {
    Normal,
    Opinion,
    Gift,
    GameBad,
    GameGood,
    Tease,
    Suggestion,
    Troll,
    Politics,
    /// Answers in a talk with a friend. The fake chat never sends these.
    Talk,
}

impl Reaction {
    pub const ALL: [Reaction; 9] = [
        Self::Normal, Self::Opinion, Self::Gift, Self::GameBad, Self::GameGood, Self::Tease, Self::Suggestion, Self::Troll, Self::Politics,
    ];

    pub fn name(self) -> &'static str {
        match self {
            Self::Talk => "Just talking",
            Self::Normal => "Normal chat",
            Self::Opinion => "Opinions",
            Self::Gift => "Gifts and follows",
            Self::GameBad => "Bad game moments",
            Self::GameGood => "Good game moments",
            Self::Tease => "Teasing chat",
            Self::Suggestion => "Game suggestions",
            Self::Troll => "Trolls",
            Self::Politics => "Dodging politics",
        }
    }

    fn how(self) -> &'static str {
        match self {
            Self::Talk => "A friend asks, you tell. This is where your twin learns your lingo.",
            Self::Normal => "Questions, jokes and stories.",
            Self::Opinion => "What you really think. Your twin will say the same.",
            Self::Gift => "Thank people the way you would live.",
            Self::GameBad => "The game or a viewer just ruined it. Be dramatic.",
            Self::GameGood => "It went your way. Go wild.",
            Self::Tease => "Nothing is going on. Keep it alive, brag, and tell chat they can't beat you.",
            Self::Suggestion => "Chat tells you what to do next.",
            Self::Troll => "Rude messages, handled your way.",
            Self::Politics => "Get out of it without picking a side.",
        }
    }

    pub fn target_lines(self) -> u32 {
        match self {
            Self::Talk => 60,
            Self::Normal => 120,
            Self::Opinion => 80,
            Self::Gift | Self::GameBad | Self::GameGood | Self::Tease => 40,
            Self::Suggestion => 20,
            Self::Troll | Self::Politics => 30,
        }
    }

    /// The moods that fit. Empty when any mood does.
    pub fn moods(self) -> &'static [&'static str] {
        match self {
            Self::GameBad => &["shocked", "annoyed"],
            Self::GameGood => &["hype", "laughing"],
            Self::Tease => &["laughing", "sarcastic", "hype"],
            _ => &[],
        }
    }

    pub fn group_id(self) -> String {
        format!("reaction-{}", slug(self.name()))
    }
}

/// Minutes for each mood, in the order of MOODS. 55 in total: about 50 for training and 5 kept aside for testing.
const MOOD_GUIDE: [(f32, &str); 7] = [
    (16.0, "Relaxed, everyday talking."),
    (7.0, "Big win energy, loud and fast."),
    (7.0, "Really laughing while you talk."),
    (7.0, "Fed up, but not shouting."),
    (7.0, "Dry, saying the opposite of what you mean."),
    (6.0, "You can't believe what just happened. Be dramatic."),
    (5.0, "Calm and honest, no jokes."),
];

/// The groups a new library starts with. The owner can add their own.
pub fn starter_groups() -> Vec<Group> {
    let group = |kind, name: &str, targets, how: &str| Group { notes: how.to_owned(), ..Group::new(kind, name, targets) };
    let mut groups: Vec<Group> = MOODS.iter().zip(MOOD_GUIDE)
        .map(|(mood, (minutes, how))| group(GroupKind::Voice, mood, Targets { minutes, ..Default::default() }, how))
        .collect();
    groups.extend([Reaction::Talk].iter().chain(&Reaction::ALL)
        .map(|r| group(GroupKind::Reaction, r.name(), Targets { lines: r.target_lines(), ..Default::default() }, r.how())));
    groups
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum MediaKind {
    Line,
    Photo,
    Video,
}

impl MediaKind {
    pub fn folder(self) -> &'static str {
        match self {
            Self::Line => "lines",
            Self::Photo => "photos",
            Self::Video => "videos",
        }
    }

    pub fn from_extension(ext: &str) -> Option<Self> {
        match ext.to_ascii_lowercase().as_str() {
            "wav" => Some(Self::Line),
            "jpg" | "jpeg" | "png" | "webp" | "heic" | "heif" => Some(Self::Photo),
            "mp4" | "mov" | "mkv" | "webm" | "avi" | "m4v" => Some(Self::Video),
            _ => None,
        }
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Status {
    #[default]
    Kept,
    Rejected,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Item {
    pub id: String,
    pub kind: MediaKind,
    /// File name inside the folder for this kind.
    pub file: String,
    pub added: String,
    #[serde(default)]
    pub groups: Vec<String>,
    #[serde(default)]
    pub status: Status,
    #[serde(default)]
    pub sha256: String,
    /// Name of the file it was imported from.
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub original_name: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub line: Option<LineDetails>,
}

#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct LineDetails {
    pub seconds: f32,
    pub sample_rate: u32,
    /// What the owner said.
    pub text: String,
    /// True once the owner has checked the text.
    pub text_checked: bool,
    /// The chat message being answered, if any.
    pub chat_user: String,
    pub chat_message: String,
    /// The messages on screen that the owner chose not to answer. Teaches the twin which ones to pick.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub passed_over: Vec<String>,
    /// Kept aside for blind tests, never trained on.
    pub held_out: bool,
    pub session: String,
    /// Problems found by the audio check, in plain words.
    pub warnings: Vec<String>,
    /// The owner listened and kept it despite the warnings.
    pub sound_ok: bool,
}

impl LineDetails {
    pub fn has_text(&self) -> bool {
        !self.text.is_empty() || self.text_checked
    }

    pub fn needs_listen(&self) -> bool {
        !self.warnings.is_empty() && !self.sound_ok
    }
}
