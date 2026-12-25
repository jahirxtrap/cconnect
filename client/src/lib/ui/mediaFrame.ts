export const MEDIA_FRAME_CLASS = "media-frame rounded-panel";

export const FRAME_ASPECT = 4 / 3;

const units = (count: number) => `calc(var(--spacing) * ${count})`;

const frame = (height: number) => ({ height: units(height), width: units(height * FRAME_ASPECT) });

export const pictureFrame = (compact: boolean) => frame(compact ? 39 : 69);

export const documentFrame = (compact: boolean) => frame(compact ? 57 : 96);

export const upTo = (width: string) => `min(100%, ${width})`;

export const NO_PICTURE_CLASS = "flex size-full items-center justify-center bg-accent-soft text-accent [&>svg]:size-1/3";

export const AUDIO_BAR_CLASS = "flex min-w-0 items-center gap-2 rounded-full bg-surface-variant p-1";

export const MEDIA_TIME_CLASS = "shrink-0 text-body-sm tabular-nums";

export const MEDIA_ROW_CLASS = "flex w-full flex-wrap justify-center gap-(--chat-gap-sm)";

export const ON_MEDIA_CLASS = "text-white";

export const MEDIA_SCRIM_CLASS = "bg-black/60";

export const MEDIA_FADE_CLASS = "bg-linear-to-t from-black/60 to-transparent";
