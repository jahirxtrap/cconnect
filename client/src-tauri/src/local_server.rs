use std::collections::{HashMap, VecDeque};
use std::ffi::OsStr;
use std::mem::{DropGuard, take};
use std::path::{Path, PathBuf};
use std::pin::pin;
use std::process::Stdio;
use std::sync::{Arc, LazyLock, Mutex};
use std::time::Duration;

use notify::{RecommendedWatcher, RecursiveMode, Watcher};
use reqwest::Method;
use serde::de::DeserializeOwned;
use serde::{Deserialize, Serialize};
use tauri::async_runtime::JoinHandle;
use tauri::{AppHandle, Emitter, Manager, State};
use tokio::io::{AsyncBufReadExt, AsyncRead, BufReader};
use tokio::net::TcpStream;
use tokio::process::{Child, ChildStdin, Command};
use tokio::sync::{Notify, mpsc, oneshot};
use tokio::time::{sleep, timeout};

use crate::loopback::LOOPBACK;
use crate::network;

const PROBE_LIMIT: Duration = Duration::from_millis(400);
const ANSWER_LIMIT: Duration = Duration::from_millis(2500);
const PORT_LIMIT: Duration = Duration::from_secs(30);
const PORT_RETRY: Duration = Duration::from_millis(500);
const LEAVE_LIMIT: Duration = Duration::from_secs(10);
const DRAIN_LIMIT: Duration = Duration::from_secs(1);
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;
const LINES_HELD: usize = 64;
const TAIL_LINES: usize = 12;
const STATUS_EVENT: &str = "local-server://status";
const DEFAULT_PORT: u16 = 8723;
const RUNTIME_FILE: &str = "data/state/.runtime";
const STATE_RUNTIME: &str = "state/.runtime";
const NATIVE_SOURCE: &str = "native";
const LOCAL_MODE: &str = "local";
const TAILNET_MODE: &str = "tailnet";
const CADDY_MODE: &str = "caddy";
const COMMAND_NAME: &str = if cfg!(windows) { "cconnect.exe" } else { "cconnect" };
const ENV_FILE: &str = ".env";
const PORT_KEY: &str = "PORT";
const PID_KEY: &str = "PID";
const TOKEN_KEY: &str = "PUBLIC_ACCESS_TOKEN";
const SECURITY_KEY_KEY: &str = "SECURITY_KEY";
const LIFELINE_VAR: &str = "CCONNECT_LIFELINE";
const HEALTH_PATH: &str = "/api/health";
const STOP_PATH: &str = "/api/system/stop";
const RESTART_PATH: &str = "/api/system/restart";

#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct LocalServerConfig {
    dir: String,
    source: String,
    command_path: String,
    python: String,
    python_path: String,
    mode: String,
    public_host: String,
}

impl LocalServerConfig {
    fn native(&self) -> bool {
        self.source == NATIVE_SOURCE
    }

    fn gated(&self) -> bool {
        self.mode != LOCAL_MODE && self.mode != TAILNET_MODE
    }
}

#[derive(Debug, Clone, Deserialize)]
struct NativeStatus {
    data: PathBuf,
    env: PathBuf,
}

#[derive(Deserialize)]
struct Answer {
    data: Health,
}

#[derive(Deserialize)]
struct Health {
    exposure: Exposure,
}

#[derive(Deserialize)]
struct Exposure {
    gated: bool,
    public_url: Option<String>,
}

static NATIVE_STATUS: LazyLock<Mutex<HashMap<PathBuf, NativeStatus>>> = LazyLock::new(Mutex::default);

#[derive(Debug, Clone, Default, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct LocalServerInfo {
    managed: bool,
    ready: bool,
    port: u16,
    error: Option<String>,
    error_detail: Option<String>,
    public_url: Option<String>,
    token: Option<String>,
    security_key: Option<String>,
}

impl LocalServerInfo {
    fn at(port: u16) -> Self {
        Self { port, ..Self::default() }
    }
}

#[derive(Default)]
pub struct LocalServerState {
    inner: Mutex<Inner>,
    runtime: Mutex<Option<RuntimeWatch>>,
}

#[derive(Default)]
struct Inner {
    running: Option<Running>,
    info: LocalServerInfo,
    starting: bool,
}

struct Running {
    leave: oneshot::Sender<()>,
    left: oneshot::Receiver<()>,
}

struct RuntimeWatch {
    folder: PathBuf,
    config: LocalServerConfig,
    announcing: JoinHandle<()>,
    _watcher: RecommendedWatcher,
}

impl Drop for RuntimeWatch {
    fn drop(&mut self) {
        self.announcing.abort();
    }
}

impl LocalServerState {
    fn show(&self, app: &AppHandle, info: LocalServerInfo) -> LocalServerInfo {
        self.inner.lock().unwrap().info = info.clone();
        let _ = app.emit(STATUS_EVENT, &info);
        info
    }

    fn refuse(&self, app: &AppHandle, port: u16, error: &str) -> LocalServerInfo {
        self.show(app, LocalServerInfo { error: Some(error.into()), ..LocalServerInfo::at(port) })
    }
}

fn quiet(program: impl AsRef<OsStr>) -> Command {
    let mut command = Command::new(program);
    command.stdin(Stdio::null());
    #[cfg(windows)]
    command.creation_flags(CREATE_NO_WINDOW);
    command
}

async fn port_open(port: u16) -> bool {
    timeout(PROBE_LIMIT, TcpStream::connect((LOOPBACK, port))).await.is_ok_and(|found| found.is_ok())
}

async fn wait_port(port: u16, open: bool, limit: Duration) {
    let _ = timeout(limit, async {
        while port_open(port).await != open {
            sleep(PORT_RETRY).await;
        }
    })
    .await;
}

fn read_pairs(path: &Path) -> HashMap<String, String> {
    let text = std::fs::read_to_string(path).unwrap_or_default();
    text.lines()
        .map(str::trim)
        .filter(|line| !line.starts_with('#'))
        .filter_map(|line| line.split_once('='))
        .map(|(key, value)| (key.trim().to_string(), value.trim().trim_matches('"').to_string()))
        .collect()
}

fn resolve_command(config: &LocalServerConfig) -> Option<PathBuf> {
    let chosen = config.command_path.trim();
    if !chosen.is_empty() {
        return Some(PathBuf::from(chosen)).filter(|path| path.is_file());
    }
    let installed = std::env::home_dir().map(|home| home.join(".local/bin").join(COMMAND_NAME)).filter(|path| path.is_file());
    Some(installed.unwrap_or_else(|| COMMAND_NAME.into()))
}

async fn native_status(command: &Path) -> Option<NativeStatus> {
    if let Some(known) = NATIVE_STATUS.lock().unwrap().get(command) {
        return Some(known.clone());
    }
    let printed = quiet(command).args(["status", "--json"]).output().await.ok()?;
    let status: NativeStatus = printed_json(&printed.stdout)?;
    NATIVE_STATUS.lock().unwrap().insert(command.to_path_buf(), status.clone());
    Some(status)
}

fn printed_json<T: DeserializeOwned>(stdout: &[u8]) -> Option<T> {
    let printed = String::from_utf8_lossy(stdout);
    let line = printed.lines().rev().find(|line| line.trim_start().starts_with('{'))?;
    serde_json::from_str(line).ok()
}

async fn run_upgrade(command: &Path) -> Result<String, String> {
    let output = quiet(command).arg("update").output().await.map_err(|_| "launch_failed")?;
    let printed = String::from_utf8_lossy(&output.stdout).trim().to_string();
    let failed = String::from_utf8_lossy(&output.stderr).trim().to_string();
    if output.status.success() {
        Ok(printed)
    } else {
        Err(if failed.is_empty() { printed } else { failed })
    }
}

async fn data_paths(config: &LocalServerConfig) -> Option<(PathBuf, PathBuf)> {
    if config.native() {
        let status = native_status(&resolve_command(config)?).await?;
        return Some((status.data.join(STATE_RUNTIME), status.env));
    }
    let dir = Path::new(&config.dir);
    Some((dir.join(RUNTIME_FILE), dir.join(ENV_FILE)))
}

async fn resolve_port(config: &LocalServerConfig) -> u16 {
    let Some((runtime, environment)) = data_paths(config).await else {
        return DEFAULT_PORT;
    };
    [runtime, environment]
        .iter()
        .find_map(|path| read_pairs(path).get(PORT_KEY)?.parse().ok())
        .unwrap_or(DEFAULT_PORT)
}

async fn env_secret(config: &LocalServerConfig, key: &str) -> Option<String> {
    let (_, environment) = data_paths(config).await?;
    read_pairs(&environment).remove(key).filter(|value| !value.is_empty())
}

async fn recorded_pid(config: &LocalServerConfig) -> Option<u32> {
    let (runtime, _) = data_paths(config).await?;
    read_pairs(&runtime).get(PID_KEY)?.parse().ok()
}

async fn ask(method: Method, port: u16, path: &str, token: Option<String>) -> reqwest::Result<reqwest::Response> {
    let mut request = network::direct().request(method, format!("http://{LOOPBACK}:{port}{path}")).timeout(ANSWER_LIMIT);
    if let Some(token) = token {
        request = request.bearer_auth(token);
    }
    request.send().await?.error_for_status()
}

async fn running_exposure(port: u16) -> Option<Exposure> {
    let answer = ask(Method::GET, port, HEALTH_PATH, None).await.ok()?;
    Some(answer.json::<Answer>().await.ok()?.data.exposure)
}

async fn matching_exposure(config: &LocalServerConfig, port: u16) -> Option<Exposure> {
    running_exposure(port).await.filter(|exposure| exposure.gated == config.gated())
}

async fn order(config: &LocalServerConfig, port: u16, path: &str) -> bool {
    ask(Method::POST, port, path, env_secret(config, TOKEN_KEY).await).await.is_ok()
}

async fn sync_credentials(config: &LocalServerConfig, info: &mut LocalServerInfo, exposure: Option<Exposure>) {
    let gated = exposure.as_ref().is_some_and(|exposure| exposure.gated);
    info.public_url = match exposure {
        Some(Exposure { public_url: Some(url), .. }) => Some(url.trim_end_matches('/').to_string()),
        Some(_) => info.public_url.take(),
        None => None,
    };
    if !gated {
        info.token = None;
        info.security_key = None;
        return;
    }
    if info.token.is_none() {
        info.token = env_secret(config, TOKEN_KEY).await;
    }
    if info.security_key.is_none() {
        info.security_key = env_secret(config, SECURITY_KEY_KEY).await;
    }
}

fn venv_python(dir: &Path) -> Option<PathBuf> {
    std::fs::read_dir(dir).ok()?.flatten().find_map(|entry| {
        ["Scripts/python.exe", "bin/python", "bin/python3"]
            .iter()
            .map(|candidate| entry.path().join(candidate))
            .find(|path| path.is_file())
    })
}

fn resolve_python(config: &LocalServerConfig) -> Option<PathBuf> {
    let system = || PathBuf::from(if cfg!(windows) { "python" } else { "python3" });
    match config.python.as_str() {
        "custom" => Some(PathBuf::from(&config.python_path)).filter(|path| path.is_file()),
        "auto" => Some(venv_python(Path::new(&config.dir)).unwrap_or_else(system)),
        _ => Some(system()),
    }
}

fn parse_line(line: &str, info: &mut LocalServerInfo) {
    if line.contains("Public URL")
        && let Some(start) = line.find("http")
        && let Some(url) = line[start..].split_whitespace().next()
    {
        info.public_url = Some(url.trim_end_matches('/').to_string());
    }
    if line.contains("Token") && let Some(token) = secret_in(line) {
        info.token = Some(token);
    }
    if line.contains("Security key") && let Some(key) = secret_in(line) {
        info.security_key = Some(key);
    }
}

fn secret_in(line: &str) -> Option<String> {
    let (_, rest) = line.split_once(':')?;
    let value = rest.split("[Auto]").next().unwrap_or(rest).trim();
    (!value.is_empty()).then(|| value.to_string())
}

async fn follow_runtime(app: &AppHandle, state: &LocalServerState, config: &LocalServerConfig) {
    let Some((runtime, _)) = data_paths(config).await else {
        return;
    };
    let (Some(folder), Some(name)) = (runtime.parent(), runtime.file_name().map(OsStr::to_os_string)) else {
        return;
    };
    let mut watch = state.runtime.lock().unwrap();
    if let Some(current) = watch.as_mut().filter(|current| current.folder == folder) {
        current.config = config.clone();
        return;
    }
    *watch = None;
    let changed = Arc::new(Notify::new());
    let told = changed.clone();
    let Ok(mut watcher) = notify::recommended_watcher(move |event: notify::Result<notify::Event>| {
        let touched = |event: notify::Event| !event.kind.is_access() && event.paths.iter().any(|path| path.file_name() == Some(&*name));
        if event.is_ok_and(touched) {
            told.notify_one();
        }
    }) else {
        return;
    };
    if watcher.watch(folder, RecursiveMode::NonRecursive).is_err() {
        return;
    }
    let handle = app.clone();
    let announcing = tauri::async_runtime::spawn(async move {
        loop {
            changed.notified().await;
            announce(&handle).await;
        }
    });
    *watch = Some(RuntimeWatch { folder: folder.to_path_buf(), config: config.clone(), announcing, _watcher: watcher });
}

async fn announce(app: &AppHandle) {
    let state = app.state::<LocalServerState>();
    let Some(config) = state.runtime.lock().unwrap().as_ref().map(|watch| watch.config.clone()) else {
        return;
    };
    if data_paths(&config).await.is_some_and(|(runtime, _)| runtime.exists()) {
        wait_port(resolve_port(&config).await, true, PORT_LIMIT).await;
    }
    let _ = app.emit(STATUS_EVENT, status_of(&state, &config).await);
}

async fn status_of(state: &LocalServerState, config: &LocalServerConfig) -> LocalServerInfo {
    let port = resolve_port(config).await;
    let open = port_open(port).await;
    let mut info = {
        let mut inner = state.inner.lock().unwrap();
        inner.info.managed = inner.running.is_some();
        if open && inner.info.ready && inner.info.port == port {
            return inner.info.clone();
        }
        inner.info.ready = false;
        inner.info.clone()
    };
    let exposure = if open { running_exposure(port).await } else { None };
    let usable = exposure.as_ref().map(|exposure| exposure.gated == config.gated());
    info.ready = usable == Some(true);
    info.port = port;
    if info.ready {
        info.error = None;
        info.error_detail = None;
    } else if usable == Some(false) {
        info.error = Some("mode_mismatch".into());
    } else if open && !info.managed {
        info.error = Some("port_busy".into());
    }
    let ready = info.ready;
    sync_credentials(config, &mut info, exposure.filter(|_| ready)).await;
    let mut inner = state.inner.lock().unwrap();
    if !inner.info.ready || inner.info.port != port {
        info.managed = inner.running.is_some();
        inner.info = info;
    }
    inner.info.clone()
}

fn launch(config: &LocalServerConfig, launcher: PathBuf) -> std::io::Result<Child> {
    let mut command = quiet(launcher);
    if !config.native() {
        command.arg("run.py").current_dir(&config.dir);
    }
    if config.mode != LOCAL_MODE {
        command.arg("--expose").arg(&config.mode);
        if config.mode == CADDY_MODE && !config.public_host.trim().is_empty() {
            command.arg("--public-host").arg(config.public_host.trim());
        }
    }
    command
        .envs([("PYTHONUNBUFFERED", "1"), ("PYTHONIOENCODING", "utf-8"), (LIFELINE_VAR, "1")])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
}

async fn start(app: &AppHandle, state: &LocalServerState, config: &LocalServerConfig) -> LocalServerInfo {
    {
        let mut inner = state.inner.lock().unwrap();
        if inner.running.is_some() || inner.starting {
            return inner.info.clone();
        }
        inner.starting = true;
    }
    let _starting = DropGuard::new(state, |state| state.inner.lock().unwrap().starting = false);

    let port = resolve_port(config).await;
    if !config.native() && (config.dir.trim().is_empty() || !Path::new(&config.dir).is_dir()) {
        return state.refuse(app, port, "bad_dir");
    }
    if port_open(port).await {
        return match running_exposure(port).await {
            Some(exposure) if exposure.gated == config.gated() => {
                let mut info = LocalServerInfo { ready: true, ..LocalServerInfo::at(port) };
                sync_credentials(config, &mut info, Some(exposure)).await;
                state.show(app, info)
            }
            Some(_) => state.refuse(app, port, "mode_mismatch"),
            None => state.refuse(app, port, "port_busy"),
        };
    }

    let launcher = if config.native() {
        let command = resolve_command(config);
        match &command {
            Some(found) if native_status(found).await.is_some() => command,
            _ => return state.refuse(app, port, "no_command"),
        }
    } else {
        resolve_python(config)
    };
    let Some(launcher) = launcher else {
        return state.refuse(app, port, "no_python");
    };
    let Ok(child) = launch(config, launcher) else {
        return state.refuse(app, port, "launch_failed");
    };
    let ((leave, leaving), (gone, left)) = (oneshot::channel(), oneshot::channel());
    state.inner.lock().unwrap().running = Some(Running { leave, left });
    let info = state.show(app, LocalServerInfo { managed: true, ..LocalServerInfo::at(port) });
    tauri::async_runtime::spawn(attend(app.clone(), config.clone(), port, child, leaving, gone));
    info
}

fn lines_of(child: &mut Child) -> mpsc::Receiver<String> {
    async fn forward(stream: Option<impl AsyncRead + Unpin>, lines: mpsc::Sender<String>) {
        let Some(stream) = stream else {
            return;
        };
        let mut reader = BufReader::new(stream);
        let mut line = Vec::new();
        while reader.read_until(b'\n', &mut line).await.is_ok_and(|read| read > 0) {
            if lines.send(String::from_utf8_lossy_owned(take(&mut line))).await.is_err() {
                return;
            }
        }
    }

    let (sender, lines) = mpsc::channel(LINES_HELD);
    tauri::async_runtime::spawn(forward(child.stdout.take(), sender.clone()));
    tauri::async_runtime::spawn(forward(child.stderr.take(), sender));
    lines
}

fn keep_tail(tail: &mut VecDeque<String>, line: &str) {
    if tail.len() == TAIL_LINES {
        tail.pop_front();
    }
    tail.push_back(line.trim_end().to_string());
}

async fn attend(
    app: AppHandle,
    config: LocalServerConfig,
    port: u16,
    mut child: Child,
    mut leaving: oneshot::Receiver<()>,
    _gone: oneshot::Sender<()>,
) {
    let state = app.state::<LocalServerState>();
    let lifeline = child.stdin.take();
    let mut lines = lines_of(&mut child);
    let mut tail = VecDeque::with_capacity(TAIL_LINES);
    let printed = Notify::new();
    let mut answering = pin!(async {
        loop {
            let _ = timeout(PORT_RETRY, printed.notified()).await;
            if let Some(exposure) = matching_exposure(&config, port).await {
                return exposure;
            }
        }
    });
    let mut ready = false;
    let mut info = LocalServerInfo { managed: true, ..LocalServerInfo::at(port) };
    loop {
        tokio::select! {
            _ = &mut leaving => return end(child, lifeline).await,
            exposure = &mut answering, if !ready => {
                ready = true;
                info.ready = true;
                sync_credentials(&config, &mut info, Some(exposure)).await;
                state.show(&app, info.clone());
            }
            Some(line) = lines.recv() => {
                keep_tail(&mut tail, &line);
                if ready {
                    continue;
                }
                printed.notify_one();
                let before = info.clone();
                parse_line(&line, &mut info);
                if info != before {
                    state.show(&app, info.clone());
                }
            }
            _ = child.wait() => break,
        }
    }
    let _ = timeout(DRAIN_LIMIT, async {
        while let Some(line) = lines.recv().await {
            keep_tail(&mut tail, &line);
        }
    })
    .await;
    let detail = tail.make_contiguous().join("\n");
    if state.inner.lock().unwrap().running.take().is_some() {
        let error_detail = Some(detail).filter(|text| !text.trim().is_empty());
        state.show(&app, LocalServerInfo { error: Some("crashed".into()), error_detail, ..LocalServerInfo::at(port) });
    }
}

async fn end(mut child: Child, lifeline: Option<ChildStdin>) {
    drop(lifeline);
    if timeout(LEAVE_LIMIT, child.wait()).await.is_ok() {
        return;
    }
    if let Some(pid) = child.id() {
        end_tree(pid).await;
    }
    let _ = child.kill().await;
}

async fn end_tree(pid: u32) {
    let pid = pid.to_string();
    if cfg!(windows) {
        let _ = quiet("taskkill").args(["/PID", &pid, "/T", "/F"]).status().await;
    } else {
        let _ = quiet("pkill").args(["-TERM", "-P", &pid]).status().await;
        let _ = quiet("kill").args(["-TERM", &pid]).status().await;
    }
}

async fn leave(state: &LocalServerState) -> bool {
    let Some(Running { leave, left }) = state.inner.lock().unwrap().running.take() else {
        return false;
    };
    let _ = leave.send(());
    let _ = left.await;
    true
}

pub fn shutdown(state: &LocalServerState) {
    tauri::async_runtime::block_on(leave(state));
}

async fn stop(app: &AppHandle, state: &LocalServerState, config: &LocalServerConfig) -> LocalServerInfo {
    let port = resolve_port(config).await;
    if !leave(state).await {
        if !order(config, port, STOP_PATH).await && let Some(pid) = recorded_pid(config).await {
            end_tree(pid).await;
        }
        wait_port(port, false, LEAVE_LIMIT).await;
    }
    state.show(app, LocalServerInfo::at(port))
}

#[tauri::command]
pub async fn local_server_status(
    app: AppHandle,
    state: State<'_, LocalServerState>,
    config: LocalServerConfig,
) -> Result<LocalServerInfo, String> {
    follow_runtime(&app, &state, &config).await;
    Ok(status_of(&state, &config).await)
}

#[tauri::command]
pub async fn local_server_start(
    app: AppHandle,
    state: State<'_, LocalServerState>,
    config: LocalServerConfig,
) -> Result<LocalServerInfo, String> {
    Ok(start(&app, &state, &config).await)
}

#[tauri::command]
pub async fn local_server_stop(
    app: AppHandle,
    state: State<'_, LocalServerState>,
    config: LocalServerConfig,
) -> Result<LocalServerInfo, String> {
    Ok(stop(&app, &state, &config).await)
}

#[tauri::command]
pub async fn local_server_update(
    app: AppHandle,
    state: State<'_, LocalServerState>,
    config: LocalServerConfig,
) -> Result<String, String> {
    if !config.native() {
        return Err("not_native".into());
    }
    let command = resolve_command(&config).ok_or("no_command")?;
    let managed = state.inner.lock().unwrap().running.is_some();
    if managed {
        stop(&app, &state, &config).await;
    }
    let outcome = run_upgrade(&command).await;
    NATIVE_STATUS.lock().unwrap().remove(&command);
    if managed {
        start(&app, &state, &config).await;
    }
    outcome
}

#[tauri::command]
pub async fn local_server_restart(
    app: AppHandle,
    state: State<'_, LocalServerState>,
    config: LocalServerConfig,
) -> Result<LocalServerInfo, String> {
    if state.inner.lock().unwrap().running.is_some() {
        stop(&app, &state, &config).await;
        return Ok(start(&app, &state, &config).await);
    }
    let port = resolve_port(&config).await;
    if !order(&config, port, RESTART_PATH).await {
        return Ok(state.inner.lock().unwrap().info.clone());
    }
    wait_port(port, false, LEAVE_LIMIT).await;
    wait_port(port, true, PORT_LIMIT).await;
    let exposure = matching_exposure(&config, port).await;
    let mut info = LocalServerInfo { ready: exposure.is_some(), ..LocalServerInfo::at(port) };
    sync_credentials(&config, &mut info, exposure).await;
    Ok(state.show(&app, info))
}
