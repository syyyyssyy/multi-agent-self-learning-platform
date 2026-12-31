<template><RouterView /></template>
<script setup>
import { RouterView, useRouter } from "vue-router";
import { onUnmounted } from "vue";
import { useUserProfileStore } from "./stores/userProfile";
const router = useRouter();
const userProfile = useUserProfileStore();
const expire = () => router.push({ name: "auth", query: { mode: "login" } });
const sync = (event) =>
  userProfile.syncFromLearnerOsBackend(event.detail?.userId);
window.addEventListener("auth:sessionExpired", expire);
window.addEventListener("auth:profileSyncRequested", sync);
onUnmounted(() => {
  window.removeEventListener("auth:sessionExpired", expire);
  window.removeEventListener("auth:profileSyncRequested", sync);
});
</script>
