const TIME_ZONE = "Asia/Karachi";

export const rupees = (amount: number) => `Rs ${amount.toLocaleString("en-PK")}`;

/** "2026-12-23" or a full timestamp, shown as "23 Dec 2026" in Pakistan time. */
export function day(value: string | null | undefined): string {
  if (!value) return "–";
  const plain = value.length === 10;
  return new Date(plain ? `${value}T00:00:00Z` : value).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: plain ? "UTC" : TIME_ZONE,
  });
}

/** "2026-12-30" shown as "Wednesday, 30 December 2026". */
export const longDay = (value: string) =>
  new Date(`${value}T00:00:00Z`).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).replace(/^(\w+) /, "$1, ");

/** The next round number at or above this one, for the top of a chart: 37,200 gives 40,000. */
export function roundUp(value: number): number {
  const unit = 10 ** Math.floor(Math.log10(value));
  return [1, 2, 4, 5, 6, 8, 10].map((n) => n * unit).find((n) => n >= value)!;
}

export function weekday(value: string): string {
  return new Date(`${value}T00:00:00Z`).toLocaleDateString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
}

export function time(value: string): string {
  return new Date(value).toLocaleTimeString("en-GB", {
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
    timeZone: TIME_ZONE,
  });
}

/** "17:00:00" shown as "5:00 pm". */
export function clock(value: string): string {
  const [hour, minute] = value.split(":").map(Number);
  return `${hour % 12 || 12}:${String(minute).padStart(2, "0")} ${hour < 12 ? "am" : "pm"}`;
}

export const dayTime = (value: string | null | undefined) =>
  value ? `${day(value)}, ${time(value)}` : "–";

/** Today in Pakistan, as "2026-12-23". */
export const today = () => new Date().toLocaleDateString("en-CA", { timeZone: TIME_ZONE });

export function addDays(value: string, days: number): string {
  const date = new Date(`${value}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** "+923001234567" shown as "0300 1234567". */
export const phone = (value: string | null | undefined) =>
  value ? value.replace(/^\+92(\d{3})(\d{7})$/, "0$1 $2") : "–";

/** "1 month" or "10 days". */
export const planLength = (plan: { duration_value: number; duration_unit: string }) =>
  `${plan.duration_value} ${plan.duration_unit}${plan.duration_value === 1 ? "" : "s"}`;

/** The same day next month, or that month's last day. */
export function monthAfter(value: string): string {
  const [year, month, date] = value.split("-").map(Number);
  const last = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  return new Date(Date.UTC(year, month, Math.min(date, last))).toISOString().slice(0, 10);
}

/** "Ali Raza Khan" as "AK": the first and last word. */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/);
  return [words[0], ...(words.length > 1 ? [words.at(-1)!] : [])].map((word) => [...word][0] ?? "").join("").toUpperCase();
}

/** "GREEN" or "approved" from another service, shown as "Green" and "Approved". */
export const capital = (value: string) => value[0].toUpperCase() + value.slice(1).toLowerCase();
