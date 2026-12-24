"use client";

import { useState } from "react";

import { ActionButton, Card, Dialog, Notice, Row, Rows, TempPassword } from "@/components/ui";
import { api } from "@/lib/api";
import { day, dayTime } from "@/lib/format";
import type { GymDetail, NewLogin } from "@/lib/types";

export function Overview({ gym, onChange }: { gym: GymDetail; onChange: () => void }) {
  const [reset, setReset] = useState<NewLogin>();
  const path = `/admin/gyms/${gym.id}`;
  const act = (action: string, body?: unknown) => async () => {
    await api(`${path}/${action}`, { method: "POST", body });
    onChange();
  };
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Owner">
        <Rows>
          <Row title={gym.owner_name ?? "No owner"} note={gym.owner_email} />
          <Row title="Last sign-in" end={dayTime(gym.owner_last_sign_in)} />
          <Row title="Gym created" end={day(gym.created_at)} />
        </Rows>
        <ActionButton
          confirm={`Give ${gym.owner_name} a new temporary password? Their current one stops working.`}
          action={async () => setReset(await api<NewLogin>(`${path}/owner/reset-password`, { method: "POST" }))}
        >
          Reset owner&apos;s password
        </ActionButton>
      </Card>

      <Card title="Support access">
        <p className="mb-3 text-sm text-muted">
          Opens this gym&apos;s members and fees to you, and the import tool, for 24 hours. The owner can see each time it
          is used.
        </p>
        {gym.support_until ? (
          <div className="flex flex-col items-start gap-3">
            <Notice tone="warn">Open until {dayTime(gym.support_until)}.</Notice>
            <ActionButton action={act("support", { open: false })}>Close now</ActionButton>
          </div>
        ) : (
          <ActionButton action={act("support", { open: true })}>Open for 24 hours</ActionButton>
        )}
      </Card>

      <Card title={gym.status === "active" ? "Suspend this gym" : "Reactivate this gym"}>
        <p className="mb-3 text-sm text-muted">
          {gym.status === "active"
            ? "Stops every sign-in and message for this gym straight away. Nothing is deleted."
            : "Sign-ins and messages start working again."}
        </p>
        {gym.status === "active" ? (
          <ActionButton look="danger" confirm={`Suspend ${gym.name}? Nobody there will be able to sign in.`} action={act("suspend")}>
            Suspend gym
          </ActionButton>
        ) : (
          <ActionButton look="primary" action={act("reactivate")}>
            Reactivate gym
          </ActionButton>
        )}
      </Card>

      {reset && (
        <Dialog title="New temporary password" onClose={() => setReset(undefined)}>
          <TempPassword name={gym.owner_name ?? "the owner"} login={reset.login} password={reset.temp_password} />
        </Dialog>
      )}
    </div>
  );
}
