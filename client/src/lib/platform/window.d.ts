import type { NativeInsets } from "./androidInsets";
import type { InstallState } from "./androidInstaller";
import type { PagePlace, PdfReady } from "./androidPdf";
import type { LinkFrame } from "./androidSocket";
import type { TransferState } from "./androidTransfers";
import type { UploadReport } from "./deviceFile";
import type { NowPlayingEvent } from "./nowPlaying";
import type { CaptureFocus } from "./screenCapture.svelte";
import type { SpeechEvent } from "./speech.svelte";
import type { Recognition, VoiceEvent } from "./voice";
import type { EngineMessage } from "$lib/screens/browser/deviceEngine";

export interface AndroidDownloads {
  enqueue(url: string, filename: string, headersJson: string): string;
  cancel(id: string): void;
  saveAs(url: string, filename: string, headersJson: string): string;
  pickFolder(): string;
  saveInto(folder: string, url: string, filename: string, headersJson: string): string;
  forgetFolder(folder: string): void;
  share(url: string, filename: string, headersJson: string): string;
  open(url: string, filename: string, headersJson: string): string;
  openSaved(id: string): boolean;
  saveData(filename: string, base64: string): string;
  saveDataAs(filename: string, base64: string): string;
  shareData(filename: string, base64: string): void;
  shareText?(text: string): void;
  openData(filename: string, base64: string): void;
  copyImage?(base64: string): boolean;
}

export interface AndroidInstaller {
  start(url: string, version: string, notice: string, channel: string): void;
  ready(version: string): boolean;
  cancel(): void;
}

export interface AndroidLink {
  open(id: string, url: string, agent: string, tab: string): void;
  send(id: string, text: string): void;
  introduce(id: string, text: string): void;
  describe(id: string, subject: string): void;
  close(id: string): void;
  reset(): void;
  notifications(
    done: string,
    waitingTitles: string,
    claude: string,
    batteryTitles: string,
    channel: string,
    sent: boolean,
    optionLabels: string,
  ): void;
  watched(ids: string): void;
  withdraw(chat: string): void;
  answered(chat: string): void;
}

export interface AndroidMedia {
  show(state: string): void;
  clear(): void;
}

export interface AndroidSpeech {
  isAvailable(): boolean;
  voices(): string;
  speak(key: string, chunks: string, language: string, voice: string, rate: number): void;
  stop(): void;
}

export interface AndroidVoice {
  isAvailable(): boolean;
  start(language: string): void;
  stop(): void;
}

declare global {
  interface Window {
    AndroidBack?: { handles(on: boolean): void };
    AndroidBackground?: { batteryOptimizationIgnored(): boolean; requestIgnoreBatteryOptimization(): void };
    AndroidBrowser?: { call(command: string, args: string): string };
    AndroidBubble?: {
      available(): boolean;
      shown(): boolean;
      toggle(): boolean;
      restore(): boolean;
      openApp(tab: string): void;
      keep(kept: boolean): void;
      serving(): boolean;
    };
    AndroidCalls?: { postMessage(name: string): void; onmessage: ((reply: { data: string }) => void) | null };
    AndroidClipboard?: { read(): void };
    AndroidDownloads?: AndroidDownloads;
    AndroidFiles?: {
      upload(id: string, file: string, url: string, headers: string): void;
      cancel(id: string): void;
      release(file: string): void;
    };
    AndroidFullscreen?: {
      turns(upright: boolean): boolean;
      turned(): boolean;
      settled(full: boolean, wide: boolean): void;
      immerse(full: boolean): void;
    };
    AndroidGoogleAuth?: { isAvailable(): boolean; authorize(interactive: boolean): void };
    AndroidInsets?: { get(): string };
    AndroidInstaller?: AndroidInstaller;
    AndroidKeys?: { raw(on: boolean): void };
    AndroidLink?: AndroidLink;
    AndroidMedia?: AndroidMedia;
    AndroidNotices?: { postMessage(notice: string): void };
    AndroidPdf?: { open(url: string): string; close(id: string): void; focus(id: string, generation: number): void };
    AndroidPdfScreen?: { present(url: string, background: string): void; layer(json: string): boolean; dismiss(): void };
    AndroidQrScan?: { isAvailable(): boolean; scan(): void };
    AndroidScreen?: { capture(label: string): void };
    AndroidSpeech?: AndroidSpeech;
    AndroidSystemBars?: {
      setAppearance(dark: boolean): void;
      tintHandles(red: number, green: number, blue: number): void;
      accent(): string;
    };
    AndroidVoice?: AndroidVoice;

    __cconnectBack?: () => void;
    __cconnectBackPull?: (progress: number | null, edge?: number) => void;
    __cconnectBrowser?: (message: EngineMessage) => void;
    __cconnectBubble?: (shown: boolean) => void;
    __cconnectCalls?: () => void;
    __cconnectClipboard?: (payload: string) => void;
    __cconnectCompanionOpen?: (chat: string) => void;
    __cconnectDownload?: (state: TransferState & { id: string }) => void;
    __cconnectGoogleToken?: (token: string) => void;
    __cconnectInsets?: (insets: NativeInsets) => void;
    __cconnectInstall?: (state: InstallState) => void;
    __cconnectLink?: (frames: LinkFrame[]) => void;
    __cconnectMedia?: (event: NowPlayingEvent) => void;
    __cconnectPaste?: (payload: string) => void;
    __cconnectPdf?: (ready: PdfReady) => void;
    __cconnectPdfPlace?: (place: PagePlace) => void;
    __cconnectPdfLink?: (link: { url: string }) => void;
    __cconnectPdfScreen?: (state: { ready: boolean }) => void;
    __cconnectQrResult?: (raw: string | null) => void;
    __cconnectResume?: () => void;
    __cconnectScreen?: (shot: { data?: string } | null) => void;
    __cconnectServe?: (serving: boolean) => void;
    __cconnectSpeech?: (event: SpeechEvent) => void;
    __cconnectUpload?: (report: UploadReport) => void;
    __cconnectVoice?: (event: VoiceEvent) => void;

    CaptureController?: new () => CaptureFocus;
    SpeechRecognition?: new () => Recognition;
    webkitSpeechRecognition?: new () => Recognition;
    showSaveFilePicker?: (options: { suggestedName: string }) => Promise<FileSystemFileHandle>;
    showDirectoryPicker?: (options: { mode: "readwrite" }) => Promise<FileSystemDirectoryHandle>;
  }
}
