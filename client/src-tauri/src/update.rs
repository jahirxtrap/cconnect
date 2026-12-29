use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};

use serde::Serialize;
use tauri::ipc::Channel;
use tauri::{AppHandle, Manager, State};
use tauri_plugin_updater::{Error, Update, Updater, UpdaterExt};
use tokio::fs;

use crate::download::{Progress, save, text};
use crate::network;

const FOLDER: &str = "updates";
const PACKAGE: &str = "pkg";
const PARTIAL: &str = "part";
const RELEASE: &str = "json";

#[derive(Default)]
pub struct Updates {
    cancelled: AtomicBool,
}

#[derive(Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Outcome {
    Ready,
    Cancelled,
    Missing,
}

fn folder(app: &AppHandle) -> Result<PathBuf, String> {
    app.path().app_cache_dir().map(|dir| dir.join(FOLDER)).map_err(text)
}

fn safe(version: &str) -> bool {
    !version.is_empty() && version.chars().all(|c| c.is_ascii_alphanumeric() || c == '.' || c == '-')
}

fn file(app: &AppHandle, version: &str, kind: &str) -> Result<PathBuf, String> {
    if !safe(version) {
        return Err(format!("{version} is not a version"));
    }
    Ok(folder(app)?.join(format!("{version}.{kind}")))
}

fn numbers(version: &str) -> Vec<u64> {
    version.split(|c: char| !c.is_ascii_digit()).filter_map(|part| part.parse().ok()).collect()
}

fn stored_version(path: &Path) -> Option<&str> {
    path.file_stem().and_then(|stem| stem.to_str())
}

pub fn just_installed(app: &AppHandle) -> bool {
    let current = numbers(&app.package_info().version.to_string());
    let Ok(entries) = folder(app).and_then(|dir| std::fs::read_dir(dir).map_err(text)) else {
        return false;
    };
    let mut installed = false;
    for entry in entries.flatten() {
        let path = entry.path();
        let version = stored_version(&path).map(numbers);
        if version.as_ref().is_none_or(|version| *version <= current) {
            installed |= version.as_ref() == Some(&current);
            let _ = std::fs::remove_file(path);
        }
    }
    installed
}

async fn keep_only(app: &AppHandle, version: &str) -> Result<(), String> {
    let dir = folder(app)?;
    fs::create_dir_all(&dir).await.map_err(text)?;
    let mut entries = fs::read_dir(&dir).await.map_err(text)?;
    while let Some(entry) = entries.next_entry().await.map_err(text)? {
        let path = entry.path();
        if stored_version(&path) != Some(version) {
            let _ = fs::remove_file(path).await;
        }
    }
    Ok(())
}

fn updater(app: &AppHandle) -> Result<Updater, String> {
    app.updater_builder().configure_client(network::trusted).build().map_err(text)
}

async fn kept(app: &AppHandle) -> Result<Option<Update>, String> {
    let mut entries = fs::read_dir(folder(app)?).await.map_err(text)?;
    while let Some(entry) = entries.next_entry().await.map_err(text)? {
        let path = entry.path();
        if path.extension().is_some_and(|extension| extension == RELEASE) {
            let release = serde_json::from_slice(&fs::read(path).await.map_err(text)?).map_err(text)?;
            return updater(app)?.restore_update(release).map_err(text);
        }
    }
    Ok(None)
}

fn stored(app: &AppHandle, version: &str) -> bool {
    [PACKAGE, RELEASE].iter().all(|kind| file(app, version, kind).is_ok_and(|path| path.is_file()))
}

#[tauri::command]
pub fn update_ready(app: AppHandle, version: String) -> bool {
    stored(&app, &version)
}

#[tauri::command]
pub fn update_cancel(state: State<'_, Updates>) {
    state.cancelled.store(true, Ordering::SeqCst);
}

#[tauri::command]
pub async fn update_download(app: AppHandle, state: State<'_, Updates>, on_progress: Channel<Progress>) -> Result<Outcome, String> {
    state.cancelled.store(false, Ordering::SeqCst);
    let Some(update) = updater(&app)?.check().await.map_err(text)? else {
        return Ok(Outcome::Missing);
    };
    if stored(&app, &update.version) {
        return Ok(Outcome::Ready);
    }
    keep_only(&app, &update.version).await?;
    let partial = file(&app, &update.version, PARTIAL)?;
    let finished = save(&update.download_url, &update.headers, &partial, &state.cancelled, |progress| {
        let _ = on_progress.send(progress);
    })
    .await?;
    if !finished {
        return Ok(Outcome::Cancelled);
    }
    let bytes = fs::read(&partial).await.map_err(text)?;
    if let Err(error) = update.verify(&bytes) {
        let _ = fs::remove_file(&partial).await;
        return Err(error.to_string());
    }
    fs::write(file(&app, &update.version, RELEASE)?, update.raw_json.to_string()).await.map_err(text)?;
    fs::rename(&partial, file(&app, &update.version, PACKAGE)?).await.map_err(text)?;
    Ok(Outcome::Ready)
}

#[tauri::command]
pub async fn update_install(app: AppHandle) -> Result<(), String> {
    let update = kept(&app).await?.ok_or("no update is stored")?;
    let package = file(&app, &update.version, PACKAGE)?;
    let bytes = fs::read(&package).await.map_err(text)?;
    if let Err(error) = update.install(&bytes) {
        if matches!(error, Error::Minisign(_) | Error::SignatureUtf8(_)) {
            let _ = fs::remove_file(&package).await;
        }
        return Err(error.to_string());
    }
    app.restart();
}
