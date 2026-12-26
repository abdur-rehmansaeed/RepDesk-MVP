"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { Booking } from "@/components/schedule/booking";
import { Calendar } from "@/components/schedule/calendar";
import { CoachHours } from "@/components/schedule/hours";
import { RequestList } from "@/components/schedule/requests";
import { Button, Section, Dialog, Empty, Loaded, Notice, Page, Row, Rows, Tabs } from "@/components/ui";
import { phone } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Client, Coach, TrainingRequest } from "@/lib/types";

const TABS = [
  { value: "sessions", label: "My sessions" },
  { value: "clients", label: "My clients" },
  { value: "hours", label: "My hours" },
];

function Clients({ canBook }: { canBook: boolean }) {
  const gym = useGymPath();
  const clients = useApi<Client[]>(`${gym}/clients`);
  const requests = useApi<TrainingRequest[]>(`${gym}/training-requests`);
  const [booking, setBooking] = useState<Client>();
  const [done, setDone] = useState(false);
  return (
    <>
      {requests.data && requests.data.length > 0 && (
        <Section title="Training requests">
          <RequestList list={requests.data} onChange={requests.reload} />
        </Section>
      )}
      <Section title="Clients">
        {done && <Notice tone="good">Booked. It is in your sessions.</Notice>}
        <Loaded from={clients}>
          {(list) =>
            list.length === 0 ? (
              <Empty>You have no clients yet. They appear here once the owner approves their training.</Empty>
            ) : (
              <Rows>
                {list.map((client) => (
                  <Row key={client.id} wide title={client.full_name} note={phone(client.phone)}>
                    {canBook && client.can_book && (
                      <Button look="secondary" onClick={() => setBooking(client)}>
                        Book sessions
                      </Button>
                    )}
                  </Row>
                ))}
              </Rows>
            )
          }
        </Loaded>
        {booking && (
          <Dialog title={`Book ${booking.full_name}`} onClose={() => setBooking(undefined)}>
            <Booking
              memberId={booking.id}
              onDone={() => {
                setBooking(undefined);
                setDone(true);
              }}
            />
          </Dialog>
        )}
      </Section>
    </>
  );
}

export default function CoachSchedulePage() {
  const coaches = useApi<Coach[]>(`${useGymPath()}/coaches`);
  const [tab, setTab] = useState("sessions");
  return (
    <Page title="My schedule">
      <Loaded from={coaches}>
        {/* The API gives a coach only their own profile. */}
        {([me]) =>
          me ? (
            <>
              <Tabs items={TABS} value={tab} onChange={setTab} />
              {tab === "sessions" && <Calendar coachId={me.id} start="day" />}
              {tab === "clients" && <Clients canBook={me.coach_type !== "general"} />}
              {tab === "hours" && <CoachHours coachId={me.id} />}
            </>
          ) : (
            <Empty>Your coach profile is turned off. Ask the owner.</Empty>
          )
        }
      </Loaded>
    </Page>
  );
}
