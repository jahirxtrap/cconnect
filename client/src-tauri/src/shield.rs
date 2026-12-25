use std::collections::HashSet;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, RwLock};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use futures_util::future::try_join_all;
use serde::Serialize;
use tauri::{AppHandle, Manager, Runtime, State};
use tauri_plugin_http::reqwest::{Client, Response};

#[cfg(not(any(target_os = "macos", target_os = "linux")))]
mod engine;
#[cfg(not(any(target_os = "macos", target_os = "linux")))]
use engine as filters;
#[cfg(any(target_os = "macos", target_os = "linux"))]
mod rules;
#[cfg(any(target_os = "macos", target_os = "linux"))]
use rules as filters;
#[cfg(any(target_os = "macos", target_os = "linux"))]
pub use rules::{ours, RuleList};

const LISTS: &[(&str, &[&str])] = &[
    ("easylist", &["https://easylist.to/easylist/easylist.txt"]),
    ("easyprivacy", &["https://easylist.to/easylist/easyprivacy.txt"]),
    (
        "ublock",
        &[
            "https://ublockorigin.github.io/uAssets/filters/filters.min.txt",
            "https://ublockorigin.github.io/uAssets/filters/unbreak.min.txt",
        ],
    ),
    ("annoyances", &["https://easylist.to/easylist/fanboy-annoyance.txt"]),
    ("cookies", &["https://secure.fanboy.co.nz/fanboy-cookiemonster.txt"]),
];
const LIST_TRAITS: &[&str] = &[
    "ext_ublock",
    "env_chromium",
    "cap_user_stylesheet",
    #[cfg(target_os = "android")]
    "env_mobile",
];
const PRIVATE_SITES: &[&str] = &[
    "^https?://localhost[:/]",
    "^https?://[^/]*\\.localhost[:/]",
    "^https?://[^/]*\\.local[:/]",
    "^https?://127\\.[0-9]+\\.[0-9]+\\.[0-9]+[:/]",
    "^https?://10\\.[0-9]+\\.[0-9]+\\.[0-9]+[:/]",
    "^https?://192\\.168\\.[0-9]+\\.[0-9]+[:/]",
    "^https?://169\\.254\\.[0-9]+\\.[0-9]+[:/]",
    "^https?://172\\.1[6-9]\\.[0-9]+\\.[0-9]+[:/]",
    "^https?://172\\.2[0-9]\\.[0-9]+\\.[0-9]+[:/]",
    "^https?://172\\.3[01]\\.[0-9]+\\.[0-9]+[:/]",
    "^https?://100\\.6[4-9]\\.[0-9]+\\.[0-9]+[:/]",
    "^https?://100\\.[7-9][0-9]\\.[0-9]+\\.[0-9]+[:/]",
    "^https?://100\\.1[01][0-9]\\.[0-9]+\\.[0-9]+[:/]",
    "^https?://100\\.12[0-7]\\.[0-9]+\\.[0-9]+[:/]",
    "^https?://\\[::1\\]",
];
const CACHE_DIR: &str = "Browser Shield";
const STALE: Duration = Duration::from_secs(24 * 60 * 60);
const SILENCE_LIMIT: Duration = Duration::from_secs(30);

#[derive(Default)]
pub struct Shield {
    filters: RwLock<Option<Arc<filters::Compiled>>>,
    loaded: RwLock<Vec<String>>,
    wanted: RwLock<Vec<String>>,
    enabled: AtomicBool,
    allowed: RwLock<HashSet<String>>,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ShieldState {
    ready: bool,
    updated: Option<u64>,
}

impl Shield {
    fn current(&self) -> Option<Arc<filters::Compiled>> {
        if !self.enabled.load(Ordering::Relaxed) {
            return None;
        }
        self.filters.read().ok()?.clone()
    }

    #[cfg(windows)]
    pub fn active(&self) -> bool {
        self.current().is_some()
    }
}

fn chosen(lists: &[String]) -> Vec<String> {
    LISTS
        .iter()
        .filter(|(id, _)| lists.iter().any(|item| item == id))
        .map(|(id, _)| id.to_string())
        .collect()
}

pub fn store_of<R: Runtime>(app: &AppHandle<R>) -> Result<PathBuf, String> {
    app.path()
        .app_local_data_dir()
        .map(|dir| dir.join(CACHE_DIR))
        .map_err(|error| error.to_string())
}

fn cache_of<R: Runtime>(app: &AppHandle<R>, lists: &[String]) -> Result<PathBuf, String> {
    Ok(store_of(app)?.join(format!("{}.{}", lists.join("+"), filters::EXTENSION)))
}

fn age_of(path: &PathBuf) -> Option<u64> {
    let modified = std::fs::metadata(path).ok()?.modified().ok()?;
    modified.duration_since(UNIX_EPOCH).ok().map(|since| since.as_secs())
}

fn holds(condition: &str) -> bool {
    condition.split("||").any(|side| {
        side.split("&&").map(str::trim).all(|name| match name.strip_prefix('!') {
            Some(name) => !LIST_TRAITS.contains(&name),
            None => LIST_TRAITS.contains(&name),
        })
    })
}

fn applicable(list: &str) -> String {
    let mut branches: Vec<bool> = Vec::new();
    let mut kept = String::with_capacity(list.len());
    for line in list.lines() {
        if let Some(condition) = line.strip_prefix("!#if ") {
            branches.push(holds(condition));
        } else if line.starts_with("!#else") {
            if let Some(branch) = branches.last_mut() {
                *branch = !*branch;
            }
        } else if line.starts_with("!#endif") {
            branches.pop();
        } else if branches.iter().all(|branch| *branch) {
            kept.push_str(line);
            kept.push('\n');
        }
    }
    kept
}

async fn download(client: &Client, source: &str) -> Result<String, String> {
    let response = client.get(source).send().await.and_then(Response::error_for_status).map_err(|error| error.to_string())?;
    response.text().await.map(|list| applicable(&list)).map_err(|error| error.to_string())
}

async fn compile(lists: &[String]) -> Result<filters::Compiled, String> {
    let client = Client::builder()
        .connect_timeout(SILENCE_LIMIT)
        .read_timeout(SILENCE_LIMIT)
        .build()
        .map_err(|error| error.to_string())?;
    let sources = LISTS.iter().filter(|(id, _)| lists.iter().any(|item| item == id)).flat_map(|(_, sources)| sources.iter());
    let texts = try_join_all(sources.map(|source| download(&client, source))).await?;
    tauri::async_runtime::spawn_blocking(move || filters::build(texts))
        .await
        .map_err(|error| error.to_string())
}

fn install<R: Runtime>(app: &AppHandle<R>, compiled: filters::Compiled, lists: Vec<String>) -> Option<()> {
    let shield = app.state::<Shield>();
    *shield.filters.write().ok()? = Some(Arc::new(compiled));
    *shield.loaded.write().ok()? = lists;
    Some(())
}

async fn refresh<R: Runtime>(app: &AppHandle<R>, lists: Vec<String>) -> Result<Option<u64>, String> {
    let path = cache_of(app, &lists)?;
    let compiled = compile(&lists).await?;
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir).map_err(|error| error.to_string())?;
    }
    std::fs::write(&path, filters::encode(&compiled)).map_err(|error| error.to_string())?;
    if *app.state::<Shield>().wanted.read().map_err(|error| error.to_string())? == lists {
        install(app, compiled, lists);
    }
    Ok(age_of(&path))
}

fn restore<R: Runtime>(app: &AppHandle<R>, lists: &[String]) -> Option<u64> {
    let path = cache_of(app, lists).ok()?;
    let compiled = filters::decode(&std::fs::read(&path).ok()?)?;
    install(app, compiled, lists.to_vec())?;
    age_of(&path)
}

fn stale(updated: Option<u64>) -> bool {
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map(|since| since.as_secs()).unwrap_or(0);
    updated.map_or(true, |at| now.saturating_sub(at) > STALE.as_secs())
}

fn applied<R: Runtime>(app: &AppHandle<R>) {
    #[cfg(any(target_os = "macos", target_os = "linux"))]
    crate::webkit::guard_all(app);
    #[cfg(windows)]
    crate::browser::filter_all(app);
    #[cfg(not(any(target_os = "macos", target_os = "linux", windows)))]
    let _ = app;
}

#[tauri::command]
pub async fn browser_shield<R: Runtime>(
    app: AppHandle<R>,
    shield: State<'_, Shield>,
    enabled: bool,
    lists: Vec<String>,
    allowed: Vec<String>,
) -> Result<ShieldState, String> {
    shield.enabled.store(enabled, Ordering::Relaxed);
    *shield.allowed.write().map_err(|error| error.to_string())? =
        allowed.iter().map(|host| host.trim_start_matches("www.").to_lowercase()).collect();
    let lists = chosen(&lists);
    *shield.wanted.write().map_err(|error| error.to_string())? = lists.clone();
    if !enabled || lists.is_empty() {
        applied(&app);
        return Ok(ShieldState { ready: false, updated: None });
    }
    let current = shield.loaded.read().map_err(|error| error.to_string())?.clone();
    let loaded = current == lists && shield.filters.read().map(|filters| filters.is_some()).unwrap_or(false);
    let updated = if loaded { age_of(&cache_of(&app, &lists)?) } else { restore(&app, &lists) };
    applied(&app);
    if !loaded && updated.is_none() {
        return Ok(ShieldState { ready: false, updated });
    }
    if stale(updated) {
        let (app, lists) = (app.clone(), lists.clone());
        tauri::async_runtime::spawn(async move {
            if refresh(&app, lists).await.is_ok() {
                applied(&app);
            }
        });
    }
    Ok(ShieldState { ready: true, updated })
}

#[tauri::command]
pub async fn browser_shield_update<R: Runtime>(app: AppHandle<R>, lists: Vec<String>) -> Result<ShieldState, String> {
    let lists = chosen(&lists);
    *app.state::<Shield>().wanted.write().map_err(|error| error.to_string())? = lists.clone();
    if lists.is_empty() {
        return Ok(ShieldState { ready: false, updated: None });
    }
    let updated = refresh(&app, lists).await?;
    applied(&app);
    Ok(ShieldState { ready: true, updated })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_list_keeps_only_the_branches_of_this_browser() {
        let list = "always\n!#if env_chromium\nchromium\n!#if ext_ubol\nnested\n!#endif\n!#else\nother\n!#endif\n\
                    !#if env_firefox\nfirefox\n!#else\nnot-firefox\n!#endif\n!#if env_safari || !cap_html_filtering\neither\n!#endif\n\
                    !#if env_chromium && ext_ubol\nboth\n!#endif\nlast";
        assert_eq!(applicable(list), "always\nchromium\nnot-firefox\neither\nlast\n");
    }
}
