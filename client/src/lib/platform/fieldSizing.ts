const NATIVE = CSS.supports("field-sizing", "content");

export const growWithText = (text: () => string) => (node: HTMLTextAreaElement) => {
  const frame = node.parentElement;
  if (NATIVE || !frame) return;
  text();
  const fit = () => {
    frame.style.height = `${frame.offsetHeight}px`;
    node.style.height = "auto";
    node.style.height = `${node.scrollHeight}px`;
    frame.style.height = "";
  };
  fit();
  const sizes = new ResizeObserver(fit);
  sizes.observe(node);
  return () => sizes.disconnect();
};
