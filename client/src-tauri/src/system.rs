fn hex(red: u8, green: u8, blue: u8) -> String {
    format!("#{red:02x}{green:02x}{blue:02x}")
}

#[cfg(not(windows))]
fn hex_of(channels: [f64; 3]) -> String {
    let [red, green, blue] = channels.map(|channel| (channel.clamp(0.0, 1.0) * 255.0).round() as u8);
    hex(red, green, blue)
}

cfg_select! {
    windows => {
        #[tauri::command(async)]
        pub fn system_accent() -> Option<String> {
            use windows::UI::ViewManagement::{UIColorType, UISettings};

            let color = UISettings::new().ok()?.GetColorValue(UIColorType::Accent).ok()?;
            Some(hex(color.R, color.G, color.B))
        }
    }
    target_os = "macos" => {
        #[tauri::command]
        pub fn system_accent() -> Option<String> {
            use objc2_app_kit::{NSColor, NSColorSpace};

            let color = NSColor::controlAccentColor().colorUsingColorSpace(&NSColorSpace::sRGBColorSpace())?;
            Some(hex_of([color.redComponent(), color.greenComponent(), color.blueComponent()]))
        }
    }
    _ => {
        const DESKTOP_VAR: &str = "XDG_CURRENT_DESKTOP";
        const INTERFACE: &str = "org.gnome.desktop.interface";
        const ACCENT: &str = "accent-color";
        const GNOME_ACCENTS: [(&str, &str); 9] = [
            ("blue", "#3584e4"),
            ("teal", "#2190a4"),
            ("green", "#3a944a"),
            ("yellow", "#c88800"),
            ("orange", "#ed5b00"),
            ("red", "#e62d42"),
            ("pink", "#d56199"),
            ("purple", "#9141ac"),
            ("slate", "#6f8396"),
        ];

        async fn portal_accent() -> Option<String> {
            let color = ashpd::desktop::settings::Settings::new().await.ok()?.accent_color().await.ok()?;
            let channels = [color.red(), color.green(), color.blue()];
            channels.iter().all(|channel| (0.0..=1.0).contains(channel)).then(|| hex_of(channels))
        }

        fn gnome_accent() -> Option<String> {
            use gtk::gio::prelude::SettingsExt;
            use gtk::gio::{Settings, SettingsSchemaSource};

            if !std::env::var(DESKTOP_VAR).is_ok_and(|desktop| desktop.to_uppercase().contains("GNOME")) {
                return None;
            }
            let schema = SettingsSchemaSource::default()?.lookup(INTERFACE, true)?;
            let name = schema.has_key(ACCENT).then(|| Settings::new(INTERFACE).string(ACCENT))?;
            GNOME_ACCENTS.iter().find(|(known, _)| *known == name).map(|(_, color)| color.to_string())
        }

        #[tauri::command]
        pub async fn system_accent() -> Option<String> {
            match portal_accent().await {
                Some(color) => Some(color),
                None => gnome_accent(),
            }
        }
    }
}
