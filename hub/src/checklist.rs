//! What is left to collect. Worked out from the library each time it is shown, so it is never out of date.
use crate::library::{Counts, Library};
use crate::model::*;

/// The recording is split in three. A first voice can be trained after part one.
pub const PARTS: usize = 3;
const VOICE: &str = "Voice and personality";
const TEST_ANSWERS: u32 = 3;
const OUTFITS: u32 = 3;
/// Choices between messages, for teaching the twin which ones to answer.
pub const PICKS: u32 = 200;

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

/// What a button on the checklist does.
#[derive(Clone, Debug, PartialEq)]
pub enum Action {
    Record,
    AddFiles(String),
    NewOutfit,
    WriteOut,
    Listen,
    MessageTypes,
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
}

/// 0 to 1, averaged. None when there is nothing to draw a bar for.
pub fn share(needs: &[Need]) -> Option<f32> {
    let shares: Vec<f32> = needs.iter().filter_map(Need::share).collect();
    (!shares.is_empty()).then(|| shares.iter().sum::<f32>() / shares.len() as f32)
}

/// "7 / 12 photos, 0 / 1 video"
pub fn amount(needs: &[Need]) -> String {
    needs.iter().map(Need::text).collect::<Vec<_>>().join(", ")
}

#[derive(Clone, Debug)]
pub struct Section {
    pub title: &'static str,
    pub about: &'static str,
    /// Everything in the section added up.
    pub total: Vec<Need>,
    pub tasks: Vec<Task>,
}

impl Section {
    pub fn done(&self) -> bool {
        self.tasks.iter().all(|t| t.optional || t.done())
    }
}

/// The one thing to do now.
#[derive(Clone, Debug)]
pub struct Step {
    pub title: String,
    pub about: &'static str,
    pub need: Vec<Need>,
    pub action: Action,
    /// Title of the section it belongs to.
    pub section: &'static str,
}

/// Things the library does not know.
#[derive(Clone, Copy, Debug, Default)]
pub struct Facts {
    pub obs_microphone: bool,
    pub height: bool,
}

pub fn sections(lib: &Library, facts: Facts) -> Vec<Section> {
    let n = Lines::of(lib);
    let test = Need::Count { have: n.all.min(TEST_ANSWERS), want: TEST_ANSWERS, unit: "answer" };
    let set_up = vec![
        Task::new("Test your mic", "Record 3 short answers and play them back. They should sound like you.", test.clone(), Action::Record),
        Task { optional: true, ..Task::new("Microphone for OBS", "A free driver, needed once you use OBS.",
            Need::Set(facts.obs_microphone), Action::ObsMicrophone) },
    ];
    let mut voice = from_groups(lib, GroupKind::Voice);
    voice.push(Task { needs: kind_total(lib, GroupKind::Reaction), ..Task::new("Reactions",
        "Questions, opinions, gifts, trolls and so on. The chat mixes these for you.", Need::Set(true), Action::MessageTypes) });
    voice.push(Task::new("Your picks", "Of three messages, answer the one you would pick live. It teaches your twin to choose.",
        Need::Count { have: n.picks, want: PICKS, unit: "pick" }, Action::None));
    if n.all > 0 {
        voice.push(Task::new("Text of your answers", "Written out for you on this PC. Read it through and fix mistakes.",
            Need::Count { have: n.written, want: n.all, unit: "line" }, Action::WriteOut));
        voice.push(Task::new("Sound warnings", "Play each one, then keep it or reject it.", Need::Left(n.listen), Action::Listen));
    }
    let mut body = from_groups(lib, GroupKind::Body);
    body.push(Task::new("Your height", "Sets the size of your 3D body.", Need::Set(facts.height), Action::Height));
    let mut outfits = Vec::new();
    for g in lib.groups().iter().filter(|g| g.kind == GroupKind::Outfit) {
        let c = lib.counts(&g.id);
        let row = |name, how: &str, needs, action| Task { name, how: how.into(), needs, action, group: Some(g.id.clone()), optional: false };
        let media = needs(&c, &Targets { minutes: 0.0, ..g.targets });
        if !media.is_empty() {
            outfits.push(row(g.name.clone(), &g.notes, media, Action::AddFiles(g.id.clone())));
        }
        if g.targets.minutes > 0.0 {
            outfits.push(row(format!("{}, talking", g.name), "Wear it and record in Collect with the camera on. This is what makes the mouth and face better.",
                vec![Need::Seconds { have: c.filmed, want: g.targets.minutes * 60.0 }], Action::Record));
        }
    }
    outfits.push(Task::new("Choose your outfits", "Make one group for each outfit you want to wear on stream.",
        Need::Count { have: lib.groups().iter().filter(|g| g.kind == GroupKind::Outfit).count() as u32, want: OUTFITS, unit: "outfit" }, Action::NewOutfit));
    let section = |title, about, total, tasks| Section { title, about, total, tasks };
    vec![
        section("Set up", "", vec![test], set_up),
        section(VOICE, "55 minutes of talking, in three parts. The same answers teach your voice, your opinions and what you \
            reply to. The more you record, the closer it gets to you.", kind_total(lib, GroupKind::Voice), voice),
        section("Face", "Same day, same hair, soft even light. No glasses, hat, filter or beauty mode. Each expression needs 5 \
            photos: front, half left, half right, from above and from below.", kind_total(lib, GroupKind::Face),
            from_groups(lib, GroupKind::Face)),
        section("Body", "Tight clothes, plain background, whole body in the picture.", kind_total(lib, GroupKind::Body), body),
        section("Outfits", "Your twin is made from video of you talking in each one. Collect films you while you record your answers.",
            kind_total(lib, GroupKind::Outfit), outfits),
    ]
}

/// What to do now. None when everything is collected.
pub fn next_step(lib: &Library, sections: &[Section]) -> Option<Step> {
    let n = Lines::of(lib);
    let (part, goals) = voice_goals(lib);
    let goal = Need::Seconds {
        have: goals.iter().map(|g| g.have.min(g.want)).sum(),
        want: goals.iter().map(|g| g.want).sum(),
    };
    let short = goals.iter().any(|g| g.have < g.want);
    let step = |title: &str, about, need, action, section| Some(Step { title: title.into(), about, need, action, section });

    if n.all < TEST_ANSWERS {
        return step("Test your mic", "Record 3 short answers and play them back before you record a lot.",
            sections[0].total.clone(), Action::Record, "Set up");
    }
    if short {
        let about = if part == 1 {
            "Answer the fake chat at your normal stream speed. You can stop and carry on whenever you like."
        } else {
            "More answers bring the pacing, the wording and every mood closer to you. Talk at your normal stream speed."
        };
        return Some(Step { title: format!("Record part {part} of {PARTS}"), about, need: vec![goal], action: Action::Record, section: VOICE });
    }
    if n.written < n.all {
        return step("Write out your answers", "Training needs the words as well as the sound. This runs on your PC.",
            vec![Need::Count { have: n.written, want: n.all, unit: "line" }], Action::WriteOut, VOICE);
    }
    if n.listen > 0 {
        return step("Listen to the sound warnings", "Play each one, then keep it or reject it.",
            vec![Need::Left(n.listen)], Action::Listen, VOICE);
    }
    let film = Need::Seconds { have: kind_filmed(lib), want: lib.groups().iter().filter(|g| g.kind == GroupKind::Outfit).map(|g| g.targets.minutes * 60.0).sum() };
    if !film.met() {
        return step("Film yourself talking in each outfit", "Keep answering the chat with the camera on. Your voice gets better from it too.",
            vec![film], Action::Record, "Outfits");
    }
    for (title, word) in [("Face", "Take your face photos"), ("Body", "Take your body photos"), ("Outfits", "Photograph your outfits")] {
        if let Some(s) = sections.iter().find(|s| s.title == title && !s.done()) {
            return step(word, "Add them below. Your voice can be trained in the meantime.",
                s.total.clone(), Action::None, s.title);
        }
    }
    let types = kind_total(lib, GroupKind::Reaction);
    if !types.iter().all(Need::met) || n.picks < PICKS {
        return step("Answer a few more messages", "Some kinds of message still need answers. The chat will pick those.",
            types, Action::Record, VOICE);
    }
    None
}

/// Kept answers: all of them, those with their text, and those with a sound warning.
struct Lines {
    all: u32,
    written: u32,
    listen: u32,
    picks: u32,
}

impl Lines {
    fn of(lib: &Library) -> Self {
        let mut n = Self { all: 0, written: 0, listen: 0, picks: 0 };
        for line in lib.items().filter(|i| i.status == Status::Kept).filter_map(|i| i.line.as_ref()) {
            n.all += 1;
            n.written += u32::from(line.has_text());
            n.listen += u32::from(line.needs_listen());
            n.picks += u32::from(!line.passed_over.is_empty());
        }
        n
    }
}

/// One task for each group that has a target.
fn from_groups(lib: &Library, kind: GroupKind) -> Vec<Task> {
    let mut out = Vec::new();
    for g in lib.groups().iter().filter(|g| g.kind == kind) {
        let needs = needs(&lib.counts(&g.id), &g.targets);
        if !needs.is_empty() {
            let action = if kind == GroupKind::Voice { Action::None } else { Action::AddFiles(g.id.clone()) };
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

/// Seconds of talking on camera, counted up to what each outfit needs.
fn kind_filmed(lib: &Library) -> f32 {
    lib.groups().iter().filter(|g| g.kind == GroupKind::Outfit).map(|g| lib.counts(&g.id).filmed.min(g.targets.minutes * 60.0)).sum()
}

/// All groups of one kind added up. Extra photos in one group do not make up for another.
pub fn kind_total(lib: &Library, kind: GroupKind) -> Vec<Need> {
    let (mut have, mut want) = (Counts::default(), Targets::default());
    let mut groups = 0;
    for g in lib.groups().iter().filter(|g| g.kind == kind && g.id != talking_video_id()) {
        let (c, t) = (lib.counts(&g.id), g.targets);
        have.seconds += if kind == GroupKind::Outfit { c.filmed } else { c.seconds }.min(t.minutes * 60.0);
        have.lines += c.lines.min(t.lines);
        have.photos += c.photos.min(t.photos);
        have.videos += c.videos.min(t.videos);
        want = add(want, t, 1);
        groups += 1;
    }
    if kind == GroupKind::Outfit {
        // Outfits that are not made yet still need their photos.
        want = add(want, kind.default_targets(), OUTFITS.saturating_sub(groups));
    }
    needs(&have, &want)
}

fn add(a: Targets, b: Targets, times: u32) -> Targets {
    Targets {
        lines: a.lines + b.lines * times,
        minutes: a.minutes + b.minutes * times as f32,
        photos: a.photos + b.photos * times,
        videos: a.videos + b.videos * times,
    }
}

pub struct Goal {
    pub mood: &'static str,
    pub have: f32,
    pub want: f32,
}

/// The part being recorded, from 1 to 3, and the seconds each mood should have by the end of it.
pub fn voice_goals(lib: &Library) -> (usize, Vec<Goal>) {
    let full: Vec<Goal> = MOODS.iter().map(|mood| {
        let id = mood_group_id(mood);
        let want = lib.group(&id).map_or(0.0, |g| g.targets.minutes * 60.0);
        Goal { mood, have: lib.counts(&id).seconds, want }
    }).collect();
    let share = |part: usize| part as f32 / PARTS as f32;
    let part = (1..PARTS).find(|p| full.iter().any(|g| g.have < g.want * share(*p))).unwrap_or(PARTS);
    (part, full.into_iter().map(|g| Goal { want: g.want * share(part), ..g }).collect())
}

pub fn clock(seconds: f32) -> String {
    // The small extra keeps a third of 7 minutes from showing as 2:19.
    let s = (seconds.max(0.0) + 0.01) as u32;
    if s >= 3600 { format!("{}:{:02}:{:02}", s / 3600, s / 60 % 60, s % 60) } else { format!("{}:{:02}", s / 60, s % 60) }
}
