<script setup>
import { ref, computed, watch, nextTick, onUnmounted } from "vue";
import { useRoute } from "vue-router";
import { active, mentors, kinds, position, rounds, tasks } from "./courses";
import { renderSimpleMarkdown } from "../utils/simpleMarkdown";
import SourceEvidence from "./SourceEvidence.vue";
import GroupFeed from "./GroupFeed.vue";
import Art from "./Art.vue";
import Ico from "./Ico.vue";
const props = defineProps(["course", "page", "busy", "done", "ask"]);
const emit = defineEmits(["go", "toggle", "copy", "stop"]);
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
const pending = i => i.location?.evidence?.pending;
const ready = computed(() => select("SOURCE").some(i => !pending(i)));
function reviewed(key) {
  show(select("SOURCE").find(pending) || lookup(key));
}
async function generate() {
  if (await props.ask(c.value, c.value.initial)) delete c.value.initial;
}
const tab = ref(
  props.page === "files" || c.value.initial || (select("SOURCE").some(pending) && !select("LESSON").length)
    ? "原课"
    : role.value === "diagnostician"
      ? "练习"
      : "AI 讲义",
);
const chosen = ref(null),
  article = ref(),
  feed = ref(),
  process = ref(false),
  focus = ref(false),
  message = ref(""),
  clarifyReply = ref(""),
  answers = ref({}),
  hints = ref({}),
  minutes = ref(null);
const current = computed(
  () =>
    chosen.value ||
    select(...tabs[tab.value])
      .filter((i) => !["ANSWER", "TASK"].includes(i.kind))
      .at(-1),
);
const pendingClarify = computed(() => {
  const list = items.value;
  let at = -1;
  for (let i = 0; i < list.length; i++) if (list[i].kind === "CLARIFY") at = i;
  if (at < 0) return null;
  return list
    .slice(at + 1)
    .some((i) => i.role === "STUDENT" && ["REQUEST", "ANSWER"].includes(i.kind))
    ? null
    : list[at];
});
const readabilityReview = computed(() => {
  const cur = current.value;
  if (!cur || cur.kind !== "CONCEPT") return null;
  return (
    items.value
      .filter((i) => i.kind === "REVIEW" && (i.refs || []).includes(cur.key))
      .at(-1) || null
  );
});
const path = computed(() => tasks(c.value)),
  history = computed(() => rounds(c.value));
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
const sources = computed(() => {
  const seen = new Set(),
    out = [];
  function visit(i) {
    if (!i || seen.has(i.key)) return;
    seen.add(i.key);
    if (i.kind === "SOURCE") out.push(i);
    else refs(i).forEach(visit);
  }
  if (current.value?.kind !== "SOURCE") visit(current.value);
  return out;
});
function show(i) {
  if (!i) return;
  if (props.page !== "room") return emit("go", "room", c.value, i);
  tab.value = Object.keys(tabs).find((k) => tabs[k].includes(i.kind)) || "";
  chosen.value = i;
  nextTick(() => {
    article.value?.scrollTo(0, 0);
    article.value?.scrollIntoView({ block: "nearest" });
  });
}
if (props.page === "room" && route.query.item) show(lookup(route.query.item));
function open(t) {
  tab.value = t;
  chosen.value = null;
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
  focus.value = false;
  nextTick(() => feed.value?.scrollIntoView({ block: "nearest" }));
}
async function send(exercise) {
  if (c.value.sample) return emit("copy", c.value, role.value);
  const text = (
    exercise ? answers.value[exercise] || "" : message.value
  ).trim();
  if (!text || props.busy || (select("SOURCE").length && !ready.value)) return;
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
  const text = clarifyReply.value.trim();
  if (!text || props.busy || (select("SOURCE").length && !ready.value)) return;
  const ok = await props.ask(c.value, { text, role: "", minutes: minutes.value });
  if (ok) clarifyReply.value = "";
}
watch(
  () => history.value.length,
  (n) => {
    index.value = Math.max(0, n - 1);
    if (!n || props.page !== "room") return;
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
const stage = { route: "调度", audit: "核查", reply: "回复" };
const wide = ref(false);
const actionName = (key) =>
  ({
    route: "学伴调度",
    audit: "导学核查",
    review: "讲解复核",
    report: "学习报告",
    reply: "学伴汇总",
  })[key] || name(key);
</script>
<template>
  <div v-if="['lab', 'growth', 'files'].includes(page)" class="zm-wrap detail">
    <template v-if="page === 'lab'">
      <div class="lab">
        <div class="heading">
          <h1>协作实验室</h1>
          <small>{{ c.sample ? "示例回放" : "课程调用记录" }}</small>
        </div>
        <div class="bar">
          <button
            v-for="(r, j) in history"
            :class="{ sel: index === j }"
            @click="index = j"
          >
            第 {{ j + 1 }} 轮</button
          ><span>{{ tokens.toLocaleString() }} tokens</span>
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
          <button v-for="o in a.outputs" @click="show(lookup(o))">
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
  <div v-else class="room" :class="{ focus, wide: wide && process }">
    <aside class="directory">
      <h3>课程资料</h3>
      <button v-for="i in select('SOURCE')" @click="show(i)">
        <Ico name="file" /><span
          >{{ i.title }}<small>{{ position(i) }}</small></span
        >
      </button>
      <h3>知识目录</h3>
      <button
        v-for="(i, j) in select('CONCEPT')"
        :class="{ sel: current === i }"
        @click="show(i)"
      >
        <b>{{ j + 1 }}</b
        >{{ i.title }}
      </button>
      <h3>学习计划</h3>
      <label v-for="i in path"
        ><input
          type="checkbox"
          :checked="done[i.key]"
          @change="emit('toggle', i.key)"
        /><button @click="show(i)">
          {{ i.title }}<small>{{ i.minutes }}′</small>
        </button></label
      >
    </aside>
    <section class="study">
      <div class="reader-head">
        <button
          @click="
            running = !running;
            if (!left) left = 1500;
          "
        >
          <Ico name="time" :size="17" />{{ clock }}
          {{ running ? "暂停" : "开始" }}</button
        ><button class="outline" @click="focus = !focus">
          <Ico name="target" :size="17" />{{ focus ? "退出专注" : "专注模式" }}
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
      <article ref="article" class="reader">
        <p v-if="tab === '原课' && c.initial">
          {{ c.initial.text }}
          <button class="primary" :disabled="busy || !ready" @click="generate">用已确认资料开始学习</button>
        </p>
        <div v-if="tabs[tab] && select(...tabs[tab]).length > 1" class="chips">
          <button
            v-for="i in select(...tabs[tab])"
            :class="{ sel: i === current }"
            @click="show(i)"
          >
            {{ pending(i) ? "待核对" : kinds[i.kind] }} {{ select(...tabs[tab]).indexOf(i) + 1 }}
          </button>
        </div>
        <template v-if="current">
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
          <p v-if="readabilityReview" class="readability-note">
            可读性复核 · {{ readabilityReview.content }}
          </p>
          <strong v-if="current.location">{{ position(current) }}</strong>
          <Art
            v-if="c.id === 'cloud' && current.kind === 'LESSON'"
            name="diagram"
            class="diagram"
          />
          <SourceEvidence v-if="current.kind === 'SOURCE'" :key="current.key"
            :item="current" :course="c" :active="items.includes(current)" @reviewed="reviewed" />
          <div
            v-else
            :class="['copy', current.kind === 'CONCEPT' ? 'concept-copy' : '']"
            v-html="renderSimpleMarkdown(current.content)"
          />
          <div v-if="sources.length" class="chips">
            原课出处<button v-for="i in sources" @click="show(i)">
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
                placeholder="写下你的答案和思路…"
              /><label
                ><input
                  type="checkbox"
                  v-model="hints[current.key]"
                />使用过提示</label
              ><button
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
      <footer>
        <button
          class="outline"
          @click="
            quick('请换个角度讲解「' + (current?.title || c.title) + '」。')
          "
        >
          {{ c.sample ? "新建并追问" : "没听懂" }}</button
        ><button class="outline" @click="open('学习路径')">学习计划</button
        ><button class="primary" @click="open('练习')">
          开始挑战<Ico name="arrow" />
        </button>
      </footer>
    </section>
    <aside class="chat">
      <h3>
        <Ico name="team" />AI 导师团<button
          v-if="process"
          class="widen"
          @click="wide = !wide"
        >
          {{ wide ? "收起" : "展开群聊" }}
        </button>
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
          @show="show"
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
            <p>{{ i.content }}</p>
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
            v-model="clarifyReply"
            rows="2"
            placeholder="写下缺失的条件、材料或你的想法…"
            aria-label="补充信息"
          />
          <button
            class="primary"
            :disabled="!!busy || !clarifyReply.trim()"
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
          @click="open('练习')"
        >
          在练习中作答后诊断
        </button>
        <form v-else @submit.prevent="send()">
          <textarea
            v-model="message"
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
