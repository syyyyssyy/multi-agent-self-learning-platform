import cloud from "./cloud-v4.json";
import ml from "./ml.json";
import speed from "./speed.json";
import api from "../api";
export const mentors = {
  guide: ["课程导学", "拆解原课，标注知识点与出处", "book"],
  planner: ["学习规划", "根据可用时间调整学习任务", "list"],
  assessor: ["测评实训", "设计练习题与实操挑战", "target"],
  diagnostician: ["学情诊断", "分析作答，找到薄弱环节", "growth"],
  tutor: ["讲解导师", "编写讲义，换个角度重新讲解", "pen"],
  companion: ["智能学伴", "回应问题，协调团队分工", "team"],
};
export const examples = [
  { id: "cloud", title: "云计算系统", topic: "容器与虚拟机", items: cloud },
  { id: "ml", title: "机器学习", topic: "卷积与特征提取", items: ml },
  { id: "speed", title: "物理与运动", topic: "等路程平均速度", items: speed },
].map((c) => ({ ...c, sample: true, cover: c.id }));
export const kinds = {
  SOURCE: "原课",
  CONCEPT: "知识点",
  INDEX: "导图",
  LESSON: "AI 讲义",
  QUIZ: "练习",
  PRACTICAL: "实操",
  ANSWER: "我的作答",
  PLAN: "学习计划",
  TASK: "任务",
  DIAGNOSIS: "诊断",
  MASTERY: "掌握情况",
  REPORT: "报告",
  REVIEW: "核查",
  CLARIFY: "待补充",
  SUMMARY: "本轮结论",
  REPLY: "学伴",
  REQUEST: "提问",
};
export function active(c) {
  const stale = new Set(
    c.items
      .flatMap((i) => [i.replaces, i.invalidatedBy ? i.key : null])
      .filter(Boolean),
  );
  if (c.sample)
    for (const i of c.items)
      if (i.kind === "TASK" && i.refs.some((k) => stale.has(k)))
        stale.add(i.key);
  return c.items.filter((i) => !stale.has(i.key));
}
export function tasks(c) {
  const a = active(c),
    plan = a.findLast((i) => i.kind === "PLAN");
  return a.filter(
    (i) => i.kind === "TASK" && (!plan || i.runId === plan.runId),
  );
}
export function rounds(c) {
  return c.items
    .filter((i) => i.kind === "DECISION")
    .map((i) => {
      try {
        return { ...JSON.parse(i.content), key: i.key };
      } catch {
        return { key: i.key, calls: [] };
      }
    });
}
export function position(i) {
  const l = i.location;
  if (!l) return "";
  if (l.page) return (l.media === "pdf" ? "PDF 第 " : "PPT 第 ") + l.page + " 页";
  if (l.media === "image") return "图片";
  if (l.startSeconds != null && l.startSeconds === l.endSeconds) return "画面 " + l.startSeconds + " 秒";
  if (l.startSeconds != null)
    return "视频 " + l.startSeconds + "–" + l.endSeconds + " 秒";
  return l.media === "video"
    ? "视频片段"
    : l.media === "pptx"
      ? "课件"
      : "文本";
}
export const base = (c) => "/learning-sessions/" + c.id + "/workspace";
export async function refresh(c) {
  const { data } = await api.get(base(c), {
    params: { history: true },
    silent: true,
  });
  c.items = data.map((e) => ({ ...e.item, invalidatedBy: e.invalidatedBy }));
  c.loaded = true;
}
export function parseSource(text, name = "课程摘录") {
  if (!text.trim()) throw Error("请先填写课程资料");
  if (name.endsWith(".json") || text.trim().startsWith("{")) {
    const m = JSON.parse(text);
    if (
      !m.course_id ||
      !m.source_id ||
      !["text", "pptx", "ppt", "pdf", "image", "video"].includes(m.kind) ||
      !m.segments?.length ||
      !m.segments.every((s) => s.segment_id && s.text?.trim())
    )
      throw Error("请检查插件 JSON 的课程、来源、类型和片段字段");
    return m;
  }
  return {
    course_id: "workspace",
    source_id: name + "-" + crypto.randomUUID().slice(0, 6),
    kind: "text",
    segments: [{ segment_id: "01", text: text.trim() }],
  };
}
