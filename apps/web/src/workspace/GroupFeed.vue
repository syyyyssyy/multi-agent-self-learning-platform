<script setup>
import { computed } from "vue";
import Art from "./Art.vue";
import Ico from "./Ico.vue";
import { mentors, kinds } from "./courses";
const props = defineProps(["course", "history"]);
const emit = defineEmits(["show", "lab"]);
const groups = computed(() => {
  const map = new Map(props.course.items.map((i) => [i.key, i]));
  const students = props.course.items.filter((i) => i.role === "STUDENT");
  const used = new Set();
  const groups = props.history.map((r, j) => {
    const origin = map.get(map.get(r.key)?.refs?.[0]);
    const user = origin?.role === "STUDENT" ? origin : students[j];
    used.add(user?.key);
    return {
      key: r.key,
      user,
      calls: r.calls,
      legacy: !r.calls.some((i) => i.message),
    };
  });
  const live = props.course.running;
  for (const u of students)
    if (!used.has(u.key))
      groups.push({
        key: u.key,
        user: u,
        calls: u.key === live?.key ? live.messages : [],
        live: u.key === live?.key,
      });
  return groups.sort(
    (a, b) => students.indexOf(a.user) - students.indexOf(b.user),
  );
});
const label = (r) => mentors[r]?.[0] || r;
// Keep the original archived response intact, but omit an unfinished trailing clause in the bubble.
const display = (a) => {
  const text = a.message || a.reason || "";
  return /[以并或与和及将把]$/.test(text) && text.includes("。")
    ? text.slice(0, text.lastIndexOf("。") + 1)
    : text;
};
const parent = (a, g) => g.calls.find((x) => x.id && x.id === a.respond_to);
const posted = (g) =>
  g.calls.filter((a) => !a.error && (a.message || a.reason));
const outputs = (a) =>
  (a.outputs || [])
    .map((k) => props.course.items.find((i) => i.key === k))
    .filter((i) => i && !["TASK", "REPLY", "CLARIFY", "SUMMARY"].includes(i.kind));
</script>
<template>
  <div class="discussion">
    <p v-if="!groups.length">
      说说你想学什么、有哪些困难，以及能用多少时间。学伴会邀请需要的导师加入。
    </p>
    <section v-for="(g, j) in groups" :key="g.key">
      <div class="round-title">
        {{
          g.live
            ? "当前讨论"
            : g.calls.length
              ? "第 " + (history.findIndex((i) => i.key === g.key) + 1) + " 轮"
              : "未交付"
        }}
        {{ g.legacy ? " · 旧版协作摘要" : "" }}
      </div>
      <div class="bubble mine" v-if="g.user">
        <strong>{{ course.sample ? "示例学生" : "我" }}</strong>
        <p>{{ g.user.content }}</p>
      </div>
      <div
        v-for="a in posted(g)"
        :key="a.id || a.reason"
        class="speech"
        :class="{ revoked: a.withdrawn }"
      >
        <span class="portrait"><Art :name="a.role" /></span>
        <div>
          <strong>{{ label(a.role) }}</strong>
          <small v-if="a.withdrawn"> 已撤回</small>
          <div class="words">
            <div v-if="parent(a, g)" class="quotation">
              接续 {{ label(parent(a, g).role) }} · {{ display(parent(a, g)) }}
            </div>
            {{ display(a) }}
          </div>
          <button
            v-for="item in outputs(a)"
            :key="item.key"
            class="delivery"
            @click="emit('show', item)"
          >
            <Ico name="file" :size="15" />{{ kinds[item.kind] }} ·
            {{ item.title }}<Ico name="right" :size="14" />
          </button>
        </div>
      </div>
      <p v-if="g.live" role="status">
        {{
          course.running.stopped
            ? "正在停止，未交付的草稿不会写入课程"
            : "导师讨论中，结束后可打开成果…"
        }}
      </p>
    </section>
    <button v-if="history.length" class="lab-link" @click="emit('lab')">
      查看调度与用量 <Ico name="arrow" :size="15" />
    </button>
  </div>
</template>
<style scoped>
.round-title {
  display: flex;
  align-items: center;
  gap: 10px;
  color: #70809b;
  font-size: 12px;
  margin: 3px 0 14px;
}
.round-title:before,
.round-title:after {
  content: "";
  height: 1px;
  background: #dee5f5;
  flex: 1;
}
.speech {
  display: grid;
  grid-template-columns: 35px minmax(0, 1fr);
  gap: 9px;
  margin: 0 0 19px;
}
.speech strong {
  font-size: 13px;
}
.words {
  background: #f0f4ff;
  border-radius: 3px 13px 13px;
  padding: 10px 12px;
  line-height: 1.68;
  margin-top: 5px;
  white-space: pre-line;
}
.quotation {
  font-size: 12px;
  line-height: 1.5;
  color: #536180;
  border-left: 2px solid #98aff3;
  padding-left: 8px;
  margin-bottom: 7px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.revoked .words {
  background: #fff3e5;
}
.discussion .delivery {
  width: 100%;
  justify-content: flex-start;
  text-align: left;
  border: 1px solid #dce4fb;
  border-radius: 9px;
  margin-top: 5px;
  padding: 8px;
  color: #2943b8;
  font-size: 12px;
}
.delivery:hover {
  background: #eff4ff;
}
.discussion .lab-link {
  color: #3652ce;
  font-size: 13px;
}
</style>
