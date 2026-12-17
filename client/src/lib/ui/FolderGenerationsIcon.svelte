<script lang="ts">
  import { Icon, type LucideIconData, type LucideProps } from "@lucide/svelte";

  const props: LucideProps = $props();

  const FOLDER_GENERATIONS: LucideIconData = {
    name: "folder-generations",
    size: 24,
    node: [
      ["path", { d: "M8 20H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H20a2 2 0 0 1 2 2v1.2" }],
      [
        "path",
        {
          d: "M11.017 2.814a1 1 0 0 1 1.966 0l1.051 5.558a2 2 0 0 0 1.594 1.594l5.558 1.051a1 1 0 0 1 0 1.966l-5.558 1.051a2 2 0 0 0-1.594 1.594l-1.051 5.558a1 1 0 0 1-1.966 0l-1.051-5.558a2 2 0 0 0-1.594-1.594l-5.558-1.051a1 1 0 0 1 0-1.966l5.558-1.051a2 2 0 0 0 1.594-1.594z",
          transform: "translate(11.6 11.6) scale(0.5)",
          "vector-effect": "non-scaling-stroke",
        },
      ],
    ],
  };
</script>

<Icon {...props} icon={FOLDER_GENERATIONS} />
