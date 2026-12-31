"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { MemberTable } from "@/components/members/table";
import { Badge, Card, Section, Empty, Field, Loaded, Page, Row, Rows, Tabs } from "@/components/ui";
import { day, dayTime, rupees } from "@/lib/format";
import { useApi, useToday } from "@/lib/hooks";
import type { CashDay } from "@/lib/types";

const receipts = (count: number) => `${count} ${count === 1 ? "receipt" : "receipts"}`;

function Cash() {
  const params = useSearchParams();
  const me = useMe();
  const today = useToday();
  // The dashboard links here with the first day of the month. A day nobody chose is today, also after midnight.
  const [chosenFrom, setFrom] = useState(() => params.get("from"));
  const [chosenUntil, setUntil] = useState<string>();
  const from = chosenFrom ?? today;
  const until = chosenUntil ?? today;
  const cash = useApi<CashDay>(`${useGymPath()}/cash?day=${from}&until=${until}`);
  const isOwner = me.role === "owner";
  return (
    <>
      <Card className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4">
        <Loaded from={cash}>
          {(data) => (
            <div>
              <p className="text-sm text-muted">
                {isOwner ? (data.day === data.until ? `Cash on ${day(data.day)}` : `Cash from ${day(data.day)} to ${day(data.until)}`) : "Cash you took today"}
              </p>
              <p data-testid="cash-total" className="font-head text-[2rem] leading-tight font-semibold tabular-nums">
                {rupees(data.total)}
              </p>
              <p className="text-sm text-muted">{receipts(data.receipts)}, voided ones left out</p>
            </div>
          )}
        </Loaded>
        {isOwner && (
          <div className="grid w-full grid-cols-2 gap-3 sm:w-auto">
            <Field
              label="From"
              type="date"
              max={today}
              value={from}
              onChange={(event) => {
                const date = event.target.value;
                if (!date) return;
                // Picking an earlier day alone shows just that day.
                if (from === until || date > until) setUntil(date);
                setFrom(date);
              }}
            />
            <Field label="To" type="date" min={from} max={today} value={until} onChange={(event) => event.target.value && setUntil(event.target.value)} />
          </div>
        )}
      </Card>
      {cash.data && (
        <div className={`grid items-start gap-6 ${isOwner && cash.data.by_staff.length > 0 ? "lg:grid-cols-[1fr_2fr]" : ""}`}>
          {isOwner && cash.data.by_staff.length > 0 && (
            <Section title="Cash by person">
              <Rows>
                {cash.data.by_staff.map((row) => (
                  <Row key={row.staff_name} title={row.staff_name} note={receipts(row.receipts)} end={<span className="font-semibold">{rupees(row.amount)}</span>} />
                ))}
              </Rows>
            </Section>
          )}
          <Section title="Receipts">
            {cash.data.payments.length === 0 ? (
              <Empty>{cash.data.day === cash.data.until ? "No payments on this day." : "No payments on these dates."}</Empty>
            ) : (
              <Rows>
                {cash.data.payments.map((payment) => (
                  <Row
                    key={payment.id}
                    href={`/${me.gym_slug}/fees/receipts/${payment.id}`}
                    title={payment.member_name}
                    note={`Receipt ${payment.receipt_no} · ${dayTime(payment.received_at)} · ${payment.staff_name ?? "–"}${payment.voided_at ? ` · Voided ${dayTime(payment.voided_at)}` : ""}`}
                    end={
                      <span className="flex flex-col items-end gap-1">
                        <span className={payment.voided_at ? "line-through" : "font-semibold"}>{rupees(payment.amount)}</span>
                        {payment.voided_at && <Badge>Voided</Badge>}
                      </span>
                    }
                  />
                ))}
              </Rows>
            )}
          </Section>
        </div>
      )}
    </>
  );
}

export default function FeesPage() {
  const params = useSearchParams();
  const me = useMe();
  const gym = useGymPath();
  const today = useToday();
  const [tab, setTab] = useState(() => params.get("tab") ?? "cash");
  return (
    <Page title="Fees">
      <Tabs
        items={[
          { value: "cash", label: "Daily cash" },
          { value: "owing", label: "Who owes money" },
        ]}
        value={tab}
        onChange={setTab}
      />
      {tab === "cash" ? (
        <Cash />
      ) : (
        <MemberTable key={today} path={`${gym}/members?status=owing`} href={(id) => `/${me.gym_slug}/members/${id}`} />
      )}
    </Page>
  );
}
