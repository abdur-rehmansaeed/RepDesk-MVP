"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { Booking, Bookings } from "@/components/schedule/booking";
import { OpenSessions, SessionItem, SessionList } from "@/components/schedule/calendar";
import { RequestForm, RequestList } from "@/components/schedule/requests";
import { Button, Dialog, Empty, ErrorNote, Loaded, Notice, Page, Section } from "@/components/ui";
import { addDays, day, rupees, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { BookingOptions, Series, Session, TrainingRequest } from "@/lib/types";

const LATER = "Booking opens once the owner has approved it.";

/** The one thing the member can do now: pay, wait, book or ask for a trainer. A second one opens in a dialog. */
function NextStep({ options, requests, onBooked, onRequested }: { options: BookingOptions; requests: TrainingRequest[]; onBooked: () => void; onRequested: () => void }) {
  const [also, setAlso] = useState<"book" | "request">();
  const unpaid = requests.find((request) => request.status === "waiting_payment");
  const undecided = requests.find((request) => request.status === "waiting_approval");
  // Without a separate fee there is nothing to request.
  const canBook = options.coaches.length > 0 || !options.separate_fee;
  const step = unpaid ? "pay" : undecided ? "wait" : canBook ? "book" : "request";
  const request = <RequestForm requests={requests} onDone={() => { setAlso(undefined); onRequested(); }} />;
  const booking = <Booking onDone={() => { setAlso(undefined); onBooked(); }} />;
  return (
    <Section title={{ pay: "Pay at the desk", wait: "Wait for approval", book: "Book sessions", request: "Request a personal trainer" }[step]}>
      <div className="flex max-w-xl flex-col gap-4">
        {step !== "book" && options.refusal && <ErrorNote>{options.refusal}</ErrorNote>}
        {step === "pay" && (
          <p>
            {unpaid!.fee ? (
              <>
                Pay <strong className="font-semibold">{rupees(unpaid!.fee - (unpaid!.paid ?? 0))}</strong> at the desk
              </>
            ) : (
              "Pay at the desk"
            )}{" "}
            for one month of training with {unpaid!.coach_name}. {LATER}
          </p>
        )}
        {step === "wait" && (
          <p>
            The owner has your request for one month of training with {undecided!.coach_name}. {LATER}
          </p>
        )}
        {step === "book" && booking}
        {step === "request" && request}
        <div className="flex flex-wrap gap-x-6 empty:hidden">
          {step !== "book" && canBook && (
            <Button look="plain" onClick={() => setAlso("book")}>
              Book sessions
            </Button>
          )}
          {step !== "request" && options.separate_fee && (
            <Button look="plain" onClick={() => setAlso("request")}>
              Request another month or trainer
            </Button>
          )}
        </div>
      </div>
      {also && (
        <Dialog title={also === "book" ? "Book sessions" : "Request a personal trainer"} onClose={() => setAlso(undefined)}>
          {also === "book" ? booking : request}
        </Dialog>
      )}
    </Section>
  );
}

export default function BookPage() {
  const gym = useGymPath();
  const sessions = useApi<Session[]>(`${gym}/sessions?start=${today()}&days=31&show=history`);
  const waiting = useApi<Session[]>(`${gym}/sessions/open`);
  const past = useApi<Session[]>(`${gym}/sessions?start=${addDays(today(), -30)}&days=31&show=history`);
  const bookings = useApi<Series[]>(`${gym}/bookings`);
  const options = useApi<BookingOptions>(`${gym}/booking/options`);
  const requests = useApi<TrainingRequest[]>(`${gym}/training-requests`);
  const [made, setMade] = useState(0);
  const refresh = () => {
    sessions.reload();
    past.reload();
    waiting.reload();
    bookings.reload();
  };
  const coming = (sessions.data ?? []).filter((session) => session.status !== "cancelled" && new Date(session.ends_at) > new Date());
  // The list covers 31 days. A booking knows its first session even if it is later.
  const later = (bookings.data ?? []).map((series) => series.first_session ?? "").filter((date) => date >= today()).sort()[0];
  return (
    <Page title="Training">
      {made > 0 && <Notice tone="good">Your sessions are booked.</Notice>}
      <Section title="Next session">
        <Loaded from={sessions}>
          {() =>
            coming.length === 0 ? (
              <Empty>{later ? `Your next session is on ${day(later)}.` : "You have no sessions booked."}</Empty>
            ) : (
              <ul className="border-y border-line">
                <SessionItem session={coming[0]} large showDate onChange={refresh} />
              </ul>
            )
          }
        </Loaded>
      </Section>
      <OpenSessions list={waiting.data} onChange={refresh} />
      <Loaded from={options}>
        {(open) => (
          <Loaded from={requests}>
            {(asked) => (
              <NextStep
                key={made}
                options={open}
                requests={asked}
                onRequested={() => {
                  requests.reload();
                  options.reload();
                }}
                onBooked={() => {
                  setMade(made + 1);
                  refresh();
                  window.scrollTo({ top: 0 });
                }}
              />
            )}
          </Loaded>
        )}
      </Loaded>
      <div className="grid items-start gap-x-12 gap-y-8 lg:grid-cols-2">
        {coming.length > 1 && (
          <Section title="Later sessions">
            <SessionList list={coming.slice(1)} first={5} showDate onChange={refresh} />
          </Section>
        )}
        <Section title="Your bookings">
          <Loaded from={bookings}>{(list) => <Bookings list={list} showMember={false} onChange={refresh} />}</Loaded>
        </Section>
        <Section title="Conducted, missed and cancelled" note="Goes back 30 days">
          <Loaded from={past}>
            {(list) => {
              const marked = [...list, ...(sessions.data ?? []).filter((session) => day(session.starts_at) !== day(today()))]
                .filter((session) => session.conducted_at || session.missed_at || session.status === "cancelled")
                .reverse();
              if (marked.length === 0) return <Empty>Nothing yet. Sessions appear here once your coach marks them.</Empty>;
              return <SessionList list={marked} first={5} showDate onChange={refresh} />;
            }}
          </Loaded>
        </Section>
        {options.data?.separate_fee && (
          <Section title="Your training requests">
            <Loaded from={requests}>{(list) => <RequestList list={list} onChange={requests.reload} />}</Loaded>
          </Section>
        )}
      </div>
    </Page>
  );
}
