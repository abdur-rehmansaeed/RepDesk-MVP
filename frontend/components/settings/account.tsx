"use client";

import { useState } from "react";

import { useMe, useReloadMe } from "@/components/account";
import { PasswordForm } from "@/components/password";
import { Field, Form, Notice, Page, Section } from "@/components/ui";
import { api } from "@/lib/api";
import { phone } from "@/lib/format";

const SEEN_BY: Record<string, string> = {
  owner: " If you are also a coach, desk staff can see it.",
  staff: " The gym owner can see it. If you are also a coach, other desk staff can too.",
  coach: " The gym owner and desk staff can see it.",
};

/** Everyone's own details. The same page for every role. */
export function AccountSettings() {
  const me = useMe();
  const reload = useReloadMe();
  const [saved, setSaved] = useState<"details" | "password">();
  const [round, setRound] = useState(0); // a new number empties the password fields
  return (
    <Page title="Account settings">
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Section title="Your details">
          {me.role === "member" ? (
            <div className="flex flex-col gap-4">
              <Field label="Name" value={me.full_name} hint="To change your name, ask the gym desk." disabled readOnly />
              <Field label="Phone number" value={phone(me.phone)} hint="You sign in with this number. To change it, ask the gym desk." disabled readOnly />
            </div>
          ) : (
            <Form
              submit="Save details"
              onSave={async (values) => {
                setSaved(undefined);
                await api("/auth/me", { method: "PUT", body: { full_name: values.full_name, contact_phone: values.contact_phone || null } });
                reload();
                setSaved("details");
              }}
            >
              <Field
                label="Name"
                name="full_name"
                defaultValue={me.full_name}
                maxLength={100}
                autoComplete="name"
                hint={me.role === "coach" ? "Members see the coach name that the owner set. Ask the owner to change that one." : undefined}
                required
              />
              <Field
                label="Contact number"
                name="contact_phone"
                type="tel"
                defaultValue={me.contact_phone ? phone(me.contact_phone) : ""}
                placeholder="0300 1234567"
                autoComplete="tel"
                hint={`For calls only. You cannot sign in with it.${SEEN_BY[me.role ?? ""] ?? ""}`}
              />
              <Field label="Email" value={me.email ?? "–"} hint="You sign in with this email." disabled readOnly />
              {saved === "details" && (
                <div role="status">
                  <Notice tone="good">Your details are saved.</Notice>
                </div>
              )}
            </Form>
          )}
        </Section>
        <Section title="Password">
          <PasswordForm
            key={round}
            onSaved={() => {
              setRound(round + 1);
              setSaved("password");
            }}
          />
          {saved === "password" && (
            <div role="status" className="mt-4">
              <Notice tone="good">Your password is changed. Your other devices were signed out.</Notice>
            </div>
          )}
        </Section>
      </div>
    </Page>
  );
}
