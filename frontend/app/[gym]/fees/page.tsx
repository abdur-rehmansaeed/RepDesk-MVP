"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { MemberTable } from "@/components/members/table";
import { Badge, Card, Empty, Field, Loaded, Page, Row, Rows, Tabs } from "@/components/ui";
import { day, dayTime, rupees, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { CashDay } from "@/lib/types";

function Cash() {
  const params = useSearchParams();
  const me = useMe();
  // The dashboard links here with the first day of the month.
  const [from, setFrom] = useState(() => params.get("from") ?? today());
  const [until, setUntil] = useState(today());
  const cash = useApi<CashDay>(`${useGymPath()}/cash?day=${from}&until=${until}`);
  const isOwner = me.role === "owner";
  return (
    <>
      {isOwner && (
        <div className="grid max-w-md grid-cols-2 gap-3">
          <Field
            label="From"
            type="date"
            max={today()}
            value={from}
            onChange={(event) => {
              const date = event.target.value;
              if (!date) return;
              // Picking an earlier day alone shows just that day.
              if (from === until || date > until) setUntil(date);
              setFrom(date);
            }}
          />
          <Field label="To" type="date" min={from} max={today()} value={until} onChange={(event) => event.target.value && setUntil(event.target.value)} />
        </div>
      )}
      <Loaded from={cash}>
        {(data) => (
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title={isOwner ? data.day === data.until ? `Cash on ${day(data.day)}` : `Cash from ${day(data.day)} to ${day(data.until)}` : "Cash you took today"}>
              <p data-testid="cash-total" className="text-3xl font-semibold tabular-nums">
                {rupees(data.total)}
              </p>
              <p className="text-sm text-muted">
                {data.receipts} {data.receipts === 1 ? "receipt" : "receipts"}, voided ones left out
              </p>
              {isOwner && data.by_staff.length > 0 && (
                <Rows>
                  {data.by_staff.map((row) => (
                    <Row key={row.staff_name} title={row.staff_name} note={`${row.receipts} receipts`} end={rupees(row.amount)} />
                  ))}
                </Rows>
              )}
            </Card>
            <Card title="Receipts">
              {data.payments.length === 0 ? (
                <Empty>No payments on this day.</Empty>
              ) : (
                <Rows>
                  {data.payments.map((payment) => (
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
            </Card>
          </div>
        )}
      </Loaded>
    </>
  );
}

export default function FeesPage() {
  const params = useSearchParams();
  const me = useMe();
  const gym = useGymPath();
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
        <MemberTable path={`${gym}/members?status=owing`} href={(id) => `/${me.gym_slug}/members/${id}`} />
      )}
    </Page>
  );
}
