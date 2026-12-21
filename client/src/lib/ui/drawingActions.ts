import { datedName } from "$lib/data/format";
import { transfers } from "$lib/data/transfers.svelte";
import { drawingImage, type DrawingSource } from "$lib/markdown/drawing";
import { sharedUploads } from "$lib/services/uploadApi";
import { FILE_ACTIONS, type FileActionEntry } from "./sharedFileActions";

const IMAGE_EXTENSION = "png";

export const drawingActions = (
  drawn: () => SVGSVGElement | null,
  name: string,
  source: DrawingSource,
): FileActionEntry[] => {
  const withImage = (run: (blob: Blob, filename: string) => unknown) => async () => {
    const svg = drawn();
    if (svg) await run(await drawingImage(svg), datedName(name, IMAGE_EXTENSION));
  };
  return [
    ...FILE_ACTIONS.map((action) => ({
      id: action.id,
      run: withImage((blob, filename) => action.run({ blob }, filename)),
    })),
    {
      id: "saveToShared",
      run: withImage((blob, filename) =>
        transfers.upload(new File([blob], filename, { type: blob.type }), source.folder, "keep", sharedUploads(source.server)),
      ),
    },
  ];
};
