use std::sync::Mutex;

use tauri::{AppHandle, Emitter, Manager, State};

const ACTED_EVENT: &str = "notices-acted";

#[derive(Default)]
pub(crate) struct Acts(Mutex<Vec<Acted>>);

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

#[derive(serde::Deserialize, serde::Serialize)]
pub(crate) struct Acted {
    key: String,
    action: Option<String>,
}

fn tell(app: &AppHandle, acted: Acted) {
    app.state::<Acts>().0.lock().unwrap().push(acted);
    let _ = app.emit_to(crate::MAIN_WINDOW, ACTED_EVENT, ());
}

#[tauri::command]
pub(crate) fn notices_acted(acts: State<'_, Acts>) -> Vec<Acted> {
    std::mem::take(&mut acts.0.lock().unwrap())
}

#[tauri::command]
pub(crate) async fn notice_show(app: AppHandle, notice: Notice) -> Result<(), String> {
    system::show(&app, notice).await.map_err(|error| error.to_string())
}

#[tauri::command]
pub(crate) async fn notice_close(app: AppHandle, key: String) -> Result<(), String> {
    system::close(&app, &key).await.map_err(|error| error.to_string())
}

pub(crate) use system::{listen, Notices};

#[cfg(windows)]
mod system {
    use std::collections::HashSet;
    use std::error::Error;
    use std::ffi::c_void;

    use uuid::Uuid;
    use windows::Data::Xml::Dom::XmlDocument;
    use windows::Win32::Foundation::CLASS_E_NOAGGREGATION;
    use windows::Win32::System::Com::{CoRegisterClassObject, IClassFactory, IClassFactory_Impl, CLSCTX_LOCAL_SERVER, REGCLS_MULTIPLEUSE};
    use windows::Win32::UI::Notifications::{
        INotificationActivationCallback, INotificationActivationCallback_Impl, NOTIFICATION_USER_INPUT_DATA,
    };
    use windows::UI::Notifications::{ToastNotification, ToastNotificationManager};
    use windows_core::{h, implement, IUnknown, Interface, Ref, Result, BOOL, GUID, HSTRING, PCWSTR};
    use windows_registry::CURRENT_USER;

    use super::*;

    const LAYOUT: &str = r#"<toast><visual><binding template="ToastGeneric"><text/><text/></binding></visual><audio silent="true"/><actions/></toast>"#;
    const CLASSES: &str = r"Software\Classes";
    const GROUP: &str = "chats";
    const ICON: &[u8] = include_bytes!("../icons/128x128.png");
    const ICON_FILE: &str = "notices.png";

    #[derive(Default)]
    pub(crate) struct Notices(Mutex<HashSet<String>>);

    #[implement(IClassFactory, INotificationActivationCallback)]
    struct Activator(AppHandle);

    impl IClassFactory_Impl for Activator_Impl {
        fn CreateInstance(&self, outer: Ref<IUnknown>,iid: *const GUID, object: *mut *mut c_void) -> Result<()> {
            if !outer.is_null() {
                return Err(CLASS_E_NOAGGREGATION.into());
            }
            let activator: INotificationActivationCallback = Activator(self.0.clone()).into();
            unsafe { activator.query(iid, object) }.ok()
        }

        fn LockServer(&self, _: BOOL) -> Result<()> {
            Ok(())
        }
    }

    impl INotificationActivationCallback_Impl for Activator_Impl {
        fn Activate(&self, _: &PCWSTR, told: &PCWSTR, _: *const NOTIFICATION_USER_INPUT_DATA, _: u32) -> Result<()> {
            if let Ok(acted) = serde_json::from_str(&unsafe { told.to_string() }?) {
                tell(&self.0, acted);
            }
            Ok(())
        }
    }

    fn sender(app: &AppHandle) -> String {
        format!("{}.notices", app.config().identifier)
    }

    fn register(app: &AppHandle) -> std::result::Result<(), Box<dyn Error>> {
        let sender = sender(app);
        let class = Uuid::new_v5(&Uuid::NAMESPACE_DNS, sender.as_bytes());
        let folder = app.path().app_local_data_dir()?;
        let icon = folder.join(ICON_FILE);
        std::fs::create_dir_all(&folder)?;
        std::fs::write(&icon, ICON)?;
        let program = std::env::current_exe()?;
        CURRENT_USER
            .create(format!(r"{CLASSES}\CLSID\{}\LocalServer32", class.braced()))?
            .set_string("", format!("\"{}\"", program.display()))?;
        let listed = CURRENT_USER.create(format!(r"{CLASSES}\AppUserModelId\{sender}"))?;
        listed.set_string("DisplayName", &app.package_info().name)?;
        listed.set_string("IconUri", icon.to_string_lossy())?;
        listed.set_string("CustomActivator", class.braced().to_string())?;
        let activator: IClassFactory = Activator(app.clone()).into();
        unsafe { CoRegisterClassObject(&GUID::from_u128(class.as_u128()), &activator, CLSCTX_LOCAL_SERVER, REGCLS_MULTIPLEUSE) }?;
        Ok(())
    }

    fn activation(key: &str, action: Option<&str>) -> HSTRING {
        HSTRING::from(serde_json::json!({ "key": key, "action": action }).to_string())
    }

    fn drawn(notice: &Notice) -> Result<XmlDocument> {
        let document = XmlDocument::new()?;
        document.LoadXml(&HSTRING::from(LAYOUT))?;
        document.DocumentElement()?.SetAttribute(h!("launch"), &activation(&notice.key, None))?;
        let texts = document.GetElementsByTagName(h!("text"))?;
        for (index, text) in [&notice.title, &notice.body].into_iter().enumerate() {
            texts.Item(index as u32)?.SetInnerText(&HSTRING::from(text))?;
        }
        let buttons = document.GetElementsByTagName(h!("actions"))?.Item(0)?;
        for action in &notice.actions {
            let button = document.CreateElement(h!("action"))?;
            button.SetAttribute(h!("content"), &HSTRING::from(&action.label))?;
            button.SetAttribute(h!("arguments"), &activation(&notice.key, Some(&action.id)))?;
            buttons.AppendChild(&button)?;
        }
        Ok(document)
    }

    pub(super) async fn show(app: &AppHandle, notice: Notice) -> Result<()> {
        let toast = ToastNotification::CreateToastNotification(&drawn(&notice)?)?;
        toast.SetTag(&HSTRING::from(&notice.key))?;
        toast.SetGroup(&HSTRING::from(GROUP))?;
        ToastNotificationManager::CreateToastNotifierWithId(&HSTRING::from(sender(app)))?.Show(&toast)?;
        app.state::<Notices>().0.lock().unwrap().insert(notice.key);
        Ok(())
    }

    pub(super) async fn close(app: &AppHandle, key: &str) -> Result<()> {
        if !app.state::<Notices>().0.lock().unwrap().remove(key) {
            return Ok(());
        }
        let history = ToastNotificationManager::History()?;
        history.RemoveGroupedTagWithId(&HSTRING::from(key), &HSTRING::from(GROUP), &HSTRING::from(sender(app)))
    }

    pub(crate) fn listen(app: &AppHandle) {
        let _ = register(app);
        let _ = ToastNotificationManager::History()
            .and_then(|history| history.RemoveGroupWithId(&HSTRING::from(GROUP), &HSTRING::from(sender(app))));
    }
}

#[cfg(target_os = "linux")]
mod system {
    use std::collections::HashMap;

    use futures_util::StreamExt;
    use tauri::async_runtime::{spawn, Mutex};
    use zbus::{Connection, Result, Variant};

    use super::*;

    const OPENED: &str = "default";
    const EXPIRED: u32 = 1;
    const MARKUP: &str = "body-markup";
    const SERVER_TIMEOUT: i32 = -1;

    #[zbus::proxy(
        interface = "org.freedesktop.Notifications",
        default_service = "org.freedesktop.Notifications",
        default_path = "/org/freedesktop/Notifications"
    )]
    trait Server {
        #[allow(clippy::too_many_arguments)]
        fn notify(
            &self,
            app: &str,
            replaced: u32,
            icon: &str,
            title: &str,
            body: &str,
            actions: &[&str],
            hints: HashMap<&str, Variant<'_>>,
            timeout: i32,
        ) -> Result<u32>;

        fn close_notification(&self, id: u32) -> Result<()>;

        fn get_capabilities(&self) -> Result<Vec<String>>;

        #[zbus(signal)]
        fn action_invoked(&self, id: u32, action: String) -> Result<()>;

        #[zbus(signal)]
        fn notification_closed(&self, id: u32, reason: u32) -> Result<()>;
    }

    #[derive(Default)]
    pub(crate) struct Notices(Mutex<Shown>);

    #[derive(Default)]
    struct Shown {
        server: Option<ServerProxy<'static>>,
        ids: HashMap<String, u32>,
    }

    impl Shown {
        async fn server(&mut self, app: &AppHandle) -> Result<ServerProxy<'static>> {
            if self.server.is_none() {
                self.server = Some(connect(app).await?);
            }
            Ok(self.server.clone().expect("connected above"))
        }
    }

    async fn connect(app: &AppHandle) -> Result<ServerProxy<'static>> {
        let server = ServerProxy::new(&Connection::session().await?).await?;
        let mut invoked = server.receive_action_invoked().await?;
        let mut closed = server.receive_notification_closed().await?;
        let handle = app.clone();
        spawn(async move {
            while let Some(signal) = invoked.next().await {
                let Ok(told) = signal.args() else { continue };
                let notices = handle.state::<Notices>();
                let key = notices.0.lock().await.ids.iter().find(|(_, id)| **id == told.id).map(|(key, _)| key.clone());
                if let Some(key) = key {
                    tell(&handle, Acted { key, action: (told.action != OPENED).then(|| told.action.clone()) });
                }
            }
        });
        let handle = app.clone();
        spawn(async move {
            while let Some(signal) = closed.next().await {
                let Ok(told) = signal.args() else { continue };
                if told.reason != EXPIRED {
                    handle.state::<Notices>().0.lock().await.ids.retain(|_, id| *id != told.id);
                }
            }
        });
        Ok(server)
    }

    fn escaped(text: &str) -> String {
        text.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
    }

    pub(super) async fn show(app: &AppHandle, notice: Notice) -> Result<()> {
        let name = &app.package_info().name;
        let icon = tauri::utils::platform::current_exe().ok().and_then(|path| Some(path.file_stem()?.to_string_lossy().into_owned()));
        let labels = notice.actions.iter().flat_map(|action| [action.id.as_str(), action.label.as_str()]);
        let actions: Vec<&str> = [OPENED, ""].into_iter().chain(labels).collect();
        let hints = HashMap::from([("resident", Variant::from(true))]);
        let notices = app.state::<Notices>();
        let mut shown = notices.0.lock().await;
        let server = shown.server(app).await?;
        let replaced = shown.ids.get(&notice.key).copied().unwrap_or_default();
        let marked = server.get_capabilities().await?.iter().any(|able| able == MARKUP);
        let body = if marked { escaped(&notice.body) } else { notice.body };
        let id = server
            .notify(name, replaced, icon.as_deref().unwrap_or_default(), &notice.title, &body, &actions, hints, SERVER_TIMEOUT)
            .await?;
        shown.ids.insert(notice.key, id);
        Ok(())
    }

    pub(super) async fn close(app: &AppHandle, key: &str) -> Result<()> {
        let notices = app.state::<Notices>();
        let mut shown = notices.0.lock().await;
        let Some(id) = shown.ids.remove(key) else {
            return Ok(());
        };
        shown.server(app).await?.close_notification(id).await
    }

    pub(crate) fn listen(_: &AppHandle) {}
}

#[cfg(target_os = "macos")]
mod system {
    use tauri_plugin_notification::{Action, ActionType, NotificationExt, Result};

    use super::*;

    const TAPPED: &str = "tap";

    struct Shown {
        id: i32,
        key: String,
        texts: [String; 2],
    }

    #[derive(Default)]
    pub(crate) struct Notices(Mutex<(i32, Vec<Shown>)>);

    pub(super) async fn show(app: &AppHandle, notice: Notice) -> Result<()> {
        close(app, &notice.key).await?;
        let actions = notice.actions.iter().map(|action| Action::builder(&action.id, &action.label).build()).collect();
        app.notification().register_action_types(vec![ActionType::builder(&notice.key).actions(actions).build()])?;
        let id = {
            let notices = app.state::<Notices>();
            let mut held = notices.0.lock().unwrap();
            held.0 += 1;
            let id = held.0;
            held.1.push(Shown { id, key: notice.key.clone(), texts: [notice.title.clone(), notice.body.clone()] });
            id
        };
        app.notification().builder().id(id).action_type_id(notice.key).title(notice.title).body(notice.body).show()
    }

    pub(super) async fn close(app: &AppHandle, key: &str) -> Result<()> {
        let shown = {
            let notices = app.state::<Notices>();
            let mut held = notices.0.lock().unwrap();
            let Some(at) = held.1.iter().position(|shown| shown.key == key) else {
                return Ok(());
            };
            held.1.swap_remove(at)
        };
        let _ = app.run_on_main_thread(move || remove_delivered(&shown.texts));
        Ok(())
    }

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

    pub(crate) fn listen(app: &AppHandle) {
        let handle = app.clone();
        let _ = app.notification().on_action(move |performed| {
            let id = performed.notification().map(|notification| notification.id());
            let notices = handle.state::<Notices>();
            let key = notices.0.lock().unwrap().1.iter().find(|shown| Some(shown.id) == id).map(|shown| shown.key.clone());
            if let Some(key) = key {
                tell(&handle, Acted { key, action: (performed.action_id() != TAPPED).then(|| performed.action_id().to_owned()) });
            }
        });
    }
}
