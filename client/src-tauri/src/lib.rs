#[cfg(target_os = "android")]
mod android;
#[cfg(desktop)]
mod browser;
#[cfg(windows)]
mod caption;
#[cfg(target_os = "linux")]
mod clipboard;
#[cfg(any(desktop, target_os = "android"))]
mod companion;
#[cfg(desktop)]
mod download;
mod engines;
#[cfg(desktop)]
mod file_drag;
#[cfg(desktop)]
mod local_server;
mod loopback;
mod media;
#[cfg(target_os = "macos")]
mod minimize;
mod network;
#[cfg(desktop)]
mod notices;
mod oauth;
#[cfg(desktop)]
mod opened;
mod pages;
mod ports;
#[cfg(desktop)]
mod presence;
mod preview;
#[cfg(target_os = "linux")]
mod region;
#[cfg(desktop)]
mod screen;
mod secret;
mod shield;
#[cfg(target_os = "linux")]
mod speech;
#[cfg(target_os = "linux")]
mod speechd;
mod ssh;
#[cfg(desktop)]
mod system;
#[cfg(desktop)]
mod update;
#[cfg(any(target_os = "macos", target_os = "linux"))]
mod webkit;

#[cfg(desktop)]
use tauri::Manager;

pub(crate) const MAIN_WINDOW: &str = "main";
pub(crate) const PAGE_SCRIPT: &str = concat!(
    "(() => {\nconst reportsMedia = ",
    cfg!(target_os = "android"),
    ";\nconst watchIcon = ",
    include_str!("../../../backend/core/scripts/page_icon.js"),
    ";\nconst watchHold = ",
    include_str!("../../../backend/core/scripts/page_hold.js"),
    ";\n",
    include_str!("../../../backend/core/scripts/page_blobs.js"),
    ";\n",
    include_str!("page.js"),
    "})();\n"
);
#[cfg(desktop)]
const TRAY_ID: &str = "cconnect";

#[cfg(any(desktop, target_os = "android"))]
pub(crate) fn window_config(
    app: &tauri::AppHandle,
    label: &str,
) -> Result<tauri::utils::config::WindowConfig, String> {
    let mut config = app
        .config()
        .app
        .windows
        .first()
        .cloned()
        .ok_or_else(|| String::from("no window config"))?;
    config.label = label.into();
    config.visible = true;
    Ok(config)
}

#[cfg(desktop)]
pub(crate) fn overlay_config(
    app: &tauri::AppHandle,
    label: &str,
) -> Result<tauri::utils::config::WindowConfig, String> {
    let mut config = window_config(app, label)?;
    config.visible = false;
    config.center = false;
    config.decorations = false;
    config.shadow = false;
    config.resizable = false;
    config.maximizable = false;
    config.minimizable = false;
    config.always_on_top = true;
    config.skip_taskbar = true;
    Ok(config)
}

#[cfg(all(desktop, debug_assertions))]
const DEVELOP_ID: &str = ".dev";
#[cfg(all(desktop, debug_assertions))]
const DEVELOP_NAME: &str = " Dev";

#[cfg(all(desktop, debug_assertions))]
fn develop(context: &mut tauri::Context) {
    let config = context.config_mut();
    config.identifier.push_str(DEVELOP_ID);
    let name = format!("{}{DEVELOP_NAME}", config.product_name.as_deref().unwrap_or_default());
    let title = format!("{name} [v{}]", config.version.as_deref().unwrap_or_default());
    for window in &mut config.app.windows {
        window.title = title.clone();
        window.browser_accelerator_keys = true;
    }
    config.product_name = Some(name.clone());
    context.package_info_mut().name = name;
}

#[cfg(desktop)]
fn state_flags() -> tauri_plugin_window_state::StateFlags {
    use tauri_plugin_window_state::StateFlags;
    StateFlags::all() & !StateFlags::VISIBLE & !StateFlags::DECORATIONS
}

#[cfg(desktop)]
const BACKGROUND_FLAG: &str = "--background";
#[cfg(desktop)]
const SCREEN_WIDTH_FRACTION: f64 = 0.8;
#[cfg(desktop)]
const SCREEN_HEIGHT_FRACTION: f64 = 0.85;

#[cfg(desktop)]
fn present_window(app: &tauri::App, visible: bool) {
    use tauri::{LogicalPosition, LogicalSize};

    let Some(window) = app.get_webview_window(MAIN_WINDOW) else {
        return;
    };

    let stored = app
        .path()
        .app_config_dir()
        .map(|dir| dir.join(tauri_plugin_window_state::DEFAULT_FILENAME));
    let restored = matches!(stored, Ok(path) if path.exists());

    if !restored && let Ok(Some(monitor)) = window.current_monitor() {
        let scale = monitor.scale_factor();
        let area = monitor.work_area();
        let available_width = f64::from(area.size.width) / scale;
        let available_height = f64::from(area.size.height) / scale;
        let width = (available_width * SCREEN_WIDTH_FRACTION).round();
        let height = (available_height * SCREEN_HEIGHT_FRACTION).round();

        let _ = window.set_size(LogicalSize::new(width, height));
        let _ = window.set_position(LogicalPosition::new(
            (f64::from(area.position.x) / scale + (available_width - width) / 2.0).round(),
            (f64::from(area.position.y) / scale + (available_height - height) / 2.0).round(),
        ));
    }

    #[cfg(not(target_os = "macos"))]
    let _ = window.set_decorations(false);
    if visible {
        let _ = window.show();
    }
}

#[cfg(desktop)]
fn in_background(args: &[String]) -> bool {
    args.iter().any(|arg| arg == BACKGROUND_FLAG)
}

#[cfg(desktop)]
fn reveal(app: &tauri::AppHandle) {
    let Some(window) = app.get_webview_window(MAIN_WINDOW) else {
        return;
    };
    let _ = window.show();
    let _ = window.unminimize();
    let _ = window.set_focus();
}

#[cfg(windows)]
fn hide_helper_windows() {
    use windows_sys::Win32::Foundation::{HWND, LPARAM};
    use windows_sys::Win32::System::Threading::GetCurrentProcessId;
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        EnumWindows, GetClassNameW, GetWindowThreadProcessId, ShowWindow, SW_HIDE,
    };

    const TAO_EVENT_TARGET: &str = "Tao Thread Event Target";
    const SINGLE_INSTANCE_SUFFIX: &str = "-sic";

    unsafe extern "system" fn visit(window: HWND, _: LPARAM) -> i32 {
        let mut owner = 0u32;
        unsafe { GetWindowThreadProcessId(window, &mut owner) };
        if owner != unsafe { GetCurrentProcessId() } {
            return 1;
        }

        let mut name = [0u16; 64];
        let length = unsafe { GetClassNameW(window, name.as_mut_ptr(), name.len() as i32) };
        let class = String::from_utf16_lossy(&name[..length.max(0) as usize]);
        if class == TAO_EVENT_TARGET || class.ends_with(SINGLE_INSTANCE_SUFFIX) {
            unsafe { ShowWindow(window, SW_HIDE) };
        }
        1
    }

    unsafe { EnumWindows(Some(visit), 0) };
}

#[cfg(windows)]
const UPDATER_FOLDER_MARK: &str = "-updater-";

#[cfg(windows)]
fn drop_update_installers(app_name: &str) {
    let prefix = format!("{app_name}-");
    let Ok(entries) = std::fs::read_dir(std::env::temp_dir()) else {
        return;
    };
    for entry in entries.flatten() {
        let name = entry.file_name();
        let left = name.to_str().and_then(|name| name.strip_prefix(&prefix));
        if left.is_some_and(|rest| rest.contains(UPDATER_FOLDER_MARK)) {
            let _ = std::fs::remove_dir_all(entry.path());
        }
    }
}

#[cfg(windows)]
fn allow_pinch(app: &tauri::App) {
    use tauri_runtime_wry::WebviewWryExt;
    use webview2_com::Microsoft::Web::WebView2::Win32::ICoreWebView2Settings5;
    use windows_core::Interface;

    let Some(window) = app.get_webview_window(MAIN_WINDOW) else {
        return;
    };
    let _ = window.with_wry_webview(|platform| unsafe {
        let Ok(settings) = platform.controller().CoreWebView2().and_then(|core| core.Settings()) else {
            return;
        };
        if let Ok(settings) = settings.cast::<ICoreWebView2Settings5>() {
            let _ = settings.SetIsPinchZoomEnabled(true);
        }
    });
}

#[cfg(windows)]
fn size_by_hand(app: &tauri::App) {
    if let Some(main) = app.get_webview(MAIN_WINDOW) {
        let _ = main.set_auto_resize(false);
    }
}

#[cfg(windows)]
fn follow_window(app: &tauri::AppHandle, size: tauri::PhysicalSize<u32>) {
    let Some(main) = app.get_webview(MAIN_WINDOW) else {
        return;
    };
    let minimized = main.window().is_minimized().unwrap_or(false);
    let _ = main.set_size(if minimized { tauri::PhysicalSize::new(0, 0) } else { size });
}

#[cfg(desktop)]
fn leave(app: &tauri::AppHandle) {
    presence::clear(&app.state::<presence::Presence>());
    local_server::shutdown(&app.state::<local_server::LocalServerState>());
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    #[allow(unused_mut)]
    let mut context = tauri::generate_context!();
    #[cfg(all(desktop, debug_assertions))]
    develop(&mut context);
    let mut builder = tauri::Builder::default().runtime(tauri_runtime_wry::Wry::default());

    #[cfg(desktop)]
    {
        builder = builder.plugin(tauri_plugin_single_instance::init(|app, argv, _cwd| {
            if !in_background(&argv) {
                reveal(app);
            }
            opened::take(app, argv.into_iter().skip(1).collect());
        }));
        builder = builder.plugin(tauri_plugin_autostart::Builder::new().arg(BACKGROUND_FLAG).build());
        builder = builder.manage(opened::Opened::default());
        builder = builder.plugin(
            tauri_plugin_window_state::Builder::default()
                .with_state_flags(state_flags())
                .with_denylist(&[screen::CROP_WINDOW, companion::NOTICE_WINDOW])
                .build(),
        );
        builder = builder.plugin(tauri_plugin_updater::Builder::new().build());
        builder = builder.manage(update::Updates::default());
        builder = builder.manage(browser::BrowserKeys::default());
        builder = builder.manage(browser::BrowserDownloads::default());
        builder = builder.manage(browser::BrowserPosts::default());
        builder = builder.manage(notices::Notices::default());
        builder = builder.manage(notices::Acts::default());
        builder = builder.manage(local_server::LocalServerState::default());
        builder = builder.manage(presence::Presence::default());
        builder = builder.on_page_load(|webview, payload| {
            if webview.label() == MAIN_WINDOW && matches!(payload.event(), tauri::webview::PageLoadEvent::Started) {
                browser::hide_all(webview.app_handle());
            }
        });
    }

    #[cfg(mobile)]
    {
        builder = builder.plugin(tauri_plugin_barcode_scanner::init());
    }

    #[cfg(target_os = "linux")]
    {
        builder = builder.manage(speech::Speech::default());
    }

    builder
        .setup(|_app| {
            media::prepare(_app.handle());
            #[cfg(windows)]
            drop_update_installers(&_app.package_info().name);
            #[cfg(desktop)]
            let args: Vec<String> = std::env::args().skip(1).collect();
            #[cfg(desktop)]
            let visible = update::just_installed(_app.handle()) || !in_background(&args);
            #[cfg(windows)]
            hide_helper_windows();
            #[cfg(windows)]
            allow_pinch(_app);
            #[cfg(windows)]
            size_by_hand(_app);
            #[cfg(desktop)]
            present_window(_app, visible);
            #[cfg(windows)]
            if let Some(main) = _app.get_window(MAIN_WINDOW) {
                caption::own_frame(&main);
            }
            #[cfg(windows)]
            browser::hold_keyboard(_app.handle());
            #[cfg(desktop)]
            opened::take(_app.handle(), args);
            #[cfg(desktop)]
            notices::listen(_app.handle());
            #[cfg(target_os = "android")]
            android::install(_app.handle());
            Ok(())
        })
        .plugin(tauri_plugin_opener::Builder::new().open_js_links_on_click(false).build())
        .plugin(tauri_plugin_clipboard_manager::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(pages::keep())
        .manage(pages::Framed::default())
        .manage(ssh::SshState::default())
        .manage(oauth::OauthState::default())
        .manage(shield::Shield::default())
        .manage(preview::Previews::default())
        .register_asynchronous_uri_scheme_protocol(preview::SCHEME, preview::serve)
        .manage(media::Media::default())
        .manage(ports::Ports::default())
        .invoke_handler(tauri::generate_handler![
            ports::port_open,
            ports::port_close,
            ports::port_list,
            ssh::ssh_connect,
            ssh::ssh_send,
            ssh::ssh_resize,
            ssh::ssh_close,
            #[cfg(desktop)]
            local_server::local_server_status,
            #[cfg(desktop)]
            local_server::local_server_start,
            #[cfg(desktop)]
            local_server::local_server_stop,
            #[cfg(desktop)]
            local_server::local_server_restart,
            #[cfg(desktop)]
            local_server::local_server_update,
            #[cfg(desktop)]
            system::system_accent,
            secret::secret_protect,
            secret::secret_unprotect,
            secret::secret_available,
            oauth::oauth_start,
            oauth::oauth_wait,
            oauth::oauth_cancel,
            #[cfg(desktop)]
            presence::presence_set,
            #[cfg(desktop)]
            presence::presence_clear,
            pages::pages_framed,
            preview::preview_open,
            preview::preview_close,
            media::media_open,
            media::media_close,
            engines::engines_open,
            #[cfg(desktop)]
            file_drag::drag_file,
            #[cfg(target_os = "android")]
            companion::companion_keep,
            #[cfg(desktop)]
            companion::companion_toggle,
            #[cfg(desktop)]
            companion::companion_collapse,
            #[cfg(desktop)]
            companion::companion_notice,
            #[cfg(desktop)]
            companion::companion_places,
            #[cfg(desktop)]
            companion::companion_notice_text,
            #[cfg(desktop)]
            companion::companion_notice_ready,
            #[cfg(desktop)]
            companion::companion_notice_close,
            #[cfg(desktop)]
            notices::notice_show,
            #[cfg(desktop)]
            notices::notice_close,
            #[cfg(desktop)]
            notices::notices_acted,
            #[cfg(desktop)]
            screen::screen_capture,
            #[cfg(desktop)]
            screen::screen_crop,
            #[cfg(any(windows, target_os = "macos"))]
            screen::screen_crop_source,
            #[cfg(any(windows, target_os = "macos"))]
            screen::screen_crop_ready,
            #[cfg(any(windows, target_os = "macos"))]
            screen::screen_crop_finish,
            #[cfg(desktop)]
            opened::opened_files,
            #[cfg(desktop)]
            opened::opened_links,
            #[cfg(desktop)]
            opened::saved_open,
            #[cfg(desktop)]
            opened::saved_reveal,
            #[cfg(desktop)]
            browser::browser_open,
            #[cfg(desktop)]
            browser::browser_bounds,
            #[cfg(desktop)]
            browser::browser_visible,
            #[cfg(desktop)]
            browser::browser_navigate,
            #[cfg(desktop)]
            browser::browser_back,
            #[cfg(desktop)]
            browser::browser_forward,
            #[cfg(desktop)]
            browser::browser_reload,
            #[cfg(desktop)]
            browser::browser_focus,
            #[cfg(desktop)]
            browser::browser_close,
            #[cfg(desktop)]
            browser::browser_pick,
            #[cfg(desktop)]
            browser::browser_zoom,
            #[cfg(any(target_os = "macos", target_os = "linux"))]
            browser::browser_agent,
            #[cfg(any(target_os = "macos", target_os = "linux"))]
            browser::browser_capture,
            #[cfg(any(target_os = "macos", target_os = "linux"))]
            browser::browser_clear_site,
            #[cfg(desktop)]
            browser::browser_layer,
            #[cfg(desktop)]
            browser::browser_cdp,
            #[cfg(desktop)]
            browser::browser_release,
            #[cfg(desktop)]
            browser::browser_keys,
            #[cfg(desktop)]
            browser::browser_restart,
            #[cfg(desktop)]
            browser::browser_clear_data,
            #[cfg(desktop)]
            browser::browser_data_size,
            #[cfg(desktop)]
            browser::browser_headers,
            #[cfg(desktop)]
            browser::browser_download,
            #[cfg(desktop)]
            browser::browser_download_cancel,
            #[cfg(desktop)]
            update::update_ready,
            #[cfg(desktop)]
            update::update_cancel,
            #[cfg(desktop)]
            update::update_download,
            #[cfg(desktop)]
            update::update_install,
            #[cfg(windows)]
            caption::window_maximize_area,
            #[cfg(windows)]
            caption::window_menu,
            #[cfg(target_os = "linux")]
            clipboard::clipboard_image,
            #[cfg(target_os = "linux")]
            speech::speech_voices,
            #[cfg(target_os = "linux")]
            speech::speech_speak,
            #[cfg(target_os = "linux")]
            speech::speech_stop,
            shield::browser_shield,
            shield::browser_shield_update
        ])
        .build(context)
        .expect("error while running CConnect")
        .run(|app, event| match event {
            #[cfg(desktop)]
            tauri::RunEvent::WindowEvent {
                label,
                event: tauri::WindowEvent::CloseRequested { .. },
                ..
            } if label == MAIN_WINDOW => {
                use tauri_plugin_window_state::AppHandleExt;
                let _ = app.save_window_state(state_flags());
            }
            #[cfg(windows)]
            tauri::RunEvent::WindowEvent {
                label,
                event: tauri::WindowEvent::Resized(size),
                ..
            } if label == MAIN_WINDOW => follow_window(app, size),
            #[cfg(desktop)]
            tauri::RunEvent::WindowEvent {
                label,
                event: tauri::WindowEvent::Destroyed,
                ..
            } if label == companion::COMPANION_WINDOW => companion::closed(app),
            #[cfg(any(windows, target_os = "macos"))]
            tauri::RunEvent::WindowEvent {
                label,
                event: tauri::WindowEvent::Destroyed,
                ..
            } if label == screen::CROP_WINDOW => screen::abandon(),
            tauri::RunEvent::WindowEvent {
                label,
                event: tauri::WindowEvent::Destroyed,
                ..
            } if label == MAIN_WINDOW => {
                #[cfg(target_os = "android")]
                if companion::keeps(app) {
                    return;
                }
                #[cfg(desktop)]
                {
                    let _ = app.remove_tray_by_id(TRAY_ID);
                    leave(app);
                }
                std::process::exit(0);
            }
            #[cfg(target_os = "android")]
            tauri::RunEvent::ActivityRequested {
                activity_id,
                activity_name,
            } if activity_name == companion::ACTIVITY => companion::attach(app, companion::COMPANION_WINDOW, activity_id),
            #[cfg(target_os = "android")]
            tauri::RunEvent::ActivityRequested {
                activity_id,
                activity_name,
            } if activity_name == companion::MAIN_ACTIVITY => companion::attach(app, MAIN_WINDOW, activity_id),
            #[cfg(target_os = "macos")]
            tauri::RunEvent::Reopen {
                has_visible_windows: false,
                ..
            } => reveal(app),
            #[cfg(target_os = "macos")]
            tauri::RunEvent::Opened { urls } => {
                opened::hold(app, urls.iter().filter_map(|url| url.to_file_path().ok()));
                opened::hold_links(app, urls.iter().map(|url| url.to_string()));
            }
            #[cfg(desktop)]
            tauri::RunEvent::Exit => leave(app),
            _ => {}
        });
}
