"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { CancelDialog, ChangeCoachDialog, Changes, ReplacementButton, replacementOf, RescheduleDialog } from "@/components/schedule/changes";
import { ActionButton, Badge, Button, Card, Empty, Loaded } from "@/components/ui";
import { api } from "@/lib/api";
import { addDays, day, dayTime, time, today, weekday } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Session } from "@/lib/types";

const dateOf = (value: string) => new Date(value).toLocaleDateString("en-CA", { timeZone: "Asia/Karachi" });

function mondayOf(date: string) {
  const weekday = new Date(`${date}T00:00:00Z`).getUTCDay() || 7;
  return addDays(date, 1 - weekday);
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
  const [dialog, setDialog] = useState<"reschedule" | "cancel" | "coach">();
  const close = () => setDialog(undefined);
  const done = () => {
    close();
    onChange();
  };
  const mark = (kind: "conducted" | "missed") => async () => {
    await api(`${gym}/sessions/${session.id}/${kind}`, { method: "POST" });
    onChange();
  };
  const open = session.status === "booked" && new Date(session.starts_at) > new Date();
  const ended = session.status !== "cancelled" && new Date(session.ends_at) <= new Date();
  const unmarked = ended && !session.conducted_at && !session.missed_at;
  const replacement = replacementOf(session);
  const marked = session.conducted_at ?? session.missed_at ?? session.cancelled_at;
  const colour = session.status === "cancelled" ? "border-line bg-page" : session.conducted_at ? "border-emerald-300 bg-emerald-50" : session.missed_at ? "border-amber-300 bg-amber-50" : "border-line bg-white";
  return (
    <li className={`rounded-lg border p-2.5 text-sm ${colour}`}>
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
      {session.missed_at && <Badge tone="warn">Missed</Badge>}
      {session.status === "cancelled" && <Badge tone="bad">Cancelled</Badge>}
      {marked && <p className="text-muted">{dayTime(marked)}</p>}
      {replacement === "owed" && <p className="mt-1 font-medium text-amber-900">Replacement owed until {day(session.replacement_until)}</p>}
      {replacement === "lost" && <p className="mt-1 text-muted">Replacement lost</p>}
      {session.moved_to && (
        <p className="mt-1 text-muted">
          {session.status === "cancelled" ? "Replaced on" : "Moved to"} {day(session.moved_to)}, {time(session.moved_to)}
        </p>
      )}
      {session.replaces && <p className="mt-1 text-muted">Replaces the session of {day(session.replaces)}</p>}
      {unmarked && <Badge>Ended</Badge>}
      {unmarked && role === "coach" && (
        <div className="mt-1 flex flex-wrap gap-1">
          <ActionButton className="px-2! whitespace-normal!" action={mark("conducted")}>
            Mark as conducted
          </ActionButton>
          <ActionButton className="px-2! whitespace-normal!" action={mark("missed")}>
            Mark as missed
          </ActionButton>
        </div>
      )}
      <Changes session={session} onChange={onChange} />
      <ReplacementButton session={session} onClick={() => setDialog("reschedule")} />
      {open && (
        <div className="-mx-2 mt-1 flex flex-wrap">
          <Button look="plain" className="px-2!" onClick={() => setDialog("cancel")}>
            Cancel
          </Button>
          {role === "owner" && (
            <Button look="plain" className="px-2!" onClick={() => setDialog("coach")}>
              Change coach
            </Button>
          )}
        </div>
      )}
      {dialog === "reschedule" && <RescheduleDialog session={session} onClose={close} onDone={done} />}
      {dialog === "cancel" && (
        <CancelDialog path={`${gym}/sessions/${session.id}`} title={`Cancel ${day(session.starts_at)}, ${time(session.starts_at)}`} one onClose={close} onDone={done} />
      )}
      {dialog === "coach" && (
        <ChangeCoachDialog
          member={{ id: session.member_id, name: session.member_name }}
          coach={{ id: session.coach_id, name: session.coach_name }}
          onClose={close}
          onDone={done}
        />
      )}
    </li>
  );
}

/** Requests waiting for an answer and replacements still owed, whatever week they are in. */
export function OpenSessions({ list, showCoach, onChange }: { list?: Session[]; showCoach?: boolean; onChange: () => void }) {
  if (!list?.length) return null;
  return (
    <Card title="Requests and owed replacements">
      <ul className="grid max-h-96 gap-2 overflow-y-auto sm:grid-cols-2 lg:grid-cols-3">
        {list.map((session) => (
          <SessionItem key={session.id} session={session} showCoach={showCoach} showDate onChange={onChange} />
        ))}
      </ul>
    </Card>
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
    `${gym}/sessions?start=${start}&days=${count}&show=history${coachId ? `&coach_id=${coachId}` : ""}${version ? `&v=${version}` : ""}`,
  );
  const waiting = useApi<Session[]>(`${gym}/sessions/open${version ? `?v=${version}` : ""}`);
  const refresh = () => {
    sessions.reload();
    waiting.reload();
  };
  const days = Array.from({ length: count }, (_, n) => addDays(start, n));
  return (
    <div className="flex flex-col gap-3">
      <OpenSessions list={waiting.data?.filter((session) => !coachId || session.coach_id === coachId)} showCoach={!coachId} onChange={refresh} />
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
                      <SessionItem key={session.id} session={session} showCoach={!coachId} onChange={refresh} />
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
