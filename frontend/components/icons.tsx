/** Menu icons, drawn on a 24 by 24 grid. Always shown beside a label. */
const PATHS = {
  dashboard: "M4 11.5 12 5l8 6.5M6 10v9h12v-9M10 19v-5h4v5",
  members: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM2.5 20c0-3.5 2.7-6 6.5-6s6.5 2.5 6.5 6M16 4.3a3.5 3.5 0 0 1 0 6.4M18 14.4c2.2.8 3.5 2.9 3.5 5.6",
  "check-in": "M10.5 4H19v16h-8.5M3.5 12H14M10.5 8.5 14 12l-3.5 3.5",
  fees: "M3 6.5h18v11H3zM12 14.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM6.5 12h.01M17.5 12h.01",
  schedule: "M4 6h16v14H4zM4 10.5h16M8.5 3.5V8M15.5 3.5V8",
  messages: "M4 5h16v11.5H11L6.5 20v-3.5H4zM8 9.3h8M8 12.5h5",
  assistant: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM9.5 9.7A2.5 2.5 0 1 1 13 12c-.7.3-1 .8-1 1.7M12 16.8h.01",
  settings: "M4 7h9M17 7h3M4 17h3M11 17h9M15 9.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4ZM9 19.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4Z",
  me: "M3 5.5h18v13H3zM8.5 12a1.8 1.8 0 1 0 0-3.6 1.8 1.8 0 0 0 0 3.6ZM5.7 15.5c.4-1.4 1.4-2.1 2.8-2.1s2.4.7 2.8 2.1M14.5 10h3.5M14.5 14h3.5",
  book: "M8 12h8M5.5 7v10M8 5.5v13M16 5.5v13M18.5 7v10M3 10v4M21 10v4",
  gyms: "M4 20V5h10v15M14 10h6v10M2.5 20h19M7.5 9h3M7.5 13h3M17 14h.01",
  analytics: "M4 20h16M7 16.5V11M12 16.5V5M17 16.5V8.5",
  more: "M5.5 12h.01M12 12h.01M18.5 12h.01",
  sun: "M12 16.5a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9ZM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4",
  moon: "M20 14.2A8.2 8.2 0 0 1 9.8 4a8.2 8.2 0 1 0 10.2 10.2Z",
  account: "M12 11.5a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.5 20.5c0-4 3-6.5 7.5-6.5s7.5 2.5 7.5 6.5",
};

export type IconName = keyof typeof PATHS;

/** The icon of a page, by the last part of its address. "My schedule" shares the schedule's. */
export const iconOf = (href: string): IconName => {
  const name = href.split("/").at(-1)!;
  return name in PATHS ? (name as IconName) : "assistant"; // a member's assistant is at /chat
};

export function Icon({ name, className = "" }: { name: IconName; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={`size-5 shrink-0 ${className}`} fill="none" stroke="currentColor" strokeWidth={name === "more" ? 3 : 1.7} strokeLinecap="round" strokeLinejoin="round">
      <path d={PATHS[name]} />
    </svg>
  );
}
