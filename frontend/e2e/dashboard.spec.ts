import { expect, test } from "@playwright/test";

import { fitsPhone, signIn, signOut } from "./helpers";

const GYM = "/test-browser";
const number = (text: string) => Number(text.replace(/\D/g, ""));

test("owner's numbers open lists that match, staff see no revenue", async ({ page }) => {
  await signIn(page, "owner@test.example.com");
  await page.waitForURL("**/dashboard");
  const tile = (label: string) => page.getByRole("link", { name: new RegExp(`^${label}`) });
  await expect(tile("Cash this month")).toBeVisible();
  await fitsPhone(page);

  // Other tests add members and payments meanwhile. Then both numbers are read again, and they must be equal.
  await expect(async () => {
    await page.goto(`${GYM}/dashboard`);
    const month = number((await tile("Cash this month").innerText()).split("\n").pop()!);
    await tile("Cash this month").click();
    await expect(page.getByTestId("cash-total")).toBeVisible();
    expect(number(await page.getByTestId("cash-total").innerText())).toBe(month);
  }).toPass({ timeout: 40_000 });
  await fitsPhone(page);

  await expect(async () => {
    await page.goto(`${GYM}/dashboard`);
    const active = number((await tile("Active").innerText()).split("\n").pop()!);
    await tile("Active").click();
    await expect(page.getByLabel("Show")).toHaveValue("active");
    if (active) await expect(page.getByText(new RegExp(`^${active} members?$`))).toBeVisible({ timeout: 5_000 });
  }).toPass({ timeout: 40_000 });
  await signOut(page);

  await signIn(page, "staff@test.example.com");
  await page.waitForURL("**/dashboard");
  await expect(tile("Signups waiting")).toBeVisible();
  await expect(tile("Cash this month")).toHaveCount(0);
  await fitsPhone(page);
});
