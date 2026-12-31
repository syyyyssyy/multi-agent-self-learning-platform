import {
  createRouter,
  createWebHashHistory,
  createWebHistory,
} from "vue-router";
import { useAuthStore } from "../stores/authStore";
const router = createRouter({
  history:
    import.meta.env.VITE_NATIVE_APP === "true"
      ? createWebHashHistory()
      : createWebHistory(),
  routes: [
    {
      path: "/",
      alias: "/workspace",
      name: "workspace",
      component: () => import("../workspace/Workbench.vue"),
      meta: { title: "学习工作台" },
    },
    {
      path: "/auth",
      name: "auth",
      component: () => import("../views/AuthView.vue"),
      meta: { title: "登录与注册" },
    },
    {
      path: "/legal",
      name: "legal",
      component: () => import("../views/LegalView.vue"),
      meta: { title: "用户协议与隐私说明" },
    },
    { path: "/:pathMatch(.*)*", redirect: "/" },
  ],
  scrollBehavior() {
    return { top: 0 };
  },
});
router.beforeEach((to) => {
  const auth = useAuthStore();
  auth.reloadFromStorage();
  if (to.name === "auth" && auth.isRegistered) return "/";
});
router.afterEach((to) => {
  document.title = to.meta.title + " · 拾阶";
});
const CHUNK_RELOAD_KEY = "vt_chunk_reload_at";

router.onError((error) => {
  const message = error?.message || String(error);
  if (
    !/Failed to fetch dynamically imported module|Loading chunk|ERR_CACHE_READ_FAILURE|Importing a module script failed/i.test(
      message,
    )
  ) {
    return;
  }
  const now = Date.now();
  const last = Number(sessionStorage.getItem(CHUNK_RELOAD_KEY) || 0);
  if (last && now - last < 15_000) {
    console.error("[router] chunk load failed again, not reloading:", message);
    return;
  }
  sessionStorage.setItem(CHUNK_RELOAD_KEY, String(now));
  console.warn("[router] chunk load failed, reloading page:", message);
  window.location.reload();
});

export default router;
