import BatteryCharging from "@lucide/svelte/icons/battery-charging";
import BatteryFull from "@lucide/svelte/icons/battery-full";
import BatteryLow from "@lucide/svelte/icons/battery-low";
import BatteryMedium from "@lucide/svelte/icons/battery-medium";
import type { BatteryInfo } from "$lib/services/systemApi";
import type { IconSource } from "./icons";

const PERCENT = 100;
const LEVELS = [BatteryLow, BatteryMedium, BatteryFull];

export const batteryIcon = (battery: BatteryInfo): IconSource =>
  battery.plugged ? BatteryCharging : LEVELS[Math.min(LEVELS.length - 1, Math.floor((battery.percent / PERCENT) * LEVELS.length))];
