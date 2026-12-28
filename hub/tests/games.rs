
#[test]
fn the_connection_to_a_real_live_is_told_in_plain_words() {
    use hub::games::TikTok;
    let dir = tempfile::tempdir().unwrap();
    assert!(TikTok::read(dir.path()).is_none());
    std::fs::create_dir_all(dir.path().join("games")).unwrap();
    std::fs::write(TikTok::file(dir.path()), r#"{"state":"live","why":"","gifts":3,"comments":12}"#).unwrap();
    assert_eq!(TikTok::read(dir.path()).unwrap().told(), "Connected to your LIVE: 3 gifts, 12 comments");
    std::fs::write(TikTok::file(dir.path()), r#"{"state":"waiting","why":"Waiting until you go live","gifts":0,"comments":0}"#).unwrap();
    assert_eq!(TikTok::read(dir.path()).unwrap().told(), "Waiting until you go live");
    std::fs::write(TikTok::file(dir.path()), "{").unwrap(); // half written
    assert!(TikTok::read(dir.path()).is_none());
}
