"use client";

import { useState } from "react";

import { Badge, Button, Section, Dialog, Empty, Field, Form, Loaded, Page, Row, Rows, TempPassword } from "@/components/ui";
import { api } from "@/lib/api";
import { rupees } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Gym, NewLogin } from "@/lib/types";

function NewGym({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [made, setMade] = useState<NewLogin & { owner: string }>();
  return (
    <Dialog title={made ? "Gym created" : "New gym"} onClose={onClose}>
      {made ? (
        <TempPassword name={made.owner} login={made.login} password={made.temp_password} />
      ) : (
        <Form
          submit="Create gym"
          onCancel={onClose}
          onSave={async (values) => {
            const login = await api<NewLogin>("/admin/gyms", {
              body: { ...values, monthly_fee: Number(values.monthly_fee), due_day: Number(values.due_day) },
            });
            setMade({ ...login, owner: values.owner_name });
            onSaved();
          }}
        >
          <Field label="Gym name" name="name" hint="The page address is made from this and never changes." required />
          <Field label="Owner's name" name="owner_name" required />
          <Field label="Owner's email" name="owner_email" type="email" required />
          <div className="grid grid-cols-2 gap-3">
            <Field label="Monthly fee (Rs)" name="monthly_fee" type="number" min={0} defaultValue={5000} required />
            <Field label="Due day" name="due_day" type="number" min={1} max={28} defaultValue={5} required />
          </div>
        </Form>
      )}
    </Dialog>
  );
}

export default function GymsPage() {
  const gyms = useApi<Gym[]>("/admin/gyms");
  const [adding, setAdding] = useState(false);
  return (
    <Page title="Gyms" actions={<Button onClick={() => setAdding(true)}>New gym</Button>}>
      <Section>
        <Loaded from={gyms}>
          {(list) =>
            list.length === 0 ? (
              <Empty>No gyms yet. Create the first one.</Empty>
            ) : (
              <Rows>
                {list.map((gym) => (
                  <Row
                    key={gym.id}
                    href={`/admin/gyms/${gym.id}`}
                    title={gym.name}
                    note={`/${gym.slug} · ${gym.owner_name ?? "No owner"} · ${rupees(gym.monthly_fee)} a month`}
                    end={
                      <span className="flex flex-col items-end gap-1">
                        {gym.status === "suspended" ? <Badge tone="bad">Suspended</Badge> : <Badge tone="good">Active</Badge>}
                        {gym.overdue_invoices > 0 && <Badge tone="warn">{gym.overdue_invoices} overdue {gym.overdue_invoices === 1 ? "invoice" : "invoices"}</Badge>}
                      </span>
                    }
                  />
                ))}
              </Rows>
            )
          }
        </Loaded>
      </Section>
      {adding && <NewGym onClose={() => setAdding(false)} onSaved={gyms.reload} />}
    </Page>
  );
}
