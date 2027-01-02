<script setup>
import { ref, computed, watch, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useAuthStore } from "../stores/authStore";
import { listLearningSessions, startNewLearningSession } from "../api/learning";
import api from "../api";
import {
  examples,
  mentors,
  active,
  tasks,
  base,
  refresh,
  parseSource,
} from "./courses";
import Art from "./Art.vue";
import Ico from "./Ico.vue";
import Cover from "./Cover.vue";
import ModelSettings from "./ModelSettings.vue";
import CourseRoom from "./CourseRoom.vue";
import "./workspace.css";
const nav = {
  home: ["首页", "home"],
  courses: ["我的课程", "book"],
  team: ["AI 导师团", "bot"],
  growth: ["学习成长", "growth"],
  lab: ["协作实验室", "lab"],
  files: ["资料库", "folder"],
};
const auth = useAuthStore(),
  route = useRoute(),
  router = useRouter();
const page = computed(() => route.query.page || "home"),
  personal = ref([]),
  all = computed(() => personal.value.concat(examples));
const current = computed(
  () => all.value.find((c) => c.id === route.query.course) || all.value[0],
);
const room = computed(() =>
  ["room", "growth", "lab", "files"].includes(page.value),
);
const menu = ref(false),
  modal = ref(""),
  search = ref(""),
  busy = ref(""),
  error = ref(""),
  retry = ref(null),
  loading = ref(false);
const hour = new Date().getHours(),
  hi =
    hour < 6
      ? "夜深了"
      : hour < 12
        ? "早上好"
        : hour < 14
          ? "中午好"
          : hour < 18
            ? "下午好"
            : "晚上好";
const savedDraft = JSON.parse(sessionStorage.getItem("zmDraft") || "null");
const draft = ref({
  goal: "",
  text: "",
  name: "",
  minutes: 15,
  role: "",
  ...(savedDraft || {}),
  allowTest: savedDraft?.allowTest !== false,
});
const progressKey = computed(
  () => "zmDone:" + (auth.currentUserId || "visitor"),
);
const done = ref(JSON.parse(localStorage.getItem(progressKey.value) || "{}"));
function toggle(k) {
  done.value[k] = !done.value[k];
  localStorage.setItem(progressKey.value, JSON.stringify(done.value));
}
const count = (c) => tasks(c).filter((t) => done.value[t.key]).length;
const shown = computed(() =>
  personal.value.length ? personal.value : examples,
);
const groups = computed(() =>
  page.value === "home"
    ? [shown.value.slice(0, 3)]
    : [personal.value, examples].filter((a) => a.length),
);
const today = computed(() =>
  shown.value
    .flatMap((c) => tasks(c).map((t) => ({ c, t })))
    .sort(
      (a, b) => Number(!!done.value[a.t.key]) - Number(!!done.value[b.t.key]),
    )
    .slice(0, 3),
);
const matches = computed(() =>
  all.value
    .flatMap((c) => [
      { c, title: c.title + " " + c.topic },
      ...active(c)
        .filter((i) => ["CONCEPT", "SOURCE", "LESSON", "QUIZ"].includes(i.kind))
        .map((i) => ({ c, title: i.title, i })),
    ])
    .filter((x) =>
      (x.title + x.i?.content)
        .toLowerCase()
        .includes(search.value.trim().toLowerCase()),
    )
    .slice(0, 25),
);
function go(p = "home", c, item, role) {
  modal.value = "";
  menu.value = false;
  return router.push({
    name: "workspace",
    query: { page: p, course: c?.id, item: item?.key, role: role || undefined },
  });
}
async function signout() {
  sessionStorage.removeItem("zmDraft");
  await auth.logout();
  window.location.replace("/");
}
function login() {
  try {
    sessionStorage.setItem("zmDraft", JSON.stringify(draft.value));
  } catch {
    error.value = "资料过大，请登录后再添加";
    return;
  }
  router.push({ path: "/auth", query: { mode: "login", redirect: "/" } });
}
function useSample(c, role = "", minutes, prompt) {
  const source = c.items.find((i) => i.kind === "SOURCE");
  const unit = source.location;
  draft.value = {
    goal: prompt || c.items.find((i) => i.kind === "REQUEST").content,
    text: unit?.page
      ? JSON.stringify(
          {
            course_id: c.id,
            source_id: c.topic,
            kind: "pptx",
            segments: [
              { segment_id: "01", page: unit.page, text: source.content },
            ],
          },
          null,
          2,
        )
      : source.content,
    name: c.topic,
    minutes: minutes || c.items.find((i) => i.kind === "PLAN")?.minutes || 15,
    role: role === "diagnostician" ? "" : role,
    allowTest: true,
  };
  go();
}
const selected = ref("");
function choose(role) {
  selected.value = role;
  modal.value = "mentor";
}
const asCourse = (s, i) => ({
  id: String(s.id),
  title: s.topic || "自学课程",
  topic: "个人课程",
  cover: examples[i % 3].id,
  items: [],
});
function failure(e) {
  error.value =
    e.response?.data?.message ||
    {
      401: "请先登录",
      409: "课程记录已变化，请刷新课程",
      502: "导师未能生成结果，请检查模型配置、密钥和服务状态",
    }[e.response?.status] ||
    "无法完成操作，请检查后端连接并重试";
}
async function read(c) {
  if (!c.sample && !c.loaded)
    try {
      await refresh(c);
    } catch (e) {
      failure(e);
    }
}
onMounted(async () => {
  if (!auth.isRegistered) return;
  loading.value = true;
  try {
    personal.value = (
      await listLearningSessions(undefined, { silent: true })
    ).map(asCourse);
    await Promise.all(personal.value.slice(0, 3).map(read));
  } catch (e) {
    failure(e);
  } finally {
    loading.value = false;
  }
});
watch(
  [current, page],
  () => {
    document.querySelector(".zm-main")?.scrollTo(0, 0);
    if (room.value) read(current.value);
  },
  { immediate: true },
);
const defaults = () => ({ provider: "default", apiKey: "", vision: "local", visionKey: "" });
const models = ref(defaults());
const fullPdf = ref(false);
const elapsed = ref("");
watch(() => auth.currentUserId, () => { models.value = defaults(); });
function applySettings(settings) {
  models.value = settings || defaults();
  modal.value = "";
}
const issues = {
  visual_auth_failed: "视觉服务拒绝了密钥，请核对平台、密钥及权限后重新上传。",
  visual_rate_limited: "视觉服务限流，部分页面仅有本地识别结果。",
  visual_failed: "视觉服务未能完成描述，已保留本地结果。",
  ocr_failed: "本地 OCR 未完成。",
  ocr_no_text: "部分图片中没有识别到文字。",
};
const extra = ref({ text: "", name: "" });
const material = computed(() => room.value ? extra.value : draft.value);
const parsing = ref(false);
const selectedFileName = ref("");
const materialPicker = ref(null);
const parseError = ref("");
const preview = computed(() => {
  if (!material.value.text.trim().startsWith("{")) return null;
  try { return JSON.parse(material.value.text); } catch { return null; }
});
async function attach(e) {
  const file = e.target.files[0];
  if (!file) return;
  e.target.value = "";
  selectedFileName.value = file.name;
  parseError.value = "";
  parsing.value = true;
  elapsed.value = "";
  const started = performance.now();
  try {
    material.value.text = "";
    material.value.name = "";
    if (/\.(txt|md|json)$/i.test(file.name)) {
      material.value.text = await file.text();
    } else {
      if (!auth.isRegistered) throw Error("请登录后再上传原始文件");
      if (file.size > 100 * 1024 ** 2) throw Error("请上传 100 MB 以内的文件");
      const body = new FormData();
      body.append("file", file);
      body.append("provider", models.value.vision);
      if (models.value.vision !== "local") body.append("visionKey", models.value.visionKey);
      body.append("fullPdf", String(fullPdf.value));
      const { data } = await api.post("/materials/parse", body, {
        timeout: 610000, silent: true, headers: { "Content-Type": "multipart/form-data" },
      });
      if (!data?.segments?.length) throw Error("未识别到文字，请检查文件或补充文本");
      material.value.text = JSON.stringify(data);
      elapsed.value = ((performance.now() - started) / 1000).toFixed(1) + " 秒";
    }
    material.value.name = file.name;
  } catch (err) {
    parseError.value = err.response?.data?.message || err.message;
  } finally { parsing.value = false; }
}
async function saveMaterial() {
  parseError.value = "";
  try {
    const source = parseSource(material.value.text, material.value.name || undefined);
    if (room.value) {
      parsing.value = true;
      const c = current.value;
      const courseId = active(c).find(i => i.kind === "SOURCE")?.location?.courseId;
      if (courseId && source.course_id === "workspace") source.course_id = courseId;
      if (courseId && courseId !== source.course_id) throw Error("JSON 课程编号与当前课程不同");
      const { data } = await api.post(base(c) + "/materials", source, { silent: true });
      await refresh(c);
      const item = data.find(e => e.item.location?.evidence?.pending) || data[0];
      await go("room", c, item.item);
      extra.value = { text: "", name: "" };
    }
    modal.value = "";
    error.value = "";
  } catch (e) {
    parseError.value = e.response?.data?.message || e.message;
  } finally { parsing.value = false; }
}
async function start() {
  if (busy.value || parsing.value) return;
  const d = draft.value;
  if (!d.text.trim()) {
    modal.value = "material";
    return;
  }
  let source;
  try {
    source = parseSource(d.text, d.name || undefined);
  } catch (e) {
    error.value = e.message;
    return;
  }
  if (!auth.isRegistered) {
    modal.value = "login";
    return;
  }
  error.value = "";
  busy.value = "创建课程";
  try {
    const text =
      d.goal.trim() || "请提取知识点，安排学习计划，编写讲义并出一道练习。";
    const session = await startNewLearningSession(
      (d.name || d.goal || source.source_id).slice(0, 48),
      { silent: true },
    );
    personal.value.unshift(asCourse(session, 0));
    const c = personal.value[0];
    await api.post(base(c) + "/materials", source, { silent: true });
    await refresh(c);
    const options = { text, minutes: d.minutes, role: d.role, allowTest: d.allowTest !== false };
    sessionStorage.removeItem("zmDraft");
    draft.value = { goal: "", text: "", name: "", minutes: 15, role: "", allowTest: true };
    if (c.items.some(i => i.location?.evidence?.pending)) c.initial = options;
    await go("room", c);
    busy.value = "";
    if (!c.initial) await ask(c, options);
  } catch (e) {
    failure(e);
  } finally {
    busy.value = "";
  }
}
async function stopTurn(c) {
  const run = c.running;
  if (!run) return;
  try {
    await api.post(run.url + "/stop", {}, { silent: true });
    run.stopped = true;
  } catch (e) {
    failure(e);
  }
}
async function runFixedExperiment(options) {
  const original = current.value;
  if (!original || original.sample || busy.value || parsing.value) return;
  if (!auth.isRegistered) {
    modal.value = "login";
    return;
  }
  const text = (options?.text || "").trim();
  if (!text) {
    error.value = "请先写下要对照的学习请求";
    return;
  }
  const sources = active(original).filter((i) => i.kind === "SOURCE");
  if (!sources.some((i) => !i.location?.evidence?.pending)) {
    error.value = "请先核对至少一条资料，再运行固定轮询对照";
    return;
  }
  error.value = "";
  busy.value = "准备对照副本";
  let copy;
  try {
    const session = await startNewLearningSession(
      ("固定对照 · " + (original.title || "课程")).slice(0, 48),
      { silent: true },
    );
    personal.value.unshift(asCourse(session, 0));
    copy = personal.value[0];
    const groups = new Map();
    for (const item of sources) {
      const loc = item.location || {};
      const key = [loc.courseId, loc.sourceId].join("\u0000");
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(item);
    }
    for (const items of groups.values()) {
      const loc = items[0].location || {};
      const evidence = loc.evidence || {};
      const recognition = ["asr", "ocr", "visual"].includes(loc.method);
      const restore = new Map();
      const segments = items.map((item) => {
        const l = item.location || {};
        const e = l.evidence || {};
        const reviewed = recognition && e.pending === false;
        const text = reviewed && e.originalText ? e.originalText : item.content;
        if (reviewed) restore.set([l.sourceId, l.segmentId].join("\u0000"), item.content);
        return {
          segment_id: l.segmentId,
          ...(l.method ? { method: l.method } : {}),
          text,
          ...(l.page != null ? { page: l.page } : {}),
          ...(l.startSeconds != null ? { start_s: l.startSeconds } : {}),
          ...(l.endSeconds != null ? { end_s: l.endSeconds } : {}),
          ...(e.imagePath ? { image_path: e.imagePath } : {}),
          ...(e.confidence != null ? { confidence: e.confidence } : {}),
          ...(e.section ? { section: e.section } : {}),
          ...(e.model ? { model: e.model } : {}),
        };
      });
      const payload = {
        course_id: loc.courseId,
        source_id: loc.sourceId,
        kind: loc.media,
        segments,
        ...(evidence.filename ? { filename: evidence.filename } : {}),
        ...(evidence.contentSha256 ? { content_sha256: evidence.contentSha256 } : {}),
      };
      const { data } = await api.post(base(copy) + "/materials", payload, { silent: true });
      for (const entry of data) {
        const l = entry.item?.location || {};
        const identity = [l.sourceId, l.segmentId].join("\u0000");
        if (restore.has(identity) && l.evidence?.pending) {
          await api.post(
            base(copy) + "/materials/" + entry.item.key + "/review",
            { text: restore.get(identity) },
            { silent: true },
          );
        }
      }
    }
    await refresh(copy);
    await go("room", copy);
    // ask() owns the busy state for the actual learning turn.
    busy.value = "";
    const ok = await ask(copy, {
      text,
      minutes: options.minutes,
      allowTest: options.allowTest,
      role: "",
      baseline: true,
    });
    if (ok && current.value?.id === copy.id) await go("lab", copy);
  } catch (e) {
    failure(e);
  } finally {
    busy.value = "";
  }
}
async function ask(c, options, key = crypto.randomUUID()) {
  if (busy.value || c.sample) return;
  busy.value = "正在提交";
  error.value = "";
  retry.value = null;
  const { text, exercise, role, minutes, hinted, allowTest, baseline, clarification } = options;
  let timer;
  const url = base(c) + "/turns/" + key;
  const poll = async () => {
    if (c.running?.url !== url) return;
    try {
      const { data } = await api.get(url + "/progress", {
        silent: true,
        timeout: 5500,
      });
      if (c.running?.url === url && data.length) c.running.messages = data;
    } catch {
      /* The persisted decision is fetched when the request completes. */
    }
    if (c.running?.url === url) timer = setTimeout(poll, 1300);
  };
  try {
    if (!c.items.some((i) => i.key === key)) {
      const { data } = await api.post(
        base(c) + "/submissions",
        { key, text, exercise, hinted, clarification },
        { silent: true },
      );
      c.items.push(data.item);
    }
    busy.value = "导师协作中";
    c.running = { url, key, messages: [], stopped: false };
    timer = setTimeout(poll, 1000);
    await api.post(
      base(c) + "/turns/" + key,
      { role: baseline ? null : role || null, minutes: minutes || null, allowTest: allowTest !== false, provider: models.value.provider,
        ...(baseline ? { baseline: true } : {}),
        ...(models.value.provider === "default" ? {} : { apiKey: models.value.apiKey }) },
      { silent: true, timeout: 610000 },
    );
    await refresh(c);
    return true;
  } catch (e) {
    if (c.running?.stopped) {
      await refresh(c);
      return false;
    }
    failure(e);
    try {
      await refresh(c);
    } catch {}
    if (!c.items.some((i) => i.kind === "DECISION" && i.refs.includes(key)))
      retry.value = () => ask(c, options, key);
  } finally {
    clearTimeout(timer);
    c.running = null;
    busy.value = "";
  }
}
</script>
<template>
  <div
    class="zm"
    :class="{ compact: room }"
    @keydown.esc="
      modal = '';
      menu = false;
    "
  >
    <aside class="zm-side" :class="{ expanded: menu }">
      <button class="brand" @click="go()">
        <img src="/shijie.svg" alt="" />拾阶
      </button>
      <nav>
        <button
          v-for="([label, icon], p) in nav"
          :key="p"
          :class="{ sel: page === p || (page === 'room' && p === 'courses') }"
          @click="go(p, room ? current : undefined)"
        >
          <Ico :name="icon" />{{ label }}
        </button>
      </nav>
      <Art :name="room ? 'flight' : 'woods'" class="trees" />
    </aside>
    <main class="zm-main">
      <header class="zm-top">
        <button class="mobile" aria-label="菜单" @click="menu = !menu">
          <Ico name="menu" />
        </button>
        <template v-if="room"
          ><button @click="go('courses')"><Ico name="back" />我的课程</button>
          <strong>{{ page === "room" ? "" : nav[page][0] }}</strong>
          <button v-if="!current.sample && auth.isRegistered" :disabled="!!busy"
            @click="parseError = ''; modal = 'material'">追加资料</button>
          <select
            aria-label="当前课程"
            :value="current.id"
            @change="go(page, { id: $event.target.value })"
          >
            <option v-for="c in all" :value="c.id">
              {{ c.title }}{{ c.sample ? " · 示例" : "" }}
            </option>
          </select>
        </template>
        <button v-if="auth.isRegistered" :disabled="!!busy" @click="modal = 'models'">模型设置</button>
        <button class="finder" @click="modal = 'search'">
          <Ico name="search" :size="17" /><span>搜索课程、资料、知识点</span>
        </button>
        <button
          v-if="!room"
          class="notice"
          title="学习任务"
          @click="modal = 'tasks'"
        >
          <Ico name="bell" /><i v-if="today.some((x) => !done[x.t.key])" />
        </button>
        <button
          class="account"
          @click="auth.isRegistered ? (modal = 'account') : login()"
        >
          <Ico name="user" :size="18" /><span>{{
            auth.isRegistered ? auth.displayName : "登录"
          }}</span>
        </button>
      </header>
      <div v-if="error" class="zm-alert" role="alert">
        {{ error }} <button v-if="retry" @click="retry()">重试本轮</button
        ><button @click="error = ''"><Ico name="close" /></button>
      </div>
      <CourseRoom
        v-if="room && !loading"
        :key="[page, current.id, route.query.item, route.query.role].join('/')"
        :course="current"
        :page="page"
        :done="done"
        :busy="busy"
        :ask="ask"
        @experiment="runFixedExperiment"
        @stop="stopTurn"
        @toggle="toggle"
        @copy="useSample"
        @go="go"
      />
      <div v-else-if="!room" class="zm-wrap">
        <template v-if="page === 'home'">
          <div class="hero">
            <h1>{{ hi }}，今天想学什么？</h1>
            <svg viewBox="0 0 540 60" preserveAspectRatio="none" fill="none">
              <path
                d="M2 48C70 -36 129 89 183 22C207 -6 150 5 186 31S294 -6 362 21S450 58 535 18"
                stroke="#2449ee"
                stroke-width="2"
                stroke-dasharray="7 7"
              />
            </svg>
            <Art name="owl" />
          </div>
          <form class="goal" @submit.prevent="start">
            <label
              ><Ico name="pen" :size="25" /><input
                v-model="draft.goal"
                placeholder="输入学习目标，或上传课程资料"
                aria-label="学习目标"
            /></label>
            <div class="bar">
              <button type="button" @click="modal = 'material'">
                <Ico name="clip" />{{
                  draft.text ? draft.name || "已附课程摘录" : "添加资料"
                }}
              </button>
              <button
                title="导入插件解析结果或文本"
                type="button"
                class="formats"
                @click="modal = 'material'"
              >
                <b>▶</b>视频 <b>P</b>PPT <b>T</b>文本
              </button>
              <label
                ><Ico name="time" :size="17" /><select
                  aria-label="可用时间"
                  v-model="draft.minutes"
                >
                  <option
                    v-for="n in [4, 5, 10, 12, 15, 20, 25, 30, 45, 60]"
                    :value="n"
                  >
                    {{ n }} 分钟
                  </option>
                </select></label
              >
              <label class="allow-test"
                ><input type="checkbox" v-model="draft.allowTest" />允许出题</label
              >
              <button v-if="draft.role" type="button" @click="draft.role = ''">
                @{{ mentors[draft.role][0] }} ×
              </button>
              <button class="primary" :disabled="!!busy">
                {{ busy || "开始学习" }}<Ico name="arrow" />
              </button>
            </div>
          </form>
        </template>
        <template v-if="page === 'team'">
          <Art class="flying" name="flight" />
          <h1>AI 导师团</h1>
          <p>选择一位导师，带着课程资料和具体问题开始学习。</p>
          <div class="team-grid">
            <article v-for="([name, detail, icon], role) in mentors">
              <Art :name="role" />
              <h3><Ico :name="icon" />{{ name }}</h3>
              <p>{{ detail }}</p>
              <button class="outline" @click="choose(role)">单独咨询</button>
            </article>
          </div>
        </template>
        <template v-else>
          <div v-if="page === 'courses'" class="heading">
            <h1>我的课程</h1>
            <button class="primary" @click="go()">
              <Ico name="plus" />新建课程
            </button>
          </div>
          <template v-for="group in groups">
            <div class="heading">
              <h2>{{ group[0].sample ? "示例课程" : "继续学习" }}</h2>
              <button v-if="page === 'home'" @click="go('courses')">
                查看全部 <Ico name="right" :size="16" />
              </button>
            </div>
            <div class="course-grid">
              <button
                class="course-card"
                v-for="c in group"
                :key="c.id"
                @click="go('room', c)"
              >
                <Cover :type="c.cover" /><strong>{{ c.title }}</strong>
                <small
                  >{{ c.topic }}
                  <span v-if="tasks(c).length"
                    >{{ count(c) }} / {{ tasks(c).length }} 项</span
                  ></small
                >
                <progress :max="tasks(c).length || 1" :value="count(c)" />
              </button>
            </div>
          </template>
          <template v-if="page === 'home'"
            ><div class="heading">
              <h2>{{ shown[0].sample ? "体验任务" : "今日任务" }}</h2>
            </div>
            <div class="task-area">
              <div class="task-panel">
                <div v-for="{ t, c } in today" class="task-line">
                  <input
                    type="checkbox"
                    :aria-label="t.title"
                    :checked="done[t.key]"
                    @change="toggle(t.key)"
                  /><button @click="go('room', c, t)">
                    {{ t.title }}<small>{{ t.minutes }} 分钟</small
                    ><Ico name="right" :size="16" />
                  </button>
                </div>
                <p v-if="!today.length">制定学习计划后，任务会出现在这里。</p>
              </div>
              <Art name="checklist" />
            </div> </template
        ></template>
      </div>
    </main>
    <div v-if="modal" class="zm-shade" @click.self="!parsing && (modal = '')">
      <section role="dialog" aria-modal="true">
        <button class="dismiss" :disabled="parsing" aria-label="关闭" @click="modal = ''">
          <Ico name="close" />
        </button>
        <ModelSettings v-if="modal === 'models'" :settings="models" @apply="applySettings" />
        <template v-if="modal === 'account'"
          ><h2>{{ auth.displayName }}</h2>
          <p>你的课程和导师对话已关联当前账号。</p>
          <button class="outline" @click="signout">退出登录</button></template
        >
        <template v-if="modal === 'material'"
          ><h2>添加课程资料</h2>
          <p>
            可粘贴文本或导入 TXT、Markdown、插件 JSON。登录后支持 MP4、PPT、PPTX、PDF 和图片，单个文件最多 100 MB。
          </p>
          <p>视觉识别 · {{ { local: "本机", zhipu: "智谱 GLM", qwen: "阿里云百炼" }[models.vision] }}</p>
          <label><input type="checkbox" v-model="fullPdf" :disabled="parsing" /> 下一次上传 PDF 时逐页识别图表（较慢）</label>
          <p>默认优先提取文字，仅对少于 40 个非空白字符的页面进行图像识别。图表或公式较多时建议勾选。</p>
          <input
            ref="materialPicker"
            type="file"
            hidden
            accept=".txt,.md,.json,.mp4,.ppt,.pptx,.pdf,.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff"
            :disabled="parsing"
            @change="attach"
          />
          <button type="button" class="outline" :disabled="parsing" @click="materialPicker?.click()">
            {{ material.name ? "更换文件" : "选择文件" }}
          </button>
          <p v-if="parsing" role="status">正在解析 {{ selectedFileName }}，请稍候…</p>
          <p v-else-if="material.name && !preview?.segments?.length">已选择 {{ material.name }}</p>
          <p v-if="parseError" role="alert">{{ parseError }}</p>
          <div v-if="preview?.segments?.length && material.name">
            {{ material.name }} · {{ preview.segments.length }} 个片段
            {{ elapsed ? " · " + elapsed : "" }}
            <p v-for="code in new Set((preview.issues || []).map(i => i.code))">{{ issues[code] || code }}</p>
          </div>
          <textarea v-else :disabled="parsing"
            rows="8"
            v-model="material.text"
            placeholder="在这里粘贴资料…"
          />
          <div class="bar">
            <button
              :disabled="parsing" @click="
                material.text = '';
                material.name = '';
                parseError = '';
                modal = '';
              "
            >
              移除资料</button
            ><button :disabled="parsing || !!parseError && !material.text" class="primary" @click="saveMaterial">{{ room ? "添加到当前课程" : "确认添加" }}</button>
          </div></template
        >
        <template v-if="modal === 'login'"
          ><h2>登录后开始生成</h2>
          <p>
            登录后可调用导师并保存课程。返回首页后确认资料，再点击开始学习。
          </p>
          <button class="primary" @click="login">登录拾阶</button></template
        >
        <template v-if="modal === 'search'"
          ><h2>搜索学习内容</h2>
          <input
            class="field"
            v-model="search"
            placeholder="搜索已载入的课程、资料与知识点"
          />
          <button
            class="result"
            v-for="{ c, i, title } in matches"
            @click="go('room', c, i)"
          >
            {{ title }}<small>{{ c.title }}</small>
          </button>
          <p v-if="!matches.length">没有匹配的内容</p></template
        >
        <template v-if="modal === 'tasks'"
          ><h2>近期任务</h2>
          <button
            class="result"
            v-for="{ c, t } in today"
            @click="go('room', c, t)"
          >
            {{ t.title }}<small>{{ done[t.key] ? "已完成" : c.title }}</small>
          </button>
          <p v-if="!today.length">暂无任务</p></template
        >
        <template v-if="modal === 'mentor'"
          ><h2>点名{{ mentors[selected][0] }}</h2>
          <p>
            {{
              selected === "diagnostician"
                ? "请在练习中提交作答，导师会据此诊断。"
                : "选择一门课程，或从新资料开始。示例课支持回放。"
            }}
          </p>
          <button
            v-if="selected !== 'diagnostician'"
            class="primary"
            @click="
              draft.role = selected;
              go();
            "
          >
            新建课程
          </button>
          <button
            class="result"
            v-for="c in all"
            @click="go('room', c, null, selected)"
          >
            {{ c.title }}<small>{{ c.sample ? "示例" : "个人课程" }}</small>
          </button></template
        >
      </section>
    </div>
  </div>
</template>
