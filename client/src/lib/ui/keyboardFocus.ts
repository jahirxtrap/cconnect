let tabbing = false;

if (typeof window !== "undefined") {
  window.addEventListener("keydown", (event) => {
    if (event.key === "Tab") tabbing = true;
  });
  window.addEventListener("pointerdown", () => {
    tabbing = false;
  });
}

export const focusFromKeyboard = (event: Event) => {
  if (!tabbing) event.preventDefault();
};
