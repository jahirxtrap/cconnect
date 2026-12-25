import { getContext, setContext } from "svelte";
import type { HeadAction } from "./headTones";

const PEER_CHATS = Symbol("peer-chats");

type PeerChats = (sessionId: string) => HeadAction | null;

/** How a row opens the chat its message went to, null when this environment cannot open it. */
export const providePeerChats = (open: PeerChats) => setContext(PEER_CHATS, open);

export const peerChats = (): PeerChats => getContext<PeerChats | undefined>(PEER_CHATS) ?? (() => null);
