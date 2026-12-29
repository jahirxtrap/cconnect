import { framePainter, type FramePainter } from "./framePainter";
import { keepStill, takeStill } from "./frameStills";
import type { StreamInfo } from "./frameSurface";

interface RemoteLink {
  keyframe: () => void;
  close: () => void;
}

export interface FrameHooks {
  onFrame: (buffer: ArrayBuffer) => void;
  onStream: (info: StreamInfo) => void;
  onConnected: (value: boolean) => void;
}

export class RemoteSurface<L extends RemoteLink> {
  ready = $state(false);
  connected = $state(false);
  dropped = $state(false);
  link = $state.raw<L | null>(null);
  #painter: FramePainter | null = null;
  #keep: (() => void) | null = null;

  paint(canvas: HTMLCanvasElement): () => void {
    const created = framePainter(
      canvas,
      () => (this.ready = true),
      () => this.link?.keyframe(),
    );
    this.#painter = created;
    return () => {
      this.#keep?.();
      created.close();
      this.#painter = null;
    };
  }

  open(still: string, connect: (hooks: FrameHooks) => L, worthKeeping: () => boolean = () => true): () => void {
    let live = true;
    this.ready = false;
    const created = connect({
      onFrame: (buffer) => this.#painter?.frame(buffer),
      onStream: (info) => this.#painter?.stream(info),
      onConnected: (value) => {
        this.connected = value;
        this.dropped = !value;
        if (!value) this.rearm();
      },
    });
    this.link = created;
    void takeStill(still).then((frame) => {
      if (frame && live && !this.ready) this.#painter?.frame(frame);
    });
    this.#keep = () => {
      this.#keep = null;
      if (this.ready && worthKeeping() && this.#painter) keepStill(still, this.#painter);
    };
    return () => {
      this.#keep?.();
      live = false;
      created.close();
      this.link = null;
      this.rearm();
      this.connected = false;
      this.dropped = false;
    };
  }

  rearm() {
    this.ready = false;
    this.#painter?.rearm();
  }

  clear() {
    this.#painter?.clear();
  }

  capture(): Promise<Blob | null> {
    return this.#painter?.capture() ?? Promise.resolve(null);
  }
}
