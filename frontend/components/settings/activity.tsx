"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { Button, Section, Loaded, Row, Rows } from "@/components/ui";
import { dayTime, rupees } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Activity as Entry } from "@/lib/types";

/** Entries whose stored name does not read well. */
const NAMES: Record<string, string> = {
  reschedule_requested: "New time requested",
  reschedule_accept: "New time accepted",
  reschedule_decline: "New time declined",
  reschedule_withdraw: "New time request withdrawn",
  own_name_changed: "Changed their own name",
  own_phone_changed: "Changed their own contact number",
  charge_added: "Fee added",
  charge_voided: "Fee voided",
};

const words = (value: string) => {
  if (NAMES[value]) return NAMES[value];
  const text = value.replaceAll("_", " ");
  return text[0].toUpperCase() + text.slice(1);
};

function detail(entry: Entry): string {
  const { amount, reason } = entry.details ?? {};
  return [typeof amount === "number" && rupees(amount), reason].filter(Boolean).join(" · ");
}

export function Activity() {
  const gym = useGymPath();
  const [before, setBefore] = useState<number[]>([]);
  const last = before.at(-1);
  const activity = useApi<Entry[]>(`${gym}/activity${last ? `?before=${last}` : ""}`);
  return (
    <Section title="Activity">
      <p className="mb-3 max-w-2xl text-sm text-muted">Money, access and settings changes, and anything RepDesk support did. Shows the last 24 hours. It cannot be edited.</p>
      <Loaded from={activity}>
        {(entries) => (
          <>
            <Rows>
              {entries.map((entry) => (
                <Row
                  key={entry.id}
                  title={words(entry.action)}
                  note={[entry.actor ?? "Automatic", detail(entry)].filter(Boolean).join(" · ")}
                  end={<span className="text-sm">{dayTime(entry.created_at)}</span>}
                />
              ))}
            </Rows>
            <div className="mt-3 flex gap-2">
              {before.length > 0 && (
                <Button look="secondary" onClick={() => setBefore(before.slice(0, -1))}>
                  Newer
                </Button>
              )}
              {entries.length === 50 && (
                <Button look="secondary" onClick={() => setBefore([...before, entries[49].id])}>
                  Older
                </Button>
              )}
            </div>
          </>
        )}
      </Loaded>
    </Section>
  );
}
