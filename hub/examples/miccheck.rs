//! Lists microphones and opens the first real one for a second. Reads the level only; no audio is kept.
fn main() -> anyhow::Result<()> {
    let mics = hub::audio::mics()?;
    for m in &mics {
        println!("{}{}{}", m.name, if m.is_default { "  [default]" } else { "" }, if m.looks_processed() { "  [software]" } else { "" });
    }
    let mic = &mics[0];
    let rec = hub::audio::Recorder::start(&mic.id, None)?;
    std::thread::sleep(std::time::Duration::from_millis(1200));
    println!("opened: {} at {} Hz, received {:.2} s, level above zero: {}, error: {:?}",
        mic.name, rec.sample_rate, rec.seconds(), rec.level() > 0.0, rec.error());
    rec.stop()
}
