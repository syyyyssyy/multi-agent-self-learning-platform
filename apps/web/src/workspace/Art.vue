<script setup>
import sheet from "./artwork.png";
defineProps({ name: String });
const boxes = {
  owl: "387 40 129 90",
  flight: "383 586 89 68",
  woods: "6 473 97 91",
  checklist: "426 440 92 122",
  guide: "99 663 116 96",
  planner: "231 663 113 96",
  assessor: "360 663 109 93",
  diagnostician: "99 842 116 92",
  tutor: "231 842 115 92",
  companion: "359 861 98 81",
  logo: "31 14 49 31",
  diagram: "837 176 403 268",
};
</script>
<template>
  <svg :viewBox="boxes[name]" class="zm-art" aria-hidden="true">
    <image :href="sheet" width="1536" height="1024" />
  </svg>
</template>
<style scoped>
.zm-art {
  display: block;
  overflow: hidden;
  flex-shrink: 0;
  mix-blend-mode: multiply;
}
</style>
