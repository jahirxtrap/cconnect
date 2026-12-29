export interface Rooted<T> {
  value: T;
  stop: () => void;
}

export const rooted = <T>(create: () => T): Rooted<T> => {
  let value!: T;
  const stop = $effect.root(() => {
    value = create();
  });
  return { value, stop };
};
