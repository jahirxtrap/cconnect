import init, { JxlImage } from "jxl-oxide-wasm";
import wasm from "jxl-oxide-wasm/module.wasm?url";

const scope = self as unknown as {
  postMessage: (message: Uint8Array | null, transfer?: Transferable[]) => void;
  onmessage: ((event: MessageEvent<ArrayBuffer>) => void) | null;
};

const unpacked = async (file: ArrayBuffer): Promise<Uint8Array | null> => {
  await init({ module_or_path: wasm });
  const image = new JxlImage();
  image.forceSrgb = true;
  image.feedBytes(new Uint8Array(file));
  return image.tryInit() ? image.render().encodeToPng() : null;
};

scope.onmessage = ({ data }) =>
  void unpacked(data).then(
    (picture) => scope.postMessage(picture, picture ? [picture.buffer] : []),
    () => scope.postMessage(null),
  );
