use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use base64::Engine;
use russh::client::{self, Config, Handle, Handler, Session as ClientSession};
use russh::keys::ssh_key::{HashAlg, PublicKey};
use russh::keys::known_hosts::{known_host_keys_path, learn_known_hosts_path};
use russh::keys::PublicKeyOrCertificate;
use russh::{kex, ChannelMsg, Disconnect, Names};
use serde::Deserialize;
use tauri::{AppHandle, Emitter, Manager, State};
use tokio::sync::mpsc::{unbounded_channel, UnboundedSender};
use tokio::sync::Mutex;

const TERM: &str = "xterm-256color";
const KEEPALIVE_SECS: u64 = 15;
const FALLBACK_KEX: [kex::Name; 4] =
    [kex::ECDH_SHA2_NISTP256, kex::ECDH_SHA2_NISTP384, kex::ECDH_SHA2_NISTP521, kex::DH_G16_SHA512];
const KNOWN_HOSTS: &str = "known_hosts";
const DEFAULT_PORT: u16 = 22;
const KEY_CHANGED: &str = "hostkey_changed:";
const PROBE_COMMAND: &str =
    "sh -c 'uname -s 2>/dev/null; cat /etc/os-release /etc/lsb-release /etc/system-release 2>/dev/null'";
const WINDOWS: &str = "windows";
const LINUX: &str = "linux";
const OS_ID_MAX: usize = 32;

fn os_id(name: &str) -> bool {
    name.len() <= OS_ID_MAX
        && name
            .chars()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || matches!(c, '.' | '_' | '-'))
}

fn os_of_banner(banner: &str) -> Option<String> {
    banner.to_lowercase().contains(WINDOWS).then(|| WINDOWS.to_string())
}

async fn probe_os(handle: &Handle<Client>) -> Option<String> {
    let mut channel = handle.channel_open_session().await.ok()?;
    channel.exec(true, PROBE_COMMAND).await.ok()?;
    let mut raw = Vec::new();
    while let Some(message) = channel.wait().await {
        match message {
            ChannelMsg::Data { ref data } => raw.extend_from_slice(data),
            ChannelMsg::Eof | ChannelMsg::Close => break,
            _ => {}
        }
    }
    os_of(&String::from_utf8_lossy(&raw))
}

fn os_of(text: &str) -> Option<String> {
    if text.trim().is_empty() {
        return Some(WINDOWS.into());
    }
    let upper = text.to_uppercase();
    if upper.contains("DARWIN") {
        return Some("macos".into());
    }
    if upper.contains("MINGW") || upper.contains("MSYS") || upper.contains("CYGWIN") {
        return Some(WINDOWS.into());
    }
    for line in text.lines() {
        let trimmed = line.trim();
        for prefix in ["ID=", "DISTRIB_ID="] {
            if let Some(value) = trimmed.strip_prefix(prefix) {
                let name = value.trim_matches('"').trim().to_lowercase();
                if !name.is_empty() {
                    return Some(if os_id(&name) { name } else { LINUX.into() });
                }
            }
        }
    }
    upper.contains("LINUX").then(|| LINUX.to_string())
}

#[derive(Debug, Deserialize)]
pub struct SshProfile {
    pub host: String,
    pub port: u16,
    pub user: String,
    pub password: String,
}

enum Command {
    Data(Vec<u8>),
    Resize(u32, u32),
}

struct Session {
    handle: Handle<Client>,
    outgoing: UnboundedSender<Command>,
}

#[derive(Default)]
pub struct SshState {
    sessions: Mutex<HashMap<String, Session>>,
}

struct Client {
    known_hosts: PathBuf,
    host: String,
    port: u16,
    trusted: Option<String>,
    changed: Arc<std::sync::Mutex<Option<String>>>,
    banner: Arc<std::sync::Mutex<String>>,
}

impl Handler for Client {
    type Error = russh::Error;

    async fn kex_done(
        &mut self,
        _shared_secret: Option<&[u8]>,
        _names: &Names,
        session: &mut ClientSession,
    ) -> Result<(), Self::Error> {
        *self.banner.lock().unwrap() = String::from_utf8_lossy(session.remote_sshid()).into_owned();
        Ok(())
    }

    async fn check_server_key(&mut self, offered: &PublicKeyOrCertificate) -> Result<bool, Self::Error> {
        let key: PublicKey = offered.public_key();
        let recorded = known_host_keys_path(&self.host, self.port, &self.known_hosts).unwrap_or_default();
        if recorded.iter().any(|(_, known)| *known == key) {
            return Ok(true);
        }
        let fingerprint = key.fingerprint(HashAlg::Sha256).to_string();
        let accepted = self.trusted.as_ref() == Some(&fingerprint);
        if accepted {
            forget_host(&self.known_hosts, &self.host, self.port)?;
        }
        if accepted || recorded.is_empty() {
            let _ = learn_known_hosts_path(&self.host, self.port, &key, &self.known_hosts);
            return Ok(true);
        }
        *self.changed.lock().unwrap() = Some(fingerprint);
        Ok(false)
    }
}

fn known_hosts_file(app: &AppHandle) -> Result<PathBuf, String> {
    app.path()
        .app_data_dir()
        .map(|directory| directory.join(KNOWN_HOSTS))
        .map_err(|error| error.to_string())
}

fn host_entry(host: &str, port: u16) -> String {
    if port == DEFAULT_PORT {
        host.to_string()
    } else {
        format!("[{host}]:{port}")
    }
}

fn forget_host(known_hosts: &Path, host: &str, port: u16) -> std::io::Result<()> {
    let listed = std::fs::read_to_string(known_hosts)?;
    let entry = host_entry(host, port);
    let kept: String = listed
        .lines()
        .filter(|line| {
            !line
                .split(' ')
                .next()
                .is_some_and(|hosts| hosts.split(',').any(|name| name == entry))
        })
        .map(|line| format!("{line}\n"))
        .collect();
    std::fs::write(known_hosts, kept)
}

fn data_event(id: &str) -> String {
    format!("ssh://data/{id}")
}

fn closed_event(id: &str) -> String {
    format!("ssh://closed/{id}")
}

fn config() -> Config {
    let mut config = Config::default();
    config.keepalive_interval = Some(std::time::Duration::from_secs(KEEPALIVE_SECS));
    config.preferred.kex.to_mut().extend(FALLBACK_KEX);
    config
}

async fn open(app: &AppHandle, profile: &SshProfile, trusted: Option<&str>) -> Result<(Handle<Client>, String), String> {
    let changed = Arc::new(std::sync::Mutex::new(None));
    let banner = Arc::new(std::sync::Mutex::new(String::new()));
    let client = Client {
        known_hosts: known_hosts_file(app)?,
        host: profile.host.clone(),
        port: profile.port,
        trusted: trusted.map(str::to_owned),
        changed: changed.clone(),
        banner: banner.clone(),
    };
    let mut handle = client::connect(Arc::new(config()), (profile.host.as_str(), profile.port), client)
        .await
        .map_err(|error| match changed.lock().unwrap().take() {
            Some(fingerprint) => format!("{KEY_CHANGED}{fingerprint}"),
            None => error.to_string(),
        })?;

    let authenticated = handle
        .authenticate_password(&profile.user, &profile.password)
        .await
        .map_err(|error| error.to_string())?;
    if !authenticated.success() {
        return Err("auth".into());
    }
    let banner = banner.lock().unwrap().clone();
    Ok((handle, banner))
}

#[tauri::command]
pub async fn ssh_connect(
    app: AppHandle,
    state: State<'_, SshState>,
    id: String,
    profile: SshProfile,
    trusted: Option<String>,
    cols: u32,
    rows: u32,
) -> Result<Option<String>, String> {
    let (mut handle, banner) = open(&app, &profile, trusted.as_deref()).await?;
    let detected_os = match os_of_banner(&banner) {
        Some(named) => Some(named),
        None => probe_os(&handle).await,
    };
    if handle.is_closed() {
        handle = open(&app, &profile, trusted.as_deref()).await?.0;
    }

    let mut channel = handle
        .channel_open_session()
        .await
        .map_err(|error| error.to_string())?;
    channel
        .request_pty(false, TERM, cols, rows, 0, 0, &[])
        .await
        .map_err(|error| error.to_string())?;
    channel
        .request_shell(true)
        .await
        .map_err(|error| error.to_string())?;

    let (outgoing, mut commands) = unbounded_channel::<Command>();
    let session_id = id.clone();

    tauri::async_runtime::spawn(async move {
        let encoder = base64::engine::general_purpose::STANDARD;
        loop {
            tokio::select! {
                message = channel.wait() => match message {
                    Some(ChannelMsg::Data { ref data })
                    | Some(ChannelMsg::ExtendedData { ref data, .. }) => {
                        let _ = app.emit(&data_event(&session_id), encoder.encode(&data[..]));
                    }
                    Some(ChannelMsg::Eof) | Some(ChannelMsg::Close) | None => break,
                    Some(_) => {}
                },
                command = commands.recv() => match command {
                    Some(Command::Data(bytes)) => {
                        if channel.data(bytes.as_slice()).await.is_err() {
                            break;
                        }
                    }
                    Some(Command::Resize(cols, rows)) => {
                        let _ = channel.window_change(cols, rows, 0, 0).await;
                    }
                    None => break,
                },
            }
        }
        let _ = app.emit(&closed_event(&session_id), ());
    });

    state
        .sessions
        .lock()
        .await
        .insert(id, Session { handle, outgoing });
    Ok(detected_os)
}

#[tauri::command]
pub async fn ssh_send(state: State<'_, SshState>, id: String, data: Vec<u8>) -> Result<(), String> {
    let sessions = state.sessions.lock().await;
    let session = sessions.get(&id).ok_or("unknown session")?;
    session
        .outgoing
        .send(Command::Data(data))
        .map_err(|error| error.to_string())
}

#[tauri::command]
pub async fn ssh_resize(
    state: State<'_, SshState>,
    id: String,
    cols: u32,
    rows: u32,
) -> Result<(), String> {
    let sessions = state.sessions.lock().await;
    let session = sessions.get(&id).ok_or("unknown session")?;
    session
        .outgoing
        .send(Command::Resize(cols, rows))
        .map_err(|error| error.to_string())
}

#[tauri::command]
pub async fn ssh_close(state: State<'_, SshState>, id: String) -> Result<(), String> {
    if let Some(session) = state.sessions.lock().await.remove(&id) {
        let _ = session
            .handle
            .disconnect(Disconnect::ByApplication, "", "")
            .await;
    }
    Ok(())
}
