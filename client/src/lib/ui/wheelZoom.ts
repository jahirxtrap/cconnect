const PINCH_DELTA = 100;
const STEP_LIMIT = 20;

export const wheelZoomFactor = ({ deltaY }: WheelEvent) =>
  Math.exp(-Math.sign(deltaY) * Math.min(Math.abs(deltaY), STEP_LIMIT) / PINCH_DELTA);
