const LINKS_ATTRIBUTE = "data-links";

export const OWN_LINKS = { [LINKS_ATTRIBUTE]: "" };

export const linkOwner = (target: Element) => target.closest(`[${LINKS_ATTRIBUTE}]`);

const chosenLinks = new WeakSet<Element>();

export const openChosen = (link: HTMLElement) => {
  chosenLinks.add(link);
  link.click();
  chosenLinks.delete(link);
};

export const chosen = (link: Element | null) => !!link && chosenLinks.has(link);
