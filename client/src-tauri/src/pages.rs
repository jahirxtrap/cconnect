use std::collections::HashMap;
use std::sync::Mutex;

use tauri::plugin::{Builder, TauriPlugin};
use tauri::{AppHandle, DynRuntime, Emitter, Manager, State, Url, Webview};

pub(crate) const BROWSER_TABS: &str = "browser-";
const PLUGIN: &str = "pages";
const STRAY_EVENT: &str = "stray-link";
const APP_SCHEME: &str = "tauri";
const APP_HOST: &str = "tauri.localhost";
const PLACELESS: [&str; 3] = ["about", "blob", "data"];

#[derive(Default)]
pub struct Framed(Mutex<HashMap<String, Vec<String>>>);

fn address(url: &Url) -> String {
    let mut bare = url.clone();
    bare.set_query(None);
    bare.set_fragment(None);
    bare.into()
}

fn folder(source: &str) -> Option<String> {
    let mut address = address(&Url::parse(source).ok()?);
    address.truncate(address.rfind('/')? + 1);
    Some(address)
}

fn within(url: &Url, folders: &[String]) -> bool {
    let address = address(url);
    folders.iter().any(|folder| address.starts_with(folder.as_str()))
}

fn own(app: &AppHandle, url: &Url) -> bool {
    url.scheme() == APP_SCHEME
        || url.host_str() == Some(APP_HOST)
        || tauri::is_dev() && app.config().build.dev_url.as_ref().is_some_and(|dev| dev.origin() == url.origin())
}

fn belongs(webview: &Webview, url: &Url) -> bool {
    let app = webview.app_handle();
    PLACELESS.contains(&url.scheme())
        || own(app, url)
        || app.state::<Framed>().0.lock().unwrap().get(webview.label()).is_some_and(|folders| within(url, folders))
}

pub fn keep() -> TauriPlugin<DynRuntime> {
    Builder::new(PLUGIN)
        .on_navigation(|webview, url| {
            if webview.label().starts_with(BROWSER_TABS) || belongs(webview, url) {
                return true;
            }
            let _ = webview.emit_to(webview.label(), STRAY_EVENT, url.as_str());
            false
        })
        .build()
}

#[tauri::command]
pub fn pages_framed(webview: Webview, framed: State<'_, Framed>, sources: Vec<String>) {
    let folders = sources.iter().filter_map(|source| folder(source)).collect();
    framed.0.lock().unwrap().insert(webview.label().to_string(), folders);
}

#[cfg(test)]
mod tests {
    use super::*;

    fn reaches(url: &str, sources: &[&str]) -> bool {
        let folders: Vec<String> = sources.iter().filter_map(|source| folder(source)).collect();
        within(&Url::parse(url).unwrap(), &folders)
    }

    #[test]
    fn a_frame_stays_in_the_folder_it_was_given() {
        let page = ["https://server.test/api/pages/4f1c/report.html"];
        assert!(reaches("https://server.test/api/pages/4f1c/report.html?tab=2#end", &page));
        assert!(reaches("https://server.test/api/pages/4f1c/charts/one.html", &page));
        assert!(!reaches("https://server.test/api/pages/other/report.html", &page));
        assert!(!reaches("https://server.test/", &page));
        assert!(!reaches("https://elsewhere.test/api/pages/4f1c/report.html", &page));
    }

    #[test]
    fn a_served_file_opens_no_other_local_address() {
        let file = ["http://127.0.0.1:5123/3e0a"];
        assert!(reaches("http://127.0.0.1:5123/3e0a", &file));
        assert!(!reaches("http://127.0.0.1:3000/", &file));
        assert!(!reaches("http://127.0.0.1:51234/3e0a", &file));
    }

    #[test]
    fn nothing_is_reached_before_a_frame_shows() {
        assert!(!reaches("https://elsewhere.test/", &[]));
        assert!(!reaches("https://elsewhere.test/", &["not an address", "mailto:someone@server.test"]));
    }
}
