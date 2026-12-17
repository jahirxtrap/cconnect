#[cfg(desktop)]
use std::sync::{Mutex, MutexGuard, PoisonError};
#[cfg(desktop)]
use tauri::{Emitter, LogicalSize, Manager, PhysicalPosition, WebviewWindow};
#[cfg(target_os = "android")]
use std::sync::atomic::{AtomicBool, Ordering};
#[cfg(target_os = "android")]
use tauri::Manager;
#[cfg(not(any(target_os = "linux", target_os = "android")))]
use tauri::{PhysicalSize, Size};
use tauri::{AppHandle, Runtime, WebviewWindowBuilder};

pub(crate) const COMPANION_WINDOW: &str = "companion";
#[cfg(desktop)]
pub(crate) const SHOWN_EVENT: &str = "companion-shown";
#[cfg(desktop)]
pub(crate) const NOTICE_WINDOW: &str = "companion-notice";
#[cfg(desktop)]
const EXPAND_EVENT: &str = "companion-expand";
#[cfg(target_os = "macos")]
const COLLAPSE_EVENT: &str = "companion-collapse";
#[cfg(target_os = "android")]
pub(crate) const ACTIVITY: &str = "CompanionActivity";
#[cfg(target_os = "android")]
pub(crate) const MAIN_ACTIVITY: &str = "MainActivity";
#[cfg(target_os = "android")]
static KEEP: AtomicBool = AtomicBool::new(false);

#[cfg(desktop)]
const MIN_WIDTH: f64 = 340.0;
#[cfg(desktop)]
const MIN_HEIGHT: f64 = 420.0;
#[cfg(desktop)]
const MARGIN: f64 = 16.0;
#[cfg(desktop)]
const ICON: &[u8] = include_bytes!("../icons/companion.png");
#[cfg(desktop)]
static TOGGLING: tauri::async_runtime::Mutex<()> = tauri::async_runtime::Mutex::const_new(());
#[cfg(desktop)]
static FOLDED: Mutex<Option<Folded>> = Mutex::new(None);
#[cfg(desktop)]
static NOTICING: tauri::async_runtime::Mutex<()> = tauri::async_runtime::Mutex::const_new(());
#[cfg(desktop)]
static NOTICE: Mutex<Option<Notice>> = Mutex::new(None);

#[cfg(desktop)]
#[derive(Clone, Copy)]
struct Folded {
    size: LogicalSize<f64>,
    side: i32,
}

#[cfg(desktop)]
#[derive(Clone, serde::Serialize)]
pub(crate) struct Notice {
    title: String,
    body: Option<String>,
    left: bool,
}

#[cfg(desktop)]
fn corner<R: Runtime>(app: &AppHandle<R>, width: f64, height: f64) -> Option<(f64, f64)> {
    let monitor = app.get_webview_window(crate::MAIN_WINDOW)?.current_monitor().ok()??;
    let scale = monitor.scale_factor();
    let area = monitor.work_area();
    let right = (f64::from(area.position.x) + f64::from(area.size.width)) / scale;
    let bottom = (f64::from(area.position.y) + f64::from(area.size.height)) / scale;
    Some((right - width - MARGIN, bottom - height - MARGIN))
}

#[cfg(desktop)]
#[tauri::command]
pub(crate) async fn companion_toggle<R: Runtime>(
    app: AppHandle<R>,
    title: String,
    focus: bool,
    width: f64,
    height: f64,
    circle: Option<f64>,
) -> Result<bool, String> {
    let _turn = TOGGLING.lock().await;
    if let Some(window) = app.get_webview_window(COMPANION_WINDOW) {
        window.destroy().map_err(|error| error.to_string())?;
        return Ok(false);
    }
    let mut config = crate::window_config(&app, COMPANION_WINDOW)?;
    config.title = title;
    config.focus = focus;
    config.width = width;
    config.height = height;
    config.min_width = Some(MIN_WIDTH);
    config.min_height = Some(MIN_HEIGHT);
    config.center = false;
    config.always_on_top = true;
    config.skip_taskbar = true;
    config.maximizable = false;
    config.minimizable = cfg!(target_os = "macos");
    config.transparent = true;
    config.background_color = None;
    #[cfg(not(target_os = "macos"))]
    {
        config.decorations = false;
    }
    let circle = circle.filter(|_| !cfg!(target_os = "linux"));
    if let Some(diameter) = circle {
        config.width = diameter;
        config.height = diameter;
        config.min_width = None;
        config.min_height = None;
        config.resizable = false;
        config.shadow = false;
        config.decorations = false;
    }
    if let Some((x, y)) = corner(&app, config.width, config.height) {
        config.x = Some(x);
        config.y = Some(y);
    }
    *folded() = None;
    let window = WebviewWindowBuilder::from_config(&app, &config)
        .and_then(|builder| builder.icon(tauri::image::Image::from_bytes(ICON)?))
        .and_then(|builder| builder.build())
        .map_err(|error| error.to_string())?;
    #[cfg(windows)]
    crate::caption::hold_key_menu(&window.as_ref().window());
    #[cfg(target_os = "macos")]
    collapse_on_minimize(&window);
    let size = LogicalSize::new(width, height);
    let _ = match circle {
        Some(diameter) => fold_from(&window, size, diameter),
        None => expand_restored(&window, size),
    };
    let _ = app.emit(SHOWN_EVENT, true);
    Ok(true)
}

#[cfg(desktop)]
#[tauri::command]
pub(crate) fn companion_collapse<R: Runtime>(window: WebviewWindow<R>, collapsed: bool, diameter: f64) -> Result<(), String> {
    if collapsed { collapse(&window, diameter) } else { expand(&window) }.map_err(|error| error.to_string())
}

#[cfg(desktop)]
fn folded() -> MutexGuard<'static, Option<Folded>> {
    FOLDED.lock().unwrap_or_else(PoisonError::into_inner)
}

#[cfg(desktop)]
fn client_corner<R: Runtime>(window: &WebviewWindow<R>) -> tauri::Result<(i32, i32)> {
    let origin = window.inner_position()?;
    Ok((origin.x + window.inner_size()?.width as i32, origin.y))
}

#[cfg(desktop)]
fn collapse<R: Runtime>(window: &WebviewWindow<R>, diameter: f64) -> tauri::Result<()> {
    if folded().is_some() {
        return Ok(());
    }
    let size = window.inner_size()?.to_logical(window.scale_factor()?);
    fold_from(window, size, diameter)
}

#[cfg(desktop)]
fn fold_from<R: Runtime>(window: &WebviewWindow<R>, size: LogicalSize<f64>, diameter: f64) -> tauri::Result<()> {
    let side = (diameter * window.scale_factor()?).round() as i32;
    *folded() = Some(Folded { size, side });
    fold(window, side)
}

#[cfg(not(any(target_os = "linux", target_os = "android")))]
fn fold<R: Runtime>(window: &WebviewWindow<R>, side: i32) -> tauri::Result<()> {
    let (right, top) = client_corner(window)?;
    window.set_shadow(false)?;
    window.set_resizable(false)?;
    window.set_min_size(None::<Size>)?;
    #[cfg(target_os = "macos")]
    window.set_decorations(false)?;
    window.set_size(PhysicalSize::new(side as u32, side as u32))?;
    window.set_position(PhysicalPosition::new(right - side, top))
}

#[cfg(not(any(target_os = "linux", target_os = "android")))]
fn unfold<R: Runtime>(window: &WebviewWindow<R>, size: LogicalSize<f64>) -> tauri::Result<()> {
    #[cfg(target_os = "macos")]
    window.set_decorations(true)?;
    #[cfg(target_os = "macos")]
    collapse_on_minimize(window);
    window.set_resizable(true)?;
    window.set_shadow(true)?;
    window.set_min_size(Some(LogicalSize::new(MIN_WIDTH, MIN_HEIGHT)))?;
    window.set_size(size)
}

/// Shows only the circle, without moving or resizing the window.
#[cfg(target_os = "linux")]
fn fold<R: Runtime>(window: &WebviewWindow<R>, side: i32) -> tauri::Result<()> {
    window.set_resizable(false)?;
    cut(window, Some(side))
}

#[cfg(target_os = "linux")]
fn unfold<R: Runtime>(window: &WebviewWindow<R>, _size: LogicalSize<f64>) -> tauri::Result<()> {
    cut(window, None)?;
    window.set_resizable(true)
}

#[cfg(target_os = "linux")]
fn cut<R: Runtime>(window: &WebviewWindow<R>, side: Option<i32>) -> tauri::Result<()> {
    use gtk::prelude::WidgetExt;

    let (frame, content) = (window.gtk_window()?, window.default_vbox()?);
    let circle = side.map(|side| {
        let side = side / frame.scale_factor();
        let area = content.allocation();
        crate::region::rounded(area.x() + area.width() - side, area.y(), side, side, side / 2)
    });
    frame.shape_combine_region(circle.as_ref());
    frame.input_shape_combine_region(circle.as_ref());
    frame.queue_draw();
    Ok(())
}

#[cfg(desktop)]
fn expand<R: Runtime>(window: &WebviewWindow<R>) -> tauri::Result<()> {
    let Some(Folded { size, .. }) = folded().take() else {
        return Ok(());
    };
    let (right, top) = client_corner(window)?;
    unfold(window, size)?;
    let inner = window.inner_size()?;
    let (outer_at, inner_at) = (window.outer_position()?, window.inner_position()?);
    let (dx, dy) = (inner_at.x - outer_at.x, inner_at.y - outer_at.y);
    let (mut x, mut y) = (right - inner.width as i32, top);
    if let Some(monitor) = window.current_monitor()? {
        let area = monitor.work_area();
        x = x.min(area.position.x + area.size.width as i32 - inner.width as i32).max(area.position.x);
        y = y.min(area.position.y + area.size.height as i32 - inner.height as i32).max(area.position.y + dy);
    }
    window.set_position(PhysicalPosition::new(x - dx, y - dy))
}

#[cfg(desktop)]
fn expand_restored<R: Runtime>(window: &WebviewWindow<R>, size: LogicalSize<f64>) -> tauri::Result<()> {
    let restored: LogicalSize<f64> = window.inner_size()?.to_logical(window.scale_factor()?);
    if restored.width.ceil() >= MIN_WIDTH {
        return Ok(());
    }
    *folded() = Some(Folded { size, side: 0 });
    expand(window)
}

#[cfg(target_os = "macos")]
fn collapse_on_minimize<R: Runtime>(window: &WebviewWindow<R>) {
    let companion = window.clone();
    let _ = window.run_on_main_thread(move || {
        let app = companion.app_handle().clone();
        crate::minimize::replace(&companion, move || {
            let _ = app.emit_to(COMPANION_WINDOW, COLLAPSE_EVENT, ());
        });
    });
}

#[cfg(desktop)]
fn notice_spot<R: Runtime>(circle: &WebviewWindow<R>, width: f64, height: f64) -> tauri::Result<(PhysicalPosition<i32>, bool)> {
    let scale = circle.scale_factor()?;
    let (right, top) = client_corner(circle)?;
    let side = folded().map_or(0, |folded| folded.side);
    let (width, height) = ((width * scale).round() as i32, (height * scale).round() as i32);
    let mut y = top + (side - height) / 2;
    let mut left = true;
    if let Some(monitor) = circle.current_monitor()? {
        let area = monitor.work_area();
        left = right - side / 2 > area.position.x + area.size.width as i32 / 2;
        y = y.min(area.position.y + area.size.height as i32 - height).max(area.position.y);
    }
    Ok((PhysicalPosition::new(if left { right - side - width } else { right }, y), left))
}

#[cfg(desktop)]
fn show_notice<R: Runtime>(circle: &WebviewWindow<R>, title: String, body: Option<String>, width: f64, height: f64) -> tauri::Result<()> {
    let app = circle.app_handle();
    let (position, left) = notice_spot(circle, width, height)?;
    *NOTICE.lock().unwrap_or_else(PoisonError::into_inner) = Some(Notice { title, body, left });
    if let Some(notice) = app.get_webview_window(NOTICE_WINDOW) {
        notice.hide()?;
        notice.set_position(position)?;
        return notice.reload();
    }
    let mut config = crate::window_config(app, NOTICE_WINDOW).map_err(std::io::Error::other)?;
    config.visible = false;
    config.focus = false;
    config.focusable = false;
    config.width = width;
    config.height = height;
    config.min_width = None;
    config.min_height = None;
    config.center = false;
    config.decorations = false;
    config.shadow = false;
    config.resizable = false;
    config.maximizable = false;
    config.minimizable = false;
    config.always_on_top = true;
    config.skip_taskbar = true;
    config.transparent = true;
    config.background_color = None;
    WebviewWindowBuilder::from_config(app, &config)?.build()?.set_position(position)
}

#[cfg(desktop)]
#[tauri::command]
pub(crate) async fn companion_notice<R: Runtime>(
    window: WebviewWindow<R>,
    title: String,
    body: Option<String>,
    width: f64,
    height: f64,
) -> Result<(), String> {
    let _turn = NOTICING.lock().await;
    show_notice(&window, title, body, width, height).map_err(|error| error.to_string())
}

/// Whether the system lets the app place its windows, which Wayland does not.
#[cfg(desktop)]
#[tauri::command]
pub(crate) fn companion_places() -> bool {
    #[cfg(target_os = "linux")]
    {
        use gtk::prelude::DisplayExtManual;

        gtk::gdk::Display::default().is_some_and(|display| !display.backend().is_wayland())
    }
    #[cfg(not(target_os = "linux"))]
    true
}

#[cfg(desktop)]
#[tauri::command]
pub(crate) fn companion_notice_text() -> Option<Notice> {
    NOTICE.lock().unwrap_or_else(PoisonError::into_inner).clone()
}

#[cfg(desktop)]
#[tauri::command]
pub(crate) fn companion_notice_ready<R: Runtime>(window: WebviewWindow<R>) -> Result<(), String> {
    window.show().map_err(|error| error.to_string())
}

#[cfg(desktop)]
#[tauri::command]
pub(crate) fn companion_notice_close<R: Runtime>(app: AppHandle<R>, expand: bool) {
    close_notice(&app);
    if expand {
        let _ = app.emit_to(COMPANION_WINDOW, EXPAND_EVENT, ());
    }
}

#[cfg(desktop)]
fn close_notice<R: Runtime>(app: &AppHandle<R>) {
    NOTICE.lock().unwrap_or_else(PoisonError::into_inner).take();
    if let Some(notice) = app.get_webview_window(NOTICE_WINDOW) {
        let _ = notice.destroy();
    }
}

#[cfg(desktop)]
pub(crate) fn closed<R: Runtime>(app: &AppHandle<R>) {
    close_notice(app);
    let _ = app.emit(SHOWN_EVENT, false);
}

#[cfg(target_os = "android")]
pub(crate) fn attach<R: Runtime>(app: &AppHandle<R>, label: &str, activity_id: i32) {
    let Ok(config) = crate::window_config(app, label) else {
        return;
    };
    let _ = WebviewWindowBuilder::from_config(app, &config).and_then(|builder| builder.activity_id(activity_id).build());
}

#[cfg(target_os = "android")]
#[tauri::command]
pub(crate) fn companion_keep(kept: bool) {
    KEEP.store(kept, Ordering::Relaxed);
}

#[cfg(target_os = "android")]
pub(crate) fn keeps<R: Runtime>(app: &AppHandle<R>) -> bool {
    KEEP.load(Ordering::Relaxed) && app.get_webview_window(COMPANION_WINDOW).is_some()
}
