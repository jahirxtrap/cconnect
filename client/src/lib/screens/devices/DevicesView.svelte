<script lang="ts">
  import Camera from "@lucide/svelte/icons/camera";
  import CopyPlus from "@lucide/svelte/icons/copy-plus";
  import Download from "@lucide/svelte/icons/download";
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical";
  import Folder from "@lucide/svelte/icons/folder";
  import KeyRound from "@lucide/svelte/icons/key-round";
  import MonitorSmartphone from "@lucide/svelte/icons/monitor-smartphone";
  import Network from "@lucide/svelte/icons/network";
  import PackagePlus from "@lucide/svelte/icons/package-plus";
  import Pencil from "@lucide/svelte/icons/pencil";
  import Play from "@lucide/svelte/icons/play";
  import Plug from "@lucide/svelte/icons/plug";
  import Plus from "@lucide/svelte/icons/plus";
  import ScrollText from "@lucide/svelte/icons/scroll-text";
  import Smartphone from "@lucide/svelte/icons/smartphone";
  import Trash from "@lucide/svelte/icons/trash";
  import Unplug from "@lucide/svelte/icons/unplug";
  import X from "@lucide/svelte/icons/x";
  import { untrack } from "svelte";
  import { SvelteSet } from "svelte/reactivity";
  import { navigation } from "$lib/app/navigation.svelte";
  import {
    DEVICE_CONTROL,
    DEVICE_TOOLS,
    DEVICE_OFFLINE,
    DEVICE_READY,
    DEVICE_UNTRUSTED,
    deviceFailureText,
    deviceInstallText,
    deviceLogText,
    failureDetail,
    deviceKindText,
    deviceStateText,
    deviceVersionText,
    emulatorCopyText,
    type CopySize,
    type DeviceFailure,
    type DeviceInfo,
    type DevicePlatform,
    type DevicesState,
    type EmulatorCreation,
    type EmulatorInfo,
    type SavedDevice,
  } from "$lib/data/deviceModels";
  import { formatList, formatPercent, formatSize, joined } from "$lib/data/format";
  import { chatListFor } from "$lib/data/chatList.svelte";
  import { KeyGate, keyRefused } from "$lib/data/keyGate.svelte";
  import { sessionLabelOf } from "$lib/data/models";
  import { paneSections } from "$lib/data/paneSections";
  import { fileNameOf } from "$lib/data/paths";
  import { securityKeys } from "$lib/data/securityKeys.svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { transfers } from "$lib/data/transfers.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import PaneHeader from "$lib/screens/chat/PaneHeader.svelte";
  import { pinnedProfile } from "$lib/services/backend.svelte";
  import { devices } from "$lib/services/devices.svelte";
  import { createDevicesApi, type DeviceOutcome } from "$lib/services/devicesApi";
  import { downloadUrl } from "$lib/services/sharedApi";
  import { downloadShared } from "$lib/services/sharedFiles";
  import { sharedUploads, UPLOAD_DIR } from "$lib/services/uploadApi";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import AlertTip from "$lib/ui/AlertTip.svelte";
  import AndroidIcon from "$lib/ui/AndroidIcon.svelte";
  import AppleIcon from "$lib/ui/AppleIcon.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import ConnectionError from "$lib/ui/ConnectionError.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import ListRow from "$lib/ui/ListRow.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import PaneSection from "$lib/ui/PaneSection.svelte";
  import PathPickerDialog from "$lib/ui/PathPickerDialog.svelte";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import RenameDialog from "$lib/ui/RenameDialog.svelte";
  import ScrollCard from "$lib/ui/ScrollCard.svelte";
  import SecurityKeyDialog from "$lib/ui/SecurityKeyDialog.svelte";
  import ServerUnavailable from "$lib/ui/ServerUnavailable.svelte";
  import type { IconSource } from "$lib/ui/icons";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import DeviceFiles from "./DeviceFiles.svelte";
  import DeviceScreen from "./DeviceScreen.svelte";
  import { DeviceBrowsing, deviceViews } from "./deviceViews.svelte";
  import EmulatorCatalogDialog from "./EmulatorCatalogDialog.svelte";
  import PairDialog from "./PairDialog.svelte";
  import SigningDialog from "./SigningDialog.svelte";

  const LIST_FRAME = "flex-1 rounded-panel";
  const ADD_MENU = "add";
  const PACKAGE_TYPES: Record<DevicePlatform, string> = {
    android: ".apk,application/vnd.android.package-archive",
    ios: ".ipa",
  };
  const PLATFORM_ICONS: Record<DevicePlatform, IconSource> = {
    android: AndroidIcon,
    ios: AppleIcon,
  };
  const RETRIED_STATES = new Set([DEVICE_UNTRUSTED, DEVICE_OFFLINE]);
  const DOWNLOADS = new Set(["emulator", "image"]);
  const STAGE_KEYS: Record<string, string> = {
    emulator: "EMULATOR_STAGE_EMULATOR",
    image: "EMULATOR_STAGE_IMAGE",
    unpack: "EMULATOR_STAGE_UNPACK",
    create: "EMULATOR_STAGE_CREATE",
  };

  interface Forgetting {
    id: string;
    name: string;
    returns: boolean;
    serial: string | null;
  }

  interface Renaming {
    id: string;
    name: string;
  }

  const own = pinnedProfile();
  const profile = $derived(own());
  const api = createDevicesApi(own);
  const gate = new KeyGate();

  let pairing = $state<{ saved: SavedDevice | null; failure: DeviceFailure | null } | null>(null);
  const reaching = new SvelteSet<string>();
  let creatingOpen = $state(false);
  let signingOpen = $state(false);
  let failed = $state<{ text: string; on: DevicesState | null } | null>(null);
  let busy = $state(false);
  let menuId = $state<string | null>(null);
  let forgetting = $state<Forgetting | null>(null);
  let copying = $state<{ emulator: EmulatorInfo; temporary: boolean; size: CopySize } | null>(null);
  let deleting = $state<EmulatorInfo | null>(null);
  let renaming = $state<Renaming | null>(null);
  let unlocking = $state(false);
  let rejected = $state(false);
  let packageTarget = $state<DeviceInfo | null>(null);
  let browsing = $state(false);

  const snapshot = $derived(devices.stateOf(profile));
  const listed = $derived(snapshot !== null);
  const locked = $derived(securityKeys.unlocked(profile) === false);
  const view = $derived(deviceViews.of(profile));
  const openedDevice = $derived(
    snapshot?.devices.find((device) => device.serial === view.screen && device.state === DEVICE_READY) ?? null,
  );
  const tools = $derived(snapshot?.tools ?? null);
  const ready = $derived(tools !== null && tools.adb && tools.scrcpy);
  const connected = $derived(snapshot?.devices ?? []);
  const failure = $derived(failed && failed.on === snapshot ? failed.text : null);
  const saved = $derived((snapshot?.saved ?? []).filter((entry) => !entry.connected));
  const emulators = $derived((snapshot?.emulators ?? []).filter((emulator) => !emulator.serial));
  const creation = $derived(snapshot?.creating ?? null);
  const empty = $derived(!connected.length && !saved.length && !emulators.length && !creation);
  const toolsDetail = $derived(tools ? t("DEVICES_TOOLS_DETAIL", formatList(tools.missing), formatSize(tools.download)) : "");

  $effect(() => {
    if (!snapshot && !serverStatus.unavailable) void devices.refresh(profile);
  });

  $effect(() => {
    if (listed && !locked) return devices.connect(profile);
  });

  $effect(() => {
    if (view.screen && snapshot && !openedDevice) untrack(() => deviceViews.show(profile, { screen: null }));
  });

  $effect(() => {
    const top = view.log ? { log: null } : openedDevice ? { screen: null } : null;
    if (!top) return;
    return navigation.intercept(() => {
      deviceViews.show(profile, top);
      return true;
    });
  });

  const run = async <T,>(action: (key: string) => Promise<DeviceOutcome<T>>): Promise<T | null> => {
    failed = null;
    const result = await gate.run(action, profile);
    if (result.ok) return result.value;
    if (!keyRefused(result)) failed = { text: deviceFailureText(result.failure), on: snapshot };
    return null;
  };

  const change = async (action: (key: string) => Promise<DeviceOutcome<DevicesState>>) => {
    const state = await run(action);
    if (state) devices.adopt(profile, state);
  };

  const askKey = () => {
    rejected = false;
    unlocking = true;
  };

  const unlocked = (action: () => void) => () => (locked ? askKey() : action());

  const unlock = async (key: string) => {
    if (!(await devices.refresh(profile, key))) {
      rejected = true;
      return;
    }
    securityKeys.setFor(profile, key);
    unlocking = false;
    rejected = false;
  };

  const askCopy = async (emulator: EmulatorInfo, temporary: boolean) => {
    menuId = null;
    const size = await run((key) => api.copySize(emulator.name, key));
    if (size) copying = { emulator, temporary, size };
  };

  const copyEmulator = async (target: { emulator: EmulatorInfo; temporary: boolean }) => {
    copying = null;
    busy = true;
    await change((key) => api.copyEmulator(target.emulator.name, target.temporary, key));
    busy = false;
  };

  const deleteEmulator = (emulator: EmulatorInfo) => {
    deleting = null;
    return change((key) => api.deleteEmulator(emulator.name, key));
  };

  const creationText = (creating: EmulatorCreation) =>
    creating.failure
      ? joined(t("EMULATOR_CREATE_FAILED"), failureDetail(creating.failure))
      : joined(t(STAGE_KEYS[creating.stage ?? ""] ?? "EMULATOR_STAGE_START"), DOWNLOADS.has(creating.stage ?? "") && formatPercent(creating.progress));

  const emulatorOf = (device: DeviceInfo) => snapshot?.emulators.find((item) => item.name === device.avd);

  const screenshot = async (device: DeviceInfo) => {
    menuId = null;
    busy = true;
    const path = await run((key) => api.screenshot(device.serial, key));
    busy = false;
    if (path) await downloadShared(downloadUrl(path, profile), fileNameOf(path));
  };

  const openLog = (device: DeviceInfo) => {
    menuId = null;
    deviceViews.show(profile, { log: device });
  };

  const pickPackage = (device: DeviceInfo) => {
    menuId = null;
    packageTarget = device;
    browsing = true;
  };

  const install = async (path: string, device: DeviceInfo) => {
    busy = true;
    await run((key) => api.install(device.serial, { project: null, path }, key));
    busy = false;
  };

  const deliver = (path: string) => {
    browsing = false;
    if (packageTarget) void install(path, packageTarget);
  };

  const uploadPackage = async (file: File) => {
    browsing = false;
    busy = true;
    failed = null;
    const path = await transfers.upload(file, UPLOAD_DIR, "keep", sharedUploads(profile));
    busy = false;
    if (path) deliver(path);
    else failed = { text: t("CONNECTION_ERROR"), on: snapshot };
  };

  const disconnect = (device: DeviceInfo) => {
    menuId = null;
    return change((key) => api.disconnect(device.serial, key));
  };

  const share = (device: DeviceInfo) => change((key) => api.share(device.serial, !device.shared, key));

  const prepare = (device: DeviceInfo) => change((key) => api.prepare(device.serial, key));

  const openSigning = () => {
    menuId = null;
    signingOpen = true;
  };

  const installControl = (device: DeviceInfo) => {
    menuId = null;
    if (snapshot?.iosSigning) void prepare(device);
    else signingOpen = true;
  };

  const byCable = (device: DeviceInfo) => device.platform === "android" || device.kind === "usb";

  const browsable = (device: DeviceInfo) => device.platform === "android" && device.state === DEVICE_READY;

  const openFiles = (device: DeviceInfo) => {
    menuId = null;
    deviceViews.show(profile, { files: new DeviceBrowsing(profile, device) });
  };

  const rename = (target: Renaming, name: string) => {
    renaming = null;
    return change((key) => api.rename(target.id, name, key));
  };

  const savedForgetting = (entry: SavedDevice): Forgetting => ({ id: entry.id, name: entry.name, returns: entry.platform === "ios", serial: null });

  const connectedForgetting = (device: DeviceInfo, id: string): Forgetting => ({
    id,
    name: device.name,
    returns: device.kind === "usb" || device.platform === "ios",
    serial: device.kind === "usb" ? null : device.serial,
  });

  const forget = (target: Forgetting) => {
    forgetting = null;
    return change(async (key) => {
      if (target.serial) {
        const dropped = await api.disconnect(target.serial, key);
        if (!dropped.ok) return dropped;
      }
      return api.forget(target.id, key);
    });
  };

  const chats = $derived(chatListFor(profile));

  const workingText = (sessionIds: string[]) =>
    sessionIds.length > 0 &&
    t("IN_USE_BY", formatList(sessionIds.map((id) => t("QUOTED_NAME", sessionLabelOf(chats?.sessions, id)))));

  const subtitleOf = (device: DeviceInfo) =>
    joined(
      deviceStateText(device),
      device.state !== DEVICE_READY && failureDetail(device.detail),
      deviceVersionText(device.platform, device.version),
      deviceKindText(device.kind),
      emulatorCopyText(emulatorOf(device)),
      workingText(device.workingChats),
    );

  const reachable = (entry: SavedDevice) => entry.platform === "android" || !!entry.address;

  const savedSubtitle = (entry: SavedDevice) =>
    joined(entry.model !== entry.name && entry.model, t(reaching.has(entry.id) ? "CONNECTING" : "DEVICE_DISCONNECTED"));

  const openPairing = (saved: SavedDevice | null = null, failure: DeviceFailure | null = null) => {
    pairing = { saved, failure };
  };

  const reach = async (entry: SavedDevice) => {
    if (reaching.has(entry.id)) return;
    if (entry.platform === "android" && !entry.found) return openPairing(entry);
    reaching.add(entry.id);
    const result = await gate.run((key) => api.connectSaved(entry.id, null, key), profile);
    reaching.delete(entry.id);
    if (result.ok) devices.adopt(profile, result.value);
    else if (!keyRefused(result) && !pairing) openPairing(entry, result.failure);
  };

  const emulatorSubtitle = (emulator: EmulatorInfo) =>
    joined(
      emulator.device,
      emulator.api !== null && t("DEVICE_API", emulator.api),
      emulator.size !== null && formatSize(emulator.size),
      emulatorCopyText(emulator),
    );
</script>

{#snippet headerActions()}
  {#if failure}
    <AlertTip label={t("TOOL_FAILED")} text={failure} onSeen={() => (failed = null)} />
  {/if}
  {#if ready}
    <PopupMenu open={menuId === ADD_MENU} onOpenChange={(open) => (menuId = open ? ADD_MENU : null)} label={t("ADD")} align="end">
      {#snippet triggerChild(props)}
        <TooltipIconButton label={t("ADD")} tooltip={false} needsServer {...props}>
          <Plus />
        </TooltipIconButton>
      {/snippet}
      <MenuItem icon={Smartphone} text={t("DEVICE_PAIR")} onclick={unlocked(() => ((menuId = null), openPairing()))} />
      <MenuItem
        icon={MonitorSmartphone}
        text={t("EMULATOR_CREATE")}
        enabled={!creation || !!creation.failure}
        onclick={unlocked(() => ((menuId = null), (creatingOpen = true)))}
      />
    </PopupMenu>
  {/if}
{/snippet}

{#snippet unlockAction()}
  <ActionButton text={t("UNLOCK")} onclick={askKey} />
{/snippet}

{#snippet installAction()}
  <ActionButton text={t("INSTALL")} enabled={!tools?.installing} onclick={() => void change((key) => api.installTools(key))} />
{/snippet}

{#snippet pairAction()}
  <div class="flex flex-wrap justify-center gap-2">
    <ActionButton text={t("DEVICE_PAIR")} onclick={() => openPairing()} />
    <ActionButton text={t("EMULATOR_CREATE")} onclick={() => (creatingOpen = true)} />
  </div>
{/snippet}

{#snippet retryAction()}
  <ActionButton text={t("RETRY")} onclick={() => void devices.refresh(profile)} />
{/snippet}

{#snippet copyItems(emulator: EmulatorInfo)}
  <MenuItem icon={CopyPlus} text={t("EMULATOR_COPY_TEMPORARY")} description={t("EMULATOR_COPY_TEMPORARY_DESC")} enabled={!busy} onclick={() => void askCopy(emulator, true)} />
  <MenuItem icon={CopyPlus} text={t("EMULATOR_COPY_KEPT")} description={t("EMULATOR_COPY_KEPT_DESC")} enabled={!busy} onclick={() => void askCopy(emulator, false)} />
{/snippet}

{#snippet renameItem(target: Renaming)}
  <MenuItem icon={Pencil} text={t("RENAME")} onclick={() => ((menuId = null), (renaming = target))} />
{/snippet}

{#snippet forgetItem(target: Forgetting)}
  <MenuItem icon={Trash} danger text={t("DEVICE_FORGET")} onclick={() => ((menuId = null), (forgetting = target))} />
{/snippet}

{#snippet savedMenu(entry: SavedDevice)}
  <PopupMenu open={menuId === entry.id} onOpenChange={(open) => (menuId = open ? entry.id : null)} label={t("MORE_OPTIONS")} align="end">
    {#snippet triggerChild(props)}
      <TooltipIconButton label={t("MORE_OPTIONS")} tooltip={false} {...props}>
        <EllipsisVertical />
      </TooltipIconButton>
    {/snippet}
    {@render renameItem({ id: entry.id, name: entry.name })}
    {@render forgetItem(savedForgetting(entry))}
  </PopupMenu>
{/snippet}

{#snippet emulatorMenu(emulator: EmulatorInfo)}
  <PopupMenu open={menuId === emulator.name} onOpenChange={(open) => (menuId = open ? emulator.name : null)} label={t("MORE_OPTIONS")} align="end">
    {#snippet triggerChild(props)}
      <TooltipIconButton label={t("MORE_OPTIONS")} tooltip={false} {...props}>
        <EllipsisVertical />
      </TooltipIconButton>
    {/snippet}
    {@render copyItems(emulator)}
    <MenuItem icon={Trash} danger text={t("DELETE")} onclick={() => ((menuId = null), (deleting = emulator))} />
  </PopupMenu>
{/snippet}

{#snippet deviceMenu(device: DeviceInfo)}
  <PopupMenu open={menuId === device.serial} onOpenChange={(open) => (menuId = open ? device.serial : null)} label={t("MORE_OPTIONS")} align="end">
    {#snippet triggerChild(props)}
      <TooltipIconButton label={t("MORE_OPTIONS")} tooltip={false} {...props}>
        <EllipsisVertical />
      </TooltipIconButton>
    {/snippet}
    <MenuItem icon={Camera} text={t("DEVICE_SCREENSHOT")} enabled={!busy} onclick={() => void screenshot(device)} />
    {#if browsable(device)}
      <MenuItem icon={Folder} text={t("FILES")} onclick={() => openFiles(device)} />
    {/if}
    {#if byCable(device)}
      <MenuItem icon={PackagePlus} text={deviceInstallText(device.platform)} enabled={!busy} onclick={() => pickPackage(device)} />
      <MenuItem icon={ScrollText} text={deviceLogText(device.platform)} onclick={() => openLog(device)} />
    {/if}
    {#if device.platform === "ios" && device.kind === "usb"}
      <MenuItem
        icon={Network}
        text={t("DEVICE_SHARE")}
        description={device.shareAddress
          ? joined(device.shareAddress, device.shareCode ? t("DEVICE_SHARE_CODE", device.shareCode) : t("DEVICE_SHARE_LOCKED"))
          : undefined}
        selected={device.shared}
        onclick={() => void share(device)}
      />
      <MenuItem icon={KeyRound} text={t("DEVICE_SIGNING")} onclick={openSigning} />
    {/if}
    {#if device.saved}
      {@render renameItem({ id: device.saved, name: device.name })}
    {/if}
    {#if emulatorOf(device)}
      {@render copyItems(emulatorOf(device)!)}
    {/if}
    {#if device.kind !== "usb"}
      <MenuItem icon={Unplug} danger text={t("DISCONNECT")} onclick={() => void disconnect(device)} />
    {/if}
    {#if device.saved}
      {@render forgetItem(connectedForgetting(device, device.saved))}
    {/if}
  </PopupMenu>
{/snippet}

{#snippet controlMenu(device: DeviceInfo)}
  <PopupMenu open={menuId === device.serial} onOpenChange={(open) => (menuId = open ? device.serial : null)} label={t("DEVICE_INSTALL_CONTROL")} align="end">
    {#snippet triggerChild(props)}
      <TooltipIconButton label={t("DEVICE_INSTALL_CONTROL")} tooltip={false} {...props}>
        <Download />
      </TooltipIconButton>
    {/snippet}
    <MenuItem icon={Download} text={t("DEVICE_INSTALL_CONTROL")} description={t("DEVICE_INSTALL_CONTROL_DESCRIPTION")} enabled={!busy} onclick={() => installControl(device)} />
    <MenuItem icon={PackagePlus} text={deviceInstallText(device.platform)} enabled={!busy} onclick={() => pickPackage(device)} />
    <MenuItem icon={KeyRound} text={t("DEVICE_SIGNING")} onclick={openSigning} />
  </PopupMenu>
{/snippet}

<div class="relative flex h-full min-h-0 flex-col">
  {#if busy || tools?.installing}
    <LinearProgress class="absolute inset-x-0 top-0 z-30" />
  {/if}
  {#if view.files && !view.log}
    <DeviceFiles browsing={view.files} onBack={() => deviceViews.show(profile, { files: null })} />
  {:else if openedDevice && !view.log}
    {const device = $derived(openedDevice)}
    <DeviceScreen
      {device}
      {busy}
      onBack={() => deviceViews.show(profile, { screen: null })}
      onScreenshot={() => void screenshot(device)}
      onFiles={browsable(device) ? () => openFiles(device) : null}
      onInstall={byCable(device) ? () => pickPackage(device) : null}
      onLogcat={byCable(device) ? () => openLog(device) : null}
      onDisconnect={device.kind === "usb" ? null : () => void disconnect(device)}
    />
  {:else if !view.log}
    <PaneHeader title={t("DEVICES")} actions={headerActions} />
    <div class="flex min-h-0 flex-1 flex-col gap-2 px-(--page-inset) pb-(--page-inset)">
      {#if serverStatus.unavailable}
        <ServerUnavailable class="min-h-0 flex-1" />
      {:else if locked}
        <EmptyState icon={Smartphone} text={t("DEVICES_LOCKED")} action={unlockAction} class="min-h-0 flex-1" />
      {:else if !snapshot && !devices.failed(profile)}
        <CenteredProgress class="min-h-0 flex-1" />
      {:else if !snapshot}
        <ConnectionError class="min-h-0 flex-1" />
      {:else if !ready}
        <EmptyState icon={Smartphone} text={t("DEVICES_TOOLS_MISSING")} detail={toolsDetail} action={installAction} class="min-h-0 flex-1" />
      {:else if snapshot.failure}
        <EmptyState icon={Smartphone} text={t("DEVICE_REASON_ADB")} detail={failureDetail(snapshot.failure)} action={retryAction} class="min-h-0 flex-1" />
      {:else if snapshot.scanning}
        <CenteredProgress class="min-h-0 flex-1" />
      {:else if empty}
        <EmptyState
          icon={Smartphone}
          text={t("DEVICES_NONE")}
          detail={[t("DEVICES_NONE_DETAIL"), snapshot.iosFailure && t("DEVICES_IOS_SERVICE")].filter(Boolean).join(" ")}
          action={pairAction}
          class="min-h-0 flex-1"
        />
      {:else}
        <ScrollCard frame={LIST_FRAME} memory={`devices|${profile?.id ?? ""}`}>
          <div class="flex flex-col p-1">
            {#if connected.length}
              <PaneSection id="devices_connected" label={t("DEVICES_CONNECTED")} count={connected.length}>
                {#each connected as device (device.serial)}
                  {const usable = $derived(device.state === DEVICE_READY)}
                  {const missingControl = $derived(device.state === DEVICE_CONTROL)}
                  {const missingTools = $derived(device.state === DEVICE_TOOLS)}
                  <ListRow
                    icon={device.kind === "emulator" ? MonitorSmartphone : Smartphone}
                    iconBadge={PLATFORM_ICONS[device.platform]}
                    title={device.name || t("DEVICE_IPHONE")}
                    subtitle={subtitleOf(device)}
                    dim={!usable && !missingControl && !missingTools}
                    onclick={usable ? () => deviceViews.show(profile, { screen: device.serial }) : undefined}
                  >
                    {#snippet trailing()}
                      {#if usable}
                        {@render deviceMenu(device)}
                      {:else if device.kind === "emulator"}
                        <TooltipIconButton label={t("DISCONNECT")} onclick={() => void disconnect(device)}>
                          <Unplug />
                        </TooltipIconButton>
                      {:else if missingControl}
                        {@render controlMenu(device)}
                      {:else if missingTools}
                        <TooltipIconButton label={t("INSTALL")} enabled={!tools?.installing} onclick={() => void change((key) => api.installTools(key))}>
                          <Download />
                        </TooltipIconButton>
                      {:else if device.platform === "ios" && RETRIED_STATES.has(device.state)}
                        <TooltipIconButton label={t("CONNECT")} onclick={() => void prepare(device)}>
                          <Plug />
                        </TooltipIconButton>
                      {/if}
                    {/snippet}
                  </ListRow>
                {/each}
              </PaneSection>
            {/if}
            {#if saved.length}
              <PaneSection id="devices_saved" label={t("DEVICES_SAVED")} count={saved.length}>
                {#each saved as entry (entry.id)}
                  <ListRow
                    icon={Smartphone}
                    iconBadge={PLATFORM_ICONS[entry.platform]}
                    title={entry.name}
                    subtitle={savedSubtitle(entry)}
                    dim={!reachable(entry)}
                    onclick={reachable(entry) ? () => void reach(entry) : undefined}
                  >
                    {#snippet trailing()}
                      {@render savedMenu(entry)}
                    {/snippet}
                  </ListRow>
                {/each}
              </PaneSection>
            {/if}
            {#if emulators.length || creation}
              <PaneSection id="devices_emulators" label={t("DEVICES_EMULATORS")} count={emulators.length + (creation ? 1 : 0)}>
                {#if creation}
                  <ListRow
                    icon={MonitorSmartphone}
                    iconBadge={AndroidIcon}
                    title={creation.name}
                    subtitle={creationText(creation)}
                    subtitleLines={2}
                  >
                    {#snippet trailing()}
                      <TooltipIconButton
                        label={t(creation.failure ? "CLOSE" : "CANCEL")}
                        onclick={() => void change((key) => api.cancelCreation(key))}
                      >
                        <X />
                      </TooltipIconButton>
                    {/snippet}
                  </ListRow>
                {/if}
                {#each emulators as emulator (emulator.name)}
                  <ListRow
                    icon={MonitorSmartphone}
                    iconBadge={AndroidIcon}
                    title={emulator.label}
                    subtitle={emulatorSubtitle(emulator)}
                    onclick={() => void change((key) => api.startEmulator(emulator.name, key))}
                  >
                    {#snippet trailing()}
                      <TooltipIconButton label={t("START")} onclick={() => void change((key) => api.startEmulator(emulator.name, key))}>
                        <Play />
                      </TooltipIconButton>
                      {@render emulatorMenu(emulator)}
                    {/snippet}
                  </ListRow>
                {/each}
              </PaneSection>
            {/if}
          </div>
        </ScrollCard>
      {/if}
    </div>
  {/if}
</div>

{#if browsing}
  <PathPickerDialog
    mode="file"
    accept={PACKAGE_TYPES[packageTarget?.platform ?? "android"]}
    onUpload={(file) => void uploadPackage(file)}
    onConfirm={deliver}
    onDismiss={() => (browsing = false)}
  />
{/if}

{#if signingOpen}
  <SigningDialog {gate} {api} signing={snapshot?.iosSigning ?? null} onDismiss={() => (signingOpen = false)} />
{/if}

{#if pairing}
  <PairDialog {gate} {api} pairing={snapshot?.pairing ?? null} saved={pairing?.saved} failure={pairing?.failure} onDismiss={() => (pairing = null)} />
{/if}

{#if renaming}
  {const target = $derived(renaming)}
  <RenameDialog initial={target.name} onConfirm={(name) => void rename(target, name)} onDismiss={() => (renaming = null)} />
{/if}

{#if forgetting}
  {const entry = $derived(forgetting)}
  <ConfirmDialog
    title={t("DEVICE_FORGET")}
    text={t(entry.returns ? "DEVICE_FORGET_CONFIRM_RETURNS" : "DEVICE_FORGET_CONFIRM", entry.name)}
    confirmLabel={t("DEVICE_FORGET")}
    danger
    {gate}
    onConfirm={() => void forget(entry)}
    onDismiss={() => (forgetting = null)}
  />
{/if}

{#if copying}
  {const target = $derived(copying)}
  <ConfirmDialog
    title={t("DUPLICATE")}
    text={[
      t("EMULATOR_COPY_CONFIRM", target.emulator.label),
      target.size.limit
        ? t("EMULATOR_COPY_SIZE_LIMIT", formatSize(target.size.size), formatSize(target.size.limit))
        : t("EMULATOR_COPY_SIZE", formatSize(target.size.size)),
      target.size.running && t("EMULATOR_COPY_CLEAN"),
    ]
      .filter(Boolean)
      .join(" ")}
    confirmLabel={t("DUPLICATE")}
    {gate}
    onConfirm={() => void copyEmulator(target)}
    onDismiss={() => (copying = null)}
  />
{/if}

{#if deleting}
  {const target = $derived(deleting)}
  <ConfirmDialog
    title={t("DELETE")}
    text={t("EMULATOR_DELETE_CONFIRM", target.label)}
    confirmLabel={t("DELETE")}
    danger
    {gate}
    onConfirm={() => void deleteEmulator(target)}
    onDismiss={() => (deleting = null)}
  />
{/if}

{#if creatingOpen}
  <EmulatorCatalogDialog
    {api}
    {gate}
    onCreated={(state) => {
      devices.adopt(profile, state);
      paneSections.show("devices_emulators", true);
    }}
    onDismiss={() => (creatingOpen = false)}
  />
{/if}

{#if gate.asking}
  <SecurityKeyDialog rejected={gate.rejected} onConfirm={(key) => gate.confirm(key)} onDismiss={() => gate.dismiss()} />
{/if}

{#if unlocking}
  <SecurityKeyDialog
    title={t("DEVICES_LOCKED")}
    {rejected}
    onConfirm={(key) => void unlock(key)}
    onDismiss={() => {
      unlocking = false;
      rejected = false;
    }}
  />
{/if}
