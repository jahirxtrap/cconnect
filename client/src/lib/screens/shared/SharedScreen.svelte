<script lang="ts">
  import ArrowLeft from "@lucide/svelte/icons/arrow-left";
  import ArrowDownUp from "@lucide/svelte/icons/arrow-down-up";
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import ChevronUp from "@lucide/svelte/icons/chevron-up";
  import { copyText } from "$lib/platform/clipboard";
  import EllipsisVertical from "@lucide/svelte/icons/ellipsis-vertical";
  import Filter from "@lucide/svelte/icons/filter";
  import Link2 from "@lucide/svelte/icons/link-2";
  import Folder from "@lucide/svelte/icons/folder";
  import FolderInput from "@lucide/svelte/icons/folder-input";
  import FolderOpen from "@lucide/svelte/icons/folder-open";
  import FolderClock from "@lucide/svelte/icons/folder-clock";
  import FolderPlus from "@lucide/svelte/icons/folder-plus";
  import Settings2 from "@lucide/svelte/icons/settings-2";
  import PackageOpen from "@lucide/svelte/icons/package-open";
  import RefreshCw from "@lucide/svelte/icons/refresh-cw";
  import Upload from "@lucide/svelte/icons/upload";
  import X from "@lucide/svelte/icons/x";
  import { untrack } from "svelte";
  import { slide } from "svelte/transition";
  import { dismissOpen } from "$lib/app/dismissStack";
  import { openFilePreview } from "$lib/app/filePreview";
  import { navigation } from "$lib/app/navigation.svelte";
  import { chatListFor } from "$lib/data/chatList.svelte";
  import { projectNameOf } from "$lib/data/models";
  import { compareNames, compareText, formatSize, isArchive, visibleName } from "$lib/data/format";
  import { fileNameOf, parentPath } from "$lib/data/paths";
  import {
    FILE_KINDS,
    fileKindOf,
    isPreviewable,
    type FileKind,
  } from "$lib/data/previewKind";
  import { settings } from "$lib/data/settings.svelte";
  import { formatDateShort, formatUntil, formatZoned, MILLIS_PER_SECOND } from "$lib/data/time";
  import { serverSettings } from "$lib/data/serverSettings.svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { Ticker } from "$lib/data/ticker.svelte";
  import { transfers } from "$lib/data/transfers.svelte";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { COMPACT_WIDTH, layout } from "$lib/platform/layout.svelte";
  import { backend, lockedProjectOf } from "$lib/services/backend.svelte";
  import {
    archiveFileUrl,
    sharedApi,
    TEMP_ROLE,
    type ClashPolicy,
    type SharedEntry,
    type TempHolder,
  } from "$lib/services/sharedApi";
  import {
    downloadAllShared,
    openSharedExternally,
    saveSharedItemsAs,
    shareAllShared,
    shareShared,
  } from "$lib/services/sharedFiles";
  import { UPLOAD_DIR } from "$lib/services/uploadApi";
  import { dragTransfer, type SharedFile } from "$lib/app/dragPayload.svelte";
  import { activeScope } from "$lib/app/activeScope.svelte";
  import { isPackFile } from "$lib/design/packs/schema";
  import EnvironmentAction from "$lib/screens/chat/EnvironmentAction.svelte";
  import { offerShared } from "$lib/screens/packs/packIntake";
  import { compactPane, paneRole } from "$lib/screens/chat/paneSurface";
  import { panes } from "$lib/screens/chat/panes.svelte";
  import { mentionInChat } from "$lib/screens/chat/mention";
  import { tabs } from "$lib/screens/chat/tabs.svelte";
  import PaneHeader from "$lib/screens/chat/PaneHeader.svelte";
  import AlertTip from "$lib/ui/AlertTip.svelte";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import Button from "$lib/ui/Button.svelte";
  import ClashDialog from "$lib/ui/ClashDialog.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import DialogActionItem from "$lib/ui/DialogActionItem.svelte";
  import DropOverlay from "$lib/ui/DropOverlay.svelte";
  import { fileDrop } from "$lib/ui/fileDrop";
  import { entryIcon, kindIcon, kindLabel } from "$lib/ui/fileIcons";
  import EmptyState, { NO_RESULTS_ICON } from "$lib/ui/EmptyState.svelte";
  import ServerUnavailable from "$lib/ui/ServerUnavailable.svelte";
  import CompactSwitch from "$lib/ui/CompactSwitch.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import MenuSub from "$lib/ui/MenuSub.svelte";
  import { MENU_ICON_SIZE, TOOLTIP_CLASS } from "$lib/ui/menuSurface";
  import { middleEllipsis } from "$lib/ui/ellipsis";
  import { PREFERENCE_ICON_SIZE, PREFERENCE_ROW_CLASS, PREFERENCE_TRAILING_CLASS } from "$lib/ui/preferenceRow";
  import RowMenuTrigger from "$lib/ui/RowMenuTrigger.svelte";
  import { RowWindow } from "$lib/ui/rowWindow.svelte";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import Pressable from "$lib/ui/Pressable.svelte";
  import RenameDialog from "$lib/ui/RenameDialog.svelte";
  import ScrollCard from "$lib/ui/ScrollCard.svelte";
  import { rememberScroll } from "$lib/ui/scrollMemory";
  import { joinedCorners } from "$lib/ui/joinedCorners";
  import SearchBar, { HEADER_SEARCH_CLASS } from "$lib/ui/SearchBar.svelte";
  import SelectionDot from "$lib/ui/SelectionDot.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import TooltipWrap from "$lib/ui/TooltipWrap.svelte";
  import FileActionItems from "$lib/ui/FileActionItems.svelte";
  import { FILE_ACTION_LOOK, type FileActionEntry, type FileActionId } from "$lib/ui/sharedFileActions";
  import { BAR_ACTION_CLASS, BAR_CARD_CLASS, BAR_DOCK_CLASS, BAR_LABEL_CLASS, BAR_REGION_CLASS } from "$lib/ui/actionBar";
  import PathBar from "$lib/ui/PathBar.svelte";
  import { viewportScrollbar } from "$lib/ui/scrollbar";
  import CompressDialog from "./CompressDialog.svelte";
  import ExpiryDialog from "./ExpiryDialog.svelte";
  import { sharedStore, type FileStore } from "./fileStore.svelte";
  import SharedDialog from "$lib/screens/settings/SharedDialog.svelte";
  import { recallPlace, recallShared, rememberPlace, rememberShared } from "./sharedMemory";
  import { readSharedLocation, syncSharedLocation } from "./sharedUrl";
  import ToolbarAction from "./ToolbarAction.svelte";
  import { clipboardFiles } from "$lib/data/pastedFile";
  import { clipboardImages } from "$lib/platform/pastedContent";
  import { isEditing } from "$lib/data/paneFocus.svelte";
  import { isTouch } from "$lib/platform";
  import { useShortcut } from "$lib/platform/useShortcut.svelte";
  import { LONG_PRESS_MS, TOUCH_SLOP } from "$lib/ui/press";

  type SortKey = "name" | "date" | "type" | "size";
  type TransferKind = "move" | "copy" | "extract";

  interface TransferOp {
    kind: TransferKind;
    paths: string[];
    sourceDir: string;
    folders: string[];
    members?: string[] | null;
    base?: string;
  }

  interface ExtractRequest {
    archive: string;
    members: string[] | null;
    base: string;
    stem: string;
  }

  interface Props {
    store?: FileStore;
  }

  const props: Props = $props();
  const store = untrack(() => props.store) ?? sharedStore();

  const role = paneRole();
  const compact = role !== null;

  let width = $state(0);

  const narrow = $derived(width < COMPACT_WIDTH);

  const SEARCH_DELAY_MS = 300;
  const SLIDE_MS = 150;
  const EXPIRY_TICK_MS = MILLIS_PER_SECOND;
  const HEAD_SELECT_CLASS = "size-4 [&_svg]:size-4";
  const BAR_SHORTCUTS: Partial<Record<FileActionId, string>> = {
    move: "edit.cut",
    copy: "edit.copy",
    delete: "shared.delete",
  };
  const TONE_JOINING =
    "[transition:background-color_var(--default-transition-duration)_var(--default-transition-timing-function),border-radius_0s]";
  const TONE_PARTING =
    "[transition:background-color_var(--default-transition-duration)_var(--default-transition-timing-function),border-radius_0s_var(--default-transition-duration)]";
  const EDGE_ZONE = 96;
  const EDGE_STEP = 24;
  const WIDE_WIDTH = 800;
  const SORT_KEYS: SortKey[] = ["name", "date", "type", "size"];
  const SIZE_COLUMN = "w-24 shrink-0 justify-end text-right";
  const DATE_COLUMN = "w-36 shrink-0";
  const SORT_LABELS: Record<SortKey, string> = {
    name: "SORT_NAME",
    date: "SORT_DATE",
    type: "SORT_TYPE",
    size: "SORT_SIZE",
  };
  const ARCHIVE_SUFFIXES = [
    ".tar.gz",
    ".tar.bz2",
    ".tar.xz",
    ".zip",
    ".7z",
    ".rar",
    ".tar",
    ".tgz",
    ".tbz2",
    ".txz",
  ];

  const watcher = store.watch;
  const initial = compact || !store.shared ? null : readSharedLocation();
  const projectOf = () => (store.shared ? tabs.state.historyProject || "" : "");

  const home = $derived(projectOf());

  let path = $state(initial?.path || store.place?.path || projectOf());
  let archive = $state<string | null>(initial?.archive ?? null);
  let archiveDir = $state(initial?.archiveDir ?? "");
  let entries = $state.raw<SharedEntry[]>([]);
  let loaded = $state(false);
  let unlisted = $state<string | null>(null);
  let selecting = $state(false);
  let selected = $state<string[]>([]);
  let transfer = $state<TransferOp | null>(null);
  let searching = $state(false);
  let searchQuery = $state("");
  let searchResults = $state.raw<SharedEntry[] | null>(null);
  let sortField = $state<SortKey>(settings.sharedSortField as SortKey);
  let sortAscending = $state(settings.sharedSortAscending);
  let hiddenKinds = $state(new Set(settings.sharedHiddenKinds));
  let clashing = $state<string[] | null>(null);
  let uploading = $state<File[] | null>(null);
  let deleting = $state<SharedEntry[] | null>(null);
  let renaming = $state<SharedEntry | null>(null);
  let expiring = $state<TempHolder | null>(null);
  let creatingFolder = $state(false);
  let tempSettings = $state(false);
  let compressing = $state<SharedEntry[] | null>(null);
  let extractRequest = $state<ExtractRequest | null>(null);
  let barMenu = $state(false);
  let actionsMenu = $state(false);
  let rowMenu = $state<{ entry: SharedEntry; anchor: HTMLElement } | null>(null);
  let rowMenuOpen = $state(false);
  let bottomBar = $state(0);
  let pendingUploads = $state<File[]>([]);
  let picker = $state<HTMLInputElement | null>(null);
  let dropTarget = $state<string | null>(null);
  let dragging = $state<string[] | null>(null);
  let pendingFiles: SharedFile[] = [];
  let heldDrag = false;
  let touchGesture = false;
  let dragPoint = $state<{ x: number; y: number } | null>(null);
  let marking = $state(false);
  let list = $state<HTMLDivElement | null>(null);
  let seenUploads = new Set<number>();
  let pressTimer: ReturnType<typeof setTimeout> | null = null;
  let pressOrigin: { x: number; y: number } | null = null;
  let pendingDrag: string[] | null = null;
  let captured: number | null = null;
  let swallowClick = false;
  let anchor = -1;
  let markBase: string[] = [];

  const wide = $derived(!compact && !layout.mobile && width >= WIDE_WIDTH);
  const iconSize = $derived(wide ? MENU_ICON_SIZE : PREFERENCE_ICON_SIZE);
  const inTemp = $derived(archive === null && searchResults === null && watcher.role === TEMP_ROLE);
  const holder = $derived(archive === null ? watcher.holder : null);
  const expiryClock = new Ticker(EXPIRY_TICK_MS, () => inTemp || holder !== null);

  const expiryOf = (entry: SharedEntry) =>
    inTemp && entry.expiresAt !== null ? entry.expiresAt * MILLIS_PER_SECOND : null;

  const sortLabel = (field: SortKey) => t(field === "date" && inTemp ? "EXPIRES_LABEL" : SORT_LABELS[field]);

  const openTempSettings = () => {
    serverSettings.ensure();
    tempSettings = true;
  };

  const saveExpiry = (path: string, expiresAt: number) => {
    expiring = null;
    void sharedApi.setExpiry(path, expiresAt).then(reload);
  };

  const child = (name: string) => (path ? `${path}/${name}` : name);

  const projects = $derived(store.shared ? (chatListFor(backend.active)?.projects ?? []) : []);
  const projectKeys = $derived(new Set(projects.map((item) => item.projectKey)));
  const hiddenKeys = $derived(
    new Set(projects.filter((item) => settings.hiddenProjects.includes(item.projectKey)).map((item) => item.projectKey)),
  );
  const ceiling = $derived(store.shared ? lockedProjectOf(backend.active) : (store.root ?? ""));
  const outage = $derived(store.outage?.() ?? null);
  const failure = $derived(outage ? null : (store.place?.failure ?? null));
  const lobby = $derived(path || archive !== null ? undefined : store.lobby);

  const entryLabel = (path: string, name: string) =>
    store.nameOf?.(path) ?? (projectKeys.has(path) ? projectNameOf(projects, path) : name);

  const pathLabel = (target: string) => entryLabel(target, fileNameOf(target));

  const crumbPath = $derived(archive === null ? path : [archive, archiveDir].filter(Boolean).join("/"));
  const crumbLabel = $derived(store.shared && ceiling ? projectNameOf(projects, ceiling) : null);

  $effect(() => {
    const locked = ceiling;
    if (!locked) return;
    untrack(() => {
      if (path !== locked && !path.startsWith(`${locked}/`)) path = locked;
    });
  });

  $effect(() => {
    if (store.lost?.(path)) untrack(() => (path = ceiling));
  });

  const placeOf = (environment: string | undefined, project: string) => `${store.id}|${environment ?? ""}|${project}`;

  let followed = { environment: backend.active?.id, home: projectOf() };

  $effect(() => {
    const next = { environment: backend.active?.id, home };
    const left = followed;
    const moved = next.environment !== left.environment;
    if (!moved && next.home === left.home) return;
    followed = next;
    if (ceiling && !moved) return;
    untrack(() => {
      if (compact) rememberPlace(placeOf(left.environment, left.home), { path, archive, archiveDir });
      const saved = compact ? recallPlace(placeOf(next.environment, next.home)) : undefined;
      path = saved?.path ?? (ceiling || next.home);
      archive = saved?.archive ?? null;
      archiveDir = saved?.archiveDir ?? "";
      searching = false;
      searchQuery = "";
      exitSelection();
    });
  });
  $effect(() => {
    const target = navigation.sharedTarget;
    if (!target || compact) return;
    navigation.sharedTarget = null;
    untrack(() => {
      const name = fileNameOf(target);
      const opening = isArchive(visibleName(name));
      path = parentPath(target);
      archive = opening ? target : null;
      archiveDir = "";
      searching = false;
      searchQuery = "";
      selecting = !opening;
      selected = opening ? [] : [name];
    });
  });

  const innerChild = (name: string) => (archiveDir ? `${archiveDir}/${name}` : name);

  const archiveStem = (name: string) => {
    const lower = name.toLowerCase();
    const suffix = [...ARCHIVE_SUFFIXES].sort((a, b) => b.length - a.length).find((item) => lower.endsWith(item));
    return suffix ? name.slice(0, -suffix.length) : name;
  };

  const extensionOf = (name: string) => {
    const index = name.lastIndexOf(".");
    return index <= 0 ? "" : name.slice(index + 1).toLowerCase();
  };

  const splitName = (name: string, isDir: boolean) => {
    const extension = isDir ? "" : extensionOf(name);
    return { base: extension ? name.slice(0, -(extension.length + 1)) : name, extension };
  };

  const archiveNameOf = (entry: SharedEntry) => {
    const label = pathLabel(child(entry.file));
    return entry.isDir ? label : splitName(archiveStem(label), false).base;
  };

  const ordered = $derived.by(() => {
    const all = searchResults ?? entries;
    const source = path || !hiddenKeys.size ? all : all.filter((entry) => !hiddenKeys.has(entry.name));
    const list = hiddenKinds.size
      ? source.filter((entry) => entry.isDir || !hiddenKinds.has(fileKindOf(entry.name)))
      : [...source];
    const direction = sortAscending ? 1 : -1;
    const compare = (a: SharedEntry, b: SharedEntry) => {
      if (a.isDir !== b.isDir) return a.isDir ? -1 : 1;
      if (sortField === "date") {
        return direction * (inTemp ? (a.expiresAt ?? 0) - (b.expiresAt ?? 0) : a.modified - b.modified);
      }
      if (sortField === "size") {
        return direction * ((a.isDir ? a.items : a.size) - (b.isDir ? b.items : b.size));
      }
      if (sortField === "type") {
        const byType = compareText(extensionOf(a.name), extensionOf(b.name));
        return direction * (byType || compareText(a.name.toLowerCase(), b.name.toLowerCase()));
      }
      return direction * compareNames(a.name, b.name);
    };
    return list.sort(compare);
  });

  const rowWindow = new RowWindow(() => ordered.length);

  const shownCount = $derived.by(() => {
    const total = (searchResults ?? entries).length;
    return ordered.length === total ? "" : `${ordered.length}/${total}`;
  });

  const selectedSet = $derived(new Set(selected));
  const selectedEntries = $derived(entries.filter((entry) => selectedSet.has(entry.file)));
  const allSelected = $derived(ordered.length > 0 && ordered.every((entry) => selectedSet.has(entry.file)));
  const transferAllowed = $derived(
    transfer !== null &&
      archive === null &&
      !lobby &&
      !transfer.folders.some((folder) => path === folder || path.startsWith(`${folder}/`)) &&
      (transfer.kind !== "move" || path !== transfer.sourceDir),
  );
  const selectionBar = $derived(selecting && (wide || selected.length > 0));
  const docked = $derived(transfer !== null || selectionBar);
  const rowMenus = $derived(transfer === null && !isTouch && !(role !== null && compactPane(role, false)));
  const querying = $derived(searching && searchQuery.trim().length > 0);

  const selectAll = () => {
    selecting = true;
    selected = allSelected ? [] : ordered.map((entry) => entry.file);
  };

  const exitSelection = () => {
    selecting = false;
    selected = [];
  };

  const reload = async () => {
    const current = archive;
    if (current === null) {
      watcher.refresh();
      return;
    }
    const inside = archiveDir;
    const members = await sharedApi.archiveList(current, inside);
    if (archive !== current || archiveDir !== inside) return;
    entries = members ?? [];
    unlisted = members ? null : t("FILE_UNAVAILABLE");
    loaded = true;
  };

  const goUp = () => {
    if (archive !== null && archiveDir) archiveDir = archiveDir.split("/").slice(0, -1).join("/");
    else if (archive !== null) {
      archive = null;
      archiveDir = "";
    } else if (!path) navigation.navigate("/");
    else path = path.split("/").slice(0, -1).join("/");
  };

  const navigateTo = (target: string) => {
    const current = archive;
    if (current !== null && (target === current || target.startsWith(`${current}/`))) {
      archiveDir = target.slice(current.length).replace(/^\/+/, "");
    } else {
      archive = null;
      archiveDir = "";
      path = target;
    }
  };

  const forgetFailure = () => {
    if (store.place) store.place.failure = null;
  };

  const toggleSearch = () => {
    searching = !searching;
    if (!searching) searchQuery = "";
  };

  const search = (value: string) => {
    searchQuery = value;
    searching = value.length > 0;
  };

  const toggle = (name: string) => {
    selected = selected.includes(name) ? selected.filter((item) => item !== name) : [...selected, name];
  };

  const contextSelect = (entry: SharedEntry) => {
    if (touchGesture || transfer) return;
    selecting = true;
    toggle(entry.file);
  };

  const openEntry = (entry: SharedEntry) => {
    if (selecting) {
      toggle(entry.file);
      return;
    }
    if (entry.isDir) {
      if (archive !== null) archiveDir = innerChild(entry.file);
      else {
        path = child(entry.file);
        searching = false;
        searchQuery = "";
      }
      return;
    }
    if (archive !== null) {
      if (isPreviewable(entry.name)) {
        openFilePreview({
          url: archiveFileUrl(archive, innerChild(entry.file)),
          name: entry.name,
          onDelete: null,
        });
      } else if (!transfer) {
        selecting = true;
        selected = [entry.file];
      }
      return;
    }
    if (entry.missing) {
      const relative = child(entry.file);
      openFilePreview({
        url: store.urlOf(relative),
        name: entry.name,
        kind: "text",
        onDelete: () => void store.api.remove(relative).then(reload),
      });
      return;
    }
    if (isPackFile(entry.name)) {
      offerShared(store.urlOf(child(entry.file)), entry.name);
      return;
    }
    if (store.shared && isArchive(entry.name)) {
      archive = child(entry.file);
      archiveDir = "";
      searching = false;
      searchQuery = "";
      return;
    }
    if (isPreviewable(entry.name)) {
      const relative = child(entry.file);
      openFilePreview({
        url: store.urlOf(relative),
        name: entry.name,
        onDelete: () => void store.api.remove(relative).then(reload),
      });
      return;
    }
    if (!transfer) {
      selecting = true;
      selected = [entry.file];
    }
  };

  const finishWith = (items: SharedEntry[]) => {
    if (items.some((entry) => selectedSet.has(entry.file))) exitSelection();
  };

  const startTransfer = (kind: TransferKind, items: SharedEntry[] = selectedEntries) => {
    transfer = {
      kind,
      paths: items.map((entry) => child(entry.file)),
      sourceDir: path,
      folders: items.filter((entry) => entry.isDir).map((entry) => child(entry.file)),
    };
    exitSelection();
  };

  const runTransfer = async (policy: ClashPolicy | null = null) => {
    const op = transfer;
    if (!op) return;
    if (policy === null && op.kind !== "extract") {
      const names = await store.api.clashes(op.paths, path);
      if (names.length) {
        clashing = names;
        return;
      }
    }
    const chosen = policy ?? "keep";
    if (op.kind === "move") await store.api.move(op.paths, path, chosen);
    else if (op.kind === "copy") await store.api.copy(op.paths, path, chosen);
    else {
      await sharedApi.extract(op.paths[0], {
        dest: path,
        intoFolder: false,
        members: op.members,
        base: op.base,
      });
    }
    transfer = null;
    clashing = null;
    await reload();
  };

  const sourceOf = (entry: SharedEntry) => ({
    url: archive === null ? store.urlOf(child(entry.file)) : archiveFileUrl(archive, innerChild(entry.name)),
    name: entry.name,
  });

  const shareEntries = (items: SharedEntry[]) => {
    const files = items.map(sourceOf);
    if (files.length === 1) void shareShared(files[0].url, files[0].name);
    else void shareAllShared(files);
    finishWith(items);
  };

  const saveEntries = (items: SharedEntry[]) => {
    void downloadAllShared(items.map(sourceOf));
    finishWith(items);
  };

  const saveEntriesAs = (items: SharedEntry[]) => {
    void saveSharedItemsAs(items.map(sourceOf));
    finishWith(items);
  };

  const inShared = async (items: SharedEntry[], landed: (files: SharedFile[]) => void) => {
    const save = store.toShared;
    if (!save) return landed(filesOf(items));
    const saving = filesOf(items).map((file) => ({ file, saved: save(file.path) }));
    for (const { file, saved } of saving) {
      const path = await saved;
      if (path) landed([{ ...file, path, name: fileNameOf(path) }]);
    }
  };

  const attachEntries = (items: SharedEntry[]) => {
    const target = panes.focusedTab;
    if (target) void inShared(items, (files) => tabs.stateFor(target).addSharedAttachments(files));
    finishWith(items);
  };

  const saveToShared = (items: SharedEntry[]) => {
    void inShared(items, () => {});
    finishWith(items);
  };

  const mentionEntries = (items: SharedEntry[]) => {
    void store.api
      .absolutePaths(filesOf(items).map((file) => file.path))
      .then((paths) => paths && mentionInChat(...paths));
    finishWith(items);
  };

  const copyPathsOf = (items: SharedEntry[]) => {
    void store.api
      .absolutePaths(items.map((entry) => child(entry.file)))
      .then((paths) => paths && copyText(paths.join("\n")));
    finishWith(items);
  };

  const bringHere = (entry: SharedEntry) => {
    void sharedApi.materialize(child(entry.file)).then(reload);
    finishWith([entry]);
  };

  const viewEntry = (entry: SharedEntry) => {
    const relative = child(entry.file);
    openFilePreview({
      url: sourceOf(entry).url,
      name: entry.name,
      onDelete: archive === null ? () => void store.api.remove(relative).then(reload) : null,
    });
    finishWith([entry]);
  };

  const openExternally = (entry: SharedEntry) => {
    const file = sourceOf(entry);
    void openSharedExternally(file.url, file.name);
    finishWith([entry]);
  };

  const extractArchive = (entry: SharedEntry) => {
    extractRequest = {
      archive: child(entry.file),
      members: null,
      base: "",
      stem: archiveStem(entry.name),
    };
  };

  const extractMembers = (items: SharedEntry[]) => {
    if (archive === null) return;
    extractRequest = {
      archive,
      members: items.map((entry) => innerChild(entry.name)),
      base: archiveDir,
      stem: archiveStem(visibleName(fileNameOf(archive))),
    };
  };

  const actionsFor = (items: SharedEntry[]): FileActionEntry[] => {
    const one = items.length === 1 ? items[0] : null;
    const file = one && !one.isDir ? one : null;
    const files = items.length > 0 && items.every((entry) => !entry.isDir);
    const actions: FileActionEntry[] = [];
    const offer = (id: FileActionId, run: () => unknown, when = true) => {
      if (when) actions.push({ id, run });
    };
    if (archive !== null) {
      offer("extract", () => extractMembers(items));
    } else {
      offer("bring", () => one && bringHere(one), store.shared && !!one?.link && !one.missing);
      offer("extract", () => file && extractArchive(file), store.shared && !!file && isArchive(file.name));
      offer("install", () => file && offerShared(store.urlOf(child(file.file)), file.name), !!file && isPackFile(file.name));
    }
    offer("view", () => file && viewEntry(file), !!file && isPreviewable(file.name));
    offer("external", () => file && openExternally(file), !!file);
    offer("save", () => saveEntries(items), files);
    offer("saveAs", () => saveEntriesAs(items), files);
    offer("share", () => shareEntries(items), files);
    if (archive !== null) return actions;
    offer(
      "expiry",
      () => one && (expiring = { path: child(one.file), expiresAt: one.expiresAt ?? 0 }),
      !!one && expiryOf(one) !== null,
    );
    offer("rename", () => (renaming = one), !!one);
    offer("move", () => startTransfer("move", items));
    offer("copy", () => startTransfer("copy", items));
    offer("compress", () => (compressing = items), store.shared);
    offer("saveToShared", () => saveToShared(items), files && !!store.toShared);
    offer("attach", () => attachEntries(items), filesOf(items).length > 0 && panes.focusedChat.takesAttachments);
    offer("mention", () => mentionEntries(items), store.shared && filesOf(items).length > 0 && !panes.focusedChat.media);
    offer("copyPath", () => copyPathsOf(items));
    offer("delete", () => (deleting = items));
    return actions;
  };

  const rowActions = (items: SharedEntry[]) => actionsFor(items).filter((action) => action.id !== "compress");

  const barIds = $derived<FileActionId[]>(
    archive !== null ? ["extract", "save", "share"] : ["move", "copy", "share", "delete"],
  );

  const barMore = $derived(actionsFor(selectedEntries).filter((action) => !barIds.includes(action.id)));

  const selectSort = (field: SortKey) => {
    sortField = field;
    settings.sharedSortField = sortField;
  };

  const toggleSortDirection = () => {
    sortAscending = !sortAscending;
    settings.sharedSortAscending = sortAscending;
  };

  const sortBy = (field: SortKey) => {
    if (field === sortField) toggleSortDirection();
    else selectSort(field);
  };

  const toggleKind = (kind: FileKind) => {
    const next = new Set(hiddenKinds);
    if (next.has(kind)) next.delete(kind);
    else next.add(kind);
    hiddenKinds = next;
    settings.sharedHiddenKinds = [...next];
  };

  const iconOf = (entry: SharedEntry) =>
    entryIcon(child(entry.name), entry.isDir, projectKeys, store.shared ? UPLOAD_DIR : "", entry.role);


  const rowTone = (isSelected: boolean, dropping: boolean) =>
    dropping ? "bg-accent-soft" : isSelected ? "bg-surface-variant" : "";

  const dateOf = (entry: SharedEntry) => formatDateShort(entry.modified * MILLIS_PER_SECOND);

  const detailOf = (entry: SharedEntry) =>
    entry.isDir ? (store.shared ? plural("ITEM_COUNT", entry.items) : "") : entry.missing ? "" : formatSize(entry.size);


  const rowAt = (x: number, y: number) => {
    const element = document.elementFromPoint(x, y)?.closest<HTMLElement>("[data-row]");
    if (!element) return null;
    return { index: Number(element.dataset.row), name: element.dataset.name ?? "" };
  };

  const scrollEdge = (y: number) => {
    const box = list?.getBoundingClientRect();
    if (!box || !list || !pressOrigin) return;
    if (y > box.bottom - EDGE_ZONE && y > pressOrigin.y + TOUCH_SLOP) list.scrollBy(0, EDGE_STEP);
    else if (y < box.top + EDGE_ZONE && y < pressOrigin.y - TOUCH_SLOP) list.scrollBy(0, -EDGE_STEP);
  };

  const filesOf = (items: SharedEntry[]): SharedFile[] =>
    items
      .filter((entry) => !entry.isDir)
      .map((entry) => ({ path: child(entry.file), name: entry.name, size: entry.size }));

  const sharedSelection = (): SharedFile[] => filesOf(selectedEntries);

  const moved = (event: PointerEvent) =>
    !!pressOrigin && Math.hypot(event.clientX - pressOrigin.x, event.clientY - pressOrigin.y) > TOUCH_SLOP;

  const capture = (pointerId: number) => {
    captured = pointerId;
    list?.setPointerCapture(pointerId);
  };

  const endGesture = () => {
    if (pressTimer !== null) clearTimeout(pressTimer);
    if (captured !== null && list?.hasPointerCapture(captured)) list.releasePointerCapture(captured);
    pressTimer = null;
    pressOrigin = null;
    pendingDrag = null;
    pendingFiles = [];
    heldDrag = false;
    captured = null;
    anchor = -1;
    markBase = [];
    marking = false;
    dragging = null;
    dragPoint = null;
    dropTarget = null;
  };

  const onPointerDown = (event: PointerEvent) => {
    swallowClick = false;
    touchGesture = event.pointerType === "touch";
    if (transfer || (event.pointerType === "mouse" && event.button !== 0)) return;
    const row = rowAt(event.clientX, event.clientY);
    if (!row) return;
    pressOrigin = { x: event.clientX, y: event.clientY };
    if (selected.includes(row.name)) {
      if (archive !== null) return;
      if (event.pointerType !== "touch") {
        pendingDrag = selectedEntries.map((entry) => child(entry.file));
        pendingFiles = sharedSelection();
        return;
      }
      const held = event.pointerId;
      pressTimer = setTimeout(() => {
        pressTimer = null;
        heldDrag = true;
        pendingDrag = selectedEntries.map((entry) => child(entry.file));
        pendingFiles = sharedSelection();
        capture(held);
      }, LONG_PRESS_MS);
      return;
    }
    const entry = ordered.find((item) => item.file === row.name);
    if (archive === null && event.pointerType !== "touch" && entry) {
      pendingDrag = [child(entry.file)];
      pendingFiles = filesOf([entry]);
    }
    const pointerId = event.pointerId;
    pressTimer = setTimeout(() => {
      pressTimer = null;
      pendingDrag = null;
      pendingFiles = [];
      anchor = row.index;
      markBase = selecting ? selected : [];
      marking = true;
      selecting = true;
      selected = [...new Set([...markBase, row.name])];
      capture(pointerId);
    }, LONG_PRESS_MS);
  };

  const onPointerMove = (event: PointerEvent) => {
    if (pressTimer !== null && moved(event)) {
      clearTimeout(pressTimer);
      pressTimer = null;
      if (!pendingDrag) pressOrigin = null;
    }
    if (pendingDrag && !dragging && moved(event)) {
      dragging = pendingDrag;
      if (store.shared) dragTransfer.begin({ kind: "shared", files: pendingFiles });
      capture(event.pointerId);
    }
    if (dragging) {
      dragTransfer.track(event.clientX, event.clientY);
      const row = dragTransfer.over ? null : rowAt(event.clientX, event.clientY);
      const entry = row ? ordered.find((item) => item.file === row.name) : null;
      dropTarget = entry?.isDir && !dragging.includes(child(entry.file)) ? entry.file : null;
      dragPoint = { x: event.clientX, y: event.clientY };
      scrollEdge(event.clientY);
      return;
    }
    if (!marking || anchor < 0) return;
    const row = rowAt(event.clientX, event.clientY);
    if (row) {
      const [from, to] = row.index >= anchor ? [anchor, row.index] : [row.index, anchor];
      selected = [...new Set([...markBase, ...ordered.slice(from, to + 1).map((entry) => entry.file)])];
    }
    scrollEdge(event.clientY);
  };

  const onPointerUp = () => {
    const sources = dragging;
    const target = dropTarget;
    swallowClick = marking || dragging !== null || heldDrag;
    const handed = dragTransfer.release();
    endGesture();
    if (handed) {
      exitSelection();
      return;
    }
    if (!sources?.length || !target) return;
    exitSelection();
    void store.api.move(sources, child(target)).then(reload);
  };

  const onClickCapture = (event: MouseEvent) => {
    if (!swallowClick) return;
    swallowClick = false;
    event.preventDefault();
    event.stopPropagation();
  };

  const engaged = $derived(
    activeScope() === "shared" && (role === null || (navigation.chatActive && panes.focused === role)),
  );

  $effect(() => (role ? panes.claimScope(role, "shared") : undefined));

  const shortcutsEnabled = $derived(
    engaged &&
      !searching &&
      renaming === null &&
      !creatingFolder &&
      deleting === null &&
      extractRequest === null &&
      compressing === null &&
      !navigation.previewOverlay &&
      !panes.previewing,
  );

  const cancelMode = () => {
    if (panes.previewing || navigation.preview !== null) return false;
    if (selecting) {
      exitSelection();
      return true;
    }
    if (searching) {
      searching = false;
      searchQuery = "";
      return true;
    }
    if (transfer) {
      transfer = null;
      return true;
    }
    return false;
  };

  const stepUp = () => {
    if (panes.previewing || navigation.preview !== null) return false;
    if (archive !== null || (path && path !== (ceiling || home))) {
      goUp();
      return true;
    }
    store.onBack?.();
    return !!store.onBack;
  };

  const stepBack = () => (isTouch ? cancelMode() || stepUp() : stepUp() || cancelMode());

  const onKeydown = (event: KeyboardEvent) => {
    if (!engaged || dismissOpen()) return;
    const active = document.activeElement;
    if (active instanceof HTMLInputElement || active instanceof HTMLTextAreaElement) return;
    if (event.key === "Escape") {
      if (cancelMode()) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }
      return;
    }
  };

  const startIfAllowed = (mode: "copy" | "move") => {
    if (!shortcutsEnabled || archive !== null || !selected.length) return false;
    startTransfer(mode);
  };

  const useSharedShortcut = (id: string, handler: () => boolean | void) => useShortcut(id, handler, undefined, "shared");

  useSharedShortcut("edit.selectAll", () => {
    if (!shortcutsEnabled || isEditing() || !entries.length) return false;
    selectAll();
  });
  useSharedShortcut("edit.copy", () => startIfAllowed("copy"));
  useSharedShortcut("edit.cut", () => startIfAllowed("move"));
  useSharedShortcut("edit.paste", () => {
    if (!shortcutsEnabled || !transfer || !transferAllowed) return false;
    void runTransfer();
  });
  useShortcut("shared.delete", () => {
    if (!selected.length) return false;
    deleting = selectedEntries;
  });

  const onPaste = (event: ClipboardEvent) => {
    if (!shortcutsEnabled || archive !== null || transfer || outage || lobby) return;
    const files = clipboardFiles(event.clipboardData);
    if (files.length) {
      event.preventDefault();
      pendingUploads = files;
    } else if (!event.clipboardData?.getData("text/plain")) {
      void clipboardImages().then((images) => {
        if (images.length) pendingUploads = images;
      });
    }
  };

  $effect(() => {
    window.addEventListener("keydown", onKeydown, true);
    window.addEventListener("paste", onPaste);
    return () => {
      window.removeEventListener("keydown", onKeydown, true);
      window.removeEventListener("paste", onPaste);
    };
  });

  $effect(() => (engaged ? navigation.intercept(stepBack) : undefined));

  $effect(() => {
    watcher.connect();
    return () => watcher.close();
  });

  let wasOut = false;

  $effect(() => {
    const out = outage !== null;
    if (wasOut && !out) untrack(() => (forgetFailure(), void reload()));
    wasOut = out;
  });

  $effect(() => {
    if (compact) return;
    layout.bottomInset = docked ? bottomBar : 0;
    return () => (layout.bottomInset = 0);
  });

  $effect(() => {
    if (list) return rememberScroll(list, `shared|${slot}`);
  });

  $effect(() => {
    const element = list;
    if (!element) return;
    const block = (event: TouchEvent) => {
      if (marking || dragging) event.preventDefault();
    };
    element.addEventListener("touchmove", block, { passive: false });
    return () => element.removeEventListener("touchmove", block);
  });

  $effect(() => {
    if (!compact) syncSharedLocation({ path, archive, archiveDir });
  });

  $effect(() => {
    if (store.place) store.place.path = path;
  });

  $effect(() => {
    void backend.activeId;
    untrack(() => (transfer = null));
  });

  let listed = "";

  const remember = () => {
    if (compact && listed && loaded && unlisted === null) rememberShared(listed, entries);
  };

  $effect(() => () => untrack(remember));

  const slot = $derived(`${store.id}|${backend.activeId ?? ""}|${archive ?? ""}|${archiveDir}|${path}`);

  $effect(() => {
    const current = archive;
    const target = slot;
    untrack(() => {
      remember();
      listed = target;
      exitSelection();
      endGesture();
      const saved = compact ? recallShared(target) : undefined;
      entries = saved ?? [];
      unlisted = null;
      loaded = saved !== undefined;
    });
    watcher.watch(current === null ? path : current.split("/").slice(0, -1).join("/"));
    if (current !== null) void reload();
  });

  $effect(() => {
    const live = watcher.entries;
    const refused = watcher.refused ?? null;
    if (!live) return;
    if (archive === null) {
      entries = live;
      unlisted = refused;
      loaded = true;
    } else {
      void reload();
    }
  });

  $effect(() => {
    const query = searchQuery.trim();
    if (!searching || !query) {
      searchResults = null;
      return;
    }
    const target = path;
    const timer = setTimeout(() => {
      void store.api.search(target, query).then((result) => {
        if (searching && searchQuery.trim() === query && path === target) searchResults = result;
      });
    }, SEARCH_DELAY_MS);
    return () => clearTimeout(timer);
  });

  $effect(() => {
    void path;
    seenUploads = new Set(untrack(() => transfers.finished).map((item) => item.id));
  });

  $effect(() => {
    const finished = transfers.finished;
    const fresh = finished.filter((item) => !seenUploads.has(item.id));
    seenUploads = new Set(finished.map((item) => item.id));
    const here = untrack(() => path);
    const landed = (item: (typeof finished)[number]) =>
      item.kind === "upload" && item.status === "done" && item.place === store.uploads.key && item.dir === here;
    if (fresh.some(landed)) {
      void reload();
    }
  });
</script>

{#snippet selectAllAction(inHead = false)}
  <TooltipIconButton
    label={t(allSelected ? "DESELECT_ALL" : "SELECT_ALL")}
    shortcut="edit.selectAll"
    enabled={ordered.length > 0}
    onclick={selectAll}
    class={inHead ? HEAD_SELECT_CLASS : ""}
  >
    <SelectionDot selected={allSelected} size={inHead ? iconSize : compact ? 18 : 24} />
  </TooltipIconButton>
{/snippet}

{#snippet cancelAction(inBar = false)}
  <TooltipIconButton label={t("CANCEL")} onclick={exitSelection} class={inBar ? BAR_ACTION_CLASS : ""}>
    <X />
  </TooltipIconButton>
{/snippet}

{#snippet moreMenu()}
  <PopupMenu
    open={barMenu}
    onOpenChange={(value) => (barMenu = value)}
    label={t("MORE_OPTIONS")}
  >
    {#snippet triggerChild(props)}
      <TooltipIconButton label={t("MORE_OPTIONS")} enabled={!outage} {...props}>
        <EllipsisVertical />
      </TooltipIconButton>
    {/snippet}
    {#if !lobby}
      {@render listOptions()}
    {:else if store.lobbyOptions}
      {@render store.lobbyOptions()}
    {/if}
    {#if inTemp}
      <MenuItem text={t("TEMP_SETTINGS")} icon={Settings2} needsServer onclick={openTempSettings} />
    {/if}
    {#if !store.shared}
      <MenuItem text={t("REFRESH")} icon={RefreshCw} needsServer onclick={() => void reload()} />
    {/if}
  </PopupMenu>
{/snippet}

{#snippet listOptions()}
  <MenuSub text={t("SORT_BY")} icon={ArrowDownUp}>
    {#each SORT_KEYS as key (key)}
      <MenuItem
        text={sortLabel(key)}
        selected={key === sortField}
        closeOnSelect={false}
        onclick={() => selectSort(key)}
      />
    {/each}
    <MenuItem text={t("SORT_ASCENDING")} closeOnSelect={false} onclick={toggleSortDirection}>
      {#snippet trailing()}
        <CompactSwitch checked={sortAscending} onCheckedChange={toggleSortDirection} />
      {/snippet}
    </MenuItem>
  </MenuSub>
  <MenuSub text={t("SHOW_KINDS")} icon={Filter}>
    {#each FILE_KINDS as kind (kind)}
      <MenuItem
        text={t(kindLabel(kind))}
        icon={kindIcon(kind)}
        closeOnSelect={false}
        onclick={() => toggleKind(kind)}
      >
        {#snippet trailing()}
          <CompactSwitch checked={!hiddenKinds.has(kind)} onCheckedChange={() => toggleKind(kind)} />
        {/snippet}
      </MenuItem>
    {/each}
  </MenuSub>
  {#if archive === null}
    <MenuItem
      text={t("NEW_FOLDER")}
      icon={FolderPlus}
      needsServer
      onclick={() => (creatingFolder = true)}
    />
  {/if}
{/snippet}

{#snippet browseActions()}
  {#if failure}
    <AlertTip label={t("TOOL_FAILED")} text={failure} onSeen={forgetFailure} />
  {/if}
  {#if !transfer && archive === null && !lobby}
    <TooltipIconButton
      label={t("UPLOAD_FILES")}
      needsServer
      enabled={!outage}
      onclick={() => picker?.click()}
    >
      <Upload />
    </TooltipIconButton>
  {/if}
  {#if store.shared}
    <EnvironmentAction />
  {/if}
  {@render moreMenu()}
{/snippet}

{#snippet headerSearch()}
  {#if archive === null && !lobby}
    <SearchBar value={searchQuery} oninput={search} placeholder={t("SEARCH")} class={HEADER_SEARCH_CLASS} />
  {/if}
{/snippet}

{#snippet linkNote(entry: SharedEntry, className: string)}
  {@const LinkIcon = entry.missing ? X : Link2}
  <span class="flex min-w-0 items-baseline gap-1.5 text-caption {entry.missing ? 'text-red' : 'text-faint'} {className}">
    <LinkIcon size={12} class="shrink-0 self-center" />
    <span class="truncate">{entry.missing ? t("LINK_MISSING") : entry.link}</span>
  </span>
{/snippet}

{#snippet entryLine(entry: SharedEntry, index: number)}
  {@const isSelected = selectedSet.has(entry.file)}
  {@const dropping = dropTarget === entry.file}
  {@const Icon = iconOf(entry)}
  {@const expires = expiryOf(entry)}
  {@const until = expires === null ? null : formatUntil(expires, expiryClock.now)}
  {@const corners = isSelected
    ? joinedCorners(selectedSet.has(ordered[index - 1]?.file), selectedSet.has(ordered[index + 1]?.file))
    : joinedCorners(false, false)}
  <div
    data-row={index}
    data-name={entry.file}
    class="group flex items-center gap-2 {isSelected ? TONE_JOINING : TONE_PARTING} {corners} {rowTone(
      isSelected,
      dropping,
    )} {isSelected || dropping ? '' : 'hover:bg-hover'}"
  >
    <Pressable
      onclick={() => openEntry(entry)}
      oncontextmenu={() => contextSelect(entry)}
      hover={false}
      class="min-w-0 flex-1 {wide ? 'flex min-h-8 w-full items-center gap-2 rounded-md px-3 py-1.5' : PREFERENCE_ROW_CLASS}"
    >
      {#if selecting}
        <SelectionDot selected={isSelected} size={iconSize} />
      {/if}
      <Icon size={iconSize} class="shrink-0 text-on-surface-variant" />
      <span class="flex min-w-0 flex-1 {wide ? 'items-baseline gap-2' : 'flex-col'}">
        <span
          use:middleEllipsis={entryLabel(child(entry.file), entry.name)}
          class="max-w-full overflow-hidden whitespace-nowrap text-body-md {wide ? 'shrink-0' : ''}"
        ></span>
        {#if entry.link || entry.missing}
          {@render linkNote(entry, wide ? "flex-1" : "")}
        {:else if !wide}
          <span class="truncate text-caption text-faint">{until === null ? dateOf(entry) : t("DELETES_WHEN", until)}</span>
        {/if}
      </span>
      {#if wide}
        <span class="{SIZE_COLUMN} text-body-sm text-on-surface-variant">{detailOf(entry)}</span>
        {#if expires !== null && until !== null && !isTouch}
          <TooltipWrap label={formatZoned(expires)} class="{DATE_COLUMN} truncate text-body-sm text-on-surface-variant">
            {until}
          </TooltipWrap>
        {:else}
          <span class="{DATE_COLUMN} truncate text-body-sm text-on-surface-variant">{until ?? dateOf(entry)}</span>
        {/if}
      {:else}
        <span class="shrink-0 text-caption text-faint">{detailOf(entry)}</span>
      {/if}
    </Pressable>
    {#if rowMenus}
      <div class={PREFERENCE_TRAILING_CLASS} role="presentation" onpointerdown={(event) => event.stopPropagation()}>
        <RowMenuTrigger
          open={rowMenuOpen && rowMenu?.entry.file === entry.file}
          shown={isSelected}
          onOpen={(anchor) => {
            rowMenu = { entry, anchor };
            rowMenuOpen = true;
          }}
          onClose={() => (rowMenuOpen = false)}
        />
      </div>
    {/if}
  </div>
{/snippet}

{#snippet columnsHead()}
  <div class="sticky top-0 z-10 flex h-8 shrink-0 items-center gap-2 bg-card px-3 text-label-md text-on-surface-variant select-none">
    {@render selectAllAction(true)}
    {#if selecting}
      <span class="shrink-0" style="width: {iconSize}px"></span>
    {/if}
    {@render column("name", "min-w-0 flex-1")}
    {@render column("size", SIZE_COLUMN)}
    {@render column("date", DATE_COLUMN)}
    {#if rowMenus}
      <span class={PREFERENCE_TRAILING_CLASS}></span>
    {/if}
  </div>
{/snippet}

{#snippet column(field: SortKey, className: string)}
  <button
    type="button"
    onclick={() => sortBy(field)}
    class="flex cursor-pointer items-center gap-1 transition-colors hover:text-on-surface {field === sortField
      ? 'text-on-surface'
      : ''} {className}"
  >
    <span class="truncate">{sortLabel(field)}</span>
    {#if field === sortField}
      {#if sortAscending}
        <ChevronUp size={14} class="shrink-0" />
      {:else}
        <ChevronDown size={14} class="shrink-0" />
      {/if}
    {/if}
  </button>
{/snippet}

{#snippet selectionActions()}
  {@const available = actionsFor(selectedEntries)}
  {#each barIds as id (id)}
    {@const action = available.find((item) => item.id === id)}
    {@const look = FILE_ACTION_LOOK[id]}
    <ToolbarAction
      {narrow}
      shortcut={BAR_SHORTCUTS[id]}
      icon={look.icon}
      label={t(look.label)}
      danger={id === "delete"}
      enabled={!!action}
      onclick={() => void action?.run()}
    />
  {/each}
  {#if barMore.length}
    <PopupMenu
      open={actionsMenu}
      onOpenChange={(value) => (actionsMenu = value)}
      label={t("MORE_OPTIONS")}
      side="top"
    >
      {#snippet triggerChild(props)}
        <TooltipIconButton label={t("MORE_OPTIONS")} class={BAR_ACTION_CLASS} {...props}>
          <EllipsisVertical />
        </TooltipIconButton>
      {/snippet}
      <FileActionItems actions={barMore} />
    </PopupMenu>
  {/if}
{/snippet}

<div
  bind:clientWidth={width}
  class="flex h-full min-h-0 flex-col"
  role="application"
  aria-label={store.title}
>
  {#if compact}
    <PaneHeader
      title={selecting ? plural("ITEM_COUNT", selected.length) : store.title}
      leading={selecting ? selectAllAction : undefined}
      actions={selecting ? cancelAction : browseActions}
      onBack={selecting ? undefined : store.onBack}
    />
  {:else if selecting && !wide}
    <AppTopBar title={plural("ITEM_COUNT", selected.length)}>
      {#snippet navigationIcon()}
        {@render selectAllAction()}
      {/snippet}
      {#snippet actions()}
        {@render cancelAction()}
      {/snippet}
    </AppTopBar>
  {:else}
    <AppTopBar
      title={store.title}
      server
      search={wide ? headerSearch : undefined}
      actions={browseActions}
    >
      {#snippet navigationIcon()}
        <TooltipIconButton label={t("BACK")} onclick={() => navigation.back()}>
          <ArrowLeft />
        </TooltipIconButton>
      {/snippet}
    </AppTopBar>
  {/if}

  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div
    class="relative flex min-h-0 flex-1 flex-col"
    use:fileDrop={{
      accepts: () => archive === null && !outage && !lobby,
      drop: (files) => {
        pendingUploads = files;
      },
    }}
  >
    <DropOverlay />
    <PathBar
      path={crumbPath}
      root={ceiling}
      rootIcon={store.rootIcon}
      label={crumbLabel}
      nameOf={entryLabel}
      searching={searching && !wide}
      {narrow}
      count={shownCount}
      query={searchQuery}
      searchable={archive === null && !wide && !lobby}
      onQueryChange={(value) => (searchQuery = value)}
      onToggleSearch={toggleSearch}
      onNavigate={navigateTo}
    />

    <div class="flex min-h-0 flex-1 flex-col">
      {#if serverStatus.unavailable}
        <div class="flex min-h-0 flex-1 flex-col px-(--page-inset)">
          <ServerUnavailable class="flex-1" />
        </div>
      {:else if outage}
        <div class="flex min-h-0 flex-1 flex-col px-(--page-inset)">
          <EmptyState icon={outage.icon} text={outage.text} detail={outage.detail} class="flex-1" />
        </div>
      {:else if lobby}
        <div use:viewportScrollbar class="flex min-h-0 flex-1 flex-col overflow-y-auto px-(--page-inset)">
          {@render lobby(navigateTo)}
        </div>
      {:else}
        <div class="flex min-h-0 flex-1 flex-col px-(--page-inset)">
          {#if holder}
            {@const expires = holder.expiresAt * MILLIS_PER_SECOND}
            <TooltipWrap label={formatZoned(expires)} class="mb-2 flex shrink-0 self-start">
              <Pressable
                onclick={() => (expiring = holder)}
                class="flex min-w-0 items-center gap-2 rounded-md px-2.5 {narrow
                  ? 'h-6'
                  : 'h-7'} text-body-sm text-on-surface-variant"
              >
                <FolderClock size={14} class="shrink-0" />
                <span class="truncate">{t("FOLDER_DELETES_WHEN", formatUntil(expires, expiryClock.now))}</span>
              </Pressable>
            </TooltipWrap>
          {/if}
          <ScrollCard
            bind:scroller={list}
            frame="flex-1 rounded-panel"
            role="presentation"
            onpointerdown={onPointerDown}
            onpointermove={onPointerMove}
            onpointerup={onPointerUp}
            onpointercancel={endGesture}
            onclickcapture={onClickCapture}
            class="flex flex-col [scrollbar-gutter:stable] {marking || dragging ? 'touch-none select-none' : ''}"
          >
            {#if wide}
              {@render columnsHead()}
            {/if}
            {#if ordered.length}
              <div use:rowWindow.track style={rowWindow.style} class="shrink-0">
                {#each rowWindow.slice(ordered) as entry, offset (entry.file)}
                  {@render entryLine(entry, rowWindow.start + offset)}
                {/each}
              </div>
            {:else}
              <EmptyState
                loading={!loaded}
                icon={querying && unlisted === null ? NO_RESULTS_ICON : FolderOpen}
                text={unlisted ?? t(querying ? "NO_RESULTS" : "NO_FILES")}
                class="flex-1"
              />
            {/if}
          </ScrollCard>
        </div>
        {#if rowMenu}
          <PopupMenu
            open={rowMenuOpen}
            onOpenChange={(open) => (rowMenuOpen = open)}
            anchor={rowMenu.anchor}
            label={t("MORE_OPTIONS")}
          >
            <FileActionItems
              actions={rowActions(selectedSet.has(rowMenu.entry.file) ? selectedEntries : [rowMenu.entry])}
            />
          </PopupMenu>
        {/if}
      {/if}
    </div>

    <div bind:clientHeight={bottomBar} class={BAR_REGION_CLASS}>
      {#if transfer}
        <div transition:slide={{ duration: SLIDE_MS }} class={BAR_DOCK_CLASS}>
          <div class="flex items-center gap-2 rounded-panel bg-card p-1 {narrow ? '' : 'justify-end'}">
            <Button onclick={() => (transfer = null)} variant="outlined" class={narrow ? "grow basis-0" : ""}>
              {t("CANCEL")}
            </Button>
            <Button onclick={() => void runTransfer()} enabled={transferAllowed} class={narrow ? "grow basis-0" : ""}>
              {transfer.kind === "move" ? t("MOVE_HERE") : transfer.kind === "copy" ? t("COPY_HERE") : t("EXTRACT_HERE")}
            </Button>
          </div>
        </div>
      {:else if selectionBar}
        <div transition:slide={{ duration: SLIDE_MS }} class={BAR_DOCK_CLASS}>
          <div class={BAR_CARD_CLASS}>
            {#if wide}
              <p class={BAR_LABEL_CLASS}>{plural("ITEM_COUNT", selected.length)}</p>
            {/if}
            {#if selected.length}
              <div class="flex min-w-0 items-center justify-end {wide ? '' : 'flex-1'}">
                {@render selectionActions()}
              </div>
            {/if}
            {#if wide}
              {@render cancelAction(true)}
            {/if}
          </div>
        </div>
      {/if}
    </div>
  </div>
</div>

{#if dragging && dragPoint}
  <div
    style="left: {dragPoint.x + 12}px; top: {dragPoint.y + 12}px"
    class="pointer-events-none fixed z-50 {TOOLTIP_CLASS}"
  >
    {plural("ITEM_COUNT", dragging.length)}
  </div>
{/if}

<input
  bind:this={picker}
  type="file"
  multiple
  onchange={(event) => {
    const input = event.currentTarget as HTMLInputElement;
    pendingUploads = Array.from(input.files ?? []);
    input.value = "";
  }}
  class="hidden"
/>

{#if pendingUploads.length}
  {@const files = pendingUploads}
  <ConfirmDialog
    title={t("UPLOAD_FILES")}
    text={plural("UPLOAD_CONFIRM", files.length)}
    confirmLabel={t("UPLOAD")}
    onConfirm={() => {
      const taken = new Set(entries.map((entry) => entry.name));
      const clashes = files.filter((file) => taken.has(file.name));
      if (clashes.length) {
        uploading = files;
        clashing = clashes.map((file) => file.name);
      } else {
        files.forEach((file) => transfers.upload(file, path, "keep", store.uploads));
      }
      pendingUploads = [];
    }}
    onDismiss={() => (pendingUploads = [])}
  />
{/if}

{#if clashing}
  <ClashDialog
    names={clashing}
    onChoose={(policy) => {
      const files = uploading;
      clashing = null;
      if (!files) {
        void runTransfer(policy);
        return;
      }
      uploading = null;
      files.forEach((file) => transfers.upload(file, path, policy, store.uploads));
    }}
    onDismiss={() => {
      clashing = null;
      uploading = null;
    }}
  />
{/if}

{#if deleting?.length}
  {@const items = deleting}
  <ConfirmDialog
    title={t("DELETE")}
    text={items.length === 1
      ? t(items[0].link ? "DELETE_LINK_CONFIRM" : "DELETE_FILE_CONFIRM", items[0].name)
      : t("DELETE_ITEMS_CONFIRM", items.length)}
    confirmLabel={t("DELETE")}
    danger
    onConfirm={() => {
      const chosen = items;
      deleting = null;
      finishWith(chosen);
      void Promise.all(chosen.map((entry) => store.api.remove(child(entry.file)))).then(reload);
    }}
    onDismiss={() => (deleting = null)}
  />
{/if}

{#if renaming}
  {@const entry = renaming}
  {@const { base, extension } = splitName(entry.name, entry.isDir)}
  <RenameDialog
    initial={base}
    suffix={extension ? `.${extension}` : null}
    errorOf={(input) => {
      const full = extension ? `${input.trim()}.${extension}` : input.trim();
      return full !== entry.name && entries.some((item) => item.name.toLowerCase() === full.toLowerCase())
        ? t("ALREADY_EXISTS")
        : null;
    }}
    onConfirm={(input) => {
      const target = entry;
      const full = extension ? `${input.trim()}.${extension}` : input.trim();
      renaming = null;
      finishWith([target]);
      void store.api.rename(child(target.file), full).then(reload);
    }}
    onDismiss={() => (renaming = null)}
  />
{/if}

{#if expiring}
  {@const { path: target, expiresAt: current } = expiring}
  <ExpiryDialog
    name={fileNameOf(target)}
    expiresAt={current}
    onConfirm={(expiresAt) => saveExpiry(target, expiresAt)}
    onDismiss={() => (expiring = null)}
  />
{/if}

{#if tempSettings && serverSettings.snapshot}
  {@const snapshot = serverSettings.snapshot}
  <SharedDialog
    days={snapshot.tempDays}
    choices={snapshot.tempDayChoices}
    onConfirm={(temp_days) => {
      tempSettings = false;
      void serverSettings.update({ temp_days });
    }}
    onDismiss={() => (tempSettings = false)}
  />
{/if}

{#if creatingFolder}
  <RenameDialog
    initial=""
    title={t("NEW_FOLDER")}
    confirmLabel={t("CREATE")}
    errorOf={(input) =>
      entries.some((item) => item.name.toLowerCase() === input.trim().toLowerCase()) ? t("ALREADY_EXISTS") : null}
    onConfirm={(name) => {
      creatingFolder = false;
      void store.api.mkdir(child(name.trim())).then(reload);
    }}
    onDismiss={() => (creatingFolder = false)}
  />
{/if}

{#if compressing}
  {@const items = compressing}
  <CompressDialog
    defaultName={items.length === 1 ? archiveNameOf(items[0]) : pathLabel(path) || t("SHARED").toLowerCase()}
    onConfirm={(name, format) => {
      const chosen = items;
      compressing = null;
      void sharedApi.compress(chosen.map((entry) => child(entry.file)), format, name).then(() => {
        finishWith(chosen);
        return reload();
      });
    }}
    onDismiss={() => (compressing = null)}
  />
{/if}

{#if extractRequest}
  {@const request = extractRequest}
  <CompactDialog title={t("EXTRACT")} onDismiss={() => (extractRequest = null)}>
    {#snippet buttons()}
      <Button onclick={() => (extractRequest = null)} variant="outlined">{t("CANCEL")}</Button>
    {/snippet}
    <DialogActionItem
      text={t("EXTRACT_TO_FOLDER", request.stem)}
      icon={Folder}
      onclick={() => {
        const target = request;
        extractRequest = null;
        void sharedApi
          .extract(target.archive, { intoFolder: true, members: target.members, base: target.base })
          .then(() => {
            exitSelection();
            if (archive !== null) {
              archive = null;
              archiveDir = "";
            } else {
              void reload();
            }
          });
      }}
    />
    <DialogActionItem
      text={t("EXTRACT_HERE")}
      icon={PackageOpen}
      onclick={() => {
        const target = request;
        extractRequest = null;
        void sharedApi
          .extract(target.archive, { intoFolder: false, members: target.members, base: target.base })
          .then(() => {
            exitSelection();
            if (archive !== null) {
              archive = null;
              archiveDir = "";
            } else {
              void reload();
            }
          });
      }}
    />
    <DialogActionItem
      text={t("EXTRACT_TO")}
      icon={FolderInput}
      onclick={() => {
        const target = request;
        extractRequest = null;
        transfer = {
          kind: "extract",
          paths: [target.archive],
          sourceDir: path,
          folders: [],
          members: target.members,
          base: target.base,
        };
        if (archive !== null) {
          path = target.archive.split("/").slice(0, -1).join("/");
          archive = null;
          archiveDir = "";
        }
        exitSelection();
      }}
    />
  </CompactDialog>
{/if}
