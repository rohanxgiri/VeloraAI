import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import type { APIRequestContext, Page } from "@playwright/test";
import { mkdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import { formatAmount } from "../src/ui";

const ca = process.env.M5A_CA_TOKEN!;
const other = process.env.M5A_OTHER_CA_TOKEN!;
const client = process.env.M5A_CLIENT_TOKEN!;
const headers = { Authorization: `Bearer ${ca}` };

async function connect(page: Page, token = ca, path = "/") {
  await page.goto(path);
  await page.getByLabel("CA access token").fill(token);
  await page.getByRole("button", { name: "Connect to workspace" }).click();
}

async function caseFor(request: APIRequestContext, name: string) {
  const response = await request.get("/api/workspace/cases?limit=50", { headers });
  expect(response.ok()).toBe(true);
  const data = await response.json();
  const row = data.items.find((item: { client_name: string; id: string }) => item.client_name === name);
  expect(row).toBeDefined();
  return row.id as string;
}

test("dashboard renders authorized data at four viewport sizes and passes accessibility checks", async ({ page }) => {
  await connect(page);
  await expect(page.getByRole("heading", { name: "Practice overview" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Prioritized work queue" }).getByText("Kavya Rao")).toBeVisible();
  const capture = process.env.VELORA_CAPTURE_DIR;
  if (capture) await mkdir(capture, { recursive: true });
  for (const viewport of [
    { name: "desktop", width: 1440, height: 1000 },
    { name: "laptop", width: 1280, height: 800 },
    { name: "tablet", width: 768, height: 1024 },
    { name: "mobile", width: 390, height: 844 },
  ]) {
    await page.setViewportSize(viewport);
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - innerWidth), {
      message: `No page overflow at ${viewport.width}px`,
    }).toBeLessThanOrEqual(0);
    const issues = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
    expect(issues.violations.map(({ id, nodes }) => ({ id, targets: nodes.map(({ target }) => target) }))).toEqual([]);
    if (capture) await page.screenshot({ path: join(capture, `${viewport.name}.png`), fullPage: true, animations: "disabled" });
  }
});

test("navigation works via keyboard, collapsed sidebar and mobile drawer", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "Collapse navigation" }).click();
  await page.getByRole("navigation", { name: "Primary navigation" }).getByRole("link", { name: "Clients", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Clients", exact: true })).toBeVisible();
  await page.keyboard.press("Control+k");
  const search = page.getByRole("dialog", { name: "Search clients" });
  await expect(search.getByRole("textbox")).toBeFocused();
  await search.getByRole("textbox").fill("ra narang");
  await expect(search.getByRole("heading", { name: "No clients found" })).toBeVisible();
  await search.getByRole("textbox").fill("asha");
  await search.getByRole("link", { name: "Asha Narang" }).click();
  await expect(page.getByRole("heading", { name: "Asha Narang" })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("dialog", { name: "Workspace navigation" }).getByRole("link", { name: "Reports", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Reports", exact: true })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("creating a client and a case persists both and rejects an invalid or duplicate year and form", async ({ page }) => {
  await connect(page, ca, "/clients");
  await page.getByRole("button", { name: "New client" }).click();
  await page.getByLabel("Display name").fill("Synthetic Browser Client");
  await page.getByRole("button", { name: "Create client" }).click();
  await expect(page.getByRole("heading", { name: "Synthetic Browser Client" })).toBeVisible();
  await page.getByRole("button", { name: "New case" }).click();
  await page.getByLabel("Assessment year").fill("2026-29");
  await page.getByRole("button", { name: "Create case" }).click();
  await expect(page.getByText("Enter two consecutive assessment years.")).toBeVisible();
  await page.getByLabel("Assessment year").fill("2026-27");
  await page.getByRole("button", { name: "Create case" }).click();
  await expect(page.getByRole("navigation", { name: "Case navigation" })).toBeVisible();
  await expect(page.getByText("AY 2026-27", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Client details" }).click();
  await expect(page.getByRole("table", { name: "Tax cases" }).getByText("ITR-1")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Recent client activity" })).toBeVisible();
  await page.getByRole("button", { name: "New case" }).click();
  await page.getByRole("button", { name: "Create case" }).click();
  await expect(page.getByText("This client already has a case for that year and form.")).toBeVisible();
});

test("directory search and filters use authorized server results", async ({ page, request }) => {
  const created = await request.post("/api/workspace/clients", { headers, data: { display_name: "Directory Only Fixture" } });
  expect(created.status()).toBe(201);
  await connect(page, ca, "/clients");
  await page.getByRole("combobox", { name: "Filter clients by case status" }).selectOption("inactive");
  await expect(page.getByRole("link", { name: "Directory Only Fixture" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Rhea Bhat" })).toHaveCount(0);
  await page.getByRole("combobox", { name: "Filter clients by case status" }).selectOption("active");
  const filter = page.getByRole("textbox", { name: "Filter clients by name or reference" });
  await filter.fill("RHEA");
  await expect(page.getByRole("table", { name: "Client directory" }).getByRole("row")).toHaveCount(2);
  await expect(page.getByRole("link", { name: "Rhea Bhat" })).toBeVisible();
  await filter.fill("No such client");
  await expect(page.getByRole("heading", { name: "No matching clients" })).toBeVisible();
});

test("invalid tokens, client roles and unassigned case IDs cannot open the CA workspace", async ({ page, request }) => {
  const id = await caseFor(request, "Asha Narang");
  await connect(page, "synthetic-invalid-token", `/cases/${id}`);
  await expect(page.getByText("Your CA access token is missing or invalid.")).toBeVisible();
  await page.getByLabel("CA access token").fill(client);
  await page.getByRole("button", { name: "Connect to workspace" }).click();
  await expect(page.getByText("This workspace requires an authorized CA account.")).toBeVisible();
  await page.getByLabel("CA access token").fill(other);
  await page.getByRole("button", { name: "Connect to workspace" }).click();
  await expect(page.getByText("This item is unavailable or outside your assigned workspace.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Asha Narang" })).toHaveCount(0);
});

test("displays a loading skeleton and recovers from an API failure", async ({ page }) => {
  let release!: () => void;
  const pending = new Promise<void>((resolve) => { release = resolve; });
  let serveLiveData = false;
  await page.route((url) => url.pathname === "/api/workspace/clients", async (route) => {
    await pending;
    if (!serveLiveData) {
      await route.fulfill({ status: 422, json: { detail: "Untrusted server detail" } });
    } else {
      await route.continue();
    }
  });
  await connect(page, ca, "/clients");
  await expect(page.getByRole("status", { name: "Loading workspace data" })).toBeVisible();
  release();
  await expect(page.getByRole("alert")).toContainText("Request interrupted");
  await expect(page.getByText("Untrusted server detail")).toHaveCount(0);
  serveLiveData = true;
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(page.getByRole("link", { name: "Rhea Bhat" })).toBeVisible();
});

test("shows a real empty state for a CA without assignments", async ({ page }) => {
  await connect(page, other);
  await expect(page.getByRole("heading", { name: "No cases in this queue" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "No tax cases yet" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "No open notifications" })).toBeVisible();
});

test("versioned profile updates surface and recover from a concurrent edit", async ({ page, request }) => {
  const id = await caseFor(request, "Neel Verma");
  await connect(page, ca, `/cases/${id}`);
  await page.getByRole("button", { name: "Edit facts" }).click();
  const dialog = page.getByRole("dialog", { name: "Edit case facts" });
  const revision = await request.get(`/api/workspace/cases/${id}`, { headers }).then((response) => response.json());
  const saved = await request.patch(`/api/workspace/cases/${id}/profile`, {
    headers, data: { expected_revision: revision.profile_revision, interest: false },
  });
  expect(saved.ok()).toBe(true);
  await dialog.getByRole("combobox", { name: "Salary income", exact: true }).selectOption("yes");
  await dialog.getByRole("button", { name: "Save changes" }).click();
  await expect(dialog.getByRole("alert")).toContainText("Another session updated this profile.");
  await dialog.getByRole("button", { name: "Reload profile" }).click();
  await expect(dialog.getByRole("combobox", { name: "Bank interest", exact: true })).toHaveValue("no");
  await dialog.getByRole("combobox", { name: "Salary income", exact: true }).selectOption("yes");
  await dialog.getByRole("button", { name: "Save changes" }).click();
  await expect(dialog).toHaveCount(0);
});

test("credentials and underlying profile identifiers stay out of storage and UI", async ({ page, request, context }) => {
  const id = await caseFor(request, "Mira Zadek");
  const messages: string[] = [];
  page.on("console", (entry) => { messages.push(entry.text()); });
  await connect(page, ca, `/cases/${id}`);
  await expect(page.getByRole("heading", { name: "Mira Zadek" })).toBeVisible();
  await expect(page.getByText("ZZZPZ9999Z")).toHaveCount(0);
  const summary = await request.get(`/api/workspace/cases/${id}`, { headers });
  expect(summary.headers()["cache-control"]).toBe("private, no-store");
  expect(await summary.text()).not.toContain("taxpayer_pan");
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length, document.cookie])).toEqual([0, 0, ""]);
  expect(await context.cookies()).toEqual([]);
  expect(messages.join("\n")).not.toContain(ca);
  await page.reload();
  await expect(page.getByRole("button", { name: "Connect to workspace" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Mira Zadek" })).toHaveCount(0);
});

test("opens case evidence, asks the read only assistant and downloads a real PDF report", async ({ page, request }) => {
  const id = await caseFor(request, "Mira Zadek");
  await connect(page, ca, `/cases/${id}`);
  await page.getByRole("navigation", { name: "Case navigation" }).getByRole("link", { name: "Documents", exact: true }).click();
  await expect(page.getByRole("table", { name: "Case documents" }).getByText("CA verified")).toBeVisible();
  await page.getByRole("link", { name: "Evidence verification", exact: true }).click();
  await expect(page.getByRole("table", { name: "Evidence checklist" })).toBeVisible();
  await page.getByRole("link", { name: "Ask about case" }).click();
  await page.getByRole("textbox", { name: "Question" }).fill("List the uploaded documents");
  await page.getByRole("button", { name: "Ask assistant" }).click();
  await expect(page.getByRole("heading", { name: "Sources" })).toBeVisible();
  await page.getByRole("link", { name: "Reports and activity" }).click();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download PDF" }).click();
  const download = await downloadPromise;
  const file = await download.path();
  expect((await readFile(file)).subarray(0, 5).toString()).toBe("%PDF-");
  await expect(page.getByText("Official export", { exact: true })).toHaveCount(0);
  const capture = process.env.VELORA_CAPTURE_DIR;
  if (capture) {
    await page.getByRole("navigation", { name: "Case navigation" }).getByRole("link", { name: "Overview", exact: true }).click();
    await page.screenshot({ path: join(capture, "case-overview.png"), fullPage: true, animations: "disabled" });
  }
});

test("notification drawer acknowledges an authorized notification", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "Notifications", exact: true }).click();
  const drawer = page.getByRole("dialog", { name: "Notifications" });
  await drawer.getByRole("button", { name: "Acknowledge", exact: true }).first().click();
  await expect(drawer.getByText("Acknowledged", { exact: true }).first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(drawer).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Notifications", exact: true })).toBeFocused();
});

test("formats INR with Indian grouping while preserving supplied paise", () => {
  expect(formatAmount("92700320124011.09")).toBe("₹9,27,00,32,01,24,011.09");
  expect(formatAmount("0")).toBe("₹0.00");
  expect(formatAmount("-2300.4")).toBe("-₹2,300.40");
  expect(formatAmount(null)).toBe("—");
});
