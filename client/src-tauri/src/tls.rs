use std::sync::{Arc, LazyLock};

use reqwest::{Client, ClientBuilder};
use rustls::client::WantsClientCert;
use rustls::crypto::aws_lc_rs;
use rustls::{ClientConfig, ConfigBuilder, WantsVerifier};
use tokio_tungstenite::Connector;

static CONFIG: LazyLock<ClientConfig> = LazyLock::new(|| trusting_system().with_no_client_auth());
static CLIENT: LazyLock<Client> = LazyLock::new(|| client_builder().build().expect("http client"));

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

pub fn client_builder() -> ClientBuilder {
    Client::builder().tls_backend_preconfigured(CONFIG.clone())
}

pub fn client() -> Client {
    CLIENT.clone()
}

pub fn connector() -> Connector {
    Connector::Rustls(Arc::new(CONFIG.clone()))
}

#[cfg(test)]
pub async fn get(url: String) -> reqwest::Result<reqwest::Response> {
    client().get(url).send().await
}
