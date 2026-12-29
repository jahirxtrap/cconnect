use std::convert::Infallible;
use std::time::Duration;

use bytes::Bytes;
use http_body_util::combinators::UnsyncBoxBody;
use http_body_util::{BodyExt, Empty, Full};
use hyper::body::Incoming;
use hyper::header::{HeaderName, HeaderValue};
use hyper::server::conn::http1;
use hyper::service::service_fn;
use hyper::{Request, Response, StatusCode};
use hyper_util::rt::{TokioIo, TokioTimer};
use tokio::net::TcpListener;
use tokio::time::sleep;

pub const LOOPBACK: &str = "127.0.0.1";
const ACCEPT_RETRY: Duration = Duration::from_millis(50);
const HEAD_WAIT: Duration = Duration::from_secs(10);
const HEAD_LIMIT: usize = 16 * 1024;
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

pub type Body = UnsyncBoxBody<Bytes, std::io::Error>;
pub type Headers = Vec<(HeaderName, HeaderValue)>;

fn fixed(headers: &[(&'static str, &'static str)]) -> Headers {
    headers.iter().map(|(name, value)| (HeaderName::from_static(name), HeaderValue::from_static(value))).collect()
}

pub fn empty() -> Body {
    Empty::new().map_err(|never| match never {}).boxed_unsync()
}

pub fn respond(status: StatusCode, headers: Headers, body: Body) -> Response<Body> {
    let mut response = Response::new(body);
    *response.status_mut() = status;
    response.headers_mut().extend(fixed(&COMMON).into_iter().chain(headers));
    response
}

pub fn refused(status: StatusCode) -> Response<Body> {
    respond(status, Vec::new(), empty())
}

pub fn preflight() -> Response<Body> {
    respond(StatusCode::NO_CONTENT, fixed(&PREFLIGHT), empty())
}

pub fn whole(kind: &'static str, content: impl Into<Bytes>) -> Response<Body> {
    let body = Full::new(content.into()).map_err(|never| match never {}).boxed_unsync();
    respond(StatusCode::OK, fixed(&[("content-type", kind)]), body)
}

pub async fn bind() -> std::io::Result<(TcpListener, u16)> {
    let listener = TcpListener::bind((LOOPBACK, 0)).await?;
    let port = listener.local_addr()?.port();
    Ok((listener, port))
}

pub async fn listen<F, R>(listener: TcpListener, reply: F)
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
