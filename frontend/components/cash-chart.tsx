"use client";

import { BarChart } from "@/components/bar-chart";
import { Section } from "@/components/ui";
import { day, rupees } from "@/lib/format";
import type { DayCash } from "@/lib/types";

/** Cash for each day, or for each week or month if "by" says so. The dates are then the first days of them. */
export function CashChart({ days, title = "Cash collected, last 14 days", by = "day" }: { days: DayCash[]; title?: string; by?: "day" | "week" | "month" }) {
  const total = days.reduce((sum, entry) => sum + entry.amount, 0);
  return (
    <Section title={title}>
      <BarChart
        all={{ name: "Total", value: rupees(total) }}
        show={rupees}
        empty="No cash on these days."
        bars={days.map((entry) => {
          const [date, month, year] = day(entry.day).split(" ");
          if (by === "month") return { key: entry.day, name: `${month} ${year}`, short: month, group: year, value: entry.amount };
          return { key: entry.day, name: by === "week" ? `Week from ${day(entry.day)}` : day(entry.day), short: date, group: month, value: entry.amount };
        })}
      />
    </Section>
  );
}
