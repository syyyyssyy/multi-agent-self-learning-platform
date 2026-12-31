import { createApp } from "vue";
import { createPinia } from "pinia";
import "katex/dist/katex.min.css";
import "./style.css";
import App from "./App.vue";
import router from "./router";
import { useAuthStore } from "./stores/authStore";
import { useUserProfileStore } from "./stores/userProfile";

async function bootstrap() {
  const app = createApp(App);
  const pinia = createPinia();

  app.use(pinia);

  const authStore = useAuthStore();
  const userProfile = useUserProfileStore();
  authStore.reloadFromStorage();
  userProfile.hydrateFromStorage();

  // Finish auth recovery before route pages mount so a late guest response cannot overwrite a login.
  const entry = import.meta.env.VITE_NATIVE_APP === "true"
    ? location.hash.slice(1).split("?")[0] || "/"
    : location.pathname;
  const publicWorkspace = !authStore.token && ["/", "/workspace"].includes(entry);
  if (!publicWorkspace) {
    await authStore.initAuth();
    await userProfile.bootstrapSession();
  } else {
    // The public workspace can open archived lessons without a guest token.
    router.beforeEach(async to => {
      if (!authStore.authInitialized && to.name !== "workspace") {
        await authStore.initAuth();
        await userProfile.bootstrapSession();
      }
    });
  }

  app.use(router);
  app.mount("#app");
}

bootstrap();
