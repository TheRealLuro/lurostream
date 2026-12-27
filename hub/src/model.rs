//! The things the hub keeps track of: groups, and the lines, photos and videos in them.
use serde::{Deserialize, Serialize};

pub const MOODS: [&str; 8] = [
    "chill", "hype", "laughing", "annoyed", "sarcastic", "shocked", "serious", "whisper",
];

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum GroupKind {
    Voice,
    Reaction,
    Outfit,
    Face,
    Body,
}

impl GroupKind {
    pub const ALL: [GroupKind; 5] =
        [Self::Voice, Self::Reaction, Self::Outfit, Self::Face, Self::Body];

    pub fn title(self) -> &'static str {
        match self {
            Self::Voice => "Voice moods",
            Self::Reaction => "Reactions",
            Self::Outfit => "Outfits",
            Self::Face => "Face",
            Self::Body => "Body",
        }
    }

    pub fn singular(self) -> &'static str {
        match self {
            Self::Voice => "voice mood",
            Self::Reaction => "reaction",
            Self::Outfit => "outfit",
            Self::Face => "face set",
            Self::Body => "body set",
        }
    }

    fn id_prefix(self) -> &'static str {
        match self {
            Self::Voice => "voice",
            Self::Reaction => "reaction",
            Self::Outfit => "outfit",
            Self::Face => "face",
            Self::Body => "body",
        }
    }

    pub fn default_targets(self) -> Targets {
        match self {
            Self::Voice => Targets { minutes: 5.0, ..Default::default() },
            Self::Reaction => Targets { lines: 30, ..Default::default() },
            Self::Outfit => Targets { photos: 12, videos: 1, ..Default::default() },
            Self::Face => Targets { photos: 20, ..Default::default() },
            Self::Body => Targets { photos: 8, ..Default::default() },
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

/// The kinds of chat message, in the amounts the spec asks for.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Reaction {
    Normal,
    Gift,
    Game,
    Suggestion,
    Troll,
    Politics,
}

impl Reaction {
    pub const ALL: [Reaction; 6] =
        [Self::Normal, Self::Gift, Self::Game, Self::Suggestion, Self::Troll, Self::Politics];

    pub fn name(self) -> &'static str {
        match self {
            Self::Normal => "Normal chat",
            Self::Gift => "Gifts and follows",
            Self::Game => "Game moments",
            Self::Suggestion => "Game suggestions",
            Self::Troll => "Trolls",
            Self::Politics => "Dodging politics",
        }
    }

    pub fn target_lines(self) -> u32 {
        match self {
            Self::Normal => 240,
            Self::Gift | Self::Game => 40,
            Self::Suggestion => 20,
            Self::Troll | Self::Politics => 30,
        }
    }

    pub fn group_id(self) -> String {
        format!("reaction-{}", slug(self.name()))
    }
}

/// The groups a new library starts with. Outfits are added by the owner.
pub fn starter_groups() -> Vec<Group> {
    // Targets include the held-out share: 50 training minutes plus 5 for testing.
    let minutes = [16.5, 6.6, 6.6, 6.6, 6.6, 4.4, 5.5, 2.2];
    let mut groups: Vec<Group> = MOODS
        .iter()
        .zip(minutes)
        .map(|(mood, minutes)| {
            Group::new(GroupKind::Voice, mood, Targets { minutes, ..Default::default() })
        })
        .collect();
    groups.extend(Reaction::ALL.iter().map(|r| {
        let targets = Targets { lines: r.target_lines(), ..Default::default() };
        Group::new(GroupKind::Reaction, r.name(), targets)
    }));
    let photos = |photos| Targets { photos, ..Default::default() };
    groups.push(Group::new(GroupKind::Face, "Neutral, all around", photos(40)));
    groups.push(Group::new(GroupKind::Face, "Expressions", photos(60)));
    groups.push(Group::new(GroupKind::Body, "Full body, all around", photos(8)));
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
    /// Kept aside for blind tests, never trained on.
    pub held_out: bool,
    pub session: String,
    /// Problems found by the audio check, in plain words.
    pub warnings: Vec<String>,
}
