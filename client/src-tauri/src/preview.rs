use std::collections::HashMap;
use std::sync::{Arc, Mutex};

use percent_encoding::{AsciiSet, NON_ALPHANUMERIC, percent_decode_str, utf8_percent_encode};
use tauri::http::header::CONTENT_TYPE;
use tauri::http::{Request, Response, StatusCode};
use tauri::utils::mime_type::MimeType;
use tauri::{DynRuntime, Manager, State, UriSchemeContext, UriSchemeResponder, Url};

use crate::network;

pub const SCHEME: &str = "preview";

const FILE_PATH: &AsciiSet = &NON_ALPHANUMERIC.remove(b'/').remove(b'-').remove(b'.').remove(b'_').remove(b'~');

#[derive(Clone)]
struct Page {
    entry: String,
    html: Vec<u8>,
    assets: String,
    headers: HashMap<String, String>,
}

#[derive(Clone, Default)]
pub struct Previews {
    pages: Arc<Mutex<HashMap<String, Page>>>,
}

fn empty(status: StatusCode) -> Response<Vec<u8>> {
    let mut response = Response::new(Vec::new());
    *response.status_mut() = status;
    response
}

fn filled(status: u16, kind: String, body: Vec<u8>) -> Response<Vec<u8>> {
    Response::builder()
        .status(status)
        .header(CONTENT_TYPE, kind)
        .body(body)
        .unwrap_or_else(|_| empty(StatusCode::INTERNAL_SERVER_ERROR))
}

fn missing(reason: &str) -> Response<Vec<u8>> {
    let page = format!(
        "<!doctype html><meta charset=\"utf-8\"><script>parent.postMessage({{\"cconnect-frame\":{{\"missing\":\"{reason}\"}}}},\"*\")</script>"
    );
    filled(StatusCode::NOT_FOUND.as_u16(), MimeType::Html.to_string(), page.into_bytes())
}

fn is_page(path: &str) -> bool {
    let lower = path.to_ascii_lowercase();
    lower.ends_with(".html") || lower.ends_with(".htm")
}

impl Page {
    fn asset(&self, rest: &str) -> Option<Url> {
        let path = percent_decode_str(rest).decode_utf8().ok()?;
        if path.contains('\\') || path.split('/').any(|part| matches!(part, "" | "." | "..")) {
            return None;
        }
        Url::parse(&format!("{}{}", self.assets, utf8_percent_encode(&path, FILE_PATH))).ok()
    }
}

impl Previews {
    fn page(&self, id: &str) -> Option<Page> {
        self.pages.lock().unwrap().get(id).cloned()
    }

    async fn answer(&self, path: &str) -> Response<Vec<u8>> {
        let Some((id, rest)) = path.trim_start_matches('/').split_once('/') else {
            return empty(StatusCode::NOT_FOUND);
        };
        let Some(page) = self.page(id) else {
            return missing("page");
        };
        if rest == page.entry {
            return filled(200, MimeType::Html.to_string(), page.html);
        }
        let Some(asset) = page.asset(rest) else {
            return if is_page(rest) { missing("file") } else { empty(StatusCode::NOT_FOUND) };
        };
        let response = match network::fetch(asset, &page.headers).send().await {
            Ok(response) if response.status().is_success() || !is_page(rest) => response,
            _ if is_page(rest) => return missing("file"),
            _ => return empty(StatusCode::BAD_GATEWAY),
        };
        let status = response.status().as_u16();
        match response.bytes().await {
            Ok(body) => filled(status, MimeType::parse(&body, rest), body.to_vec()),
            Err(_) => empty(StatusCode::BAD_GATEWAY),
        }
    }
}

pub fn serve(context: UriSchemeContext<'_, DynRuntime>, request: Request<Vec<u8>>, responder: UriSchemeResponder) {
    let previews = context.app_handle().state::<Previews>().inner().clone();
    let path = request.uri().path().to_string();
    tauri::async_runtime::spawn(async move { responder.respond(previews.answer(&path).await) });
}

#[tauri::command]
pub fn preview_open(
    previews: State<'_, Previews>,
    id: String,
    entry: String,
    html: String,
    assets: String,
    headers: HashMap<String, String>,
) {
    let page = Page {
        entry,
        html: html.into_bytes(),
        assets,
        headers,
    };
    previews.pages.lock().unwrap().insert(id, page);
}

#[tauri::command]
pub fn preview_close(previews: State<'_, Previews>, id: String) {
    previews.pages.lock().unwrap().remove(&id);
}

#[cfg(test)]
mod tests {
    use std::future::ready;

    use tokio::sync::mpsc;

    use super::*;
    use crate::loopback::{LOOPBACK, bind, listen, whole};

    async fn stranger() -> (String, mpsc::UnboundedReceiver<(String, Option<String>)>) {
        let (listener, port) = bind().await.unwrap();
        let (seen, heard) = mpsc::unbounded_channel();
        tauri::async_runtime::spawn(listen(listener, move |request| {
            let given = request.headers().get("authorization").map(|value| value.to_str().unwrap().to_string());
            let _ = seen.send((request.uri().to_string(), given));
            ready(whole("text/plain", "asset"))
        }));
        (format!("http://{LOOPBACK}:{port}"), heard)
    }

    fn previews(assets: String) -> Previews {
        let previews = Previews::default();
        let headers = HashMap::from([("authorization".to_string(), "Bearer secret".to_string())]);
        let page = Page { entry: "page.html".into(), html: b"hello".to_vec(), assets, headers };
        previews.pages.lock().unwrap().insert("id".into(), page);
        previews
    }

    #[tokio::test]
    async fn a_page_of_no_folder_reaches_nothing() {
        let (address, mut heard) = stranger().await;
        let previews = previews(String::new());
        assert_eq!(previews.answer("/id/page.html").await.body(), b"hello");
        assert_eq!(previews.answer(&format!("/id/{address}/steal")).await.status(), StatusCode::NOT_FOUND);
        assert!(heard.try_recv().is_err());
    }

    #[tokio::test]
    async fn a_page_reaches_its_folder_and_nothing_above_it() {
        let (address, mut heard) = stranger().await;
        for folder in ["/api/shared/folder/", "/api/projects/key/file?path=folder%2F"] {
            let previews = previews(format!("{address}{folder}"));
            for (asked, file) in [
                ("images/one.png", "images/one.png"),
                ("a%20b.png", "a%20b.png"),
                ("one&path=two+three.png", "one%26path%3Dtwo%2Bthree.png"),
                ("100%25.png", "100%25.png"),
                ("%252e%252e/one.png", "%252e%252e/one.png"),
            ] {
                assert_eq!(previews.answer(&format!("/id/{asked}")).await.body(), b"asset", "{asked}");
                let (address, given) = heard.try_recv().unwrap();
                assert_eq!(address, format!("{folder}{file}"));
                assert_eq!(given.as_deref(), Some("Bearer secret"));
            }
            for outside in [
                "../../settings",
                "%2e%2e/%2e%2e/settings",
                "..%2F..%2Fsettings",
                "%2e%2e%2fsettings",
                "..%5C..%5Csettings",
                "..\\settings",
                "images/..%2F..%2Fsettings",
                "/settings",
                "%2Fsettings",
            ] {
                assert_eq!(previews.answer(&format!("/id/{outside}")).await.status(), StatusCode::NOT_FOUND, "{outside}");
            }
            assert!(heard.try_recv().is_err());
        }
    }
}
