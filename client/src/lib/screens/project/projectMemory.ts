import { Trails } from "$lib/app/trails.svelte";
import { Recent } from "$lib/data/recent";
import type { GitCommit, GitRepo } from "$lib/services/gitApi";
import type { ProjectEntry } from "$lib/services/projectFilesApi";

const REMEMBERED = 20;

export interface ProjectPosition {
  children: Record<string, ProjectEntry[]>;
  expanded: Record<string, boolean>;
  changed: ProjectEntry[] | null;
  repos: GitRepo[] | null;
  repoRoot: string | null;
  tracked: boolean;
  listedWith: string | null;
  log: { of: string; commits: GitCommit[] | null; done: boolean };
}

export interface RepoView {
  repo: string | null;
  log: boolean;
}

const positions = new Recent<string, ProjectPosition>(REMEMBERED);

export const repoTrails = new Trails<RepoView>((one, other) => one.repo === other.repo && one.log === other.log);

export const recallProject = (slot: string): ProjectPosition | undefined => positions.get(slot);

export const rememberProject = (slot: string, position: ProjectPosition) => {
  positions.set(slot, position);
};
