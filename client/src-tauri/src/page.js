(() => {
  if (window.__cconnect) return;
  let kept = null;
  const post = (kind, data) => {
    if (kept === null) kept = document.title;
    document.title = '⁣cconnect:' + JSON.stringify({ kind, data });
    setTimeout(() => {
      if (kept === null) return;
      document.title = kept;
      kept = null;
    });
  };
  const describe = (target) => {
    const parts = [];
    let node = target;
    while (node && node.nodeType === 1 && parts.length < 6) {
      if (node.id) { parts.unshift('#' + CSS.escape(node.id)); break; }
      let part = node.tagName.toLowerCase();
      part += [...node.classList].slice(0, 2).map((name) => '.' + CSS.escape(name)).join('');
      const parent = node.parentElement;
      if (parent) {
        const same = [...parent.children].filter((item) => item.tagName === node.tagName);
        if (same.length > 1) part += ':nth-of-type(' + (same.indexOf(node) + 1) + ')';
      }
      parts.unshift(part);
      node = node.parentElement;
    }
    const box = target.getBoundingClientRect();
    return {
      selector: parts.join(' > '),
      text: (target.innerText || '').trim().slice(0, 200),
      html: target.outerHTML.slice(0, 2000),
      width: Math.round(box.width),
      height: Math.round(box.height)
    };
  };
  const crosshair = new CSSStyleSheet();
  crosshair.replaceSync('*, *::before, *::after { cursor: crosshair !important; }');
  let host = null;
  let mark = null;
  const place = (event) => {
    if (!host || !(event.target instanceof Element)) return;
    const box = event.target.getBoundingClientRect();
    Object.assign(mark.style, { left: box.left + 'px', top: box.top + 'px', width: box.width + 'px', height: box.height + 'px' });
  };
  const block = (event) => { event.preventDefault(); event.stopPropagation(); };
  const choose = (event) => {
    block(event);
    const target = event.target;
    stop();
    if (target instanceof Element) post('picked', describe(target));
  };
  const cancel = (event) => { if (event.key === 'Escape') { block(event); stop(); } };
  const listeners = [['mousemove', place], ['mousedown', block], ['mouseup', block], ['click', choose], ['keydown', cancel]];
  const start = () => {
    if (host) return;
    host = document.createElement('cconnect-pick');
    host.style.cssText = 'position:fixed;inset:0;z-index:2147483647;pointer-events:none';
    const root = host.attachShadow({ mode: 'closed' });
    mark = document.createElement('div');
    mark.style.cssText = 'position:fixed;pointer-events:none;background:rgba(111,168,220,0.45);outline:1px solid rgb(111,168,220);left:0;top:0;width:0;height:0';
    root.append(mark);
    document.documentElement.appendChild(host);
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, crosshair];
    for (const [name, handler] of listeners) addEventListener(name, handler, true);
    post('picking', true);
  };
  const stop = () => {
    if (!host) return;
    host.remove();
    host = mark = null;
    document.adoptedStyleSheets = document.adoptedStyleSheets.filter((sheet) => sheet !== crosshair);
    for (const [name, handler] of listeners) removeEventListener(name, handler, true);
    post('picking', false);
  };
  window.addEventListener('focus', (event) => {
    if (event.target === window) post('focused');
  });
  const NOTCH = 100;
  let wheeled = 0;
  if (window.top === window) {
    window.addEventListener('wheel', (event) => {
      if (!event.ctrlKey || event.defaultPrevented) return;
      event.preventDefault();
      wheeled += event.deltaY;
      if (Math.abs(wheeled) < NOTCH) return;
      post('zoom', wheeled < 0 ? 1 : -1);
      wheeled = 0;
    }, { passive: false });
  }
  watchIcon((icon) => post('favicon', icon));
  watchHold((target) => post('hold', target));
  const HINT_URL_LIMIT = 512;
  const BLOB_CHUNK = 512 * 1024;
  const channel = window.cconnectBlob;
  const sendBlob = (url, token) => {
    const send = (message) => channel.postMessage(JSON.stringify(Object.assign({ token }, message)));
    const kept = window[Symbol.for('cconnect.pageBlobs')];
    const found = kept && kept.get(url);
    const base64Of = (part) => new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(part);
    });
    (found ? Promise.resolve(found) : fetch(url).then((response) => response.blob()))
      .then(async (blob) => {
        send({ size: blob.size });
        for (let at = 0; at < blob.size; at += BLOB_CHUNK) send({ data: await base64Of(blob.slice(at, at + BLOB_CHUNK)) });
        send({ done: true });
      })
      .catch(() => send({ error: true }));
  };
  if (channel) {
    channel.addEventListener('message', (event) => {
      let ask = null;
      try { ask = JSON.parse(event.data); } catch { return; }
      if (ask && ask.url && ask.token) sendBlob(ask.url, ask.token);
    });
  }
  const clicked = (link) => {
    if (!(link instanceof HTMLAnchorElement) || !link.href) return;
    if (channel && /^blob:/i.test(link.href)) channel.postMessage(JSON.stringify({ offer: link.href, name: link.download }));
    if (!link.download) return;
    const own = /^(blob|data):/i.test(link.href) || (link.origin === location.origin && /^https?:/i.test(link.href));
    if (own) post('named', { url: link.href.slice(0, HINT_URL_LIMIT), name: link.download });
  };
  addEventListener('click', (event) => {
    if (event.target instanceof Element) clicked(event.target.closest('a[href]'));
  }, true);
  const click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    if (!this.isConnected) clicked(this);
    return click.call(this);
  };
  const dispatch = EventTarget.prototype.dispatchEvent;
  EventTarget.prototype.dispatchEvent = function (event) {
    if (event.type === 'click' && this instanceof HTMLAnchorElement && !this.isConnected) clicked(this);
    return dispatch.call(this, event);
  };
  const attribute = (element, name) => (element && element.hasAttribute(name) ? element.getAttribute(name) : null);
  const posted = (form, submitter) => {
    const method = attribute(submitter, 'formmethod') ?? attribute(form, 'method') ?? 'get';
    if (method.toLowerCase() !== 'post') return;
    const target = new URL(attribute(submitter, 'formaction') ?? attribute(form, 'action') ?? '', document.baseURI);
    target.hash = '';
    post('posted', { url: target.href });
  };
  addEventListener('submit', (event) => {
    if (event.target instanceof HTMLFormElement) posted(event.target, event.submitter);
  }, true);
  const submit = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () {
    posted(this, null);
    return submit.call(this);
  };
  const MEDIA_EVENTS = ['play', 'playing', 'pause', 'ended', 'seeked', 'durationchange', 'ratechange', 'volumechange', 'loadedmetadata'];
  const session = navigator.mediaSession;
  const steps = {};
  const watchesMedia = reportsMedia && window.top === window;
  if (watchesMedia && session) {
    const register = session.setActionHandler.bind(session);
    session.setActionHandler = (action, handler) => {
      steps[action] = handler;
      return register(action, handler);
    };
  }
  let playing = null;
  let reported = '';
  const audible = (item) => !item.muted && item.volume > 0;
  const reportMedia = (item, moved) => {
    const meta = session && session.metadata;
    const art = meta && meta.artwork.length ? meta.artwork[meta.artwork.length - 1].src : '';
    const state = {
      playing: !item.paused && !item.ended && audible(item),
      title: (meta && meta.title) || (kept ?? document.title),
      artist: (meta && meta.artist) || '',
      artwork: null,
      artworkUrl: art ? new URL(art, location.href).href : '',
      duration: isFinite(item.duration) ? item.duration : 0,
      rate: item.playbackRate,
      previous: Boolean(steps.previoustrack),
      next: Boolean(steps.nexttrack)
    };
    const key = JSON.stringify(state);
    if (key === reported && !moved) return;
    reported = key;
    post('media', Object.assign(state, { position: item.currentTime }));
  };
  if (watchesMedia) {
    for (const type of MEDIA_EVENTS) {
      document.addEventListener(type, (event) => {
        const item = event.target;
        if (!(item instanceof HTMLMediaElement)) return;
        if (!item.paused && audible(item)) playing = item;
        if (item === playing) reportMedia(item, type === 'seeked');
      }, true);
    }
  }
  const media = (action, seconds) => {
    const item = playing;
    if (!item) return;
    if (action === 'play') item.play().catch(() => {});
    else if (action === 'pause' || action === 'stop') item.pause();
    else if (action === 'seek') item.currentTime = seconds;
    else if (action === 'skip') item.currentTime = Math.max(0, item.currentTime + seconds);
    else if (action === 'previous' && steps.previoustrack) steps.previoustrack({ action: 'previoustrack' });
    else if (action === 'next' && steps.nexttrack) steps.nexttrack({ action: 'nexttrack' });
  };
  Object.defineProperty(window, '__cconnect', { value: { pick: (on) => (on ? start() : stop()), describe, sendBlob, media } });
})();
