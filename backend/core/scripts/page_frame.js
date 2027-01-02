(() => {
  const CHANNEL = 'cconnect-frame';
  const SYMBOLS = { '+': 'Equal', '=': 'Equal', '-': 'Minus' };
  const EDITABLE = 'input, textarea, select, [contenteditable]:not([contenteditable="false"])';
  let wanted = [];
  let menu = false;
  let links = false;
  const zoomTo = (value) => {
    if (typeof value !== 'number') return;
    document.documentElement.style.zoom = String(value);
    window.name = JSON.stringify({ [CHANNEL]: { zoom: value } });
  };
  try {
    zoomTo(JSON.parse(window.name)[CHANNEL].zoom);
  } catch {}
  const codeOf = (event) =>
    SYMBOLS[event.key] ??
    (/^[0-9]$/.test(event.key)
      ? `Digit${event.key}`
      : /^[a-z]$/i.test(event.key)
        ? `Key${event.key.toUpperCase()}`
        : event.code);
  const signature = (event) =>
    [event.ctrlKey && 'Ctrl', event.altKey && 'Alt', event.shiftKey && 'Shift', event.metaKey && 'Meta', codeOf(event)]
      .filter(Boolean)
      .join('+');
  const tell = (message) => parent.postMessage({ [CHANNEL]: message }, '*');
  const OUTSIDE = ['http:', 'https:', 'mailto:', 'tel:', 'cconnect:'];
  const outward = (href) => {
    if (!links) return null;
    try {
      const url = new URL(href, location.href);
      return OUTSIDE.includes(url.protocol) && url.origin !== location.origin ? url.href : null;
    } catch {
      return null;
    }
  };
  addEventListener('click', (event) => {
    const link = event.target instanceof Element && event.target.closest('a[href]');
    if (!link || event.defaultPrevented || event.button !== 0 || link.hasAttribute('download')) return;
    const href = link.getAttribute('href');
    const target = link.getAttribute('target');
    const away = outward(href);
    const here = new URL(href, location.href);
    if (away) {
      event.preventDefault();
      tell({ link: away });
    } else if (here.origin === location.origin && ((target && target !== '_self') || !window.navigation)) {
      event.preventDefault();
      location.replace(here.href);
    }
  });
  const opened = window.open;
  window.open = function (href, ...rest) {
    const away = href === undefined || href === '' ? null : outward(String(href));
    if (!away) return opened.call(window, href, ...rest);
    tell({ link: away });
    return null;
  };
  addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || event.isComposing) return;
    if (event.target instanceof Element && event.target.closest(EDITABLE)) return;
    setTimeout(() => event.defaultPrevented || tell({ escape: true }));
  });
  history.pushState = history.replaceState.bind(history);
  if (window.navigation) {
    navigation.addEventListener('navigate', (event) => {
      if (!event.cancelable || event.downloadRequest !== null) return;
      const away = outward(event.destination.url);
      if (away) {
        event.preventDefault();
        tell({ link: away });
        return;
      }
      if (event.navigationType !== 'push' || event.formData) return;
      event.preventDefault();
      navigation.navigate(event.destination.url, { history: 'replace' });
    });
  }
  if (self.origin === 'null') {
    addEventListener('beforeunload', () => tell({ leaves: { pressed: navigator.userActivation?.hasBeenActive === true } }));
  }
  tell({ shown: true });
  addEventListener('message', (event) => {
    const message = event.source === parent && event.data && event.data[CHANNEL];
    if (!message) return;
    zoomTo(message.zoom);
    if (Array.isArray(message.keys)) wanted = message.keys;
    if (typeof message.menu === 'boolean') menu = message.menu;
    if (typeof message.links === 'boolean') links = message.links;
  });
  addEventListener('contextmenu', (event) => {
    if (!menu || event.defaultPrevented) return;
    if (event.target instanceof Element && event.target.closest(EDITABLE)) return;
    const selection = getSelection();
    if (selection && !selection.isCollapsed && selection.toString().trim()) return;
    event.preventDefault();
    tell({ menu: { x: event.clientX, y: event.clientY } });
  });
  addEventListener(
    'wheel',
    (event) => {
      if (!event.ctrlKey) return;
      if (!event.defaultPrevented) tell({ pinch: event.deltaY });
      event.preventDefault();
    },
    { passive: false },
  );
  addEventListener('gesturestart', (event) => event.preventDefault());
  addEventListener('keydown', (event) => {
    const keys = signature(event);
    if (!wanted.includes(keys)) return;
    event.preventDefault();
    tell({ keys });
  });
})();
