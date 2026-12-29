use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use bytes::BytesMut;
use futures_util::{SinkExt, StreamExt};
use serde::Serialize;
use tauri::State;
use tauri::async_runtime::JoinHandle;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};
use tokio::task::JoinSet;
use tokio::time::sleep;
use tokio_tungstenite::tungstenite::Message;

use crate::loopback::LOOPBACK;
use crate::network;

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
    listening: JoinHandle<()>,
}

impl Drop for Forward {
    fn drop(&mut self) {
        self.listening.abort();
    }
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

async fn carry(socket: TcpStream, target: Arc<Target>) -> Option<()> {
    let (mut sink, mut source) = network::websocket(&target.url, &target.headers).await?.split();
    sink.send(Message::text(serde_json::json!({ "key": target.key }).to_string())).await.ok()?;
    let (mut reader, mut writer) = socket.into_split();
    let upstream = async move {
        let mut buffer = BytesMut::with_capacity(READ_BUFFER);
        while reader.read_buf(&mut buffer).await.ok()? > 0 {
            sink.send(Message::Binary(buffer.split().freeze())).await.ok()?;
            buffer.reserve(READ_BUFFER);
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
        done = upstream => done,
        done = downstream => done,
    }
}

async fn listen(listener: TcpListener, target: Arc<Target>) {
    let mut carried = JoinSet::new();
    loop {
        tokio::select! {
            accepted = listener.accept() => match accepted {
                Ok((socket, _)) => {
                    carried.spawn(carry(socket, target.clone()));
                }
                Err(_) => sleep(ACCEPT_RETRY).await,
            },
            Some(_) = carried.join_next() => {}
        }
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
    let listening = tauri::async_runtime::spawn(listen(listener, Arc::new(Target { url, headers, key })));
    ports.open.lock().unwrap().insert(bound, Forward { server, environment, listening });
    Ok(bound)
}

#[tauri::command]
pub fn port_close(ports: State<'_, Ports>, local: u16) {
    ports.open.lock().unwrap().remove(&local);
}

#[tauri::command]
pub fn port_list(ports: State<'_, Ports>) -> Vec<PortInfo> {
    let open = ports.open.lock().unwrap();
    open.iter()
        .map(|(local, forward)| PortInfo { local: *local, server: forward.server, environment: forward.environment.clone() })
        .collect()
}

#[cfg(test)]
mod tests {
    use tokio_tungstenite::accept_async;

    use super::*;
    use crate::loopback::bind;

    async fn echo(listener: TcpListener) {
        let (socket, _) = listener.accept().await.unwrap();
        let mut stream = accept_async(socket).await.unwrap();
        assert_eq!(stream.next().await.unwrap().unwrap(), Message::text(r#"{"key":"secret"}"#));
        while let Some(Ok(message)) = stream.next().await {
            if message.is_binary() {
                stream.send(message).await.unwrap();
            }
        }
    }

    #[tokio::test]
    async fn bytes_cross_a_forward_both_ways() {
        let (server, server_port) = bind().await.unwrap();
        tokio::spawn(echo(server));
        let (listener, port) = bind().await.unwrap();
        let target = Target { url: format!("ws://{LOOPBACK}:{server_port}/port"), headers: HashMap::new(), key: "secret".into() };
        let listening = tokio::spawn(listen(listener, Arc::new(target)));
        let sent: Vec<u8> = (0..READ_BUFFER * 3).map(|index| index as u8).collect();
        let (mut reader, mut writer) = TcpStream::connect((LOOPBACK, port)).await.unwrap().into_split();
        let expected = sent.clone();
        let writing = tokio::spawn(async move {
            writer.write_all(&sent).await.unwrap();
            writer
        });
        let mut received = vec![0; expected.len()];
        reader.read_exact(&mut received).await.unwrap();
        assert!(received == expected);
        writing.await.unwrap();
        listening.abort();
    }
}
