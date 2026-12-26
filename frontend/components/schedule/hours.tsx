"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { WEEKDAYS } from "@/components/schedule/booking";
import { SessionItem } from "@/components/schedule/calendar";
import { ActionButton, Button, Section, Dialog, Empty, Field, Form, Loaded, Notice, Row, Rows } from "@/components/ui";
import { api } from "@/lib/api";
import { addDays, clock, dayTime, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { CoachWeek, Session, WorkingHours } from "@/lib/types";

function Week({ path, saved }: { path: string; saved: WorkingHours[] }) {
  const [hours, setHours] = useState(saved);
  const [done, setDone] = useState(false);
  const change = (index: number, part: Partial<WorkingHours>) => {
    setDone(false);
    setHours(hours.map((block, n) => (n === index ? { ...block, ...part } : block)));
  };
  return (
    <Form
      submit="Save hours"
      onSave={async () => {
        await api(path, { method: "PUT", body: { hours } });
        setDone(true);
      }}
    >
      <ul className="divide-y divide-line border-y border-line">
        {WEEKDAYS.map((name, index) => (
          <li key={name} className="flex flex-col gap-x-4 gap-y-1 py-2 sm:flex-row">
            <span className="w-10 shrink-0 text-sm font-semibold sm:pt-3">{name}</span>
            <div className="flex min-w-0 flex-1 flex-col gap-2">
              {hours.map(
                (block, n) =>
                  block.weekday === index + 1 && (
                    <div key={n} className="flex items-center gap-1.5">
                      {(["start_time", "end_time"] as const).map((part) => (
                        <input
                          key={part}
                          type="time"
                          aria-label={`${name} ${part === "start_time" ? "from" : "to"}`}
                          value={block[part].slice(0, 5)}
                          onChange={(event) => change(n, { [part]: event.target.value })}
                          required
                          className="min-h-11 w-full min-w-0 rounded-md border border-field bg-white px-2 text-base"
                        />
                      ))}
                      <Button look="plain" className="px-3!" aria-label={`Remove ${name}`} onClick={() => setHours(hours.filter((_, other) => other !== n))}>
                        ×
                      </Button>
                    </div>
                  ),
              )}
              <Button
                look="plain"
                className="self-start"
                aria-label={`Add hours on ${name}`}
                onClick={() => setHours([...hours, { weekday: index + 1, start_time: "09:00", end_time: "17:00" }])}
              >
                + Add hours
              </Button>
            </div>
          </li>
        ))}
      </ul>
      {done && <Notice tone="good">Hours saved. Sessions already booked did not change.</Notice>}
    </Form>
  );
}

/** For everyone but the coach. */
function WeekText({ hours }: { hours: WorkingHours[] }) {
  return (
    <>
      <ul className="divide-y divide-line border-y border-line">
        {WEEKDAYS.map((name, index) => {
          const blocks = hours.filter((block) => block.weekday === index + 1);
          return (
            <li key={name} className="flex gap-3 py-2.5">
              <span className="w-10 shrink-0 font-semibold">{name}</span>
              <span className={blocks.length ? "" : "text-muted"}>
                {blocks.map((block) => `${clock(block.start_time)} to ${clock(block.end_time)}`).join(", ") || "No hours"}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="mt-3 text-sm text-muted">
        {hours.length === 0 && "This coach cannot be booked until they set their hours. "}
        Only the coach can change these hours, after signing in.
      </p>
    </>
  );
}

/** Weekly hours and days off of one coach. */
export function CoachHours({ coachId }: { coachId: string }) {
  const path = `${useGymPath()}/coaches/${coachId}`;
  const week = useApi<CoachWeek>(`${path}/week`);
  const [adding, setAdding] = useState(false);
  const [clashes, setClashes] = useState<Session[]>();
  return (
    <Loaded from={week}>
      {(data) => (
        <div className="grid items-start gap-x-12 gap-y-8 lg:grid-cols-2">
          <Section title="Working hours">
            {data.can_edit ? <Week path={`${path}/week`} saved={data.hours} /> : <WeekText hours={data.hours} />}
          </Section>
          <Section title="Days off" actions={<Button look="secondary" onClick={() => setAdding(true)}>
                Add time off
              </Button>}>
            {data.time_off.length === 0 ? (
              <Empty>No days off are planned.</Empty>
            ) : (
              <Rows>
                {data.time_off.map((off) => (
                  <Row key={off.id} title={`${dayTime(off.starts_at)} to ${dayTime(off.ends_at)}`} note={off.reason}>
                    <ActionButton
                      look="plain"
                      action={async () => {
                        await api(`${path}/time-off/${off.id}`, { method: "DELETE" });
                        week.reload();
                      }}
                    >
                      Remove day off
                    </ActionButton>
                  </Row>
                ))}
              </Rows>
            )}
          </Section>
          {adding && (
            <Dialog title="Add time off" onClose={() => setAdding(false)}>
              <Form
                submit="Save time off"
                onCancel={() => setAdding(false)}
                onSave={async (values) => {
                  const body = {
                    starts_at: `${values.first}T00:00:00+05:00`,
                    ends_at: `${addDays(values.last, 1)}T00:00:00+05:00`,
                    reason: values.reason || null,
                  };
                  const hit = await api<Session[]>(`${path}/time-off`, { body });
                  setAdding(false);
                  week.reload();
                  if (hit.length) setClashes(hit);
                }}
              >
                <div className="grid grid-cols-2 gap-3">
                  <Field label="First day off" name="first" type="date" min={today()} defaultValue={today()} required />
                  <Field label="Last day off" name="last" type="date" min={today()} defaultValue={today()} required />
                </div>
                <Field label="Reason (optional)" name="reason" minLength={3} />
              </Form>
            </Dialog>
          )}
          {clashes && (
            <Dialog title="Sessions on these days" onClose={() => setClashes(undefined)}>
              <p className="mb-3 text-sm text-muted">The time off is saved. These sessions are still booked: reschedule or cancel each one.</p>
              <ul className="divide-y divide-line border-y border-line">
                {clashes.map((session) => (
                  <SessionItem
                    key={session.id}
                    session={session}
                    showDate
                    onChange={() => setClashes(clashes.length > 1 ? clashes.filter((other) => other.id !== session.id) : undefined)}
                  />
                ))}
              </ul>
            </Dialog>
          )}
        </div>
      )}
    </Loaded>
  );
}
