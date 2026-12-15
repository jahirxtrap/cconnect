import type { Window } from "@tauri-apps/api/window";

export const revealWindow = async (target: Window) => {
  await target.show();
  await target.unminimize();
  await target.setFocus();
};
