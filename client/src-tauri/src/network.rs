use std::collections::HashMap;
use std::sync::{Arc, LazyLock};

use reqwest::header::{CONNECTION, SEC_WEBSOCKET_ACCEPT, SEC_WEBSOCKET_KEY, SEC_WEBSOCKET_VERSION, UPGRADE};
use reqwest::redirect::Policy;
use reqwest::{Client, ClientBuilder, IntoUrl, RequestBuilder, StatusCode, Upgraded};
use rustls::client::WantsClientCert;
use rustls::crypto::aws_lc_rs;
use rustls::{ClientConfig, ConfigBuilder, WantsVerifier};
use tokio_tungstenite::WebSocketStream;
use tokio_tungstenite::tungstenite::handshake::{client::generate_key, derive_accept_key};
use tokio_tungstenite::tungstenite::protocol::Role;

const SECURE: &str = "wss:";
const WEBSOCKET_VERSION: &str = "13";
const REDIRECT_LIMIT: usize = 5;

static CONFIG: LazyLock<ClientConfig> = LazyLock::new(|| trusting_system().with_no_client_auth());
static CLIENT: LazyLock<Client> = LazyLock::new(|| client_builder().build().expect("http client"));
static STEADY: LazyLock<Client> = LazyLock::new(|| client_builder().redirect(within_origin()).build().expect("http client"));
static DIRECT: LazyLock<Client> =
    LazyLock::new(|| client_builder().no_proxy().redirect(within_origin()).build().expect("http client"));

fn within_origin() -> Policy {
    Policy::custom(|attempt| {
        let stays = attempt.previous().last().is_some_and(|from| from.origin() == attempt.url().origin());
        if stays && attempt.previous().len() <= REDIRECT_LIMIT { attempt.follow() } else { attempt.stop() }
    })
}

fn builder() -> ConfigBuilder<ClientConfig, WantsVerifier> {
    ClientConfig::builder_with_provider(Arc::new(aws_lc_rs::default_provider()))
        .with_safe_default_protocol_versions()
        .expect("tls versions")
}

#[cfg(not(target_os = "android"))]
fn trusting_system() -> ConfigBuilder<ClientConfig, WantsClientCert> {
    use rustls::RootCertStore;
    use rustls_platform_verifier::BuilderVerifierExt;

    builder().with_platform_verifier().unwrap_or_else(|_| builder().with_root_certificates(RootCertStore::empty()))
}

#[cfg(target_os = "android")]
fn trusting_system() -> ConfigBuilder<ClientConfig, WantsClientCert> {
    let builder = builder();
    let verifier = crate::android::SystemVerifier::new(builder.crypto_provider().clone());
    builder.dangerous().with_custom_certificate_verifier(Arc::new(verifier))
}

pub fn trusted(builder: ClientBuilder) -> ClientBuilder {
    builder.tls_backend_preconfigured(CONFIG.clone()).no_gzip()
}

pub fn client_builder() -> ClientBuilder {
    trusted(Client::builder()).http1_only()
}

pub fn client() -> &'static Client {
    &CLIENT
}

pub fn direct() -> &'static Client {
    &DIRECT
}

pub fn fetch(url: impl IntoUrl, headers: &HashMap<String, String>) -> RequestBuilder {
    let client = if headers.is_empty() { client() } else { &STEADY };
    headers.iter().fold(client.get(url), |request, (name, value)| request.header(name, value))
}

pub async fn websocket(url: &str, headers: &HashMap<String, String>) -> Option<WebSocketStream<Upgraded>> {
    let client = if url.starts_with(SECURE) { &STEADY } else { direct() };
    let key = generate_key();
    let mut request = client
        .get(url.replacen("ws", "http", 1))
        .header(CONNECTION, "Upgrade")
        .header(UPGRADE, "websocket")
        .header(SEC_WEBSOCKET_VERSION, WEBSOCKET_VERSION)
        .header(SEC_WEBSOCKET_KEY, &key);
    for (name, value) in headers {
        request = request.header(name, value);
    }
    let response = request.send().await.ok()?;
    let accepted = response.status() == StatusCode::SWITCHING_PROTOCOLS
        && response.headers().get(SEC_WEBSOCKET_ACCEPT).is_some_and(|accept| *accept == derive_accept_key(key.as_bytes()));
    if !accepted {
        return None;
    }
    Some(WebSocketStream::from_raw_socket(response.upgrade().await.ok()?, Role::Client, None).await)
}

#[cfg(test)]
mod tests {
    use std::future::ready;

    use reqwest::header::{HeaderValue, LOCATION};
    use tokio::sync::mpsc;

    use super::*;
    use crate::loopback::{LOOPBACK, bind, empty, listen, refused, respond};

    fn credentials() -> HashMap<String, String> {
        HashMap::from([("x-access".to_string(), "secret".to_string())])
    }

    async fn door(target: String) -> String {
        let (listener, port) = bind().await.unwrap();
        let location = HeaderValue::from_str(&target).unwrap();
        tokio::spawn(listen(listener, move |request| {
            ready(match request.uri().path() {
                "/" => respond(StatusCode::FOUND, vec![(LOCATION, location.clone())], empty()),
                _ => respond(StatusCode::OK, Vec::new(), empty()),
            })
        }));
        format!("{LOOPBACK}:{port}/")
    }

    #[tokio::test]
    async fn credentials_never_follow_a_redirect_elsewhere() {
        let (other, other_port) = bind().await.unwrap();
        let (reached, mut arrivals) = mpsc::channel(1);
        tokio::spawn(listen(other, move |_| {
            let _ = reached.try_send(());
            ready(refused(StatusCode::NOT_FOUND))
        }));
        let door = door(format!("http://{LOOPBACK}:{other_port}/")).await;
        assert!(websocket(&format!("ws://{door}"), &credentials()).await.is_none());
        assert_eq!(fetch(format!("http://{door}"), &credentials()).send().await.unwrap().status(), StatusCode::FOUND);
        assert!(arrivals.try_recv().is_err());
        fetch(format!("http://{door}"), &HashMap::new()).send().await.unwrap();
        assert!(arrivals.try_recv().is_ok());
    }

    #[tokio::test]
    async fn a_redirect_within_the_server_is_followed() {
        let door = door("/moved".into()).await;
        assert_eq!(fetch(format!("http://{door}"), &credentials()).send().await.unwrap().status(), StatusCode::OK);
    }
}
