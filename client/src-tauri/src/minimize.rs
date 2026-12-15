use std::cell::RefCell;

use objc2::rc::Retained;
use objc2::runtime::{AnyObject, NSObject};
use objc2::{define_class, msg_send, sel, DefinedClass, MainThreadMarker, MainThreadOnly};
use objc2_app_kit::{NSWindow, NSWindowButton};
use tauri::{Runtime, WebviewWindow};

define_class!(
    #[unsafe(super(NSObject))]
    #[thread_kind = MainThreadOnly]
    #[name = "CConnectMinimize"]
    #[ivars = Box<dyn Fn()>]
    struct Minimize;

    impl Minimize {
        #[unsafe(method(minimize:))]
        fn minimize(&self, _sender: Option<&AnyObject>) {
            (self.ivars())();
        }
    }
);

impl Minimize {
    fn new(mtm: MainThreadMarker, run: Box<dyn Fn()>) -> Retained<Self> {
        let this = Self::alloc(mtm).set_ivars(run);
        unsafe { msg_send![super(this), init] }
    }
}

thread_local! {
    static TARGET: RefCell<Option<Retained<Minimize>>> = const { RefCell::new(None) };
}

/// Gives the yellow title bar button of `window` the action `run`; a new title bar needs it again.
pub(crate) fn replace<R: Runtime>(window: &WebviewWindow<R>, run: impl Fn() + 'static) {
    let (Some(mtm), Ok(handle)) = (MainThreadMarker::new(), window.ns_window()) else {
        return;
    };
    let native = unsafe { &*handle.cast::<NSWindow>() };
    let Some(button) = native.standardWindowButton(NSWindowButton::MiniaturizeButton) else {
        return;
    };
    let target = Minimize::new(mtm, Box::new(run));
    unsafe {
        button.setTarget(Some(&target));
        button.setAction(Some(sel!(minimize:)));
    }
    button.setEnabled(true);
    TARGET.set(Some(target));
}
