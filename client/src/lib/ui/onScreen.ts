export const onScreen = (report: (shown: boolean) => void) => (node: HTMLElement) => {
  const check = () => report(document.visibilityState === "visible" && !node.closest("[inert]"));
  const inert = new MutationObserver(check);
  inert.observe(document.body, { subtree: true, attributes: true, attributeFilter: ["inert"] });
  document.addEventListener("visibilitychange", check);
  check();
  return () => {
    inert.disconnect();
    document.removeEventListener("visibilitychange", check);
  };
};
