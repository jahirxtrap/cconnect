const PINCH_DELTA = 100;
const PINCH_LIMIT = 20;
const WHEEL_DELTA = 666;

const pinched = (delta: number) => (Math.sign(delta) * Math.min(Math.abs(delta), PINCH_LIMIT)) / PINCH_DELTA;

export const wheelZoomFactor = ({ ctrlKey, deltaY }: WheelEvent) =>
  Math.exp(-(ctrlKey ? pinched(deltaY) : deltaY / WHEEL_DELTA));
