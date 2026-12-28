//! Sends one program into VB-CABLE for a few seconds and shows how loud it is: music_try <program> [seconds] [volume]
fn main() -> anyhow::Result<()> {
    for a in hub::music::apps()? {
        println!("{} {}", if a.playing { "plays " } else { "silent" }, a.name);
    }
    let Some(app) = std::env::args().nth(1) else { return Ok(()) };
    let number = |n| std::env::args().nth(n).and_then(|s| s.parse::<f32>().ok());
    let cable = hub::audio::speakers()?.into_iter().find(|s| s.is_cable()).ok_or_else(|| anyhow::anyhow!("VB-CABLE is not installed"))?;
    let music = hub::music::Music::start(&app, &cable, number(3).unwrap_or(0.5));
    for _ in 0..number(2).unwrap_or(5.0) as u32 * 2 {
        std::thread::sleep(std::time::Duration::from_millis(500));
        println!("{:.5} {}", music.level(), music.why());
    }
    Ok(())
}
