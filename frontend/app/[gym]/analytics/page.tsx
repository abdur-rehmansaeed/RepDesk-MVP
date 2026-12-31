"use client";

import { type ReactNode, useState } from "react";

import { useGymPath } from "@/components/account";
import { BarChart, Shares } from "@/components/bar-chart";
import { CashChart } from "@/components/cash-chart";
import { exerciseName } from "@/components/check-in";
import { Card, Field, Loaded, Page, Section, Select } from "@/components/ui";
import { average, byDay, byHour, DAY_NAMES, extremes, hourName, inHours, shownHours } from "@/lib/analytics";
import { addDays, day } from "@/lib/format";
import { useApi, useToday } from "@/lib/hooks";
import type { GymAnalytics } from "@/lib/types";

const whole = (value: number) => value.toLocaleString("en-PK");

/** A few numbers side by side, each with what it means. */
function Figures({ items }: { items: { label: string; value: ReactNode; note?: string }[] }) {
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-5 md:grid-cols-4">
      {items.map(({ label, value, note }) => (
        <div key={label}>
          <dt className="text-sm text-muted">{label}</dt>
          <dd className="font-head text-xl leading-tight font-semibold tabular-nums">{value}</dd>
          {note && <dd className="mt-1 text-sm text-muted">{note}</dd>}
        </div>
      ))}
    </dl>
  );
}

function Visits({ data }: { data: GymAnalytics }) {
  const hours = byHour(data.hours);
  const days = byDay(data);
  const hour = extremes(hours, (item) => hourName(item.hour));
  const weekday = extremes(days, (item) => DAY_NAMES[item.weekday - 1]);
  const all = { name: "All check-ins", value: whole(data.check_ins) };
  return (
    <>
      <Section title="Busy and quiet times" note={`${whole(data.check_ins)} check-ins`}>
        {hour && weekday ? (
          <Figures
            items={[
              { label: "Busiest hour", value: hour.busiest },
              { label: "Quietest hour", value: hour.quietest },
              { label: "Busiest day", value: weekday.busiest },
              { label: "Quietest day", value: weekday.quietest },
            ]}
          />
        ) : (
          <p className="text-sm text-muted">Nobody was checked in on these days.</p>
        )}
        <p className="mt-4 text-sm text-muted">These are arrivals. There is no check-out, so nobody knows how many people were inside.</p>
        {data.recorded_since && data.recorded_since > data.start && (
          <p className="mt-1 text-sm text-muted">The first check-in was on {day(data.recorded_since)}. Averages start there.</p>
        )}
      </Section>
      {hour && (
        <div className="grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
          <Section title="Check-ins by hour">
            <BarChart
              all={all}
              show={whole}
              empty="No check-ins."
              bars={hours.map((item) => {
                const [number, half] = hourName(item.hour).split(" ");
                return { key: String(item.hour), name: `${hourName(item.hour)} to ${hourName((item.hour + 1) % 24)}`, short: number, group: half, value: item.value };
              })}
            />
          </Section>
          <Section title="Average check-ins by day">
            <BarChart
              all={all}
              show={average}
              empty="No check-ins."
              bars={days.map((item) => ({ key: String(item.weekday), name: DAY_NAMES[item.weekday - 1], short: DAY_NAMES[item.weekday - 1].slice(0, 3), value: item.value }))}
            />
          </Section>
        </div>
      )}
    </>
  );
}

/** One weekday, hour by hour: how many arrive, how many train with a coach, and how many coaches work. */
function CoachPlan({ data }: { data: GymAnalytics }) {
  const [weekday, setWeekday] = useState(1);
  const { days, days_recorded } = data.weekdays[weekday - 1];
  const hours = shownHours(data.hours);
  const cells = data.hours.filter((cell) => cell.weekday === weekday && hours.includes(cell.hour));
  const head = "py-2 pl-3 text-right text-sm font-normal text-muted";
  const cell = "py-2 pl-3 text-right";
  return (
    <Section title="Plan your coaches' hours">
      <div className="mb-3 max-w-56">
        <Select label="Day of the week" value={weekday} onChange={(event) => setWeekday(Number(event.target.value))}>
          {DAY_NAMES.map((name, index) => (
            <option key={name} value={index + 1}>
              {name}
            </option>
          ))}
        </Select>
      </div>
      {cells.length === 0 ? (
        <p className="text-sm text-muted">There is nothing to compare yet.</p>
      ) : (
        <table className="w-full tabular-nums">
          <thead>
            <tr className="border-b border-line align-bottom">
              <th className="py-2 text-left text-sm font-normal text-muted">Hour</th>
              <th className={head}>Check-ins</th>
              <th className={head}>Training sessions</th>
              <th className={head}>Coaches working</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {cells.map((item) => (
              <tr key={item.hour}>
                <th scope="row" className="py-2 text-left font-normal whitespace-nowrap">
                  {hourName(item.hour)}
                </th>
                <td className={cell}>{days_recorded ? average(item.check_ins / days_recorded) : "–"}</td>
                <td className={cell}>{days ? average(item.sessions / days) : "–"}</td>
                <td className={cell}>{item.coaches}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="mt-3 text-sm text-muted">
        Check-ins and sessions are for an average {DAY_NAMES[weekday - 1]} in these days. Coaches are counted by their weekly hours of today. Each coach sets their own hours on the Schedule page.
      </p>
    </Section>
  );
}

function CoachTime({ data }: { data: GymAnalytics }) {
  const { booked, finished, missed, cancelled } = data.bookings;
  return (
    <Section title="Bookings and coach time">
      <Figures
        items={[
          { label: "Sessions booked", value: whole(booked), note: "Without cancelled ones" },
          { label: "Finished", value: whole(finished) },
          { label: "Missed", value: whole(missed) },
          { label: "Cancelled", value: whole(cancelled) },
        ]}
      />
      {data.coaches.length > 0 && (
        <div className="mt-6">
          <Shares
            items={data.coaches.map((coach) => ({
              name: coach.is_active ? coach.name : `${coach.name} (not working)`,
              value: coach.working_minutes ? `${inHours(coach.booked_minutes)} of ${inHours(coach.working_minutes)}` : inHours(coach.booked_minutes),
              share: coach.working_minutes ? coach.booked_minutes / coach.working_minutes : 0,
              note: coach.working_minutes ? `${Math.round((coach.booked_minutes / coach.working_minutes) * 100)}% of their time booked` : "No working hours on these days",
            }))}
          />
          <p className="mt-4 text-sm text-muted">Working time uses each coach&apos;s weekly hours of today, less days off. Older weekly hours are not kept.</p>
        </div>
      )}
    </Section>
  );
}

export default function AnalyticsPage() {
  const today = useToday();
  const [chosenFrom, setFrom] = useState<string>();
  const [chosenUntil, setUntil] = useState<string>();
  const until = chosenUntil ?? today;
  const from = chosenFrom ?? addDays(until, -29);
  const board = useApi<GymAnalytics>(`${useGymPath()}/analytics?start=${from}&until=${until}`, today);
  return (
    <Page title="Analytics">
      <Card className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4">
        <p className="text-sm text-muted">Pakistan time. At most one year.</p>
        <div className="grid w-full grid-cols-2 gap-3 sm:w-auto">
          <Field
            label="From"
            type="date"
            max={until}
            value={from}
            onChange={(event) => event.target.value && setFrom(event.target.value)}
          />
          <Field
            label="To"
            type="date"
            min={from}
            max={today}
            value={until}
            onChange={(event) => {
              if (!event.target.value) return;
              setFrom(from); // the first day stays when only the last one is changed
              setUntil(event.target.value);
            }}
          />
        </div>
      </Card>
      <Loaded from={board}>
        {(data) => {
          const { movement } = data;
          return (
            <>
              <Section title="Members">
                <Figures
                  items={[
                    { label: "New", value: whole(movement.new), note: "Their first membership" },
                    { label: "Renewed", value: whole(movement.renewed), note: "Before their grace days ended" },
                    { label: "Lost", value: whole(movement.lost), note: "Grace days ended without renewal" },
                    { label: "Returned", value: whole(movement.returned), note: "Came back after being lost" },
                  ]}
                />
              </Section>
              <Visits data={data} />
              <CoachPlan data={data} />
              <CoachTime data={data} />
              <CashChart days={data.cash} by={data.cash_by} title={`Cash collected by ${data.cash_by}`} />
              <div className="grid items-start gap-6 lg:grid-cols-2">
                <Section title="Membership types">
                  {data.plans.length === 0 ? (
                    <p className="text-sm text-muted">No memberships yet.</p>
                  ) : (
                    <Shares
                      items={data.plans.map((plan) => ({
                        name: plan.name,
                        value: `${whole(plan.members)} active now`,
                        share: plan.members / Math.max(1, ...data.plans.map((other) => other.members)),
                        note: `${whole(plan.sold)} started or renewed on these days`,
                      }))}
                    />
                  )}
                </Section>
                <Section title="Exercise types">
                  {data.exercises.length === 0 ? (
                    <p className="text-sm text-muted">Nobody was checked in on these days.</p>
                  ) : (
                    <Shares
                      items={data.exercises.map((entry) => ({
                        name: exerciseName(entry.exercise_type),
                        value: `${whole(entry.check_ins)} (${Math.round((entry.check_ins / data.check_ins) * 100)}%)`,
                        share: entry.check_ins / data.check_ins,
                        quiet: !entry.exercise_type,
                      }))}
                    />
                  )}
                </Section>
              </div>
            </>
          );
        }}
      </Loaded>
    </Page>
  );
}
