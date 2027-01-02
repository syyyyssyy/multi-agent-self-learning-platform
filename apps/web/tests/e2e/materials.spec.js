import { test, expect } from "@playwright/test";
import path from "node:path";

if (process.env.E2E_CHANNEL) test.use({ channel: process.env.E2E_CHANNEL });
const { E2E_USER, E2E_PASS, E2E_FILE, E2E_URL, E2E_MODEL } = process.env;

test("登录、解析、核对并在刷新后追溯原文", async ({ page }) => {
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
  const editor = page.getByLabel("核对片段");
  await expect(editor).toBeVisible({ timeout: 20000 });
  await expect(page.locator(".evidence img")).toBeVisible({ timeout: 10000 });
  await expect(page.getByText("用已确认资料开始学习")).toBeDisabled();
  await editor.fill((await editor.inputValue()).trim() + "（已核实）");
  await page.getByText("确认这段内容").click();
  await expect(page.locator(".evidence details")).toBeVisible();
  if (E2E_MODEL === "1") {
    const turn = page.waitForResponse(r => r.request().method() === "POST" && /\/turns\/[^/]+$/.test(r.url()), {timeout: 610000});
    await page.getByText("用已确认资料开始学习").click();
    expect((await turn).status()).toBe(200);
  }
  await page.reload();
  await page.getByText("原课", { exact: true }).last().click();
  await expect(page.locator(".evidence .raw")).toContainText("已核实");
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
      await expect(page.getByLabel("核对片段")).toBeVisible();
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
          await expect(page.getByLabel("核对片段")).not.toHaveValue("");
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
