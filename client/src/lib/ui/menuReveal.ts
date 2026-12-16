export const revealRow = (row: HTMLElement) => {
  const scroller = row.closest<HTMLElement>("[data-menu-scroller]");
  if (!scroller) return;
  let placed = scroller.scrollTop;

  const center = () => {
    if (scroller.scrollTop !== placed) return;
    const view = scroller.getBoundingClientRect();
    const scale = view.height / scroller.offsetHeight || 1;
    const top = (row.getBoundingClientRect().top - view.top) / scale;
    const room = scroller.clientHeight - row.offsetHeight;
    if (top >= 0 && top <= room) return;
    scroller.scrollTop += top - room / 2;
    placed = scroller.scrollTop;
  };

  center();
  const observer = new ResizeObserver(center);
  observer.observe(scroller);
  return () => observer.disconnect();
};
