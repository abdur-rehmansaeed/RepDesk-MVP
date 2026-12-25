"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { Booking, Bookings } from "@/components/schedule/booking";
import { SessionItem } from "@/components/schedule/calendar";
import { MyRequests } from "@/components/schedule/requests";
import { Card, Empty, Loaded, Notice, Page } from "@/components/ui";
import { addDays, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Series, Session } from "@/lib/types";

export default function BookPage() {
  const gym = useGymPath();
  const sessions = useApi<Session[]>(`${gym}/sessions?start=${today()}&days=31`);
  const past = useApi<Session[]>(`${gym}/sessions?start=${addDays(today(), -30)}&days=31`);
  const bookings = useApi<Series[]>(`${gym}/bookings`);
  const [made, setMade] = useState(0);
  const refresh = () => {
    sessions.reload();
    bookings.reload();
  };
  return (
    <Page title="Training">
      {made > 0 && <Notice tone="good">Your sessions are booked.</Notice>}
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card title="Your sessions">
          <Loaded from={sessions}>
            {(list) => {
              const coming = list.filter((session) => new Date(session.ends_at) > new Date());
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
        <Card title="Conducted in the last 30 days">
          <Loaded from={past}>
            {(list) => {
              const conducted = list.filter((session) => session.conducted_at).reverse();
              if (conducted.length === 0) return <Empty>Sessions appear here once your coach marks them.</Empty>;
              return (
                <ul className="flex max-h-96 flex-col gap-2 overflow-y-auto">
                  {conducted.map((session) => (
                    <SessionItem key={session.id} session={session} showDate onChange={past.reload} />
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
