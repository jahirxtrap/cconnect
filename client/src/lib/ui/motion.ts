export const PANEL_MS = 350;

export const TOGGLE_MS = 200;

export const PANEL_EASING = "cubic-bezier(0.33, 1, 0.68, 1)";

export const SCREEN_MS = 320;

export const SCREEN_EASING = "cubic-bezier(0.22, 1, 0.36, 1)";

export const NOTICE_MS = 4000;

export const TOUCH_TIP_MS = 2500;

export const motionOver = (node: Element) => Promise.allSettled(node.getAnimations().map(({ finished }) => finished));
