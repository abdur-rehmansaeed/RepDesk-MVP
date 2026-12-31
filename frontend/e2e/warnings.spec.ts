import { expect, type Page, test } from "@playwright/test";

import { fitsPhone, signIn } from "./helpers";

const GYM = "/test-browser";

// These boxes are read and closed again, so nothing is saved.

async function asOwner(page: Page) {
  await signIn(page, "owner@test.example.com");
  await page.waitForURL("**/dashboard");
}

test("a coach who stops: the owner first reads who still trains with them", async ({ page }) => {
  // Simulated: two members with five coming sessions.
  const one = { coach_id: "c", coach_name: "Test Coach", member_id: "1", member_name: "Test One", sessions: 2 };
  const json = [one, { ...one, member_id: "2", member_name: "Test Two", sessions: 3 }];
  await page.route(/\/coaches\/left\?coach_id=/, (route) => route.fulfill({ json }));
  await asOwner(page);
  await page.goto(`${GYM}/settings`);
  await page.getByText("Staff and coaches").first().click();
  const box = page.getByRole("dialog");

  const coach = page.getByRole("listitem").filter({ hasText: "Test Coach" });
  await coach.filter({ has: page.getByRole("button", { name: "Edit", exact: true }) }).first().getByRole("button", { name: "Edit", exact: true }).click();
  await expect(box.getByText(/still train with this coach/)).toHaveCount(0);
  await box.getByLabel("Working now").uncheck();
  await expect(box.getByText(/^2 members still train with this coach, with 5 coming sessions\./)).toBeVisible();
  await fitsPhone(page);
  await box.getByRole("button", { name: "Close" }).click();

  await page.getByRole("listitem").filter({ hasText: "coach@test.example.com" }).getByRole("button", { name: "Turn off access" }).click();
  await expect(box.getByLabel(/^Also stop “Working now”/)).toBeChecked();
  await expect(box.getByText("Without this, members can still request and book this coach.")).toBeVisible();
  await expect(box.getByText(/^2 members still train with this coach/)).toBeVisible();
  await fitsPhone(page);
  await box.getByRole("button", { name: "Keep access" }).click();
  await expect(box).toHaveCount(0);
});

test("the poster says when its address works only on this computer", async ({ page }) => {
  await asOwner(page);
  let link = "http://localhost:3000/join/abc";
  await page.route(/\/poster$/, async (route) => {
    if (route.request().resourceType() === "document") return route.continue();
    await route.fulfill({ json: { link, whatsapp: null } });
  });
  await page.goto(`${GYM}/members/poster`);
  await expect(page.getByText(/^Do not print these yet\./)).toBeVisible();
  await fitsPhone(page);
  link = "https://gym.example.com/join/abc";
  await page.reload();
  await expect(page.getByText(link).first()).toBeVisible();
  await expect(page.getByText(/^Do not print these yet\./)).toHaveCount(0);
});

test("ticking consent after someone stopped messages shows a warning", async ({ page }) => {
  await asOwner(page);
  await page.route(/\/gyms\/[^/]+\/members\/[0-9a-f-]{36}$/, async (route) => {
    const response = await route.fetch();
    const member = await response.json();
    await route.fulfill({ response, json: { ...member, can_message: false, whatsapp_opted_out_at: "2026-12-05T09:00:00Z" } });
  });
  await page.goto(`${GYM}/members`);
  await page.getByRole("link", { name: /^Test / }).first().click();
  await expect(page.getByRole("button", { name: "Delete personal details" })).toBeVisible();
  await page.getByRole("button", { name: "More" }).first().click();
  await page.getByRole("button", { name: "Edit details" }).click();
  const consent = page.getByRole("dialog").getByLabel("Agreed to WhatsApp messages");
  const warning = page.getByText(/^Messages to this person were stopped on 5 Dec 2026\./);
  await consent.uncheck();
  await expect(warning).toHaveCount(0);
  await consent.check();
  await expect(warning).toBeVisible();
  await fitsPhone(page);
  await page.unrouteAll({ behavior: "ignoreErrors" });
});
