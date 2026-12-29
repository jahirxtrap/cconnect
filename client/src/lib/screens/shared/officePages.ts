interface Sheet {
  canvas: HTMLCanvasElement;
}

interface Shown {
  topIndex: number;
}

export interface Mounter {
  slots: Map<number, Sheet>;
  free: Sheet[];
  hooks: { count: () => number; scale: () => number; renderedScale: (sheet: Sheet) => number };
  recycleSlot: (page: number, sheet: Sheet) => void;
  unitsIn: (shown: Shown) => Set<number>;
}

const KEPT_PIXELS = 32_000_000;

export const keepDrawnPages = (mounter: Mounter) => {
  const { slots, hooks } = mounter;
  const recycle = mounter.recycleSlot.bind(mounter);
  const needed = mounter.unitsIn.bind(mounter);

  mounter.recycleSlot = (page, sheet) => {
    recycle(page, sheet);
    mounter.free.length = 0;
    sheet.canvas.width = 0;
  };

  mounter.unitsIn = (shown) => {
    const away = (page: number) => Math.abs(page - shown.topIndex);
    const nearest = (one: number, other: number) => away(one) - away(other);
    let room = KEPT_PIXELS;
    const kept = [...slots.keys()].sort(nearest).filter((page) => {
      const sheet = slots.get(page)!;
      room -= sheet.canvas.width * sheet.canvas.height;
      return room > 0 && page < hooks.count() && hooks.renderedScale(sheet) === hooks.scale();
    });
    return new Set([...needed(shown), ...kept].sort(nearest));
  };
};
