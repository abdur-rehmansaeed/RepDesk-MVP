import { expect, test } from "@playwright/test";

import { fitsPhone, signIn, signOut } from "./helpers";

const GYM = "/test-browser";

test("coach sets hours, a member books and cancels, staff see the calendar", async ({ page }) => {
  test.setTimeout(150_000);
  page.on("dialog", (dialog) => dialog.accept());

  await signIn(page, "coach@test.example.com");
  await page.waitForURL("**/coach/schedule");
  await fitsPhone(page);
  await page.getByRole("button", { name: "My hours" }).click();
  await expect(page.getByRole("button", { name: "Save hours" })).toBeVisible();
  if ((await page.getByLabel("Tue from").count()) === 0) {
    for (const name of ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]) {
      await page.getByRole("button", { name: `Add hours on ${name}` }).click();
    }
  }
  await fitsPhone(page);
  await page.getByRole("button", { name: "Save hours" }).click();
  await expect(page.getByText("Hours saved.")).toBeVisible();
  await signOut(page);

  await signIn(page, "0300 0000003");
  await page.waitForURL("**/me");
  await page.goto(`${GYM}/book`);
  // Left over if an earlier run stopped half way.
  await expect(page.getByLabel("Coach")).toBeVisible();
  await expect(page.getByText("Loading…")).toHaveCount(0);
  while (await page.getByRole("button", { name: "Cancel booking" }).count()) {
    const count = await page.getByRole("button", { name: "Cancel booking" }).count();
    await page.getByRole("button", { name: "Cancel booking" }).first().click();
    await expect(page.getByRole("button", { name: "Cancel booking" })).toHaveCount(count - 1);
  }
  await page.getByRole("button", { name: "Tue", exact: true }).click();
  await page.getByRole("button", { name: "Thu", exact: true }).click();
  await page.getByLabel("Time").selectOption("14:00");
  await page.getByRole("button", { name: "Check these days" }).click();
  await expect(page.getByTestId("booking-days")).toContainText("Free");
  await expect(page.getByTestId("booking-days")).toContainText("Rs 6,000");
  await fitsPhone(page);
  await page.getByRole("button", { name: /^Book \d+ sessions$/ }).click();
  await expect(page.getByText("Your sessions are booked.")).toBeVisible();
  await expect(page.getByText("Tue, Thu at 2:00 pm")).toBeVisible();
  await fitsPhone(page);

  const desk = await page.context().browser()!.newPage({ viewport: { width: 375, height: 812 } });
  await signIn(desk, "staff@test.example.com");
  await desk.waitForURL("**/dashboard");
  await desk.goto(`${GYM}/schedule`);
  await desk.getByRole("button", { name: "Later" }).click();
  await expect(desk.getByText("Test Member").first()).toBeVisible();
  await fitsPhone(desk);
  await desk.getByRole("button", { name: "Bookings" }).click();
  await expect(desk.getByText("Test Member with Test Coach")).toBeVisible();
  await fitsPhone(desk);
  for (const tab of ["Assigned trainers", "Coach hours"]) {
    await desk.getByRole("button", { name: tab }).click();
    await expect(desk.getByText("Loading…")).toHaveCount(0);
    await fitsPhone(desk);
  }

  await page.getByRole("button", { name: "Cancel booking" }).click();
  await expect(page.getByText("No running bookings.")).toBeVisible();
  await expect(page.getByText("You have no sessions booked.")).toBeVisible();
});
