import { mount } from "svelte";
import { linkedFileName } from "$lib/data/format";
import { FILE_ICONS, fileIcon } from "./fileIcons";
import MarkdownIcons from "./MarkdownIcons.svelte";

interface IconTemplates {
  marks: SVGElement[];
  files: Element[];
}

let templates: IconTemplates | null = null;

const iconTemplates = (): IconTemplates => {
  if (templates) return templates;
  const host = document.createElement("div");
  mount(MarkdownIcons, { target: host });
  templates = {
    marks: [...host.querySelectorAll<SVGElement>("[data-marks] > svg")],
    files: [...(host.querySelector("[data-files]")?.children ?? [])],
  };
  return templates;
};

export const markTemplates = (): SVGElement[] => iconTemplates().marks;

export const linkIconTemplate = (url: string): Element | undefined => iconTemplates().files[FILE_ICONS.indexOf(fileIcon(linkedFileName(url)))];
