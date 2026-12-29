import { afterPaint } from "$lib/platform/afterPaint";

export function settling<T>(read: () => T) {
  let settled = $state(read());

  $effect(() => {
    const value = read();
    if (value !== settled) afterPaint(() => (settled = value));
  });

  return {
    get active() {
      return read() !== settled;
    },
  };
}
