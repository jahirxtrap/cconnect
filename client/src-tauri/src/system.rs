#[cfg(windows)]
use std::os::windows::process::CommandExt;
use std::process::Command;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[cfg(target_os = "macos")]
const MAC_GRAPHITE: i64 = -1;
#[cfg(target_os = "macos")]
const MAC_MULTICOLOR: i64 = 4;
#[cfg(target_os = "macos")]
const MAC_ACCENTS: [&str; 8] = [
    "#ff5257", "#f7821b", "#ffc600", "#62ba46", "#0433ff", "#a550a7", "#f74f9e", "#8e8e93",
];

fn run(program: &str, args: &[&str]) -> Option<String> {
    let mut command = Command::new(program);
    command.args(args);
    #[cfg(windows)]
    command.creation_flags(CREATE_NO_WINDOW);
    let output = command.output().ok()?;
    if !output.status.success() {
        return None;
    }
    Some(String::from_utf8_lossy(&output.stdout).to_string())
}

#[cfg(windows)]
fn read_accent() -> Option<String> {
    let output = run(
        "reg",
        &[
            "query",
            r"HKCU\Software\Microsoft\Windows\DWM",
            "/v",
            "AccentColor",
        ],
    )?;
    let token = output.split_whitespace().find(|part| part.starts_with("0x"))?;
    let value = u32::from_str_radix(token.trim_start_matches("0x"), 16).ok()?;
    Some(format!(
        "#{:02x}{:02x}{:02x}",
        value & 0xFF,
        (value >> 8) & 0xFF,
        (value >> 16) & 0xFF
    ))
}

#[cfg(target_os = "macos")]
fn read_accent() -> Option<String> {
    let index = run("defaults", &["read", "-g", "AppleAccentColor"])
        .and_then(|raw| raw.trim().parse::<i64>().ok())
        .unwrap_or(MAC_MULTICOLOR);
    let slot = if index == MAC_GRAPHITE { MAC_ACCENTS.len() - 1 } else { usize::try_from(index).ok()? };
    MAC_ACCENTS.get(slot).map(|color| color.to_string())
}

#[cfg(all(not(windows), not(target_os = "macos")))]
fn read_accent() -> Option<String> {
    portal_accent().or_else(gnome_accent)
}

#[cfg(all(not(windows), not(target_os = "macos")))]
fn portal_accent() -> Option<String> {
    let raw = run(
        "busctl",
        &[
            "--user",
            "call",
            "org.freedesktop.portal.Desktop",
            "/org/freedesktop/portal/desktop",
            "org.freedesktop.portal.Settings",
            "ReadOne",
            "ss",
            "org.freedesktop.appearance",
            "accent-color",
        ],
    )?;
    let channels: Vec<f64> = raw.split_whitespace().filter_map(|part| part.parse().ok()).collect();
    match channels[..] {
        [red, green, blue] if [red, green, blue].iter().all(|channel| (0.0..=1.0).contains(channel)) => {
            let byte = |channel: f64| (channel * 255.0).round() as u8;
            Some(format!("#{:02x}{:02x}{:02x}", byte(red), byte(green), byte(blue)))
        }
        _ => None,
    }
}

#[cfg(all(not(windows), not(target_os = "macos")))]
fn gnome_accent() -> Option<String> {
    if !std::env::var("XDG_CURRENT_DESKTOP").is_ok_and(|desktop| desktop.to_uppercase().contains("GNOME")) {
        return None;
    }
    let raw = run("gsettings", &["get", "org.gnome.desktop.interface", "accent-color"])?;
    let name = raw.trim().trim_matches('\'');
    let color = match name {
        "blue" => "#3584e4",
        "teal" => "#2190a4",
        "green" => "#3a944a",
        "yellow" => "#c88800",
        "orange" => "#ed5b00",
        "red" => "#e62d42",
        "pink" => "#d56199",
        "purple" => "#9141ac",
        "slate" => "#6f8396",
        _ => return None,
    };
    Some(color.to_string())
}

#[tauri::command]
pub fn system_accent() -> Option<String> {
    read_accent()
}
