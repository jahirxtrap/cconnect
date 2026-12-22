import type { DatabaseFailure } from "$lib/data/databaseModels";
import { fileNameOf } from "$lib/data/paths";
import type { Profile } from "$lib/services/backend.svelte";
import type { DatabaseOutcome } from "$lib/services/databasesApi";
import { downloadUrl } from "$lib/services/sharedApi";
import { downloadShared } from "$lib/services/sharedFiles";

export const deliverExport = async (
  found: DatabaseOutcome<string>,
  profile: Profile,
): Promise<{ failure: DatabaseFailure | null } | null> => {
  if (!found.ok || !found.value) return { failure: found.failure };
  await downloadShared(downloadUrl(found.value, profile), fileNameOf(found.value));
  return null;
};
