import { expect, test } from "@playwright/test";

import { fitsPhone, signIn } from "./helpers";

const PEOPLE = [
  { name: "owner", login: "owner1@example.com", home: "/iron-house/dashboard", refused: ["/iron-house/me", "/iron-house/coach/schedule"] },
  { name: "staff", login: "staff1@example.com", home: "/iron-house/dashboard", refused: ["/iron-house/settings", "/iron-house/assistant"] },
  { name: "coach", login: "coach1@example.com", home: "/iron-house/coach/schedule", refused: ["/iron-house/members", "/iron-house/fees"] },
  { name: "member", login: "0300 0000003", home: "/test-browser/me", refused: ["/test-browser/members", "/test-browser/dashboard"] },
];

for (const { name, login, home, refused } of PEOPLE) {
  test(`${name} lands on their own screens and is refused elsewhere`, async ({ page }) => {
    await signIn(page, login);
    await page.waitForURL(`**${home}`);
    await fitsPhone(page);
    for (const path of [...refused, home.replace(/^\/[^/]+/, "/lahore-fitness"), "/admin/gyms"]) {
      await page.goto(path);
      await expect(page.getByText("This page is not for your account")).toBeVisible();
    }
  });
}

test("a wrong password and a signed-out visitor get nowhere", async ({ page }) => {
  await page.goto("/iron-house/dashboard");
  await page.waitForURL("**/login");
  await signIn(page, "nobody@example.com", "wrong-password");
  await expect(page.getByRole("alert").filter({ hasText: "is wrong" })).toBeVisible();
  await fitsPhone(page);
});
