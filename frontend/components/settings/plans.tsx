"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { ActionButton, Badge, Button, Card, Check, Dialog, Empty, Field, Form, Loaded, Row, Rows, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { planLength, rupees } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Plan } from "@/lib/types";

export function Plans() {
  const path = `${useGymPath()}/plans`;
  const plans = useApi<Plan[]>(path);
  const [editing, setEditing] = useState<Plan | "new">();
  const plan = editing === "new" ? undefined : editing;
  return (
    <Card title="Membership plans" actions={<Button onClick={() => setEditing("new")}>New plan</Button>}>
      <Loaded from={plans}>
        {(list) =>
          list.length === 0 ? (
            <Empty>No plans yet. Add your first one, such as Monthly.</Empty>
          ) : (
            <Rows>
              {list.map((item) => (
                <Row
                  key={item.id}
                  title={
                    <>
                      {item.name} {item.archived && <Badge>Archived</Badge>}
                    </>
                  }
                  note={`${planLength(item)}${item.admission_fee ? ` · admission ${rupees(item.admission_fee)}` : ""}${item.includes_pt ? " · includes personal training" : ""}`}
                  end={rupees(item.fee)}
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
                    {item.archived ? "Use again" : "Archive"}
                  </ActionButton>
                </Row>
              ))}
            </Rows>
          )
        }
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
    </Card>
  );
}
