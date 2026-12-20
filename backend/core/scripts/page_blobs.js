(() => {
  const mark = Symbol.for('cconnect.pageBlobs');
  if (window[mark]) return;
  const kept = new Map();
  window[mark] = kept;
  const KEPT_MS = 30000;
  const create = URL.createObjectURL.bind(URL);
  const revoke = URL.revokeObjectURL.bind(URL);
  URL.createObjectURL = (object) => {
    const url = create(object);
    if (object instanceof Blob) kept.set(url, object);
    return url;
  };
  URL.revokeObjectURL = (url) => {
    setTimeout(() => {
      kept.delete(url);
      revoke(url);
    }, KEPT_MS);
  };
})()
