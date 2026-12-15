use tauri::utils::config::WindowConfig;
#[cfg(desktop)]
use tauri::Emitter;
use tauri::{AppHandle, Manager, Runtime, WebviewWindowBuilder};

pub(crate) const COMPANION_WINDOW: &str = "companion";
#[cfg(desktop)]
pub(crate) const SHOWN_EVENT: &str = "companion-shown";
#[cfg(target_os = "android")]
pub(crate) const ACTIVITY: &str = "CompanionActivity";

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

fn config<R: Runtime>(app: &AppHandle<R>) -> Result<WindowConfig, String> {
    let mut config = app
        .config()
        .app
        .windows
        .first()
        .cloned()
        .ok_or_else(|| String::from("no window config"))?;
    config.label = COMPANION_WINDOW.into();
    config.visible = true;
    Ok(config)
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
) -> Result<bool, String> {
    let _turn = TOGGLING.lock().await;
    if let Some(window) = app.get_webview_window(COMPANION_WINDOW) {
        window.destroy().map_err(|error| error.to_string())?;
        return Ok(false);
    }
    let mut config = config(&app)?;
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
    config.minimizable = false;
    #[cfg(not(target_os = "macos"))]
    {
        config.decorations = false;
    }
    if let Some((x, y)) = corner(&app, width, height) {
        config.x = Some(x);
        config.y = Some(y);
    }
    let _window = WebviewWindowBuilder::from_config(&app, &config)
        .and_then(|builder| builder.icon(tauri::image::Image::from_bytes(ICON)?))
        .and_then(|builder| builder.build())
        .map_err(|error| error.to_string())?;
    #[cfg(windows)]
    crate::caption::hold_key_menu(&_window.as_ref().window());
    let _ = app.emit(SHOWN_EVENT, true);
    Ok(true)
}

#[cfg(desktop)]
pub(crate) fn closed<R: Runtime>(app: &AppHandle<R>) {
    let _ = app.emit(SHOWN_EVENT, false);
}

#[cfg(target_os = "android")]
pub(crate) fn attach<R: Runtime>(app: &AppHandle<R>, activity_id: i32) {
    let Ok(config) = config(app) else {
        return;
    };
    let _ = WebviewWindowBuilder::from_config(app, &config).and_then(|builder| builder.activity_id(activity_id).build());
}
