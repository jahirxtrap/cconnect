use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};

use serde::Serialize;
use tauri::ipc::Channel;
use tauri::{AppHandle, Manager, State};
use tauri_plugin_http::reqwest::{self, header, header::HeaderMap, StatusCode, Url};
use tauri_plugin_updater::{Error, Update, UpdaterExt};
use tokio::fs::{self, OpenOptions};
use tokio::io::AsyncWriteExt;

const FOLDER: &str = "updates";
const PACKAGE: &str = "pkg";
const PARTIAL: &str = "part";
const PERCENT: u64 = 100;

#[derive(Default)]
pub struct Updates {
    cancelled: AtomicBool,
}

#[derive(Clone, Serialize)]
pub struct Progress {
    received: u64,
    total: u64,
}

#[derive(Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Outcome {
    Ready,
    Cancelled,
    Missing,
}

fn text(error: impl ToString) -> String {
    error.to_string()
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

pub fn prune(app: &AppHandle) {
    let current = numbers(&app.package_info().version.to_string());
    let Ok(entries) = folder(app).and_then(|dir| std::fs::read_dir(dir).map_err(text)) else {
        return;
    };
    for entry in entries.flatten() {
        let path = entry.path();
        if stored_version(&path).is_none_or(|version| numbers(version) <= current) {
            let _ = std::fs::remove_file(path);
        }
    }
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

async fn latest(app: &AppHandle) -> Result<Option<Update>, String> {
    app.updater().map_err(text)?.check().await.map_err(text)
}

async fn fetch(url: &Url, headers: &HeaderMap, from: u64) -> Result<reqwest::Response, String> {
    let mut request = reqwest::Client::new().get(url.clone()).headers(headers.clone());
    if from > 0 {
        request = request.header(header::RANGE, format!("bytes={from}-"));
    }
    request.send().await.map_err(text)
}

async fn save(url: &Url, headers: &HeaderMap, partial: &Path, cancelled: &AtomicBool, mut report: impl FnMut(Progress)) -> Result<bool, String> {
    let mut received = fs::metadata(partial).await.map_or(0, |meta| meta.len());
    let mut response = fetch(url, headers, received).await?;
    if received > 0 && response.status() != StatusCode::PARTIAL_CONTENT {
        received = 0;
        if !response.status().is_success() {
            response = fetch(url, headers, 0).await?;
        }
    }
    let mut response = response.error_for_status().map_err(text)?;
    let total = received + response.content_length().unwrap_or(0);
    let mut options = OpenOptions::new();
    options.create(true);
    if received > 0 {
        options.append(true);
    } else {
        options.write(true).truncate(true);
    }
    let mut output = options.open(partial).await.map_err(text)?;
    let mut shown = None;
    while let Some(chunk) = response.chunk().await.map_err(text)? {
        if cancelled.load(Ordering::SeqCst) {
            output.flush().await.map_err(text)?;
            return Ok(false);
        }
        output.write_all(&chunk).await.map_err(text)?;
        received += chunk.len() as u64;
        let percent = (total > 0).then(|| received * PERCENT / total);
        if percent != shown {
            shown = percent;
            report(Progress { received, total });
        }
    }
    output.flush().await.map_err(text)?;
    Ok(true)
}

#[tauri::command]
pub fn update_ready(app: AppHandle, version: String) -> bool {
    file(&app, &version, PACKAGE).is_ok_and(|path| path.is_file())
}

#[tauri::command]
pub fn update_cancel(state: State<'_, Updates>) {
    state.cancelled.store(true, Ordering::SeqCst);
}

#[tauri::command]
pub async fn update_download(app: AppHandle, state: State<'_, Updates>, on_progress: Channel<Progress>) -> Result<Outcome, String> {
    state.cancelled.store(false, Ordering::SeqCst);
    let Some(update) = latest(&app).await? else {
        return Ok(Outcome::Missing);
    };
    let package = file(&app, &update.version, PACKAGE)?;
    if package.is_file() {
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
    fs::rename(&partial, &package).await.map_err(text)?;
    Ok(Outcome::Ready)
}

#[tauri::command]
pub async fn update_install(app: AppHandle) -> Result<(), String> {
    let update = latest(&app).await?.ok_or("no update is offered")?;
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
