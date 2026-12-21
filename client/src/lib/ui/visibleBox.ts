const CLIPS = new Set(["hidden", "clip", "auto", "scroll"]);

export const visibleBox = (node: HTMLElement): DOMRect => {
  const whole = node.getBoundingClientRect();
  let { left, top, right, bottom } = whole;
  for (let parent = node.parentElement; parent && parent !== document.body; parent = parent.parentElement) {
    const style = getComputedStyle(parent);
    const box = parent.getBoundingClientRect();
    if (CLIPS.has(style.overflowX)) [left, right] = [Math.max(left, box.left), Math.min(right, box.right)];
    if (CLIPS.has(style.overflowY)) [top, bottom] = [Math.max(top, box.top), Math.min(bottom, box.bottom)];
    if (style.position === "fixed") break;
  }
  return right > left && bottom > top ? new DOMRect(left, top, right - left, bottom - top) : whole;
};
