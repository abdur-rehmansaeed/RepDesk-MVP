"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { Button, Check, Dialog, Field, Form, Notice, TempPassword } from "@/components/ui";
import { api } from "@/lib/api";
import { today } from "@/lib/format";
import type { NewLogin } from "@/lib/types";

/** Adds a member, shows their temporary password once, then opens their page. */
export function NewMember({ onClose }: { onClose: () => void }) {
  const gym = useGymPath();
  const me = useMe();
  const router = useRouter();
  const [key] = useState(() => crypto.randomUUID());
  const [made, setMade] = useState<{ name: string; login: NewLogin | null }>();
  const open = () => router.push(`/${me.gym_slug}/members/${key}`);
  return (
    <Dialog title={made ? "Member added" : "New member"} onClose={made ? open : onClose}>
      {made ? (
        <div className="flex flex-col gap-4">
          {made.login ? (
            <TempPassword name={made.name} login={made.login.login} password={made.login.temp_password} />
          ) : (
            <Notice tone="warn">{made.name} was already saved the first time, so the password cannot be shown again. Open the member and use More, Reset password to see a new one.</Notice>
          )}
          <Button onClick={open}>Continue to {made.name}</Button>
        </div>
      ) : (
        <Form
          submit="Add member"
          onCancel={onClose}
          onSave={async (values) => {
            const saved = await api<{ login: NewLogin | null }>(`${gym}/members`, {
              body: {
                ...values,
                key,
                whatsapp_consent: values.whatsapp_consent === "on",
                create_login: values.create_login === "on",
              },
            });
            if (values.create_login === "on") setMade({ name: values.full_name, login: saved.login });
            else open();
          }}
        >
          <Field label="Full name" name="full_name" autoComplete="off" required />
          <Field label="Mobile number" name="phone" type="tel" placeholder="0300 1234567" autoComplete="off" required />
          <Field label="Joined on" name="joined_on" type="date" defaultValue={today()} required />
          <Check label="Agreed to WhatsApp messages" name="whatsapp_consent" />
          <Check
            label="Create a login"
            hint="Turn off for a family member who shares a number that already has a login."
            name="create_login"
            defaultChecked
          />
        </Form>
      )}
    </Dialog>
  );
}
