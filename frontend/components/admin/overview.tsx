"use client";

import { useState } from "react";

import { NewInvoice } from "@/components/admin/billing";
import { ActionButton, Button, Section, Dialog, Field, Form, Notice, Row, Rows, TempPassword } from "@/components/ui";
import { api } from "@/lib/api";
import { dayTime } from "@/lib/format";
import type { GymDetail, NewLogin } from "@/lib/types";

export function Overview({ gym, onChange }: { gym: GymDetail; onChange: () => void }) {
  const [reset, setReset] = useState<NewLogin>();
  const [editing, setEditing] = useState(false);
  const [reactivated, setReactivated] = useState(false);
  const path = `/admin/gyms/${gym.id}`;
  const act = (action: string, body?: unknown) => async () => {
    await api(`${path}/${action}`, { method: "POST", body });
    onChange();
  };
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <Section title="Owner">
        <Rows>
          <Row title={gym.owner_name ?? "No owner"} note={gym.owner_email} />
          <Row title="Last sign-in" end={dayTime(gym.owner_last_sign_in)} />
          <Row title="Gym created" end={dayTime(gym.created_at)} />
        </Rows>
        <div className="mt-4 flex flex-wrap items-start gap-x-6 gap-y-2">
          {gym.owner_email && (
            <Button look="secondary" onClick={() => setEditing(true)}>
              Correct email
            </Button>
          )}
          <ActionButton
            confirm={{ title: `Reset ${gym.owner_name}'s password?`, text: "They get a new temporary password. Their current one stops working.", yes: "Reset password", no: "Keep current password" }}
            action={async () => setReset(await api<NewLogin>(`${path}/owner/reset-password`, { method: "POST" }))}
          >
            Reset owner&apos;s password
          </ActionButton>
        </div>
      </Section>

      <Section title="Support access">
        <p className="mb-3 text-sm text-muted">
          Opens this gym&apos;s members and fees to you, and the import tool, for 24 hours. The owner can see each time it
          is used.
        </p>
        {gym.support_until ? (
          <div className="flex flex-col items-start gap-3">
            <Notice tone="warn">Open until {dayTime(gym.support_until)}.</Notice>
            <ActionButton action={act("support", { open: false })}>Close support access</ActionButton>
          </div>
        ) : (
          <ActionButton action={act("support", { open: true })}>Open for 24 hours</ActionButton>
        )}
      </Section>

      <Section title={gym.status === "active" ? "Suspend this gym" : "Reactivate this gym"}>
        <p className="mb-3 text-sm text-muted">
          {gym.status === "active"
            ? "Stops every sign-in and message for this gym straight away. Nothing is deleted."
            : "Sign-ins and messages start working again."}
        </p>
        {gym.status === "active" ? (
          <ActionButton look="secondary" confirm={{ title: `Suspend ${gym.name}?`, text: "Nobody there will be able to sign in, and its messages stop. Nothing is deleted.", yes: "Suspend gym", no: "Keep gym active" }} action={act("suspend")}>
            Suspend gym
          </ActionButton>
        ) : (
          <ActionButton
            action={async () => {
              await act("reactivate")();
              setReactivated(true);
            }}
          >
            Reactivate gym
          </ActionButton>
        )}
      </Section>

      {reactivated && (
        <NewInvoice
          gym={gym}
          reactivated
          onClose={() => setReactivated(false)}
          onDone={() => {
            setReactivated(false);
            onChange();
          }}
        />
      )}
      {editing && (
        <Dialog title="Correct the owner's email" onClose={() => setEditing(false)}>
          <Form
            submit="Save email"
            onCancel={() => setEditing(false)}
            onSave={async ({ email }) => {
              await api(`${path}/owner/email`, { method: "PUT", body: { email } });
              setEditing(false);
              onChange();
            }}
          >
            <Field label="Email" name="email" type="email" defaultValue={gym.owner_email ?? ""} hint="They sign in with this email from now on. Their password stays the same." required />
          </Form>
        </Dialog>
      )}
      {reset && (
        <Dialog title="New temporary password" onClose={() => setReset(undefined)}>
          <TempPassword name={gym.owner_name ?? "the owner"} login={reset.login} password={reset.temp_password} />
        </Dialog>
      )}
    </div>
  );
}
