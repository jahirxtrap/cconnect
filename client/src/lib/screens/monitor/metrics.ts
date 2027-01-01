import Cpu from "@lucide/svelte/icons/cpu";
import Gpu from "@lucide/svelte/icons/gpu";
import Layers from "@lucide/svelte/icons/layers";
import MemoryStick from "@lucide/svelte/icons/memory-stick";
import { t } from "$lib/i18n/index.svelte";
import type { GpuInfo } from "$lib/services/systemApi";
import type { IconSource } from "$lib/ui/icons";

export type Metric = "cpu" | "gpu" | "memory" | "vram";

export const METRICS: Record<Metric, { icon: IconSource; title: () => string }> = {
  cpu: { icon: Cpu, title: () => "CPU" },
  gpu: { icon: Gpu, title: () => "GPU" },
  memory: { icon: MemoryStick, title: () => t("MEMORY") },
  vram: { icon: Layers, title: () => "VRAM" },
};

interface Readings<T> {
  cpu: () => T;
  gpu: (card: GpuInfo) => T;
  memory: () => T;
  vram: (card: GpuInfo) => T;
}

export type Measured<T> = T & { metric: Metric };

export const measured = <T>(card: GpuInfo | null, readings: Readings<T>): Measured<T>[] => [
  { metric: "cpu", ...readings.cpu() },
  ...(card ? [{ metric: "gpu" as const, ...readings.gpu(card) }] : []),
  { metric: "memory", ...readings.memory() },
  ...(card?.memTotal ? [{ metric: "vram" as const, ...readings.vram(card) }] : []),
];
