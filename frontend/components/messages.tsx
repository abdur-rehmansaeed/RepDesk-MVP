"use client";

import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { ActionButton, Badge, Button, Section, Check, Dialog, Empty, Field, Form, Loaded, Row, Rows, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { clock } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { ReminderRule } from "@/lib/types";

export const MESSAGE_NAMES: Record<string, string> = {
  welcome: "Welcome",
  before_expiry: "Before expiry",
  on_expiry: "On expiry day",
  after_expiry: "After expiry",
  overdue: "Unpaid fee",
  partial_dues: "Part-paid fee",
  receipt: "Receipt",
  reply: "Reply",
  auto_reply: "Automatic reply",
  test: "Test",
};

const TRIGGERS = { expiry: "Membership ends", overdue: "Fee not paid", partial_dues: "Fee part paid" };

export function ruleText({ trigger, offset_days }: Pick<ReminderRule, "trigger" | "offset_days">): string {
  const days = Math.abs(offset_days);
  const event = trigger === "expiry" ? "the membership ends" : "the fee is due";
  if (days === 0) return "On the day the membership ends";
  return `${days} day${days === 1 ? "" : "s"} ${offset_days < 0 ? "before" : "after"} ${event}`;
}

export function Reminders() {
  const path = `${useGymPath()}/reminders`;
  const isOwner = useMe().role === "owner";
  const rules = useApi<ReminderRule[]>(path);
  const [editing, setEditing] = useState<ReminderRule | "new">();
  const rule = editing === "new" ? undefined : editing;
  return (
    <Section title="Reminders" actions={isOwner && <Button onClick={() => setEditing("new")}>New reminder</Button>}>
      <Loaded from={rules}>
        {(list) =>
          list.length === 0 ? (
            <Empty>No reminders. Members get no messages about expiry or fees.</Empty>
          ) : (
            <Rows>
              {list.map((item) => (
                <Row
                  wide
                  key={item.id}
                  title={ruleText(item)}
                  note={`${TRIGGERS[item.trigger]} · at ${clock(item.send_time)}`}
                  end={item.is_on ? <Badge tone="good">On</Badge> : <Badge>Off</Badge>}
                >
                  {isOwner && (
                    <>
                      <Button look="plain" onClick={() => setEditing(item)}>
                        Edit
                      </Button>
                      <ActionButton
                        look="plain"
                        confirm={{ title: "Delete this reminder?", text: ruleText(item), yes: "Delete reminder", no: "Keep reminder" }}
                        action={async () => {
                          await api(`${path}/${item.id}`, { method: "DELETE" });
                          rules.reload();
                        }}
                      >
                        Delete
                      </ActionButton>
                    </>
                  )}
                </Row>
              ))}
            </Rows>
          )
        }
      </Loaded>
      {editing && (
        <Dialog title={rule ? "Edit reminder" : "New reminder"} onClose={() => setEditing(undefined)}>
          <Form
            submit="Save reminder"
            onCancel={() => setEditing(undefined)}
            onSave={async (values) => {
              const body = {
                trigger: values.trigger,
                offset_days: Number(values.days) * (values.when === "before" ? -1 : 1),
                send_time: values.send_time,
                is_on: values.is_on === "on",
              };
              await api(rule ? `${path}/${rule.id}` : path, { method: rule ? "PUT" : "POST", body });
              setEditing(undefined);
              rules.reload();
            }}
          >
            <Select label="About" name="trigger" defaultValue={rule?.trigger ?? "expiry"}>
              {Object.entries(TRIGGERS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Days" name="days" type="number" min={0} max={60} defaultValue={Math.abs(rule?.offset_days ?? 2)} hint="0 means on the day." required />
              <Select label="When" name="when" defaultValue={(rule?.offset_days ?? -1) < 0 ? "before" : "after"}>
                <option value="before">Before</option>
                <option value="after">After</option>
              </Select>
            </div>
            <Field label="Time" name="send_time" type="time" defaultValue={rule?.send_time.slice(0, 5) ?? "10:00"} required />
            <Check label="On" name="is_on" defaultChecked={rule?.is_on ?? true} />
          </Form>
        </Dialog>
      )}
    </Section>
  );
}
