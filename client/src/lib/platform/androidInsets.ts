export interface NativeInsets {
  top: number;
  bottom: number;
  left: number;
  right: number;
  keyboard: number;
  focused: boolean;
}

const parse = (raw: string): NativeInsets | null => {
  try {
    const value = JSON.parse(raw) as NativeInsets;
    return Number.isFinite(value.top) ? value : null;
  } catch {
    return null;
  }
};

export const watchAndroidInsets = (apply: (insets: NativeInsets) => void): boolean => {
  const android = window.AndroidInsets;
  if (!android) return false;
  const initial = parse(android.get());
  if (initial) apply(initial);
  window.__cconnectInsets = apply;
  return true;
};
