use std::sync::Mutex;

use discord_rich_presence::activity::{Activity, Assets, Timestamps};
use discord_rich_presence::{DiscordIpc, DiscordIpcClient};
use serde::Deserialize;
use tauri::State;

const APP_ID: &str = "1546308287077548083";
const APP_IMAGE: &str = "app";

#[derive(Default)]
pub struct Presence {
    client: Mutex<Option<DiscordIpcClient>>,
}

#[derive(Deserialize)]
pub struct Lines {
    details: Option<String>,
    state: Option<String>,
    started_at: Option<i64>,
    small_image: Option<String>,
    small_text: Option<String>,
}

fn connect() -> Option<DiscordIpcClient> {
    let mut client = DiscordIpcClient::new(APP_ID);
    client.connect().ok()?;
    Some(client)
}

fn given(text: &Option<String>) -> Option<&str> {
    text.as_deref().filter(|text| !text.is_empty())
}

fn build(lines: &Lines) -> Activity<'_> {
    let mut assets = Assets::new().large_image(APP_IMAGE);
    if let Some(image) = given(&lines.small_image) {
        assets = assets.small_image(image);
    }
    if let Some(text) = given(&lines.small_text) {
        assets = assets.small_text(text);
    }
    let mut activity = Activity::new().assets(assets);
    if let Some(details) = given(&lines.details) {
        activity = activity.details(details);
    }
    if let Some(text) = given(&lines.state) {
        activity = activity.state(text);
    }
    if let Some(started) = lines.started_at {
        activity = activity.timestamps(Timestamps::new().start(started));
    }
    activity
}

pub fn clear(presence: &Presence) {
    if let Some(mut client) = presence.client.lock().unwrap().take() {
        let _ = client.clear_activity();
        let _ = client.close();
    }
}

#[tauri::command(async)]
pub fn presence_set(presence: State<'_, Presence>, lines: Lines) -> bool {
    let mut slot = presence.client.lock().unwrap();
    let Some(mut client) = slot.take().or_else(connect) else {
        return false;
    };
    if client.set_activity(build(&lines)).is_err() {
        let _ = client.close();
        return false;
    }
    *slot = Some(client);
    true
}

#[tauri::command(async)]
pub fn presence_clear(presence: State<'_, Presence>) {
    clear(&presence);
}
