import { expect, test } from "vitest";

import { homeFor, mayOpen, type Me } from "./session";

const me: Me = {
  user_id: "1",
  full_name: "Demo",
  email: null,
  phone: null,
  contact_phone: null,
  is_superadmin: false,
  must_change_password: false,
  role: "owner",
  gym_name: "Iron House",
  gym_slug: "iron-house",
  needs_mfa: false,
};

test("each role lands on its own screen", () => {
  expect(homeFor(me)).toBe("/iron-house/dashboard");
  expect(homeFor({ ...me, role: "staff" })).toBe("/iron-house/dashboard");
  expect(homeFor({ ...me, role: "coach" })).toBe("/iron-house/coach/schedule");
  expect(homeFor({ ...me, role: "member" })).toBe("/iron-house/me");
  expect(homeFor({ ...me, role: null, is_superadmin: true })).toBe("/admin");
});

test("codes and temporary passwords come before everything else", () => {
  expect(homeFor({ ...me, must_change_password: true })).toBe("/change-password");
  expect(homeFor({ ...me, role: null, is_superadmin: true, needs_mfa: true })).toBe("/login/code");
});

test("roles cannot open each other's screens", () => {
  expect(mayOpen("owner", "settings")).toBe(true);
  expect(mayOpen("staff", "settings")).toBe(false);
  expect(mayOpen("staff", "members/123")).toBe(true);
  expect(mayOpen("staff", "check-in")).toBe(true);
  expect(mayOpen("coach", "check-in")).toBe(false);
  expect(mayOpen("owner", "analytics")).toBe(true);
  expect(mayOpen("staff", "analytics")).toBe(false);
  expect(mayOpen("staff", "membersonly")).toBe(false);
  expect(mayOpen("coach", "schedule")).toBe(false);
  expect(mayOpen("coach", "coach/schedule")).toBe(true);
  expect(mayOpen("member", "members")).toBe(false);
  expect(mayOpen("member", "account")).toBe(true);
});
