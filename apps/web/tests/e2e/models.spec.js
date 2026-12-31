import { test, expect } from "@playwright/test";

const { E2E_CHANNEL, E2E_USER, E2E_PASS, E2E_PDF, E2E_URL } = process.env;
if (E2E_CHANNEL) test.use({ channel: E2E_CHANNEL });

test("模型密钥隔离和 PDF 快速解析", async ({ page }) => {
  test.skip(!(E2E_USER && E2E_PASS && E2E_PDF), "需要测试账号和有文字层的 PDF");
  test.setTimeout(90000);
  await page.goto((E2E_URL || "http://127.0.0.1:5173") + "/auth?mode=login");
  await page.locator("#login-username").fill(E2E_USER);
  await page.locator("#login-password").fill(E2E_PASS);
  await page.locator('form button[type="submit"]').click();
  const open = () => page.getByRole("button", { name: "模型设置" }).click({ timeout: 12000 });
  await open();
  await page.getByLabel("生成模型", { exact: true }).selectOption("ecnu-plus");
  await page.getByLabel("生成模型 API Key").fill("sample-text-key");
  await page.getByLabel("视觉模型", { exact: true }).selectOption("zhipu");
  await page.getByLabel("视觉模型 API Key").fill("sample-image-key");
  await page.getByText("应用设置").click();
  // Intercept cloud requests. The second upload uses the real local parser.
  let multipart = "", turn = {};
  await page.route("**/api/materials/parse", async route => {
    multipart = route.request().postDataBuffer().toString("latin1");
    await route.fulfill({ json: { course_id:"workspace",source_id:"mock",kind:"pdf",
      segments:[{segment_id:"p1",text:"test",method:"pdf_text",page:1}] } });
  });
  await page.getByText("添加资料", { exact: true }).click();
  const upload = () => page.locator('input[type="file"]').setInputFiles(E2E_PDF);
  await upload();
  await expect(page.getByText(/个片段/).first()).toBeVisible();
  expect(multipart).toContain("sample-image-key");
  expect(multipart).not.toContain("sample-text-key");
  await page.getByText("确认添加").click();
  await page.route("**/workspace/turns/*", async route => {
    turn = route.request().postDataJSON();
    await route.fulfill({ json: {} });
  });
  await page.getByText("开始学习", { exact:true }).click();
  await expect.poll(() => turn.apiKey).toBe("sample-text-key");
  expect(JSON.stringify(turn)).not.toContain("sample-image-key");
  expect(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))).not.toContain("sample-");
  await page.unroute("**/api/materials/parse");
  await page.goto((E2E_URL || "http://127.0.0.1:5173") + "/");
  await open();
  await expect(page.getByLabel("视觉模型", {exact:true})).toHaveValue("local");
  await page.getByText("应用设置").click();
  await page.getByText("添加资料", { exact: true }).click();
  await upload();
  await expect(page.getByText(/个片段/).first()).toBeVisible({timeout:30000});
});
