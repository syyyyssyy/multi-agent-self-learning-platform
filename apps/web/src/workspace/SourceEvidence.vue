<script setup>
import { ref, computed, watch, onUnmounted } from "vue";
import api from "../api";

const props = defineProps(["item", "pageImage", "mediaOnly", "seekRevision"]);
const emit = defineEmits(["playback-time", "playback-state"]);
const loc = computed(() => props.item.location || {});
const evidence = computed(() => loc.value.evidence || {});
const error = ref("");
function asset(file) {
  const url = ref(""), missing = ref(false);
  watch(file, async (name, _, cleanup) => {
    missing.value = false;
    url.value = "";
    if (!name) return;
    const request = new AbortController();
    cleanup(() => {
      request.abort();
      if (url.value) URL.revokeObjectURL(url.value);
    });
    try {
      const { data } = await api.get("/materials/assets/" + encodeURIComponent(name), {
        responseType: "blob", silent: true, signal: request.signal, timeout: 120000,
      });
      if (!request.signal.aborted) url.value = URL.createObjectURL(data);
    } catch { if (!request.signal.aborted) missing.value = true; }
  }, { immediate: true });
  return { url, missing };
}
const { url: video, missing: noVideo } = asset(() =>
  loc.value.media === "video" && evidence.value.contentSha256 ? evidence.value.contentSha256 + ".mp4" : null);
const { url: image, missing: noImage } = asset(() => {
  const showImage = loc.value.media !== "video" || noVideo.value || !evidence.value.contentSha256;
  return (props.pageImage || (showImage && evidence.value.imagePath) || null)?.split("/").pop();
});
const player = ref(null);
const playable = ref(false), audioOnly = ref(false);
watch(video, () => {
  playable.value = false;
  audioOnly.value = false;
  emit("playback-state", false);
});
function loaded() {
  audioOnly.value = player.value.videoWidth === 0;
  seek();
}
function ready() {
  playable.value = !player.value.seeking && player.value.readyState >= 2;
}
const bounded = computed(() => loc.value.startSeconds != null && loc.value.endSeconds > loc.value.startSeconds);
let stopAt = null, seekTarget = null;
function seek() {
  stopAt = null;
  if (player.value?.readyState) {
    player.value.pause();
    const start = loc.value.startSeconds || 0;
    if (Math.abs(player.value.currentTime - start) > 0.01) {
      playable.value = false;
      setTime(start);
    }
  }
}
async function replay() {
  seek();
  if (!player.value) return;
  if (bounded.value) stopAt = loc.value.endSeconds;
  try { await player.value.play(); } catch { error.value = "无法播放，请检查浏览器是否支持此视频编码。"; }
}
function setTime(time) {
  seekTarget = time;
  player.value.currentTime = time;
}
function seeking() {
  playable.value = false;
  if (seekTarget != null && Math.abs(player.value.currentTime - seekTarget) < 0.05) return;
  seekTarget = null;
  stopAt = null;
}
function seeked() {
  ready();
  if (seekTarget == null) updatePlayback();
  seekTarget = null;
}
function updatePlayback() {
  const p = player.value;
  if (!p || p.seeking || seekTarget != null) return;
  if (stopAt != null) {
    if (p.currentTime >= stopAt) {
      p.pause();
      if (Math.abs(p.currentTime - stopAt) > 0.01) setTime(stopAt);
      stopAt = null;
    }
    return;
  }
  emit("playback-time", p.currentTime);
}
watch(() => props.item.key, () => { error.value = ""; });
watch(() => props.seekRevision, seek, { flush: "post" });
onUnmounted(() => player.value?.pause());
</script>

<template>
  <section class="evidence">
    <video v-if="video" ref="player" controls playsinline preload="auto" :src="video" @loadedmetadata="loaded"
      @seeking="seeking" @seeked="seeked" @canplay="ready" @timeupdate="updatePlayback"
      @play="emit('playback-state', true); updatePlayback()"
      @pause="emit('playback-state', false)"
      @error="error = '视频解码失败，可继续阅读文字。'" />
    <small v-if="audioOnly">浏览器只识别到音频。建议上传 H.264 视频和 AAC 音频的 MP4。</small>
    <button v-if="video && loc.startSeconds != null" class="outline" :disabled="!playable" @click="replay">
      {{ bounded ? "播放本段" : "从此画面播放" }}
    </button>
    <small v-if="loc.media === 'video' && evidence.contentSha256 && !video && !noVideo">正在加载视频…</small>
    <img v-if="image" :src="image" alt="原课资料图片" />
    <small v-if="noImage || noVideo">原媒体不可用，仍可查看文字和定位。</small>
    <div class="raw" v-if="!mediaOnly || (!loc.page && !['video', 'image'].includes(loc.media))">{{ item.content }}</div>
    <p role="alert" v-if="error">{{ error }}</p>
  </section>
</template>

<style scoped>
.evidence { grid-template-columns: minmax(0, 1fr); margin-block: 1rem; display: grid; gap: .8rem; }
img, video { width: 100%; max-height: 60vh; object-fit: contain; margin: auto; }
video { background: #101827; }
button { justify-self: start; }
</style>
