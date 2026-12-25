"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { ActionButton, Badge, Button, Dialog, Empty, Field, Form, Loaded, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { addDays, day, time, today, weekday } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Coach, Session } from "@/lib/types";

const dateOf = (value: string) => new Date(value).toLocaleDateString("en-CA", { timeZone: "Asia/Karachi" });
const timeOf = (value: string) =>
  new Date(value).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Karachi" });

function mondayOf(date: string) {
  const weekday = new Date(`${date}T00:00:00Z`).getUTCDay() || 7;
  return addDays(date, 1 - weekday);
}

export function MoveDialog({ session, onClose, onDone }: { session: Session; onClose: () => void; onDone: () => void }) {
  const gym = useGymPath();
  const isCoach = useMe().role === "coach";
  const coaches = useApi<Coach[]>(`${gym}/coaches`);
  return (
    <Dialog title={`Move ${session.member_name}`} onClose={onClose}>
      <Loaded from={coaches}>
        {(list) => (
          <Form
            submit="Move session"
            onCancel={onClose}
            onSave={async (values) => {
              const body = { coach_id: values.coach_id ?? session.coach_id, starts_at: `${values.date}T${values.time}:00+05:00` };
              await api(`${gym}/sessions/${session.id}/move`, { body });
              onDone();
            }}
          >
            {!isCoach && (
              <Select label="Coach" name="coach_id" defaultValue={session.coach_id}>
                {list
                  .filter((coach) => coach.is_active)
                  .map((coach) => (
                    <option key={coach.id} value={coach.id}>
                      {coach.display_name}
                    </option>
                  ))}
              </Select>
            )}
            <div className="grid grid-cols-2 gap-3">
              <Field label="Date" name="date" type="date" min={today()} defaultValue={dateOf(session.starts_at)} required />
              <Field label="Time" name="time" type="time" defaultValue={timeOf(session.starts_at)} required />
            </div>
          </Form>
        )}
      </Loaded>
    </Dialog>
  );
}

/** One session with its actions. */
export function SessionItem({
  session,
  showCoach = false,
  showDate = false,
  onChange,
}: {
  session: Session;
  showCoach?: boolean;
  showDate?: boolean;
  onChange: () => void;
}) {
  const gym = useGymPath();
  const { role } = useMe();
  const isMember = role === "member";
  const [moving, setMoving] = useState(false);
  const open = session.status === "booked" && new Date(session.starts_at) > new Date();
  const ended = session.status !== "cancelled" && new Date(session.ends_at) <= new Date();
  return (
    <li className={`rounded-lg border p-2.5 text-sm ${session.conducted_at ? "border-emerald-300 bg-emerald-50" : "border-line bg-white"}`}>
      {showDate && <p className="text-muted">{day(session.starts_at)}</p>}
      <p className="font-semibold tabular-nums">
        {time(session.starts_at)} – {time(session.ends_at)}
      </p>
      <p className="break-words">{isMember ? session.coach_name : session.member_name}</p>
      <p className="text-muted">
        {showCoach && !isMember && `${session.coach_name} · `}
        {session.assignment_id ? "Daily slot" : "Personal training"}
      </p>
      {session.conducted_at && <Badge tone="good">Conducted</Badge>}
      {ended && !session.conducted_at && role !== "coach" && <Badge>Ended</Badge>}
      {ended && !session.conducted_at && role === "coach" && (
        <ActionButton
          className="mt-1 px-2! whitespace-normal!"
          action={async () => {
            await api(`${gym}/sessions/${session.id}/conducted`, { method: "POST" });
            onChange();
          }}
        >
          Mark as conducted
        </ActionButton>
      )}
      {open && (
        <div className="-mx-2 mt-1 flex flex-wrap">
          {!isMember && (
            <Button look="plain" className="px-2!" onClick={() => setMoving(true)}>
              Move
            </Button>
          )}
          <ActionButton
            look="plain"
            confirm={`Cancel this session on ${day(session.starts_at)} at ${time(session.starts_at)}?`}
            action={async () => {
              await api(`${gym}/sessions/${session.id}/cancel`, { method: "POST" });
              onChange();
            }}
          >
            Cancel
          </ActionButton>
        </div>
      )}
      {moving && (
        <MoveDialog
          session={session}
          onClose={() => setMoving(false)}
          onDone={() => {
            setMoving(false);
            onChange();
          }}
        />
      )}
    </li>
  );
}

/** A week in columns on wide screens and as a list on phones, or one day. */
export function Calendar({ coachId, version }: { coachId?: string; version?: number }) {
  const params = useSearchParams();
  const gym = useGymPath();
  const [view, setView] = useState<"day" | "week">(() =>
    params.get("view") === "day" ? "day" : "week",
  );
  const [date, setDate] = useState(today());
  const start = view === "week" ? mondayOf(date) : date;
  const count = view === "week" ? 7 : 1;
  const sessions = useApi<Session[]>(
    `${gym}/sessions?start=${start}&days=${count}${coachId ? `&coach_id=${coachId}` : ""}${version ? `&v=${version}` : ""}`,
  );
  const days = Array.from({ length: count }, (_, n) => addDays(start, n));
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button look="secondary" aria-label="Earlier" onClick={() => setDate(addDays(start, -count))}>
          ‹
        </Button>
        <Button look="secondary" onClick={() => setDate(today())}>
          Today
        </Button>
        <Button look="secondary" aria-label="Later" onClick={() => setDate(addDays(start, count))}>
          ›
        </Button>
        <Button look="plain" onClick={() => setView(view === "week" ? "day" : "week")}>
          {view === "week" ? "Show one day" : "Show the week"}
        </Button>
      </div>
      <Loaded from={sessions}>
        {(list) => (
          <div className={`grid gap-3 ${view === "week" ? "lg:grid-cols-7" : ""}`}>
            {days.map((current) => {
              const mine = list.filter((session) => dateOf(session.starts_at) === current);
              // On a phone, empty days of a week only cost scrolling.
              const hide = view === "week" && mine.length === 0 && current !== today();
              return (
                <section key={current} className={`min-w-0 ${hide ? "max-lg:hidden" : ""}`}>
                  <h3 className={`mb-2 text-sm font-semibold ${current === today() ? "text-accent-dark" : "text-muted"}`}>
                    {weekday(current)}
                  </h3>
                  <ul className="flex flex-col gap-2">
                    {mine.map((session) => (
                      <SessionItem key={session.id} session={session} showCoach={!coachId} onChange={sessions.reload} />
                    ))}
                  </ul>
                  {mine.length === 0 && <p className="text-sm text-muted">No sessions</p>}
                </section>
              );
            })}
            {view === "week" && list.length === 0 && (
              <div className="lg:hidden">
                <Empty>Nothing is booked this week.</Empty>
              </div>
            )}
          </div>
        )}
      </Loaded>
    </div>
  );
}
