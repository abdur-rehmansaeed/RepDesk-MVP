import { expect, test } from "vitest";

import { average, byDay, byHour, extremes, hourName, inHours, shownHours } from "./analytics";
import type { HourOfWeek } from "./types";

/** A whole week of empty hours, with these ones filled in. */
function week(filled: Partial<HourOfWeek>[], is_open: (weekday: number, hour: number) => boolean | null = () => null): HourOfWeek[] {
  return Array.from({ length: 7 * 24 }, (_, index) => {
    const [weekday, hour] = [Math.floor(index / 24) + 1, index % 24];
    const extra = filled.find((cell) => cell.weekday === weekday && cell.hour === hour);
    return { weekday, hour, is_open: is_open(weekday, hour), check_ins: 0, sessions: 0, coaches: 0, ...extra };
  });
}

const weekdays = (recorded: number[]) => recorded.map((days, index) => ({ weekday: index + 1, days, days_recorded: days }));
const hourOf = (item: { hour: number }) => hourName(item.hour);
const dayOf = (item: { weekday: number }) => String(item.weekday);

test("hours and amounts read well", () => {
  expect([0, 9, 12, 18].map(hourName)).toEqual(["12 am", "9 am", "12 pm", "6 pm"]);
  expect([average(7.5), average(3.04), inHours(90)]).toEqual(["7.5", "3", "1.5 h"]);
});

test("without opening hours, the hours run from the first to the last visit", () => {
  const cells = week([
    { weekday: 1, hour: 7, check_ins: 3 },
    { weekday: 2, hour: 10, check_ins: 1 },
  ]);
  expect(shownHours(cells)).toEqual([7, 8, 9, 10]);
  expect(extremes(byHour(cells), hourOf)).toEqual({ busiest: "7 am", quietest: "8 am and 9 am" });
});

test("an empty hour counts as quiet only while the gym is open", () => {
  const open = (weekday: number, hour: number) => weekday < 7 && ((hour >= 6 && hour < 9) || (hour >= 17 && hour < 19));
  const cells = week(
    [
      { weekday: 1, hour: 6, check_ins: 2 },
      { weekday: 1, hour: 7, check_ins: 5 },
      { weekday: 3, hour: 17, check_ins: 4 },
      { weekday: 3, hour: 18, check_ins: 4 },
    ],
    open,
  );
  // 9 am to 5 pm is closed, and 8 am is open with nobody in it.
  expect(extremes(byHour(cells), hourOf)).toEqual({ busiest: "7 am", quietest: "8 am" });
  // Sunday is closed, so it is not the quietest day.
  const days = byDay({ hours: cells, weekdays: weekdays([1, 1, 1, 1, 1, 1, 1]) });
  expect(days[6].counts).toBe(false);
  expect(extremes(days, dayOf)).toEqual({ busiest: "3", quietest: "2 and 3 more" });
});

test("days are compared by their average, and only since check-ins began", () => {
  const cells = week([
    { weekday: 1, hour: 7, check_ins: 10 },
    { weekday: 2, hour: 7, check_ins: 9 },
    { weekday: 3, hour: 7, check_ins: 4 },
  ]);
  const days = byDay({ hours: cells, weekdays: weekdays([5, 3, 4, 0, 0, 0, 0]) });
  expect(days.slice(0, 3).map((item) => item.value)).toEqual([2, 3, 1]);
  expect(extremes(days, dayOf)).toEqual({ busiest: "2", quietest: "3" });
});

test("with no check-ins nothing is called busy or quiet", () => {
  expect(extremes(byHour(week([])), hourOf)).toBeNull();
  expect(extremes(byDay({ hours: week([]), weekdays: weekdays([1, 1, 1, 1, 1, 1, 1]) }), dayOf)).toBeNull();
});
