import { tmpdir } from "node:os";
import { chromium } from "playwright-core";
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import assert from "node:assert/strict";
const password = randomUUID();
const server = spawn(
  process.env.PYTHON || ".venv/bin/python",
  ["tests/browser_server.py"],
  {
    cwd: "..",
    env: { ...process.env, SMOKE_PASSWORD: password, PYTHONPATH: "." },
    stdio: "inherit",
  },
);
const url = "http://127.0.0.1:8024";
let browser;
try {
  for (let i = 0; i < 50; i++) {
    if (server.exitCode !== null) throw Error("Isolated server unavailable");
    try {
      if ((await fetch(url)).ok) break;
    } catch {}
    await new Promise((r) => setTimeout(r, 200));
  }
  browser = await chromium.launch({ channel: "chrome", headless: true });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 950 },
  });
  page.setDefaultTimeout(7000);
  const errors = [];
  page.on("response", (r) => {
    if (r.status() >= 400 || r.url().endsWith("signup"))
      console.log(r.status(), r.url());
  });
  page.on("pageerror", (e) => console.log(e.message));
  page.on("pageerror", (e) => errors.push(e.message));
  const text = (s) => page.getByText(s, { exact: true }).first();
  const click = (s) => text(s).click();
  const login = async (email, button) => {
    await page.locator("[name=email]").fill(email);
    await page.locator("[name=password]").fill(password);
    await page.getByRole("button", { name: button, exact: true }).click();
    await text("Total requests")
      .waitFor()
      .catch(async (e) => {
        console.log(await page.locator("body").innerText());
        throw e;
      });
  };
  await page.goto(url + "/applications");
  await click("Admin");
  await click("Sign up as Admin");
  await text("Create admin account").waitFor();
  await page.locator("[name=email]").fill("reviewer@example.test");
  await page.locator("[name=password]").fill(password);
  await click("Create admin account");
  await text("Total requests").waitFor();
  await click("Users");
  await text("Project members").waitFor();
  assert.equal(await page.getByText("Pending account approvals").count(), 0);
  await click("Logout");
  await text("Welcome back").waitFor();
  await click("Admin");
  await login("reviewer@example.test", "Sign in");
  await click("Applications");
  await page.locator("[name=name]").fill("Browser QA");
  page.on("dialog", (d) => d.accept());
  await click("Save application");
  await text("Check connections").waitFor();
  await click("Overview");
  await page.locator(".stats").waitFor();
  await page.waitForTimeout(450);
  await page.screenshot({ path: tmpdir() + "/riq-overview.png" });
  assert.equal(await page.locator(".stats strong").first().textContent(), "0");
  await page.locator("textarea").fill("Investigate this test request");
  await click("Start AI Investigation");
  await text("Retry agent").waitFor();
  await click("Details & evidence");
  await text("Request details").waitFor();
  for (const link of [
    "Approvals",
    "Engineering Tickets",
    "Knowledge Base",
    "Users",
    "AI Evaluation",
    "Audit Logs",
    "Settings",
    "Overview",
  ]) {
    await page.locator("aside").getByText(link, { exact: true }).click();
    await page.locator("main").waitFor();
  }
  await click("Applications");
  await click("Disconnect");
  await text("Review the pending action in Approvals").waitFor();
  await click("Approvals");
  await click("approve");
  await text("No pending decisions.").waitFor();
  await click("Applications");
  await click("Reconnect");
  await click("Save application");
  await text("Check connections").waitFor();
  await click("Overview");
  await text("Total requests").waitFor();
  await page.getByLabel("Toggle theme").click();
  for (const width of [768, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await page.waitForTimeout(400);
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      "horizontal overflow at " + width,
    );
  }
  await page.screenshot({ path: tmpdir() + "/riq-mobile.png" });
  await page.getByLabel("Toggle sidebar").click();
  await click("Logout");
  await click("Create account");
  await text("Create your account").waitFor();
  await login("user@example.test", "Create account");
  await page.goto(url + "/users");
  await text("Total requests")
    .waitFor()
    .catch(async (e) => {
      console.log(await page.locator("body").innerText());
      throw e;
    });
  assert.equal(await page.locator('aside a[href="/users"]').count(), 0);
  await page.setViewportSize({ width: 1280, height: 900 });
  for (const route of ["/", "/new"]) {
    await page.goto(url + route);
    await text("Start AI Investigation").waitFor();
    assert.equal(await page.getByLabel("Project", { exact: true }).count(), 0);
    await page
      .locator("textarea")
      .fill("Investigate duplicate payment notifications");
    await click("Start AI Investigation");
    await text("Retry agent").waitFor();
    await page.reload();
    await text("Send reply").waitFor();
    await page.getByLabel("Message", { exact: true }).fill("Only on retries");
    await click("Send reply");
    await page.getByText("Only on retries").first().waitFor();
  }
  await click("Logout");
  await text("Welcome back").waitFor();
  await click("Admin");
  await login("reviewer@example.test", "Sign in");
  assert.equal(await page.locator(".stats strong").first().textContent(), "2");
  await click("Requests");
  await click("Investigate duplicate payment notifications");
  await text("Conversation").waitFor();
  await click("Details & evidence");
  await text("Request details").waitFor();
  assert.deepEqual(errors, []);
  console.log(
    "PASS: route protection, sign-in, application creation, empty dashboard, model outage, evidence, admin navigation, theme, tablet/mobile width, logout, registration, user navigation",
  );
} finally {
  await browser?.close();
  server.kill();
}
