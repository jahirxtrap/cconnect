(report) => {
  const mark = Symbol.for('cconnect.pageHold');
  if (window.top !== window || window[mark]) return;
  window[mark] = true;
  addEventListener('contextmenu', (event) => {
    if (event.defaultPrevented || !(event.target instanceof Element)) return;
    const link = event.target.closest('a[href]');
    const image = event.target.closest('img');
    const linkUrl = link && /^https?:/i.test(link.href) ? link.href : '';
    const imageUrl = image ? image.currentSrc || image.src : '';
    if (!linkUrl && !/^https?:/i.test(imageUrl)) return;
    event.preventDefault();
    report({
      link: linkUrl,
      image: /^https?:/i.test(imageUrl) ? imageUrl : '',
      text: link ? (link.innerText || '').trim().slice(0, 200) : '',
      x: event.clientX,
      y: event.clientY
    });
  });
}
