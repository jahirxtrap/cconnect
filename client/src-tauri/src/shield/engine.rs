use std::sync::{Arc, LazyLock};

use adblock::lists::{FilterSet, ParseOptions};
use adblock::request::Request;
use adblock::Engine;
use regex::RegexSet;
use tauri::Url;

use super::{Shield, PRIVATE_SITES};

pub type Compiled = Engine;
pub const EXTENSION: &str = "dat";

static PRIVATE: LazyLock<RegexSet> =
    LazyLock::new(|| RegexSet::new(PRIVATE_SITES).expect("private site patterns are valid"));

pub fn build(texts: Vec<String>) -> Engine {
    let mut set = FilterSet::new(false);
    for text in texts {
        set.add_filter_list(text, ParseOptions::default());
    }
    Engine::new_with_filter_set(set)
}

pub fn encode(engine: &Engine) -> Vec<u8> {
    engine.serialize()
}

pub fn decode(bytes: &[u8]) -> Option<Engine> {
    let mut engine = Engine::default();
    engine.deserialize(bytes).ok()?;
    Some(engine)
}

fn host_of(address: &str) -> Option<String> {
    Url::parse(address).ok()?.host_str().map(|host| host.trim_start_matches("www.").to_lowercase())
}

impl Shield {
    fn guards(&self, source: &str) -> Option<Arc<Engine>> {
        let host = host_of(source)?;
        if PRIVATE.is_match(&source.to_lowercase()) || self.allowed.read().ok()?.contains(&host) {
            return None;
        }
        self.current()
    }

    pub fn blocks(&self, url: &str, source: &str, kinds: &[&str]) -> bool {
        let Some(engine) = self.guards(source) else {
            return false;
        };
        let answers: Vec<_> = kinds
            .iter()
            .filter_map(|kind| Request::new(url, source, kind, "GET").ok())
            .map(|request| engine.check_network_request_subset(&request, false, kinds.len() > 1))
            .collect();
        answers.iter().any(|answer| answer.important)
            || (answers.iter().any(|answer| answer.filter.is_some()) && answers.iter().all(|answer| answer.exception.is_none()))
    }

    pub fn hiding(&self, url: &str) -> Option<String> {
        let selectors = self.guards(url)?.url_cosmetic_resources(url).hide_selectors;
        if selectors.is_empty() {
            return None;
        }
        let rules = selectors
            .iter()
            .map(|selector| format!("{selector}{{display:none!important}}"))
            .collect::<Vec<_>>()
            .join("\n");
        Some(format!(
            "(() => {{ const sheet = new CSSStyleSheet(); sheet.replaceSync({}); document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet]; }})()",
            serde_json::to_string(&rules).unwrap_or_default()
        ))
    }
}

#[cfg(test)]
mod tests {
    use std::sync::atomic::Ordering;

    use super::*;

    #[test]
    fn a_request_is_judged_as_each_type_it_may_be() {
        let rules = "||ads.test^$script\n||api.test^$xhr\n@@||api.test/allowed$script\n||shop.test^$image";
        let shield = Shield::default();
        shield.enabled.store(true, Ordering::Relaxed);
        *shield.filters.write().unwrap() = Some(Arc::new(build(vec![rules.to_string()])));
        let unknown = ["script", "xmlhttprequest", "other"];
        let blocks = |url: &str, kinds: &[&str]| shield.blocks(url, "https://page.test/", kinds);
        assert!(blocks("https://ads.test/run", &unknown));
        assert!(blocks("https://api.test/track", &unknown));
        assert!(!blocks("https://api.test/allowed", &unknown));
        assert!(!blocks("https://shop.test/photo", &unknown));
        assert!(!blocks("https://ads.test/run", &["other"]));
    }
}
