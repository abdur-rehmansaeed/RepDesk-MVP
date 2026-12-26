import { randomUUID } from "node:crypto";

import { type Browser, expect, type Locator, type Page, test } from "@playwright/test";

import { signIn, signInAsSuperadmin } from "../e2e/helpers";

const FOLDER = `../docs/reports/${process.env.SCREENS ?? "13-screens"}`;
const SIZES = { phone: { width: 375, height: 812 }, computer: { width: 1440, height: 900 } };
const GYM = "/test-browser";
const API = "http://localhost:8000/gyms/test-browser";

/** One picture per size: the whole page, or only the screen while a dialog is open. */
async function shoot(page: Page, name: string, cover: Locator[] = []) {
  // These may never be photographed.
  await expect(page.getByTestId("temp-password")).toHaveCount(0);
  await expect(page.getByTestId("mfa-secret")).toHaveCount(0);
  const dialog = page.locator("dialog[open]");
  for (const [size, viewport] of Object.entries(SIZES)) {
    await page.setViewportSize(viewport);
    await expect(page.getByText("Loading…")).toHaveCount(0);
    await page.waitForLoadState("networkidle");
    await page.waitForFunction(() => [...document.images].every((image) => image.complete));
    if (!(await dialog.count())) await page.evaluate(() => window.scrollTo(0, 0));
    await page.mouse.move(0, 0); // or the button clicked last keeps its mouse-over colour
    const isDialog = (await dialog.count()) > 0;
    // The style hides the button that only the development server adds.
    const look = { mask: cover, maskColor: "#999", style: "nextjs-portal { display: none }" };
    await page.screenshot({ path: `${FOLDER}/${name}-${size}.png`, fullPage: !isDialog, ...look });
    if (isDialog && (await dialog.evaluate((box) => box.scrollHeight > box.clientHeight + 1))) {
      await dialog.evaluate((box) => box.scrollTo(0, box.scrollHeight));
      await page.screenshot({ path: `${FOLDER}/${name}-end-${size}.png`, ...look });
      await dialog.evaluate((box) => box.scrollTo(0, 0));
    }
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (extra > 0) console.log(`TOO WIDE by ${extra}px: ${name}-${size}`);
  }
  await page.setViewportSize(SIZES.phone);
}

async function open(browser: Browser, login: string, password?: string) {
  const page = await browser.newPage({ viewport: SIZES.phone });
  await signIn(page, login, password);
  await page.waitForURL((url) => !url.pathname.startsWith("/login"));
  return page;
}

async function go(page: Page, path: string) {
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByText("Loading…")).toHaveCount(0);
}

const press = (page: Page, name: string) => page.getByRole("button", { name, exact: true }).first().click();

/** Opens a dialog, photographs it and closes it again without saving. */
async function shootDialog(page: Page, button: Locator, name: string, choose?: string) {
  await button.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  if (choose) {
    await dialog.getByLabel("Find a member").fill(choose);
    await dialog.getByRole("button", { name: "Choose" }).first().click();
  }
  await shoot(page, name);
  await dialog.getByRole("button", { name: "Close" }).click();
  await expect(dialog).toHaveCount(0);
}

async function shootTabs(page: Page, prefix: string, tabs: Record<string, string>) {
  for (const [label, name] of Object.entries(tabs)) {
    await press(page, label);
    await shoot(page, `${prefix}-${name}`);
  }
}

/** A member who owes money and has a running membership, so every button is there. */
async function findDebtor(page: Page): Promise<string> {
  await go(page, `${GYM}/fees?tab=owing`);
  const links = page.locator(`a[href^="${GYM}/members/"]`);
  await expect(links.first()).toBeVisible();
  for (const href of await links.evaluateAll((all) => all.map((link) => link.getAttribute("href")!))) {
    await go(page, href);
    await press(page, "More");
    const canFreeze = await page.getByRole("button", { name: "Freeze", exact: true }).count();
    await page.keyboard.press("Escape");
    if (canFreeze) return href;
  }
  throw new Error("No member owes money and has a running membership.");
}

test("signed out", async ({ page, browser }) => {
  await page.goto("/login");
  await expect(page.getByLabel("Password")).toBeVisible();
  await shoot(page, "signed-out-login");
  const staff = await open(browser, "staff@test.example.com");
  await go(staff, `${GYM}/members/poster`);
  const link = await staff.getByText(/\/join\//).first().innerText();
  await page.goto(new URL(link).pathname);
  await expect(page.getByLabel("Your name")).toBeVisible();
  await shoot(page, "signed-out-join");
});

test("owner: members and fees", async ({ browser }) => {
  const page = await open(browser, "owner@test.example.com");
  await go(page, `${GYM}/dashboard`);
  await shoot(page, "owner-dashboard");

  await go(page, `${GYM}/members`);
  await shoot(page, "owner-members");
  await press(page, "More");
  await shoot(page, "owner-members-more");
  await page.keyboard.press("Escape");
  await shootDialog(page, page.getByRole("button", { name: "New member" }), "owner-dialog-new-member");
  await go(page, `${GYM}/members/signups`);
  await shoot(page, "owner-signups");
  const approve = page.getByRole("button", { name: "Approve signup" }).first();
  if (await approve.count()) await shootDialog(page, approve, "owner-dialog-approve-signup");
  else console.log("MISSING owner-dialog-approve-signup: no signup is waiting");
  await go(page, `${GYM}/members/poster`);
  await shoot(page, "owner-poster");
  await go(page, `${GYM}/members/import`);
  await shoot(page, "owner-import-empty");

  await findDebtor(page);
  await shoot(page, "owner-member");
  for (const [button, name] of [
    ["Renew", "renew"],
    ["Take payment", "take-payment"],
    ["Freeze", "freeze"],
    ["Add a fee", "add-fee"],
    ["Edit details", "edit-details"],
    ["Archive", "archive"],
    ["Delete personal details", "delete-details"],
  ]) {
    if (["Freeze", "Add a fee", "Edit details"].includes(button)) await press(page, "More");
    await shootDialog(page, page.getByRole("button", { name: button, exact: true }), `owner-dialog-${name}`);
  }

  await go(page, `${GYM}/fees`);
  await shootTabs(page, "owner-fees", { "Daily cash": "cash", "Who owes money": "owing" });
  await go(page, `${GYM}/members`);
  await page.getByRole("searchbox").fill("Test Member");
  await page.getByRole("link", { name: /^Test Member/ }).first().click();
  const receipt = page.getByRole("link", { name: /^Receipt/ }).first();
  await expect(receipt).toBeVisible();
  await go(page, (await receipt.getAttribute("href"))!);
  await shoot(page, "owner-receipt");
});

test("owner: schedule, messages, assistant and settings", async ({ browser }) => {
  const page = await open(browser, "owner@test.example.com");
  await go(page, `${GYM}/schedule`);
  await shootTabs(page, "owner-schedule", {
    Calendar: "calendar",
    Bookings: "bookings",
    Requests: "requests",
    "Assigned trainers": "trainers",
    "Coach hours": "hours",
  });
  await shootDialog(page, page.getByRole("button", { name: "Book training" }), "owner-dialog-book-training", "Test Member");
  await shootDialog(page, page.getByRole("button", { name: "Assign trainer" }), "owner-dialog-assign-trainer", "Test Member");

  await go(page, `${GYM}/messages`);
  await press(page, "Reminders");
  await shoot(page, "owner-messages-reminders");
  await shootDialog(page, page.getByRole("button", { name: "New reminder" }), "owner-dialog-new-reminder");

  await go(page, `${GYM}/assistant`);
  await shootTabs(page, "owner-assistant", { Ask: "ask", "Gym information": "information" });
  await shootDialog(page, page.getByRole("button", { name: "Add text" }), "owner-dialog-add-information");

  await go(page, `${GYM}/settings`);
  await shootTabs(page, "owner-settings", {
    Plans: "plans",
    "Staff and coaches": "team",
    Rules: "rules",
    "Gym profile": "profile",
    Activity: "activity",
  });
  await press(page, "Plans");
  await shootDialog(page, page.getByRole("button", { name: "New plan" }), "owner-dialog-new-plan");
  await press(page, "Staff and coaches");
  await shootDialog(page, page.getByRole("button", { name: "Add person" }), "owner-dialog-add-person");

  await go(page, "/change-password");
  await shoot(page, "owner-change-password");
  await go(page, "/admin/gyms");
  await expect(page.getByText("This page is not for your account")).toBeVisible();
  await shoot(page, "owner-refused");
});

test("owner of the gym with practice messages", async ({ browser }) => {
  const page = await open(browser, "messages-owner@test.example.com");
  await go(page, "/test-messages/messages");
  await shootTabs(page, "owner-messages", { "All messages": "all", Waiting: "waiting", Failed: "failed" });
});

test("staff, where their screens differ from the owner's", async ({ browser }) => {
  const page = await open(browser, "staff@test.example.com");
  await go(page, `${GYM}/dashboard`);
  await shoot(page, "staff-dashboard");
  await findDebtor(page);
  await shoot(page, "staff-member");
  await shootDialog(page, page.getByRole("button", { name: "Renew", exact: true }), "staff-dialog-renew");
  await go(page, `${GYM}/fees`);
  await shoot(page, "staff-fees-cash");
  await go(page, `${GYM}/schedule`);
  await shootTabs(page, "staff-schedule", { Requests: "requests" });
});

test("coach", async ({ browser }) => {
  const page = await open(browser, "coach@test.example.com");
  await go(page, `${GYM}/coach/schedule`);
  await shootTabs(page, "coach", { "My sessions": "sessions", "Show the week": "week", "My clients": "clients", "My hours": "hours" });
  await shootDialog(page, page.getByRole("button", { name: "Add time off" }), "coach-dialog-time-off");
  await press(page, "My clients");
  await shootDialog(page, page.getByRole("button", { name: "Book sessions", exact: true }).first(), "coach-dialog-book-training");
});

test("member, and one booked session that is cancelled at the end", async ({ browser }) => {
  const page = await browser.newPage({ viewport: SIZES.phone });
  let token = "";
  page.on("request", (request) => {
    if (request.url().startsWith(API)) token = request.headers()["authorization"] ?? token;
  });
  await signIn(page, "0300 0000003");
  await page.waitForURL("**/me");
  await go(page, `${GYM}/me`);
  await shoot(page, "member-membership");
  await go(page, (await page.getByRole("link", { name: /^Receipt/ }).first().getAttribute("href"))!);
  await shoot(page, "member-receipt");
  await go(page, `${GYM}/chat`);
  await shoot(page, "member-assistant");

  const call = async (path: string, data?: object) => {
    const answer = await page.request.fetch(`${API}${path}`, { method: data ? "POST" : "GET", headers: { Authorization: token }, data });
    if (!answer.ok()) throw new Error(`${path}: ${answer.status()} ${await answer.text()}`);
    return answer.status() === 204 ? undefined : answer.json();
  };
  const [coach] = (await call("/booking/options")).coaches;
  if (!coach) throw new Error("Test Member has no approved training. Running the browser tests once approves a month.");
  // The first free hour from the day after tomorrow on.
  let slot: object | undefined;
  for (let day = 2; day < 9 && !slot; day++) {
    const date = new Date(Date.now() + day * 86_400_000).toLocaleDateString("en-CA", { timeZone: "Asia/Karachi" });
    const weekday = new Date(`${date}T00:00:00Z`).getUTCDay() || 7;
    for (const time of ["11:00", "12:00", "13:00", "17:00"]) {
      const wish = { coach_id: coach.id, weekdays: [weekday], start_time: time, starts_on: date, ends_on: date };
      const found = await call("/booking/check", wish).catch(() => undefined);
      if (!found?.days.length || found.days[0].problem) continue;
      slot = wish;
      break;
    }
  }
  if (!slot) throw new Error("No free hour was found for Test Member.");
  const key = randomUUID();
  await call("/booking", { ...slot, key });
  try {
    await go(page, `${GYM}/book`);
    await shoot(page, "member-book");
    const mine = page.getByRole("listitem").filter({ has: page.getByRole("button", { name: "Cancel session", exact: true }) }).first();
    await shootDialog(page, mine.getByRole("button", { name: "Reschedule" }), "member-dialog-reschedule");
    await shootDialog(page, mine.getByRole("button", { name: "Cancel session", exact: true }), "member-dialog-cancel");

    const owner = await open(browser, "owner@test.example.com");
    await go(owner, `${GYM}/schedule`);
    // In the week a session opens in a dialog, with everything that can be done with it.
    const theirs = owner.locator("section li").filter({ hasText: "Test Member" }).getByRole("button", { name: /^\d+:\d+ [ap]m/ });
    const cancel = owner.getByRole("dialog").getByRole("button", { name: "Cancel session", exact: true });
    let mineAt = 0;
    find: for (let week = 0; week < 3; week++) {
      for (mineAt = 0; mineAt < (await theirs.count()); mineAt++) {
        await theirs.nth(mineAt).click();
        if (await cancel.count()) break find;
        await press(owner, "Close");
      }
      await owner.getByRole("button", { name: "Later" }).click();
      await owner.waitForLoadState("networkidle");
      await expect(owner.getByText("Loading…")).toHaveCount(0);
    }
    await shoot(owner, "owner-dialog-session");
    await shootDialog(owner, owner.getByRole("dialog").getByRole("button", { name: "Reschedule" }), "owner-dialog-reschedule");
    await theirs.nth(mineAt).click();
    await shootDialog(owner, cancel, "owner-dialog-cancel");
  } finally {
    const { owed } = await call(`/bookings/${key}/cancel`);
    await call(`/bookings/${key}/cancel`, { note: null, owed });
  }
});

test("superadmin, and the newest made-up gym", async ({ page, browser }) => {
  const removeAuthenticator = await signInAsSuperadmin(page);
  try {
    await go(page, "/admin/gyms");
    await shoot(page, "superadmin-gyms");
    await shootDialog(page, page.getByRole("button", { name: "New gym" }), "superadmin-dialog-new-gym");
    const names = await page.getByRole("link", { name: /Test Gym \d+/ }).allInnerTexts();
    const newest = names.map((text) => text.match(/Test Gym \d+/)![0]).sort().at(-1)!;
    await page.getByRole("link", { name: new RegExp(newest) }).click();
    await expect(page.getByRole("heading", { name: newest })).toBeVisible();
    await expect(page.getByText(/test-owner-\d+@example\.com/).first()).toBeVisible();
    const email = (await page.locator("main").innerText()).match(/test-owner-\d+@example\.com/)![0];
    await shootTabs(page, "superadmin-gym", { Overview: "overview", Billing: "billing", Members: "members", Import: "import" });
    await press(page, "WhatsApp");
    await expect(page.getByText("Step 1: Meta app")).toBeVisible();
    // The token is a key, even here where it is made up.
    await shoot(page, "superadmin-gym-whatsapp", [page.getByText("Verify token", { exact: true }).locator("..").locator("code")]);
    await go(page, "/admin/analytics");
    await shoot(page, "superadmin-analytics");

    // With an authenticator set up, this page asks for the code only.
    const second = await browser.newPage({ viewport: SIZES.phone });
    await signIn(second, "superadmin@example.com");
    await second.waitForURL("**/login/code");
    await expect(second.getByRole("button", { name: "Continue" })).toBeEnabled();
    await shoot(second, "superadmin-login-code");

    const owner = await open(browser, email, "Owner-pass-1"); // set by e2e/superadmin.spec.ts
    await go(owner, `/${newest.toLowerCase().replace(/ /g, "-")}/members/import`);
    await press(owner, "Open");
    await shoot(owner, "owner-import-finished");
  } finally {
    await removeAuthenticator();
  }
});
