"use client";

import { useState } from "react";

import { History } from "@/components/members/history";
import { Summary } from "@/components/members/summary";
import { MemberTable } from "@/components/members/table";
import { Button, Loaded, Notice } from "@/components/ui";
import { useApi, useSettled } from "@/lib/hooks";
import type { GymDetail, MemberProfile } from "@/lib/types";

function OneMember({ path }: { path: string }) {
  const member = useApi<MemberProfile>(path);
  return (
    <Loaded from={member}>
      {(data) => (
        <>
          <h2 className="text-lg font-semibold">{data.full_name}</h2>
          <Summary member={data} />
          <History member={data} />
        </>
      )}
    </Loaded>
  );
}

/** A gym's members, to look at only, while support access is open. */
export function SupportMembers({ gym }: { gym: GymDetail }) {
  const [open, setOpen] = useState<string>();
  const [search, setSearch] = useState("");
  const query = useSettled(search.trim());
  const path = `/admin/gyms/${gym.id}/members`;
  if (!gym.support_until) return <Notice>Open support access on the Overview tab first.</Notice>;
  if (open) {
    return (
      <>
        <div>
          <Button look="secondary" onClick={() => setOpen(undefined)}>
            Back to members
          </Button>
        </div>
        <OneMember path={`${path}/${open}`} />
      </>
    );
  }
  return (
    <>
      <input
        type="search"
        aria-label="Search by name or phone"
        placeholder="Search by name or phone"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
        className="min-h-11 rounded-md border border-field bg-surface px-3 text-base"
      />
      <MemberTable key={query} path={`${path}?q=${encodeURIComponent(query)}`} onOpen={setOpen} />
    </>
  );
}
