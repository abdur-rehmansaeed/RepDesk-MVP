import type { GymAnalytics, HourOfWeek } from "./types";

export const DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

/** 0 is "12 am" and 18 is "6 pm". */
export const hourName = (hour: number) => `${hour % 12 || 12} ${hour < 12 ? "am" : "pm"}`;

const total = (cells: HourOfWeek[]) => cells.reduce((sum, cell) => sum + cell.check_ins, 0);

/**
 * The hours worth showing: when the gym is open, and any other hour in which someone came.
 * A gym without opening hours gets the hours between its first and its last visit.
 */
export function shownHours(cells: HourOfWeek[]): number[] {
  const used = cells.filter((cell) => cell.is_open || cell.check_ins || cell.sessions || (cell.is_open === null && cell.coaches)).map((cell) => cell.hour);
  if (used.length === 0) return [];
  const [first, last] = [Math.min(...used), Math.max(...used)];
  return Array.from({ length: last - first + 1 }, (_, index) => first + index);
}

/** Check-ins in each hour of the day, over all the days chosen. Closed hours are left out of the comparison. */
export function byHour(cells: HourOfWeek[]) {
  return shownHours(cells).map((hour) => {
    const same = cells.filter((cell) => cell.hour === hour);
    return { hour, value: total(same), counts: total(same) > 0 || same.some((cell) => cell.is_open !== false) };
  });
}

/** Check-ins on an average Monday, Tuesday and so on. A period can hold five Mondays and four Tuesdays. */
export function byDay(data: Pick<GymAnalytics, "hours" | "weekdays">) {
  return data.weekdays.map(({ weekday, days_recorded }) => {
    const same = data.hours.filter((cell) => cell.weekday === weekday);
    const open = total(same) > 0 || same.some((cell) => cell.is_open !== false);
    return { weekday, value: days_recorded ? total(same) / days_recorded : 0, counts: open && days_recorded > 0 };
  });
}

/** The names of the busiest and the quietest ones. Several can share a place. */
export function extremes<T extends { value: number; counts: boolean }>(items: T[], name: (item: T) => string): { busiest: string; quietest: string } | null {
  const counted = items.filter((item) => item.counts);
  if (!counted.some((item) => item.value > 0)) return null;
  const values = counted.map((item) => item.value);
  const named = (value: number) => {
    const [first, ...more] = counted.filter((item) => item.value === value).map(name);
    return more.length > 1 ? `${first} and ${more.length} more` : [first, ...more].join(" and ");
  };
  return { busiest: named(Math.max(...values)), quietest: named(Math.min(...values)) };
}

/** 7.5 stays "7.5" and 3.04 becomes "3". */
export const average = (value: number) => (Math.round(value * 10) / 10).toLocaleString("en-PK");

/** 90 minutes are "1.5 h". */
export const inHours = (minutes: number) => `${average(minutes / 60)} h`;
