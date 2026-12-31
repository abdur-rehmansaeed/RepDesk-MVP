"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { CancelDialog } from "@/components/schedule/changes";
import { Button, Dialog, Empty, ErrorNote, Field, Form, Loaded, Notice, Row, Rows, Select } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { addDays, clock, day, monthAfter, today, weekday } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { BookingCheck, BookingOptions, Series, WorkingHours } from "@/lib/types";

export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const minutesOf = (value: string) => Number(value.slice(0, 2)) * 60 + Number(value.slice(3, 5));
const clockOf = (minutes: number) => `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;

/** Hours that touch, such as 9 to 12 and 12 to 3, count as one. */
function joined(hours: WorkingHours[]): WorkingHours[] {
  const blocks: WorkingHours[] = [];
  for (const block of [...hours].sort((a, b) => a.weekday - b.weekday || a.start_time.localeCompare(b.start_time))) {
    const last = blocks.at(-1);
    if (last?.weekday === block.weekday && last.end_time === block.start_time) last.end_time = block.end_time;
    else blocks.push({ ...block });
  }
  return blocks;
}

/** Start times, every 30 minutes, when the coach works on all the chosen weekdays. */
export function startTimes(hours: WorkingHours[], weekdays: number[], length: number): string[] {
  const blocks = joined(hours);
  const fits = (start: number) =>
    weekdays.every((day) =>
      blocks.some((block) => block.weekday === day && minutesOf(block.start_time) <= start && start + length <= minutesOf(block.end_time)),
    );
  return Array.from({ length: 48 }, (_, n) => n * 30)
    .filter((start) => weekdays.length > 0 && fits(start))
    .map(clockOf);
}

/** Why some days cannot be chosen, or nothing when the coach works every day. */
function closedDays(name: string, worksOn: Set<number>): string | undefined {
  if (worksOn.size === 0) return `${name} has not set any working hours yet.`;
  if (worksOn.size === 7) return undefined;
  return `${name} only works on ${WEEKDAYS.filter((_, index) => worksOn.has(index + 1)).join(", ")}.`;
}

function BookingForm({ memberId, options, onDone }: { memberId?: string; options: BookingOptions; onDone: () => void }) {
  const gym = useGymPath();
  const [key] = useState(() => crypto.randomUUID());
  const [choice, setChoice] = useState(0); // one per approved month, so a coach can be listed twice
  const [weekdays, setWeekdays] = useState<number[]>([]);
  const [firstDay, setFirstDay] = useState(addDays(today(), 1));
  const [endsOn, setEndsOn] = useState<string>();
  const [time, setTime] = useState("");
  const [checked, setChecked] = useState<{ slot: string; result: BookingCheck }>();

  const coach = options.coaches[choice];
  const from = [today(), coach.approved_from ?? today()].sort()[1];
  const until = [options.last_day!, coach.approved_until ?? options.last_day!].sort()[0];
  const startsOn = firstDay < from ? from : firstDay > until ? until : firstDay;
  const worksOn = new Set(coach.hours.map((block) => block.weekday));
  const closed = closedDays(coach.display_name, worksOn);
  const days = weekdays.filter((value) => worksOn.has(value));
  const times = startTimes(coach.hours, days, coach.session_minutes);
  const longest = [addDays(monthAfter(startsOn), -1), until].sort()[0];
  const body = {
    coach_id: coach.id,
    member_id: memberId ?? null,
    weekdays: days,
    start_time: times.includes(time) ? time : (times[0] ?? ""),
    starts_on: startsOn,
    ends_on: endsOn && endsOn <= longest ? endsOn : longest,
  };
  // The first day need not be one of the chosen weekdays. Then the first session is later.
  const isoWeekday = (date: string) => new Date(`${date}T00:00:00Z`).getUTCDay() || 7;
  const firstSession = [0, 1, 2, 3, 4, 5, 6].map((n) => addDays(startsOn, n)).find((date) => days.includes(isoWeekday(date)));
  // Any change to the slot needs a new check.
  const slot = JSON.stringify(body);
  const result = checked?.slot === slot ? checked.result : undefined;
  const clashes = result?.days.filter((entry) => entry.problem) ?? [];
  const free = (result?.days.length ?? 0) - clashes.length;

  const check = async () => {
    setChecked({ slot, result: await api<BookingCheck>(`${gym}/booking/check`, { body }) });
  };
  return (
    <Form
      submit={!result ? "Check these days" : clashes.length ? `Book the ${free} free days` : `Book ${free} sessions`}
      disabled={times.length === 0 || (!!result && free === 0)}
      onSave={async () => {
        if (!result) return check();
        try {
          await api(`${gym}/booking`, { body: { ...body, key, skip: clashes.map((entry) => entry.date) } });
        } catch (error) {
          // Someone else was faster: show the fresh list along with the message.
          if (error instanceof ApiError && error.status === 409) await check().catch(() => undefined);
          throw error;
        }
        onDone();
      }}
    >
      <Select
        label="Coach"
        value={choice}
        onChange={(event) => setChoice(Number(event.target.value))}
        hint={coach.approved_from && `Approved from ${day(coach.approved_from)} to ${day(coach.approved_until)}.`}
      >
        {options.coaches.map((option, index) => (
          <option key={index} value={index}>
            {option.display_name}
            {option.approved_until && `, until ${day(option.approved_until)}`}
          </option>
        ))}
      </Select>
      <fieldset>
        <legend className="mb-1.5 text-sm font-medium">Days</legend>
        <div className="grid grid-cols-4 gap-2 sm:grid-cols-7">
          {WEEKDAYS.map((name, index) => {
            const value = index + 1;
            const chosen = days.includes(value);
            return (
              <button
                key={name}
                type="button"
                aria-pressed={chosen}
                disabled={!worksOn.has(value)}
                onClick={() => setWeekdays(chosen ? days.filter((other) => other !== value) : [...days, value].sort())}
                className={`min-h-11 rounded-md border text-sm font-semibold disabled:opacity-40 ${
                  chosen ? "border-ink bg-ink text-page" : "border-field bg-surface hover:border-ink"
                }`}
              >
                {name}
              </button>
            );
          })}
        </div>
        {closed && <p className="mt-1.5 text-sm text-muted">{closed}</p>}
      </fieldset>
      {days.length > 0 && times.length === 0 && <Notice tone="warn">{coach.display_name} has no time that fits all these days.</Notice>}
      {times.length > 0 && (
        <Select label="Time" value={body.start_time} onChange={(event) => setTime(event.target.value)}>
          {times.map((option) => (
            <option key={option} value={option}>
              {clock(option)}
            </option>
          ))}
        </Select>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Field label="First day" type="date" min={from} max={until} value={startsOn} onChange={(event) => event.target.value && setFirstDay(event.target.value)} required />
        <Field label="Last day" type="date" min={startsOn} max={longest} value={body.ends_on} onChange={(event) => setEndsOn(event.target.value)} required />
      </div>
      {firstSession && firstSession !== startsOn && firstSession <= body.ends_on && (
        <p className="text-sm text-muted">First session: {weekday(firstSession)}</p>
      )}
      {result && (
        <div className="border-y border-line py-3 text-sm" data-testid="booking-days">
          <ul className="grid gap-1">
            {result.days.map((entry) => (
              <li key={entry.date} className="flex justify-between gap-3">
                <span>{weekday(entry.date)}</span>
                <span className={`text-right ${entry.problem ? "text-bad" : "text-good"}`}>{entry.problem ?? "Free"}</span>
              </li>
            ))}
          </ul>
          {clashes.length > 0 && <p className="mt-3">Nothing is booked yet. Leave out the days that are not free, or change the time.</p>}
        </div>
      )}
    </Form>
  );
}

/** Books personal training. Without a memberId, members book for themselves. */
export function Booking({ memberId, onDone }: { memberId?: string; onDone: () => void }) {
  const options = useApi<BookingOptions>(`${useGymPath()}/booking/options${memberId ? `?member_id=${memberId}` : ""}`);
  return (
    <Loaded from={options}>
      {(data) => {
        if (data.refusal) return <ErrorNote>{data.refusal}</ErrorNote>;
        if (data.coaches.length === 0) {
          return <Empty>{data.separate_fee ? "Booking opens once a trainer is requested, paid for and approved by the owner." : "No personal trainer is available yet."}</Empty>;
        }
        return <BookingForm memberId={memberId} options={data} onDone={onDone} />;
      }}
    </Loaded>
  );
}

const days = (series: Series) => series.weekdays.map((value) => WEEKDAYS[value - 1]).join(", ");

export function Bookings({ list, showMember, onChange }: { list: Series[]; showMember: boolean; onChange: () => void }) {
  const gym = useGymPath();
  const [kept, setKept] = useState(false);
  const [cancelling, setCancelling] = useState<Series>();
  if (list.length === 0) return <Empty>No running bookings.</Empty>;
  return (
    <>
      <Rows>
        {list.map((series) => (
          <Row
            wide={showMember}
            key={series.id}
            title={showMember ? `${series.member_name} with ${series.coach_name}` : series.coach_name}
            note={`${days(series)} at ${clock(series.start_time)} · ${day(series.first_session ?? series.starts_on)} to ${day(series.ends_on)}`}
          >
            <Button look="plain" onClick={() => setCancelling(series)}>
              Cancel booking
            </Button>
          </Row>
        ))}
      </Rows>
      {cancelling && (
        <CancelDialog<{ fee_cancelled: boolean | null }>
          path={`${gym}/bookings/${cancelling.id}`}
          title="Cancel all remaining sessions"
          one={false}
          onClose={() => setCancelling(undefined)}
          onDone={(answer) => {
            setCancelling(undefined);
            setKept(answer.fee_cancelled === false);
            onChange();
          }}
        />
      )}
      {kept && (
        <Dialog title="Booking cancelled" onClose={() => setKept(false)}>
          <p>The training fee was not cancelled, because there is none, part of it is paid, or one of the sessions stays. The owner can change it.</p>
          <div className="mt-4">
            <Button onClick={() => setKept(false)}>Done</Button>
          </div>
        </Dialog>
      )}
    </>
  );
}

