"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { ActionButton, Badge, Button, Section, Check, Dialog, Empty, Field, Form, Loaded, Row, Rows, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { planLength, rupees } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Plan } from "@/lib/types";

export function Plans() {
  const path = `${useGymPath()}/plans`;
  const plans = useApi<Plan[]>(path);
  const [editing, setEditing] = useState<Plan | "new">();
  const plan = editing === "new" ? undefined : editing;
  const row = (item: Plan) => (
    <Row
      key={item.id}
      title={
        <>
          {item.name} {item.archived && <Badge>Archived</Badge>}
        </>
      }
      note={`${planLength(item)}${item.admission_fee ? ` · admission ${rupees(item.admission_fee)}` : ""}${item.includes_pt ? " · includes personal training" : ""}`}
      end={<span className="font-semibold">{rupees(item.fee)}</span>}
      wide
    >
      {!item.archived && (
        <Button look="plain" onClick={() => setEditing(item)}>
          Edit
        </Button>
      )}
      <ActionButton
        look="plain"
        action={async () => {
          await api(`${path}/${item.id}/archive`, { body: { archived: !item.archived } });
          plans.reload();
        }}
      >
        {item.archived ? "Use plan again" : "Archive"}
      </ActionButton>
    </Row>
  );
  return (
    <Section title="Membership plans" actions={<Button onClick={() => setEditing("new")}>New plan</Button>}>
      <Loaded from={plans}>
        {(list) => {
          const archived = list.filter((item) => item.archived);
          return (
            <div className="flex flex-col gap-8">
              {list.length === archived.length ? (
                <Empty>{list.length === 0 ? "No plans yet. Add your first one, such as Monthly." : "No plans in use. Add one, or use an archived plan again."}</Empty>
              ) : (
                <Rows>{list.filter((item) => !item.archived).map(row)}</Rows>
              )}
              {archived.length > 0 && (
                <Section title="Archived plans" sub>
                  <Rows>{archived.map(row)}</Rows>
                </Section>
              )}
            </div>
          );
        }}
      </Loaded>
      {editing && (
        <Dialog title={plan ? "Edit plan" : "New plan"} onClose={() => setEditing(undefined)}>
          <Form
            submit="Save plan"
            onCancel={() => setEditing(undefined)}
            onSave={async (values) => {
              const body = {
                ...values,
                duration_value: Number(values.duration_value),
                fee: Number(values.fee),
                admission_fee: Number(values.admission_fee),
                includes_pt: values.includes_pt === "on",
              };
              await api(plan ? `${path}/${plan.id}` : path, { method: plan ? "PUT" : "POST", body });
              setEditing(undefined);
              plans.reload();
            }}
          >
            <Field label="Name" name="name" defaultValue={plan?.name} placeholder="Monthly" required />
            <div className="grid grid-cols-2 gap-3">
              <Field label="Length" name="duration_value" type="number" min={1} max={366} defaultValue={plan?.duration_value ?? 1} required />
              <Select label="Counted in" name="duration_unit" defaultValue={plan?.duration_unit ?? "month"}>
                <option value="month">Months</option>
                <option value="day">Days</option>
              </Select>
              <Field label="Fee (Rs)" name="fee" type="number" min={0} defaultValue={plan?.fee} required />
              <Field label="Admission fee (Rs)" name="admission_fee" type="number" min={0} defaultValue={plan?.admission_fee ?? 0} required />
            </div>
            <Check label="Includes personal training" name="includes_pt" defaultChecked={plan?.includes_pt} />
            {plan && <p className="text-sm text-muted">Changes apply to new memberships and renewals only.</p>}
          </Form>
        </Dialog>
      )}
    </Section>
  );
}
