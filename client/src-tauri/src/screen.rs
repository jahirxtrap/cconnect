use std::time::Duration;

use tauri::ipc::Response;
use tauri::{Runtime, WebviewWindow};
#[cfg(not(target_os = "linux"))]
use {
    std::sync::{Mutex, PoisonError},
    tauri::{AppHandle, Manager, Monitor, WebviewWindowBuilder},
    tokio::sync::oneshot,
    xcap::image::{
        codecs::png::{CompressionType, FilterType, PngEncoder},
        imageops, ExtendedColorType, ImageEncoder, RgbaImage,
    },
};

pub(crate) const CROP_WINDOW: &str = "crop";
const SETTLE: Duration = Duration::from_millis(250);

#[cfg(not(target_os = "linux"))]
#[derive(serde::Deserialize)]
pub(crate) struct Area {
    x: f64,
    y: f64,
    width: f64,
    height: f64,
}

#[cfg(not(target_os = "linux"))]
struct Pending {
    preview: Vec<u8>,
    reply: oneshot::Sender<Option<Area>>,
}

#[cfg(not(target_os = "linux"))]
static PENDING: Mutex<Option<Pending>> = Mutex::new(None);

fn text(error: impl std::fmt::Display) -> String {
    error.to_string()
}

async fn hide<R: Runtime>(window: &WebviewWindow<R>) -> Result<(), String> {
    window.hide().map_err(text)?;
    tokio::time::sleep(SETTLE).await;
    Ok(())
}

fn reveal<R: Runtime>(window: &WebviewWindow<R>) {
    let _ = window.show();
    let _ = window.set_focus();
}

#[cfg(target_os = "linux")]
#[tauri::command]
pub(crate) async fn screen_capture<R: Runtime>(window: WebviewWindow<R>) -> Result<Response, String> {
    hide(&window).await?;
    let shot = portal(false).await;
    reveal(&window);
    shot.map(Response::new)
}

#[cfg(target_os = "linux")]
#[tauri::command]
pub(crate) async fn screen_crop<R: Runtime>(window: WebviewWindow<R>) -> Result<Response, String> {
    hide(&window).await?;
    let shot = portal(true).await;
    reveal(&window);
    shot.map(Response::new)
}

#[cfg(target_os = "linux")]
async fn portal(interactive: bool) -> Result<Vec<u8>, String> {
    use ashpd::desktop::{screenshot::Screenshot, ResponseError};
    let request = Screenshot::request().interactive(interactive).modal(true).send().await;
    let shot = match request.and_then(|request| request.response()) {
        Ok(shot) => shot,
        Err(ashpd::Error::Response(ResponseError::Cancelled)) => return Ok(Vec::new()),
        Err(error) => return Err(error.to_string()),
    };
    let path = tauri::Url::parse(shot.uri().as_str())
        .map_err(text)?
        .to_file_path()
        .map_err(|()| String::from("the screenshot is not a local file"))?;
    std::fs::read(path).map_err(text)
}

#[cfg(not(target_os = "linux"))]
#[tauri::command]
pub(crate) async fn screen_capture<R: Runtime>(window: WebviewWindow<R>) -> Result<Response, String> {
    let monitor = window.current_monitor().map_err(text)?.ok_or("no monitor")?;
    hide(&window).await?;
    let shot = blocking(move || shoot(&monitor).and_then(|image| png(&image))).await;
    reveal(&window);
    shot.map(Response::new)
}

#[cfg(not(target_os = "linux"))]
#[tauri::command]
pub(crate) async fn screen_crop<R: Runtime>(app: AppHandle<R>, window: WebviewWindow<R>) -> Result<Response, String> {
    let monitor = window.current_monitor().map_err(text)?.ok_or("no monitor")?;
    hide(&window).await?;
    let shot = pick(&app, monitor).await;
    if let Some(cropper) = app.get_webview_window(CROP_WINDOW) {
        let _ = cropper.destroy();
    }
    reveal(&window);
    shot.map(Response::new)
}

#[cfg(not(target_os = "linux"))]
#[tauri::command]
pub(crate) fn screen_crop_source() -> Response {
    let mut pending = PENDING.lock().unwrap_or_else(PoisonError::into_inner);
    Response::new(pending.as_mut().map(|pending| std::mem::take(&mut pending.preview)).unwrap_or_default())
}

#[cfg(not(target_os = "linux"))]
#[tauri::command]
pub(crate) fn screen_crop_ready<R: Runtime>(window: WebviewWindow<R>) -> Result<(), String> {
    window.show().map_err(text)?;
    window.set_focus().map_err(text)
}

#[cfg(not(target_os = "linux"))]
#[tauri::command]
pub(crate) fn screen_crop_finish(area: Option<Area>) {
    answer(area);
}

#[cfg(not(target_os = "linux"))]
pub(crate) fn abandon() {
    answer(None);
}

#[cfg(not(target_os = "linux"))]
fn answer(area: Option<Area>) {
    if let Some(pending) = PENDING.lock().unwrap_or_else(PoisonError::into_inner).take() {
        let _ = pending.reply.send(area);
    }
}

#[cfg(not(target_os = "linux"))]
async fn pick<R: Runtime>(app: &AppHandle<R>, monitor: Monitor) -> Result<Vec<u8>, String> {
    let source = monitor.clone();
    let (image, preview) = blocking(move || {
        let image = shoot(&source)?;
        let preview = png(&image)?;
        Ok((image, preview))
    })
    .await?;
    let (reply, chosen) = oneshot::channel();
    *PENDING.lock().unwrap_or_else(PoisonError::into_inner) = Some(Pending { preview, reply });
    open(app, &monitor)?;
    match chosen.await.ok().flatten() {
        Some(area) => blocking(move || png(&cut(&image, &area))).await,
        None => Ok(Vec::new()),
    }
}

#[cfg(not(target_os = "linux"))]
fn open<R: Runtime>(app: &AppHandle<R>, monitor: &Monitor) -> Result<(), String> {
    let mut config = crate::window_config(app, CROP_WINDOW)?;
    config.visible = false;
    config.focus = true;
    config.center = false;
    config.decorations = false;
    config.shadow = false;
    config.resizable = false;
    config.maximizable = false;
    config.minimizable = false;
    config.always_on_top = true;
    config.skip_taskbar = true;
    let window = WebviewWindowBuilder::from_config(app, &config)
        .and_then(|builder| builder.build())
        .map_err(text)?;
    window.set_position(*monitor.position()).map_err(text)?;
    window.set_size(*monitor.size()).map_err(text)
}

#[cfg(not(target_os = "linux"))]
async fn blocking<T: Send + 'static>(work: impl FnOnce() -> Result<T, String> + Send + 'static) -> Result<T, String> {
    tauri::async_runtime::spawn_blocking(work).await.map_err(text)?
}

#[cfg(not(target_os = "linux"))]
fn shoot(monitor: &Monitor) -> Result<RgbaImage, String> {
    let position = monitor.position();
    let size = monitor.size();
    let x = position.x + (size.width / 2) as i32;
    let y = position.y + (size.height / 2) as i32;
    #[cfg(target_os = "macos")]
    let (x, y) = {
        let scale = monitor.scale_factor();
        ((f64::from(x) / scale) as i32, (f64::from(y) / scale) as i32)
    };
    xcap::Monitor::from_point(x, y).and_then(|found| found.capture_image()).map_err(text)
}

#[cfg(not(target_os = "linux"))]
fn png(image: &RgbaImage) -> Result<Vec<u8>, String> {
    let mut bytes = Vec::new();
    PngEncoder::new_with_quality(&mut bytes, CompressionType::Fast, FilterType::Adaptive)
        .write_image(image.as_raw(), image.width(), image.height(), ExtendedColorType::Rgba8)
        .map_err(text)?;
    Ok(bytes)
}

#[cfg(not(target_os = "linux"))]
fn cut(image: &RgbaImage, area: &Area) -> RgbaImage {
    let (width, height) = (f64::from(image.width()), f64::from(image.height()));
    let at = |fraction: f64, whole: f64| (fraction * whole).round().clamp(0.0, whole) as u32;
    imageops::crop_imm(
        image,
        at(area.x, width),
        at(area.y, height),
        at(area.width, width).max(1),
        at(area.height, height).max(1),
    )
    .to_image()
}
