import { expect, test } from "@playwright/test";

import { fitsPhone, signIn } from "./helpers";

const GYM = "/test-browser";
const WHEN = /\d{1,2} [A-Z][a-z]{2,3} \d{4}, \d{1,2}:\d{2} [ap]m/;

test("staff adds a member, takes part payment, clears dues and freezes", async ({ page }) => {
  await signIn(page, "staff@test.example.com");
  await page.waitForURL("**/dashboard");
  await page.goto(`${GYM}/members`);
  await page.getByRole("button", { name: "New member" }).click();
  const name = `Test Person ${Date.now()}`;
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Mobile number").fill(`0312${String(Date.now()).slice(-7)}`);
  await page.getByLabel("Create a login").uncheck();
  await fitsPhone(page);
  await page.getByRole("button", { name: "Add member" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  const memberPage = page.url();

  // Rs 3,000 fee and Rs 1,000 admission, paying Rs 1,500 now.
  await page.getByRole("button", { name: "Start membership" }).click();
  const cash = page.getByLabel("Cash received (Rs)");
  await page.getByLabel("Plan").selectOption({ label: "Monthly · Rs 3,000" });
  await expect(cash).toHaveValue("4000");
  await expect(page.getByLabel("Discount (Rs)")).toHaveCount(0);
  await fitsPhone(page);
  await cash.fill("1500");
  await page.getByRole("dialog").getByRole("button", { name: "Start membership" }).dblclick();
  await expect(page.getByRole("heading", { name: /^Receipt/ })).toBeVisible();
  await expect(page.getByText("Rs 2,500")).toBeVisible();
  await fitsPhone(page);

  await page.goto(memberPage);
  await expect(page.getByTestId("balance")).toHaveText("Rs 2,500");
  await expect(page.getByRole("link", { name: /^Receipt/ })).toHaveCount(1);
  await page.getByRole("button", { name: "Take payment" }).click();
  await page.getByRole("button", { name: "Save payment" }).click();
  await expect(page.getByRole("heading", { name: /^Receipt/ })).toBeVisible();

  await page.goto(memberPage);
  await expect(page.getByTestId("balance")).toHaveText("Rs 0");
  await page.getByRole("button", { name: "More" }).first().click();
  await page.getByRole("button", { name: "Freeze" }).click();
  await page.getByLabel("Last frozen day").fill(await page.getByLabel("From", { exact: true }).inputValue());
  await page.getByRole("dialog").getByRole("button", { name: "Freeze" }).click();
  await expect(page.getByText("Frozen", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Void" })).toHaveCount(0);
  await fitsPhone(page);

  await page.goto(`${GYM}/fees`);
  await expect(page.getByTestId("cash-total")).toBeVisible();
  await fitsPhone(page);
  await page.getByRole("button", { name: "Who owes money" }).click();
  await expect(page.getByText("Loading…")).toHaveCount(0);
  await fitsPhone(page);
});

test("owner changes plans, team and rules, and gives a discount", async ({ page }) => {
  await signIn(page, "owner@test.example.com");
  await page.waitForURL("**/dashboard");
  await page.goto(`${GYM}/settings`);
  await expect(page.getByText("Monthly", { exact: true })).toBeVisible();
  const plan = `Test Plan ${Date.now()}`;
  await page.getByRole("button", { name: "New plan" }).click();
  await page.getByLabel("Name").fill(plan);
  await page.getByLabel("Fee (Rs)", { exact: true }).fill("100");
  await page.getByRole("button", { name: "Save plan" }).click();
  const row = page.getByRole("listitem").filter({ hasText: plan });
  await row.getByRole("button", { name: "Archive" }).click();
  await expect(row.getByText("Archived")).toBeVisible();
  await fitsPhone(page);

  for (const [tab, text] of [
    ["Staff and coaches", "staff@test.example.com"],
    ["Rules", "Grace days after expiry"],
    ["Gym profile", "Opening hours"],
    ["Activity", "Plan archived"],
    ["Activity", /Shows the last 24 hours/],
  ] as [string, string | RegExp][]) {
    await page.getByRole("button", { name: tab }).click();
    await expect(page.getByText(text).first()).toBeVisible();
    await fitsPhone(page);
  }
  await page.getByRole("button", { name: "Gym profile" }).click();
  const png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==";
  await page.getByLabel("Logo").setInputFiles({ name: "logo.png", mimeType: "image/png", buffer: Buffer.from(png, "base64") });
  await page.getByRole("button", { name: "Upload logo" }).click();
  const logo = page.getByAltText("Gym logo");
  await expect.poll(() => logo.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(1);

  // A new member each time: a plan can start at most a year ahead, so the same one cannot be renewed on every run.
  await page.goto(`${GYM}/members`);
  await page.getByRole("button", { name: "New member" }).click();
  const name = `Test Person ${Date.now()}`;
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Mobile number").fill(`0313${String(Date.now()).slice(-7)}`);
  await page.getByLabel("Create a login").uncheck();
  await page.getByRole("button", { name: "Add member" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  const memberPage = page.url();
  await page.getByRole("button", { name: "Start membership" }).click();
  await page.getByLabel("Plan").selectOption({ label: "Monthly · Rs 3,000" });
  await page.getByRole("dialog").getByRole("button", { name: "Start membership" }).click();
  await expect(page.getByRole("heading", { name: /^Receipt/ })).toBeVisible();

  await page.goto(memberPage);
  await page.getByRole("button", { name: "Renew" }).click();
  await page.getByLabel("Discount (Rs)").fill("500");
  await page.getByLabel("Reason for discount").fill("Test discount");
  await page.getByRole("button", { name: "Renew membership" }).click();
  await expect(page.getByRole("heading", { name: /^Receipt/ })).toBeVisible();
  await expect(page.getByText(WHEN)).toBeVisible();

  await page.goto(memberPage);
  await expect(page.getByText(new RegExp(`Rs 500 off: Test discount, ${WHEN.source}`))).toBeVisible();
  await page.getByRole("listitem").filter({ hasText: /^Receipt/ }).first().getByRole("button", { name: "Void" }).click();
  await page.getByLabel(/^Reason/).fill("Test void");
  await page.getByRole("dialog").getByRole("button", { name: /Void/ }).click();
  await expect(page.getByText(new RegExp(`Voided ${WHEN.source}: Test void`))).toBeVisible();
  await fitsPhone(page);
});

test("a visitor scans the poster and staff approve them", async ({ page }) => {
  await signIn(page, "staff@test.example.com");
  await page.waitForURL("**/dashboard");
  await page.goto(`${GYM}/members/poster`);
  const link = await page.getByText(/\/join\//).innerText();
  await fitsPhone(page);

  const visitor = await page.context().browser()!.newPage({ viewport: { width: 375, height: 812 } });
  await visitor.goto(link);
  const name = `Test Visitor ${Date.now()}`;
  await visitor.getByLabel("Your name").fill(name);
  await visitor.getByLabel("WhatsApp number").fill(`0317${String(Date.now()).slice(-7)}`);
  await visitor.getByLabel("Plan").selectOption({ label: "Monthly · 1 month" });
  await expect(visitor.getByTestId("total")).toHaveText("Rs 4,000");
  await visitor.getByLabel(/I agree to receive/).check();
  await fitsPhone(visitor);
  await visitor.getByRole("button", { name: "Send request" }).click();
  await expect(visitor.getByText("Your request is saved.")).toBeVisible();

  await page.goto(`${GYM}/members/signups`);
  await page.getByRole("listitem").filter({ hasText: name }).getByRole("button", { name: "Approve" }).click();
  await expect(page.getByLabel("Discount (Rs)")).toHaveCount(0);
  await page.getByLabel("Cash received (Rs)").fill("1000");
  await fitsPhone(page);
  await page.getByRole("dialog").getByRole("button", { name: "Approve" }).click();
  await expect(page.getByTestId("temp-password")).toBeVisible();
  await page.getByRole("link", { name: "Open member" }).click();
  await expect(page.getByTestId("balance")).toHaveText("Rs 3,000");
});

test("owner adds and deletes a reminder and sees messages", async ({ page }) => {
  await signIn(page, "owner@test.example.com");
  await page.waitForURL("**/dashboard");
  await page.goto(`${GYM}/messages`);
  await expect(page.getByText("WhatsApp is not connected yet")).toBeVisible();
  await page.getByRole("button", { name: "Reminders" }).click();
  await page.getByRole("button", { name: "New reminder" }).click();
  await page.getByLabel("Days").fill("41");
  await page.getByRole("button", { name: "Save reminder" }).click();
  const rule = page.getByRole("listitem").filter({ hasText: "41 days before the membership ends" });
  await expect(rule).toBeVisible();
  await fitsPhone(page);
  await rule.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Keep reminder" }).click();
  await expect(rule).toBeVisible();
  await rule.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Delete reminder" }).click();
  await expect(rule).toHaveCount(0);
});

test("member sees their membership and receipts", async ({ page }) => {
  await signIn(page, "0300 0000003");
  await page.waitForURL("**/test-browser/me");
  await expect(page.getByRole("heading", { name: "Test Member" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Payments" })).toBeVisible();
  await fitsPhone(page);
});
