"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useDeferredValue, useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { MemberTable } from "@/components/members/table";
import { More } from "@/components/more";
import { Button, ButtonLink, Check, Dialog, ErrorNote, Field, Form, Page, TempPassword } from "@/components/ui";
import { api, download } from "@/lib/api";
import { today } from "@/lib/format";
import { useAction } from "@/lib/hooks";
import type { NewLogin } from "@/lib/types";

function NewMember({ onClose }: { onClose: () => void }) {
  const gym = useGymPath();
  const me = useMe();
  const router = useRouter();
  const [key] = useState(() => crypto.randomUUID());
  const [made, setMade] = useState<{ name: string; login: NewLogin }>();
  const open = () => router.push(`/${me.gym_slug}/members/${key}`);
  return (
    <Dialog title={made ? "Member added" : "New member"} onClose={made ? open : onClose}>
      {made ? (
        <div className="flex flex-col gap-4">
          <TempPassword name={made.name} login={made.login.login} password={made.login.temp_password} />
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
            if (saved.login) setMade({ name: values.full_name, login: saved.login });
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

const FILTERS = [
  ["all", "All members"],
  ["active", "Active"],
  ["expiring", "Expiring in 7 days"],
  ["grace", "In grace"],
  ["expired", "Expired"],
  ["owing", "Owe money"],
  ["frozen", "Frozen"],
  ["upcoming", "Starts soon"],
  ["none", "No plan"],
  ["archived", "Archived"],
];

export default function MembersPage() {
  const params = useSearchParams();
  const me = useMe();
  const gym = useGymPath();
  // The dashboard links here with a filter already chosen.
  const [status, setStatus] = useState(() => params.get("status") ?? "all");
  const [search, setSearch] = useState("");
  const [adding, setAdding] = useState(false);
  const { error, run } = useAction();
  const query = useDeferredValue(search.trim());
  return (
    <Page
      title="Members"
      actions={
        <>
          <Button onClick={() => setAdding(true)}>New member</Button>
          <ButtonLink look="secondary" href={`/${me.gym_slug}/members/signups`}>
            Signup requests
          </ButtonLink>
          {me.role === "owner" && (
            <More
              items={[
                { label: "Download members (CSV)", onClick: () => run(() => download(`${gym}/members/export`, `members-${today()}.csv`)) },
                { label: "Imported members", href: `/${me.gym_slug}/members/import` },
              ]}
            />
          )}
        </>
      }
    >
      {error && <ErrorNote>{error.message}</ErrorNote>}
      <div className="grid gap-3 sm:grid-cols-[1fr_14rem]">
        <input
          type="search"
          aria-label="Search by name or phone"
          placeholder="Search by name or phone"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          className="min-h-11 rounded-md border border-field bg-white px-3 text-base"
        />
        <select
          aria-label="Show"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          className="min-h-11 rounded-md border border-field bg-white px-3 text-base"
        >
          {FILTERS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <MemberTable
        key={`${query}|${status}`}
        path={`${gym}/members?status=${status}&q=${encodeURIComponent(query)}`}
        href={(id) => `/${me.gym_slug}/members/${id}`}
      />
      {adding && <NewMember onClose={() => setAdding(false)} />}
    </Page>
  );
}
