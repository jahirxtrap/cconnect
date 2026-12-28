use std::iter;
use std::sync::{Arc, OnceLock};

use jni::errors::{LogErrorAndDefault, Result};
use jni::objects::{JByteArray, JClass, JObject, JObjectArray, JString, JValue};
use jni::refs::Global;
use jni::{jni_mangle, jni_sig, jni_str, Env, EnvUnowned, JavaVM};
use rustls::client::danger::{HandshakeSignatureValid, ServerCertVerified, ServerCertVerifier};
use rustls::client::verify_server_name;
use rustls::crypto::{verify_tls12_signature, verify_tls13_signature, CryptoProvider};
use rustls::pki_types::{CertificateDer, ServerName, UnixTime};
use rustls::server::ParsedCertificate;
use rustls::{CertificateError, DigitallySignedStruct, Error, SignatureScheme};
use tauri::{AppHandle, Manager};

use crate::shield::Shield;

static APP: OnceLock<AppHandle> = OnceLock::new();
static CERTIFICATES: OnceLock<(JavaVM, Global<JClass<'static>>)> = OnceLock::new();

pub fn install(app: &AppHandle) {
    let _ = APP.set(app.clone());
}

fn text(env: &Env, value: &JString) -> String {
    value.try_to_string(env).unwrap_or_default()
}

fn kinds_of(url: &str, accept: &str) -> &'static [&'static str] {
    let path = url.split(['?', '#']).next().unwrap_or_default();
    let name = path.rsplit('/').next().unwrap_or_default();
    let extension = name.rsplit_once('.').map(|(_, extension)| extension.to_ascii_lowercase()).unwrap_or_default();
    match extension.as_str() {
        "js" | "mjs" => &["script"],
        "css" => &["stylesheet"],
        "png" | "jpg" | "jpeg" | "gif" | "webp" | "svg" | "ico" | "avif" | "bmp" => &["image"],
        "woff" | "woff2" | "ttf" | "otf" | "eot" => &["font"],
        "mp4" | "webm" | "mp3" | "m4a" | "ogg" | "wav" | "m3u8" => &["media"],
        _ if accept.starts_with("text/css") => &["stylesheet"],
        _ if accept.starts_with("image/") => &["image"],
        _ if accept.contains("text/html") => &["subdocument"],
        _ => &["script", "xmlhttprequest", "other"],
    }
}

#[jni_mangle("com.jahirtrap.cconnect.Certificates")]
pub fn register<'local>(mut env: EnvUnowned<'local>, class: JClass<'local>) {
    env.with_env(|env| -> Result<()> {
        let _ = CERTIFICATES.set((env.get_java_vm()?, env.new_global_ref(class)?));
        Ok(())
    })
    .resolve::<LogErrorAndDefault>()
}

fn trusted(chain: &[&[u8]], host: &str) -> bool {
    let Some((vm, class)) = CERTIFICATES.get() else {
        return false;
    };
    vm.attach_current_thread(|env| -> Result<bool> {
        let certificates = JObjectArray::<JByteArray>::new(env, chain.len(), &JByteArray::null())?;
        for (index, certificate) in chain.iter().enumerate() {
            let certificate = env.byte_array_from_slice(certificate)?;
            certificates.set_element(env, index, certificate)?;
        }
        let host = env.new_string(host)?;
        env.call_static_method(
            class,
            jni_str!("trusted"),
            jni_sig!((byte[][], JString) -> jboolean),
            &[JValue::from(&JObject::from(certificates)), JValue::from(&host)],
        )?
        .z()
    })
    .unwrap_or(false)
}

#[derive(Debug)]
pub struct SystemVerifier(Arc<CryptoProvider>);

impl SystemVerifier {
    pub fn new(provider: Arc<CryptoProvider>) -> Self {
        Self(provider)
    }
}

impl ServerCertVerifier for SystemVerifier {
    fn verify_server_cert(
        &self,
        end_entity: &CertificateDer<'_>,
        intermediates: &[CertificateDer<'_>],
        server_name: &ServerName<'_>,
        _: &[u8],
        _: UnixTime,
    ) -> std::result::Result<ServerCertVerified, Error> {
        let chain: Vec<&[u8]> = iter::once(end_entity).chain(intermediates).map(|certificate| certificate.as_ref()).collect();
        if !trusted(&chain, &server_name.to_str()) {
            return Err(CertificateError::UnknownIssuer.into());
        }
        verify_server_name(&ParsedCertificate::try_from(end_entity)?, server_name)?;
        Ok(ServerCertVerified::assertion())
    }

    fn verify_tls12_signature(
        &self,
        message: &[u8],
        certificate: &CertificateDer<'_>,
        signed: &DigitallySignedStruct,
    ) -> std::result::Result<HandshakeSignatureValid, Error> {
        verify_tls12_signature(message, certificate, signed, &self.0.signature_verification_algorithms)
    }

    fn verify_tls13_signature(
        &self,
        message: &[u8],
        certificate: &CertificateDer<'_>,
        signed: &DigitallySignedStruct,
    ) -> std::result::Result<HandshakeSignatureValid, Error> {
        verify_tls13_signature(message, certificate, signed, &self.0.signature_verification_algorithms)
    }

    fn supported_verify_schemes(&self) -> Vec<SignatureScheme> {
        self.0.signature_verification_algorithms.supported_schemes()
    }
}

#[jni_mangle("com.jahirtrap.cconnect.BrowserNative")]
pub fn blocks<'local>(
    mut env: EnvUnowned<'local>,
    _: JClass<'local>,
    url: JString<'local>,
    source: JString<'local>,
    accept: JString<'local>,
) -> bool {
    env.with_env(|env| -> Result<bool> {
        let Some(app) = APP.get() else {
            return Ok(false);
        };
        let (url, source, accept) = (text(env, &url), text(env, &source), text(env, &accept));
        Ok(app.state::<Shield>().blocks(&url, &source, kinds_of(&url, &accept)))
    })
    .resolve::<LogErrorAndDefault>()
}

#[jni_mangle("com.jahirtrap.cconnect.BrowserNative")]
pub fn hiding<'local>(
    mut env: EnvUnowned<'local>,
    _: JClass<'local>,
    url: JString<'local>,
) -> JString<'local> {
    env.with_env(|env| {
        let url = text(env, &url);
        let script = APP.get().and_then(|app| app.state::<Shield>().hiding(&url)).unwrap_or_default();
        env.new_string(script)
    })
    .resolve::<LogErrorAndDefault>()
}

#[jni_mangle("com.jahirtrap.cconnect.BrowserNative")]
pub fn page_script<'local>(
    mut env: EnvUnowned<'local>,
    _: JClass<'local>,
) -> JString<'local> {
    env.with_env(|env| env.new_string(crate::PAGE_SCRIPT)).resolve::<LogErrorAndDefault>()
}