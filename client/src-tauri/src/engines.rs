use hyper::body::Incoming;
use hyper::{Method, Request, Response, StatusCode};
use tauri::AppHandle;
use tokio::net::TcpListener;

use crate::media::{listen, preflight, refused, whole, Body, LOOPBACK};

const FOLDER: &str = "engines";
const OTHER_TYPE: &str = "application/octet-stream";
const SCRIPT_TYPE: &str = "text/javascript";
const TYPES: [(&str, &str); 4] = [
    ("js", SCRIPT_TYPE),
    ("mjs", SCRIPT_TYPE),
    ("wasm", "application/wasm"),
    ("woff2", "font/woff2"),
];

fn type_of(path: &str) -> &'static str {
    let extension = path.rsplit('.').next().unwrap_or_default();
    TYPES.iter().find(|(known, _)| *known == extension).map_or(OTHER_TYPE, |(_, kind)| kind)
}

fn serve<A>(request: &Request<Incoming>, asset: A) -> Response<Body>
where
    A: Fn(&str) -> Option<Vec<u8>>,
{
    if request.method() == Method::OPTIONS {
        return preflight();
    }
    let path = request.uri().path().trim_start_matches('/');
    let carried = path.strip_prefix(FOLDER).is_some_and(|rest| rest.starts_with('/'));
    match carried.then(|| asset(path)).flatten() {
        Some(bytes) => whole(type_of(path), bytes),
        None => refused(StatusCode::NOT_FOUND),
    }
}

async fn open<A>(asset: A) -> std::io::Result<String>
where
    A: Fn(&str) -> Option<Vec<u8>> + Clone + Send + Sync + 'static,
{
    let listener = TcpListener::bind((LOOPBACK, 0)).await?;
    let port = listener.local_addr()?.port();
    tauri::async_runtime::spawn(listen(listener, move |request| {
        let asset = asset.clone();
        async move { serve(&request, asset) }
    }));
    Ok(format!("http://{LOOPBACK}:{port}/{FOLDER}"))
}

/// Serves the heavy libraries the app carries at a local address, the one their workers run from.
#[tauri::command]
pub async fn engines_open(app: AppHandle) -> Result<String, String> {
    open(move |path| app.asset_resolver().get(path.to_string()).map(|asset| asset.bytes)).await.map_err(|error| error.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    use tauri_plugin_http::reqwest;

    #[tokio::test]
    async fn only_the_carried_libraries_are_served() {
        let root = open(|path| (path != "engines/missing.wasm").then(|| path.as_bytes().to_vec())).await.unwrap();
        let script = reqwest::get(format!("{root}/@scope/library/dist/entry.mjs")).await.unwrap();
        assert_eq!(script.headers().get("content-type").unwrap(), "text/javascript");
        assert_eq!(script.bytes().await.unwrap(), &b"engines/@scope/library/dist/entry.mjs"[..]);
        assert_eq!(reqwest::get(format!("{root}/missing.wasm")).await.unwrap().status(), StatusCode::NOT_FOUND);
        let outside = root.replace("/engines", "/index.html");
        assert_eq!(reqwest::get(outside).await.unwrap().status(), StatusCode::NOT_FOUND);
    }
}
