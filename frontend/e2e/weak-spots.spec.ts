import { expect, type Page, test } from "@playwright/test";

import { fitsPhone, signIn } from "./helpers";

const GYM = "/test-browser";

async function atDesk(page: Page, login = "staff@test.example.com") {
  await signIn(page, login);
  await page.waitForURL("**/dashboard");
}

/** Fills in the form and leaves it open. */
async function fillNewMember(page: Page, name: string, withLogin = false) {
  await page.goto(`${GYM}/members`);
  await page.getByRole("button", { name: "New member" }).click();
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Mobile number").fill(`0314${String(Date.now()).slice(-7)}`);
  if (!withLogin) await page.getByLabel("Create a login").uncheck();
}

/** The server does the work, and the answer never arrives. */
const loseAnswer = (page: Page, url: string | RegExp) =>
  page.route(
    url,
    async (route) => {
      await route.fetch();
      await route.abort();
    },
    { times: 1 },
  );

test("a new password stays on screen, and a box stays open while it saves", async ({ page }) => {
  await atDesk(page);
  const name = `Test Password ${Date.now()}`;
  await fillNewMember(page, name, true);
  let answer = () => {};
  const wait = new Promise<void>((done) => (answer = done));
  await page.route(/\/members$/, async (route) => {
    const response = await route.fetch();
    await wait;
    await route.fulfill({ response });
  });
  const box = page.getByRole("dialog");
  await box.getByRole("button", { name: "Add member" }).click();
  await expect(box.getByRole("button", { name: "Please wait…" })).toBeVisible();
  await expect(box.getByRole("button", { name: "Close" })).toBeDisabled();
  await expect(box.getByRole("button", { name: "Cancel" })).toBeDisabled();
  for (let n = 0; n < 4; n += 1) await page.keyboard.press("Escape");
  await expect(box.getByRole("button", { name: "Please wait…" })).toBeVisible();
  answer();
  await expect(page.getByTestId("temp-password")).toBeVisible();
  await box.getByRole("button", { name: /^Continue to/ }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();

  // The password is reset, but the page behind it cannot be read again.
  const member = new RegExp(`${page.url().split("/").pop()}$`);
  await page.getByRole("button", { name: "More" }).first().click();
  await page.getByRole("button", { name: "Reset password" }).click();
  await page.route(member, (route) => (route.request().method() === "GET" ? route.abort() : route.fallback()));
  await page.getByRole("dialog").getByRole("button", { name: "Reset password" }).click();
  await expect(page.getByTestId("temp-password")).toBeVisible();
  await expect(page.getByText("This may be out of date.")).toBeAttached();
  await expect(page.getByTestId("temp-password")).toBeVisible();
  await fitsPhone(page);
  await page.unroute(member);
  await page.getByRole("dialog").getByRole("button", { name: "Close" }).click();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("This may be out of date.")).toHaveCount(0);
});

test("pressing again after a lost answer adds nothing twice", async ({ page }) => {
  await atDesk(page);
  const name = `Test Again ${Date.now()}`;
  await fillNewMember(page, name, true);
  await loseAnswer(page, /\/members$/);
  await page.getByRole("button", { name: "Add member" }).click();
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText("Cannot reach RepDesk");
  await page.getByRole("button", { name: "Add member" }).click();
  await expect(page.getByText(/was already saved the first time.*Reset password/)).toBeVisible();
  await fitsPhone(page);
  await page.getByRole("button", { name: /^Continue to/ }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();

  await page.getByRole("button", { name: "More" }).first().click();
  await page.getByRole("button", { name: "Add a fee" }).click();
  await page.getByLabel("Amount (Rs)").fill("700");
  await loseAnswer(page, /\/charges$/);
  await page.getByRole("button", { name: "Add fee" }).click();
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText("Cannot reach RepDesk");
  await page.getByRole("button", { name: "Add fee" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByTestId("balance")).toHaveText("Rs 700");
});

test("archiving names the debt, and the owner still finds it", async ({ page }) => {
  await atDesk(page, "owner@test.example.com");
  const name = `Test Debt ${Date.now()}`;
  await fillNewMember(page, name);
  await page.getByRole("button", { name: "Add member" }).click();
  await page.getByRole("button", { name: "Start membership" }).click();
  await page.getByLabel("Plan").selectOption({ label: "Monthly · Rs 3,000" });
  await page.getByLabel("Cash received (Rs)").fill("0");
  await page.getByRole("dialog").getByRole("button", { name: "Start membership" }).click();
  await expect(page.getByTestId("balance")).toHaveText("Rs 4,000");
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText("They still owe Rs 4,000.");
  await expect(page.getByRole("dialog")).toContainText("Their membership runs until");
  await fitsPhone(page);
  await page.getByRole("button", { name: "Archive member" }).click();
  await expect(page.getByRole("button", { name: "Bring back" })).toBeVisible();

  await page.goto(`${GYM}/dashboard`);
  await page.getByRole("link", { name: /^Owed by archived members/ }).click();
  await expect(page.getByLabel("Show")).toHaveValue("leftowing");
  await page.getByRole("searchbox").fill(name);
  await expect(page.getByRole("link", { name })).toContainText("Rs 4,000 due");
  await fitsPhone(page);
  await page.getByRole("link", { name }).click();
  await page.getByRole("button", { name: "Bring back" }).click();
  await expect(page.getByRole("button", { name: "Take payment" })).toBeVisible();
});

test("the member file is a real Excel file", async ({ page }) => {
  await atDesk(page, "owner@test.example.com");
  await page.goto(`${GYM}/members`);
  await page.getByRole("button", { name: "More" }).first().click();
  const saved = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download members (Excel)" }).click();
  const file = await saved;
  expect(file.suggestedFilename()).toMatch(/^members-\d{4}-\d{2}-\d{2}\.xlsx$/);
});

test("a search waits until typing stops", async ({ page }) => {
  await atDesk(page);
  await page.goto(`${GYM}/members`);
  await expect(page.getByText(/^\d+ members?$/)).toBeVisible();
  const asked: string[] = [];
  page.on("request", (request) => {
    const query = new URL(request.url()).searchParams.get("q");
    if (query && request.method() === "GET") asked.push(query);
  });
  await page.getByRole("searchbox").pressSequentially("Test Person", { delay: 60 });
  await expect.poll(() => asked.at(-1)).toBe("Test Person");
  expect(new Set(asked).size).toBeLessThanOrEqual(2);
});

test("Today and Fees move on at midnight in Pakistan", async ({ page }) => {
  await atDesk(page, "owner@test.example.com");
  await page.clock.install({ time: new Date("2027-01-10T18:58:00Z") }); // 23:58 in Pakistan
  await page.goto(`${GYM}/fees`);
  await expect(page.getByLabel("From")).toHaveValue("2027-01-10");
  await page.clock.runFor("03:00");
  await expect(page.getByLabel("From")).toHaveValue("2027-01-11");
  await expect(page.getByLabel("To", { exact: true })).toHaveValue("2027-01-11");
});

test("someone whose access is off can log out", async ({ page }) => {
  await atDesk(page);
  await page.route("**/auth/me", (route) => route.fulfill({ status: 403, json: { message: "Your access is turned off." } }));
  await page.reload();
  await expect(page.getByText("Your access is turned off.")).toBeVisible();
  await fitsPhone(page);
  await page.getByRole("button", { name: "Log out" }).click();
  await page.waitForURL("**/login");
});

test("a broken join link says what to do", async ({ page }) => {
  await page.goto("/join/BROKEN_code!");
  await expect(page.getByText("This link does not work. Please ask at the desk.")).toBeVisible();
  await fitsPhone(page);
});

test("long words do not push the page sideways", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 700 });
  await atDesk(page, "owner@test.example.com");
  const word = "a".repeat(70);
  const batch = { id: "b", file_name: `${word}.xlsx`, status: "imported", created_at: "2026-12-01T10:00:00Z", confirmed_at: null, members: 1, total_dues: 0 };
  const rows = [{ full_name: word, phone: "+923001234567", plan_name: word, expires_on: "2027-01-01", dues: 100 }];
  await page.route("**/imports", (route) => route.fulfill({ json: [batch] }));
  await page.route("**/imports/b", (route) => route.fulfill({ json: { ...batch, rows } }));
  await page.goto(`${GYM}/members/import`);
  await page.getByRole("button", { name: "Open", exact: true }).click();
  await expect(page.getByRole("heading", { name: word })).toBeVisible();
  await fitsPhone(page);
});

test("a freeze first says how many sessions it cancels", async ({ page }) => {
  await atDesk(page);
  const name = `Test Freeze ${Date.now()}`;
  await fillNewMember(page, name);
  await page.getByRole("button", { name: "Add member" }).click();
  await page.getByRole("button", { name: "Start membership" }).click();
  await page.getByLabel("Plan").selectOption({ label: "Monthly · Rs 3,000" });
  await page.getByLabel("Cash received (Rs)").fill("0");
  await page.getByRole("dialog").getByRole("button", { name: "Start membership" }).click();
  await expect(page.getByTestId("balance")).toHaveText("Rs 4,000");
  // Simulated answers. The API tests use the real rules.
  const sent: unknown[] = [];
  await page.route(/\/freeze(\?|$)/, (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: { sessions: 2 } });
    sent.push(route.request().postDataJSON().sessions);
    return route.fulfill({ status: 201, json: { id: "x" } });
  });
  await page.getByRole("button", { name: "More" }).first().click();
  await page.getByRole("button", { name: "Freeze" }).click();
  const box = page.getByRole("dialog");
  await box.getByLabel("Last frozen day").fill(await box.getByLabel("From", { exact: true }).inputValue());
  await box.getByRole("button", { name: "Freeze", exact: true }).click();
  await expect(box.getByText("2 booked sessions on these days will be cancelled.")).toBeVisible();
  expect(sent).toEqual([]);
  await fitsPhone(page);
  await box.getByRole("button", { name: "Freeze and cancel 2 sessions" }).click();
  await expect(box).toHaveCount(0);
  expect(sent).toEqual([2]);
});
