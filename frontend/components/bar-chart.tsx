"use client";

import { useState } from "react";

import { roundUp } from "@/lib/format";

/** "Short" goes under the bar, and "group", such as the month, below it where it changes. */
export type Bar = { key: string; name: string; short: string; group?: string; value: number };

/** One bar for each entry. Pointing at a bar, tapping it or moving to it with the keyboard shows its value above. */
export function BarChart({ bars, all, show, empty }: { bars: Bar[]; all: { name: string; value: string }; show: (value: number) => string; empty: string }) {
  const [picked, setPicked] = useState<string>();
  const bar = bars.find((entry) => entry.key === picked);
  const highest = Math.max(0, ...bars.map((entry) => entry.value));
  const top = highest && roundUp(highest);
  // A phone has room for about 14 labels.
  const step = Math.ceil(bars.length / 14);
  return (
    <div>
      <p className="text-sm text-muted">
        {bar ? bar.name : all.name}: <span className="font-semibold text-ink tabular-nums">{bar ? show(bar.value) : all.value}</span>
      </p>
      {highest === 0 ? (
        <p className="py-10 text-center text-sm text-muted">{empty}</p>
      ) : (
        <div className="mt-3">
          <p className="border-b border-dashed border-line pb-1 text-xs text-muted tabular-nums">{show(top)}</p>
          <ul className="flex h-44 border-b border-field" onMouseLeave={() => setPicked(undefined)}>
            {bars.map((entry) => (
              <li key={entry.key} className="min-w-0 flex-1">
                <button
                  type="button"
                  aria-label={`${entry.name}: ${show(entry.value)}`}
                  onMouseEnter={() => setPicked(entry.key)}
                  onFocus={() => setPicked(entry.key)}
                  onBlur={() => setPicked(undefined)}
                  onClick={() => setPicked(entry.key)}
                  className={`flex size-full items-end justify-center px-px sm:px-[2px] ${picked === entry.key ? "bg-ink/5" : ""}`}
                >
                  {entry.value > 0 && (
                    <span
                      className="w-full max-w-6 rounded-t border border-b-0 border-accent-line bg-accent"
                      style={{ height: `max(3px, ${(entry.value / top) * 100}%)` }}
                    />
                  )}
                </button>
              </li>
            ))}
          </ul>
          <ul aria-hidden="true" className="flex pt-1 text-xs text-muted tabular-nums">
            {bars.map((entry, index) => (
              <li key={entry.key} className="flex min-w-0 flex-1 justify-center">
                {index % step === 0 && (
                  <span className="text-center whitespace-nowrap">
                    {entry.short}
                    {entry.group && entry.group !== bars[index - step]?.group && <span className="block">{entry.group}</span>}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/** Names with a value and a bar beside each other, for things without an order in time. "Quiet" is not one of the types. */
export function Shares({ items }: { items: { name: string; value: string; share: number; note?: string; quiet?: boolean }[] }) {
  return (
    <ul className="flex flex-col gap-4">
      {items.map((item, index) => (
        <li key={`${index} ${item.name}`}>
          <p className="flex items-baseline justify-between gap-3">
            <span className="min-w-0 font-semibold break-words">{item.name}</span>
            <span className="shrink-0 text-right tabular-nums">{item.value}</span>
          </p>
          <span aria-hidden="true" className="mt-1.5 block h-2.5 overflow-hidden rounded bg-ink/10">
            <span
              className={`block h-full rounded border ${item.quiet ? "border-field bg-field" : "border-accent-line bg-accent"} ${item.share > 0 ? "" : "hidden"}`}
              style={{ width: `max(4px, ${Math.min(100, item.share * 100)}%)` }}
            />
          </span>
          {item.note && <p className="mt-1 text-sm text-muted">{item.note}</p>}
        </li>
      ))}
    </ul>
  );
}
