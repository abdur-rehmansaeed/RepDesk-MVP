import { createHmac } from "node:crypto";
import { readFileSync } from "node:fs";

import { expect, type Page, test } from "@playwright/test";

const env = readFileSync("../backend/.env", "utf8");
const setting = (name: string) => env.match(new RegExp(`^${name}=(.*)$`, "m"))![1].trim().replace(/^["']|["']$/g, "");
export const PASSWORD = setting("TEST_ACCOUNT_PASSWORD");

export async function signIn(page: Page, login: string, password = PASSWORD) {
  await page.goto("/login");
  await page.getByLabel("Phone number or email").fill(login);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

export async function signOut(page: Page) {
  await page.evaluate(() => localStorage.clear());
}

/** The current 6-digit code for an authenticator key. */
export function authenticatorCode(key: string): string {
  const bits = [...key].map((c) => "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(c).toString(2).padStart(5, "0")).join("");
  const secret = Buffer.from(bits.match(/.{8}/g)!.map((byte) => parseInt(byte, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)));
  const hash = createHmac("sha1", secret).update(counter).digest();
  const start = hash[19] & 15;
  return String((hash.readUInt32BE(start) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

/** Nothing may be wider than the phone. */
export async function fitsPhone(page: Page) {
  const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(extra, `${page.url()} is ${extra}px too wide`).toBeLessThanOrEqual(0);
}

/**
 * Signs in as the superadmin. If a code is asked for, makes an authenticator for this test and returns how to
 * remove it. Skips the test if the superadmin already set up a real one.
 */
export async function signInAsSuperadmin(page: Page): Promise<() => Promise<void>> {
  let factor = "";
  let user = "";
  page.on("response", async (response) => {
    if (response.url().endsWith("/auth/v1/factors") && response.request().method() === "POST" && response.ok()) {
      factor = (await response.json()).id;
      const token = response.request().headers()["authorization"].split(".")[1];
      user = JSON.parse(Buffer.from(token, "base64url").toString()).sub;
    }
  });
  await signIn(page, "superadmin@example.com");
  await page.waitForURL(/\/login\/code|\/admin\/gyms/);
  if (page.url().endsWith("/admin/gyms")) {
    // The step is off (SUPERADMIN_MFA=false), so the code page must also lead straight on.
    await page.goto("/login/code");
    await page.waitForURL("**/admin/gyms");
    expect(factor, "no authenticator was made").toBe("");
    return async () => {};
  }
  await expect(page.getByLabel("6-digit code")).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue" })).toBeEnabled();
  const secret = page.getByTestId("mfa-secret");
  test.skip(!(await secret.isVisible()), "The superadmin already has their own authenticator");

  const remove = async () => {
    const key = setting("SUPABASE_SECRET_KEY");
    const url = `${setting("SUPABASE_URL")}/auth/v1/admin/users/${user}/factors/${factor}`;
    const done = await fetch(url, { method: "DELETE", headers: { apikey: key } });
    expect(done.ok, "the test authenticator was removed").toBe(true);
  };
  try {
    await page.getByLabel("6-digit code").fill(authenticatorCode(await secret.innerText()));
    await page.getByRole("button", { name: "Continue" }).click();
    await page.waitForURL("**/admin/gyms");
  } catch (error) {
    await remove();
    throw error;
  }
  return remove;
}
