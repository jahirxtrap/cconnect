use std::sync::OnceLock;

use tauri::{AppHandle, Emitter, Manager, Window};
use windows_sys::Win32::Foundation::{HINSTANCE, HWND, LPARAM, LRESULT, POINT, RECT, WPARAM};
use windows_sys::Win32::Graphics::Gdi::{ClientToScreen, EqualRect};
use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
    TrackMouseEvent, TME_LEAVE, TME_NONCLIENT, TRACKMOUSEEVENT, VK_DOWN, VK_SPACE,
};
use windows_sys::Win32::UI::Shell::{DefSubclassProc, SetWindowSubclass};
use windows_sys::Win32::UI::WindowsAndMessaging::{
    CreateWindowExW, DefWindowProcW, EnableMenuItem, FindWindowExW, GetAncestor, GetCursorPos, GetSystemMenu,
    GetWindowLongPtrW, GetWindowRect, IsWindowVisible, IsZoomed, LoadCursorW, PostMessageW, RegisterClassExW,
    SetCursor, SetLayeredWindowAttributes, SetMenuDefaultItem, SetWindowLongPtrW, SetWindowPos, ShowWindow,
    TrackPopupMenu, GA_ROOT, GWLP_HINSTANCE, GWLP_USERDATA, GWL_STYLE, HCURSOR, HTMAXBUTTON, HWND_TOP, IDC_HAND,
    LWA_ALPHA, MF_BYCOMMAND, MF_ENABLED, MF_GRAYED, NCCALCSIZE_PARAMS, SC_CLOSE, SC_KEYMENU, SC_MAXIMIZE,
    SC_MINIMIZE, SC_MOVE, SC_RESTORE, SC_SIZE, SWP_NOACTIVATE, SWP_SHOWWINDOW, SW_HIDE, TPM_RETURNCMD,
    TPM_RIGHTBUTTON, WINDOW_STYLE, WM_KEYDOWN, WM_NCCALCSIZE, WM_NCDESTROY, WM_NCHITTEST, WM_NCLBUTTONDBLCLK,
    WM_NCLBUTTONDOWN, WM_NCLBUTTONUP, WM_NCMOUSELEAVE, WM_NCMOUSEMOVE, WM_SETCURSOR, WM_SYSCOMMAND, WNDCLASSEXW,
    WS_CHILD, WS_EX_LAYERED, WS_EX_NOREDIRECTIONBITMAP, WS_MAXIMIZEBOX, WS_MINIMIZEBOX, WS_THICKFRAME,
};

use crate::browser::Area;

const HOVER_EVENT: &str = "window-maximize-hover";
const SINK_CLASS: &str = "CConnectMaximize";
const FRAME_SUBCLASS: usize = 0xCC10;
const COMMAND_MASK: WPARAM = 0xFFF0;

struct Sink {
    hover: Box<dyn Fn(bool)>,
    tracking: bool,
    pressed: bool,
}

fn hwnd_of(window: &Window) -> Result<isize, String> {
    Ok(window.hwnd().map_err(|error| error.to_string())?.0 as isize)
}

#[tauri::command]
pub async fn window_maximize_area(app: AppHandle, window: Window, area: Option<Area>) -> Result<(), String> {
    let parent = hwnd_of(&window)?;
    let scale = window.scale_factor().map_err(|error| error.to_string())?;
    let notify = app.clone();
    app.run_on_main_thread(move || unsafe {
        place(parent as HWND, area, scale, move |hover| {
            let _ = notify.emit(HOVER_EVENT, hover);
        })
    })
    .map_err(|error| error.to_string())
}

#[tauri::command]
pub async fn window_menu(app: AppHandle, window: Window) -> Result<(), String> {
    let window = hwnd_of(&window)?;
    app.run_on_main_thread(move || unsafe {
        let mut cursor = POINT { x: 0, y: 0 };
        GetCursorPos(&mut cursor);
        system_menu(window as HWND, cursor, false);
    })
    .map_err(|error| error.to_string())
}

pub fn own_frame(window: &Window) {
    if let Ok(window) = hwnd_of(window) {
        unsafe { SetWindowSubclass(window as HWND, Some(frame_proc), FRAME_SUBCLASS, 0) };
    }
}

unsafe extern "system" fn frame_proc(
    window: HWND,
    message: u32,
    wparam: WPARAM,
    lparam: LPARAM,
    _subclass: usize,
    _data: usize,
) -> LRESULT {
    if message == WM_SYSCOMMAND && wparam & COMMAND_MASK == SC_KEYMENU as WPARAM && lparam == VK_SPACE as LPARAM {
        unsafe { system_menu(window, key_menu_point(window), true) };
        return 0;
    }
    if message == WM_NCCALCSIZE && wparam != 0 {
        let [frame, old_frame, old_page] = unsafe { &mut (*(lparam as *mut NCCALCSIZE_PARAMS)).rgrc };
        if unsafe { EqualRect(frame, old_frame) } != 0 {
            *frame = *old_page;
            return 0;
        }
    }
    unsafe { DefSubclassProc(window, message, wparam, lparam) }
}

unsafe fn key_menu_point(window: HWND) -> POINT {
    let mut point = POINT { x: 0, y: 0 };
    let mut bar = RECT { left: 0, top: 0, right: 0, bottom: 0 };
    unsafe {
        ClientToScreen(window, &mut point);
        let sink = sink_of(window);
        if !sink.is_null() && IsWindowVisible(sink) != 0 && GetWindowRect(sink, &mut bar) != 0 {
            point.y = bar.bottom - 1;
        }
    }
    point
}

unsafe fn sink_of(parent: HWND) -> HWND {
    let class = sink_class(unsafe { GetWindowLongPtrW(parent, GWLP_HINSTANCE) } as HINSTANCE);
    unsafe { FindWindowExW(parent, std::ptr::null_mut(), class, std::ptr::null()) }
}

fn sink_class(instance: HINSTANCE) -> *const u16 {
    static NAME: OnceLock<Vec<u16>> = OnceLock::new();
    NAME.get_or_init(|| {
        let name: Vec<u16> = SINK_CLASS.encode_utf16().chain(Some(0)).collect();
        let mut class: WNDCLASSEXW = unsafe { std::mem::zeroed() };
        class.cbSize = size_of::<WNDCLASSEXW>() as u32;
        class.lpfnWndProc = Some(sink_proc);
        class.hInstance = instance;
        class.hCursor = hand();
        class.lpszClassName = name.as_ptr();
        unsafe { RegisterClassExW(&class) };
        name
    })
    .as_ptr()
}

fn hand() -> HCURSOR {
    unsafe { LoadCursorW(std::ptr::null_mut(), IDC_HAND) }
}

unsafe fn place(parent: HWND, area: Option<Area>, scale: f64, hover: impl Fn(bool) + 'static) {
    let mut sink = unsafe { sink_of(parent) };
    let Some(area) = area else {
        if !sink.is_null() {
            unsafe { ShowWindow(sink, SW_HIDE) };
        }
        return;
    };
    if sink.is_null() {
        let instance = unsafe { GetWindowLongPtrW(parent, GWLP_HINSTANCE) } as HINSTANCE;
        sink = unsafe {
            CreateWindowExW(
                WS_EX_LAYERED | WS_EX_NOREDIRECTIONBITMAP,
                sink_class(instance),
                std::ptr::null(),
                WS_CHILD,
                0,
                0,
                0,
                0,
                parent,
                std::ptr::null_mut(),
                instance,
                std::ptr::null(),
            )
        };
        if sink.is_null() {
            return;
        }
        let state = Box::new(Sink {
            hover: Box::new(hover),
            tracking: false,
            pressed: false,
        });
        unsafe {
            SetLayeredWindowAttributes(sink, 0, 255, LWA_ALPHA);
            SetWindowLongPtrW(sink, GWLP_USERDATA, Box::into_raw(state) as isize);
        }
    }
    let edge = |value: f64| (value * scale).round() as i32;
    let (left, top) = (edge(area.x), edge(area.y));
    unsafe {
        SetWindowPos(
            sink,
            HWND_TOP,
            left,
            top,
            edge(area.x + area.width) - left,
            edge(area.y + area.height) - top,
            SWP_NOACTIVATE | SWP_SHOWWINDOW,
        )
    };
}

unsafe extern "system" fn sink_proc(hwnd: HWND, message: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    if message == WM_NCHITTEST {
        return HTMAXBUTTON as LRESULT;
    }
    if message == WM_SETCURSOR {
        unsafe { SetCursor(hand()) };
        return 1;
    }
    let state = unsafe { GetWindowLongPtrW(hwnd, GWLP_USERDATA) } as *mut Sink;
    if let Some(sink) = unsafe { state.as_mut() } {
        match message {
            WM_NCMOUSEMOVE => {
                if !sink.tracking {
                    let mut track = TRACKMOUSEEVENT {
                        cbSize: size_of::<TRACKMOUSEEVENT>() as u32,
                        dwFlags: TME_LEAVE | TME_NONCLIENT,
                        hwndTrack: hwnd,
                        dwHoverTime: 0,
                    };
                    unsafe { TrackMouseEvent(&mut track) };
                    sink.tracking = true;
                    (sink.hover)(true);
                }
                return 0;
            }
            WM_NCMOUSELEAVE => {
                sink.tracking = false;
                sink.pressed = false;
                (sink.hover)(false);
                return 0;
            }
            WM_NCLBUTTONDOWN | WM_NCLBUTTONDBLCLK => {
                sink.pressed = true;
                return 0;
            }
            WM_NCLBUTTONUP => {
                if std::mem::take(&mut sink.pressed) {
                    let window = unsafe { GetAncestor(hwnd, GA_ROOT) };
                    let command = if unsafe { IsZoomed(window) } != 0 { SC_RESTORE } else { SC_MAXIMIZE };
                    unsafe { PostMessageW(window, WM_SYSCOMMAND, command as WPARAM, 0) };
                }
                return 0;
            }
            WM_NCDESTROY => unsafe {
                SetWindowLongPtrW(hwnd, GWLP_USERDATA, 0);
                drop(Box::from_raw(state));
            },
            _ => {}
        }
    }
    unsafe { DefWindowProcW(hwnd, message, wparam, lparam) }
}

unsafe fn system_menu(window: HWND, at: POINT, keyboard: bool) {
    let menu = unsafe { GetSystemMenu(window, 0) };
    if menu.is_null() {
        return;
    }
    let zoomed = unsafe { IsZoomed(window) } != 0;
    let style = unsafe { GetWindowLongPtrW(window, GWL_STYLE) } as WINDOW_STYLE;
    let has = |flag: WINDOW_STYLE| style & flag != 0;
    let items = [
        (SC_RESTORE, zoomed),
        (SC_MOVE, !zoomed),
        (SC_SIZE, !zoomed && has(WS_THICKFRAME)),
        (SC_MINIMIZE, has(WS_MINIMIZEBOX)),
        (SC_MAXIMIZE, !zoomed && has(WS_MAXIMIZEBOX)),
        (SC_CLOSE, true),
    ];
    unsafe {
        for (command, enabled) in items {
            EnableMenuItem(menu, command, MF_BYCOMMAND | if enabled { MF_ENABLED } else { MF_GRAYED });
        }
        SetMenuDefaultItem(menu, SC_CLOSE, 0);
        if keyboard {
            PostMessageW(window, WM_KEYDOWN, VK_DOWN as WPARAM, 0);
        }
    }
    let command =
        unsafe { TrackPopupMenu(menu, TPM_RETURNCMD | TPM_RIGHTBUTTON, at.x, at.y, 0, window, std::ptr::null()) };
    if command != 0 {
        unsafe { PostMessageW(window, WM_SYSCOMMAND, command as WPARAM, 0) };
    }
}
