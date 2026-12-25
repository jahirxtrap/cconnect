use std::collections::{HashMap, VecDeque};
use std::convert::Infallible;
use std::future::Future;
use std::io::SeekFrom;
use std::path::PathBuf;
use std::sync::{Arc, Mutex, OnceLock};
use std::time::Duration;

use bytes::Bytes;
use futures_util::stream;
use http_body_util::combinators::UnsyncBoxBody;
use http_body_util::{BodyExt, Empty, Full, StreamBody};
use hyper::body::{Frame, Incoming};
use hyper::header::{HeaderName, HeaderValue};
use hyper::server::conn::http1;
use hyper::service::service_fn;
use hyper::{Method, Request, Response, StatusCode};
use hyper_util::rt::{TokioIo, TokioTimer};
use tauri::async_runtime::JoinHandle;
use tauri::{AppHandle, Manager, State};
use tauri_plugin_http::reqwest;
use tokio::fs::{File, OpenOptions};
use tokio::io::{AsyncReadExt, AsyncSeekExt, AsyncWriteExt};
use tokio::net::TcpListener;
use tokio::sync::mpsc;
use tokio::time::sleep;

pub(crate) const LOOPBACK: &str = "127.0.0.1";
const ACCEPT_RETRY: Duration = Duration::from_millis(50);
const HEAD_WAIT: Duration = Duration::from_secs(10);
const IDLE_LIMIT: usize = 256;
const HEAD_LIMIT: usize = 16 * 1024;
const READ_BUFFER: usize = 64 * 1024;
const QUEUED_CHUNKS: usize = 4;
const STORE_FOLDER: &str = "media";
const FORWARDED: [&str; 4] = ["range", "if-range", "if-none-match", "if-modified-since"];
const PASSED: [&str; 6] = ["content-type", "content-length", "content-range", "accept-ranges", "etag", "last-modified"];
const KEPT: [&str; 4] = ["content-type", "accept-ranges", "etag", "last-modified"];
const COMMON: [(&str, &str); 4] = [
    ("cache-control", "no-cache"),
    ("access-control-allow-origin", "*"),
    ("access-control-expose-headers", "content-type, content-length, content-range, accept-ranges"),
    ("connection", "close"),
];
const PREFLIGHT: [(&str, &str); 3] = [
    ("access-control-allow-methods", "GET, HEAD, OPTIONS"),
    ("access-control-allow-headers", "range"),
    ("access-control-max-age", "600"),
];

pub(crate) type Body = UnsyncBoxBody<Bytes, std::io::Error>;
type Headers = Vec<(HeaderName, HeaderValue)>;

struct Meta {
    total: u64,
    kept: Headers,
    etag: Option<String>,
    modified: Option<String>,
}

impl Meta {
    fn validators(&self) -> Headers {
        [("etag", &self.etag), ("last-modified", &self.modified)]
            .into_iter()
            .filter_map(|(name, value)| pair(name, value.as_deref()?))
            .collect()
    }

    fn unchanged_for(&self, forwarded: &[(String, String)]) -> bool {
        let bare = |tag: &str| tag.trim().trim_start_matches("W/").to_string();
        if let Some(tags) = value_of(forwarded, "if-none-match") {
            return self.etag.as_deref().is_some_and(|etag| tags.split(',').any(|tag| tag.trim() == "*" || bare(tag) == bare(etag)));
        }
        value_of(forwarded, "if-modified-since").is_some_and(|since| self.modified.as_deref() == Some(since))
    }

    fn holds(&self, condition: &str) -> bool {
        self.etag.as_deref() == Some(condition) || self.modified.as_deref() == Some(condition)
    }
}

#[derive(Default)]
struct Stored {
    generation: u64,
    meta: Option<Arc<Meta>>,
    ranges: Vec<(u64, u64)>,
}

struct Source {
    id: String,
    url: String,
    headers: HashMap<String, String>,
    folder: Option<PathBuf>,
    stored: Mutex<Stored>,
}

impl Source {
    fn generation(&self) -> u64 {
        self.stored.lock().map_or(0, |stored| stored.generation)
    }

    fn file_of(&self, generation: u64) -> Option<PathBuf> {
        self.folder.as_ref().map(|folder| folder.join(format!("{}-{generation}", self.id)))
    }

    fn meta(&self) -> Option<Arc<Meta>> {
        self.stored.lock().ok()?.meta.clone()
    }

    fn keep_meta(&self, meta: Meta) -> Arc<Meta> {
        let Ok(mut stored) = self.stored.lock() else {
            return Arc::new(meta);
        };
        stored.meta.get_or_insert_with(|| Arc::new(meta)).clone()
    }

    fn cached_until(&self, generation: u64, position: u64) -> Option<u64> {
        let stored = self.stored.lock().ok()?;
        if stored.generation != generation {
            return None;
        }
        stored.ranges.iter().find(|(start, end)| *start <= position && position < *end).map(|(_, end)| *end)
    }

    fn next_cached(&self, generation: u64, position: u64) -> Option<u64> {
        let stored = self.stored.lock().ok()?;
        if stored.generation != generation {
            return None;
        }
        stored.ranges.iter().map(|(start, _)| *start).filter(|start| *start > position).min()
    }

    fn mark(&self, generation: u64, start: u64, end: u64) {
        let Ok(mut stored) = self.stored.lock() else {
            return;
        };
        if stored.generation != generation {
            return;
        }
        stored.ranges.push((start, end));
        stored.ranges.sort_unstable();
        let mut merged: Vec<(u64, u64)> = Vec::with_capacity(stored.ranges.len());
        for (from, to) in stored.ranges.drain(..) {
            match merged.last_mut() {
                Some(last) if from <= last.1 => last.1 = last.1.max(to),
                _ => merged.push((from, to)),
            }
        }
        stored.ranges = merged;
    }

    fn forget(&self) {
        let Ok(mut stored) = self.stored.lock() else {
            return;
        };
        let generation = stored.generation;
        *stored = Stored { generation: generation + 1, ..Stored::default() };
        drop(stored);
        if let Some(file) = self.file_of(generation) {
            let _ = std::fs::remove_file(file);
        }
    }
}

struct Out(mpsc::Sender<Result<Frame<Bytes>, std::io::Error>>);

impl Out {
    async fn send(&self, bytes: Bytes) -> std::io::Result<()> {
        self.0.send(Ok(Frame::data(bytes))).await.map_err(|_| std::io::ErrorKind::BrokenPipe.into())
    }

    async fn fail(&self, error: std::io::Error) {
        let _ = self.0.send(Err(error)).await;
    }
}

struct Store {
    file: File,
    at: Option<u64>,
}

impl Store {
    async fn open(path: PathBuf) -> Option<Self> {
        let file = OpenOptions::new().read(true).write(true).create(true).truncate(false).open(path).await.ok()?;
        Some(Self { file, at: None })
    }

    async fn seek(&mut self, position: u64) -> std::io::Result<()> {
        if self.at != Some(position) {
            self.file.seek(SeekFrom::Start(position)).await?;
            self.at = Some(position);
        }
        Ok(())
    }

    async fn write(&mut self, position: u64, bytes: &[u8]) -> std::io::Result<()> {
        self.seek(position).await?;
        self.at = None;
        self.file.write_all(bytes).await?;
        self.file.flush().await?;
        self.at = Some(position + bytes.len() as u64);
        Ok(())
    }

    async fn copy(&mut self, out: &Out, from: u64, to: u64) -> std::io::Result<u64> {
        let mut copied = 0;
        if self.seek(from).await.is_err() {
            self.at = None;
            return Ok(0);
        }
        let mut buffer = vec![0u8; READ_BUFFER];
        while from + copied < to {
            let wanted = buffer.len().min((to - from - copied) as usize);
            let read = match self.file.read(&mut buffer[..wanted]).await {
                Ok(read) if read > 0 => read,
                _ => {
                    self.at = None;
                    break;
                }
            };
            out.send(Bytes::copy_from_slice(&buffer[..read])).await?;
            copied += read as u64;
            self.at = Some(from + copied);
        }
        Ok(copied)
    }
}

enum Wanted {
    Whole,
    From(u64, Option<u64>),
}

struct Served {
    src: String,
    task: JoinHandle<()>,
    leases: usize,
    source: Arc<Source>,
}

#[derive(Default)]
struct Servers {
    served: HashMap<String, Served>,
    leases: HashMap<String, String>,
    idle: VecDeque<String>,
}

pub struct Media {
    client: reqwest::Client,
    servers: Mutex<Servers>,
    folder: OnceLock<PathBuf>,
}

impl Default for Media {
    fn default() -> Self {
        Self {
            client: reqwest::Client::builder().http1_only().build().expect("media client"),
            servers: Mutex::default(),
            folder: OnceLock::new(),
        }
    }
}

pub fn prepare(app: &AppHandle) {
    let Ok(cache) = app.path().app_cache_dir() else {
        return;
    };
    let folder = cache.join(STORE_FOLDER);
    let _ = std::fs::remove_dir_all(&folder);
    if std::fs::create_dir_all(&folder).is_ok() {
        let _ = app.state::<Media>().folder.set(folder);
    }
}

fn key_of(url: &str, headers: &HashMap<String, String>) -> String {
    let mut pairs: Vec<String> = headers.iter().map(|(name, value)| format!("{name}: {value}")).collect();
    pairs.sort();
    format!("{url}\n{}", pairs.join("\n"))
}

fn reuse(servers: &mut Servers, key: &str, id: &str) -> Option<String> {
    let served = servers.served.get_mut(key)?;
    served.leases += 1;
    let src = served.src.clone();
    servers.idle.retain(|idle| idle != key);
    servers.leases.insert(id.to_string(), key.to_string());
    Some(src)
}

fn pair(name: &'static str, value: &str) -> Option<(HeaderName, HeaderValue)> {
    Some((HeaderName::from_static(name), HeaderValue::from_str(value).ok()?))
}

fn copied(response: &reqwest::Response, names: &[&'static str]) -> Headers {
    names
        .iter()
        .filter_map(|name| Some((HeaderName::from_static(name), response.headers().get(*name)?.clone())))
        .collect()
}

fn fixed(headers: &[(&'static str, &'static str)]) -> Headers {
    headers.iter().map(|(name, value)| (HeaderName::from_static(name), HeaderValue::from_static(value))).collect()
}

fn empty() -> Body {
    Empty::<Bytes>::new().map_err(|never| match never {}).boxed_unsync()
}

fn streamed() -> (Out, Body) {
    let (sender, receiver) = mpsc::channel(QUEUED_CHUNKS);
    let frames = stream::unfold(receiver, |mut receiver| async move { receiver.recv().await.map(|frame| (frame, receiver)) });
    (Out(sender), StreamBody::new(frames).boxed_unsync())
}

fn respond(status: StatusCode, headers: Headers, body: Body) -> Response<Body> {
    let mut response = Response::new(body);
    *response.status_mut() = status;
    response.headers_mut().extend(fixed(&COMMON).into_iter().chain(headers));
    response
}

pub(crate) fn refused(status: StatusCode) -> Response<Body> {
    respond(status, Vec::new(), empty())
}

pub(crate) fn preflight() -> Response<Body> {
    respond(StatusCode::NO_CONTENT, fixed(&PREFLIGHT), empty())
}

pub(crate) fn whole(kind: &'static str, bytes: Vec<u8>) -> Response<Body> {
    let body = Full::new(Bytes::from(bytes)).map_err(|never| match never {}).boxed_unsync();
    respond(StatusCode::OK, fixed(&[("content-type", kind)]), body)
}

pub(crate) async fn listen<F, R>(listener: TcpListener, reply: F)
where
    F: Fn(Request<Incoming>) -> R + Clone + Send + Sync + 'static,
    R: Future<Output = Response<Body>> + Send + 'static,
{
    loop {
        let Ok((socket, _)) = listener.accept().await else {
            sleep(ACCEPT_RETRY).await;
            continue;
        };
        let reply = reply.clone();
        tauri::async_runtime::spawn(async move {
            let service = service_fn(move |request| {
                let answer = reply(request);
                async move { Ok::<_, Infallible>(answer.await) }
            });
            let _ = http1::Builder::new()
                .timer(TokioTimer::new())
                .header_read_timeout(HEAD_WAIT)
                .max_buf_size(HEAD_LIMIT)
                .keep_alive(false)
                .serve_connection(TokioIo::new(socket), service)
                .await;
        });
    }
}

async fn serve(request: Request<Incoming>, source: Arc<Source>, client: reqwest::Client) -> Response<Body> {
    if request.method() == Method::OPTIONS {
        return preflight();
    }
    if request.uri().path().trim_start_matches('/') != source.id {
        return refused(StatusCode::NOT_FOUND);
    }
    let forwarded: Vec<(String, String)> = request
        .headers()
        .iter()
        .filter(|(name, _)| FORWARDED.contains(&name.as_str()))
        .filter_map(|(name, value)| Some((name.as_str().to_string(), value.to_str().ok()?.trim().to_string())))
        .collect();
    relay(request.method(), &forwarded, source, client).await
}

fn value_of<'a>(forwarded: &'a [(String, String)], name: &str) -> Option<&'a str> {
    forwarded.iter().find(|(header, _)| header == name).map(|(_, value)| value.as_str())
}

fn wanted(forwarded: &[(String, String)]) -> Option<Wanted> {
    let Some(value) = value_of(forwarded, "range") else {
        return Some(Wanted::Whole);
    };
    let (start, end) = value.strip_prefix("bytes=")?.split_once('-')?;
    let end = if end.is_empty() { None } else { Some(end.parse().ok()?) };
    Some(Wanted::From(start.parse().ok()?, end))
}

fn upstream(client: &reqwest::Client, source: &Source, extra: &[(String, String)]) -> reqwest::RequestBuilder {
    let mut request = client.get(&source.url).header("accept-encoding", "identity");
    for (name, value) in source.headers.iter().chain(extra.iter().map(|(name, value)| (name, value))) {
        request = request.header(name, value);
    }
    request
}

fn header<'a>(response: &'a reqwest::Response, name: &str) -> Option<&'a str> {
    response.headers().get(name).and_then(|value| value.to_str().ok())
}

fn meta_of(response: &reqwest::Response) -> Option<Meta> {
    let total = match response.status().as_u16() {
        206 => header(response, "content-range")?.rsplit_once('/')?.1.parse().ok()?,
        200 => header(response, "content-length")?.parse().ok()?,
        _ => return None,
    };
    Some(Meta {
        total,
        kept: copied(response, &KEPT),
        etag: header(response, "etag").map(str::to_string),
        modified: header(response, "last-modified").map(str::to_string),
    })
}

fn begins_at(response: &reqwest::Response) -> Option<u64> {
    match response.status().as_u16() {
        206 => header(response, "content-range")?.strip_prefix("bytes ")?.split_once('-')?.0.parse().ok(),
        200 => Some(0),
        _ => None,
    }
}

fn forward(method: &Method, mut response: reqwest::Response) -> Response<Body> {
    let (status, headers) = (response.status(), copied(&response, &PASSED));
    if *method == Method::HEAD {
        return respond(status, headers, empty());
    }
    let (out, body) = streamed();
    tauri::async_runtime::spawn(async move {
        loop {
            match response.chunk().await {
                Ok(Some(chunk)) => {
                    if out.send(chunk).await.is_err() {
                        return;
                    }
                }
                Ok(None) => return,
                Err(error) => return out.fail(std::io::Error::other(error)).await,
            }
        }
    });
    respond(status, headers, body)
}

async fn relay(method: &Method, forwarded: &[(String, String)], source: Arc<Source>, client: reqwest::Client) -> Response<Body> {
    let Some(mut wanted) = wanted(forwarded).filter(|_| *method == Method::GET) else {
        return match upstream(&client, &source, forwarded).send().await {
            Ok(response) => forward(method, response),
            Err(_) => refused(StatusCode::BAD_GATEWAY),
        };
    };
    let generation = source.generation();
    let mut pending = None;
    let meta = match source.meta() {
        Some(meta) => {
            if meta.unchanged_for(forwarded) {
                return respond(StatusCode::NOT_MODIFIED, meta.validators(), empty());
            }
            if value_of(forwarded, "if-range").is_some_and(|condition| !meta.holds(condition)) {
                wanted = Wanted::Whole;
            }
            meta
        }
        None => {
            let Ok(response) = upstream(&client, &source, forwarded).send().await else {
                return refused(StatusCode::BAD_GATEWAY);
            };
            let asked = match wanted {
                Wanted::Whole => 0,
                Wanted::From(start, _) => start,
            };
            let Some(meta) = meta_of(&response).filter(|_| begins_at(&response) == Some(asked)) else {
                return forward(method, response);
            };
            pending = Some(response);
            source.keep_meta(meta)
        }
    };
    let start = match wanted {
        Wanted::Whole => 0,
        Wanted::From(start, _) => start,
    };
    if meta.total == 0 {
        return respond(StatusCode::OK, meta.kept.clone(), empty());
    }
    let last = match wanted {
        Wanted::From(_, Some(end)) => end.min(meta.total - 1),
        _ => meta.total - 1,
    };
    if start >= meta.total || last < start {
        let unsatisfied = pair("content-range", &format!("bytes */{}", meta.total)).into_iter().collect();
        return respond(StatusCode::RANGE_NOT_SATISFIABLE, unsatisfied, empty());
    }
    let mut headers = meta.kept.clone();
    headers.extend(pair("content-length", &(last - start + 1).to_string()));
    let status = match wanted {
        Wanted::Whole => StatusCode::OK,
        Wanted::From(..) => {
            headers.extend(pair("content-range", &format!("bytes {start}-{last}/{}", meta.total)));
            StatusCode::PARTIAL_CONTENT
        }
    };
    let (out, body) = streamed();
    tauri::async_runtime::spawn(async move {
        if let Err(error) = fill(&out, &source, &client, generation, start, last + 1, pending).await {
            out.fail(error).await;
        }
    });
    respond(status, headers, body)
}

async fn fill(
    out: &Out,
    source: &Source,
    client: &reqwest::Client,
    generation: u64,
    start: u64,
    end: u64,
    mut pending: Option<reqwest::Response>,
) -> std::io::Result<()> {
    let mut store = match source.file_of(generation) {
        Some(path) => Store::open(path).await,
        None => None,
    };
    let mut position = start;
    while position < end {
        if let (Some(saved), Some(until)) = (store.as_mut(), source.cached_until(generation, position)) {
            let stop = until.min(end);
            position += saved.copy(out, position, stop).await?;
            pending = None;
            if position < stop {
                store = None;
            }
            continue;
        }
        let mut response = match pending.take() {
            Some(response) => response,
            None => {
                let range = [("range".to_string(), format!("bytes={position}-"))];
                let response = upstream(client, source, &range).send().await.map_err(std::io::Error::other)?;
                if begins_at(&response) != Some(position) {
                    return Err(std::io::ErrorKind::InvalidData.into());
                }
                response
            }
        };
        let limit = if store.is_some() {
            source.next_cached(generation, position).map_or(end, |next| next.min(end))
        } else {
            end
        };
        while position < limit {
            let Some(chunk) = response.chunk().await.map_err(std::io::Error::other)? else {
                return Err(std::io::ErrorKind::UnexpectedEof.into());
            };
            let piece = chunk.slice(..chunk.len().min((limit - position) as usize));
            if let Some(saved) = store.as_mut() {
                match saved.write(position, &piece).await {
                    Ok(()) => source.mark(generation, position, position + piece.len() as u64),
                    Err(_) => store = None,
                }
            }
            position += piece.len() as u64;
            out.send(piece).await?;
        }
    }
    Ok(())
}

#[tauri::command]
pub async fn media_open(
    media: State<'_, Media>,
    id: String,
    url: String,
    headers: HashMap<String, String>,
) -> Result<String, String> {
    let key = key_of(&url, &headers);
    let reused = {
        let mut servers = media.servers.lock().map_err(|error| error.to_string())?;
        reuse(&mut servers, &key, &id)
    };
    if let Some(src) = reused {
        return Ok(src);
    }
    let listener = TcpListener::bind((LOOPBACK, 0)).await.map_err(|error| error.to_string())?;
    let port = listener.local_addr().map_err(|error| error.to_string())?.port();
    let source = Arc::new(Source {
        id: id.clone(),
        url,
        headers,
        folder: media.folder.get().cloned(),
        stored: Mutex::default(),
    });
    let (played, client) = (source.clone(), media.client.clone());
    let task = tauri::async_runtime::spawn(listen(listener, move |request| serve(request, played.clone(), client.clone())));
    let mut servers = media.servers.lock().map_err(|error| error.to_string())?;
    if let Some(src) = reuse(&mut servers, &key, &id) {
        task.abort();
        return Ok(src);
    }
    let src = format!("http://{LOOPBACK}:{port}/{id}");
    servers.served.insert(key.clone(), Served { src: src.clone(), task, leases: 1, source });
    servers.leases.insert(id, key);
    Ok(src)
}

#[tauri::command]
pub fn media_close(media: State<'_, Media>, id: String) {
    let Ok(mut servers) = media.servers.lock() else {
        return;
    };
    let Some(key) = servers.leases.remove(&id) else {
        return;
    };
    let Some(served) = servers.served.get_mut(&key) else {
        return;
    };
    served.leases -= 1;
    if served.leases > 0 {
        return;
    }
    served.source.forget();
    servers.idle.push_back(key);
    while servers.idle.len() > IDLE_LIMIT {
        let Some(oldest) = servers.idle.pop_front() else {
            break;
        };
        if let Some(gone) = servers.served.remove(&oldest) {
            gone.task.abort();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const CONTENT: &[u8] = b"0123456789abcdefghijklmnopqrstuvwxyz";
    const ETAG: &str = "\"v1\"";

    fn origin_reply(request: &Request<Incoming>) -> Response<Full<Bytes>> {
        let total = CONTENT.len();
        let asked = request
            .headers()
            .get("range")
            .and_then(|value| value.to_str().ok()?.strip_prefix("bytes=")?.split_once('-').map(|(start, end)| (start.to_string(), end.to_string())));
        let (start, end) = match &asked {
            Some((start, end)) => (start.parse().unwrap(), if end.is_empty() { total - 1 } else { end.parse::<usize>().unwrap().min(total - 1) }),
            None => (0, total - 1),
        };
        if start >= total {
            let mut refused = Response::new(Full::new(Bytes::new()));
            *refused.status_mut() = StatusCode::RANGE_NOT_SATISFIABLE;
            return refused;
        }
        let mut response = Response::new(Full::new(Bytes::copy_from_slice(&CONTENT[start..=end])));
        if asked.is_some() {
            *response.status_mut() = StatusCode::PARTIAL_CONTENT;
            response
                .headers_mut()
                .insert("content-range", HeaderValue::from_str(&format!("bytes {start}-{end}/{total}")).unwrap());
        }
        let headers = response.headers_mut();
        headers.insert("etag", HeaderValue::from_static(ETAG));
        headers.insert("content-type", HeaderValue::from_static("video/mp4"));
        headers.insert("accept-ranges", HeaderValue::from_static("bytes"));
        response
    }

    async fn origin() -> u16 {
        let listener = TcpListener::bind((LOOPBACK, 0)).await.unwrap();
        let port = listener.local_addr().unwrap().port();
        tokio::spawn(async move {
            loop {
                let (socket, _) = listener.accept().await.unwrap();
                let service = service_fn(|request| async move { Ok::<_, Infallible>(origin_reply(&request)) });
                tokio::spawn(http1::Builder::new().serve_connection(TokioIo::new(socket), service));
            }
        });
        port
    }

    async fn proxy(folder: Option<PathBuf>) -> String {
        let source = Arc::new(Source {
            id: "clip".into(),
            url: format!("http://{LOOPBACK}:{}/file", origin().await),
            headers: HashMap::new(),
            folder,
            stored: Mutex::default(),
        });
        let listener = TcpListener::bind((LOOPBACK, 0)).await.unwrap();
        let address = format!("http://{LOOPBACK}:{}/clip", listener.local_addr().unwrap().port());
        let client = Media::default().client;
        tokio::spawn(listen(listener, move |request| serve(request, source.clone(), client.clone())));
        address
    }

    async fn ask(method: reqwest::Method, url: &str, headers: &[(&str, &str)]) -> reqwest::Response {
        let mut request = reqwest::Client::new().request(method, url);
        for (name, value) in headers {
            request = request.header(*name, *value);
        }
        request.send().await.unwrap()
    }

    async fn get(url: &str, headers: &[(&str, &str)]) -> reqwest::Response {
        ask(reqwest::Method::GET, url, headers).await
    }

    #[tokio::test]
    async fn a_range_comes_back_as_partial_content() {
        let url = proxy(None).await;
        let response = get(&url, &[("range", "bytes=10-19")]).await;
        assert_eq!(response.status(), StatusCode::PARTIAL_CONTENT);
        assert_eq!(header(&response, "content-range"), Some("bytes 10-19/36"));
        assert_eq!(header(&response, "content-type"), Some("video/mp4"));
        assert_eq!(header(&response, "access-control-allow-origin"), Some("*"));
        assert_eq!(response.bytes().await.unwrap(), &CONTENT[10..20]);
    }

    #[tokio::test]
    async fn the_whole_file_and_a_cached_range_match_the_origin() {
        let folder = std::env::temp_dir().join(format!("cconnect-media-test-{}", std::process::id()));
        std::fs::create_dir_all(&folder).unwrap();
        let url = proxy(Some(folder.clone())).await;
        let whole = get(&url, &[]).await;
        assert_eq!(whole.status(), StatusCode::OK);
        assert_eq!(header(&whole, "content-length"), Some("36"));
        assert_eq!(whole.bytes().await.unwrap(), CONTENT);
        let tail = get(&url, &[("range", "bytes=30-")]).await;
        assert_eq!(tail.status(), StatusCode::PARTIAL_CONTENT);
        assert_eq!(tail.bytes().await.unwrap(), &CONTENT[30..]);
        let _ = std::fs::remove_dir_all(folder);
    }

    #[tokio::test]
    async fn a_known_version_is_not_modified() {
        let url = proxy(None).await;
        get(&url, &[("range", "bytes=0-")]).await.bytes().await.unwrap();
        let response = get(&url, &[("if-none-match", ETAG)]).await;
        assert_eq!(response.status(), StatusCode::NOT_MODIFIED);
        assert_eq!(header(&response, "etag"), Some(ETAG));
    }

    #[tokio::test]
    async fn a_range_past_the_end_is_refused() {
        let url = proxy(None).await;
        get(&url, &[("range", "bytes=0-")]).await.bytes().await.unwrap();
        let response = get(&url, &[("range", "bytes=100-")]).await;
        assert_eq!(response.status(), StatusCode::RANGE_NOT_SATISFIABLE);
        assert_eq!(header(&response, "content-range"), Some("bytes */36"));
    }

    #[tokio::test]
    async fn a_preflight_and_an_unknown_file() {
        let url = proxy(None).await;
        let preflight = ask(reqwest::Method::OPTIONS, &url, &[]).await;
        assert_eq!(preflight.status(), StatusCode::NO_CONTENT);
        assert_eq!(header(&preflight, "access-control-allow-headers"), Some("range"));
        let missing = get(&url.replace("/clip", "/other"), &[]).await;
        assert_eq!(missing.status(), StatusCode::NOT_FOUND);
    }

    #[tokio::test]
    async fn a_head_request_tells_the_size_without_a_body() {
        let url = proxy(None).await;
        let response = ask(reqwest::Method::HEAD, &url, &[]).await;
        assert_eq!(response.status(), StatusCode::OK);
        assert_eq!(header(&response, "content-length"), Some("36"));
    }
}
