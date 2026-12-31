import { expect, type Page, test } from "@playwright/test";

import { fitsPhone, signIn } from "./helpers";

const GYM = "/test-browser";

async function enter(page: Page, login: string) {
  await signIn(page, login);
  await page.waitForURL("**/dashboard");
}

/** Adds a member, with a membership that starts today if asked, and gives their name. */
async function addMember(page: Page, membership: boolean): Promise<string> {
  const name = `Test Visit ${Date.now()}`;
  await page.goto(`${GYM}/members`);
  await page.getByRole("button", { name: "New member" }).click();
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Mobile number").fill(`0315${String(Date.now()).slice(-7)}`);
  await page.getByLabel("Create a login").uncheck();
  await page.getByRole("button", { name: "Add member" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  if (membership) {
    await page.getByRole("button", { name: "Start membership" }).click();
    await page.getByLabel("Plan").selectOption({ label: "Monthly · Rs 3,000" });
    await page.getByLabel("Cash received (Rs)").fill("0");
    await page.getByRole("dialog").getByRole("button", { name: "Start membership" }).click();
    await expect(page.getByTestId("balance")).toHaveText("Rs 4,000");
  }
  return name;
}

const checkIn = (page: Page) => page.getByRole("button", { name: "Check in", exact: true });

test("staff find a member, check them in with one tap, and undo it", async ({ page }) => {
  await enter(page, "staff@test.example.com");
  const name = await addMember(page, true);
  await page.getByRole("navigation").getByRole("link", { name: "Check-in" }).click();
  await page.waitForURL("**/check-in");
  await page.getByLabel("Find a member").fill(name);
  await checkIn(page).click();
  await expect(page.getByRole("heading", { name: `${name} is checked in` })).toBeVisible();
  const row = page.getByRole("listitem").filter({ hasText: name }).filter({ hasText: "Not recorded" });
  await expect(row).toHaveCount(1);
  await fitsPhone(page);
  // It can be seen without scrolling, and the search is empty for the next person.
  await expect(page.getByRole("heading", { name: `${name} is checked in` })).toBeInViewport();
  await expect(page.getByLabel("Find a member")).toHaveValue("");

  const cardio = page.getByRole("button", { name: "Cardio" });
  await cardio.click();
  await expect(cardio).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("listitem").filter({ hasText: name }).filter({ hasText: "Cardio" })).toHaveCount(1);

  await page.getByLabel("Find a member").fill(name);
  await checkIn(page).click();
  const box = page.getByRole("dialog");
  await expect(box.getByText(/^Already checked in at \d{1,2}:\d{2} [ap]m\.$/)).toBeVisible();
  await fitsPhone(page);
  await box.getByRole("button", { name: "Do not check in" }).click();
  await checkIn(page).click();
  await box.getByRole("button", { name: "Check in again" }).click();
  await expect(box).toHaveCount(0);
  await expect(row).toHaveCount(1);

  await page.getByRole("button", { name: "Undo check-in" }).click();
  await box.getByRole("button", { name: "Undo check-in" }).click();
  await expect(page.getByText(`The check-in of ${name} is undone.`)).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: name }).filter({ hasText: /Undone at .* by/ })).toHaveCount(1);
  await fitsPhone(page);

  // The other one, from the list.
  await page.getByRole("listitem").filter({ hasText: name }).getByRole("button", { name: "Change" }).click();
  await box.getByRole("button", { name: "Strength" }).click();
  await expect(box.getByRole("button", { name: "Strength" })).toHaveAttribute("aria-pressed", "true");
  await fitsPhone(page);
  await box.getByRole("button", { name: "Close" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: name }).filter({ hasText: "Strength" })).toHaveCount(1);
});

test("a frozen member, and one without a membership, need Check in anyway", async ({ page }) => {
  await enter(page, "owner@test.example.com");
  const name = await addMember(page, true);
  await page.getByRole("button", { name: "More" }).first().click();
  await page.getByRole("button", { name: "Freeze" }).click();
  const box = page.getByRole("dialog");
  await box.getByLabel("Last frozen day").fill(await box.getByLabel("From", { exact: true }).inputValue());
  await box.getByRole("button", { name: "Freeze", exact: true }).click();
  await expect(box).toHaveCount(0);
  await expect(page.getByText("Frozen", { exact: true })).toBeVisible();
  // From the member's own page.
  await checkIn(page).click();
  const warning = box.getByRole("alert");
  await expect(warning).toHaveText(/^Membership is frozen until \d{1,2} \w+ \d{4}\.$/);
  await expect(warning).toHaveCSS("color", "rgb(153, 27, 27)");
  await fitsPhone(page);
  await box.getByRole("button", { name: "Do not check in" }).click();
  await expect(page.getByRole("heading", { name: `${name} is checked in` })).toHaveCount(0);
  await checkIn(page).click();
  await box.getByRole("button", { name: "Check in anyway" }).click();
  await expect(page.getByRole("heading", { name: `${name} is checked in` })).toBeVisible();
  await fitsPhone(page);

  const other = await addMember(page, false);
  await page.goto(`${GYM}/check-in`);
  await expect(page.getByRole("listitem").filter({ hasText: name }).getByText("Let in: frozen")).toBeVisible();
  await page.getByLabel("Find a member").fill(other);
  await checkIn(page).click();
  await expect(warning).toHaveText("No membership.");
  await box.getByRole("button", { name: "Check in anyway" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: other }).getByText("Let in: no membership")).toBeVisible();
  await fitsPhone(page);
});

test("an expired member shows since when, and a lost answer adds nothing twice", async ({ page }) => {
  await enter(page, "staff@test.example.com");
  const name = await addMember(page, true);
  const keys: string[] = [];
  let answer = 0;
  await page.route(/\/members\/[^/]+\/check-ins$/, async (route) => {
    keys.push(route.request().postDataJSON().key);
    answer += 1;
    // Simulated: no membership can be made to expire here. The API tests use a real one.
    if (answer === 1) {
      const json = { message: "Check this member before you let them in.", code: "check_in_warning", membership: "expired", expires_on: "2026-12-03", starts_on: "2026-11-04", frozen_until: null, already_at: null };
      return route.fulfill({ status: 409, json });
    }
    if (answer === 2) {
      await route.fetch();
      return route.abort();
    }
    return route.continue();
  });
  await checkIn(page).click();
  const box = page.getByRole("dialog");
  await expect(box.getByRole("alert")).toHaveText("Membership expired on 3 Dec 2026, and the grace days are over.");
  await box.getByRole("button", { name: "Check in anyway" }).click();
  await expect(box.getByText("Cannot reach RepDesk")).toBeVisible();
  await box.getByRole("button", { name: "Check in anyway" }).click();
  await expect(page.getByRole("heading", { name: `${name} is checked in` })).toBeVisible();
  expect(new Set(keys).size).toBe(1);
  await page.goto(`${GYM}/check-in`);
  await expect(page.getByRole("listitem").filter({ hasText: name })).toHaveCount(1);
});

test("the owner reads the analytics for the days they choose, and staff cannot", async ({ page, browser, baseURL }) => {
  await enter(page, "owner@test.example.com");
  await page.goto(`${GYM}/analytics`);
  for (const title of ["Members", "Busy and quiet times", "Plan your coaches' hours", "Bookings and coach time", "Cash collected by day", "Membership types", "Exercise types"]) {
    await expect(page.getByRole("heading", { name: title, exact: title === "Members" })).toBeVisible();
  }
  for (const label of ["New", "Renewed", "Lost", "Returned", "Sessions booked", "Finished", "Missed", "Cancelled"]) {
    await expect(page.getByRole("term").filter({ hasText: new RegExp(`^${label}$`) })).toBeVisible();
  }
  await fitsPhone(page);
  await page.getByLabel("Day of the week").selectOption({ label: "Friday" });
  await expect(page.getByText(/for an average Friday/)).toBeVisible();
  await page.setViewportSize({ width: 320, height: 700 });
  await fitsPhone(page);

  const until = await page.getByLabel("To", { exact: true }).inputValue();
  const early = new Date(`${until}T00:00:00Z`);
  early.setUTCDate(early.getUTCDate() - 99);
  await page.getByLabel("From", { exact: true }).fill(early.toISOString().slice(0, 10));
  await expect(page.getByRole("heading", { name: "Cash collected by week" })).toBeVisible();
  await fitsPhone(page);
  early.setUTCDate(early.getUTCDate() - 250);
  await page.getByLabel("From", { exact: true }).fill(early.toISOString().slice(0, 10));
  await expect(page.getByRole("heading", { name: "Cash collected by month" })).toBeVisible();
  await fitsPhone(page);

  const own = await browser.newContext({ baseURL });
  const staff = await own.newPage();
  await enter(staff, "staff@test.example.com");
  await expect(staff.getByRole("link", { name: "Analytics" })).toHaveCount(0);
  await staff.goto(`${GYM}/analytics`);
  await expect(staff.getByText("This page is not for your account")).toBeVisible();
  await own.close();
});
