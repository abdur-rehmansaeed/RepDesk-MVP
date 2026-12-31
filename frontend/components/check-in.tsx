"use client";

import { useRef, useState } from "react";

import { useGymPath } from "@/components/account";
import { ActionButton, Button, ConfirmDialog, ErrorNote, Notice, Section } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { day, time } from "@/lib/format";
import { useAction } from "@/lib/hooks";
import type { CheckIn, Exercise } from "@/lib/types";

const EXERCISES: [Exercise, string][] = [
  ["strength", "Strength"],
  ["cardio", "Cardio"],
  ["class", "Class"],
  ["personal_training", "Personal training"],
];

export const exerciseName = (type: Exercise | null) => EXERCISES.find(([value]) => value === type)?.[1] ?? "Not recorded";

type Warning = { membership: string | null; expires_on: string | null; starts_on: string | null; frozen_until: string | null; already_at: string | null };

function membershipProblem({ membership, expires_on, starts_on, frozen_until }: Warning): string {
  if (membership === "expired") return `Membership expired on ${day(expires_on)}, and the grace days are over.`;
  if (membership === "frozen") return `Membership is frozen until ${day(frozen_until)}.`;
  if (membership === "upcoming") return `Membership starts on ${day(starts_on)}.`;
  return "No membership.";
}

/** One tap, unless there is something to know first: no running membership, or a check-in earlier today. */
export function CheckInButton({ member, onDone }: { member: { id: string; full_name: string }; onDone: (made: CheckIn) => void }) {
  const gym = useGymPath();
  const { busy, error, run } = useAction();
  const [warning, setWarning] = useState<Warning>();
  const key = useRef<string>(undefined); // the same after a lost answer, so nobody is checked in twice

  async function save(seen?: Warning) {
    key.current ??= crypto.randomUUID();
    try {
      const body = { key: key.current, anyway: !!seen?.membership, again: !!seen?.already_at };
      const made = await api<CheckIn>(`${gym}/members/${member.id}/check-ins`, { body });
      key.current = undefined;
      setWarning(undefined);
      onDone(made);
    } catch (failure) {
      if (!(failure instanceof ApiError) || failure.code !== "check_in_warning") throw failure;
      setWarning(failure.details as Warning);
    }
  }

  return (
    <span className="inline-flex flex-col items-end gap-1">
      <Button busy={busy} onClick={() => run(() => save())}>
        Check in
      </Button>
      {error && <ErrorNote>{error.message}</ErrorNote>}
      {warning && (
        <ConfirmDialog
          title={member.full_name}
          text={
            <span className="flex flex-col gap-3">
              {warning.membership && (
                <span role="alert" className="rounded-md bg-bad-soft px-3 py-2.5 font-semibold text-bad ring-1 ring-bad-line ring-inset">
                  {membershipProblem(warning)}
                </span>
              )}
              {warning.already_at && <span>Already checked in at {time(warning.already_at)}.</span>}
              {warning.membership && <span className="text-sm text-muted">If you check them in anyway, your name is saved with it.</span>}
            </span>
          }
          yes={warning.membership ? "Check in anyway" : "Check in again"}
          no="Do not check in"
          action={() => save(warning)}
          onClose={() => setWarning(undefined)}
        />
      )}
    </span>
  );
}

/** What a check-in made today can still get: an exercise type, or being undone. */
export function CheckedIn({ checkIn, onChange }: { checkIn: CheckIn; onChange: (changed: CheckIn) => void }) {
  const gym = useGymPath();
  const { busy, error, run } = useAction();
  const path = `${gym}/check-ins/${checkIn.id}`;
  if (checkIn.undone_at) return <Notice>The check-in of {checkIn.member_name} is undone. It stays in the list of the day.</Notice>;
  return (
    <Section title={`${checkIn.member_name} is checked in`} note={time(checkIn.checked_in_at)}>
      <p id="exercise" className="mb-2 text-sm text-muted">
        Exercise type, if you know it
      </p>
      <div role="group" aria-labelledby="exercise" className="flex flex-wrap gap-2">
        {EXERCISES.map(([value, label]) => {
          const chosen = checkIn.exercise_type === value;
          return (
            <Button
              key={value}
              look={chosen ? "primary" : "secondary"}
              aria-pressed={chosen}
              disabled={busy}
              // Tapping the chosen one again empties it.
              onClick={() => run(async () => onChange(await api<CheckIn>(`${path}/exercise`, { method: "PUT", body: { exercise_type: chosen ? null : value } })))}
            >
              {label}
            </Button>
          );
        })}
      </div>
      {error && (
        <div className="mt-3">
          <ErrorNote>{error.message}</ErrorNote>
        </div>
      )}
      <div className="mt-3">
        <ActionButton
          look="plain"
          confirm={{ title: `Undo the check-in of ${checkIn.member_name}?`, text: "It is no longer counted, but stays on record with your name.", yes: "Undo check-in", no: "Keep check-in" }}
          action={async () => onChange(await api<CheckIn>(`${path}/undo`, { method: "POST" }))}
        >
          Undo check-in
        </ActionButton>
      </div>
    </Section>
  );
}
