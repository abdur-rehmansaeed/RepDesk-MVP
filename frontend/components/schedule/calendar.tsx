"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { CancelDialog, ChangeCoachDialog, Changes, ReplacementButton, replacementOf, RescheduleDialog } from "@/components/schedule/changes";
import { ActionButton, Badge, Button, Dialog, Empty, Loaded, Section, type Tone } from "@/components/ui";
import { api } from "@/lib/api";
import { addDays, day, dayTime, time, today, weekday } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Session } from "@/lib/types";

const dateOf = (value: string) => new Date(value).toLocaleDateString("en-CA", { timeZone: "Asia/Karachi" });

function mondayOf(date: string) {
  const weekday = new Date(`${date}T00:00:00Z`).getUTCDay() || 7;
  return addDays(date, 1 - weekday);
}

const hasEnded = (session: Session) => session.status !== "cancelled" && new Date(session.ends_at) <= new Date();

/** What a session's label says. A coming one has none. */
function statusOf(session: Session): [Tone, string] | undefined {
  if (session.status === "cancelled") return ["bad", "Cancelled"];
  if (session.conducted_at) return ["good", "Conducted"];
  if (session.missed_at) return ["warn", "Missed"];
  if (hasEnded(session)) return ["quiet", "Ended"];
}

type Show = { session: Session; showCoach?: boolean; showDate?: boolean; onChange: () => void };

/**
 * One session. "full" shows everything with all its actions. "short" shows what waits for an answer, and "cell" only
 * time, person and status: both open the rest in a dialog.
 */
export function SessionItem({ session, showCoach = false, showDate = false, large = false, view = "full", onChange }: Show & { large?: boolean; view?: "full" | "short" | "cell" }) {
  const gym = useGymPath();
  const { role } = useMe();
  const isMember = role === "member";
  const [dialog, setDialog] = useState<"details" | "reschedule" | "cancel" | "coach">();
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
  const unmarked = hasEnded(session) && !session.conducted_at && !session.missed_at;
  const replacement = replacementOf(session);
  const marked = session.conducted_at ?? session.missed_at ?? session.cancelled_at;
  const status = statusOf(session);
  const badge = status && <Badge tone={status[0]}>{status[1]}</Badge>;
  const waiting = session.changes.some((change) => change.status === "waiting");
  const person = isMember ? session.coach_name : session.member_name;

  const facts = (
    <>
      {replacement === "owed" && <p className="font-medium text-amber-900">Replacement owed until {day(session.replacement_until)}</p>}
      {replacement === "lost" && <p className="text-muted">Replacement lost</p>}
      {session.moved_to && (
        <p className="text-muted">
          {session.status === "cancelled" ? "Replaced on" : "Moved to"} {day(session.moved_to)}, {time(session.moved_to)}
        </p>
      )}
      {session.replaces && <p className="text-muted">Replaces the session of {day(session.replaces)}</p>}
    </>
  );
  const changes = <Changes session={session} onChange={onChange} />;
  // In the short list the other actions are one tap away, in the details.
  const actionsFor = (shown: "full" | "short") => (
    <div className="flex flex-wrap items-start gap-x-5 gap-y-2 empty:hidden">
      {unmarked && role === "coach" && (
        <>
          <ActionButton action={mark("conducted")}>Mark as conducted</ActionButton>
          <ActionButton action={mark("missed")}>Mark as missed</ActionButton>
        </>
      )}
      <ReplacementButton session={session} onClick={() => setDialog("reschedule")} />
      {open && shown === "full" && (
        <>
          <Button look="plain" onClick={() => setDialog("cancel")}>
            Cancel session
          </Button>
          {role === "owner" && (
            <Button look="plain" onClick={() => setDialog("coach")}>
              Change coach
            </Button>
          )}
        </>
      )}
      {shown === "short" && (
        <Button look="plain" onClick={() => setDialog("details")}>
          Details
        </Button>
      )}
    </div>
  );
  const kind = (
    <p className="text-sm text-muted">
      {showCoach && !isMember && `${session.coach_name} · `}
      {session.assignment_id ? "Daily slot" : "Personal training"}
    </p>
  );
  const hours = `${time(session.starts_at)} – ${time(session.ends_at)}`;

  const dialogs = (
    <>
      {dialog === "details" && (
        <Dialog title={person} onClose={close}>
          <div className="flex flex-col gap-3">
            <div>
              <p className="font-semibold tabular-nums">
                {day(session.starts_at)}, {hours}
              </p>
              {kind}
            </div>
            {status && (
              <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
                {badge} {marked && dayTime(marked)}
              </p>
            )}
            <div className="text-sm empty:hidden">{facts}</div>
            <div className="text-sm empty:hidden">{changes}</div>
            {actionsFor("full")}
          </div>
        </Dialog>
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
    </>
  );

  if (view === "cell") {
    return (
      <li>
        <button
          type="button"
          aria-haspopup="dialog"
          onClick={() => setDialog("details")}
          className="flex min-h-11 w-full items-center gap-3 rounded-md py-2 text-left hover:bg-ink/5 lg:flex-col lg:items-start lg:gap-0.5 lg:px-1.5"
        >
          <span className="w-18 shrink-0 font-semibold whitespace-nowrap tabular-nums lg:w-auto">{time(session.starts_at)}</span>
          <span className="min-w-0 flex-1 break-words lg:w-full lg:text-sm">{person}</span>
          <span className="flex shrink-0 flex-wrap gap-1 empty:hidden max-lg:justify-end lg:shrink">
            {replacement === "owed" ? <Badge tone="warn">Owed</Badge> : badge}
            {waiting && <Badge tone="warn">New time?</Badge>}
          </span>
        </button>
        {dialogs}
      </li>
    );
  }

  if (view === "short") {
    return (
      <li className="flex flex-col gap-x-8 gap-y-1 py-3 md:flex-row md:items-start md:justify-between">
        <div className="min-w-0">
          <p className="font-semibold tabular-nums">
            {day(session.starts_at)}, {hours}
          </p>
          <p className="break-words">
            {person}
            {showCoach && !isMember && <span className="text-muted"> with {session.coach_name}</span>}
          </p>
          <div className="text-sm empty:hidden">{facts}</div>
          <div className="text-sm empty:hidden">{changes}</div>
        </div>
        <div className="shrink-0">{actionsFor("short")}</div>
        {dialogs}
      </li>
    );
  }

  const tint = session.conducted_at ? "bg-emerald-50" : session.missed_at ? "bg-amber-50" : "";
  return (
    <li className={`flex flex-col gap-2 py-3 ${tint ? `${tint} -mx-2 px-2` : ""}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          {showDate && <p className={large ? "font-head text-[1.75rem] leading-tight font-semibold" : "font-semibold"}>{day(session.starts_at)}</p>}
          <p className={`font-semibold tabular-nums ${large ? "font-head text-xl" : ""}`}>{hours}</p>
          <p className="break-words">{person}</p>
          {kind}
        </div>
        <div className="shrink-0 text-right">
          {badge}
          {marked && <p className="mt-0.5 text-sm text-muted">{dayTime(marked)}</p>}
        </div>
      </div>
      <div className="text-sm empty:hidden">{facts}</div>
      <div className="text-sm empty:hidden">{changes}</div>
      {actionsFor("full")}
      {dialogs}
    </li>
  );
}

/** Sessions one below the other, with thin lines between them. Long lists open on request. */
export function SessionList({ list, first, ...rest }: { list: Session[]; first?: number } & Omit<Show, "session"> & { view?: "full" | "short" }) {
  const [all, setAll] = useState(false);
  const shown = first && !all ? list.slice(0, first) : list;
  return (
    <>
      <ul className="divide-y divide-line border-y border-line">
        {shown.map((session) => (
          <SessionItem key={session.id} session={session} {...rest} />
        ))}
      </ul>
      {shown.length < list.length && (
        <Button look="plain" onClick={() => setAll(true)}>
          Show all {list.length}
        </Button>
      )}
    </>
  );
}

/** Requests waiting for an answer and replacements still owed, whatever week they are in. */
export function OpenSessions({ list, showCoach, onChange }: { list?: Session[]; showCoach?: boolean; onChange: () => void }) {
  if (!list?.length) return null;
  const waits = (session: Session) => session.changes.some((change) => change.status === "waiting");
  const waitingFirst = [...list.filter(waits), ...list.filter((session) => !waits(session))];
  return (
    <Section title="Requests and owed replacements" note={String(list.length)}>
      <SessionList list={waitingFirst} first={3} view="short" showCoach={showCoach} showDate onChange={onChange} />
    </Section>
  );
}

/** A week in columns on wide screens and as a list on phones, or one day. */
export function Calendar({ coachId, version, start: opensOn = "week" }: { coachId?: string; version?: number; start?: "day" | "week" }) {
  const params = useSearchParams();
  const gym = useGymPath();
  const [view, setView] = useState<"day" | "week">(() => (params.get("view") === "day" ? "day" : opensOn));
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
    <div className="flex flex-col gap-8">
      <OpenSessions list={waiting.data?.filter((session) => !coachId || session.coach_id === coachId)} showCoach={!coachId} onChange={refresh} />
      <div className="flex flex-col gap-4">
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
          <Button look="plain" className="ml-2" onClick={() => setView(view === "week" ? "day" : "week")}>
            {view === "week" ? "Show one day" : "Show the week"}
          </Button>
        </div>
        <Loaded from={sessions}>
          {(list) => (
            <div className={view === "week" ? "grid gap-x-2 gap-y-4 lg:grid-cols-7" : ""}>
              {days.map((current) => {
                const mine = list.filter((session) => dateOf(session.starts_at) === current);
                // On a phone, empty days of a week only cost scrolling.
                const hide = view === "week" && mine.length === 0 && current !== today();
                return (
                  <section key={current} className={`min-w-0 ${hide ? "max-lg:hidden" : ""}`}>
                    <h3 className={`border-b pb-1.5 text-sm ${view === "week" ? "lg:px-1.5" : ""} ${current === today() ? "border-ink font-semibold" : "border-line font-medium text-muted"}`}>
                      {weekday(current)}
                      {current === today() && <span className="font-sans font-normal"> · Today</span>}
                    </h3>
                    {mine.length > 0 && (
                      <ul className="divide-y divide-line">
                        {mine.map((session) => (
                          <SessionItem key={session.id} session={session} showCoach={!coachId} view={view === "week" ? "cell" : "full"} onChange={refresh} />
                        ))}
                      </ul>
                    )}
                    {mine.length === 0 && <p className={`py-3 text-sm text-muted ${view === "week" ? "lg:px-1.5" : ""}`}>No sessions</p>}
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
    </div>
  );
}
