use egui::ColorImage;
use hub::face::{Face, Picture, Sound, Sync, looks};
use std::process::Command;
use std::sync::Arc;
use std::time::{Duration, Instant};

fn dot() -> Picture {
    Picture { image: Arc::new(ColorImage::from_rgb([1, 1], &[1, 2, 3])), face: Arc::new([0.0; 72]) }
}

fn second(id: u64) -> Sound {
    Sound { id, rate: 100, samples: vec![0.1; 100] }
}

/// Steps in fives of milliseconds and notes when each picture was shown and each sound played.
fn watch(s: &mut Sync, from: Instant, ms: std::ops::Range<u64>) -> (Vec<(u64, u32)>, Vec<(u64, u64)>) {
    let (mut pictures, mut sounds) = (vec![], vec![]);
    for t in ms.step_by(5) {
        let (sound, picture) = s.step(from + Duration::from_millis(t));
        pictures.extend(picture.map(|p| (t, p.0)));
        sounds.extend(sound.iter().map(|x| (t, x.id)));
    }
    (pictures, sounds)
}

#[test]
fn a_line_is_heard_with_its_own_first_picture() {
    let (mut s, t0) = (Sync::default(), Instant::now());
    for n in 0..5 { s.picture(n, 0, dot()); }
    s.hear(second(7), t0);
    let (seen, heard) = watch(&mut s, t0, 0..300);
    assert_eq!(seen.last().unwrap().1, 4);
    assert!(heard.is_empty() && s.is_waiting(), "nothing is heard before its picture is there");
    s.starts(7, 5, 0);
    for n in 5..60 { s.picture(n, 0, dot()); }
    let (seen, heard) = watch(&mut s, t0, 300..1300);
    assert_eq!(heard, [(300, 7)]);
    // The speakers need 60 ms, and then there is a picture every 40.
    assert_eq!(seen[0], (360, 5));
    assert!(seen.iter().enumerate().all(|(i, p)| p.1 == 5 + i as u32 && p.0.abs_diff(360 + 40 * i as u64) <= 5), "{seen:?}");
    assert!(!s.is_waiting());
}

#[test]
fn late_pictures_are_skipped_while_it_speaks_and_waited_for_while_it_is_quiet() {
    let (mut s, t0) = (Sync::default(), Instant::now());
    s.hear(second(1), t0);
    s.starts(1, 0, 0);
    for n in 0..5 { s.picture(n, 0, dot()); }
    watch(&mut s, t0, 0..500);
    // It is now at picture 11 of the sound. 5 to 12 arrive together, late.
    for n in 5..13 { s.picture(n, 0, dot()); }
    let (seen, _) = watch(&mut s, t0, 500..510);
    assert_eq!(seen, [(500, 11)]);
    assert_eq!(s.seen, (6, 6));
    // Long after the sound has ended nothing is skipped.
    watch(&mut s, t0, 510..2000);
    for n in 13..16 { s.picture(n, 0, dot()); }
    let (seen, _) = watch(&mut s, t0, 2000..2200);
    assert_eq!(seen.iter().map(|p| p.1).collect::<Vec<_>>(), [13, 14, 15]);
}

#[test]
fn a_second_line_waits_for_the_first_ones_pictures() {
    let (mut s, t0) = (Sync::default(), Instant::now());
    for id in [1, 2] { s.hear(second(id), t0); s.done(id); }
    s.starts(1, 0, 0);
    s.starts(2, 25, 0);
    for n in 0..60 { s.picture(n, 0, dot()); }
    let (seen, heard) = watch(&mut s, t0, 0..2200);
    assert_eq!(heard[0], (0, 1));
    assert!(heard[1].1 == 2 && (1000..1100).contains(&heard[1].0), "{heard:?}");
    assert!(seen.windows(2).all(|w| w[1].1 == w[0].1 + 1), "{seen:?}");
}

#[test]
fn stopping_drops_what_was_on_its_way() {
    let (mut s, t0) = (Sync::default(), Instant::now());
    s.hear(second(1), t0);
    s.starts(1, 0, 0);
    for n in 0..10 { s.picture(n, 0, dot()); }
    watch(&mut s, t0, 0..200);
    let shown = s.stop();
    assert_eq!(shown, 3);
    // Made before it heard the stop.
    s.picture(4, 0, dot());
    s.starts(1, 4, 0);
    s.hear(second(2), t0);
    assert_eq!(watch(&mut s, t0, 200..400), (vec![], vec![]));
    s.picture(4, 1, dot());
    assert_eq!(watch(&mut s, t0, 400..500).0[0].1, 4);
}

#[test]
fn a_line_is_heard_even_if_its_picture_never_comes() {
    let (mut s, t0) = (Sync::default(), Instant::now());
    s.hear(second(1), t0);
    let (_, heard) = watch(&mut s, t0, 0..7000);
    assert_eq!(heard, [(6005, 1)]);
    s.hear(second(2), t0);
    assert_eq!(s.release(), [second(2)], "and at once when the picture is put away");
}

fn python(code: &str) -> Command {
    let mut c = Command::new("python");
    c.args(["-I", "-c", code]);
    c
}

#[test]
fn pictures_come_through_the_pipe_and_a_crash_is_explained() {
    let dir = tempfile::tempdir().unwrap();
    let code = "import sys,json,struct\no=sys.stdout.buffer\ndef s(k,d): o.write(k+struct.pack('<I',len(d))+d); o.flush()\ns(b'J',json.dumps({'ready':True,'looks':['grey'],'size':[2,1]}).encode())\ns(b'P',struct.pack('<II',0,0)+struct.pack('<72f',*range(72))+bytes([255,0,0,0,0,255]))\ns(b'P',struct.pack('<II',1,0)+b'short')\nl=sys.stdin.readline()\nsys.exit('it read '+l.strip())";
    let mut f = Face::start_with(python(code), dir.path().join("log")).unwrap();
    let start = Instant::now();
    let mut seen = vec![];
    while f.over.is_none() && start.elapsed() < Duration::from_secs(20) {
        seen.extend(f.step(Instant::now()).1);
        std::thread::sleep(Duration::from_millis(5));
    }
    assert!(f.ready);
    assert_eq!(seen.len(), 1);
    let image = &seen[0].image;
    assert_eq!((image.resolution(), image.pixels()[0].r(), image.pixels()[1].b()), ([2, 1], 255, 255));
    assert_eq!((seen[0].face.len(), seen[0].face[0], seen[0].face[71]), (72, 0.0, 71.0));
    assert_eq!(f.over.as_deref(), Some(r#"it read {"shown":0}"#));
}

#[test]
fn the_filmed_outfit_comes_first() {
    let dir = tempfile::tempdir().unwrap();
    assert!(looks(dir.path()).is_empty());
    let live = hub::face::folder(dir.path());
    std::fs::create_dir_all(&live).unwrap();
    for (name, size) in [("black", 1), ("grey", 9), ("tan", 1), ("unfinished", 5)] {
        std::fs::write(live.join(format!("{name}.frames")), vec![0; size]).unwrap();
        if name != "unfinished" { std::fs::write(live.join(format!("{name}.npz")), "x").unwrap(); }
    }
    assert_eq!(looks(dir.path()), ["grey", "black", "tan"]);
}
