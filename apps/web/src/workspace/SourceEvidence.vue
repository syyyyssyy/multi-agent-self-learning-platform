<script setup>
import { ref, onMounted, onUnmounted } from "vue";
import api from "../api";
import { base, refresh } from "./courses";

const props = defineProps(["item", "course", "active"]);
const emit = defineEmits(["reviewed"]);
const loc = props.item.location || {};
const evidence = loc.evidence || {};
const text = ref(props.item.content);
const image = ref(""), video = ref(""), error = ref(""), saving = ref(false);
const missing = ref(false);
const request = new AbortController();
async function load(file, target) {
  try {
    const { data } = await api.get("/materials/assets/" + encodeURIComponent(file), {
      responseType: "blob", silent: true, signal: request.signal,
    });
    if (!request.signal.aborted) target.value = URL.createObjectURL(data);
  } catch { missing.value = true; }
}
onMounted(() => {
  if (evidence.imagePath) load(evidence.imagePath.split("/").pop(), image);
  if (loc.media === "video" && evidence.contentSha256) load(evidence.contentSha256 + ".mp4", video);
});
onUnmounted(() => {
  request.abort();
  for (const url of [image.value, video.value]) if (url) URL.revokeObjectURL(url);
});
async function review() {
  saving.value = true;
  try {
    const { data } = await api.post(base(props.course) + "/materials/" + props.item.key + "/review",
      { text: text.value.trim() }, { silent: true });
    await refresh(props.course);
    emit("reviewed", data.item.key);
  } catch (e) {
    error.value = e.response?.data?.message || "核对未完成，请刷新检查";
  } finally { saving.value = false; }
}
</script>

<template>
  <section class="evidence">
    <video v-if="video" controls :src="video" @loadedmetadata="$event.target.currentTime = loc.startSeconds || 0" />
    <img v-if="image" :src="image" alt="本片段对应原图" />
    <small v-if="missing">原媒体不可用，仍可查看文字和定位。</small>
    <small>{{ loc.method }} {{ evidence.section }}
      {{ evidence.confidence != null ? ' · 置信度 ' + Math.round(evidence.confidence * 100) + '%' : '' }}
    </small>
    <template v-if="active && evidence.pending">
      <p>待核对 · 请对照原文修改。确认后导师才能引用这段内容。</p>
      <textarea aria-label="核对片段" v-model="text" rows="6" />
      <button class="primary" :disabled="saving || !text.trim()" @click="review">确认这段内容</button>
      <p role="alert" v-if="error">{{ error }}</p>
    </template>
    <div class="raw" v-else>{{ item.content }}</div>
    <details v-if="evidence.reviewedAt"><summary>已核对 · 查看识别原文</summary>{{ evidence.originalText }}</details>
  </section>
</template>

<style scoped>
.evidence { margin-block: 1rem; display: grid; gap: .8rem; }
img, video { max-width: 100%; max-height: 40vh; margin: auto; }
textarea { width: 100%; padding: 1rem; border: 1px solid #c7d6d3; border-radius: 12px; font: inherit; }
button { justify-self: start; }
</style>
