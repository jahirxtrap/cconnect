use std::path::{Path, PathBuf};
use std::sync::{LazyLock, Mutex};

use base64::Engine;
use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter, Manager, Runtime, State};
use tauri_plugin_fs::FsExt;
use tauri_plugin_opener::OpenerExt;

const OPENED_EVENT: &str = "opened-files";
const LINKS_EVENT: &str = "opened-links";
const LINK_SCHEME: &str = "cconnect:";
const TEMP_FOLDER: &str = "cconnect";
const VERBATIM: &str = r"\\?\";
const VERBATIM_UNC: &str = "UNC";
#[cfg(target_os = "linux")]
const SNIFF_BYTES: u64 = 4096;
#[cfg(target_os = "linux")]
const PLAIN_TEXT: &str = "text/plain";

#[derive(Deserialize)]
struct PackSchema {
    extension: String,
    mime: String,
}

static SCHEMA: LazyLock<PackSchema> = LazyLock::new(|| {
    serde_json::from_str(include_str!("../../../backend/core/packs/schema.json")).expect("pack schema")
});

#[derive(Default)]
pub struct Opened {
    files: Mutex<Vec<PathBuf>>,
    links: Mutex<Vec<String>>,
}

#[derive(Serialize)]
pub struct NativeFile {
    name: String,
    mime: String,
    data: String,
}

impl NativeFile {
    pub fn new(name: &str, mime: &str, data: &[u8]) -> Self {
        Self {
            name: name.to_string(),
            mime: mime.to_string(),
            data: base64::engine::general_purpose::STANDARD.encode(data),
        }
    }
}

fn is_pack(path: &Path) -> bool {
    let extension = SCHEMA.extension.trim_start_matches('.');
    path.is_file() && path.extension().is_some_and(|found| found.eq_ignore_ascii_case(extension))
}

pub fn hold(app: &AppHandle, paths: impl IntoIterator<Item = PathBuf>) {
    let packs: Vec<PathBuf> = paths.into_iter().filter(|path| is_pack(path)).collect();
    if packs.is_empty() {
        return;
    }
    if let Ok(mut held) = app.state::<Opened>().files.lock() {
        held.extend(packs);
    }
    let _ = app.emit(OPENED_EVENT, ());
}

pub fn hold_links(app: &AppHandle, args: impl IntoIterator<Item = String>) {
    let links: Vec<String> = args
        .into_iter()
        .filter(|arg| arg.to_ascii_lowercase().starts_with(LINK_SCHEME))
        .collect();
    if links.is_empty() {
        return;
    }
    if let Ok(mut held) = app.state::<Opened>().links.lock() {
        held.extend(links);
    }
    let _ = app.emit(LINKS_EVENT, ());
}

pub fn take(app: &AppHandle, args: Vec<String>) {
    hold(app, args.iter().map(PathBuf::from));
    hold_links(app, args);
}

fn plain(path: PathBuf) -> PathBuf {
    match path.to_string_lossy().strip_prefix(VERBATIM) {
        Some(rest) if !rest.starts_with(VERBATIM_UNC) => PathBuf::from(rest),
        _ => path,
    }
}

fn remote(path: &str) -> bool {
    cfg!(windows) && (path.starts_with(r"\\") || path.starts_with("//"))
}

fn saved_by_app<R: Runtime>(app: &AppHandle<R>, path: &str) -> bool {
    let file = Path::new(path);
    if remote(path) {
        return false;
    }
    let folder = file.parent().and_then(|folder| folder.canonicalize().ok());
    let owned = [app.path().download_dir().ok(), app.path().temp_dir().ok().map(|temp| temp.join(TEMP_FOLDER))];
    let inside = folder.is_some_and(|folder| {
        owned
            .into_iter()
            .flatten()
            .filter_map(|owned| owned.canonicalize().ok())
            .any(|owned| folder.starts_with(owned))
    });
    inside || app.fs_scope().is_allowed(file)
}

#[cfg(windows)]
fn runnable(file: &Path) -> bool {
    use std::os::windows::ffi::OsStrExt;
    let Some(extension) = file.extension() else {
        return false;
    };
    let wide: Vec<u16> = std::ffi::OsStr::new(".").encode_wide().chain(extension.encode_wide()).chain([0]).collect();
    unsafe { windows_sys::Win32::UI::Shell::AssocIsDangerous(wide.as_ptr()) != 0 }
}

#[cfg(unix)]
fn executable_bit(file: &Path) -> bool {
    use std::os::unix::fs::PermissionsExt;
    file.metadata().is_ok_and(|meta| meta.permissions().mode() & 0o111 != 0)
}

#[cfg(target_os = "macos")]
fn runnable(file: &Path) -> bool {
    use objc2_foundation::{NSString, NSURLContentTypeKey, NSURL};
    use objc2_uniform_type_identifiers::{UTType, UTTypeExecutable, UTTypeScript};
    if executable_bit(file) {
        return true;
    }
    let url = NSURL::fileURLWithPath(&NSString::from_str(&file.to_string_lossy()));
    let mut value = None;
    let read = unsafe { url.getResourceValue_forKey_error(&mut value, NSURLContentTypeKey) };
    let Some(kind) = read.ok().and(value).and_then(|value| value.downcast::<UTType>().ok()) else {
        return true;
    };
    unsafe { kind.conformsToType(UTTypeExecutable) || kind.conformsToType(UTTypeScript) }
}

#[cfg(target_os = "linux")]
fn runnable(file: &Path) -> bool {
    use gtk::gio;
    use std::io::Read;
    if executable_bit(file) {
        return true;
    }
    let mut head = Vec::new();
    if std::fs::File::open(file).and_then(|opened| opened.take(SNIFF_BYTES).read_to_end(&mut head)).is_err() {
        return true;
    }
    let (kind, _) = gio::content_type_guess(Some(file), head.as_slice());
    gio::content_type_can_be_executable(&kind) && kind.as_str() != PLAIN_TEXT
}

#[cfg(all(unix, not(any(target_os = "macos", target_os = "linux"))))]
fn runnable(file: &Path) -> bool {
    executable_bit(file)
}

#[tauri::command]
pub fn saved_open<R: Runtime>(app: AppHandle<R>, path: String) -> bool {
    if !saved_by_app(&app, &path) {
        return false;
    }
    let Some(file) = Path::new(&path).canonicalize().ok().filter(|file| file.is_file()).map(plain) else {
        return false;
    };
    let opened = !runnable(&file) && app.opener().open_path(file.to_string_lossy(), None::<&str>).is_ok();
    opened || app.opener().reveal_item_in_dir(&file).is_ok()
}

#[tauri::command]
pub fn saved_reveal<R: Runtime>(app: AppHandle<R>, path: String) -> bool {
    if !saved_by_app(&app, &path) {
        return false;
    }
    let file = Path::new(&path);
    let shown = if file.is_file() { Some(file) } else { file.parent().filter(|folder| folder.is_dir()) };
    shown.is_some_and(|item| app.opener().reveal_item_in_dir(item).is_ok())
}

#[tauri::command]
pub fn opened_links(state: State<'_, Opened>) -> Vec<String> {
    state.links.lock().map(|mut held| std::mem::take(&mut *held)).unwrap_or_default()
}

#[tauri::command]
pub fn opened_files(state: State<'_, Opened>) -> Vec<NativeFile> {
    let paths = state.files.lock().map(|mut held| std::mem::take(&mut *held)).unwrap_or_default();
    paths
        .into_iter()
        .filter_map(|path| {
            let data = std::fs::read(&path).ok()?;
            Some(NativeFile::new(&path.file_name()?.to_string_lossy(), &SCHEMA.mime, &data))
        })
        .collect()
}
