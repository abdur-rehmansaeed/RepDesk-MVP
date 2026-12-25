"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { Booking, Bookings } from "@/components/schedule/booking";
import { OpenSessions, SessionItem } from "@/components/schedule/calendar";
import { MyRequests } from "@/components/schedule/requests";
import { Card, Empty, Loaded, Notice, Page } from "@/components/ui";
import { addDays, day, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Series, Session } from "@/lib/types";

export default function BookPage() {
  const gym = useGymPath();
  const sessions = useApi<Session[]>(`${gym}/sessions?start=${today()}&days=31&show=history`);
  const waiting = useApi<Session[]>(`${gym}/sessions/open`);
  const past = useApi<Session[]>(`${gym}/sessions?start=${addDays(today(), -30)}&days=31&show=history`);
  const bookings = useApi<Series[]>(`${gym}/bookings`);
  const [made, setMade] = useState(0);
  const refresh = () => {
    sessions.reload();
    past.reload();
    waiting.reload();
    bookings.reload();
  };
  return (
    <Page title="Training">
      {made > 0 && <Notice tone="good">Your sessions are booked.</Notice>}
      <OpenSessions list={waiting.data} onChange={refresh} />
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card title="Your sessions">
          <Loaded from={sessions}>
            {(list) => {
              const coming = list.filter((session) => session.status !== "cancelled" && new Date(session.ends_at) > new Date());
              if (coming.length === 0) return <Empty>You have no sessions booked.</Empty>;
              return (
                <ul className="flex max-h-96 flex-col gap-2 overflow-y-auto">
                  {coming.map((session) => (
                    <SessionItem key={session.id} session={session} showDate onChange={refresh} />
                  ))}
                </ul>
              );
            }}
          </Loaded>
        </Card>
        <Card title="Your bookings">
          <Loaded from={bookings}>{(list) => <Bookings list={list} showMember={false} onChange={refresh} />}</Loaded>
        </Card>
        <Card title="Conducted, missed and cancelled">
          <Loaded from={past}>
            {(list) => {
              const marked = [...list, ...(sessions.data ?? []).filter((session) => day(session.starts_at) !== day(today()))]
                .filter((session) => session.conducted_at || session.missed_at || session.status === "cancelled")
                .reverse();
              if (marked.length === 0) return <Empty>Nothing yet. Sessions appear here once your coach marks them.</Empty>;
              return (
                <ul className="flex max-h-96 flex-col gap-2 overflow-y-auto">
                  {marked.map((session) => (
                    <SessionItem key={session.id} session={session} showDate onChange={refresh} />
                  ))}
                </ul>
              );
            }}
          </Loaded>
        </Card>
        <MyRequests />
        <Card title="Book a personal trainer">
          <Booking
            key={made}
            onDone={() => {
              setMade(made + 1);
              refresh();
              window.scrollTo({ top: 0 });
            }}
          />
        </Card>
      </div>
    </Page>
  );
}
