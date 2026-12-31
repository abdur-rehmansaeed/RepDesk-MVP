import { expect, test } from "@playwright/test";

import { fitsPhone, signIn, signOut } from "./helpers";

const GYM = "/test-browser";

// Needs the API, the worker and the real AI model.
test("owner adds information, and a member gets it from the assistant", async ({ page }) => {
  test.setTimeout(240_000);
  const title = `Test info ${Date.now()}`;
  const price = 200 + (Date.now() % 700);

  await signIn(page, "owner@test.example.com");
  await page.waitForURL("**/dashboard");
  await page.goto(`${GYM}/assistant`);
  await fitsPhone(page);
  await page.getByRole("button", { name: "Gym information" }).click();
  // An earlier run that failed can leave its text behind, with another price.
  await expect(page.getByRole("button", { name: "Add text" })).toBeVisible();
  await page.waitForLoadState("networkidle");
  const old = page.getByRole("listitem").filter({ hasText: "Test info" });
  for (let left = await old.count(); left > 0; left--) {
    await old.first().getByRole("button", { name: "Delete" }).click();
    await page.getByRole("button", { name: "Delete information" }).click();
    await expect(old).toHaveCount(left - 1);
  }
  await page.getByRole("button", { name: "Add text" }).click();
  await page.getByLabel("Title").fill(title);
  await page.getByLabel("Text", { exact: true }).fill(`Renting a boxing glove pair costs Rs ${price} a day.`);
  await page.getByRole("button", { name: "Save information" }).click();
  const row = page.getByRole("listitem").filter({ hasText: title });
  await expect(row.getByText("In use")).toBeVisible({ timeout: 60_000 });
  await fitsPhone(page);

  const phone = await page.context().browser()!.newPage({ viewport: { width: 375, height: 812 } });
  await signIn(phone, "0300 0000003");
  await phone.waitForURL("**/me");
  await phone.goto(`${GYM}/chat`);
  await expect(phone.getByLabel("Your question")).toBeVisible();
  if (await phone.getByRole("button", { name: "New chat" }).count()) await phone.getByRole("button", { name: "New chat" }).click();
  await phone.getByLabel("Your question").fill("Boxing gloves ka rent kitna hai?");
  await phone.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(phone.getByTestId("assistant").last()).toContainText(String(price), { timeout: 60_000 });
  await fitsPhone(phone);

  // A new chat is saved, so the old one does not come back.
  await phone.getByRole("button", { name: "New chat" }).click();
  await expect(phone.getByTestId("assistant")).toHaveCount(0);
  await phone.reload();
  await expect(phone.getByText("Ask in English or Roman Urdu.")).toBeVisible();
  await expect(phone.getByTestId("assistant")).toHaveCount(0);

  await row.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Delete information" }).click();
  await expect(row).toHaveCount(0);
  await signOut(page);
});
