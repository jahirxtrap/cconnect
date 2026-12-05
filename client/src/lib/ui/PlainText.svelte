<script lang="ts">
  interface Props {
    text: string;
    class?: string;
  }

  const { text, class: className = "" }: Props = $props();
</script>

<p class="markdown markdown-dense w-full whitespace-pre-wrap {className}">{text}</p>
