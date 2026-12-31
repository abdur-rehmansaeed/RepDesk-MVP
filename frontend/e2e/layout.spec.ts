import { expect, type Page, test } from "@playwright/test";

import { fitsPhone, signIn } from "./helpers";

const theme = (page: Page) => page.evaluate(() => document.documentElement.dataset.theme ?? "light");
const themeButton = (page: Page) => page.getByRole("button", { name: "Switch between light and dark" });

test("dark mode starts off, works before signing in and is remembered", async ({ page }) => {
  await page.goto("/login");
  expect(await theme(page)).toBe("light");
  await themeButton(page).click();
  expect(await theme(page)).toBe("dark");
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(20, 20, 19)");

  await signIn(page, "coach@test.example.com");
  await page.waitForURL("**/coach/schedule");
  expect(await theme(page)).toBe("dark");
  await themeButton(page).click();
  await page.reload();
  await expect(themeButton(page)).toBeVisible();
  expect(await theme(page)).toBe("light");
});

const PEOPLE = [
  { name: "owner", login: "owner@test.example.com", field: "Email" },
  { name: "staff", login: "staff@test.example.com", field: "Email" },
  { name: "coach", login: "coach@test.example.com", field: "Email" },
  { name: "member", login: "0300 0000003", field: "Phone number" },
];

for (const { name, login, field } of PEOPLE) {
  test(`${name} opens account settings from the round button and logs out`, async ({ page }) => {
    await signIn(page, login);
    await page.waitForURL("**/test-browser/**");
    const account = page.getByRole("button", { name: /^Account of / });
    await account.click();
    await fitsPhone(page);
    await expect(page.getByText("Change password")).toHaveCount(0);
    await page.getByRole("link", { name: "Account settings" }).click();
    await page.waitForURL("**/test-browser/account");
    await expect(page.getByLabel(field)).toBeDisabled();
    await expect(page.getByLabel("Current password")).toBeVisible();
    await fitsPhone(page);
    await account.click();
    await page.getByRole("button", { name: "Log out" }).click();
    await page.waitForURL("**/login");
  });
}

test("a member sees a locked name and phone number, with a note to ask the desk", async ({ page }) => {
  await signIn(page, "0300 0000003");
  await page.waitForURL("**/me");
  await page.goto("/test-browser/account");
  await expect(page.getByLabel("Name", { exact: true })).toBeDisabled();
  await expect(page.getByLabel("Phone number")).toBeDisabled();
  await expect(page.getByText("ask the gym desk")).toHaveCount(2);
  await expect(page.getByRole("button", { name: "Save details" })).toHaveCount(0);
  await fitsPhone(page);
});

test("staff change their name and contact number, and the owner sees the number", async ({ page }) => {
  await signIn(page, "staff@test.example.com");
  await page.waitForURL("**/dashboard");
  await page.goto("/test-browser/account");
  const name = page.getByLabel("Name", { exact: true });
  const number = page.getByLabel("Contact number");
  const save = page.getByRole("button", { name: "Save details" });
  const before = [await name.inputValue(), await number.inputValue()];
  await number.fill("123");
  await save.click();
  await expect(page.getByText("Enter a Pakistani mobile number")).toBeVisible();
  try {
    await name.fill("Zara Q");
    await number.fill("0301 2223334");
    await save.click();
    await expect(page.getByText("Your details are saved.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Account of Zara Q" })).toHaveText("ZQ");
    await fitsPhone(page);
    const owner = await page.context().browser()!.newContext({ baseURL: new URL(page.url()).origin });
    const other = await owner.newPage();
    await signIn(other, "owner@test.example.com");
    await other.waitForURL("**/dashboard");
    await other.goto("/test-browser/settings");
    await other.getByRole("button", { name: "Staff and coaches" }).click();
    await expect(other.getByText("0301 2223334")).toBeVisible();
    await owner.close();
  } finally {
    await name.fill(before[0]);
    await number.fill(before[1]);
    await save.click();
    await expect(page.getByRole("button", { name: `Account of ${before[0]}` })).toBeVisible();
  }
});

test("desk staff see a coach's contact number on the schedule", async ({ page, browser, baseURL }) => {
  const own = await browser.newContext({ baseURL });
  const coach = await own.newPage();
  await signIn(coach, "coach@test.example.com");
  await coach.waitForURL("**/coach/schedule");
  await coach.goto("/test-browser/account");
  const number = coach.getByLabel("Contact number");
  const save = coach.getByRole("button", { name: "Save details" });
  const before = await number.inputValue();
  try {
    await number.fill("0302 3334445");
    await save.click();
    await expect(coach.getByText("Your details are saved.")).toBeVisible();
    await signIn(page, "staff@test.example.com");
    await page.waitForURL("**/dashboard");
    await page.goto("/test-browser/schedule");
    await page.getByLabel("Coach", { exact: true }).selectOption({ label: "Test Coach" });
    await expect(page.getByRole("link", { name: "0302 3334445" })).toHaveAttribute("href", "tel:+923023334445");
    await fitsPhone(page);
  } finally {
    await number.fill(before);
    await save.click();
    await expect(coach.getByText("Your details are saved.")).toBeVisible();
    await own.close();
  }
});

test("only the owner sees and receives the cash chart", async ({ page }) => {
  const reply = () => page.waitForResponse((response) => response.url().endsWith("/dashboard") && response.request().method() === "GET" && response.url().includes("/gyms/"));
  const chart = page.getByRole("heading", { name: "Cash collected, last 14 days" });

  let board = reply();
  await signIn(page, "owner@test.example.com");
  expect((await (await board).json()).money.cash_days).toHaveLength(14);
  await expect(chart).toBeVisible();
  await expect(page.getByRole("button", { name: /^\d{1,2} \w+ \d{4}: Rs / })).toHaveCount(14);
  await fitsPhone(page);

  await page.evaluate(() => localStorage.clear());
  board = reply();
  await signIn(page, "staff@test.example.com");
  expect(await (await board).text()).not.toContain("cash");
  await expect(page.getByRole("heading", { name: "Needs action" })).toBeVisible();
  await expect(chart).toHaveCount(0);
});

test("on a computer the side menu marks the current page and the top bar names it", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await signIn(page, "owner@test.example.com");
  await page.waitForURL("**/dashboard");
  for (const name of ["Members", "Fees"]) {
    const link = page.getByRole("complementary").getByRole("link", { name });
    await link.click();
    await expect(link).toHaveAttribute("aria-current", "page");
    await expect(link).toHaveCSS("background-color", "rgb(250, 204, 21)");
    await expect(page.getByRole("banner").getByText(name, { exact: true })).toBeVisible();
  }
  await expect(page.getByRole("complementary").getByRole("button")).toHaveCount(0);
  await fitsPhone(page);
});
