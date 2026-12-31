"use client";

import { useState } from "react";

import { ActionButton, Badge, Button, Dialog, Section, Empty, Field, Form, Row, Rows, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { addDays, day, dayTime, rupees, today } from "@/lib/format";
import type { GymDetail, Invoice } from "@/lib/types";

const month = (value: string) =>
  new Date(`${value}T00:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });

/** The first day of the month this many months from now. */
function monthStart(from: number): string {
  const [year, month] = today().split("-").map(Number);
  return new Date(Date.UTC(year, month - 1 + from, 1)).toISOString().slice(0, 10);
}

/** By hand, one a month. After a gym is reactivated the invoice is due in 7 days. */
export function NewInvoice({ gym, reactivated, onClose, onDone }: { gym: GymDetail; reactivated?: boolean; onClose: () => void; onDone: () => void }) {
  const free = [1, 0, -1, -2, -3, -4, -5, -6].map(monthStart).filter((start) => !gym.invoices.some((invoice) => invoice.period_month === start));
  const [period, setPeriod] = useState(free.includes(monthStart(0)) ? monthStart(0) : free[0]);
  const inAWeek = addDays(today(), 7);
  const usual = period && addDays(period, gym.due_day - 1);
  if (!period) {
    return (
      <Dialog title="Create invoice" onClose={onClose}>
        <p>Every recent month already has an invoice.</p>
      </Dialog>
    );
  }
  return (
    <Dialog title={`Create invoice for ${gym.name}`} onClose={onClose}>
      <Form
        submit="Create invoice"
        cancel={reactivated ? "No invoice now" : "Cancel"}
        onCancel={onClose}
        onSave={async (values) => {
          await api(`/admin/gyms/${gym.id}/invoices`, { body: { ...values, amount: Number(values.amount) } });
          onDone();
        }}
      >
        <Select label="Month" name="period_month" value={period} onChange={(event) => setPeriod(event.target.value)}>
          {free.map((start) => (
            <option key={start} value={start}>
              {month(start)}
            </option>
          ))}
        </Select>
        <Field label="Amount (Rs)" name="amount" type="number" min={1} defaultValue={gym.monthly_fee || undefined} required />
        <Field key={period} label="Due" name="due_on" type="date" min={period} defaultValue={reactivated || usual < today() ? inAWeek : usual} required />
      </Form>
    </Dialog>
  );
}

export function Billing({ gym, onChange }: { gym: GymDetail; onChange: () => void }) {
  const mark = (invoice: Invoice, received: boolean) => async () => {
    await api(`/admin/gyms/${gym.id}/invoices/${invoice.id}/received`, { body: { received } });
    onChange();
  };
  const [adding, setAdding] = useState(false);
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <Section title="Monthly fee">
        <Form
          key={`${gym.monthly_fee}-${gym.due_day}-${gym.ai_monthly_tokens}`}
          submit="Save billing"
          onSave={async (values) => {
            await api(`/admin/gyms/${gym.id}/billing`, {
              method: "PUT",
              body: Object.fromEntries(Object.entries(values).map(([key, value]) => [key, Number(value)])),
            });
            onChange();
          }}
        >
          <Field label="Fee (Rs)" name="monthly_fee" type="number" min={0} defaultValue={gym.monthly_fee} hint="New invoices use this. Existing ones do not change." required />
          <Field label="Due day of the month" name="due_day" type="number" min={1} max={28} defaultValue={gym.due_day} required />
          <Field label="Assistant limit (tokens a month)" name="ai_monthly_tokens" type="number" min={0} defaultValue={gym.ai_monthly_tokens} required />
        </Form>
      </Section>
      <Section title="Invoices" actions={<Button onClick={() => setAdding(true)}>Create invoice</Button>}>
        {gym.invoices.length === 0 ? (
          <Empty>No invoices yet. Create one for each month.</Empty>
        ) : (
          <Rows>
            {gym.invoices.map((invoice) => (
              <Row
                key={invoice.id}
                title={month(invoice.period_month)}
                note={`Due ${day(invoice.due_on)}`}
                end={
                  <span className="flex flex-col items-end gap-1">
                    <span className="font-semibold">{rupees(invoice.amount)}</span>
                    {invoice.received_at ? (
                      <Badge tone="good">Received {dayTime(invoice.received_at)}</Badge>
                    ) : invoice.due_on < today() ? (
                      <Badge tone="bad">Overdue</Badge>
                    ) : (
                      <Badge>Not due yet</Badge>
                    )}
                  </span>
                }
              >
                {invoice.received_at ? (
                  <ActionButton look="plain" confirm={{ title: "Mark this invoice as not received?", text: `${month(invoice.period_month)}, ${rupees(invoice.amount)}`, yes: "Mark as not received", no: "Keep as received" }} action={mark(invoice, false)}>
                    Mark as not received
                  </ActionButton>
                ) : (
                  <ActionButton action={mark(invoice, true)}>Mark as received</ActionButton>
                )}
              </Row>
            ))}
          </Rows>
        )}
      </Section>
      {adding && (
        <NewInvoice
          gym={gym}
          onClose={() => setAdding(false)}
          onDone={() => {
            setAdding(false);
            onChange();
          }}
        />
      )}
    </div>
  );
}
