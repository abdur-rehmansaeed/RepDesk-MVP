import { expect, test } from "@playwright/test";

import { fitsPhone, signIn, signInAsSuperadmin } from "./helpers";

test("superadmin creates, bills, suspends and imports a gym", async ({ page }) => {
  test.setTimeout(200_000); // one authenticator at a time, so everything runs in one test
  const removeAuthenticator = await signInAsSuperadmin(page);
  try {
    await fitsPhone(page);
    const name = `Test Gym ${Date.now()}`;
    const email = `test-owner-${Date.now()}@example.com`;
    await page.getByRole("button", { name: "New gym" }).click();
    await page.getByLabel("Gym name").fill(name);
    await page.getByLabel("Owner's name").fill("Test Owner");
    await page.getByLabel("Owner's email").fill(email);
    await page.getByRole("button", { name: "Create gym" }).click();
    const password = await page.getByTestId("temp-password").innerText();
    await page.getByRole("button", { name: "Close" }).click();

    await page.getByRole("link", { name: new RegExp(name) }).click();
    await expect(page.getByRole("heading", { name })).toBeVisible();
    await fitsPhone(page);

    // The new owner must choose their own password before anything else.
    const owner = await page.context().browser()!.newPage({ viewport: { width: 375, height: 812 } });
    await signIn(owner, email, password);
    await owner.waitForURL("**/change-password");
    await owner.goto(`/${name.toLowerCase().replace(/ /g, "-")}/dashboard`);
    await owner.waitForURL("**/change-password");
    await owner.getByLabel("Temporary password").fill(password);
    await owner.getByLabel("New password", { exact: true }).fill("Owner-pass-1");
    await owner.getByLabel("New password again").fill("Owner-pass-1");
    await fitsPhone(owner);
    await owner.getByRole("button", { name: "Save password" }).click();
    await owner.waitForURL("**/dashboard");

    await page.getByRole("button", { name: "Suspend gym" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Suspend gym" }).click();
    await expect(page.getByRole("button", { name: "Reactivate gym" })).toBeVisible();
    await owner.reload();
    await expect(owner.getByText("This gym's account is paused.")).toBeVisible();
    await page.getByRole("button", { name: "Reactivate gym" }).click();
    await expect(page.getByRole("button", { name: "Suspend gym" })).toBeVisible();

    await page.getByRole("button", { name: "Billing" }).click();
    await expect(page.getByText("The first invoice is created")).toBeVisible();
    await fitsPhone(page);

    // Bring in two members from a file; the third has no number and is left out.
    await page.getByRole("button", { name: "Overview" }).click();
    await page.getByRole("button", { name: "Open for 24 hours" }).click();
    await expect(page.getByRole("button", { name: "Close support access" })).toBeVisible();
    await page.getByRole("button", { name: "Import", exact: true }).click();
    const csv = "Name,Phone,Package,Expiry,Dues\nAli,03115550001,Gold,2027-01-20,500\nSara,03115550002,,,\nNo Number,,,,";
    await page.getByLabel("Excel or CSV file").setInputFiles({ name: "old.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
    await page.getByRole("button", { name: "Upload" }).click();
    await page.getByRole("button", { name: "Check the rows" }).click();
    await page.getByRole("button", { name: "Create it" }).click();
    await page.getByLabel("Fee (Rs)").fill("5000");
    await page.getByRole("button", { name: "Create plan" }).click();
    await fitsPhone(page);
    await page.getByRole("button", { name: "Import 2 members" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Import 2 members" }).click();
    await expect(page.getByText("Waiting for the owner to confirm")).toBeVisible();
    await fitsPhone(page);

    await owner.goto(`/${name.toLowerCase().replace(/ /g, "-")}/members/import`);
    await owner.getByRole("button", { name: "Open", exact: true }).click();
    await fitsPhone(owner);
    await owner.getByRole("button", { name: "The data is correct" }).click();
    await expect(owner.getByText("Confirmed")).toBeVisible();

    // Practice WhatsApp: a wrong token is refused, then the number connects and a test is sent.
    await page.getByRole("button", { name: "WhatsApp" }).click();
    await page.getByLabel("App ID").fill("11111");
    await page.getByLabel("App secret").fill("a made-up secret");
    await page.getByRole("button", { name: "Save app" }).click();
    await page.getByLabel("WhatsApp Business Account ID").fill("22222");
    await page.getByLabel("Phone Number ID").fill(`${Date.now()}1`);
    await page.getByLabel("Access token").fill("bad token");
    await page.getByRole("button", { name: "Connect", exact: true }).click();
    await expect(page.getByText("Meta said: This access token is not valid.")).toBeVisible();
    await page.getByLabel("Access token").fill("made-up token");
    await page.getByRole("button", { name: "Connect", exact: true }).click();
    await expect(page.getByText("Connected", { exact: true })).toHaveCount(2); // the connection and step 2
    await page.getByLabel("Send to").fill("0300 1112223");
    await page.getByRole("button", { name: "Send test" }).click();
    await expect(page.getByText(/^(Sent|Delivered)$/)).toBeVisible();
    await fitsPhone(page);

    await page.goto("/admin/analytics");
    await expect(page.getByText("24-hour conversations").first()).toBeVisible();
    await expect(page.getByRole("heading", { name })).toBeVisible();
    await fitsPhone(page);
  } finally {
    await removeAuthenticator();
  }
});
