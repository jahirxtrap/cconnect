const NATIVE = CSS.supports("field-sizing", "content");

export const growWithText = (text: () => string) => (node: HTMLTextAreaElement) => {
  if (NATIVE) return;
  text();
  const fit = () => {
    node.style.height = "auto";
    node.style.height = `${node.scrollHeight}px`;
  };
  const sizes = new ResizeObserver(fit);
  sizes.observe(node);
  return () => sizes.disconnect();
};
