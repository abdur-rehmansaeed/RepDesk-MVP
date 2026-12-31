import { expect, type Page, test } from "@playwright/test";

import { fitsPhone, signIn, signOut } from "./helpers";

const GYM = "/test-browser";
const WHEN = /\d{1,2} [A-Z][a-z]{2,3} \d{4}, \d{1,2}:\d{2} [ap]m/;

// One after the other: several of these book and cancel for the same member and coach.
test.describe.configure({ mode: "default" });

const approvedCoach = (page: Page) => page.getByLabel("Coach", { exact: true });
const newPage = async (page: Page) => page.context().browser()!.newPage({ viewport: { width: 375, height: 812 } });

async function openRequests(page: Page) {
  await page.goto(`${GYM}/schedule`);
  await page.getByRole("button", { name: "Requests" }).click();
  await expect(page.getByRole("heading", { name: "Training requests" })).toBeVisible();
  await expect(page.getByText("Loading…")).toHaveCount(0);
}

async function payDues(page: Page, name: string) {
  await page.goto(`${GYM}/members`);
  await page.getByRole("searchbox").fill(name);
  await page.getByRole("link", { name }).first().click();
  await page.getByRole("button", { name: "Take payment" }).click();
  await page.getByRole("button", { name: "Save payment" }).click();
  await expect(page.getByRole("heading", { name: /^Receipt/ })).toBeVisible();
}

/** The member's month with the coach. It lasts a month, so most runs find it already approved. */
async function approveTraining(member: Page) {
  // The page shows the step they can take now. Asking for a trainer is then one tap away.
  const request = member.getByRole("heading", { name: "Request a personal trainer" });
  const another = member.getByRole("button", { name: "Request another month or trainer" });
  await expect(request.or(another)).toBeVisible();
  if (await another.count()) {
    await another.click();
    await expect(request).toBeVisible();
    await member.getByRole("dialog").getByRole("button", { name: "Close" }).click();
  }
  await expect(member.getByText("Loading…")).toHaveCount(0);
  if (await approvedCoach(member).count()) return;
  if ((await member.getByText(/^Waiting for/).count()) === 0) {
    await member.getByRole("button", { name: "Request training" }).click();
    await member.getByRole("button", { name: "Add Rs 6,000 and request" }).click();
    await expect(member.getByText(/^Waiting for/)).toBeVisible();
  }
  await expect(member.getByText("Booking opens once")).toBeVisible();
  if (await member.getByText("Waiting for payment").count()) {
    const desk = await newPage(member);
    await signIn(desk, "staff@test.example.com");
    await desk.waitForURL("**/dashboard");
    await payDues(desk, "Test Member");
    await desk.close();
  }
  const owner = await newPage(member);
  await signIn(owner, "owner@test.example.com");
  await owner.waitForURL("**/dashboard");
  await openRequests(owner);
  const row = owner.getByRole("listitem").filter({ hasText: "Test Member with Test Coach" });
  await row.getByRole("button", { name: "Approve" }).click();
  await expect(row.getByText("Approved", { exact: true }).first()).toBeVisible();
  await owner.close();
  await member.reload();
}

/** Left over if an earlier run stopped half way. */
async function cancelBookings(page: Page) {
  await expect(page.getByText("Loading…")).toHaveCount(0);
  while (await page.getByRole("button", { name: "Cancel booking" }).count()) {
    const count = await page.getByRole("button", { name: "Cancel booking" }).count();
    await page.getByRole("button", { name: "Cancel booking" }).first().click();
    await page.getByRole("button", { name: "Cancel all remaining" }).click();
    await expect(page.getByRole("button", { name: "Cancel booking" })).toHaveCount(count - 1);
  }
}

test("coach sets hours, a member books and cancels, staff see the calendar", async ({ page }) => {
  test.setTimeout(200_000);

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
  await approveTraining(page);
  await expect(approvedCoach(page)).toBeVisible();
  await expect(page.getByText("Loading…")).toHaveCount(0);
  await cancelBookings(page);
  await page.getByRole("button", { name: "Tue", exact: true }).click();
  await page.getByRole("button", { name: "Thu", exact: true }).click();
  await page.getByLabel("Time").selectOption("14:00");
  await page.getByRole("button", { name: "Check these days" }).click();
  await expect(page.getByTestId("booking-days")).toContainText("Free");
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
  await expect(desk.getByText("Only the coach can change these hours")).toBeVisible();
  await expect(desk.getByRole("button", { name: "Save hours" })).toHaveCount(0);
  await expect(desk.getByRole("button", { name: "Add time off" })).toBeVisible();

  await page.getByRole("button", { name: "Cancel booking" }).click();
  await expect(page.getByText("No replacement is owed for sessions you cancel yourself.")).toBeVisible();
  await page.getByRole("button", { name: "Cancel all remaining" }).click();
  await expect(page.getByText("No running bookings.")).toBeVisible();
  await expect(page.getByText("You have no sessions booked.")).toBeVisible();
});

// The next two answer some requests themselves: a session that has ended cannot be booked, and hours stay as they are.
test("a coach marks an ended session as conducted, without a popup, and sees any error", async ({ page }) => {
  let popups = 0;
  page.on("dialog", (dialog) => {
    popups += 1;
    return dialog.dismiss();
  });
  // The first second and the end of today, so both are on the calendar whatever the time is now.
  const date = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Karachi" });
  const ended = {
    id: "00000000-0000-4000-8000-000000000001",
    coach_id: "c",
    coach_name: "Test Coach",
    member_id: "m",
    member_name: "Past Client",
    series_id: null,
    assignment_id: null,
    starts_at: `${date}T00:00:00+05:00`,
    ends_at: `${date}T00:00:01+05:00`,
    status: "completed",
    conducted_at: null as string | null,
    missed_at: null as string | null,
    moved_to: null as string | null,
    replaces: null as string | null,
    reschedule_until: null as string | null,
    is_own: true,
    replacement: null,
    replacement_until: null,
    changes: [],
  };
  const ahead = {
    ...ended,
    id: "00000000-0000-4000-8000-000000000002",
    member_name: "Later Client",
    starts_at: `${date}T23:58:00+05:00`,
    ends_at: `${date}T23:59:59+05:00`,
    status: "booked",
  };
  await page.route("**/sessions?*", (route) => route.fulfill({ json: [ended, ahead] }));
  let works = false;
  await page.route("**/sessions/*/conducted", (route) => {
    if (!works) return route.fulfill({ status: 409, json: { message: "Not now." } });
    ended.conducted_at = new Date().toISOString();
    return route.fulfill({ status: 204 });
  });

  await signIn(page, "coach@test.example.com");
  await page.waitForURL("**/coach/schedule");
  const item = page.getByRole("listitem").filter({ hasText: "Past Client" });
  await expect(page.getByRole("button", { name: "Mark as conducted" })).toHaveCount(1);
  await item.getByRole("button", { name: "Mark as conducted" }).click();
  await expect(item.getByRole("alert")).toHaveText("Not now.");
  await expect(item.getByText("Ended", { exact: true })).toBeVisible();
  works = true;
  await item.getByRole("button", { name: "Mark as conducted" }).click();
  await expect(item.getByText("Conducted", { exact: true })).toBeVisible();
  await expect(item.getByText(WHEN)).toBeVisible();
  await expect(item).toHaveClass(/bg-good-soft/);
  await expect(page.getByRole("button", { name: "Mark as conducted" })).toHaveCount(0);
  expect(popups).toBe(0);
  await fitsPhone(page);
});

test("a member can choose every day the coach works, and reads why the others are closed", async ({ page }) => {
  let open = [1];
  await page.route("**/booking/options", async (route) => {
    const response = await route.fetch();
    const options = await response.json();
    const hours = open.map((weekday) => ({ weekday, start_time: "09:00:00", end_time: "17:00:00" }));
    const coach = { id: "00000000-0000-4000-8000-000000000003", display_name: "Test Coach", monthly_pt_fee: 6000, session_minutes: 60 };
    options.coaches = [{ ...coach, hours, approved_from: null, approved_until: null }];
    await route.fulfill({ response, json: options });
  });
  await signIn(page, "0300 0000003");
  await page.waitForURL("**/me");
  await page.goto(`${GYM}/book`);
  const choice = (name: string) => page.getByRole("button", { name, exact: true });
  await expect(page.getByText("only works on Mon.")).toBeVisible();
  await expect(choice("Mon")).toBeEnabled();
  await expect(choice("Tue")).toBeDisabled();

  open = [1, 2, 3, 4, 5, 6, 7];
  await page.reload();
  for (const name of ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]) await choice(name).click();
  await expect(page.getByRole("button", { pressed: true })).toHaveCount(7);
  await expect(page.getByText("only works on")).toHaveCount(0);
  // The first day is tomorrow. Without its weekday, the form says when the first session really is.
  await expect(page.getByText("First session:")).toHaveCount(0);
  const inDays = (n: number) =>
    new Date(Date.now() + n * 86_400_000).toLocaleDateString("en-GB", { weekday: "short", timeZone: "Asia/Karachi" });
  await choice(inDays(1)).click();
  await expect(page.getByText(`First session: ${inDays(2)}`)).toBeVisible();
  await choice(inDays(1)).click();
  await expect(page.getByRole("button", { name: "Check these days" })).toBeEnabled();
  await fitsPhone(page);
});

test("training needs payment and the owner's approval before anyone can book it", async ({ page }) => {
  test.setTimeout(200_000);
  await signIn(page, "staff@test.example.com");
  await page.waitForURL("**/dashboard");
  await page.goto(`${GYM}/members`);
  await page.getByRole("button", { name: "New member" }).click();
  const name = `Test Trainee ${Date.now()}`;
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Mobile number").fill(`0313${String(Date.now()).slice(-7)}`);
  await page.getByLabel("Create a login").uncheck();
  await page.getByRole("button", { name: "Add member" }).click();
  await page.getByRole("button", { name: "Start membership" }).click();
  await page.getByLabel("Plan").selectOption({ label: "Monthly · Rs 3,000" });
  await expect(page.getByLabel("Cash received (Rs)")).toHaveValue("4000");
  await page.getByRole("dialog").getByRole("button", { name: "Start membership" }).click();
  await expect(page.getByRole("heading", { name: /^Receipt/ })).toBeVisible();

  await openRequests(page);
  await page.getByRole("button", { name: "New request" }).click();
  await page.getByLabel("Find a member").fill(name);
  await page.getByRole("button", { name: "Choose" }).click();
  await page.getByLabel("Personal trainer").selectOption({ label: "Test Coach · Rs 6,000" });
  await fitsPhone(page);
  await page.getByRole("button", { name: "Request training" }).click();
  await expect(page.getByText("Rs 6,000 is added to the dues now.")).toBeVisible();
  await fitsPhone(page);
  await page.getByRole("button", { name: "Add Rs 6,000 and request" }).click();
  const row = (on: Page) => on.getByRole("listitem").filter({ hasText: name });
  await expect(row(page).getByText("Waiting for payment")).toBeVisible();
  await page.getByRole("button", { name: "Book training" }).click();
  await page.getByLabel("Find a member").fill(name);
  await page.getByRole("button", { name: "Choose" }).click();
  await expect(page.getByText("Booking opens once")).toBeVisible();

  await payDues(page, name);
  await openRequests(page);
  await expect(row(page).getByText("Waiting for approval")).toBeVisible();
  await expect(row(page).getByRole("button")).toHaveCount(0); // staff cannot decide
  await fitsPhone(page);

  const coach = await newPage(page);
  await signIn(coach, "coach@test.example.com");
  await coach.waitForURL("**/coach/schedule");
  await coach.getByRole("button", { name: "My clients" }).click();
  await expect(row(coach).getByText("Waiting for approval")).toBeVisible();
  await expect(row(coach)).not.toContainText("Rs");
  await expect(row(coach).getByRole("button")).toHaveCount(0);

  const owner = await newPage(page);
  await signIn(owner, "owner@test.example.com");
  await owner.waitForURL("**/dashboard");
  await openRequests(owner);
  await row(owner).getByRole("button", { name: "Reject" }).click();
  await owner.getByLabel("Reason, shown to the member").fill("Coach is full");
  await owner.getByRole("button", { name: "Reject request" }).click();
  await expect(row(owner)).toContainText("reason: Coach is full");
  await expect(row(owner)).toContainText(new RegExp(`Requested ${WHEN.source} · Rejected ${WHEN.source}`));
  await fitsPhone(owner);
  await row(owner).getByRole("button", { name: "Approve" }).click();
  await expect(row(owner).getByText("Approved", { exact: true })).toBeVisible();
  await expect(row(owner)).toContainText(new RegExp(`Approved ${WHEN.source}`));

  await coach.reload();
  await coach.getByRole("button", { name: "My clients" }).click();
  await row(coach).getByRole("button", { name: "Book" }).click();
  await coach.getByRole("dialog").getByRole("button", { name: "Wed", exact: true }).click();
  await coach.getByLabel("Time").selectOption("16:00");
  await coach.getByRole("button", { name: "Check these days" }).click();
  await expect(coach.getByTestId("booking-days")).toContainText("Free");
  await fitsPhone(coach);
  await coach.getByRole("button", { name: /^Book \d+ sessions$/ }).click();
  await expect(coach.getByText("Booked. It is in your sessions.")).toBeVisible();

  await page.getByRole("button", { name: "Bookings" }).click();
  await row(page).getByRole("button", { name: "Cancel booking" }).click();
  await expect(page.getByRole("dialog")).toContainText("owed to the member until");
  await page.getByRole("button", { name: "Cancel all remaining" }).click();
  await expect(row(page)).toHaveCount(0);
});

test("a member withdraws a request they have not paid", async ({ page }) => {
  // Simulated answers. The API tests use the real rules.
  const request = {
    id: "r",
    member_id: "m",
    member_name: "Test Member",
    coach_id: "c",
    coach_name: "Other Coach",
    status: "waiting_payment",
    fee_paid: false,
    fee: 6000,
    paid: 0,
    starts_on: null,
    ends_on: null,
    reject_reason: null,
    requested_at: "2026-12-30T10:00:00Z",
    decided_at: null as string | null,
  };
  await page.route("**/training-requests", (route) => route.fulfill({ json: [request] }));
  await page.route("**/training-requests/r/withdraw", (route) => {
    Object.assign(request, { status: "withdrawn", fee: null, paid: null, decided_at: "2026-12-30T11:00:00Z" });
    return route.fulfill({ status: 204 });
  });
  await signIn(page, "0300 0000003");
  await page.waitForURL("**/me");
  await page.goto(`${GYM}/book`);
  const row = page.getByRole("listitem").filter({ hasText: "Other Coach" });
  await row.getByRole("button", { name: "Withdraw request" }).click();
  await expect(page.getByRole("dialog")).toContainText("The fee of Rs 6,000 is taken off your dues.");
  await fitsPhone(page);
  await page.getByRole("dialog").getByRole("button", { name: "Withdraw request" }).click();
  await expect(row.getByText("Withdrawn", { exact: true })).toBeVisible();
  await expect(row.getByRole("button")).toHaveCount(0);
  await fitsPhone(page);
});

// Replies are simulated, because a session that has ended cannot be booked. The API tests use the real rules.
for (const [role, login, home] of [
  ["coach", "coach@test.example.com", "/coach/schedule"],
  ["member", "0300 0000003", "/book"],
] as const) {
  test(`a missed session is shown and rescheduled once by the ${role}, without a popup`, async ({ page }) => {
    let popups = 0;
    page.on("dialog", (dialog) => {
      popups += 1;
      return dialog.dismiss();
    });
    const date = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Karachi" });
    const missed = {
      id: "00000000-0000-4000-8000-000000000001",
      coach_id: "c",
      coach_name: "Test Coach",
      member_id: "m",
      member_name: "Past Client",
      series_id: null,
      assignment_id: null,
      starts_at: `${date}T00:00:00+05:00`,
      ends_at: `${date}T00:00:01+05:00`,
      status: "completed",
      conducted_at: null as string | null,
      missed_at: (role === "member" ? `${date}T00:02:00+05:00` : null) as string | null,
      moved_to: null as string | null,
      replaces: null as string | null,
      reschedule_until: (role === "member" ? date : null) as string | null,
      is_own: role === "coach",
      replacement: null,
      replacement_until: null,
      changes: [] as object[],
    };
    await page.route("**/sessions?*", (route) => route.fulfill({ json: [missed] }));
    await page.route("**/sessions/*/missed", (route) => {
      missed.missed_at = new Date().toISOString();
      missed.reschedule_until = date;
      return route.fulfill({ status: 204 });
    });
    let sent = "";
    await page.route("**/sessions/*/reschedule", (route) => {
      if (!sent) {
        sent = route.request().postDataJSON().starts_at;
        return route.fulfill({ status: 409, json: { message: "The coach is already booked." } });
      }
      const { starts_at, note } = route.request().postDataJSON();
      const asked = { id: "x", kind: "reschedule", status: "waiting", old_starts_at: missed.starts_at, new_starts_at: starts_at, note, created_at: new Date().toISOString() };
      missed.changes = [{ ...asked, by_name: "Me", by_role: role, expires_at: starts_at, can_answer: false, can_withdraw: true }];
      return route.fulfill({ json: { applied: false } });
    });
    await signIn(page, login);
    await page.waitForURL(role === "coach" ? "**/coach/schedule" : "**/me");
    await page.goto(`${GYM}${home}`);
    const item = page.getByRole("listitem").filter({ hasText: role === "coach" ? "Past Client" : "Test Coach" }).filter({ hasText: "12:00 am" });
    if (role === "coach") await item.getByRole("button", { name: "Mark as missed" }).click();
    await expect(item.getByText("Missed", { exact: true })).toBeVisible();
    await expect(item.getByText(WHEN)).toBeVisible();
    await expect(item).toHaveClass(/bg-warn-soft/);
    await expect(item.getByRole("button", { name: /^Mark as/ })).toHaveCount(0);
    await fitsPhone(page);
    await item.getByRole("button", { name: "Reschedule" }).click();
    await page.getByLabel("Date", { exact: true }).fill(date);
    await page.getByLabel("Time", { exact: true }).last().fill("15:00");
    await page.getByRole("button", { name: "Ask for this time" }).click();
    await expect(page.getByRole("dialog").getByRole("alert")).toHaveText("The coach is already booked.");
    expect(sent).toBe(`${date}T15:00:00+05:00`);
    await page.getByRole("button", { name: "Ask for this time" }).click();
    await expect(item.getByText(/^New time asked: .*3:00 pm$/)).toBeVisible();
    await expect(item.getByRole("button", { name: "Withdraw" })).toBeVisible();
    await expect(item.getByRole("button", { name: "Reschedule" })).toHaveCount(0);
    expect(popups).toBe(0);
    await fitsPhone(page);
  });
}

test("coach and member agree on a new time, and a cancelled session gets its replacement", async ({ page }) => {
  test.setTimeout(240_000);
  let popups = 0;
  page.on("dialog", (dialog) => {
    popups += 1;
    return dialog.dismiss();
  });
  const inDays = (options: Intl.DateTimeFormatOptions, locale = "en-GB") =>
    new Date(Date.now() + 3 * 86_400_000).toLocaleDateString(locale, { ...options, timeZone: "Asia/Karachi" });
  const date = inDays({}, "en-CA");
  const shown = inDays({ day: "numeric", month: "short", year: "numeric" });
  const note = `Exam ${Date.now()}`;

  await signIn(page, "0300 0000003");
  await page.waitForURL("**/me");
  await page.goto(`${GYM}/book`);
  await approveTraining(page);
  await cancelBookings(page);
  await page.getByRole("button", { name: inDays({ weekday: "short" }), exact: true }).click();
  await page.getByLabel("Time").selectOption("11:00");
  await page.getByRole("button", { name: "Check these days" }).click();
  await page.getByRole("button", { name: /^Book \d+ sessions?$/ }).click();
  await expect(page.getByText("Your sessions are booked.")).toBeVisible();
  const at = (on: Page, time: string) => on.getByRole("listitem").filter({ hasText: shown }).filter({ hasText: `${time} –` });

  await at(page, "11:00 am").getByRole("button", { name: "Reschedule" }).click();
  await page.getByRole("dialog").getByLabel("Date").fill(date);
  await page.getByRole("dialog").getByLabel("Time").fill("15:00");
  await page.getByLabel("Note (optional)").fill(note);
  await fitsPhone(page);
  await page.getByRole("button", { name: "Ask for this time" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(at(page, "11:00 am").first()).toContainText("New time asked");

  const coach = await newPage(page);
  await signIn(coach, "coach@test.example.com");
  await coach.waitForURL("**/coach/schedule");
  const request = coach.getByRole("listitem").filter({ hasText: note }).first();
  await expect(request).toContainText("(member)");
  await fitsPhone(coach);
  // The button says "Please wait…" while it saves, so only the answer shows that the save has finished.
  const saved = coach.waitForResponse((answer) => answer.url().includes("/session-requests/") && answer.request().method() === "POST");
  await request.getByRole("button", { name: "Accept" }).click();
  expect((await saved).status()).toBe(204);
  await expect(coach.getByRole("button", { name: "Accept" })).toHaveCount(0);

  await page.reload();
  const moved = at(page, "3:00 pm").filter({ hasText: note });
  await expect(moved).toHaveCount(1);
  await expect(moved.getByRole("button", { name: "Reschedule" })).toHaveCount(0); // once per session

  await coach.goto(`${GYM}/coach/schedule?view=day`);
  for (let n = 0; n < 3; n += 1) await coach.getByRole("button", { name: "Later" }).click();
  const theirs = coach.getByRole("listitem").filter({ hasText: note });
  await theirs.getByRole("button", { name: "Cancel" }).click();
  await expect(coach.getByRole("dialog")).toContainText("A replacement is owed to the member until");
  await coach.getByLabel("Note (optional)").fill("Coach is away");
  await fitsPhone(coach);
  await coach.getByRole("dialog").getByRole("button", { name: "Cancel session" }).click();
  await expect(coach.getByText(/^Replacement owed until/).first()).toBeVisible();

  const desk = await newPage(page);
  await signIn(desk, "owner@test.example.com");
  await desk.waitForURL("**/dashboard");
  await desk.goto(`${GYM}/schedule`);
  await expect(desk.getByRole("heading", { name: /^Requests and owed replacements/ })).toBeVisible();
  const all = desk.getByRole("button", { name: /^Show all/ });
  if (await all.count()) await all.click();
  const owed = desk.getByRole("listitem").filter({ hasText: note }).filter({ hasText: "Replacement owed until" }).first();
  await owed.getByText(/^Changes/).click();
  await expect(owed.getByText(/^Cancelled by .*\(coach\)/)).toBeVisible();
  await expect(owed.getByText(WHEN).last()).toBeVisible();
  await expect(owed.getByText("“Coach is away”")).toBeVisible();
  await fitsPhone(desk);
  await owed.getByRole("button", { name: "Choose a new time" }).click();
  await desk.getByRole("dialog").getByLabel("Date").fill(date);
  await desk.getByRole("dialog").getByLabel("Time").fill("16:00");
  await desk.getByRole("button", { name: "Reschedule session" }).click();
  await expect(desk.getByRole("dialog")).toHaveCount(0);
  await expect(desk.getByRole("listitem").filter({ hasText: note }).filter({ hasText: "Replacement owed until" })).toHaveCount(0);
  await openRequests(desk);
  await desk.getByRole("listitem").filter({ hasText: "Test Member with Test Coach" }).getByRole("button", { name: "Change coach" }).first().click();
  await expect(desk.getByLabel("New coach")).toBeVisible();
  await fitsPhone(desk);

  await page.reload();
  await expect(at(page, "4:00 pm").filter({ hasText: "Replaces the session of", hasNotText: "Cancelled" })).toHaveCount(1);
  await page.getByRole("button", { name: "Cancel booking" }).click();
  await page.getByRole("button", { name: "Cancel all remaining" }).click();
  await expect(page.getByText("You have no sessions booked.")).toBeVisible();
  await fitsPhone(page);
  expect(popups).toBe(0);
});
