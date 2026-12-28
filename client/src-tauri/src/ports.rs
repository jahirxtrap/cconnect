use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use futures_util::{SinkExt, StreamExt};
use serde::Serialize;
use tauri::State;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};
use tokio::sync::watch;
use tokio::time::sleep;
use tokio_tungstenite::connect_async_tls_with_config;
use tokio_tungstenite::tungstenite::client::IntoClientRequest;
use tokio_tungstenite::tungstenite::http::{HeaderName, HeaderValue};
use tokio_tungstenite::tungstenite::Message;

use crate::tls;

const LOOPBACK: &str = "127.0.0.1";
const READ_BUFFER: usize = 64 * 1024;
const ACCEPT_RETRY: Duration = Duration::from_millis(50);

struct Target {
    url: String,
    headers: HashMap<String, String>,
    key: String,
}

struct Forward {
    server: u16,
    environment: String,
    stop: watch::Sender<bool>,
}

#[derive(Default)]
pub struct Ports {
    open: Mutex<HashMap<u16, Forward>>,
}

#[derive(Serialize)]
pub struct PortInfo {
    local: u16,
    server: u16,
    environment: String,
}

async fn stopped(mut stop: watch::Receiver<bool>) {
    while !*stop.borrow() {
        if stop.changed().await.is_err() {
            return;
        }
    }
}

async fn carry(socket: TcpStream, target: &Target) -> Option<()> {
    let mut request = target.url.as_str().into_client_request().ok()?;
    for (name, value) in &target.headers {
        request
            .headers_mut()
            .insert(HeaderName::from_bytes(name.as_bytes()).ok()?, HeaderValue::from_str(value).ok()?);
    }
    let (stream, _) = connect_async_tls_with_config(request, None, false, Some(tls::connector())).await.ok()?;
    let (mut sink, mut source) = stream.split();
    sink.send(Message::text(serde_json::json!({ "key": target.key }).to_string())).await.ok()?;
    let (mut reader, mut writer) = socket.into_split();
    let upstream = async move {
        let mut buffer = vec![0; READ_BUFFER];
        loop {
            let read = reader.read(&mut buffer).await.ok()?;
            if read == 0 {
                break;
            }
            sink.send(Message::binary(buffer[..read].to_vec())).await.ok()?;
        }
        sink.close().await.ok()
    };
    let downstream = async move {
        while let Some(message) = source.next().await {
            match message.ok()? {
                Message::Binary(data) => writer.write_all(&data).await.ok()?,
                Message::Close(_) => break,
                _ => {}
            }
        }
        writer.shutdown().await.ok()
    };
    tokio::select! {
        _ = upstream => {}
        _ = downstream => {}
    }
    Some(())
}

async fn listen(listener: TcpListener, target: Arc<Target>, stop: watch::Receiver<bool>) {
    loop {
        let accepted = tokio::select! {
            accepted = listener.accept() => accepted,
            _ = stopped(stop.clone()) => return,
        };
        let Ok((socket, _)) = accepted else {
            sleep(ACCEPT_RETRY).await;
            continue;
        };
        let target = target.clone();
        let stop = stop.clone();
        tauri::async_runtime::spawn(async move {
            tokio::select! {
                _ = carry(socket, &target) => {}
                _ = stopped(stop) => {}
            }
        });
    }
}

#[tauri::command]
pub async fn port_open(
    ports: State<'_, Ports>,
    url: String,
    headers: HashMap<String, String>,
    key: String,
    server: u16,
    local: u16,
    environment: String,
) -> Result<u16, String> {
    let listener = TcpListener::bind((LOOPBACK, local)).await.map_err(|error| error.to_string())?;
    let bound = listener.local_addr().map_err(|error| error.to_string())?.port();
    let (stop, receiver) = watch::channel(false);
    tauri::async_runtime::spawn(listen(listener, Arc::new(Target { url, headers, key }), receiver));
    let mut open = ports.open.lock().map_err(|error| error.to_string())?;
    open.insert(bound, Forward { server, environment, stop });
    Ok(bound)
}

#[tauri::command]
pub fn port_close(ports: State<'_, Ports>, local: u16) {
    if let Some(forward) = ports.open.lock().ok().and_then(|mut open| open.remove(&local)) {
        let _ = forward.stop.send(true);
    }
}

#[tauri::command]
pub fn port_list(ports: State<'_, Ports>) -> Vec<PortInfo> {
    ports.open.lock().map_or_else(
        |_| Vec::new(),
        |open| {
            open.iter()
                .map(|(local, forward)| PortInfo { local: *local, server: forward.server, environment: forward.environment.clone() })
                .collect()
        },
    )
}
