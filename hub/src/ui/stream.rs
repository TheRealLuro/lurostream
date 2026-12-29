//! The faceless stream: the real game with the keyboard, mouse and goals on top, and the owner's voice talking over it.
use super::{HubApp, Tab, data::View as DataView, theme};
use crate::audio::mics;
use crate::games::{GAMES, Picture, STREAM_LINK, TIKTOK_LINK, TikTok, WATCH_PORT};
use crate::live_collect::{LiveCollectConfig, LiveCollectionProgress, LiveCollector, LiveIngestJob};
use crate::talk::{Event, Said, Talk};
use egui::{Align, Color32, Layout, RichText, Ui, vec2};
use std::time::{Duration, Instant};

const SHOWN: usize = 12;

pub struct StreamState {
    pub(super) talk: Option<Talk>,
    game: usize,
    /// The gifts and comments come from the owner's own LIVE, and nothing is made up.
    real: bool,
    tiktok: Option<TikTok>,
    looked: Option<std::time::Instant>,
    /// How many made-up gifts come in. The same list as when watching.
    crowd: usize,
    pub(super) picture: Picture,
    /// The voice goes through the virtual cable as a microphone, instead of coming out of the page with the game's sound.
    mic: bool,
    no_comments: bool,
    said: Vec<Said>,
    comment: String,
    test_gift: String,
    trouble: String,
    music: Option<crate::music::Music>,
    /// What can be picked for music. None until somebody looked.
    apps: Option<Vec<crate::music::App>>,
    /// False = AI Twin streams; True = human plays & speaks live while collecting voice, text, picker, and tabular game data.
    pub(super) collect_me: bool,
    pub(super) mix_mic: bool,
    pub(super) mix_gain: f32,
    pub(super) collector: Option<LiveCollector>,
    pub(super) ingest: Option<LiveIngestJob>,
    pub(super) ingest_note: String,
    pub(super) held_mic_level: f32,
    pub(super) held_mix_level: f32,
    pub(super) live_progress: Option<(Instant, LiveCollectionProgress)>,
    pub(super) chart_pie_mode: bool,
}

impl Default for StreamState {
    fn default() -> Self {
        // A typical live. Without any viewers there would be little to talk about.
        Self {
            talk: None,
            game: 0,
            real: false,
            tiktok: None,
            looked: None,
            crowd: 1,
            picture: Picture { tall: true, buttons: false, elsewhere: false },
            mic: false,
            no_comments: false,
            said: Vec::new(),
            comment: String::new(),
            test_gift: "Speed Boost".to_owned(),
            trouble: String::new(),
            music: None,
            apps: None,
            collect_me: false,
            mix_mic: true,
            mix_gain: 1.0,
            collector: None,
            ingest: None,
            ingest_note: String::new(),
            held_mic_level: 0.0,
            held_mix_level: 0.0,
            live_progress: None,
            chart_pie_mode: false,
        }
    }
}

impl StreamState {
    /// Real viewers from the start, once the owner has typed their TikTok name.
    pub(super) fn new(real: bool) -> Self {
        Self { real, ..Default::default() }
    }
}

impl HubApp {
    /// Tests use this to run without a graphics card.
    pub fn use_for_talking(&mut self, talk: Option<Talk>) {
        self.stream.talk = talk;
    }

    pub(super) fn stream_section(&mut self, ui: &mut Ui) {
        ui.horizontal(|ui| {
            ui.heading("Stream");
            theme::help_tip(ui, "Stream the real game with overlays and voice, or switch to Me (Go Live & Collect Data) to record your own live data.");
        });
        ui.add_space(6.0);
        let (mut start, mut start_me, mut stop, mut quick) = (false, false, false, false);
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            let on = self.stream.talk.is_some() || self.stream.collector.is_some();
            if !on && !self.stream.collect_me {
                let free = self.train.running.is_none();
                ui.horizontal(|ui| {
                    quick = ui.add_enabled(free, theme::primary("Quick start for TikTok").min_size(vec2(210.0, 38.0))).on_disabled_hover_text("Wait until the voice training is done.").clicked();
                    theme::help_tip(ui, "Starts the game with your voice, real TikTok viewers, and chosen music, and copies the TikTok LIVE Studio link. Nothing goes online until you press Go LIVE there.");
                });
                ui.add_space(6.0);
            }
            ui.add_enabled_ui(!on, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label("Stream as:");
                    ui.radio_value(&mut self.stream.collect_me, false, "AI Twin");
                    ui.radio_value(&mut self.stream.collect_me, true, "Me (Go Live & Collect Data)");
                });
                if self.stream.collect_me && GAMES.get(self.stream.game).is_some_and(|g| g.0 == "dropper") {
                    self.stream.game = GAMES.iter().position(|g| g.0 != "dropper").unwrap_or(1);
                }
                ui.horizontal_wrapped(|ui| {
                    ui.label("Game:");
                    for (i, (id, name)) in GAMES.iter().enumerate() {
                        if self.stream.collect_me && *id == "dropper" {
                            continue;
                        }
                        ui.radio_value(&mut self.stream.game, i, *name);
                    }
                });
                if self.stream.collect_me {
                    if self.collect.mics.is_none() {
                        let found = self.check(mics()).unwrap_or_default();
                        if self.settings.mic_id.is_empty() && let Some(first) = found.first() {
                            self.settings.mic_id = first.id.clone();
                        }
                        self.collect.mics = Some(found);
                    }
                    let mic_list = self.collect.mics.clone().unwrap_or_default();
                    let mic_name = mic_list.iter().find(|m| m.id == self.settings.mic_id).map_or("Pick a microphone", |m| m.name.as_str()).to_owned();
                    let before_mic = self.settings.mic_id.clone();
                    ui.horizontal_wrapped(|ui| {
                        ui.label("Microphone:");
                        egui::ComboBox::from_id_salt("stream-live-mic").width(260.0).truncate().selected_text(&mic_name).show_ui(ui, |ui| {
                            for m in &mic_list {
                                ui.selectable_value(&mut self.settings.mic_id, m.id.clone(), &m.name);
                            }
                        });
                        if ui.button("Refresh mics").clicked() {
                            self.collect.mics = None;
                        }
                    });
                    if before_mic != self.settings.mic_id {
                        self.save_settings();
                    }
                    ui.horizontal_wrapped(|ui| {
                        ui.checkbox(&mut self.stream.mix_mic, "Mix my mic into stream audio (CABLE Input)")
                            .on_hover_text("Combines your voice with music on CABLE Output while still saving spotless unmixed voice WAVs.");
                        if self.stream.mix_mic {
                            ui.label("Mic gain:");
                            ui.add(egui::Slider::new(&mut self.stream.mix_gain, 0.2..=2.0).fixed_decimals(2));
                        }
                    });
                    let cable_note = if self.has_cable() {
                        "Wear headphones so game/music stay out of your recorded voice WAVs. No face cam is used."
                    } else {
                        "CABLE Input not found; clean voice + game/chat logging will still record offline cleanly."
                    };
                    if self.has_cable() {
                        ui.horizontal(|ui| {
                            theme::pill(ui, "Headphones recommended · No face cam", theme::MUTED);
                            theme::help_tip(ui, cable_note);
                        });
                    } else {
                        ui.label(theme::small(cable_note));
                    }
                }
                ui.horizontal_wrapped(|ui| {
                    ui.label("Viewers:");
                    ui.radio_value(&mut self.stream.real, false, "Made up, to practice");
                    ui.radio_value(&mut self.stream.real, true, "Real, from my TikTok LIVE");
                });
                ui.horizontal_wrapped(|ui| {
                    if self.stream.real {
                        let label = ui.label("Your TikTok name:");
                        let field = ui.add(egui::TextEdit::singleline(&mut self.settings.tiktok).desired_width(180.0).char_limit(80)).labelled_by(label.id);
                        if field.lost_focus() {
                            self.save_settings();
                        }
                    } else {
                        Self::crowd_picker(ui, &mut self.stream.crowd);
                        if !self.stream.collect_me {
                            let mut comments = !self.stream.no_comments;
                            if ui.checkbox(&mut comments, "Fake chat comments").on_hover_text("People ask and say things, and Luro answers the ones everybody would react to.").changed() {
                                self.stream.no_comments = !comments;
                            }
                        }
                    }
                });
                if self.stream.real {
                    ui.label(theme::small(if self.stream.collect_me {
                        "Logs real TikTok comments, gifts, follows, and joins live alongside your voice and gameplay."
                    } else {
                        "Every gift sets off an event by its coins, and Luro answers the comments that everybody would react to. No password needed. The connection goes through Euler Stream, a free service that only gets this name."
                    }));
                }
                ui.horizontal_wrapped(|ui| {
                    ui.label("Shape:");
                    ui.radio_value(&mut self.stream.picture.tall, true, "Upright, for TikTok");
                    ui.radio_value(&mut self.stream.picture.tall, false, "Wide");
                });
                ui.horizontal_wrapped(|ui| {
                    ui.label("Show it in:");
                    ui.radio_value(&mut self.stream.picture.elsewhere, false, "A window");
                    ui.radio_value(&mut self.stream.picture.elsewhere, true, "OBS or TikTok LIVE Studio");
                    if self.stream.picture.tall && !self.stream.picture.elsewhere {
                        ui.checkbox(&mut self.stream.picture.buttons, "Show where TikTok's buttons go");
                    }
                });
                if !self.stream.collect_me && self.has_cable() {
                    ui.checkbox(&mut self.stream.mic, "Send my voice as a separate mic").on_hover_text("Only needed if your stream program does not play the sound of a web page. Pick \"CABLE Output\" as the microphone there.");
                }
            });
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                if self.stream.collector.is_some() {
                    theme::pill(ui, "Collecting Live Data", theme::ACCENT);
                    stop = ui.add(egui::Button::new("Stop & ingest stream").min_size(vec2(170.0, 34.0))).clicked();
                } else if let Some(t) = &self.stream.talk {
                    if t.ready {
                        theme::pill(ui, "Talking", theme::ACCENT);
                    } else {
                        ui.spinner();
                        ui.label("Luro and your voice are waking up");
                    }
                    stop = ui.add(egui::Button::new("Stop the stream").min_size(vec2(0.0, 34.0))).clicked();
                } else if self.stream.collect_me {
                    let free = self.train.running.is_none() && self.stream.ingest.is_none();
                    start_me = ui.add_enabled(free, theme::primary("Start live collection stream").min_size(vec2(220.0, 34.0)))
                        .on_disabled_hover_text("Wait until training or session ingest completes.").clicked();
                    theme::help_tip(ui, "Records clean mic WAV clips, live chat/events, comment/gift reply pairs, and labeled tabular gameplay (Strimmer / Leaf Blower).");
                } else {
                    let busy = self.train.running.is_some();
                    start = ui.add_enabled(!busy, egui::Button::new("Start the stream").min_size(vec2(150.0, 34.0))).on_disabled_hover_text("Wait until the voice training is done.").clicked();
                    theme::help_tip(ui, "Uses about 10 GB of graphics memory, so close other games first. Nothing goes online by itself.");
                }
            });
            if let Some(st) = self.stream.collector.as_ref().map(|c| c.stats()) {
                self.stream.held_mic_level = (self.stream.held_mic_level * 0.85).max(st.mic_level);
                self.stream.held_mix_level = (self.stream.held_mix_level * 0.85).max(st.mixed_level);
                ui.add_space(6.0);
                theme::subtle_card(ui).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.horizontal_wrapped(|ui| {
                        ui.label(theme::bold(format!("Session {}", st.session_id)));
                        theme::pill(ui, format!("{:.0}s", st.session_seconds), theme::MUTED);
                        theme::pill(ui, format!("{} clips", st.clips_saved), theme::ACCENT);
                        theme::pill(ui, format!("{} chats", st.chats_seen), theme::BLUE);
                        theme::pill(ui, format!("{} gifts", st.gifts_seen), theme::WARN);
                        theme::pill(ui, format!("{} moments", st.moments_seen), theme::VIOLET);
                        theme::pill(ui, if st.sse_connected { "SSE connected" } else { "Waiting for game..." }, if st.sse_connected { theme::ACCENT } else { theme::MUTED });
                    });
                    ui.add_space(4.0);
                    ui.horizontal_wrapped(|ui| {
                        ui.label(theme::small("Clean mic:"));
                        theme::progress_colored(ui, (self.stream.held_mic_level * 2.5).clamp(0.0, 1.0), 130.0, 8.0, theme::ACCENT);
                        ui.label(theme::small("Stream mix:"));
                        theme::progress_colored(ui, (self.stream.held_mix_level * 2.5).clamp(0.0, 1.0), 130.0, 8.0, theme::BLUE);
                        if let Some(col) = &self.stream.collector {
                            let mut mix_on = st.mix_enabled;
                            if ui.checkbox(&mut mix_on, "Mix on").changed() {
                                self.stream.mix_mic = mix_on;
                                col.set_mix_enabled(mix_on);
                            }
                            if ui.add(egui::Slider::new(&mut self.stream.mix_gain, 0.2..=2.0).fixed_decimals(2)).changed() {
                                col.set_mix_gain(self.stream.mix_gain);
                            }
                        }
                    });
                    ui.label(theme::small(&st.mix_status));
                    for err in &st.errors {
                        ui.label(RichText::new(err).color(theme::WARN));
                    }
                    egui::CollapsingHeader::new("Test triggers (offline dry-run)").default_open(false).show(ui, |ui| {
                        ui.horizontal(|ui| {
                            let lbl = ui.label(theme::small("Send test chat (dry-run):"));
                            let field = ui.add(egui::TextEdit::singleline(&mut self.stream.comment).desired_width(260.0).char_limit(150)).labelled_by(lbl.id);
                            let clicked = ui.button("Send test chat").clicked();
                            let entered = field.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                            if (clicked || entered) && !self.stream.comment.trim().is_empty() {
                                let text = std::mem::take(&mut self.stream.comment);
                                if let Some(col) = &self.stream.collector {
                                    let sent = col.send_test_comment("tester", text.trim());
                                    self.check(sent);
                                }
                                field.request_focus();
                            }
                        });
                        ui.horizontal(|ui| {
                            let glbl = ui.label(theme::small("Send test gift (dry-run):"));
                            ui.add(egui::TextEdit::singleline(&mut self.stream.test_gift).desired_width(180.0).char_limit(60)).labelled_by(glbl.id);
                            if ui.button("Send test gift").clicked() && !self.stream.test_gift.trim().is_empty() {
                                let gift = self.stream.test_gift.trim().to_owned();
                                if let Some(col) = &self.stream.collector {
                                    let sent = col.send_test_gift("tester_gifter", &gift);
                                    self.check(sent);
                                }
                            }
                        });
                    });
                    for line in st.recent_feed.iter().rev().take(5) {
                        ui.label(theme::small(line));
                    }
                });
            }
            if let Some(job) = &self.stream.ingest {
                let st = job.status();
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label(if st.message.is_empty() { "Transcribing clips, attributing events, exporting tabular Parquet..." } else { &st.message });
                });
            } else if !self.stream.ingest_note.is_empty() {
                ui.add_space(4.0);
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new(&self.stream.ingest_note).color(theme::ACCENT));
                    if ui.button("Review live clips").clicked() {
                        self.data.view = DataView::NeedsReview;
                        self.tab = Tab::Data;
                    }
                    if ui.button("Train on collected data").clicked() {
                        self.tab = Tab::Train;
                    }
                });
            }
            if let Some(t) = self.stream.tiktok.as_ref().filter(|_| on && self.stream.real) {
                let color = if t.state == "live" { theme::ACCENT } else if t.state == "trouble" { theme::WARN } else { theme::MUTED };
                ui.label(RichText::new(t.told()).color(color));
            }
            if self.stream.picture.elsewhere && !self.stream.collect_me {
                self.stream_steps(ui);
            }
            if self.stream.talk.as_ref().is_some_and(|t| t.ready) {
                let label = ui.label(theme::small("Write a comment as a viewer"));
                let field = ui.add(egui::TextEdit::singleline(&mut self.stream.comment).desired_width(f32::INFINITY).char_limit(150)).labelled_by(label.id);
                if field.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) && !self.stream.comment.trim().is_empty() {
                    let text = std::mem::take(&mut self.stream.comment);
                    let sent = self.stream.talk.as_mut().map(|t| t.comment("you", text.trim()));
                    self.check(sent.transpose());
                    field.request_focus();
                }
            }
            if !self.stream.trouble.is_empty() {
                ui.label(RichText::new(&self.stream.trouble).color(theme::WARN));
            }
        });
        if self.stream.collect_me {
            ui.add_space(8.0);
            theme::card(ui).show(ui, |ui| {
                ui.set_width(ui.available_width());
                self.my_lives_progress_section(ui);
            });
        }
        ui.add_space(8.0);
        theme::card(ui).show(ui, |ui| {
            ui.set_width(ui.available_width());
            self.music_section(ui);
        });
        if quick {
            self.stream.picture = Picture { tall: true, buttons: false, elsewhere: true };
            self.stream.mic = false; // one link carries everything
            self.stream.real = true; // made-up gifts and comments have no place in a LIVE
            ui.ctx().copy_text(TIKTOK_LINK.into());
        }
        if start || quick {
            self.start_stream();
        }
        if start_me {
            self.start_live_collect_stream();
        }
        if quick && self.stream.talk.is_some() && crate::obs::ready(self.lib.dir()) {
            let opened = crate::obs::open();
            self.check(opened);
        }
        if quick && self.stream.talk.is_some() && self.stream.music.is_none() && !self.settings.music.is_empty() && self.has_cable() {
            self.play_music();
        }
        if stop {
            self.stop_stream();
        }
        ui.add_space(8.0);
        for s in self.stream.said.iter().rev().take(SHOWN) {
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new(about(&s.about)).color(color(&s.about))).on_hover_text(&s.to);
                ui.label(&s.text);
            });
        }
    }

    /// How to get the running stream into TikTok LIVE Studio or OBS.
    fn stream_steps(&self, ui: &mut Ui) {
        let size = if self.stream.picture.tall { "720 wide, 1280 high" } else { "1920 wide, 1080 high" };
        ui.add_space(6.0);
        ui.label(theme::bold("In TikTok LIVE Studio"));
        if crate::obs::ready(self.lib.dir()) {
            ui.label(theme::small("OBS passes the picture on, which is smoother than a link. Quick start opens it for you. Steps 1 and 2 are only needed once."));
            ui.label("1. Click Add source, then Camera, and pick OBS Virtual Camera with 1080x1920 and 60 FPS. Pull its edges until it covers the whole picture.");
            ui.label("2. Pick CABLE Output as the microphone, and turn noise reduction off. It carries the game, your voice and your music.");
            ui.label("3. Turn on the AI-generated label, because the voice is a clone. Then press Go LIVE when you are ready.");
            ui.label(theme::small("No picture? Press Start Virtual Camera in OBS. Do not add the link as well, or everything is there twice."));
            self.gift_list(ui);
            egui::CollapsingHeader::new("Use a link instead").show(ui, |ui| self.link_steps(ui, size));
        } else {
            self.link_steps(ui, size);
            self.gift_list(ui);
        }
        if !self.stream.real && (self.stream.crowd > 0 || !self.stream.no_comments) {
            ui.label(RichText::new("These gifts and comments are made up. Before you go live, set Viewers to Real.").color(theme::WARN));
        }
        egui::CollapsingHeader::new("Use OBS instead").show(ui, |ui| {
            ui.label("Add these two links as two browser sources, and tick \"Control audio via OBS\" for both. Then the game and your voice each have their own volume, and you can add music next to them.");
            for (name, link) in [("Game", format!("{STREAM_LINK}?sound=game")), ("Voice", STREAM_LINK.replace("/stream", "/voice"))] {
                ui.horizontal_wrapped(|ui| {
                    ui.label(name);
                    copy_row(ui, name, &link);
                });
            }
            ui.label(theme::small(format!("Size: {size}")));
        });
    }

    fn gift_list(&self, ui: &mut Ui) {
        ui.horizontal_wrapped(|ui| {
            ui.label("For your viewer wishes:");
            ui.hyperlink_to("What each gift does", STREAM_LINK.replace("/stream", "/gifts"));
        });
    }

    fn link_steps(&self, ui: &mut Ui, size: &str) {
        ui.label(theme::small("Steps 1 to 4 are only needed once. The link works as long as this hub is open, and shows whichever game you start here."));
        ui.label("1. Click Add source, then Link.");
        ui.horizontal_wrapped(|ui| {
            ui.label("2. Paste this link:");
            copy_row(ui, "TikTok LIVE Studio", TIKTOK_LINK);
        });
        ui.label(format!("3. Turn on Custom resolution: {size}. Then pull its edges until it covers the whole picture."));
        ui.label("4. Mute the microphone there, or viewers hear your room too. For music, pick CABLE Output as the microphone instead.");
        ui.label("5. Turn on the AI-generated label, because the voice is a clone. Then press Go LIVE when you are ready.");
        ui.label(theme::small("Picture black? Nothing is running yet: press Quick start, and it appears by itself. If it stays black, remove the link there and add it once more."));
    }

    /// Music from one program, like Spotify, on the cable's microphone. The owner sets how loud it is.
    fn music_section(&mut self, ui: &mut Ui) {
        ui.label(theme::bold("Music"));
        if !self.has_cable() {
            ui.label("Music needs the free VB-CABLE. You can set it up on the left, under Microphone for OBS.");
            return;
        }
        ui.label(theme::muted("Pick the program that plays your music. Only that program goes to the stream, and you still hear it yourself."));
        if self.stream.apps.is_none() {
            let found = crate::music::apps();
            self.stream.apps = Some(self.check(found).unwrap_or_default());
        }
        let (mut save, mut again) = (false, false);
        ui.horizontal_wrapped(|ui| {
            let name = if self.settings.music.is_empty() { "Pick a program" } else { &self.settings.music };
            egui::ComboBox::from_id_salt("music").width(200.0).selected_text(name.to_owned()).show_ui(ui, |ui| {
                for a in self.stream.apps.iter().flatten() {
                    let shown = if a.playing { format!("{} (playing)", a.name) } else { a.name.clone() };
                    save |= ui.selectable_value(&mut self.settings.music, a.name.clone(), shown).changed();
                }
            });
            again = ui.button("Look again").on_hover_text("Open your music and press play first. Then it is in the list.").clicked();
            let label = ui.label("Volume");
            let mut percent = self.settings.music_volume * 100.0;
            let slider = ui.add(egui::Slider::new(&mut percent, 0.0..=100.0).suffix("%").fixed_decimals(0)).labelled_by(label.id);
            if slider.changed() {
                self.settings.music_volume = percent / 100.0;
                if let Some(m) = &self.stream.music {
                    m.set_volume(self.settings.music_volume);
                }
            }
            save |= slider.drag_stopped() || slider.lost_focus();
        });
        if again {
            self.stream.apps = None;
        }
        if save {
            self.save_settings();
            if self.stream.music.is_some() {
                self.play_music(); // another program was picked while it plays
            }
        }
        match self.stream.music.as_ref().map(|m| (m.why(), m.level())) {
            None => {
                if ui.add_enabled(!self.settings.music.is_empty(), egui::Button::new("Send music to the stream").min_size(vec2(190.0, 34.0))).on_disabled_hover_text("Pick a program first.").clicked() {
                    self.play_music();
                }
            }
            Some((why, level)) => {
                ui.horizontal_wrapped(|ui| {
                    if ui.add(egui::Button::new("Stop the music").min_size(vec2(0.0, 34.0))).clicked() {
                        self.stream.music = None;
                    }
                    if why.is_empty() {
                        theme::progress_colored(ui, level.clamp(0.0, 1.0).sqrt(), 160.0, 8.0, theme::ACCENT);
                        ui.label(if level > 0.0005 { "Going to the stream" } else { "Connected, but it is silent. Press play there" });
                    } else {
                        ui.spinner();
                        ui.label(RichText::new(why).color(theme::WARN));
                    }
                });
                ui.ctx().request_repaint_after(Duration::from_millis(80));
            }
        }
        ui.label("In TikTok LIVE Studio, pick CABLE Output as the microphone, unmute it, and turn its noise reduction off, or it eats the music.");
        ui.label(theme::small("Music in a browser tab works too, but then everything that browser plays is heard. TikTok can mute or end a live for music you have no rights to."));
    }

    fn play_music(&mut self) {
        self.stream.music = None; // the old one lets go of the cable first
        let cable = crate::audio::speakers();
        let cable = self.check(cable).and_then(|all| all.into_iter().find(crate::audio::Speaker::is_cable));
        match cable {
            Some(to) => self.stream.music = Some(crate::music::Music::start(&self.settings.music, &to, self.settings.music_volume)),
            None => self.say("VB-CABLE is not connected."),
        }
    }

    pub(super) fn start_stream(&mut self) {
        // The talker brings its own Luro and voice, and two of each would not fit on the graphics card.
        self.turn_voice_off();
        self.live.brain = None;
        let Some(voice) = self.voice_file() else {
            return self.say("Train your voice first. The stream talks with your own voice.");
        };
        let name = self.settings.tiktok.trim().to_owned();
        if self.stream.real && name.is_empty() {
            return self.say("Type your TikTok name first, so your viewers' gifts and comments can come in.");
        }
        self.save_settings();
        self.stream.tiktok = None;
        let _ = std::fs::remove_file(TikTok::file(self.lib.dir())); // from the last stream
        let mic = self.stream.mic && self.has_cable();
        let outputs: &[&str] = if mic { &["CABLE Input"] } else { &[] };
        let chat = if self.stream.no_comments || self.stream.real { None } else {
            let file = self.chat_file();
            self.check(file)
        };
        self.stream.said.clear();
        self.stream.trouble.clear();
        let started = Talk::start(self.lib.dir(), &voice, outputs, mic && !self.settings.mute_headphones, chat.as_deref());
        self.stream.talk = self.check(started);
        if self.stream.talk.is_some() {
            let (crowd, real) = if self.stream.real { (0, Some(name.as_str())) } else { (self.stream.crowd, None) };
            self.watch_stream(GAMES[self.stream.game].0, crowd, self.stream.picture, real);
        }
    }

    pub(super) fn start_live_collect_stream(&mut self) {
        self.turn_voice_off();
        self.live.brain = None;
        self.collect.test = None;
        if GAMES[self.stream.game].0 == "dropper" {
            self.stream.game = GAMES.iter().position(|g| g.0 != "dropper").unwrap_or(1);
        }
        if self.settings.mic_id.is_empty() {
            let found = self.check(mics()).unwrap_or_default();
            if let Some(first) = found.first() {
                self.settings.mic_id = first.id.clone();
            }
            self.collect.mics = Some(found);
        }
        if self.settings.mic_id.is_empty() {
            return self.say("Select a microphone first to record your live voice.");
        }
        let name = self.settings.tiktok.trim().to_owned();
        if self.stream.real && name.is_empty() {
            return self.say("Type your TikTok name first, or switch Viewers to Made up for an offline dry run.");
        }
        self.save_settings();
        self.stream.tiktok = None;
        self.stream.ingest_note.clear();
        self.stream.trouble.clear();
        self.stream.held_mic_level = 0.0;
        self.stream.held_mix_level = 0.0;
        let _ = std::fs::remove_file(TikTok::file(self.lib.dir()));

        let cable = self.cable_speaker();
        let cfg = LiveCollectConfig {
            data_dir: self.lib.dir().to_path_buf(),
            mic_id: self.settings.mic_id.clone(),
            cable_speaker_id: cable.as_ref().map(|c| c.id.clone()),
            cable_speaker_name: cable.map_or_else(|| "CABLE Input".into(), |c| c.name),
            mix_to_cable: self.stream.mix_mic,
            mix_gain: self.stream.mix_gain,
            watch_port: WATCH_PORT,
        };
        let started = LiveCollector::start(cfg);
        self.stream.collector = self.check(started);
        if let Some(col) = &self.stream.collector {
            let sid = col.session_id.clone();
            let (crowd, real) = if self.stream.real { (0, Some(name.as_str())) } else { (self.stream.crowd, None) };
            let opened = self.watch_live_collect(GAMES[self.stream.game].0, crowd, self.stream.picture, real, &sid);
            if !opened {
                if let Some(c) = self.stream.collector.take() {
                    let _ = c.stop(&mut self.lib);
                }
            }
        }
    }

    pub(super) fn stop_stream(&mut self) {
        self.stream.talk = None;
        self.stream.live_progress = None;
        self.close_game();
        if let Some(col) = self.stream.collector.take() {
            let stats = col.stop(&mut self.lib);
            let job = LiveIngestJob::start(self.lib.dir(), &stats.session_id);
            self.stream.ingest = self.check(job);
            if self.stream.ingest.is_none() {
                self.stream.ingest_note = format!("Saved {} clips from {}; review them in Data -> Needs review.", stats.clips_saved, stats.session_id);
            }
        }
    }

    pub(super) fn run_stream(&mut self, ctx: &egui::Context) {
        if let Some(col) = &mut self.stream.collector {
            if !col.poll(&mut self.lib).is_empty() {
                self.stream.live_progress = None;
            }
            if self.stream.real && self.stream.looked.is_none_or(|t| t.elapsed() > Duration::from_secs(1)) {
                self.stream.looked = Some(Instant::now());
                self.stream.tiktok = TikTok::read(self.lib.dir()).or(self.stream.tiktok.take());
            }
            ctx.request_repaint_after(Duration::from_millis(60));
        }
        if let Some(job) = &mut self.stream.ingest {
            if let Some(ok) = job.try_wait() {
                let st = job.status();
                self.stream.ingest = None;
                self.stream.live_progress = None;
                if ok {
                    let _ = self.lib.reload();
                    self.stream.ingest_note = if st.message.is_empty() { "Live stream clips & tabular RL tables processed.".into() } else { st.message };
                    self.say(self.stream.ingest_note.clone());
                } else {
                    self.stream.ingest_note = "Post-stream ingest finished with errors. Check session log.".into();
                }
            } else {
                ctx.request_repaint_after(Duration::from_millis(300));
            }
        }
        let Some(talk) = &mut self.stream.talk else { return };
        let ready = talk.ready;
        if self.stream.real && self.stream.looked.is_none_or(|t| t.elapsed() > Duration::from_secs(1)) {
            self.stream.looked = Some(std::time::Instant::now());
            self.stream.tiktok = TikTok::read(self.lib.dir()).or(self.stream.tiktok.take());
        }
        for event in talk.poll() {
            match event {
                Event::Ready => {}
                Event::Said(s) => {
                    self.stream.trouble.clear();
                    self.stream.said.push(s);
                }
                Event::Trouble(why) => self.stream.trouble = format!("One line did not work out. {why}"),
                Event::Crashed(why) => {
                    self.stream.talk = None;
                    self.check::<()>(Err(anyhow::anyhow!("The talking stopped. {why}")));
                    return;
                }
            }
        }
        ctx.request_repaint_after(Duration::from_millis(if ready { 100 } else { 300 }));
    }
    /// Shows collected examples, minutes, targets, charts, and performance-by-amount tiers for My Lives.
    fn my_lives_progress_section(&mut self, ui: &mut Ui) {
        if self.stream.live_progress.as_ref().is_none_or(|(t, _)| t.elapsed() > Duration::from_secs(2)) {
            self.stream.live_progress = Some((Instant::now(), LiveCollectionProgress::read(&self.lib)));
        }
        let refresh = if let Some((_, p)) = &self.stream.live_progress {
            render_my_lives_progress(ui, p, &mut self.stream.chart_pie_mode)
        } else {
            false
        };
        if refresh {
            self.stream.live_progress = None;
        }
    }
}

fn render_my_lives_progress(ui: &mut Ui, p: &LiveCollectionProgress, pie_mode: &mut bool) -> bool {
    let mut refresh = false;
    ui.horizontal_wrapped(|ui| {
        ui.label(theme::bold("My Lives Collection Progress & Goals").size(16.0));
        theme::pill(ui, format!("Live saved: {} ({})", p.live_clips, theme::clock(p.live_seconds)), theme::ACCENT);
        theme::help_tip(ui, "Combines live stream captures and studio sessions. Hover any slice, bar, or notch on a progress bar to inspect milestone targets.");
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            refresh = ui.small_button("Refresh counters").clicked();
            ui.selectable_value(pie_mode, true, "Pie");
            ui.selectable_value(pie_mode, false, "Donut");
        });
    });
    ui.add_space(6.0);

    // Overall Analytics Row: Left = Mix Pie/Donut Chart, Right = 7-Mood Vertical Goal Graph
    let voice_share = (p.voice_seconds / p.voice_target_seconds.max(1.0)).clamp(0.0, 1.0);
    let pair_have: u32 = p.chat_gift_sections.iter().map(|s| s.examples).sum();
    let pair_want: u32 = p.chat_gift_sections.iter().map(|s| s.target_examples).sum();
    let pair_share = (pair_have as f32 / pair_want.max(1) as f32).clamp(0.0, 1.0);
    let react_share = (p.reaction_examples as f32 / p.reaction_target_examples.max(1) as f32).clamp(0.0, 1.0);
    let game_have: f32 = p.games.iter().map(|g| g.minutes).sum();
    let game_want: f32 = p.games.iter().map(|g| g.target_minutes).sum();
    let game_share = (game_have / game_want.max(1.0)).clamp(0.0, 1.0);
    let readiness_pct = ((voice_share + pair_share + react_share + game_share) / 4.0 * 100.0).round();

    let mix_slices = vec![
        theme::ChartSlice {
            label: "Voice & Moods".into(),
            value: p.voice_examples.max(0) as f32 + (p.voice_seconds / 60.0),
            color: theme::ACCENT,
            detail: format!("{} ex · {} / {}", p.voice_examples, theme::clock(p.voice_seconds), theme::clock(p.voice_target_seconds)),
        },
        theme::ChartSlice {
            label: "Comments & Gifts".into(),
            value: pair_have as f32,
            color: theme::BLUE,
            detail: format!("{pair_have} / {pair_want} Q&A & picker choices"),
        },
        theme::ChartSlice {
            label: "Reactions".into(),
            value: p.reaction_examples as f32,
            color: theme::VIOLET,
            detail: format!("{} / {} reaction clips ({}/9 own-style)", p.reaction_examples, p.reaction_target_examples, p.reaction_own_unlocked),
        },
        theme::ChartSlice {
            label: "Games RL".into(),
            value: game_have * 4.0,
            color: theme::WARN,
            detail: format!("{game_have:.1} / {game_want:.0} min across Strimmer & Leaf Blower"),
        },
    ];

    ui.columns(2, |cols| {
        theme::subtle_card(&cols[0]).show(&mut cols[0], |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(theme::bold("Collection Mix & Readiness"));
                theme::help_tip(ui, "Distribution of training material collected across Voice, Chat/Gifts, Reactions, and Gameplay.");
            });
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                let inner = if *pie_mode { 0.0 } else { 0.58 };
                theme::sector_chart(ui, 118.0, inner, &format!("{readiness_pct:.0}%"), "OVERALL", &mix_slices);
                ui.add_space(8.0);
                theme::chart_legend(ui, &mix_slices);
            });
        });

        theme::subtle_card(&cols[1]).show(&mut cols[1], |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(theme::bold("Voice Moods vs Goal"));
                theme::help_tip(ui, "Progress of each mood toward its target minutes (55m total). Hover bars for exact counts.");
            });
            ui.add_space(4.0);
            let mood_bars: Vec<_> = p
                .moods
                .iter()
                .enumerate()
                .map(|(i, m)| {
                    let short = match m.mood {
                        "laughing" => "Laugh",
                        "annoyed" => "Annoy",
                        "sarcastic" => "Sarc",
                        "shocked" => "Shock",
                        "serious" => "Ser",
                        other => &other[..other.len().min(5)],
                    };
                    theme::BarEntry {
                        label: theme::title_case(short),
                        share: m.seconds / m.target_seconds.max(1.0),
                        value_label: format!("{} / {}", theme::clock(m.seconds), theme::clock(m.target_seconds)),
                        color: theme::CHART_PALETTE[i % theme::CHART_PALETTE.len()],
                        tooltip: format!("{} examples collected for {}", m.examples, m.mood),
                    }
                })
                .collect();
            theme::vertical_bar_chart(ui, 118.0, &mood_bars);
        });
    });
    ui.add_space(8.0);

    // 1. Voice & Moods
    theme::subtle_card(ui).show(ui, |ui| {
        ui.set_width(ui.available_width());
        progress_header(
            ui,
            "Voice & Moods",
            format!("{} examples  ·  {} / {}", p.voice_examples, theme::clock(p.voice_seconds), theme::clock(p.voice_target_seconds)),
            p.voice_seconds >= p.voice_target_seconds,
            true,
            Some("Milestones: 5:00 trainable baseline · 18:20 Part 1 solid cadence · 36:40 Part 2 expressive range · 55:00 full 7 moods"),
        );
        theme::milestone_bar(
            ui,
            voice_share,
            ui.available_width(),
            theme::ACCENT,
            &[(5.0 / 55.0, "5m: Voice cloning minimum"), (18.33 / 55.0, "18m: Part 1 solid clone"), (36.67 / 55.0, "37m: Part 2 expressive moods"), (1.0, "55m: Full 7-mood target")],
            p.voice_tier,
        );
        ui.add_space(3.0);
        ui.horizontal_wrapped(|ui| {
            theme::pill(ui, p.voice_tier, if p.voice_seconds >= 300.0 { theme::ACCENT } else { theme::WARN });
        });
        egui::CollapsingHeader::new("Mood breakdown (7 moods)").id_salt("my-lives-moods").default_open(false).show(ui, |ui| {
            for (i, m) in p.moods.iter().enumerate() {
                progress_header(
                    ui,
                    &theme::title_case(m.mood),
                    format!("{} ex  ·  {} / {}", m.examples, theme::clock(m.seconds), theme::clock(m.target_seconds)),
                    m.seconds >= m.target_seconds,
                    false,
                    None,
                );
                theme::progress_colored(ui, m.seconds / m.target_seconds.max(1.0), ui.available_width(), 6.0, theme::CHART_PALETTE[i % theme::CHART_PALETTE.len()]);
            }
        });
    });
    ui.add_space(6.0);

    // 2. Comments, Gifts & Comment Picker
    theme::subtle_card(ui).show(ui, |ui| {
        ui.set_width(ui.available_width());
        ui.horizontal(|ui| {
            ui.label(theme::bold("Comments, Gifts & Comment Picker"));
            theme::help_tip(ui, "6+ pairs stops falling back to starter prompts; 25-40+ builds rich variety; 150+ unlocks strong chat LoRA fine-tuning; 200 picks calibrates viewer message selection.");
        });
        ui.add_space(4.0);
        for (idx, row) in p.chat_gift_sections.iter().enumerate() {
            progress_header(
                ui,
                row.name,
                format!("{} / {} examples", row.examples, row.target_examples),
                row.examples >= row.target_examples,
                false,
                Some(&row.detail),
            );
            let (col, marks): (Color32, &[(f32, &str)]) = match idx {
                0 => (theme::BLUE, &[(6.0 / 150.0, "6: Own chat replies"), (25.0 / 150.0, "25: Solid slang/comebacks"), (75.0 / 150.0, "75: Strong few-shot"), (1.0, "150: LoRA fine-tune ready")]),
                1 => (theme::WARN, &[(6.0 / 40.0, "6: Own gift thanks"), (15.0 / 40.0, "15: Scales by coins"), (1.0, "40: Full gift variety")]),
                _ => (theme::VIOLET, &[(20.0 / 200.0, "20: Early personalization"), (75.0 / 200.0, "75: Calibrated filter"), (1.0, "200: Full picker target")]),
            };
            theme::milestone_bar(ui, row.examples as f32 / row.target_examples.max(1) as f32, ui.available_width(), col, marks, row.tier);
            ui.horizontal_wrapped(|ui| {
                theme::pill(ui, row.tier, if row.examples >= 6 { col } else { theme::MUTED });
            });
            ui.add_space(3.0);
        }
    });
    ui.add_space(6.0);

    // 3. Event & Chat Reactions (9 categories + bar graph + collapsible details)
    theme::subtle_card(ui).show(ui, |ui| {
        ui.set_width(ui.available_width());
        progress_header(
            ui,
            &format!("Event & Chat Reactions ({}/9 own-style >= 6)", p.reaction_own_unlocked),
            format!("{} / {} ex  ·  {}", p.reaction_examples, p.reaction_target_examples, theme::clock(p.reaction_seconds)),
            p.reaction_examples >= p.reaction_target_examples,
            true,
            Some("6+ examples per category replaces starter prompts with your own style; 50%+ stabilizes phrasing; 100% avoids repetition."),
        );
        let react_bars: Vec<_> = p
            .reactions
            .iter()
            .enumerate()
            .map(|(i, r)| {
                let short = match r.name {
                    "Normal chat" => "Norm",
                    "Opinions" => "Opin",
                    "Gifts and follows" => "Gifts",
                    "Bad game moments" => "Bad",
                    "Good game moments" => "Good",
                    "Teasing chat" => "Tease",
                    "Game suggestions" => "Sugg",
                    "Trolls" => "Troll",
                    "Dodging politics" => "Polit",
                    other => other,
                };
                theme::BarEntry {
                    label: short.into(),
                    share: r.examples as f32 / r.target_examples.max(1) as f32,
                    value_label: format!("{} / {} ex ({})", r.examples, r.target_examples, theme::clock(r.seconds)),
                    color: if r.examples >= 6 { theme::CHART_PALETTE[i % theme::CHART_PALETTE.len()] } else { theme::MUTED },
                    tooltip: r.tier.into(),
                }
            })
            .collect();
        theme::vertical_bar_chart(ui, 88.0, &react_bars);
        egui::CollapsingHeader::new("All 9 reaction categories").id_salt("my-lives-reactions").default_open(true).show(ui, |ui| {
            for r in &p.reactions {
                progress_header(
                    ui,
                    r.name,
                    format!("{} / {} ex  ·  {}", r.examples, r.target_examples, theme::clock(r.seconds)),
                    r.examples >= r.target_examples,
                    false,
                    Some(r.tier),
                );
                theme::progress_colored(ui, r.examples as f32 / r.target_examples.max(1) as f32, ui.available_width(), 5.5, if r.examples >= 6 { theme::ACCENT } else { theme::BLUE });
            }
        });
    });
    ui.add_space(6.0);

    // 4. Gameplay RL & Labeled Maps (Strimmer & Leaf Blower)
    theme::subtle_card(ui).show(ui, |ui| {
        ui.set_width(ui.available_width());
        ui.horizontal(|ui| {
            ui.label(theme::bold("Gameplay RL & Labeled Maps"));
            theme::help_tip(ui, "3:00 unlocks human imitation of wall/dip/obstacle spacing; 10:00 hits the per-game goal; 30:00+ adds mastery against rapid event spikes.");
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                theme::pill(ui, format!("{} Parquet tables", p.tabular_files), theme::BLUE);
            });
        });
        ui.add_space(4.0);
        for g in &p.games {
            progress_header(
                ui,
                &format!("{} (RL & maps)", g.name),
                format!("{} sessions  ·  {} / {}", g.sessions, theme::clock(g.minutes * 60.0), theme::clock(g.target_minutes * 60.0)),
                g.minutes >= g.target_minutes,
                false,
                None,
            );
            theme::milestone_bar(
                ui,
                g.minutes / g.target_minutes.max(1.0),
                ui.available_width(),
                if g.minutes >= 3.0 { theme::ACCENT } else { theme::WARN },
                &[(0.3, "3:00: Human imitation unlocked"), (1.0, "10:00: Obstacle & event goal")],
                g.tier,
            );
            ui.horizontal_wrapped(|ui| {
                theme::pill(ui, g.tier, if g.minutes >= 3.0 { theme::ACCENT } else { theme::MUTED });
            });
            ui.add_space(2.0);
        }
    });
    refresh
}

fn progress_header(ui: &mut Ui, label: &str, right: String, done: bool, bold_label: bool, tip: Option<&str>) {
    ui.horizontal(|ui| {
        if bold_label {
            ui.label(theme::bold(label));
        } else {
            ui.label(label);
        }
        if let Some(tip) = tip {
            theme::help_tip(ui, tip);
        }
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            ui.label(theme::small(right).color(if done { theme::ACCENT } else { theme::TEXT }));
        });
    });
}

fn about(what: &str) -> &str {
    match what {
        "gift" => "Gift",
        "streak over" => "Streak over",
        "crash" | "a shout" => "Crash",
        "record" => "Record",
        "level" => "Level",
        "survived" => "Survived",
        "pile" => "Many at once",
        "close" => "Almost out of time",
        "chat" => "Comment",
        "join" => "Welcome",
        "follow" => "Follow",
        _ => "Just talking",
    }
}

fn color(what: &str) -> Color32 {
    match what {
        "gift" => theme::WARN,
        "streak over" | "crash" | "a shout" | "pile" | "close" => theme::RED,
        "record" | "level" | "survived" => theme::ACCENT,
        _ => theme::MUTED,
    }
}

/// A link with a button that copies it.
fn copy_row(ui: &mut Ui, name: &str, link: &str) {
    ui.monospace(link);
    if ui.button("Copy").on_hover_text(format!("Copy the link for: {name}")).clicked() {
        ui.ctx().copy_text(link.into());
    }
}
