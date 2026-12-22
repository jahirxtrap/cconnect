import { Recent } from "$lib/data/recent";
import type {
  Customizations,
  Extensions,
  Hook,
  McpServer,
  Memories,
  ServiceStatus,
  Skill,
} from "$lib/services/claudeApi";

const REMEMBERED = 50;

export interface ClaudeListing {
  extensions?: Extensions | null;
  skills?: Skill[] | null;
  mcpServers?: McpServer[] | null;
  hooks?: Hook[] | null;
  memories?: Memories | null;
  customs?: Customizations | null;
  service?: ServiceStatus | null;
}

const listings = new Recent<string, ClaudeListing>(REMEMBERED);

export const recallClaude = (slot: string): ClaudeListing | undefined => listings.get(slot);

export const rememberClaude = (slot: string, listing: ClaudeListing) => {
  listings.set(slot, listing);
};
