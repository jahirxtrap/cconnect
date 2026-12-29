use std::future::ready;

use hyper::body::Incoming;
use hyper::{Method, Request, Response, StatusCode};
use tauri::AppHandle;

use crate::loopback::{Body, LOOPBACK, bind, listen, preflight, refused, whole};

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

fn serve(request: &Request<Incoming>, asset: impl Fn(&str) -> Option<Vec<u8>>) -> Response<Body> {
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

async fn open(asset: impl Fn(&str) -> Option<Vec<u8>> + Clone + Send + Sync + 'static) -> std::io::Result<String> {
    let (listener, port) = bind().await?;
    tauri::async_runtime::spawn(listen(listener, move |request| ready(serve(&request, &asset))));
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
    use crate::network;

    async fn get(url: String) -> reqwest::Response {
        network::direct().get(url).send().await.unwrap()
    }

    #[tokio::test]
    async fn only_the_carried_libraries_are_served() {
        let root = open(|path| (path != "engines/missing.wasm").then(|| path.as_bytes().to_vec())).await.unwrap();
        let script = get(format!("{root}/@scope/library/dist/entry.mjs")).await;
        assert_eq!(script.headers().get("content-type").unwrap(), "text/javascript");
        assert_eq!(script.bytes().await.unwrap(), &b"engines/@scope/library/dist/entry.mjs"[..]);
        assert_eq!(get(format!("{root}/missing.wasm")).await.status(), StatusCode::NOT_FOUND);
        assert_eq!(get(root.replace("/engines", "/index.html")).await.status(), StatusCode::NOT_FOUND);
    }
}
