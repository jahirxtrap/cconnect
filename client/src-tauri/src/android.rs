use std::sync::OnceLock;

use jni::errors::{LogErrorAndDefault, Result};
use jni::objects::{JClass, JString};
use jni::{Env, EnvUnowned};
use tauri::{AppHandle, Manager, Wry};

use crate::shield::Shield;

static APP: OnceLock<AppHandle<Wry>> = OnceLock::new();

pub fn install(app: &AppHandle<Wry>) {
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

#[no_mangle]
pub extern "system" fn Java_com_jahirtrap_cconnect_BrowserNative_blocks<'local>(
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

#[no_mangle]
pub extern "system" fn Java_com_jahirtrap_cconnect_BrowserNative_hiding<'local>(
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

#[no_mangle]
pub extern "system" fn Java_com_jahirtrap_cconnect_BrowserNative_pageScript<'local>(
    mut env: EnvUnowned<'local>,
    _: JClass<'local>,
) -> JString<'local> {
    env.with_env(|env| env.new_string(crate::PAGE_SCRIPT)).resolve::<LogErrorAndDefault>()
}