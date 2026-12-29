#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use anyhow::{Context, Result};
use hub::library::Library;
use hub::ui::HubApp;
use std::path::PathBuf;

/// `--data <folder>`, or a `data` folder beside the exe.
fn data_folder() -> Result<PathBuf> {
    let mut args = std::env::args().skip(1);
    while let Some(a) = args.next() {
        if a == "--data" {
            return Ok(args.next().context("--data needs a folder")?.into());
        }
    }
    Ok(std::env::current_exe()?.parent().context("no folder")?.join("data"))
}

fn main() {
    let opened = data_folder().and_then(|dir| Library::open(&dir));
    let lib = match opened {
        Ok(lib) => lib,
        Err(e) => return fail(&format!("The data folder could not be opened.\n\n{e:#}")),
    };
    let _door = hub::games::Door::open().ok(); // without Node there are no games either, and the Games tab says so
    let options = eframe::NativeOptions {
        // The avatar is drawn with OpenGL in the same window.
        renderer: eframe::Renderer::Glow,
        viewport: egui::ViewportBuilder::default().with_inner_size([1320.0, 860.0]).with_min_inner_size([1000.0, 640.0]),
        ..Default::default()
    };
    let run = eframe::run_native("lurostream", options, Box::new(|cc| Ok(Box::new(HubApp::new(&cc.egui_ctx, lib)))));
    if let Err(e) = run {
        fail(&format!("The window could not be opened.\n\n{e}"));
    }
}

fn fail(message: &str) {
    rfd::MessageDialog::new().set_level(rfd::MessageLevel::Error).set_title("lurostream").set_description(message).show();
}
