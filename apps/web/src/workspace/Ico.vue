<script setup>
defineProps({ name: String, size: { type: Number, default: 20 } });
const paths = {
  home: "M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z",
  book: "M12 6Q8 3 2 5v15q6-2 10 1 4-3 10-1V5q-6-2-10 1v15",
  bot: "M12 7V3H9M3 12H1m22 0h-2M7 7h10q4 0 4 4v5q0 4-4 4H7q-4 0-4-4v-5q0-4 4-4zm2 5v2m6-2v2m-5 3h4",
  growth: "M3 21h18M5 17v-4m6 4V9m6 8v-6M3 9l7-6 5 3 6-4m-5 0h5v5",
  team: "M15 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2M12 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0Zm4-3a3.5 3.5 0 0 1 0 7m2 4q4 1 4 6",
  lab: "M8 3h8m-6 0v7l-6 9q-1 2 2 2h12q3 0 2-2l-6-9V3M7 15q3-2 5 0t5 0",
  folder: "M2 7q0-2 2-2h6l2 3h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2Z",
  bell: "M19 10a7 7 0 0 0-14 0v4l-2 4h18l-2-4Zm-9 11q2 2 4 0",
  settings:
    "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM9 4l1-2h4l1 2 3 2 2-.2 2 4-2 2v2l1 2-2 3-3-.2-2 1.2-1 2h-3l-1-2-3-2-2 .2-2-3 2-2v-3L2 8l2-3 3 .2Z",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM15 15l6 6",
  right: "m9 6 6 6-6 6",
  arrow: "M3 12h18m-7-7 7 7-7 7",
  back: "M21 12H3m7-7-7 7 7 7",
  close: "M6 6l12 12M6 18 18 6",
  pen: "m4 16 13-13 4 4-13 13-5 1Zm10-10 4 4",
  clip: "M9 12 16 5a4 4 0 1 1 6 6l-9 9A6 6 0 0 1 4 11l9-9M8 13l-1 1a2 2 0 0 0 3 3l9-9",
  time: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3 2",
  check: "m4 12 5 5L20 6",
  plus: "M12 4v16M4 12h16",
  file: "M5 3h9l5 5v13H5zm9 0v6h5M8 13h8m-8 4h6",
  send: "M21 3 3 10l8 3 3 8Zm0 0L11 13",
  target: "M20 11a8 8 0 1 1-7-7m3 8a4 4 0 1 1-4-4m0 4 6-6h3l1-3h-3V1l-3 2v4",
  menu: "M3 6h18M3 12h18M3 18h18",
  down: "M6 9l6 6 6-6",
  link: "M10 14l4-4m-3-3 2-2a5 5 0 1 1 7 7l-3 3m-4 2-2 2a5 5 0 0 1-7-7l3-3",
  list: "M9 5h12M9 12h12M9 19h12M3 4l1 1 2-2m-3 8 1 1 2-2m-3 8 1 1 2-2",
  user: "M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21a8 8 0 0 1 16 0",
  star: "m12 3 3 6 6 1-4 5 1 6-6-3-6 3 1-6-4-5 6-1z",
};
</script>
<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.9"
    stroke-linejoin="round"
    stroke-linecap="round"
    aria-hidden="true"
  >
    <path :d="paths[name]" />
  </svg>
</template>
