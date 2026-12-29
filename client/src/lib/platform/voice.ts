import { i18n } from "$lib/i18n/index.svelte";
import { speech } from "./speech.svelte";
import type { AndroidVoice } from "./window";

export interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEvent) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

export interface VoiceEvent {
  kind: "partial" | "final" | "end";
  text: string;
  error: string | null;
}

export interface Dictation {
  onPartial: (text: string) => void;
  onFinal: (text: string) => void;
  onEnd: (error: string | null) => void;
}

const android = () => (window.AndroidVoice?.isAvailable() ? window.AndroidVoice : null);

const engine = () => window.SpeechRecognition ?? window.webkitSpeechRecognition ?? null;

export const voiceAvailable = (): boolean => android() !== null || engine() !== null;

const withRegion = (code: string): string => {
  const { language, region } = new Intl.Locale(code).maximize();
  return region ? `${language}-${region}` : language;
};

const dictationLanguage = (): string =>
  navigator.language.includes("-") ? navigator.language : withRegion(i18n.resolved);

let active: (() => void) | null = null;

const startAndroid = (bridge: AndroidVoice, { onPartial, onFinal, onEnd }: Dictation): (() => void) => {
  const finish = () => {
    if (window.__cconnectVoice === receive) delete window.__cconnectVoice;
  };

  const receive = (event: VoiceEvent) => {
    if (event.kind === "partial") onPartial(event.text);
    else if (event.kind === "final") onFinal(event.text.trim());
    else {
      finish();
      if (active === stop) active = null;
      onEnd(event.error);
    }
  };

  const stop = () => bridge.stop();

  window.__cconnectVoice = receive;
  bridge.start(dictationLanguage());
  return stop;
};

export const startDictation = (dictation: Dictation): (() => void) => {
  active?.();
  speech.stop();

  const bridge = android();
  if (bridge) {
    const stop = startAndroid(bridge, dictation);
    active = stop;
    return stop;
  }

  const Engine = engine();
  if (!Engine) {
    dictation.onEnd("unavailable");
    return () => {};
  }

  const recognition = new Engine();
  recognition.lang = dictationLanguage();
  recognition.continuous = true;
  recognition.interimResults = true;

  let failure: string | null = null;

  recognition.onresult = (event) => {
    let partial = "";
    for (let index = event.resultIndex; index < event.results.length; index++) {
      const result = event.results[index];
      const transcript = result[0].transcript;
      if (result.isFinal) dictation.onFinal(transcript.trim());
      else partial += transcript;
    }
    dictation.onPartial(partial.trim());
  };

  recognition.onerror = (event) => {
    if (event.error !== "aborted" && event.error !== "no-speech") failure = event.error;
  };

  const stop = () => recognition.stop();

  recognition.onend = () => {
    if (active === stop) active = null;
    dictation.onEnd(failure);
  };

  recognition.start();
  active = stop;

  return stop;
};
