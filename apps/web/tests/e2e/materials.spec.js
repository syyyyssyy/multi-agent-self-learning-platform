import { test, expect } from "@playwright/test";
import path from "node:path";

if (process.env.E2E_CHANNEL) test.use({ channel: process.env.E2E_CHANNEL });
const { E2E_USER, E2E_PASS, E2E_FILE, E2E_URL, E2E_MODEL } = process.env;

test("登录、解析并在对照学习中查看原课", async ({ page }) => {
  test.skip(!(E2E_USER && E2E_PASS && E2E_FILE), "需要测试账号及包含文字的图片");
  test.setTimeout(700000);
  page.on("pageerror", err => console.warn(err.message));
  page.on("response", res => {
    if (res.status() >= 400) console.warn(res.status(), new URL(res.url()).pathname);
  });
  await page.goto((E2E_URL || "http://127.0.0.1:5173") + "/auth?mode=login");
  await page.locator("#login-username").fill(E2E_USER);
  await page.locator("#login-password").fill(E2E_PASS);
  await page.locator('form button[type="submit"]').click();
  await page.getByPlaceholder("输入学习目标，或上传课程资料").fill("请根据材料解释其中的概念，简短回答。");
  await page.getByText("添加资料", { exact: true }).click();
  await page.locator('input[type="file"]').setInputFiles(path.resolve(E2E_FILE));
  await expect(page.getByText(/个片段/).first()).toBeVisible({ timeout: 90000 });
  await page.getByText("确认添加", { exact: true }).click();
  const turn = E2E_MODEL === "1" && page.waitForResponse(
    r => r.request().method() === "POST" && /\/turns\/[^/]+$/.test(r.url()), {timeout: 610000});
  await page.getByText("开始学习", { exact: true }).click();
  const chat = page.locator("#course-chat");
  await expect(chat).toBeHidden();
  await page.locator(".consult").click();
  const question = chat.locator("textarea");
  await question.fill("帮我理解这段");
  await chat.getByText("导师群聊", {exact:true}).click();
  await chat.getByLabel("收起对话侧栏").click();
  await expect(chat).toBeHidden();
  await page.locator(".consult").click();
  await expect(question).toHaveValue("帮我理解这段");
  await chat.getByText("学伴对话",{exact:true}).click();
  await question.press("Escape");
  await expect(chat).toBeHidden();
  await expect(page.locator(".evidence img")).toBeVisible({ timeout: 10000 });
  await expect(page.getByText("对应知识点", { exact: true })).toBeVisible();
  await expect(page.getByLabel("核对片段")).toHaveCount(0);
  if (turn) expect((await turn).status()).toBe(200);
  await page.reload();
  await expect(page.locator(".scope-text summary")).toBeVisible();
  await expect(page.locator(".scope-text p")).not.toBeEmpty();
  for (const file of [process.env.E2E_SLIDES, process.env.E2E_VIDEO].filter(Boolean)) {
    await page.getByText("追加资料", { exact: true }).click();
    await page.locator('input[type="file"]').setInputFiles(path.resolve(file));
    const summary = page.getByRole("dialog").getByText(/个片段/);
    await expect(summary).toContainText(path.basename(file), { timeout: 180000 });
    await page.getByText("添加到当前课程").click();
    if (file === process.env.E2E_SLIDES) {
      await expect(page.locator(".reader strong").first()).toContainText("PPT 第 1 页");
    } else {
      await expect(page.locator(".evidence video")).toBeVisible({ timeout: 20000 });
      await expect(page.getByLabel("核对片段")).toHaveCount(0);
      const video = page.locator(".evidence video");
      await expect.poll(() => video.evaluate(v => v.readyState)).toBeGreaterThan(2);
      const start = await video.getAttribute("src");
      const next = page.getByLabel("下一片段");
      if (await next.isEnabled()) {
        await next.click();
        await expect(video).toHaveAttribute("src", start);
        await expect.poll(() => video.evaluate(v => v.seeking)).toBe(false);
        await page.getByLabel("上一片段").click();
        await expect.poll(() => video.evaluate(v => v.seeking)).toBe(false);
      }
      if (await page.getByText("播放本段", {exact:true}).isVisible()) {
        await page.getByText("播放本段", {exact:true}).click();
        const end = await page.locator(".original > strong").innerText();
        const seconds = Number(end.split("–")[1].split(" ")[0]);
        await expect.poll(() => video.evaluate(v => v.paused ? v.currentTime : -1), {timeout: 15000}).toBeCloseTo(seconds, 1);
        const options = await page.getByLabel("选择原课片段").locator("option").evaluateAll(nodes =>
          nodes.filter(o => o.textContent.includes("视频 ") && o.textContent.includes("–")).map(o => o.value));
        if (options.length > 1) {
          const choice = page.getByLabel("选择原课片段");
          const label = await choice.locator("option").evaluateAll((nodes, key) =>
            nodes.find(option => option.value === key).textContent, options[1]);
          const [, startTime, endTime] = label.match(/视频 ([\d.]+)–([\d.]+) 秒/);
          const target = (Number(startTime) + Number(endTime)) / 2;
          await video.evaluate((v, time) => { v.currentTime = time; }, target);
          await expect(choice).toHaveValue(options[1]);
          await expect(page.locator(".original > strong").first()).toContainText(startTime);
          await expect(page.locator(".scope-heading")).not.toBeEmpty();
          await page.getByLabel("选择原课片段").selectOption(options[1]);
          const range = (await page.locator(".original > strong").innerText()).match(/[\d.]+/g).map(Number);
          await expect.poll(() => video.evaluate(v => v.currentTime)).toBeCloseTo(range[0], 1);
          await page.getByText("播放本段", {exact:true}).click();
          await expect.poll(() => video.evaluate(v => v.paused ? v.currentTime : -1), {timeout: 20000}).toBeCloseTo(range[1],1);
        }
      }
    }
  }
});

test("固定轮询可复制旧识别资料并保留出题设置", async ({ page }) => {
  const original = [
    { key: "speech", kind: "SOURCE", role: "PLUGIN", title: "视频转写", content: "随机试验",
      location: { courseId: "fixture", sourceId: "video", segmentId: "s1",
        media: "video", method: "asr", startSeconds: 0, endSeconds: 5,
        evidence: { pending: true } } },
    { key: "image", kind: "SOURCE", role: "PLUGIN", title: "改过的讲义图片", content: "修订后的公式",
      location: { courseId: "fixture", sourceId: "image", segmentId: "s1",
        media: "image", method: "ocr",
        evidence: { pending: false, originalText: "错误的公式" } } },
  ];
  const copied = [];
  const turns = [];
  await page.addInitScript(() => localStorage.setItem("vt_token", "mock-experiment"));
  page.on("pageerror", error => console.error(error.message));
  await page.route(url => url.pathname.startsWith("/api/"), async route => {
    const request = route.request();
    const url = new URL(request.url()).pathname;
    if (url === "/api/auth/validate") return route.fulfill({ json: { valid: true, type: "REGISTERED" } });
    if (url === "/api/learning-sessions") return route.fulfill({ json: [{ id: 1, topic: "原课程" }] });
    if (url === "/api/learning-sessions/new") return route.fulfill({ json: { id: 2, topic: "固定对照副本" } });
    if (url.endsWith("/1/workspace")) return route.fulfill({ json: original.map(item => ({ item })) });
    if (url.endsWith("/2/workspace")) return route.fulfill({ json: [] });
    if (url.endsWith("/2/workspace/materials")) {
      copied.push(...request.postDataJSON().segments.map(segment => segment.text));
      return route.fulfill({ json: [] });
    }
    if (url.endsWith("/submissions")) {
      const { key, text } = request.postDataJSON();
      return route.fulfill({ json: { item: { key, kind: "REQUEST", role: "STUDENT", content: text, refs: [] } } });
    }
    if (request.method() === "POST" && url.includes("/turns/")) {
      turns.push({ url, body: request.postDataJSON() });
      return route.fulfill({ json: {} });
    }
    return route.fulfill({ status: 404, json: {} });
  });

  await page.goto((E2E_URL || "http://127.0.0.1:5173") + "/?page=lab&course=1");
  await page.getByRole("textbox", { name: "对照请求" }).fill("用四分钟理解随机试验");
  const experiment = page.getByRole("button", { name: "生成固定轮询对照副本" });
  await expect(experiment).toBeEnabled();

  await page.getByRole("checkbox", { name: "允许出题" }).uncheck();
  await experiment.click();
  await expect(page).toHaveURL(/page=lab.*course=2/);
  expect(copied).toEqual(["随机试验", "修订后的公式"]);
  expect(turns).toEqual([{ url: expect.stringContaining("/2/workspace/turns/"),
    body: expect.objectContaining({ baseline: true, allowTest: false, role: null }) }]);
  expect(turns[0].body).not.toHaveProperty("sourceKeys");
});
