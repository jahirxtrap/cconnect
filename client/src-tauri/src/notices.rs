use std::sync::PoisonError;

use tauri::{AppHandle, Emitter, Manager, Runtime};

const ACTED_EVENT: &str = "notice-acted";

#[derive(serde::Deserialize)]
pub(crate) struct Notice {
    key: String,
    title: String,
    body: String,
    actions: Vec<NoticeAction>,
}

#[derive(serde::Deserialize)]
struct NoticeAction {
    id: String,
    label: String,
}

#[derive(Clone, serde::Serialize)]
struct Acted {
    key: String,
    action: Option<String>,
}

fn acted<R: Runtime>(app: &AppHandle<R>, key: String, action: Option<String>) {
    let _ = app.emit_to(crate::MAIN_WINDOW, ACTED_EVENT, Acted { key, action });
}

#[tauri::command(async)]
pub(crate) fn notice_show<R: Runtime>(app: AppHandle<R>, notice: Notice) -> Result<(), String> {
    system::show(&app, notice).map_err(|error| error.to_string())
}

#[tauri::command(async)]
pub(crate) fn notice_close<R: Runtime>(app: AppHandle<R>, key: String) -> Result<(), String> {
    system::close(&app, &key).map_err(|error| error.to_string())
}

pub(crate) use system::{listen, Notices};

#[cfg(windows)]
mod system {
    use std::collections::HashMap;
    use std::sync::Mutex;

    use windows::Data::Xml::Dom::XmlDocument;
    use windows::Foundation::TypedEventHandler;
    use windows::UI::Notifications::{ToastActivatedEventArgs, ToastNotification, ToastNotificationManager};
    use windows_core::{h, IInspectable, Interface, Ref, Result, HSTRING};

    use super::*;

    const LAYOUT: &str = r#"<toast><visual><binding template="ToastGeneric"><text/><text/></binding></visual><audio silent="true"/><actions/></toast>"#;
    const DEVELOPMENT_ID: &str = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe";
    const GROUP: &str = "chats";

    #[derive(Default)]
    pub(crate) struct Notices(Mutex<HashMap<String, ToastNotification>>);

    fn sender<R: Runtime>(app: &AppHandle<R>) -> HSTRING {
        HSTRING::from(if tauri::is_dev() { DEVELOPMENT_ID } else { &app.config().identifier })
    }

    fn drawn(notice: &Notice) -> Result<XmlDocument> {
        let document = XmlDocument::new()?;
        document.LoadXml(&HSTRING::from(LAYOUT))?;
        let texts = document.GetElementsByTagName(h!("text"))?;
        for (index, text) in [&notice.title, &notice.body].into_iter().enumerate() {
            texts.Item(index as u32)?.SetInnerText(&HSTRING::from(text))?;
        }
        let buttons = document.GetElementsByTagName(h!("actions"))?.Item(0)?;
        for action in &notice.actions {
            let button = document.CreateElement(h!("action"))?;
            button.SetAttribute(h!("content"), &HSTRING::from(&action.label))?;
            button.SetAttribute(h!("arguments"), &HSTRING::from(&action.id))?;
            buttons.AppendChild(&button)?;
        }
        Ok(document)
    }

    pub(super) fn show<R: Runtime>(app: &AppHandle<R>, notice: Notice) -> Result<()> {
        let toast = ToastNotification::CreateToastNotification(&drawn(&notice)?)?;
        toast.SetTag(&HSTRING::from(&notice.key))?;
        toast.SetGroup(&HSTRING::from(GROUP))?;
        let (handle, key) = (app.clone(), notice.key.clone());
        toast.Activated(&TypedEventHandler::new(move |_, given: Ref<IInspectable>| {
            let chosen = given.ok()?.cast::<ToastActivatedEventArgs>()?.Arguments()?.to_string();
            acted(&handle, key.clone(), (!chosen.is_empty()).then_some(chosen));
            Ok(())
        }))?;
        ToastNotificationManager::CreateToastNotifierWithId(&sender(app))?.Show(&toast)?;
        let notices = app.state::<Notices>();
        notices.0.lock().unwrap_or_else(PoisonError::into_inner).insert(notice.key, toast);
        Ok(())
    }

    pub(super) fn close<R: Runtime>(app: &AppHandle<R>, key: &str) -> Result<()> {
        let notices = app.state::<Notices>();
        if notices.0.lock().unwrap_or_else(PoisonError::into_inner).remove(key).is_none() {
            return Ok(());
        }
        ToastNotificationManager::History()?.RemoveGroupedTagWithId(&HSTRING::from(key), &HSTRING::from(GROUP), &sender(app))
    }

    pub(crate) fn listen<R: Runtime>(app: &AppHandle<R>) {
        let _ = ToastNotificationManager::History().and_then(|history| history.RemoveGroupWithId(&HSTRING::from(GROUP), &sender(app)));
    }
}

#[cfg(not(windows))]
mod system {
    use std::sync::Mutex;

    use tauri_plugin_notification::{Action, ActionType, NotificationExt, Result};

    use super::*;

    const TAPPED: &str = "tap";

    struct Shown {
        id: i32,
        key: String,
        #[cfg(target_os = "macos")]
        texts: [String; 2],
    }

    #[derive(Default)]
    pub(crate) struct Notices(Mutex<(i32, Vec<Shown>)>);

    pub(super) fn show<R: Runtime>(app: &AppHandle<R>, notice: Notice) -> Result<()> {
        close(app, &notice.key)?;
        let actions = notice.actions.iter().map(|action| Action::builder(&action.id, &action.label).build()).collect();
        app.notification().register_action_types(vec![ActionType::builder(&notice.key).actions(actions).build()])?;
        let id = {
            let notices = app.state::<Notices>();
            let mut held = notices.0.lock().unwrap_or_else(PoisonError::into_inner);
            held.0 += 1;
            let id = held.0;
            held.1.push(Shown {
                id,
                key: notice.key.clone(),
                #[cfg(target_os = "macos")]
                texts: [notice.title.clone(), notice.body.clone()],
            });
            id
        };
        app.notification().builder().id(id).action_type_id(notice.key).title(notice.title).body(notice.body).show()
    }

    pub(super) fn close<R: Runtime>(app: &AppHandle<R>, key: &str) -> Result<()> {
        let shown = {
            let notices = app.state::<Notices>();
            let mut held = notices.0.lock().unwrap_or_else(PoisonError::into_inner);
            let Some(at) = held.1.iter().position(|shown| shown.key == key) else {
                return Ok(());
            };
            held.1.swap_remove(at)
        };
        #[cfg(target_os = "macos")]
        let _ = app.run_on_main_thread(move || remove_delivered(&shown.texts));
        #[cfg(not(target_os = "macos"))]
        app.notification().remove_active(vec![shown.id])?;
        Ok(())
    }

    #[cfg(target_os = "macos")]
    #[allow(deprecated)]
    fn remove_delivered([title, body]: &[String; 2]) {
        use objc2_foundation::{NSString, NSUserNotificationCenter};

        let center = NSUserNotificationCenter::defaultUserNotificationCenter();
        let same = |text: Option<objc2::rc::Retained<NSString>>, wanted: &str| text.is_some_and(|text| text.to_string() == wanted);
        for notification in center.deliveredNotifications() {
            if same(notification.title(), title) && same(notification.informativeText(), body) {
                center.removeDeliveredNotification(&notification);
            }
        }
    }

    pub(crate) fn listen<R: Runtime>(app: &AppHandle<R>) {
        let handle = app.clone();
        let _ = app.notification().on_action(move |performed| {
            let id = performed.notification().map(|notification| notification.id());
            let notices = handle.state::<Notices>();
            let key = notices.0.lock().unwrap_or_else(PoisonError::into_inner).1.iter().find(|shown| Some(shown.id) == id).map(|shown| shown.key.clone());
            if let Some(key) = key {
                acted(&handle, key, (performed.action_id() != TAPPED).then(|| performed.action_id().to_owned()));
            }
        });
    }
}
