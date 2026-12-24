import { expect, test } from "vitest";

import { addDays, clock, day, monthAfter, phone, rupees, time } from "./format";

test("money, phones and times read the way a gym writes them", () => {
  expect(rupees(12500)).toBe("Rs 12,500");
  expect(phone("+923001234567")).toBe("0300 1234567");
  expect(clock("00:05:00")).toBe("12:05 am");
  expect(clock("17:30")).toBe("5:30 pm");
});

test("dates use Pakistan time", () => {
  expect(day("2026-12-31")).toBe("31 Dec 2026");
  // 8 pm in London on the 31st is already the 1st in Karachi.
  expect(day("2026-12-31T20:00:00Z")).toBe("1 Jan 2027");
  expect(time("2026-12-31T19:00:00Z")).toBe("12:00 am");
  expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
});

test("one month later never skips a month", () => {
  expect(monthAfter("2027-01-15")).toBe("2027-02-15");
  expect(monthAfter("2027-01-31")).toBe("2027-02-28");
  expect(monthAfter("2026-12-10")).toBe("2027-01-10");
});
