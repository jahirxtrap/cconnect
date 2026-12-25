import { mount } from "svelte";
import { servedFileName } from "$lib/services/fileLinks";
import { FILE_ICONS, fileIcon } from "./fileIcons";
import MarkdownIcons from "./MarkdownIcons.svelte";

interface Marks {
  external: Element;
  install: Element;
  alerts: Element[];
}

interface IconTemplates {
  marks: Marks;
  files: Element[];
}

let templates: IconTemplates | null = null;

const iconTemplates = (): IconTemplates => {
  if (templates) return templates;
  const host = document.createElement("div");
  mount(MarkdownIcons, { target: host });
  const [external, install, ...alerts] = host.querySelectorAll("[data-marks] > svg");
  templates = {
    marks: { external, install, alerts },
    files: [...(host.querySelector("[data-files]")?.children ?? [])],
  };
  return templates;
};

export const markTemplates = (): Marks => iconTemplates().marks;

export const linkIconTemplate = (url: string): Element => iconTemplates().files[FILE_ICONS.indexOf(fileIcon(servedFileName(url)))];
