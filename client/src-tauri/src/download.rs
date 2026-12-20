use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};

use serde::Serialize;
use tauri_plugin_http::reqwest::{self, header, header::HeaderMap, StatusCode, Url};
use tokio::fs::{self, OpenOptions};
use tokio::io::AsyncWriteExt;

const PERCENT: u64 = 100;
const PARTIAL_SUFFIX: &str = "part";

#[derive(Clone, Serialize)]
pub struct Progress {
    received: u64,
    total: u64,
}

pub(crate) fn text(error: impl ToString) -> String {
    error.to_string()
}

async fn fetch(url: &Url, headers: &HeaderMap, from: u64) -> Result<reqwest::Response, String> {
    let mut request = reqwest::Client::new().get(url.clone()).headers(headers.clone());
    if from > 0 {
        request = request.header(header::RANGE, format!("bytes={from}-"));
    }
    request.send().await.map_err(text)
}

pub(crate) async fn save(
    url: &Url,
    headers: &HeaderMap,
    partial: &Path,
    cancelled: &AtomicBool,
    mut report: impl FnMut(Progress),
) -> Result<bool, String> {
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

pub(crate) fn partial_of(path: &Path) -> PathBuf {
    PathBuf::from(format!("{}.{PARTIAL_SUFFIX}", path.display()))
}

fn taken(path: &Path) -> bool {
    path.exists() || partial_of(path).exists()
}

/// A path in `folder` for `name` that no file or download takes yet, numbering it as `name (2).ext`.
pub(crate) fn free_path(folder: &Path, name: &str) -> PathBuf {
    let plain = Path::new(name).file_name().map_or_else(|| "download".into(), |file| file.to_string_lossy().into_owned());
    let candidate = folder.join(&plain);
    if !taken(&candidate) {
        return candidate;
    }
    let path = Path::new(&plain);
    let stem = path.file_stem().map_or_else(|| plain.clone(), |stem| stem.to_string_lossy().into_owned());
    let extension = path.extension().map(|extension| format!(".{}", extension.to_string_lossy())).unwrap_or_default();
    (2..)
        .map(|number| folder.join(format!("{stem} ({number}){extension}")))
        .find(|numbered| !taken(numbered))
        .unwrap_or(candidate)
}
