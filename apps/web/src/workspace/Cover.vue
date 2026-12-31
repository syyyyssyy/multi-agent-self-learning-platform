<script setup>
import { useId } from "vue";
defineProps({ type: String });
const id = useId();
const sets = [
  [31, 65, 99],
  [17, 48, 80, 111],
  [31, 65, 99],
];
</script>
<template>
  <svg
    viewBox="0 0 340 136"
    preserveAspectRatio="xMidYMid slice"
    class="cover"
    aria-hidden="true"
  >
    <defs>
      <pattern
        :id="id + 'p'"
        patternUnits="userSpaceOnUse"
        width="13"
        height="13"
      >
        <path
          d="M13 0H0V13"
          stroke="#fff"
          stroke-width="1.4"
          opacity=".62"
          fill="none"
        />
      </pattern>
      <filter :id="id + 'g'">
        <feTurbulence
          type="fractalNoise"
          baseFrequency=".64"
          numOctaves="3"
          stitchTiles="stitch"
        />
      </filter>
      <filter :id="id + 'd'" x="-15%" y="-20%" width="130%" height="140%">
        <feTurbulence
          type="fractalNoise"
          baseFrequency=".065"
          numOctaves="3"
          result="n"
        />
        <feDisplacementMap
          in="SourceGraphic"
          in2="n"
          scale="2"
          xChannelSelector="R"
          yChannelSelector="G"
        />
      </filter>
      <pattern
        :id="id + 'h'"
        width="5"
        height="5"
        patternUnits="userSpaceOnUse"
      >
        <path d="M0 5l5-5" stroke="#294fad" stroke-width=".85" opacity=".66" />
      </pattern>
    </defs>
    <rect
      width="340"
      height="136"
      :fill="
        type === 'cloud' ? '#dceaff' : type === 'ml' ? '#f0e6ff' : '#fff0c9'
      "
    />
    <rect width="340" height="136" :fill="'url(#' + id + 'p)'" />
    <g
      :filter="'url(#' + id + 'd)'"
      stroke="#182960"
      stroke-width="2.2"
      stroke-linecap="round"
      stroke-linejoin="round"
      fill="none"
    >
      <g v-if="type === 'cloud'">
        <path
          d="M-5 136Q25 103 60 116T131 125Q210 93 253 112T355 90V144"
          fill="#a1beff"
          stroke="#7196ed"
        />
        <path
          d="M-8 96q8-22 37-19 15-30 46-3 25-5 34 17H-8m270-56q10-13 21-10 12-20 30-2 22 0 23 11z"
          fill="white"
          stroke="#6d8fff"
          stroke-width="1.5"
        />
        <path
          d="M126 90c-45 4-46-51-9-55 14-42 76-37 86-5 48-12 67 47 21 56Z"
          fill="#90aef9"
        />
        <path
          d="M126 82c-44 4-46-47-8-51 16-36 71-35 84-4 40-10 62 37 22 51Z"
          fill="#fff"
        />
        <path d="M168 14q17 1 24 15m-65 7q-15 1-19 12" stroke="#7c9eff" />
        <path
          d="M99 67H76v43H53m193-51h29v40h18"
          stroke-dasharray="5 5"
          stroke="#4265ba"
        />
        <circle cx="50" cy="110" r="4" fill="#ffd364" />
        <circle cx="296" cy="99" r="4" fill="#ffd364" />
        <g
          v-for="y in [0, 22, 44]"
          :key="y"
          :transform="'translate(121 ' + (49 + y) + ')'"
        >
          <path d="M0 9 26 0h78L82 9v18H0Z" fill="#deeaff" />
          <path d="m82 9 22-9v18l-22 9z" fill="#6795fa" />
          <rect y="9" width="82" height="18" rx="3" fill="#97baff" />
          <path d="M9 18h39m18 0h1m6 0h1" stroke-width="3" />
          <path d="M58 13v9" stroke="#fff" />
        </g>
        <path d="M105 121h119m-125 4h80m46-8 23 2" stroke="#5b7cce" />
      </g>
      <g v-else-if="type === 'ml'">
        <path
          d="M-18 98Q44 43 89 105T204 85 360 52v93H-18"
          fill="#d5c3fc"
          opacity=".65"
          stroke="none"
        />
        <path
          d="M8 116C41 118 54 50 79 57S78 91 61 78s4-48 47-44M251 98q49-68 90-57"
          stroke="#8669ca"
          stroke-width="1.6"
          stroke-dasharray="4 5"
        />
        <g v-for="(ys, j) in sets.slice(0, 2)" :key="j">
          <g v-for="y in ys" :key="y">
            <path
              v-for="z in sets[j + 1]"
              :key="z"
              :d="
                'M' + (98 + j * 72) + ' ' + y + 'L' + (170 + j * 72) + ' ' + z
              "
              stroke-width="1.85"
            />
          </g>
        </g>
        <g v-for="(ys, j) in sets" :key="j">
          <g
            v-for="(y, i) in ys"
            :key="y"
            :transform="'translate(' + (98 + j * 72) + ' ' + y + ')'"
          >
            <circle r="11" cy="3" fill="#485e9f" />
            <circle
              r="11"
              :fill="
                (i + j) % 3 === 1
                  ? '#98b9ff'
                  : (i + j) % 3 === 0
                    ? '#ffce62'
                    : '#fff'
              "
            />
            <path d="M-6-2q1-4 6-5" stroke="white" stroke-width="2.6" />
          </g>
        </g>
        <path d="M51 82h-9m8 8-6 5m233-34 9-7m-10 16h12" stroke="#9576d3" />
      </g>
      <g v-else>
        <circle cx="249" cy="42" r="25" fill="#ffce56" stroke="#f1a332" />
        <path
          d="M0 61q14-22 25-15 13-25 32-6 18 0 26 17ZM255 61q9-11 20-9 10-17 28-4 18-1 25 13Z"
          fill="#fff"
          stroke="#ba9274"
          stroke-width="1.5"
        />
        <path
          d="M-9 120 64 65l44 37 34-18 30 16 44-26 20 14 38-27 74 50v35H-9Z"
          fill="#c5dcb9"
          stroke="#668c89"
        />
        <path
          d="M-5 124q68-45 119-11t120 3 116-27v51H-5Z"
          fill="#8dc9a8"
          stroke="#4e887d"
        />
        <path d="M-5 135q92-31 175-19t185-3v29H-5Z" fill="#fff7d8" />
        <g transform="translate(168 68) rotate(10)">
          <path
            d="M-7-43v-11h14v11m-20-11h26v-7h-26zM30-31l8-9 6 6-8 9"
            fill="#7991c5"
          />
          <circle r="46" cy="5" fill="#446abe" />
          <circle r="46" fill="#90b2fc" />
          <circle r="39" fill="#fffdf0" />
          <path d="M0 0V-36A36 36 0 0 1 31 18Z" fill="#ffd66a" stroke="none" />
          <path
            v-for="n in 12"
            :key="n"
            d="M0-35v5"
            :transform="'rotate(' + n * 30 + ')'"
          />
          <path d="M-9 8 24-19" stroke-width="4" />
          <circle r="4" fill="#ffd672" />
        </g>
        <path d="M108 58H82m26 11H62m47 11H88" stroke-width="3" />
      </g>
      <path
        d="M61 20v15m-7-7h14M298 73v14m-7-7h14"
        stroke="#ffad32"
        stroke-width="3"
      />
      <path d="M25 32l6-6m1 10 8-4m264 75-4-7m14 3-2-8" stroke="#5474cb" />
    </g>
    <rect
      width="340"
      height="136"
      :filter="'url(#' + id + 'g)'"
      opacity=".28"
      style="mix-blend-mode: multiply"
    />
  </svg>
</template>
