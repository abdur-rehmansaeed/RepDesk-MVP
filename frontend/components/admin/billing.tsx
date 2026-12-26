"use client";

import { ActionButton, Badge, Section, Empty, Field, Form, Row, Rows } from "@/components/ui";
import { api } from "@/lib/api";
import { day, dayTime, rupees, today } from "@/lib/format";
import type { GymDetail, Invoice } from "@/lib/types";

const month = (value: string) =>
  new Date(`${value}T00:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });

export function Billing({ gym, onChange }: { gym: GymDetail; onChange: () => void }) {
  const mark = (invoice: Invoice, received: boolean) => async () => {
    await api(`/admin/gyms/${gym.id}/invoices/${invoice.id}/received`, { body: { received } });
    onChange();
  };
  return (
    <div className="grid items-start gap-x-12 gap-y-8 lg:grid-cols-2">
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
      <Section title="Invoices">
        {gym.invoices.length === 0 ? (
          <Empty>The first invoice is created at the start of next month.</Empty>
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
    </div>
  );
}
