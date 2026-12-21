use std::convert::Infallible;
use std::sync::Mutex;
use std::time::Duration;

use bytes::Bytes;
use http_body_util::Full;
use hyper::body::Incoming;
use hyper::header::{HeaderValue, CONTENT_TYPE};
use hyper::server::conn::http1;
use hyper::service::service_fn;
use hyper::{Request, Response, StatusCode};
use hyper_util::rt::{TokioIo, TokioTimer};
use tokio::net::TcpListener;
use tokio::sync::{mpsc, oneshot};

const LOGO: &str = "<svg width=\"72\" height=\"72\" viewBox=\"0 0 108 108\" aria-hidden=\"true\">\
<path d=\"M24,0 L84,0 A24,24 0 0 1 108,24 L108,84 A24,24 0 0 1 84,108 L24,108 A24,24 0 0 1 0,84 L0,24 A24,24 0 0 1 24,0 Z\" fill=\"#171717\"/>\
<g transform=\"translate(54,54) scale(1.6) translate(-54,-54)\"><g transform=\"translate(19.93,18.8) scale(0.55)\">\
<path d=\"M21.94,64 a40,40 0 1,0 80,0 a40,40 0 1,0 -80,0\" fill=\"none\" stroke=\"#4D4D4D\" stroke-width=\"12\"/>\
<path d=\"M87.7,33.4 A40,40 0 1 0 87.7,94.6\" fill=\"none\" stroke=\"#FFFFFF\" stroke-width=\"12\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/>\
<path d=\"M46,52 L58,64 L46,76\" fill=\"none\" stroke=\"#FFFFFF\" stroke-width=\"10\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/>\
<path d=\"M64,76 L80,76\" fill=\"none\" stroke=\"#FFFFFF\" stroke-width=\"10\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/>\
</g></g></svg>";

const WAIT_LIMIT: Duration = Duration::from_secs(300);
const READ_LIMIT: Duration = Duration::from_secs(5);
const LOOPBACK: &str = "http://127.0.0.1";
const HTML: &str = "text/html; charset=utf-8";

#[derive(Default)]
pub struct OauthState {
    listener: Mutex<Option<std::net::TcpListener>>,
    cancel: Mutex<Option<oneshot::Sender<()>>>,
}

#[derive(Default, serde::Serialize)]
pub struct Redirect {
    code: String,
    state: String,
    error: String,
}

#[tauri::command]
pub fn oauth_start(state: tauri::State<'_, OauthState>) -> Result<u16, String> {
    let listener = std::net::TcpListener::bind(("127.0.0.1", 0)).map_err(|error| error.to_string())?;
    listener.set_nonblocking(true).map_err(|error| error.to_string())?;
    let port = listener.local_addr().map_err(|error| error.to_string())?.port();
    *state.listener.lock().unwrap() = Some(listener);
    Ok(port)
}

#[tauri::command]
pub async fn oauth_wait(state: tauri::State<'_, OauthState>, message: String) -> Result<Redirect, String> {
    let taken = state.listener.lock().unwrap().take();
    let listener = TcpListener::from_std(taken.ok_or_else(|| "oauth listener not started".to_string())?)
        .map_err(|error| error.to_string())?;
    let (cancel, cancelled) = oneshot::channel();
    *state.cancel.lock().unwrap() = Some(cancel);
    Ok(tokio::time::timeout(WAIT_LIMIT, redirected(listener, page(&message), cancelled))
        .await
        .unwrap_or_default())
}

#[tauri::command]
pub fn oauth_cancel(state: tauri::State<'_, OauthState>) {
    state.listener.lock().unwrap().take();
    if let Some(cancel) = state.cancel.lock().unwrap().take() {
        let _ = cancel.send(());
    }
}

fn page(message: &str) -> Bytes {
    Bytes::from(format!(
        "<!doctype html><meta charset=\"utf-8\"><title>CConnect</title>\
         <body style=\"margin:0;height:100vh;display:grid;place-items:center;background:#0a0a0a;color:#e6e6e6;font:16px/1.4 system-ui,-apple-system,Segoe UI,sans-serif\">\
         <main style=\"display:flex;flex-direction:column;align-items:center;gap:20px\">{LOGO}<p style=\"margin:0\">{message}</p></main>"
    ))
}

async fn redirected(listener: TcpListener, page: Bytes, mut cancelled: oneshot::Receiver<()>) -> Redirect {
    let (found, mut arrived) = mpsc::channel::<Redirect>(1);
    loop {
        tokio::select! {
            _ = &mut cancelled => return Redirect::default(),
            redirect = arrived.recv() => return redirect.unwrap_or_default(),
            accepted = listener.accept() => {
                let Ok((socket, _)) = accepted else {
                    return Redirect::default();
                };
                let (found, page) = (found.clone(), page.clone());
                tauri::async_runtime::spawn(async move {
                    let service = service_fn(move |request| {
                        let response = answer(&request, &found, page.clone());
                        async move { Ok::<_, Infallible>(response) }
                    });
                    let _ = http1::Builder::new()
                        .timer(TokioTimer::new())
                        .header_read_timeout(READ_LIMIT)
                        .keep_alive(false)
                        .serve_connection(TokioIo::new(socket), service)
                        .await;
                });
            }
        }
    }
}

fn answer(request: &Request<Incoming>, found: &mpsc::Sender<Redirect>, page: Bytes) -> Response<Full<Bytes>> {
    let redirect = parse(request.uri().path_and_query().map_or("", |target| target.as_str()));
    if redirect.code.is_empty() && redirect.error.is_empty() {
        let mut missing = Response::new(Full::new(Bytes::new()));
        *missing.status_mut() = StatusCode::NOT_FOUND;
        return missing;
    }
    let _ = found.try_send(redirect);
    let mut response = Response::new(Full::new(page));
    response.headers_mut().insert(CONTENT_TYPE, HeaderValue::from_static(HTML));
    response
}

fn parse(target: &str) -> Redirect {
    let mut found = Redirect::default();
    let Ok(url) = tauri::Url::parse(&format!("{LOOPBACK}{target}")) else {
        return found;
    };
    for (key, value) in url.query_pairs() {
        match key.as_ref() {
            "code" => found.code = value.into_owned(),
            "state" => found.state = value.into_owned(),
            "error" => found.error = value.into_owned(),
            _ => {}
        }
    }
    found
}

#[cfg(test)]
mod tests {
    use super::*;
    use tauri_plugin_http::reqwest;

    async fn waiting() -> (String, oneshot::Sender<()>, tokio::task::JoinHandle<Redirect>) {
        let listener = TcpListener::bind(("127.0.0.1", 0)).await.unwrap();
        let address = format!("{LOOPBACK}:{}", listener.local_addr().unwrap().port());
        let (cancel, cancelled) = oneshot::channel();
        (address, cancel, tokio::spawn(redirected(listener, page("Signed in"), cancelled)))
    }

    #[tokio::test]
    async fn the_redirect_brings_back_the_code() {
        let (address, _cancel, wait) = waiting().await;
        let stray = reqwest::get(format!("{address}/favicon.ico")).await.unwrap();
        assert_eq!(stray.status(), StatusCode::NOT_FOUND);
        let landing = reqwest::get(format!("{address}/callback?code=abc%2F1&state=xyz")).await.unwrap();
        assert_eq!(landing.status(), StatusCode::OK);
        assert!(landing.text().await.unwrap().contains("Signed in"));
        let found = wait.await.unwrap();
        assert_eq!((found.code.as_str(), found.state.as_str(), found.error.as_str()), ("abc/1", "xyz", ""));
    }

    #[tokio::test]
    async fn a_refusal_is_a_redirect_too() {
        let (address, _cancel, wait) = waiting().await;
        reqwest::get(format!("{address}/callback?error=access_denied&state=xyz")).await.unwrap();
        assert_eq!(wait.await.unwrap().error, "access_denied");
    }

    #[tokio::test]
    async fn cancelling_ends_the_wait() {
        let (_address, cancel, wait) = waiting().await;
        cancel.send(()).unwrap();
        let found = wait.await.unwrap();
        assert!(found.code.is_empty() && found.error.is_empty());
    }
}
