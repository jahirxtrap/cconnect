use std::path::PathBuf;

use drag::{DragItem, Image, Options};
use tauri::{AppHandle, Manager, Window};

const ICON: &[u8] = include_bytes!("../icons/64x64.png");

#[cfg(windows)]
mod platform {
    use std::cell::RefCell;
    use std::ptr::null_mut;

    use windows_sys::Win32::Foundation::HWND;
    use windows_sys::Win32::UI::WindowsAndMessaging::{KillTimer, SetTimer};

    type Job = Box<dyn FnOnce()>;

    thread_local! {
        static WAITING: RefCell<Option<Job>> = const { RefCell::new(None) };
    }

    unsafe extern "system" fn fire(_window: HWND, _message: u32, timer: usize, _time: u32) {
        unsafe { KillTimer(null_mut(), timer) };
        if let Some(job) = WAITING.take() {
            job();
        }
    }

    /// Runs a blocking job beside the event loop's handler, inside which every event would wait for it.
    pub fn beside_the_loop(job: impl FnOnce() + 'static) {
        WAITING.set(Some(Box::new(job)));
        unsafe { SetTimer(null_mut(), 0, 0, Some(fire)) };
    }
}

#[cfg(not(windows))]
mod platform {
    pub fn beside_the_loop(job: impl FnOnce() + 'static) {
        job();
    }
}

#[tauri::command]
pub fn drag_file(app: AppHandle, window: Window, path: PathBuf) -> Result<(), String> {
    app.run_on_main_thread(move || {
        platform::beside_the_loop(move || {
            #[cfg(target_os = "linux")]
            let source = window.gtk_window();
            #[cfg(not(target_os = "linux"))]
            let source = tauri::Result::Ok(window);
            if let Ok(source) = source {
                let _ = drag::start_drag(&source, DragItem::Files(vec![path]), Image::Raw(ICON.to_vec()), |_, _| (), Options::default());
            }
        });
    })
    .map_err(|error| error.to_string())
}
