"use client";

import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { ActionButton, Button, Dialog, ErrorNote, Field, Form, Loaded, Notice, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { day, dayTime, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { CancelPreview, Coach, CoachChange, Session, SessionChange } from "@/lib/types";

const timeOf = (value: string) =>
  new Date(value).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Karachi" });

export const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`;

function NoteField() {
  return <Field label="Note (optional)" name="note" maxLength={100} hint="Seen by the coach, the member and the gym. It cannot be edited later." />;
}

/** A new time for a coming session, or the replacement of a missed or cancelled one. */
export function RescheduleDialog({ session, onClose, onDone }: { session: Session; onClose: () => void; onDone: () => void }) {
  const gym = useGymPath();
  const { role } = useMe();
  const isDesk = role === "owner" || role === "staff";
  const coming = session.status === "booked";
  return (
    <Dialog title={role === "member" ? `Reschedule your session with ${session.coach_name}` : `Reschedule ${session.member_name}'s session`} onClose={onClose}>
      <Form
        submit={isDesk ? "Reschedule session" : "Ask for this time"}
        onSave={async (values) => {
          const body = { starts_at: `${values.date}T${values.time}:00+05:00`, note: values.note || null };
          await api(`${gym}/sessions/${session.id}/reschedule`, { body });
          onDone();
        }}
      >
        <p className="text-sm text-muted">
          Choose a time until {day(session.reschedule_until)}. No fee is added.{" "}
          {isDesk
            ? "It changes at once."
            : `The ${role === "member" ? "coach" : "member"} must accept it first.${coming ? " Until then the old time stands." : ""}`}
          {role === "member" && coming && " You can reschedule each session once."}
          {session.missed_at && " A missed session can be rescheduled once."}
        </p>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Date" name="date" type="date" min={today()} max={session.reschedule_until!} required />
          <Field label="Time" name="time" type="time" defaultValue={timeOf(session.starts_at)} required />
        </div>
        <NoteField />
      </Form>
    </Dialog>
  );
}

/** What happens to the replacements, said before anything is cancelled. */
function Replacements({ found }: { found: CancelPreview }) {
  const { role } = useMe();
  const lost = found.sessions - found.owed;
  if (role === "member") return <p className="text-sm text-muted">No replacement is owed for sessions you cancel yourself.</p>;
  if (lost === 0) {
    return (
      <Notice>
        {found.sessions === 1 ? "A replacement is" : `${found.owed} replacements are`} owed to the member until {day(found.last_day)}.
      </Notice>
    );
  }
  return (
    <Notice tone="warn">
      {found.owed === 0
        ? `The coach has no free time left until ${day(found.last_day)}, so the ${found.sessions === 1 ? "replacement is" : "replacements are"} lost.`
        : `Only ${plural(found.owed, "replacement")} ${found.owed === 1 ? "fits" : "fit"} until ${day(found.last_day)}. The other ${lost} ${lost === 1 ? "is" : "are"} lost.`}
    </Notice>
  );
}

/** Cancels one session, or all remaining ones of a booking. The path is the session's or the booking's. */
export function CancelDialog<T>({ path, title, one, onClose, onDone }: { path: string; title: string; one: boolean; onClose: () => void; onDone: (answer: T) => void }) {
  const preview = useApi<CancelPreview>(`${path}/cancel`);
  return (
    <Dialog title={title} onClose={onClose}>
      <Loaded from={preview}>
        {(found) =>
          found.sessions === 0 && (one || found.stay > 0) ? (
            <ErrorNote>
              It is too late to cancel.{found.stay > 0 && ` Sessions can be cancelled until ${found.cutoff_minutes} minutes before they start.`}
            </ErrorNote>
          ) : (
            <Form
              submit={one ? "Cancel session" : "Cancel all remaining"}
              cancel={one ? "Keep session" : "Keep booking"}
              onCancel={onClose}
              onSave={async (values) => onDone(await api<T>(`${path}/cancel`, { body: { note: values.note || null, owed: found.owed } }))}
            >
              {!one && (
                <p className="text-sm">
                  This cancels {plural(found.sessions, "remaining session")}.
                  {found.stay > 0 && ` ${plural(found.stay, "session")} starting soon can no longer be cancelled and will stay.`}
                </p>
              )}
              {found.sessions > 0 && <Replacements found={found} />}
              <NoteField />
            </Form>
          )
        }
      </Loaded>
    </Dialog>
  );
}

/** Everything still to come with one coach goes to another. The desk staff may do this for a coach who is not working. */
export function ChangeCoachDialog({ member, coach, onClose, onDone }: { member: { id: string; name: string }; coach: { id: string; name: string }; onClose: () => void; onDone: () => void }) {
  const gym = useGymPath();
  const coaches = useApi<Coach[]>(`${gym}/coaches`);
  const [to, setTo] = useState("");
  const path = `${gym}/members/${member.id}/coach`;
  const preview = useApi<CoachChange>(to ? `${path}?from_coach=${coach.id}&to_coach=${to}` : null);
  return (
    <Dialog title={`Change the coach of ${member.name}`} onClose={onClose}>
      <div className="flex flex-col gap-4">
        <p className="text-sm text-muted">
          Everything still to come with {coach.name} goes to the new coach: approved months, bookings, daily slots, sessions and owed replacements. No fee is added.
        </p>
        <Loaded from={coaches}>
          {(list) => (
            <Select label="New coach" value={to} onChange={(event) => setTo(event.target.value)}>
              <option value="">Choose a coach</option>
              {list
                .filter((item) => item.is_active && item.id !== coach.id)
                .map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.display_name}
                  </option>
                ))}
            </Select>
          )}
        </Loaded>
        {to && (
          <Loaded from={preview}>
            {(found) => (
              <>
                <p className="text-sm">{plural(found.moving, "coming session")} will move at the same day and time.</p>
                {found.clashes.length > 0 && (
                  <Notice tone="warn">
                    <p>The new coach cannot do these, so they are cancelled:</p>
                    <ul className="my-1 list-disc pl-5">
                      {found.clashes.map((clash) => (
                        <li key={clash.id}>
                          {dayTime(clash.starts_at)}: {clash.problem}
                        </li>
                      ))}
                    </ul>
                    <p>
                      {plural(found.owed, "replacement")} owed
                      {found.owed < found.clashes.length && `, ${found.clashes.length - found.owed} lost because no free time is left`}.
                    </p>
                  </Notice>
                )}
                <ActionButton
                  look="primary"
                  action={async () => {
                    await api(path, { body: { from_coach: coach.id, to_coach: to, cancel: found.clashes.map((clash) => clash.id), owed: found.owed } });
                    onDone();
                  }}
                >
                  Change coach
                </ActionButton>
              </>
            )}
          </Loaded>
        )}
      </div>
    </Dialog>
  );
}

const who = (name: string, role: string) => `${name} (${role})`;

function sentence(change: SessionChange): string {
  const by = who(change.by_name, change.by_role);
  if (change.kind === "cancel") return `Cancelled by ${by}`;
  if (change.kind === "coach") return `Coach changed from ${change.old_coach} to ${change.new_coach} by ${by}`;
  const times = `${dayTime(change.old_starts_at)} to ${dayTime(change.new_starts_at)}`;
  const decided = change.decided_name ? ` by ${who(change.decided_name, change.decided_role!)}` : "";
  return {
    waiting: `${by} asked to move it from ${times}`,
    applied: decided ? `Moved from ${times}: asked by ${by}, accepted${decided}` : `Moved from ${times} by ${by}`,
    declined: `${by} asked to move it from ${times}: declined${decided}`,
    withdrawn: `${by} asked to move it from ${times}, then withdrew`,
    expired: `${by} asked to move it from ${times}: not answered in time`,
    closed: `${by} asked to move it from ${times}: replaced by another change`,
  }[change.status];
}

/** When it was done, or asked and answered. A request closed by another change has no time of its own. */
function when(change: SessionChange): string {
  const asked = `Asked ${dayTime(change.created_at)}`;
  if (change.status === "expired") return `${asked}. Expired ${dayTime(change.expires_at)}`;
  if (change.decided_at) return `${asked}. ${change.status === "withdrawn" ? "Withdrawn" : "Answered"} ${dayTime(change.decided_at)}`;
  return change.status === "applied" ? dayTime(change.created_at) : asked;
}

const Note = ({ text }: { text: string | null }) => text && <p className="break-words italic">“{text}”</p>;

/** The open request with its buttons, then everything that happened to the session. */
export function Changes({ session, onChange }: { session: Session; onChange: () => void }) {
  const gym = useGymPath();
  const open = session.changes.find((change) => change.status === "waiting");
  const answer = (change: SessionChange, value: "accept" | "decline" | "withdraw") => async () => {
    await api(`${gym}/session-requests/${change.id}`, { body: { answer: value } });
    onChange();
  };
  const past = session.changes.filter((change) => change !== open);
  return (
    <>
      {open && (
        <div className="border-l-4 border-warn-line pl-3">
          <p>
            <span className="font-semibold">New time asked:</span> {dayTime(open.new_starts_at)}
          </p>
          <p className="text-muted">
            By {who(open.by_name, open.by_role)}. {when(open)}. Answer by {dayTime(open.expires_at)}.
          </p>
          <Note text={open.note} />
          {(open.can_answer || open.can_withdraw) && (
            <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2">
              {open.can_answer && (
                <>
                  <ActionButton action={answer(open, "accept")}>
                    Accept
                  </ActionButton>
                  <ActionButton look="plain" action={answer(open, "decline")}>
                    Decline
                  </ActionButton>
                </>
              )}
              {open.can_withdraw && (
                <ActionButton look="plain" action={answer(open, "withdraw")}>
                  Withdraw
                </ActionButton>
              )}
            </div>
          )}
        </div>
      )}
      {past.length > 0 && (
        <details>
          <summary className="flex min-h-11 w-fit cursor-pointer items-center underline decoration-field underline-offset-4">Changes ({past.length})</summary>
          <ul className="flex flex-col gap-1.5 text-muted">
            {past.map((change) => (
              <li key={change.id} className="break-words">
                {sentence(change)}
                <span className="block text-xs">{when(change)}</span>
                <Note text={change.note} />
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}

/** Whether the replacement of a cancelled session is owed or lost. */
export const replacementOf = (session: Session): "owed" | "lost" | undefined => {
  if (session.moved_to || !session.replacement || session.replacement === "none") return undefined;
  return session.replacement === "owed" && session.replacement_until! >= today() ? "owed" : "lost";
};

export function ReplacementButton({ session, onClick }: { session: Session; onClick: () => void }) {
  const { role } = useMe();
  // A coach or member first answers or withdraws the open request. The desk can change the time anyway.
  const asked = (role === "coach" || role === "member") && session.changes.some((change) => change.status === "waiting");
  if (!session.reschedule_until || asked) return null;
  return (
    <Button look="secondary" onClick={onClick}>
      {session.status === "cancelled" ? "Choose a new time" : "Reschedule"}
    </Button>
  );
}
