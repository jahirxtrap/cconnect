use std::collections::{HashMap, HashSet};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};

use reqwest::header::{HeaderMap, HeaderName, HeaderValue};
use serde::Serialize;
use serde_json::{Value, json};
use tauri::ipc::Channel;
use tauri::webview::DownloadEvent;
use tauri::{AppHandle, DynRuntime, Emitter, Manager, State, Url, Webview, WebviewBuilder};
#[cfg(windows)]
use tauri_runtime_wry::Webview as PlatformWebview;
use tauri_runtime_wry::WebviewWryExt;

use crate::download::{free_path, partial_of, save, text, Progress};
#[cfg(not(windows))]
use crate::webkit::{reach, travel};

const LABEL_PREFIX: &str = "browser-";
const PROFILE_DIR: &str = "Browser";
#[cfg(target_os = "macos")]
pub(crate) const PROFILE_STORE: [u8; 16] = *b"cconnect-browser";
#[cfg(windows)]
const PROFILE_DATA: &str = "EBWebView/Default";
#[cfg(windows)]
const WEBVIEW_ARGUMENTS: &str =
    "--disable-features=msWebOOUI,msPdfOOUI,msSmartScreenProtection,SkiaGraphite --autoplay-policy=no-user-gesture-required";
const STATE_EVENT: &str = "browser-state";
const OPEN_EVENT: &str = "browser-open";
const PICKED_EVENT: &str = "browser-picked";
const PICKING_EVENT: &str = "browser-picking";
const FOCUSED_EVENT: &str = "browser-focused";
const ZOOM_EVENT: &str = "browser-zoom";
const HOLD_EVENT: &str = "browser-hold";
const DOWNLOAD_EVENT: &str = "browser-download";
const DOWNLOADED_EVENT: &str = "browser-downloaded";
#[cfg(windows)]
const KEY_EVENT: &str = "browser-key";
#[cfg(windows)]
const SHIELD_EVENT: &str = "browser-shield";
const SIGNAL_MARK: &str = "\u{2063}cconnect:";

#[derive(Default)]
pub struct BrowserKeys(Mutex<HashSet<String>>);

#[derive(Default)]
pub struct BrowserDownloads(Mutex<HashMap<String, Arc<AtomicBool>>>);

#[derive(Default)]
pub struct BrowserPosts(Mutex<HashMap<String, String>>);

#[cfg(windows)]
fn refocus(app: &AppHandle) {
    if let Some(main) = app.get_webview(crate::MAIN_WINDOW) {
        let _ = main.set_focus();
    }
}

#[cfg(windows)]
const REFOCUS_SUBCLASS: usize = 0xCC0F;

#[cfg(windows)]
fn refocus_message() -> u32 {
    use std::sync::OnceLock;
    use windows_sys::Win32::UI::WindowsAndMessaging::RegisterWindowMessageW;

    static MESSAGE: OnceLock<u32> = OnceLock::new();
    *MESSAGE.get_or_init(|| {
        let name: Vec<u16> = "CConnect.Refocus\0".encode_utf16().collect();
        unsafe { RegisterWindowMessageW(name.as_ptr()) }
    })
}

#[cfg(windows)]
pub fn hold_keyboard(app: &AppHandle) {
    use windows_sys::Win32::UI::Shell::SetWindowSubclass;

    let Some(window) = app.get_window(crate::MAIN_WINDOW) else {
        return;
    };
    let Ok(hwnd) = window.hwnd() else {
        return;
    };
    let app = app.clone();
    let restore: Box<dyn Fn()> = Box::new(move || refocus(&app));
    unsafe {
        SetWindowSubclass(
            hwnd.0 as _,
            Some(activation_proc),
            REFOCUS_SUBCLASS,
            Box::into_raw(Box::new(restore)) as usize,
        )
    };
}

#[cfg(windows)]
unsafe extern "system" fn activation_proc(
    hwnd: windows_sys::Win32::Foundation::HWND,
    message: u32,
    wparam: windows_sys::Win32::Foundation::WPARAM,
    lparam: windows_sys::Win32::Foundation::LPARAM,
    _subclass: usize,
    data: usize,
) -> windows_sys::Win32::Foundation::LRESULT {
    use windows_sys::Win32::UI::Input::KeyboardAndMouse::GetFocus;
    use windows_sys::Win32::UI::Shell::DefSubclassProc;
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        PostMessageW, SIZE_MAXIMIZED, SIZE_RESTORED, WA_INACTIVE, WM_ACTIVATE, WM_SETFOCUS, WM_SIZE,
    };

    let refocus_message = refocus_message();
    let activated = message == WM_ACTIVATE && (wparam & 0xFFFF) as u32 != WA_INACTIVE && (wparam >> 16) & 0xFFFF == 0;
    let shown = message == WM_SIZE && (wparam as u32 == SIZE_RESTORED || wparam as u32 == SIZE_MAXIMIZED);
    if activated || shown || message == WM_SETFOCUS {
        unsafe { PostMessageW(hwnd, refocus_message, 0, 0) };
    } else if message == refocus_message {
        if unsafe { GetFocus() } == hwnd {
            unsafe { (*(data as *const Box<dyn Fn()>))() };
        }
        return 0;
    }
    unsafe { DefSubclassProc(hwnd, message, wparam, lparam) }
}

#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
struct PageState {
    id: String,
    url: Option<String>,
    title: Option<String>,
    favicon: Option<String>,
    loading: Option<bool>,
    can_go_back: Option<bool>,
    can_go_forward: Option<bool>,
}

impl PageState {
    fn of(id: &str) -> Self {
        Self {
            id: id.to_string(),
            url: None,
            title: None,
            favicon: None,
            loading: None,
            can_go_back: None,
            can_go_forward: None,
        }
    }
}

fn label(id: &str) -> Result<String, String> {
    if id.is_empty() || !id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-') {
        return Err(format!("invalid browser tab id: {id}"));
    }
    Ok(format!("{LABEL_PREFIX}{id}"))
}

fn tab_of(label: &str) -> String {
    label.trim_start_matches(LABEL_PREFIX).to_string()
}

fn page(app: &AppHandle, id: &str) -> Result<Webview, String> {
    app.get_webview(&label(id)?)
        .ok_or_else(|| format!("no browser tab {id}"))
}

fn parse(url: &str) -> Result<Url, String> {
    url.parse::<Url>().map_err(text)
}

fn tell(app: &AppHandle, event: &str, payload: impl Serialize + Clone) {
    let _ = app.emit_to(crate::MAIN_WINDOW, event, payload);
}

fn report(webview: &Webview, state: PageState) {
    tell(webview.app_handle(), STATE_EVENT, state);
}

#[cfg(windows)]
fn reach(platform: &PlatformWebview) -> Option<(bool, bool)> {
    use windows_core::BOOL;

    let (mut back, mut forward) = (BOOL::default(), BOOL::default());
    unsafe {
        let core = platform.controller().CoreWebView2().ok()?;
        core.CanGoBack(&mut back).ok()?;
        core.CanGoForward(&mut forward).ok()?;
    }
    Some((back.as_bool(), forward.as_bool()))
}

#[cfg(windows)]
fn travel(platform: &PlatformWebview, forward: bool) {
    unsafe {
        if let Ok(core) = platform.controller().CoreWebView2() {
            let _ = if forward { core.GoForward() } else { core.GoBack() };
        }
    }
}

fn report_history(webview: &Webview) {
    let target = webview.clone();
    let _ = webview.with_wry_webview(move |platform| {
        let mut state = PageState::of(&tab_of(target.label()));
        state.url = target.url().ok().map(String::from);
        (state.can_go_back, state.can_go_forward) = reach(platform).unzip();
        report(&target, state);
    });
}

#[cfg(windows)]
fn code_of(key: u32) -> Option<String> {
    let named = match key {
        0x08 => "Backspace",
        0x09 => "Tab",
        0x0D => "Enter",
        0x1B => "Escape",
        0x20 => "Space",
        0x21 => "PageUp",
        0x22 => "PageDown",
        0x23 => "End",
        0x24 => "Home",
        0x25 => "ArrowLeft",
        0x26 => "ArrowUp",
        0x27 => "ArrowRight",
        0x28 => "ArrowDown",
        0x2E => "Delete",
        0xBA => "Semicolon",
        0xBB | 0x6B => "Equal",
        0xBC => "Comma",
        0xBD | 0x6D => "Minus",
        0xBE => "Period",
        0xBF => "Slash",
        0xC0 => "Backquote",
        0xDB => "BracketLeft",
        0xDC => "Backslash",
        0xDD => "BracketRight",
        0xDE => "Quote",
        _ => "",
    };
    if !named.is_empty() {
        return Some(named.to_string());
    }
    match key {
        0x30..=0x39 => Some(format!("Digit{}", key - 0x30)),
        0x41..=0x5A => Some(format!("Key{}", char::from(key as u8))),
        0x60..=0x69 => Some(format!("Digit{}", key - 0x60)),
        0x70..=0x87 => Some(format!("F{}", key - 0x6F)),
        _ => None,
    }
}

#[cfg(windows)]
fn signature_of(key: u32) -> Option<String> {
    use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
        GetKeyState, VK_CONTROL, VK_LWIN, VK_MENU, VK_RWIN, VK_SHIFT,
    };

    let code = code_of(key)?;
    let held = |virtual_key: u16| unsafe { GetKeyState(i32::from(virtual_key)) } < 0;
    let modifiers = [
        (held(VK_CONTROL), "Ctrl"),
        (held(VK_MENU), "Alt"),
        (held(VK_SHIFT), "Shift"),
        (held(VK_LWIN) || held(VK_RWIN), "Meta"),
    ];
    let mut parts: Vec<String> = modifiers
        .iter()
        .filter(|(down, _)| *down)
        .map(|(_, name)| name.to_string())
        .collect();
    parts.push(code);
    Some(parts.join("+"))
}

fn signal(webview: &Webview, id: &str, json: &str) {
    let Ok(message) = serde_json::from_str::<Value>(json) else {
        return;
    };
    let mut data = message.get("data").cloned().unwrap_or_default();
    let app = webview.app_handle();
    match message.get("kind").and_then(Value::as_str) {
        Some(kind @ ("picked" | "hold")) => {
            if let Some(fields) = data.as_object_mut() {
                fields.insert("id".into(), id.into());
                tell(app, if kind == "hold" { HOLD_EVENT } else { PICKED_EVENT }, data);
            }
        }
        Some("picking") => tell(app, PICKING_EVENT, json!({ "id": id, "picking": data.as_bool().unwrap_or(false) })),
        Some("focused") => tell(app, FOCUSED_EVENT, json!({ "id": id })),
        Some("zoom") => tell(app, ZOOM_EVENT, json!({ "id": id, "step": data.as_i64().unwrap_or(0) })),
        Some("favicon") => {
            let mut state = PageState::of(id);
            state.favicon = data.as_str().map(str::to_string);
            report(webview, state);
        }
        Some("posted") => {
            if let Some(url) = data.get("url").and_then(Value::as_str) {
                app.state::<BrowserPosts>().0.lock().unwrap().insert(id.to_string(), url.to_string());
            }
        }
        _ => {}
    }
}

fn downloaded(webview: &Webview, event: DownloadEvent<'_>) -> bool {
    let app = webview.app_handle();
    let id = tab_of(webview.label());
    match event {
        DownloadEvent::Requested { url, destination } => {
            let name = destination.file_name().map_or_default(|file| file.to_string_lossy().into_owned());
            let posted = app.state::<BrowserPosts>().0.lock().unwrap().remove(&id);
            let fetched = matches!(url.scheme(), "http" | "https") && posted.as_deref() != Some(url.as_str());
            if !fetched && let Ok(folder) = app.path().download_dir() {
                *destination = free_path(&folder, &name);
            }
            tell(app, DOWNLOAD_EVENT, json!({ "id": id, "url": url.to_string(), "name": name, "engine": !fetched }));
            !fetched
        }
        DownloadEvent::Finished { url, path, success } => {
            tell(app, DOWNLOADED_EVENT, json!({ "id": id, "url": url.to_string(), "path": path, "success": success }));
            true
        }
        _ => true,
    }
}

#[cfg(windows)]
fn watch_native(webview: &Webview) {
    use webview2_com::Microsoft::Web::WebView2::Win32::{
        COREWEBVIEW2_KEY_EVENT_KIND, COREWEBVIEW2_KEY_EVENT_KIND_KEY_DOWN,
        COREWEBVIEW2_KEY_EVENT_KIND_SYSTEM_KEY_DOWN,
    };
    use webview2_com::{AcceleratorKeyPressedEventHandler, HistoryChangedEventHandler};

    let id = tab_of(webview.label());
    let target = webview.clone();
    let _ = webview.with_wry_webview(move |platform| {
        let controller = platform.controller();
        let Ok(core) = (unsafe { controller.CoreWebView2() }) else {
            return;
        };
        let moved = target.clone();
        let history = HistoryChangedEventHandler::create(Box::new(move |_, _| {
            report_history(&moved);
            Ok(())
        }));
        let (key_id, key_target) = (id.clone(), target.clone());
        let keys = AcceleratorKeyPressedEventHandler::create(Box::new(move |_, args| {
            let Some(args) = args else {
                return Ok(());
            };
            let mut kind = COREWEBVIEW2_KEY_EVENT_KIND::default();
            let mut key = 0u32;
            unsafe {
                args.KeyEventKind(&mut kind)?;
                args.VirtualKey(&mut key)?;
            }
            if kind != COREWEBVIEW2_KEY_EVENT_KIND_KEY_DOWN
                && kind != COREWEBVIEW2_KEY_EVENT_KIND_SYSTEM_KEY_DOWN
            {
                return Ok(());
            }
            let Some(signature) = signature_of(key) else {
                return Ok(());
            };
            let app = key_target.app_handle();
            if app.state::<BrowserKeys>().0.lock().unwrap().contains(&signature) {
                unsafe { args.SetHandled(true)? };
                tell(app, KEY_EVENT, json!({ "id": key_id, "keys": signature }));
            }
            Ok(())
        }));
        let mut token = 0i64;
        unsafe {
            let _ = core.add_HistoryChanged(&history, &mut token);
            let _ = controller.add_AcceleratorKeyPressed(&keys, &mut token);
        }
        guard(&target, &core);
    });
}

#[cfg(windows)]
fn kind_of(context: webview2_com::Microsoft::Web::WebView2::Win32::COREWEBVIEW2_WEB_RESOURCE_CONTEXT) -> &'static str {
    use webview2_com::Microsoft::Web::WebView2::Win32::*;

    match context {
        COREWEBVIEW2_WEB_RESOURCE_CONTEXT_DOCUMENT => "subdocument",
        COREWEBVIEW2_WEB_RESOURCE_CONTEXT_STYLESHEET => "stylesheet",
        COREWEBVIEW2_WEB_RESOURCE_CONTEXT_IMAGE => "image",
        COREWEBVIEW2_WEB_RESOURCE_CONTEXT_MEDIA => "media",
        COREWEBVIEW2_WEB_RESOURCE_CONTEXT_FONT => "font",
        COREWEBVIEW2_WEB_RESOURCE_CONTEXT_SCRIPT => "script",
        COREWEBVIEW2_WEB_RESOURCE_CONTEXT_XML_HTTP_REQUEST | COREWEBVIEW2_WEB_RESOURCE_CONTEXT_FETCH => "xmlhttprequest",
        COREWEBVIEW2_WEB_RESOURCE_CONTEXT_WEBSOCKET => "websocket",
        COREWEBVIEW2_WEB_RESOURCE_CONTEXT_PING => "ping",
        _ => "other",
    }
}

#[cfg(windows)]
fn source_of(core: &webview2_com::Microsoft::Web::WebView2::Win32::ICoreWebView2) -> String {
    let mut source = windows_core::PWSTR::null();
    match unsafe { core.Source(&mut source) } {
        Ok(()) => webview2_com::take_pwstr(source),
        Err(_) => String::new(),
    }
}

#[cfg(windows)]
fn guard(target: &Webview, core: &webview2_com::Microsoft::Web::WebView2::Win32::ICoreWebView2) {
    use std::sync::atomic::{AtomicU32, Ordering};
    use std::sync::Arc;
    use webview2_com::Microsoft::Web::WebView2::Win32::{
        ICoreWebView2_2, COREWEBVIEW2_WEB_RESOURCE_CONTEXT, COREWEBVIEW2_WEB_RESOURCE_CONTEXT_DOCUMENT,
    };
    use webview2_com::{DOMContentLoadedEventHandler, NavigationStartingEventHandler, WebResourceRequestedEventHandler};
    use windows_core::{w, Interface, PWSTR};

    let id = tab_of(target.label());
    let blocked = Arc::new(AtomicU32::new(0));
    let navigating = Arc::new(std::sync::Mutex::new(String::new()));
    let Some(environment) = core
        .cast::<ICoreWebView2_2>()
        .ok()
        .and_then(|core| unsafe { core.Environment() }.ok())
    else {
        return;
    };
    let counted = {
        let app = target.app_handle().clone();
        move |count: u32| tell(&app, SHIELD_EVENT, json!({ "id": id, "blocked": count }))
    };
    let (request_count, request_navigation, request_target, request_tell) =
        (blocked.clone(), navigating.clone(), target.clone(), counted.clone());
    let requests = WebResourceRequestedEventHandler::create(Box::new(move |sender, args| {
        let (Some(core), Some(args)) = (sender, args) else {
            return Ok(());
        };
        let mut context = COREWEBVIEW2_WEB_RESOURCE_CONTEXT::default();
        let mut uri = PWSTR::null();
        unsafe {
            args.ResourceContext(&mut context)?;
            args.Request()?.Uri(&mut uri)?;
        }
        let url = webview2_com::take_pwstr(uri);
        let main = context == COREWEBVIEW2_WEB_RESOURCE_CONTEXT_DOCUMENT
            && *request_navigation.lock().unwrap() == url;
        if main {
            return Ok(());
        }
        let shield = request_target.app_handle().state::<crate::shield::Shield>();
        if !shield.blocks(&url, &source_of(&core), &[kind_of(context)]) {
            return Ok(());
        }
        let response = unsafe {
            environment.CreateWebResourceResponse(
                None::<&windows::Win32::System::Com::IStream>,
                403,
                w!("Blocked"),
                w!(""),
            )
        }?;
        unsafe { args.SetResponse(&response)? };
        request_tell(request_count.fetch_add(1, Ordering::Relaxed) + 1);
        Ok(())
    }));
    let (start_count, start_navigation, start_tell) = (blocked, navigating, counted);
    let starts = NavigationStartingEventHandler::create(Box::new(move |_, args| {
        let Some(args) = args else {
            return Ok(());
        };
        let mut uri = PWSTR::null();
        unsafe { args.Uri(&mut uri)? };
        *start_navigation.lock().unwrap() = webview2_com::take_pwstr(uri);
        start_count.store(0, Ordering::Relaxed);
        start_tell(0);
        Ok(())
    }));
    let loaded_target = target.clone();
    let loaded = DOMContentLoadedEventHandler::create(Box::new(move |sender, _| {
        let Some(core) = sender else {
            return Ok(());
        };
        let shield = loaded_target.app_handle().state::<crate::shield::Shield>();
        if let Some(script) = shield.hiding(&source_of(&core)) {
            let _ = loaded_target.eval(script);
        }
        Ok(())
    }));
    filter(core, target.app_handle().state::<crate::shield::Shield>().active());
    let mut token = 0i64;
    unsafe {
        let _ = core.add_WebResourceRequested(&requests, &mut token);
        let _ = core.add_NavigationStarting(&starts, &mut token);
        if let Ok(core) = core.cast::<ICoreWebView2_2>() {
            let _ = core.add_DOMContentLoaded(&loaded, &mut token);
        }
    }
}

#[cfg(windows)]
fn filter(core: &webview2_com::Microsoft::Web::WebView2::Win32::ICoreWebView2, on: bool) {
    use webview2_com::Microsoft::Web::WebView2::Win32::COREWEBVIEW2_WEB_RESOURCE_CONTEXT_ALL;
    use windows_core::w;

    unsafe {
        let _ = core.RemoveWebResourceRequestedFilter(w!("*"), COREWEBVIEW2_WEB_RESOURCE_CONTEXT_ALL);
        if on {
            let _ = core.AddWebResourceRequestedFilter(w!("*"), COREWEBVIEW2_WEB_RESOURCE_CONTEXT_ALL);
        }
    }
}

#[cfg(windows)]
pub(crate) fn filter_all(app: &AppHandle) {
    let on = app.state::<crate::shield::Shield>().active();
    for tab in tabs_of(app) {
        let _ = tab.with_wry_webview(move |platform| {
            if let Ok(core) = unsafe { platform.controller().CoreWebView2() } {
                filter(&core, on);
            }
        });
    }
}

#[cfg(windows)]
fn host_of(platform: &tauri_runtime_wry::Webview) -> Option<windows_sys::Win32::Foundation::HWND> {
    let mut host = Default::default();
    unsafe { platform.controller().ParentWindow(&mut host).ok()? };
    let raw: *mut std::ffi::c_void = host.0;
    (!raw.is_null()).then_some(raw)
}

#[cfg(windows)]
fn sink(webview: &Webview) {
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        SetWindowPos, HWND_BOTTOM, SWP_NOACTIVATE, SWP_NOMOVE, SWP_NOSIZE,
    };

    let _ = webview.with_wry_webview(|platform| {
        if let Some(host) = host_of(platform) {
            unsafe { SetWindowPos(host, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE) };
        }
    });
}

#[cfg(windows)]
fn see_through(app: &AppHandle) {
    if let Some(main) = app.get_webview(crate::MAIN_WINDOW) {
        let _ = main.set_background_color(Some(tauri::window::Color(0, 0, 0, 0)));
    }
}

#[derive(Clone, Copy, serde::Deserialize)]
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
pub struct Area {
    pub(crate) x: f64,
    pub(crate) y: f64,
    pub(crate) width: f64,
    pub(crate) height: f64,
    #[serde(default)]
    pub(crate) radius: f64,
    #[serde(default)]
    pub(crate) clear: bool,
}

#[cfg(windows)]
fn carve(host: windows_sys::Win32::Foundation::HWND, scale: f64, hole: Option<Area>, radius: f64, cover: &[Area]) {
    use windows_sys::Win32::Graphics::Gdi::{
        CombineRgn, CreateRectRgn, CreateRoundRectRgn, DeleteObject, SetWindowRgn, RGN_DIFF,
    };

    const EVERYWHERE: i32 = 0x7FFF;
    let Some(hole) = hole else {
        unsafe { SetWindowRgn(host, std::ptr::null_mut(), 1) };
        return;
    };
    let edge = |value: f64| (value * scale).round() as i32;
    let rect = |area: &Area| unsafe {
        CreateRectRgn(edge(area.x), edge(area.y), edge(area.x + area.width), edge(area.y + area.height))
    };
    let corner = edge(radius * 2.0);
    unsafe {
        let shown = CreateRectRgn(-EVERYWHERE, -EVERYWHERE, EVERYWHERE, EVERYWHERE);
        let open = CreateRoundRectRgn(
            edge(hole.x),
            edge(hole.y),
            edge(hole.x + hole.width) + 1,
            edge(hole.y + hole.height) + 1,
            corner,
            corner,
        );
        for area in cover {
            let covered = rect(area);
            CombineRgn(open, open, covered, RGN_DIFF);
            DeleteObject(covered);
        }
        CombineRgn(shown, shown, open, RGN_DIFF);
        DeleteObject(open);
        SetWindowRgn(host, shown, 1);
    }
}

#[cfg(not(windows))]
fn watch_native(_webview: &Webview) {}

#[tauri::command]
pub async fn browser_open(
    app: AppHandle,
    id: String,
    url: String,
    x: f64,
    y: f64,
    width: f64,
    height: f64,
    proxy: Proxy,
) -> Result<(), String> {
    use tauri::webview::{NewWindowResponse, PageLoadEvent};
    use tauri::{LogicalPosition, LogicalSize, WebviewUrl};

    let name = label(&id)?;
    if let Some(existing) = app.get_webview(&name) {
        let mut state = PageState::of(&id);
        state.url = existing.url().ok().map(|url| url.to_string());
        state.loading = Some(false);
        report(&existing, state);
        report_history(&existing);
        return Ok(());
    }
    let window = app
        .get_window(crate::MAIN_WINDOW)
        .ok_or_else(|| "no main window".to_string())?;
    let (opener, source) = (app.clone(), id);
    #[cfg(target_os = "macos")]
    {
        let proxy = proxy.clone();
        app.run_on_main_thread(move || crate::webkit::route(&proxy))
            .map_err(text)?;
    }
    let builder = profiled(WebviewBuilder::new(name, WebviewUrl::External(parse(&url)?)), &app, &proxy)?
        .position(LogicalPosition::new(x, y))
        .size(LogicalSize::new(width, height))
        .focused(false)
        .initialization_script_for_all_frames(crate::PAGE_SCRIPT)
        .on_page_load(|webview, payload| {
            let mut state = PageState::of(&tab_of(webview.label()));
            state.url = Some(payload.url().to_string());
            state.loading = Some(matches!(payload.event(), PageLoadEvent::Started));
            report(&webview, state);
            report_history(&webview);
        })
        .on_document_title_changed(|webview, title| {
            if let Some(json) = title.strip_prefix(SIGNAL_MARK) {
                signal(&webview, &tab_of(webview.label()), json);
                return;
            }
            let mut state = PageState::of(&tab_of(webview.label()));
            state.title = Some(title);
            report(&webview, state);
            report_history(&webview);
        })
        .on_download(|webview, event| downloaded(&webview, event))
        .on_new_window(move |url, _| {
            tell(&opener, OPEN_EVENT, json!({ "id": source, "url": url }));
            NewWindowResponse::Deny
        });
    let webview = window.add_child(builder).map_err(text)?;
    watch_native(&webview);
    #[cfg(windows)]
    {
        sink(&webview);
        see_through(&app);
    }
    #[cfg(target_os = "linux")]
    crate::webkit::route(&webview, &proxy);
    #[cfg(any(target_os = "macos", target_os = "linux"))]
    {
        crate::webkit::round(&webview);
        crate::webkit::guard(&webview);
    }
    Ok(())
}

#[derive(Clone, Copy, serde::Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum ProxyMode {
    System,
    None,
    Manual,
}

#[derive(Clone, serde::Deserialize)]
pub struct Proxy {
    pub(crate) mode: ProxyMode,
    pub(crate) url: String,
    bypass: String,
}

impl Proxy {
    pub(crate) fn bypass_hosts(&self) -> Vec<String> {
        self.bypass
            .split(',')
            .map(str::trim)
            .filter(|host| !host.is_empty())
            .map(str::to_string)
            .collect()
    }
}

fn profile_of(app: &AppHandle) -> Result<std::path::PathBuf, String> {
    app.path()
        .app_local_data_dir()
        .map(|dir| dir.join(PROFILE_DIR))
        .map_err(text)
}

fn profiled(
    builder: WebviewBuilder<DynRuntime>,
    app: &AppHandle,
    proxy: &Proxy,
) -> Result<WebviewBuilder<DynRuntime>, String> {
    #[cfg(target_os = "macos")]
    let builder = builder.profile_identifier(PROFILE_STORE);
    #[cfg(not(target_os = "macos"))]
    let builder = builder.data_directory(profile_of(app)?);
    #[cfg(windows)]
    {
        let (url, bypass) = (proxy.url.trim(), proxy.bypass_hosts().join(";"));
        let arguments = match proxy.mode {
            ProxyMode::None => format!("{WEBVIEW_ARGUMENTS} --no-proxy-server"),
            ProxyMode::Manual if !url.is_empty() && bypass.is_empty() => format!("{WEBVIEW_ARGUMENTS} --proxy-server={url}"),
            ProxyMode::Manual if !url.is_empty() => format!("{WEBVIEW_ARGUMENTS} --proxy-server={url} --proxy-bypass-list={bypass}"),
            _ => WEBVIEW_ARGUMENTS.to_string(),
        };
        Ok(builder.additional_browser_args(&arguments))
    }
    #[cfg(not(windows))]
    {
        let _ = (app, proxy);
        Ok(builder)
    }
}

pub(crate) fn tabs_of(app: &AppHandle) -> Vec<Webview> {
    app.webviews()
        .into_values()
        .filter(|webview| webview.label().starts_with(LABEL_PREFIX))
        .collect()
}

pub(crate) fn hide_all(app: &AppHandle) {
    for tab in tabs_of(app) {
        let _ = tab.hide();
    }
}

#[tauri::command]
pub async fn browser_restart(app: AppHandle) -> Result<(), String> {
    let tabs = tabs_of(&app);
    let Some(first) = tabs.first() else {
        return Ok(());
    };
    #[cfg(windows)]
    let exited = {
        use webview2_com::BrowserProcessExitedEventHandler;
        use webview2_com::Microsoft::Web::WebView2::Win32::{ICoreWebView2Environment5, ICoreWebView2_2};
        use windows_core::Interface;

        let (sender, receiver) = tokio::sync::oneshot::channel::<()>();
        first
            .with_wry_webview(move |platform| {
                let Ok(core) = (unsafe { platform.controller().CoreWebView2() }) else {
                    return;
                };
                let Some(environment) = core
                    .cast::<ICoreWebView2_2>()
                    .ok()
                    .and_then(|core| unsafe { core.Environment() }.ok())
                    .and_then(|environment| environment.cast::<ICoreWebView2Environment5>().ok())
                else {
                    return;
                };
                let mut waiting = Some((sender, environment.clone()));
                let handler = BrowserProcessExitedEventHandler::create(Box::new(move |_, _| {
                    if let Some((sender, _)) = waiting.take() {
                        let _ = sender.send(());
                    }
                    Ok(())
                }));
                let mut token = 0i64;
                unsafe {
                    let _ = environment.add_BrowserProcessExited(&handler, &mut token);
                }
            })
            .map_err(text)?;
        receiver
    };
    #[cfg(not(windows))]
    let _ = first;
    for tab in tabs {
        tab.close().map_err(text)?;
    }
    #[cfg(windows)]
    let _ = exited.await;
    Ok(())
}

#[tauri::command]
pub async fn browser_clear_data(app: AppHandle) -> Result<(), String> {
    if let Some(tab) = tabs_of(&app).first() {
        return tab.clear_all_browsing_data().map_err(text);
    }
    let profile = profile_of(&app)?;
    if profile.exists() {
        tokio::fs::remove_dir_all(&profile).await.map_err(text)?;
    }
    Ok(())
}

fn size_of(path: &std::path::Path) -> u64 {
    let Ok(entries) = std::fs::read_dir(path) else {
        return 0;
    };
    entries
        .flatten()
        .map(|entry| match entry.file_type() {
            Ok(kind) if kind.is_dir() => size_of(&entry.path()),
            Ok(_) => entry.metadata().map(|meta| meta.len()).unwrap_or(0),
            Err(_) => 0,
        })
        .sum()
}

#[tauri::command]
pub async fn browser_data_size(app: AppHandle) -> Result<u64, String> {
    let profile = profile_of(&app)?;
    #[cfg(windows)]
    let profile = profile.join(PROFILE_DATA);
    tauri::async_runtime::spawn_blocking(move || size_of(&profile))
        .await
        .map_err(text)
}

#[tauri::command]
pub async fn browser_bounds(
    app: AppHandle,
    id: String,
    x: f64,
    y: f64,
    width: f64,
    height: f64,
) -> Result<(), String> {
    use tauri::{LogicalPosition, LogicalSize, Rect};

    page(&app, &id)?
        .set_bounds(Rect {
            position: LogicalPosition::new(x, y).into(),
            size: LogicalSize::new(width, height).into(),
        })
        .map_err(text)
}

#[tauri::command]
pub async fn browser_visible(app: AppHandle, id: String, visible: bool) -> Result<(), String> {
    let webview = page(&app, &id)?;
    let result = if visible { webview.show() } else { webview.hide() };
    result.map_err(text)
}

#[tauri::command]
pub async fn browser_navigate(app: AppHandle, id: String, url: String) -> Result<(), String> {
    page(&app, &id)?
        .navigate(parse(&url)?)
        .map_err(text)
}

#[tauri::command]
pub async fn browser_back(app: AppHandle, id: String) -> Result<(), String> {
    page(&app, &id)?.with_wry_webview(|platform| travel(platform, false)).map_err(text)
}

#[tauri::command]
pub async fn browser_forward(app: AppHandle, id: String) -> Result<(), String> {
    page(&app, &id)?.with_wry_webview(|platform| travel(platform, true)).map_err(text)
}

#[tauri::command]
pub async fn browser_reload(app: AppHandle, id: String) -> Result<(), String> {
    page(&app, &id)?.reload().map_err(text)
}

#[tauri::command]
pub async fn browser_focus(app: AppHandle, id: String) -> Result<(), String> {
    page(&app, &id)?.set_focus().map_err(text)
}

#[tauri::command]
pub async fn browser_close(app: AppHandle, id: String) -> Result<(), String> {
    match app.get_webview(&label(&id)?) {
        Some(webview) => webview.close().map_err(text),
        None => Ok(()),
    }
}

#[tauri::command]
pub async fn browser_pick(app: AppHandle, id: String, enabled: bool) -> Result<(), String> {
    page(&app, &id)?
        .eval(format!("window.__cconnect && window.__cconnect.pick({enabled})"))
        .map_err(text)
}

#[cfg(any(target_os = "macos", target_os = "linux"))]
#[tauri::command]
pub async fn browser_capture(app: AppHandle, id: String) -> Result<String, String> {
    use base64::Engine;

    let (sender, receiver) = tokio::sync::oneshot::channel::<Option<Vec<u8>>>();
    crate::webkit::capture(
        &page(&app, &id)?,
        Box::new(move |png| {
            let _ = sender.send(png);
        }),
    );
    let png = receiver.await.map_err(|_| "no answer".to_string())?.ok_or_else(|| "no capture".to_string())?;
    Ok(base64::engine::general_purpose::STANDARD.encode(png))
}

#[cfg(any(target_os = "macos", target_os = "linux"))]
#[tauri::command]
pub async fn browser_clear_site(app: AppHandle, id: String, host: String) -> Result<(), String> {
    let (sender, receiver) = tokio::sync::oneshot::channel::<()>();
    crate::webkit::clear_site(
        &page(&app, &id)?,
        host,
        Box::new(move || {
            let _ = sender.send(());
        }),
    );
    receiver.await.map_err(|_| "no answer".to_string())
}

#[cfg(any(target_os = "macos", target_os = "linux"))]
#[tauri::command]
pub async fn browser_agent(app: AppHandle, id: String, agent: Option<String>) -> Result<(), String> {
    crate::webkit::agent(&page(&app, &id)?, agent);
    Ok(())
}

#[tauri::command]
pub async fn browser_zoom(app: AppHandle, id: String, zoom: f64) -> Result<(), String> {
    page(&app, &id)?
        .set_zoom(zoom)
        .map_err(text)
}

#[tauri::command]
pub async fn browser_layer(
    app: AppHandle,
    hole: Option<Area>,
    radius: Option<f64>,
    cover: Vec<Area>,
) -> Result<bool, String> {
    #[cfg(windows)]
    {
        let main = app
            .get_webview(crate::MAIN_WINDOW)
            .ok_or_else(|| "no main webview".to_string())?;
        let scale = main.window().scale_factor().map_err(text)?;
        main.with_wry_webview(move |platform| {
            if let Some(host) = host_of(platform) {
                carve(host, scale, hole, radius.unwrap_or(0.0), &cover);
            }
        })
        .map_err(text)?;
        Ok(true)
    }
    #[cfg(not(windows))]
    {
        if let Some(hole) = hole {
            crate::webkit::reshape(&app, crate::webkit::Shape { hole, radius: radius.unwrap_or(0.0), cover });
        }
        Ok(cfg!(target_os = "linux"))
    }
}

#[tauri::command]
pub async fn browser_cdp(
    app: AppHandle,
    id: String,
    method: String,
    params: Value,
) -> Result<Value, String> {
    #[cfg(windows)]
    {
        use webview2_com::CallDevToolsProtocolMethodCompletedHandler;
        use windows_core::{HSTRING, PCWSTR};

        let (sender, receiver) = tokio::sync::oneshot::channel::<Result<String, String>>();
        page(&app, &id)?
            .with_wry_webview(move |platform| {
                let Ok(core) = (unsafe { platform.controller().CoreWebView2() }) else {
                    let _ = sender.send(Err("no page".to_string()));
                    return;
                };
                let done = CallDevToolsProtocolMethodCompletedHandler::create(Box::new(move |result, json| {
                    let _ = sender.send(result.map(|_| json.clone()).map_err(|_| json));
                    Ok(())
                }));
                let (name, body) = (HSTRING::from(method), HSTRING::from(params.to_string()));
                let _ = unsafe {
                    core.CallDevToolsProtocolMethod(PCWSTR(name.as_ptr()), PCWSTR(body.as_ptr()), &done)
                };
            })
            .map_err(text)?;
        let answer = receiver.await.map_err(|_| "no answer".to_string())??;
        serde_json::from_str(&answer).map_err(text)
    }
    #[cfg(not(windows))]
    {
        let _ = (app, id, method, params);
        Err("the devtools protocol is not available here".to_string())
    }
}

#[tauri::command]
pub async fn browser_release(app: AppHandle) -> Result<(), String> {
    app.get_webview(crate::MAIN_WINDOW)
        .ok_or_else(|| "no main webview".to_string())?
        .set_focus()
        .map_err(text)
}

#[tauri::command]
pub async fn browser_keys(state: State<'_, BrowserKeys>, keys: Vec<String>) -> Result<(), String> {
    *state.0.lock().unwrap() = keys.into_iter().collect();
    Ok(())
}

#[tauri::command]
pub async fn browser_headers(app: AppHandle, id: String, url: String) -> Result<HashMap<String, String>, String> {
    let webview = page(&app, &id)?;
    let target = parse(&url)?;
    let mut headers = HashMap::new();
    if let Ok(shown) = webview.url() {
        headers.insert("Referer".to_string(), format!("{}/", shown.origin().ascii_serialization()));
    }
    let cookies = tauri::async_runtime::spawn_blocking(move || webview.cookies_for_url(target))
        .await
        .map_err(text)?
        .map_err(text)?;
    let jar = cookies
        .iter()
        .map(|cookie| format!("{}={}", cookie.name(), cookie.value()))
        .collect::<Vec<_>>()
        .join("; ");
    if !jar.is_empty() {
        headers.insert("Cookie".to_string(), jar);
    }
    Ok(headers)
}

#[tauri::command]
pub async fn browser_download(
    app: AppHandle,
    downloads: State<'_, BrowserDownloads>,
    transfer: String,
    url: String,
    headers: HashMap<String, String>,
    name: String,
    target: Option<String>,
    on_progress: Channel<Progress>,
) -> Result<Option<String>, String> {
    let source = parse(&url)?;
    let destination = match target {
        Some(path) => PathBuf::from(path),
        None => free_path(&app.path().download_dir().map_err(text)?, &name),
    };
    let partial = partial_of(&destination);
    let sent: HeaderMap = headers
        .iter()
        .filter_map(|(key, value)| Some((HeaderName::from_bytes(key.as_bytes()).ok()?, HeaderValue::from_str(value).ok()?)))
        .collect();
    let cancelled = Arc::new(AtomicBool::new(false));
    downloads.0.lock().unwrap().insert(transfer.clone(), cancelled.clone());
    let saved = save(&source, &sent, &partial, &cancelled, |progress| {
        let _ = on_progress.send(progress);
    })
    .await;
    downloads.0.lock().unwrap().remove(&transfer);
    match saved {
        Ok(true) => {
            tokio::fs::rename(&partial, &destination).await.map_err(text)?;
            Ok(Some(destination.to_string_lossy().into_owned()))
        }
        Ok(false) => {
            let _ = tokio::fs::remove_file(&partial).await;
            Ok(None)
        }
        Err(error) => {
            let _ = tokio::fs::remove_file(&partial).await;
            Err(error)
        }
    }
}

#[tauri::command]
pub fn browser_download_cancel(downloads: State<'_, BrowserDownloads>, transfer: String) {
    if let Some(flag) = downloads.0.lock().unwrap().get(&transfer) {
        flag.store(true, Ordering::SeqCst);
    }
}
