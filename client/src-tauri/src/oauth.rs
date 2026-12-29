use std::sync::Mutex;
use std::time::Duration;

use bytes::Bytes;
use hyper::body::Incoming;
use hyper::{Request, Response, StatusCode};
use tauri::State;
use tokio::net::TcpListener;
use tokio::sync::{mpsc, oneshot};
use tokio::time::timeout;

use crate::loopback::{Body, bind, listen, refused, whole};

const LOGO: &str = "<svg width=\"72\" height=\"72\" viewBox=\"0 0 108 108\" aria-hidden=\"true\">\
<path d=\"M24,0 L84,0 A24,24 0 0 1 108,24 L108,84 A24,24 0 0 1 84,108 L24,108 A24,24 0 0 1 0,84 L0,24 A24,24 0 0 1 24,0 Z\" fill=\"#171717\"/>\
<g transform=\"translate(54,54) scale(1.6) translate(-54,-54)\"><g transform=\"translate(19.93,18.8) scale(0.55)\">\
<path d=\"M21.94,64 a40,40 0 1,0 80,0 a40,40 0 1,0 -80,0\" fill=\"none\" stroke=\"#4D4D4D\" stroke-width=\"12\"/>\
<path d=\"M87.7,33.4 A40,40 0 1 0 87.7,94.6\" fill=\"none\" stroke=\"#FFFFFF\" stroke-width=\"12\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/>\
<path d=\"M46,52 L58,64 L46,76\" fill=\"none\" stroke=\"#FFFFFF\" stroke-width=\"10\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/>\
<path d=\"M64,76 L80,76\" fill=\"none\" stroke=\"#FFFFFF\" stroke-width=\"10\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/>\
</g></g></svg>";

const WAIT_LIMIT: Duration = Duration::from_mins(5);
const ORIGIN: &str = "http://127.0.0.1";
const HTML: &str = "text/html; charset=utf-8";

#[derive(Default)]
pub struct OauthState {
    listener: Mutex<Option<TcpListener>>,
    cancel: Mutex<Option<oneshot::Sender<()>>>,
}

#[derive(Default, serde::Serialize)]
pub struct Redirect {
    code: String,
    state: String,
    error: String,
}

#[tauri::command]
pub async fn oauth_start(state: State<'_, OauthState>) -> Result<u16, String> {
    let (listener, port) = bind().await.map_err(|error| error.to_string())?;
    *state.listener.lock().unwrap() = Some(listener);
    Ok(port)
}

#[tauri::command]
pub async fn oauth_wait(state: State<'_, OauthState>, message: String) -> Result<Redirect, String> {
    let listener = state.listener.lock().unwrap().take().ok_or("oauth listener not started")?;
    let (cancel, cancelled) = oneshot::channel();
    *state.cancel.lock().unwrap() = Some(cancel);
    Ok(timeout(WAIT_LIMIT, redirected(listener, page(&message), cancelled)).await.unwrap_or_default())
}

#[tauri::command]
pub fn oauth_cancel(state: State<'_, OauthState>) {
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

async fn redirected(listener: TcpListener, page: Bytes, cancelled: oneshot::Receiver<()>) -> Redirect {
    let (found, mut arrived) = mpsc::channel(1);
    let reply = move |request: Request<Incoming>| std::future::ready(answer(&request, &found, page.clone()));
    tokio::select! {
        _ = cancelled => Redirect::default(),
        redirect = arrived.recv() => redirect.unwrap_or_default(),
        () = listen(listener, reply) => Redirect::default(),
    }
}

fn answer(request: &Request<Incoming>, found: &mpsc::Sender<Redirect>, page: Bytes) -> Response<Body> {
    let redirect = parse(request.uri().path_and_query().map_or("", |target| target.as_str()));
    if redirect.code.is_empty() && redirect.error.is_empty() {
        return refused(StatusCode::NOT_FOUND);
    }
    let _ = found.try_send(redirect);
    whole(HTML, page)
}

fn parse(target: &str) -> Redirect {
    let mut found = Redirect::default();
    let Ok(url) = tauri::Url::parse(&format!("{ORIGIN}{target}")) else {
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
    use crate::network;

    async fn waiting() -> (String, oneshot::Sender<()>, tokio::task::JoinHandle<Redirect>) {
        let (listener, port) = bind().await.unwrap();
        let (cancel, cancelled) = oneshot::channel();
        (format!("{ORIGIN}:{port}"), cancel, tokio::spawn(redirected(listener, page("Signed in"), cancelled)))
    }

    async fn get(url: String) -> reqwest::Response {
        network::direct().get(url).send().await.unwrap()
    }

    #[tokio::test]
    async fn the_redirect_brings_back_the_code() {
        let (address, _cancel, wait) = waiting().await;
        assert_eq!(get(format!("{address}/favicon.ico")).await.status(), StatusCode::NOT_FOUND);
        let landing = get(format!("{address}/callback?code=abc%2F1&state=xyz")).await;
        assert_eq!(landing.status(), StatusCode::OK);
        assert!(landing.text().await.unwrap().contains("Signed in"));
        let found = wait.await.unwrap();
        assert_eq!((found.code.as_str(), found.state.as_str(), found.error.as_str()), ("abc/1", "xyz", ""));
    }

    #[tokio::test]
    async fn a_refusal_is_a_redirect_too() {
        let (address, _cancel, wait) = waiting().await;
        get(format!("{address}/callback?error=access_denied&state=xyz")).await;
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
