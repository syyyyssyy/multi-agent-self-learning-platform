<script setup>
import { ref, reactive, computed, watch, onUnmounted } from "vue";
import api from "../api";
import { base, refresh } from "./courses";

const props = defineProps(["item", "course", "active", "seekRevision"]);
const emit = defineEmits(["reviewed", "playback-time"]);
const loc = computed(() => props.item.location || {});
const evidence = computed(() => loc.value.evidence || {});
const error = ref(""), saving = ref(false);
const drafts = reactive(new Map());
const text = computed({
  get: () => drafts.get(props.item.key) ?? props.item.content,
  set: value => drafts.set(props.item.key, value),
});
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
const { url: image, missing: noImage } = asset(() => evidence.value.imagePath?.split("/").pop());
const { url: video, missing: noVideo } = asset(() =>
  loc.value.media === "video" && evidence.value.contentSha256 ? evidence.value.contentSha256 + ".mp4" : null);
const player = ref(null);
const playable = ref(false), audioOnly = ref(false);
watch(video, () => { playable.value = false; audioOnly.value = false; });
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
async function review() {
  saving.value = true;
  try {
    const key = props.item.key;
    const { data } = await api.post(base(props.course) + "/materials/" + props.item.key + "/review",
      { text: text.value.trim() }, { silent: true });
    await refresh(props.course);
    drafts.delete(key);
    if (props.item.key === key) emit("reviewed", data.item.key);
  } catch (e) {
    error.value = e.response?.data?.message || "核对未完成，请刷新检查";
  } finally { saving.value = false; }
}
</script>

<template>
  <section class="evidence">
    <video v-if="video" ref="player" controls playsinline preload="auto" :src="video" @loadedmetadata="loaded"
      @seeking="seeking" @seeked="seeked" @canplay="ready" @timeupdate="updatePlayback" @play="updatePlayback"
      @error="error = '视频解码失败，可继续阅读文字。'" />
    <small v-if="audioOnly">浏览器只识别到音频。建议上传 H.264 视频和 AAC 音频的 MP4。</small>
    <button v-if="video && loc.startSeconds != null" class="outline" :disabled="!playable" @click="replay">
      {{ bounded ? "播放本段" : "从此画面播放" }}
    </button>
    <small v-if="loc.media === 'video' && evidence.contentSha256 && !video && !noVideo">正在加载视频…</small>
    <img v-if="image" :src="image" alt="本片段对应原图" />
    <small v-if="noImage || noVideo">原媒体不可用，仍可查看文字和定位。</small>
    <small>{{ loc.method }} {{ evidence.section }}
      {{ evidence.confidence != null ? ' · 置信度 ' + Math.round(evidence.confidence * 100) + '%' : '' }}
    </small>
    <template v-if="active && evidence.pending">
      <p>待核对 · 请对照原文修改。确认后导师才能引用这段内容。</p>
      <textarea aria-label="核对片段" v-model="text" rows="6" />
      <button class="primary" :disabled="saving || !text.trim()" @click="review">确认这段内容</button>
    </template>
    <div class="raw" v-else>{{ item.content }}</div>
    <p role="alert" v-if="error">{{ error }}</p>
    <details v-if="evidence.reviewedAt"><summary>已核对 · 查看识别原文</summary>{{ evidence.originalText }}</details>
  </section>
</template>

<style scoped>
.evidence { grid-template-columns: minmax(0, 1fr); margin-block: 1rem; display: grid; gap: .8rem; }
img, video { max-width: 100%; max-height: 40vh; margin: auto; }
textarea { width: 100%; padding: 1rem; border: 1px solid #c7d6d3; border-radius: 12px; font: inherit; }
button { justify-self: start; }
</style>
