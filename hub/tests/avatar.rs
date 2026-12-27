//! The live body must land where the original body model puts it. Skipped where the owner's avatar has not been built.
use hub::avatar::{Avatar, FACE, Performer, mood_face, mouth};
use std::path::Path;

fn mine() -> Option<Avatar> {
    let file = Path::new(env!("CARGO_MANIFEST_DIR")).join("../data/avatar/live/avatar.bin");
    file.exists().then(|| Avatar::load(&file).unwrap())
}

#[test]
fn bones_and_skin_match_the_original() {
    let Some(a) = mine() else { return };
    let (bone, skin) = a.check();
    println!("bones {bone:.3} mm, skin {skin:.3} mm");
    assert!(bone < 0.05 && skin < 1.0, "bones {bone} mm, skin {skin} mm");
}

#[test]
fn movement_never_jumps_and_the_face_stays_in_range() {
    let Some(a) = mine() else { return };
    let mut p = Performer::new(&a);
    let mut last = a.joints(&p.step(&a, 1.0 / 60.0, None).body);
    let mut most = 0.0f32;
    for i in 0..1200 {
        if i % 200 == 50 {
            p.gesture(&a.poses[i / 200 % a.poses.len()].name.clone(), 1.5);
            p.mood = ["hype", "laughing", "annoyed", "sarcastic", "shocked", "chill"][i / 200 % 6].into();
        }
        let voice = (i % 300 > 150).then(|| mouth(&vec![0.2; 960], 24000));
        let f = p.step(&a, 1.0 / 60.0, voice);
        assert!(f.face.len() == FACE && f.face.iter().all(|v| (0.0..=1.0).contains(v)));
        let now = a.joints(&f.body);
        for (x, y) in now.iter().zip(&last) {
            most = most.max((0..3).map(|k| (x.at[k] - y.at[k]).powi(2)).sum::<f32>().sqrt());
        }
        last = now;
    }
    println!("fastest point: {most:.1} cm in one frame");
    assert!(most < 9.0, "{most} cm in one frame");
}

#[test]
fn the_mouth_opens_for_vowels_and_closes_for_silence() {
    let tone = |hz: &[f32]| (0..960).map(|i| hz.iter().map(|h| (std::f32::consts::TAU * h * i as f32 / 24000.0).sin()).sum::<f32>() * 0.15).collect::<Vec<_>>();
    let (ah, oo, ss) = (mouth(&tone(&[130.0, 750.0, 900.0]), 24000), mouth(&tone(&[130.0, 350.0, 250.0]), 24000), mouth(&tone(&[5000.0, 6000.0]), 24000));
    assert!(mouth(&[0.0; 960], 24000).open == 0.0);
    assert!(ah.open > 0.6 && ah.open > 2.0 * ss.open, "{ah:?} {ss:?}");
    assert!(oo.round > ah.round + 0.2, "{oo:?} {ah:?}");
    assert!(ss.wide > ah.wide + 0.3, "{ss:?} {ah:?}");
}

#[test]
fn every_mood_has_a_face() {
    for m in hub::model::MOODS {
        assert!(!mood_face(m).is_empty(), "{m}");
    }
}

#[test]
fn the_mesh_makes_the_face_of_the_live_picture() {
    let Some(a) = mine() else { return };
    let mut p = Performer::new(&a);
    p.mood = "laughing".into();
    let own = p.step(&a, 0.02, None).face;
    let wanted: Vec<f32> = (0..FACE).map(|i| (i as f32 * 0.7).sin() * 0.5).collect();
    p.follow = Some(wanted.clone().into());
    let near = |f: &[f32]| f.iter().zip(&wanted).map(|(a, b)| (a - b).abs()).fold(0.0, f32::max);
    let first = p.step(&a, 0.016, None).face;
    assert!(near(&first) < near(&own) && near(&first) > 0.05, "it glides there, without a jump");
    let settled = (0..20).map(|_| p.step(&a, 0.016, None).face).last().unwrap();
    assert!(near(&settled) < 0.01);
    p.follow = None;
    assert!(near(&p.step(&a, 0.016, None).face) > 0.1, "on its own it goes by its mood again");
}
