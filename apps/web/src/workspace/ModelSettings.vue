<script setup>
import { ref, computed } from "vue";
const props = defineProps(["settings"]);
const emit = defineEmits(["apply"]);
const form = ref({ ...props.settings });
const valid = key => /^[!-~]{1,512}$/.test(key);
const canApply = computed(() =>
  (form.value.provider === "default" || valid(form.value.apiKey)) &&
  (form.value.vision === "local" || valid(form.value.visionKey)));
</script>

<template>
  <form class="models" @submit.prevent="canApply && emit('apply', { ...form })" autocomplete="off">
    <h2>模型设置</h2>
    <p>仅本页生效，刷新或退出后清除。密钥分开使用，不写入课程和浏览器存储。</p>
    <fieldset>
      <legend>生成式 Agent</legend>
      <p>接收学习目标、可用材料文字和答题记录，用于讲解、出题和讨论。</p>
      <select aria-label="生成模型" v-model="form.provider" @change="form.apiKey = ''">
        <option value="default">使用系统配置（默认校内模型）</option>
        <option value="ecnu-plus">ChatECNU · ecnu-plus</option>
        <option value="ecnu-max">ChatECNU · ecnu-max</option>
        <option value="glm-4-flash">智谱 · GLM-4-Flash</option>
        <option value="qwen-plus">阿里云百炼 · Qwen-Plus</option>
      </select>
      <input v-if="form.provider !== 'default'" v-model.trim="form.apiKey" type="password"
        placeholder="生成模型 API Key" aria-label="生成模型 API Key" autocomplete="new-password" required />
    </fieldset>
    <fieldset>
      <legend>多模态 Agent</legend>
      <p>选择云端视觉模型后，新上传的图片、待识别的课件页面和视频抽帧会发送给所选平台，可能产生费用。语音转写仍在本机完成。</p>
      <select aria-label="视觉模型" v-model="form.vision" @change="form.visionKey = ''">
        <option value="local">仅本机识别</option>
        <option value="zhipu">智谱 · GLM-4.6V-Flash</option>
        <option value="qwen">阿里云百炼 · Qwen-VL-Plus</option>
      </select>
      <input v-if="form.vision !== 'local'" v-model.trim="form.visionKey" type="password"
        placeholder="视觉模型 API Key" aria-label="视觉模型 API Key" autocomplete="new-password" required />
    </fieldset>
    <div class="bar">
      <button type="button" @click="emit('apply', null)">清除并恢复默认</button>
      <button class="primary" :disabled="!canApply">应用设置</button>
    </div>
  </form>
</template>

<style scoped>
.models p { color: #58637c; font-size: 13px; line-height: 1.6; margin: 6px 0 12px; }
.models fieldset { min-width: 0; border-radius: 14px; border: 1px solid #dbe1fa; margin: 16px 0; padding: 12px 16px 16px; }
.models legend { font-weight: 650; padding: 0 6px; }
.models select, .models input { display: block; width: 100%; border-radius: 9px; background: #f6f8ff; color: #172855; border: 1px solid #ccd6f1; font: inherit; padding: 10px; margin-top: 8px; }
.models button:disabled { opacity: .5; }
</style>
