//! What is left to collect. Worked out from the library each time it is shown, so it is never out of date.
use crate::library::{Counts, Library};
use crate::model::*;

/// The first session covers this share of every mood, for training a first version of the voice.
const FIRST_SESSION: f32 = 1.0 / 3.0;
const TEST_ANSWERS: u32 = 3;
const OUTFITS: u32 = 3;

#[derive(Clone, Debug, PartialEq)]
pub enum Need {
    Count { have: u32, want: u32, unit: &'static str },
    Seconds { have: f32, want: f32 },
    /// Things to work through until none are left.
    Left(u32),
    Set(bool),
}

impl Need {
    pub fn met(&self) -> bool {
        match *self {
            Self::Count { have, want, .. } => have >= want,
            Self::Seconds { have, want } => have >= want,
            Self::Left(n) => n == 0,
            Self::Set(done) => done,
        }
    }

    /// 0 to 1. None when a bar would say nothing.
    pub fn share(&self) -> Option<f32> {
        match *self {
            Self::Count { have, want, .. } => Some(have as f32 / want.max(1) as f32),
            Self::Seconds { have, want } => Some(have / want.max(1.0)),
            Self::Left(_) | Self::Set(_) => None,
        }
        .map(|s| s.min(1.0))
    }

    pub fn text(&self) -> String {
        match *self {
            Self::Count { have, want, unit } => {
                format!("{have} / {want} {unit}{}", if want == 1 { "" } else { "s" })
            }
            Self::Seconds { have, want } => format!("{} / {}", clock(have), clock(want)),
            Self::Left(0) => "None left".into(),
            Self::Left(n) => format!("{n} left"),
            Self::Set(done) => if done { "Done" } else { "Not yet" }.into(),
        }
    }
}

/// What the button beside a task does.
#[derive(Clone, Debug, PartialEq)]
pub enum Action {
    Record,
    AddFiles(String),
    NewOutfit,
    WriteOut,
    Listen,
    ObsMicrophone,
    Height,
    None,
}

#[derive(Clone, Debug)]
pub struct Task {
    pub name: String,
    pub how: String,
    pub needs: Vec<Need>,
    pub action: Action,
    /// The group this task fills, if it is one.
    pub group: Option<String>,
    pub optional: bool,
}

impl Task {
    fn new(name: &str, how: &str, need: Need, action: Action) -> Self {
        Self { name: name.into(), how: how.into(), needs: vec![need], action, group: None, optional: false }
    }

    pub fn done(&self) -> bool {
        self.needs.iter().all(Need::met)
    }

    pub fn share(&self) -> Option<f32> {
        let shares: Vec<f32> = self.needs.iter().filter_map(Need::share).collect();
        (!shares.is_empty()).then(|| shares.iter().sum::<f32>() / shares.len() as f32)
    }

    pub fn amount(&self) -> String {
        self.needs.iter().map(Need::text).collect::<Vec<_>>().join(", ")
    }
}

#[derive(Clone, Debug)]
pub struct Section {
    pub title: &'static str,
    pub about: &'static str,
    pub tasks: Vec<Task>,
    /// One button for the whole section.
    pub start: Action,
    /// Comes after everything that is not waiting.
    pub wait: bool,
}

impl Section {
    /// Finished tasks and all tasks, optional ones left out.
    pub fn progress(&self) -> (usize, usize) {
        let must = || self.tasks.iter().filter(|t| !t.optional);
        (must().filter(|t| t.done()).count(), must().count())
    }

    pub fn done(&self) -> bool {
        let (done, all) = self.progress();
        done == all
    }
}

/// Things the library does not know.
#[derive(Clone, Copy, Debug, Default)]
pub struct Facts {
    pub obs_microphone: bool,
    pub height: bool,
}

pub fn sections(lib: &Library, facts: Facts) -> Vec<Section> {
    let kept: Vec<&LineDetails> =
        lib.items().filter(|i| i.status == Status::Kept).filter_map(|i| i.line.as_ref()).collect();
    let lines = kept.len() as u32;
    let section = |title, about, start, wait, tasks| Section { title, about, tasks, start, wait };
    let mut out = vec![
        section("Get ready", "Make sure your mic sounds right before you record a lot.", Action::Record, false, vec![
            Task::new("Test answers", "Record 3 short answers, then play them back in Data. They should sound like you.",
                Need::Count { have: lines.min(TEST_ANSWERS), want: TEST_ANSWERS, unit: "answer" }, Action::None),
            Task { optional: true, ..Task::new("Microphone for OBS", "A free driver. Only needed once you use OBS.",
                Need::Set(facts.obs_microphone), Action::ObsMicrophone) },
        ]),
        section("First recording session", "About 30 minutes of answering the fake chat, used to train a first version of your voice.",
            Action::Record, false, moods(lib, FIRST_SESSION)),
    ];
    if lines > 0 {
        let written = kept.iter().filter(|l| l.has_text()).count() as u32;
        let listen = kept.iter().filter(|l| l.needs_listen()).count() as u32;
        out.push(section("Check your answers", "Training needs the right words and clean sound.", Action::None, false, vec![
            Task::new("Write out what you said", "Done for you on this PC. Read it through after and fix any mistakes.",
                Need::Count { have: written, want: lines, unit: "line" }, Action::WriteOut),
            Task::new("Sound warnings", "Play each one, then keep it or reject it.", Need::Left(listen), Action::Listen),
        ]));
    }
    out.push(section("Two more recording sessions", "Do these after you have heard the first version of your voice.",
        Action::Record, true, moods(lib, 1.0)));
    out.push(section("Answers by type", "The chat picks these for you, so just keep answering.",
        Action::Record, true, from_groups(lib, GroupKind::Reaction)));
    out.push(section("Face", "Same day, same hair, soft even light. No glasses, hat, filter or beauty mode. Each expression needs 5 \
        photos: front, half left, half right, from above and from below.", Action::None, false, from_groups(lib, GroupKind::Face)));
    let mut body = from_groups(lib, GroupKind::Body);
    body.push(Task::new("Your height", "Sets the size of your 3D body.", Need::Set(facts.height), Action::Height));
    out.push(section("Body", "Tight clothes, plain background, whole body in the picture.", Action::None, false, body));
    let mut outfits = from_groups(lib, GroupKind::Outfit);
    let have = lib.groups().iter().filter(|g| g.kind == GroupKind::Outfit).count() as u32;
    outfits.push(Task::new("Choose your outfits", "Make one group for each outfit you want to wear on stream.",
        Need::Count { have, want: OUTFITS, unit: "outfit" }, Action::NewOutfit));
    out.push(section("Outfits", "For each one: 8 photos all around, 4 close-ups of the details, and a slow turn on video.", Action::None, false, outfits));
    out
}

/// The section to work on now. None when everything is collected.
pub fn next(sections: &[Section]) -> Option<usize> {
    sections.iter().position(|s| !s.wait && !s.done()).or_else(|| sections.iter().position(|s| !s.done()))
}

fn moods(lib: &Library, share: f32) -> Vec<Task> {
    let groups = lib.groups().iter().filter(|g| g.kind == GroupKind::Voice && g.targets.minutes > 0.0);
    groups.map(|g| {
        let need = Need::Seconds { have: lib.counts(&g.id).seconds, want: g.targets.minutes * 60.0 * share };
        Task { group: Some(g.id.clone()), ..Task::new(&g.name, &g.notes, need, Action::None) }
    }).collect()
}

/// One task for each group that has a target.
fn from_groups(lib: &Library, kind: GroupKind) -> Vec<Task> {
    let mut out = Vec::new();
    for g in lib.groups().iter().filter(|g| g.kind == kind) {
        let needs = needs(&lib.counts(&g.id), &g.targets);
        if !needs.is_empty() {
            let action = if kind == GroupKind::Reaction { Action::None } else { Action::AddFiles(g.id.clone()) };
            out.push(Task { name: g.name.clone(), how: g.notes.clone(), needs, action, group: Some(g.id.clone()),
                optional: g.id == talking_video_id() });
        }
    }
    out
}

pub fn needs(c: &Counts, t: &Targets) -> Vec<Need> {
    let mut out = Vec::new();
    if t.minutes > 0.0 {
        out.push(Need::Seconds { have: c.seconds, want: t.minutes * 60.0 });
    }
    for (have, want, unit) in [(c.lines, t.lines, "line"), (c.photos, t.photos, "photo"), (c.videos, t.videos, "video")] {
        if want > 0 {
            out.push(Need::Count { have, want, unit });
        }
    }
    out
}

/// Everything together, for the figures at the top. Extra photos in one group do not make up for another.
pub fn totals(lib: &Library) -> Vec<(&'static str, Need)> {
    let (mut speech, mut speech_want, mut photos, mut photos_want, mut videos, mut videos_want) = (0.0, 0.0, 0, 0, 0, 0);
    let mut outfits = 0;
    for g in lib.groups().iter().filter(|g| g.id != talking_video_id()) {
        let (c, t) = (lib.counts(&g.id), g.targets);
        if g.kind == GroupKind::Voice {
            speech += c.seconds.min(t.minutes * 60.0);
            speech_want += t.minutes * 60.0;
        }
        photos += c.photos.min(t.photos);
        photos_want += t.photos;
        videos += c.videos.min(t.videos);
        videos_want += t.videos;
        outfits += u32::from(g.kind == GroupKind::Outfit);
    }
    // Outfits that are not made yet still need their photos.
    let missing = OUTFITS.saturating_sub(outfits);
    let each = GroupKind::Outfit.default_targets();
    vec![
        ("Speech", Need::Seconds { have: speech, want: speech_want }),
        ("Photos", Need::Count { have: photos, want: photos_want + missing * each.photos, unit: "photo" }),
        ("Videos", Need::Count { have: videos, want: videos_want + missing * each.videos, unit: "video" }),
        ("Outfits", Need::Count { have: outfits, want: OUTFITS, unit: "outfit" }),
    ]
}

pub struct Goal {
    pub mood: &'static str,
    pub have: f32,
    pub want: f32,
}

/// Seconds to aim for in each mood: the first session's share until every mood has it, then all of it.
/// The first value is true during that first part.
pub fn voice_goals(lib: &Library) -> (bool, Vec<Goal>) {
    let mut goals: Vec<Goal> = MOODS.iter().map(|mood| {
        let id = mood_group_id(mood);
        let want = lib.group(&id).map_or(0.0, |g| g.targets.minutes * 60.0);
        Goal { mood, have: lib.counts(&id).seconds, want }
    }).collect();
    let first = goals.iter().any(|g| g.have < g.want * FIRST_SESSION);
    if first {
        goals.iter_mut().for_each(|g| g.want *= FIRST_SESSION);
    }
    (first, goals)
}

pub fn clock(seconds: f32) -> String {
    // The small extra keeps a third of 7 minutes from showing as 2:19.
    let s = (seconds.max(0.0) + 0.01) as u32;
    if s >= 3600 { format!("{}:{:02}:{:02}", s / 3600, s / 60 % 60, s % 60) } else { format!("{}:{:02}", s / 60, s % 60) }
}
