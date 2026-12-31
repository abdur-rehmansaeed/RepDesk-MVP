"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { NewMember } from "@/components/members/new";
import { MemberTable } from "@/components/members/table";
import { More } from "@/components/more";
import { Button, ButtonLink, ErrorNote, Page } from "@/components/ui";
import { download } from "@/lib/api";
import { today } from "@/lib/format";
import { useAction, useSettled } from "@/lib/hooks";

const FILTERS = [
  ["all", "All members"],
  ["active", "Active, with expiring and frozen"],
  ["expiring", "Expiring in 7 days"],
  ["grace", "In grace"],
  ["expired", "Expired"],
  ["owing", "Owe money"],
  ["frozen", "Frozen"],
  ["upcoming", "Starts soon"],
  ["none", "No plan"],
  ["archived", "Archived"],
];
const OWNER_FILTERS = [...FILTERS, ["leftowing", "Archived and still owing"]];

export default function MembersPage() {
  const params = useSearchParams();
  const me = useMe();
  const gym = useGymPath();
  // The dashboard links here with a filter already chosen.
  const [status, setStatus] = useState(() => params.get("status") ?? "all");
  const [search, setSearch] = useState("");
  const [adding, setAdding] = useState(false);
  const { error, run } = useAction();
  const query = useSettled(search.trim());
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
                { label: "Download members (Excel)", onClick: () => run(() => download(`${gym}/members/export`, `members-${today()}.xlsx`)) },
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
          className="min-h-11 rounded-md border border-field bg-surface px-3 text-base"
        />
        <select
          aria-label="Show"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
          className="min-h-11 rounded-md border border-field bg-surface px-3 text-base"
        >
          {(me.role === "owner" ? OWNER_FILTERS : FILTERS).map(([value, label]) => (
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
