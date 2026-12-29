<script lang="ts">
  import AboutGroup from "./AboutGroup.svelte";
  import DeviceSection from "./DeviceSection.svelte";
  import InterfaceSection from "./InterfaceSection.svelte";
  import PersonalizationSection from "./PersonalizationSection.svelte";
  import RecoverySection from "./RecoverySection.svelte";
  import type { SettingsSection } from "./sections";
  import ServerSection from "./ServerSection.svelte";
  import SettingsResults from "./SettingsResults.svelte";
  import type { SettingsPage } from "./settingsPage.svelte";

  interface Props {
    page: SettingsPage;
    blocks?: Partial<Record<SettingsSection, HTMLElement | null>>;
  }

  let { page, blocks = $bindable({}) }: Props = $props();
</script>

{#if page.searching}
  <SettingsResults query={page.query} onSelect={page.reveal} />
{/if}
<div class={page.searching ? "hidden" : "contents"}>
  {#if !page.searching || page.hosting}
    <div bind:this={blocks.personalization} data-section="personalization">
      <PersonalizationSection />
    </div>
    <div bind:this={blocks.interface} data-section="interface">
      <InterfaceSection />
    </div>
    <div bind:this={blocks.device} data-section="device">
      <DeviceSection />
    </div>
    <div bind:this={blocks.server} data-section="server">
      <ServerSection tick={page.refresh.tick} flash={page.highlight.is("server")} />
    </div>
    <div bind:this={blocks.recovery} data-section="recovery">
      <RecoverySection onChanged={page.changed} />
    </div>
    <div bind:this={blocks.about} data-section="about">
      <AboutGroup flash={page.highlight.is("about")} />
    </div>
  {/if}
</div>
