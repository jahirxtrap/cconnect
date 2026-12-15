<svelte:options namespace="svg" />

<script lang="ts">
  interface Props {
    ring: string;
    mark: string;
  }

  const { ring, mark }: Props = $props();
</script>

<g transform="translate(54,54) scale(1.6) translate(-54,-54)">
  <g transform="translate(54,54) scale(0.5953) translate(-54,-55)">
    <path
      d="M29,64 L14,61 M29,71 L15,74 M79,64 L94,61 M79,71 L93,74"
      fill="none"
      class={ring}
      stroke-width="5"
      stroke-linecap="round"
    />
    <path
      d="M23,56 C21,46 22,36 25,24 L42,35 C49,33 59,33 66,35 L83,24 C86,36 87,46 85,56 C83,75 71,86 54,86 C37,86 25,75 23,56 Z"
      fill="none"
      class={mark}
      stroke-width="10"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path
      d="M38,51 L47,58.5 L38,66"
      fill="none"
      class={mark}
      stroke-width="9"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <path d="M57,66 L70,66" fill="none" class={mark} stroke-width="9" stroke-linecap="round" />
  </g>
</g>
