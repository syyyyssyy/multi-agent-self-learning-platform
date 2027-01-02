<script setup>
import { ref, computed, watch, nextTick, onUnmounted } from "vue";
import { useRoute } from "vue-router";
import { active, mentors, kinds, position, rounds, tasks } from "./courses";
import { renderSimpleMarkdown } from "../utils/simpleMarkdown";
import api from "../api";
import SourceEvidence from "./SourceEvidence.vue";
import { sourceAtTime } from "./videoTimeline.js";
import GroupFeed from "./GroupFeed.vue";
import Art from "./Art.vue";
import Ico from "./Ico.vue";
const props = defineProps(["course", "page", "busy", "done", "ask"]);
const emit = defineEmits(["go", "toggle", "copy", "stop", "experiment"]);
const route = useRoute();
const c = computed(() => props.course),
  items = computed(() => active(c.value));
const select = (...ks) => items.value.filter((i) => ks.includes(i.kind));
const tabs = {
  原课: ["SOURCE"],
  "AI 讲义": ["LESSON"],
  知识点: ["CONCEPT", "INDEX"],
  学习路径: ["PLAN", "TASK"],
  练习: ["QUIZ", "PRACTICAL", "ANSWER"],
  学情: ["DIAGNOSIS", "MASTERY", "REPORT"],
};
const lookup = (k) => c.value.items.find((i) => i.key === k);
const role = ref(
  Object.hasOwn(mentors, route.query.role) ? route.query.role : "",
);
const tab = ref(
  role.value === "diagnostician"
    ? "练习"
    : props.page === "files" || (!c.value.sample && select("SOURCE").length)
      ? "原课"
      : "AI 讲义",
);
const chosen = ref(null),
  article = ref(),
  feed = ref(),
  process = ref(false),
  chatOpen = ref(!!role.value),
  composer = ref(),
  launcher = ref(),
  message = ref(""),
  clarifyReply = ref({}),
  answers = ref({}),
  hints = ref({}),
  minutes = ref(null),
  allowTest = ref(c.value.allowTest !== false),
  answerParsing = ref({}),
  answerNotes = ref({}),
  answerErrors = ref({});
const current = computed(
  () =>
    chosen.value ||
    (tab.value === "原课" && select("SOURCE")[0]) ||
    select(...tabs[tab.value])
      .filter((i) => !["ANSWER", "TASK"].includes(i.kind))
      .at(-1) ||
    (tab.value === "AI 讲义" && (select("CONCEPT")[0] || select("SOURCE")[0])) || null,
);
const pendingClarify = computed(() => {
  const answered = new Set(select("REQUEST").flatMap(i => i.refs || []));
  return select("CLARIFY").findLast(i => !answered.has(i.key));
});
const path = computed(() => tasks(c.value)),
  history = computed(() => rounds(c.value));
const lastRequest = computed(() =>
  c.value.items.filter((i) => i.role === "STUDENT" && i.kind === "REQUEST").at(-1),
);
const experimentText = ref(lastRequest.value?.content || "");
const experimentMinutes = ref(select("PLAN").at(-1)?.minutes || 15);
const experimentAllowTest = ref(true);
watch(lastRequest, (request) => {
  if (!experimentText.value && request?.content) experimentText.value = request.content;
}, { immediate: true });
const fixedCourse = computed(() =>
  history.value.length > 0 && history.value.every((round) => round.baseline),
);
const summary = computed(() => {
  const row = select("SUMMARY").at(-1);
  if (!row) return null;
  try {
    return { ...JSON.parse(row.content), key: row.key };
  } catch {
    return { conclusion: row.content, evidence: [], unresolved: [], next_action: "", key: row.key };
  }
});
const planHistory = computed(() => c.value.items.filter((i) => i.kind === "PLAN"));
const index = ref(Math.max(0, history.value.length - 1));
const calls = computed(() => history.value[index.value]?.calls || []);
const tokens = computed(() =>
  calls.value.reduce(
    (n, a) => n + (a.usage?.input || 0) + (a.usage?.output || 0),
    0,
  ),
);
const chat = computed(() =>
  c.value.items.filter((i) => ["REPLY", "REQUEST", "ANSWER"].includes(i.kind)),
);
const refs = (i) => (i?.refs || []).map(lookup).filter(Boolean);
function traceSources(root) {
  const seen = new Set(),
    out = [];
  function visit(i) {
    if (!i || seen.has(i.key)) return;
    seen.add(i.key);
    if (i.kind === "SOURCE") out.push(i);
    else refs(i).forEach(visit);
  }
  visit(root);
  return out;
}
function runExperiment() {
  const text = experimentText.value.trim();
  if (!text || props.busy || c.value.sample) return;
  emit("experiment", {
    text,
    minutes: experimentMinutes.value,
    allowTest: experimentAllowTest.value,
  });
}
const sources = computed(() => traceSources(current.value));
const originals = computed(() => select("SOURCE"));
const ready = computed(() => originals.value.length > 0);
const selectedSource = computed(() => sources.value[0] || originals.value[0]);
const location = computed(() => selectedSource.value?.location);
const samePage = (a, b) => a?.page != null && a.page === b?.page &&
  a.sourceId === b.sourceId && a.courseId === b.courseId;
const sameVideo = (a, b) => a?.media === "video" && b?.media === "video" &&
  a.sourceId === b.sourceId && a.courseId === b.courseId;

const sourceChoices = computed(() => {
  const pages = new Set();
  return originals.value.filter(({ location: loc }) => {
    if (loc?.page == null) return true;
    const key = JSON.stringify([loc.courseId, loc.sourceId, loc.page]);
    if (pages.has(key)) return false;
    pages.add(key);
    return true;
  });
});
const sourceIndex = computed(() => sourceChoices.value.findIndex(i =>
  i.key === selectedSource.value?.key || samePage(i.location, location.value)));

const sourcePane = ref();
const seekRevision = ref(0);
const videoTimeline = computed(() => originals.value.filter(i => sameVideo(i.location, location.value)));
const videoTime = ref(null);
const videoPlaying = ref(false);
const attemptedScopes = new Set();
const blockSeconds = 20;
const videoBlock = computed(() => {
  const time = videoTime.value ?? location.value?.startSeconds;
  return location.value?.media === "video" && Number.isFinite(time)
    ? Math.floor(time / blockSeconds) * blockSeconds : null;
});
const scopedSources = computed(() => {
  const loc = location.value;
  if (!loc) return [];
  if (loc.page != null) return originals.value.filter(i => samePage(i.location, loc));
  if (videoBlock.value == null) return [selectedSource.value];
  const from = videoBlock.value;
  const to = from + blockSeconds;
  return videoTimeline.value.filter(({ location: l }) => Number.isFinite(l.startSeconds) &&
    l.startSeconds < to && (l.startSeconds >= from || l.endSeconds > from))
    .sort((a, b) => a.location.startSeconds - b.location.startSeconds);
});
const pageImage = computed(() => location.value?.page == null ? null :
  scopedSources.value.find(i => i.location.evidence?.imagePath)?.location.evidence.imagePath);
const sourceText = computed(() => {
  const rows = scopedSources.value;
  const preferred = rows.filter(i => ["asr", "slide_text", "pdf_text"].includes(i.location?.method));
  return [...new Set((preferred.length ? preferred : rows).map(i => i.content))].join("\n");
});
const scopedConcepts = computed(() => {
  if (tab.value !== "原课") return [];
  const keys = new Set(scopedSources.value.map(i => i.key));
  return select("CONCEPT").filter(i => traceSources(i).some(x => keys.has(x.key)));
});
function timestamp(seconds) {
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}
const scopeLabel = computed(() => videoBlock.value == null
  ? (selectedSource.value ? position(selectedSource.value) : "")
  : timestamp(videoBlock.value) + "–" + timestamp(videoBlock.value + blockSeconds));
function followPlayback(time) {
  if (tab.value !== "原课") return;
  videoTime.value = time;
  const segment = sourceAtTime(videoTimeline.value, time);
  if (segment && segment.key !== selectedSource.value?.key) chosen.value = segment;
}
watch(tab, () => sourcePane.value?.scrollTo(0,0));

const scopeKey = computed(() => scopedSources.value.map(i => i.key).join(","));
async function generateKnowledge() {
  if (props.busy || !scopeKey.value || props.page !== "room") return;
  attemptedScopes.add(scopeKey.value);
  const text = "请用简体中文提取所选原课范围的知识点（" + scopeLabel.value +
    "）。只使用提供的课程资料，保留每个知识点的出处。";
  if (c.value.sample) return emit("copy", c.value, "guide", minutes.value, text);
  await props.ask(c.value, { text, role: "guide", sourceKeys: scopedSources.value.map(i => i.key) });
}
watch([scopeKey, () => scopedConcepts.value.length, videoPlaying, () => props.busy, tab, () => props.page],
  ([key, count, playing, busy, pane, page], _, cleanup) => {
    if (!key || count || playing || busy || page !== "room" || pane !== "原课" || c.value.sample ||
        !["video", "ppt", "pptx", "pdf"].includes(location.value?.media) || attemptedScopes.has(key)) return;
    const timer = setTimeout(generateKnowledge, 850);
    cleanup(() => clearTimeout(timer));
  }, { immediate: true });
function consult(group = process.value) {
  process.value = group;
  chatOpen.value = true;
  nextTick(() => {
    const target = pendingClarify.value && feed.value?.querySelector(".clarify-card textarea");
    (target || composer.value)?.focus();
  });
}
function dismissChat() {
  chatOpen.value = false;
  nextTick(() => launcher.value?.focus());
}
function show(i) {
  if (!i) return;
  if (props.page !== "room") return emit("go", "room", c.value, i);
  tab.value = Object.keys(tabs).find((k) => tabs[k].includes(i.kind)) || "";
  chosen.value = i;
  videoTime.value = null;
  seekRevision.value++;
  sourcePane.value?.scrollTo(0, 0);
  nextTick(() => {
    article.value?.scrollTo(0, 0);
    article.value?.scrollIntoView({ block: "nearest" });
  });
}
if (props.page === "room" && route.query.item) show(lookup(route.query.item));
function open(t) {
  tab.value = t;
  chosen.value = null;
  videoTime.value = null;
  seekRevision.value++;
  article.value?.scrollTo(0, 0);
}
function name(r) {
  return mentors[r?.toLowerCase()]?.[0] || r;
}
const destination = {
  guide: "知识点",
  planner: "学习路径",
  assessor: "练习",
  diagnostician: "练习",
  tutor: "AI 讲义",
};
function selectRole() {
  if (destination[role.value]) open(destination[role.value]);
}
function point(r) {
  role.value = role.value === r ? "" : r;
  selectRole();
}
function state(a, j) {
  if (a.error) return "校验失败";
  if (a.withdrawn) return "已撤回 " + a.withdrawn + " 项";
  if (
    calls.value
      .slice(0, j)
      .some((b) => a.stage === b.stage && (b.error || b.withdrawn))
  )
    return "重新交付";
  return "";
}
const trigger = computed(
  () => c.value.items.filter((i) => i.role === "STUDENT")[index.value]?.content,
);
if (role.value) selectRole();
function quick(text) {
  if (c.value.sample)
    return emit("copy", c.value, "tutor", minutes.value, text);
  message.value = text;
  role.value = "tutor";
  process.value = false;
  consult(false);
  nextTick(() => feed.value?.scrollIntoView({ block: "nearest" }));
}
async function send(exercise) {
  if (c.value.sample) return emit("copy", c.value, role.value);
  const text = (
    exercise ? answers.value[exercise] || "" : message.value
  ).trim();
  if (!text || props.busy) return;
  const ok = await props.ask(c.value, {
    text,
    exercise,
    role: exercise
      ? role.value === "diagnostician"
        ? role.value
        : null
      : role.value,
    minutes: minutes.value,
    hinted: !!exercise && !!hints.value[exercise],
    allowTest: allowTest.value,
  });
  if (ok) {
    if (exercise) {
      delete answers.value[exercise];
      delete hints.value[exercise];
      open("学情");
    } else if (message.value.trim() === text) message.value = "";
    role.value = "";
  }
}
async function sendClarify() {
  const key = pendingClarify.value?.key;
  const text = (clarifyReply.value[key] || "").trim();
  if (!text || props.busy) return;
  if (!pendingClarify.value) return;
  const ok = await props.ask(c.value, { text, role: "", minutes: minutes.value, allowTest: allowTest.value, clarification: pendingClarify.value.key });
  if (ok) delete clarifyReply.value[key];
}
async function ocrAnswer(event, exercise) {
  const file = event.target.files?.[0];
  if (!file) return;
  answerErrors.value[exercise] = "";
  answerNotes.value[exercise] = "";
  if (file.size > 100 * 1024 ** 2) {
    answerErrors.value[exercise] = "图片请控制在 100 MB 以内";
    event.target.value = "";
    return;
  }
  answerParsing.value[exercise] = true;
  try {
    const body = new FormData();
    body.append("file", file);
    const { data } = await api.post("/materials/parse", body, {
      timeout: 610000,
      silent: true,
      headers: { "Content-Type": "multipart/form-data" },
    });
    const text = (data.segments || [])
      .map((segment) => segment.text?.trim())
      .filter(Boolean)
      .join("\n");
    if (!text) throw Error("没有识别到文字；请直接输入答案，或换一张更清晰的图片");
    const existing = (answers.value[exercise] || "").trim();
    answers.value[exercise] = [existing, "【图片识别】\n" + text]
      .filter(Boolean)
      .join("\n\n");
    answerNotes.value[exercise] = `已识别 ${file.name}，请核对后再提交`;
  } catch (err) {
    answerErrors.value[exercise] =
      err.response?.data?.message || err.message || "答题图片识别失败";
  } finally {
    answerParsing.value[exercise] = false;
    event.target.value = "";
  }
}
watch(
  () => history.value.length,
  (n) => {
    index.value = Math.max(0, n - 1);
    if (!n || props.page !== "room" || tab.value === "原课") return;
    const out = calls.value
      .flatMap((a) => a.outputs || [])
      .map(lookup)
      .filter(Boolean);
    const best = [
      "DIAGNOSIS",
      "LESSON",
      "QUIZ",
      "PRACTICAL",
      "PLAN",
      "CONCEPT",
      "REPORT",
    ]
      .map((k) => out.find((i) => i.kind === k))
      .find(Boolean);
    if (best) {
      chosen.value = best;
      tab.value = Object.keys(tabs).find((k) => tabs[k].includes(best.kind));
      article.value?.scrollTo(0, 0);
    }
  },
);
watch(
  [
    () => chat.value.length,
    process,
    chatOpen,
    () => c.value.running?.messages?.length,
    () => history.value.length,
  ],
  () =>
    nextTick(() => {
      if (feed.value) feed.value.scrollTop = feed.value.scrollHeight;
    }),
  { immediate: true },
);
const left = ref(1500),
  running = ref(false);
const timer = setInterval(() => {
  if (running.value && left.value > 0 && !--left.value) running.value = false;
}, 1000);
onUnmounted(() => clearInterval(timer));
const clock = computed(() =>
  [Math.floor(left.value / 60), left.value % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":"),
);
const stage = { clarity: "可读性复核", route: "调度", audit: "核查", reply: "回复" };
const wide = ref(false);
function followDiscussion(i) { show(i); if (window.innerWidth < 1170) dismissChat(); }
const actionName = (key) =>
  ({
    route: "学伴调度",
    audit: "导学核查",
    clarity: "可读性复核",
    review: "讲解复核",
    report: "学习报告",
    reply: "学伴汇总",
  })[key] || name(key);
function decisionLabel(a) {
  if (a.verdict) {
    if (a.stage === "clarity") return a.verdict === "pass" ? "可读性通过" : "可读性改写";
    return { passed: "诊断通过", difficulty: "需要补学", ambiguous: "证据不足" }[a.verdict] || a.verdict;
  }
  if (a.action) {
    if (a.stage === "audit") return a.action === "approve" ? "核查通过" : "要求修订";
    if (a.stage === "review") return a.action === "clarify" ? "请求补充" : "小测复核";
    return a.action;
  }
  if (Array.isArray(a.actions) && a.actions.length)
    return "调度 → " + a.actions.map(actionName).join("、");
  return "";
}
</script>
<template>
  <div v-if="['lab', 'growth', 'files'].includes(page)" class="zm-wrap detail">
    <template v-if="page === 'lab'">
      <div class="lab">
        <div class="heading">
          <h1>协作实验室</h1>
          <small>{{ c.sample ? "示例回放" : fixedCourse ? "固定轮询对照副本" : "课程调用记录" }}</small>
          <button class="lab-back" @click="emit('go', 'room', c)">回到学习 <Ico name="arrow" /></button>
        </div>
        <section class="experiment-panel" aria-label="对照实验">
          <div class="experiment-head">
            <div>
              <span class="experiment-kicker">对照实验</span>
              <h2>固定轮询只作基线，日常学习仍走自动调度</h2>
              <p v-if="fixedCourse">这是固定轮询对照副本；原课程和它的讨论记录仍保留在“我的课程”里。</p>
              <p v-else>这不是“做一个更差的版本”：固定轮询仍然使用同一批专业导师，只是不允许根据内容改派、跳过或返修。它在常规任务上可能更快、更便宜，这正是实验要比较的。</p>
            </div>
          </div>
          <div class="experiment-compare">
            <div class="experiment-mode">
              <strong>日常学习 · 自动调度</strong>
              <small>学伴按问题决定谁发言；能跳过、返修和交班。</small>
            </div>
            <div class="experiment-mode baseline">
              <strong>固定轮询 · 对照基线</strong>
              <small>同一批导师按预设顺序轮到；不判断是否需要、不因核查结果返修。</small>
              <details class="experiment-order">
                <summary>查看固定顺序</summary>
                <p>新学习：导学 → 讲解复核 → 规划 → 导学核查 → 讲解 → 测评 → 学伴汇总</p>
                <p>作答：诊断 → 讲解 → 规划 → 导学核查 → 规划报告 → 测评 → 学伴汇总</p>
              </details>
            </div>
          </div>
          <form class="experiment-form" @submit.prevent="runExperiment">
            <label>对照请求
              <textarea
                v-model="experimentText"
                rows="2"
                placeholder="用和日常学习相同的一句话发起对照…"
                aria-label="对照请求"
              />
            </label>
            <div class="experiment-controls">
              <label>时长
                <select v-model.number="experimentMinutes" aria-label="对照时长">
                  <option v-for="n in [4, 5, 10, 15, 20, 25, 30, 45, 60]" :value="n">{{ n }} 分钟</option>
                </select>
              </label>
              <label class="experiment-check">
                <input type="checkbox" v-model="experimentAllowTest" />
                允许出题
              </label>
              <button
                class="primary"
                type="submit"
                :disabled="!!busy || !experimentText.trim() || !ready || c.sample"
              >
                {{ busy || "生成固定轮询对照副本" }}
              </button>
            </div>
            <p v-if="c.sample" class="experiment-hint">示例课程仅供参考；新建自己的课程后可以运行对照实验。</p>
            <p v-else-if="!ready" class="experiment-hint">当前没有课程资料。添加资料后即可运行固定轮询。</p>
            <p v-else class="experiment-hint">
              会复制当前课程资料到新课程，不改动当前课程；固定轮询结果会写入新课程。判定先看用户条件是否被遵守，再看质量、Token、调用次数和耗时。
            </p>
          </form>
        </section>
        <div v-if="planHistory.length > 1" class="plan-history">
          <h3>计划变化</h3>
          <div class="plan-history-row">
            <span
              v-for="(plan, j) in planHistory"
              :key="plan.key"
              class="plan-history-item"
              :class="{ stale: !!plan.invalidatedBy }"
            >
              {{ plan.title }} · {{ plan.minutes }} 分钟
              <small>{{ plan.invalidatedBy ? "已失效" : "当前" }}</small>
            </span>
          </div>
        </div>
        <div class="bar">
          <button
            v-for="(r, j) in history"
            :class="{ sel: index === j }"
            @click="index = j"
          >
            第 {{ j + 1 }} 轮</button
          ><span>{{ history[index]?.baseline ? "固定轮询对照 · " : "" }}{{ tokens.toLocaleString() }} tokens</span>
        </div>
        <p v-if="trigger">本轮输入 · {{ trigger }}</p>
        <div class="flow">
          <template v-for="(a, j) in calls"
            ><Ico v-if="j" name="arrow" /><button
              @click="$refs.steps[j].scrollIntoView({ block: 'nearest' })"
            >
              <span class="portrait"><Art :name="a.role" /></span
              >{{ stage[a.stage] || name(a.role)
              }}<small
                v-if="state(a, j)"
                :class="{ warning: a.error || a.withdrawn }"
                >{{ state(a, j) }}</small
              >
            </button></template
          >
        </div>
        <article v-for="(a, j) in calls" ref="steps">
          <h3>
            {{ j + 1 }} · {{ name(a.role) }} {{ stage[a.stage] }}
            <small
              v-if="state(a, j)"
              :class="{ warning: a.error || a.withdrawn }"
              >{{ state(a, j) }}</small
            >
            <small v-if="decisionLabel(a)" class="decision-state">{{ decisionLabel(a) }}</small>
          </h3>
          <p>{{ a.reason || a.error }}</p>
          <p v-if="a.next" class="decision">
            <small
              >{{
                a.next.length ? "下一步 · " + actionName(a.next[0]) : "本轮结束"
              }}
              {{
                a.pending?.length
                  ? "　待处理 · " + a.pending.map(actionName).join("、")
                  : ""
              }}</small
            >
          </p>
          <button v-for="o in (a.outputs || []).filter((o) => lookup(o)?.kind !== 'SUMMARY')" @click="show(lookup(o))">
            {{ lookup(o)?.title }}
          </button>
        </article>
        <p v-if="!history.length">完成一次学伴对话后可查看调度记录。</p>
      </div></template
    >
    <template v-else-if="page === 'growth'">
      <Art name="flight" class="flying" />
      <h1>学习成长</h1>
      <p>
        {{ c.title }} · 已完成 {{ path.filter((t) => done[t.key]).length }} /
        {{ path.length }} 项任务，进度保存在当前浏览器。
      </p>
      <h2>知识地图</h2>
      <div class="road">
        <button v-for="(i, j) in select('CONCEPT')" @click="show(i)">
          <b>{{ j + 1 }}</b
          >{{ i.title }}
        </button>
      </div>
      <h2>诊断与反馈</h2>
      <button
        v-for="i in select('DIAGNOSIS', 'MASTERY', 'REPORT')"
        class="result"
        @click="show(i)"
      >
        {{ i.title }}<Ico name="right" />
      </button>
      <p v-if="!select('DIAGNOSIS', 'MASTERY', 'REPORT').length">
        提交练习后，学情诊断会显示在这里。
      </p>
      <button
        class="outline"
        @click="
          show(select('QUIZ', 'PRACTICAL').at(-1) || select('LESSON').at(-1))
        "
        v-if="select('QUIZ', 'PRACTICAL', 'LESSON').length"
      >
        继续学习 <Ico name="arrow" />
      </button>
    </template>
    <template v-else
      ><h1>课程资料</h1>
      <p>切换顶部课程，查看对应的原始片段。</p>
      <button class="result" v-for="i in select('SOURCE')" @click="show(i)">
        {{ i.title }}<small>{{ position(i) }}</small>
      </button>
      <p v-if="!select('SOURCE').length">该课程尚未导入资料。</p></template
    >
  </div>
  <div v-else class="room paired" :class="{ chatting: chatOpen, expanded: wide && process }"
    @keydown.esc="chatOpen && dismissChat()">
    <section class="study">
      <div class="reader-head">
        <h3>对照学习</h3>
        <button
          @click="
            running = !running;
            if (!left) left = 1500;
          "
        >
          <Ico name="time" :size="17" />{{ clock }}
          {{ running ? "暂停" : "开始" }}</button
        ><button class="outline" @click="consult(true)">
          <Ico name="team" :size="17" />导师群聊
        </button>
      </div>
      <div class="tabs">
        <button
          v-for="(_, t) in tabs"
          :class="{ active: tab === t }"
          @click="open(t)"
        >
          {{ t }}
        </button>
      </div>
      <article v-if="summary" class="summary-card" aria-label="本轮结论">
        <div class="summary-top">
          <span>本轮结论</span>
          <small>导师团共同汇总</small>
        </div>
        <p class="summary-conclusion">{{ summary.conclusion }}</p>
        <p v-if="summary.unresolved?.length" class="summary-unresolved">
          <b>未解决</b>{{ summary.unresolved.join("；") }}
        </p>
        <p v-if="summary.next_action" class="summary-next">
          <b>下一步</b>{{ summary.next_action }}
        </p>
        <p v-if="summary.evidence?.length" class="summary-evidence">
          <b>依据</b>{{ summary.evidence.join("、") }}
        </p>
      </article>
      <div class="split-reading" :class="{ 'original-view': tab === '原课' }">
        <article ref="sourcePane" class="reader original">
          <div class="panel-title">原课资料 <small v-if="sourceIndex >= 0">{{ sourceIndex + 1 }} / {{ sourceChoices.length }}</small></div>
          <template v-if="selectedSource">
            <div class="source-controls">
              <button aria-label="上一片段" :disabled="sourceIndex <= 0" @click="show(sourceChoices[sourceIndex-1])">‹</button>
              <select aria-label="选择原课片段" :value="sourceChoices[sourceIndex]?.key || selectedSource.key" @change="show(lookup($event.target.value))">
                <option v-for="(i,j) in sourceChoices" :key="i.key" :value="i.key">
                  {{ j+1 }} · {{ position(i) }} · {{ i.location?.evidence?.filename || i.title }}
                </option>
              </select>
              <button aria-label="下一片段" :disabled="sourceIndex < 0 || sourceIndex >= sourceChoices.length-1" @click="show(sourceChoices[sourceIndex+1])">›</button>
            </div>
            <strong>{{ position(selectedSource) }}</strong>
            <small v-if="!items.includes(selectedSource)"> · 历史版本</small>
            <SourceEvidence :item="selectedSource" :page-image="pageImage" :media-only="tab === '原课'"
              :seek-revision="seekRevision" @playback-time="followPlayback" @playback-state="videoPlaying = $event" />
            <p v-if="location?.page && !pageImage && tab === '原课'" class="page-text">{{ sourceText }}</p>
          </template>
          <p v-else>课程暂无原始资料。</p>
        </article>
      <article ref="article" class="reader interpretation">
        <div class="panel-title">{{ tab === '原课' ? '对应知识点' : (kinds[current?.kind] || tab) }}</div>
        <div v-if="tab !== '原课' && tabs[tab] && select(...tabs[tab]).length > 1" class="chips">
          <button
            v-for="i in select(...tabs[tab])"
            :class="{ sel: i === current }"
            @click="show(i)"
          >
            {{ kinds[i.kind] }} {{ select(...tabs[tab]).indexOf(i) + 1 }}
          </button>
        </div>
        <div v-if="tab === '学习路径'" class="path-list">
          <label v-for="i in path" :key="i.key"><input type="checkbox" :checked="done[i.key]" @change="emit('toggle', i.key)" />
            <button @click="show(i)">{{ i.title }} · {{ i.minutes }} 分钟</button>
          </label>
        </div>
        <template v-if="tab === '原课'">
          <h2 v-if="scopeLabel" class="scope-heading">{{ scopeLabel }}</h2>
          <section v-for="point in scopedConcepts" :key="point.key" class="scoped-point">
            <h3>{{ point.title }}</h3>
            <div class="copy" v-html="renderSimpleMarkdown(point.content)" />
            <blockquote v-if="point.quote" class="quote-source">原文依据：{{ point.quote }}</blockquote>
          </section>
          <p v-if="!scopedConcepts.length && scopedSources.length" class="scope-note">这个范围暂未整理知识点。</p>
          <p v-else-if="!scopedSources.length" class="scope-note">这个范围没有可用于提取知识点的内容。</p>
          <button v-if="!scopedConcepts.length && scopedSources.length && !busy" class="outline"
            @click="generateKnowledge">{{ location?.page ? "提取本页知识点" : "提取本段知识点" }}</button>
          <details v-if="sourceText" class="scope-text" :open="!scopedConcepts.length">
            <summary>{{ location?.media === 'video' ? '查看本段转写或画面文字' : '查看原课文字' }}</summary>
            <p>{{ sourceText }}</p>
          </details>
        </template>
        <template v-else-if="current">
          <small
            >{{
              current.role === "PLUGIN"
                ? "课程资料"
                : current.role === "STUDENT"
                  ? "学生"
                  : name(current.role)
            }}
            · {{ kinds[current.kind] }}
            {{ items.includes(current) ? "" : " · 历史版本" }}</small
          >
          <h1>{{ current.title }}</h1>
          <strong v-if="current.location">{{ position(current) }}</strong>
          <Art
            v-if="c.id === 'cloud' && current.kind === 'LESSON'"
            name="diagram"
            class="diagram"
          />
          <div :class="['copy', { 'concept-copy': current.kind === 'CONCEPT' }]"
            v-html="renderSimpleMarkdown(current.content)"
          />
          <blockquote v-if="current.quote" class="quote-source">原文依据：{{ current.quote }}</blockquote>
          <div v-if="sources.length" class="chips">
            原课出处<button v-for="i in sources" :class="{sel:i === selectedSource}" @click="show(i)">
              <Ico name="link" :size="15" />{{ position(i) }} · {{ i.title }}
            </button>
          </div>
          <details v-if="refs(current).length">
            <summary>查看关联内容 · {{ refs(current).length }}</summary>
            <button class="result" v-for="i in refs(current)" @click="show(i)">
              {{ i.title }}
            </button>
          </details>
          <template
            v-if="
              ['QUIZ', 'PRACTICAL'].includes(current.kind) &&
              items.includes(current)
            "
          >
            <p v-if="c.sample">
              示例题仅供阅读。使用这份资料新建课程后，可提交答案并获得诊断。
            </p>
            <form v-else @submit.prevent="send(current.key)">
              <textarea
                v-model="answers[current.key]"
                rows="5"
                placeholder="写下答案和思路；公式可用文字或 $...$ 表示…"
              /><label
                ><input
                  type="checkbox"
                  v-model="hints[current.key]"
                />使用过提示</label
              >
              <div class="answer-ocr">
                <label
                  class="outline"
                  :class="{ disabled: !!busy || answerParsing[current.key] }"
                >
                  <Ico name="clip" :size="15" />{{
                    answerParsing[current.key] ? "正在识别答案…" : "上传答案图片（OCR）"
                  }}
                  <input
                    type="file"
                    accept="image/*"
                    capture="environment"
                    hidden
                    :disabled="!!busy || !!answerParsing[current.key]"
                    @change="ocrAnswer($event, current.key)"
                  />
                </label>
                <small v-if="answerNotes[current.key]">{{ answerNotes[current.key] }}</small>
                <small v-if="answerErrors[current.key]" class="error-text">{{ answerErrors[current.key] }}</small>
              </div>
              <p class="answer-hint">
                OCR 只把图中的文字转成草稿；数学公式、上下标和图形结构可能识别不准，提交前请核对。画图题请同时用文字说明图的关键结构。
              </p>
              <button
                :disabled="!!busy || !answers[current.key]?.trim()"
                class="primary"
              >
                提交给学情诊断
              </button>
            </form>
          </template>
        </template>
        <p v-else>
          {{ busy || "暂时没有这类成果。可以在学伴对话中提出学习需求。" }}
        </p>
      </article>
      </div>
      <footer>
        <button ref="launcher" class="consult" :aria-expanded="chatOpen" aria-controls="course-chat" @click="consult()">
          <Ico name="team" :size="18" /><span>{{ pendingClarify && !c.sample ? "导师需要你补充信息，点击查看" : message || (process ? "咨询导师团，讨论下一步怎么学…" : "咨询学伴，问问这部分怎么理解…") }}</span>
          <Ico name="send" :size="17" />
        </button>
        <button
          class="outline"
          @click="
            quick('请换个角度讲解「' + (current?.title || c.title) + '」。')
          "
        >
          {{ c.sample ? "新建并追问" : "没听懂" }}</button
        ><button class="primary" @click="open('练习')">
          开始挑战<Ico name="arrow" />
        </button>
      </footer>
    </section>
    <button v-if="chatOpen" class="chat-shade" aria-label="返回课程" @click="dismissChat"></button>
    <aside v-show="chatOpen" id="course-chat" class="chat" aria-label="学伴和导师群聊">
      <h3>
        <Ico name="team" />AI 导师团<button
          v-if="process"
          class="widen"
          @click="wide = !wide"
        >
          {{ wide ? "收起" : "展开群聊" }}
        </button>
        <button class="close-drawer" aria-label="收起对话侧栏" @click="dismissChat"><Ico name="close" /></button>
      </h3>
      <div class="faces">
        <button
          v-for="([n], r) in mentors"
          :title="'点名' + n"
          :aria-label="'点名' + n"
          :class="{ picked: role === r }"
          @click="point(r)"
        >
          <span class="portrait"><Art :name="r" /></span>
        </button>
      </div>
      <div class="tabs">
        <button :class="{ active: !process }" @click="process = false">
          学伴对话</button
        ><button :class="{ active: process }" @click="process = true">
          导师群聊
        </button>
      </div>
      <div class="feed" ref="feed">
        <GroupFeed
          v-if="process"
          :course="c"
          :history="history"
          @show="followDiscussion"
          @lab="emit('go', 'lab', c)"
        />
        <template v-else>
          <div
            v-for="i in chat"
            class="bubble"
            :class="{ mine: i.role === 'STUDENT' }"
          >
            <strong>{{
              i.role === "STUDENT" ? (c.sample ? "示例学生" : "我") : "智能学伴"
            }}</strong>
            <div class="copy" v-html="renderSimpleMarkdown(i.content)" />
          </div>
        </template>
        <article v-if="pendingClarify && !c.sample" class="clarify-card">
          <span class="clarify-tag">需要你补充</span>
          <h3>{{ pendingClarify.title }}</h3>
          <div
            class="clarify-body"
            v-html="renderSimpleMarkdown(pendingClarify.content)"
          />
          <textarea
            v-model="clarifyReply[pendingClarify.key]"
            rows="2"
            placeholder="写下缺失的条件、材料或你的想法…"
            aria-label="补充信息"
          />
          <button
            class="primary"
            :disabled="!!busy || !clarifyReply[pendingClarify.key]?.trim()"
            @click="sendClarify"
          >
            提交补充 <Ico name="send" />
          </button>
        </article>
        <p v-if="busy && c.running && !process" role="status">{{ busy }}…</p>
      </div>
      <div class="compose">
        <button
          class="outline"
          v-if="c.running"
          :disabled="c.running.stopped"
          @click="emit('stop', c)"
        >
          {{ c.running.stopped ? "等待当前调用结束" : "停止本轮讨论" }}
        </button>
        <small v-if="role && !c.sample"
          >仅由{{ name(role) }}执行 · 选择自动调度可恢复协作</small
        >
        <label
          ><select aria-label="点名导师" v-model="role" @change="selectRole">
            <option value="">@ 自动调度</option>
            <option v-for="([n], r) in mentors" :value="r">@ {{ n }}</option>
          </select>
          <select v-model="minutes" aria-label="剩余时间">
            <option :value="null">不限时长</option>
            <option v-for="n in [4, 5, 10, 15, 25, 30, 45, 60]" :value="n">
              剩 {{ n }} 分钟
            </option>
          </select></label
        >
        <label class="allow-test"
          ><input type="checkbox" v-model="allowTest" />允许出题</label
        >
        <small v-if="c.sample" class="preview-tip"
          >{{
            role ? "已选 " + name(role) + " · " : ""
          }}示例仅回放，新建课程后可对话</small
        ><button
          v-if="c.sample"
          class="primary"
          @click="emit('copy', c, role, minutes)"
        >
          用这份资料新建课程 <Ico name="arrow" />
        </button>
        <button
          v-else-if="role === 'diagnostician'"
          class="outline"
          @click="open('练习'); dismissChat()"
        >
          在练习中作答后诊断
        </button>
        <form v-else @submit.prevent="send()">
          <textarea
            ref="composer" v-model="message"
            rows="2"
            @keydown.enter.exact="
              !$event.isComposing && ($event.preventDefault(), send())
            "
            :placeholder="
              process ? '向导师团提问，或补充学习条件…' : '输入问题，或 @导师…'
            "
          /><button
            class="primary"
            aria-label="发送"
            :disabled="!!busy || !message.trim()"
          >
            <Ico name="send" />
          </button>
        </form>
      </div>
    </aside>
  </div>
</template>
