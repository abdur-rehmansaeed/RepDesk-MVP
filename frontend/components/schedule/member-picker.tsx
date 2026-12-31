"use client";

import { type ReactNode, useState } from "react";

import { useGymPath } from "@/components/account";
import { statusNote } from "@/components/members/status";
import { Button, Empty, Field, Loaded, Row, Rows } from "@/components/ui";
import { useApi, useSettled } from "@/lib/hooks";
import type { MemberList, MemberRow } from "@/lib/types";

type Props = { onPick: (member: MemberRow) => void } | { button: (member: MemberRow) => ReactNode };

/** Finds a member by name or phone. Each one gets a "Choose" button, or another one. */
export function MemberPicker(props: Props) {
  const gym = useGymPath();
  const [search, setSearch] = useState("");
  const query = useSettled(search.trim());
  const members = useApi<MemberList>(query.length < 2 ? null : `${gym}/members?status=all&page=1&q=${encodeURIComponent(query)}`);
  return (
    <div>
      <Field label="Find a member" type="search" placeholder="Name or phone" value={search} onChange={(event) => setSearch(event.target.value)} />
      {query.length >= 2 && (
        <Loaded from={members}>
          {(list) =>
            list.items.length === 0 ? (
              <Empty>No members found.</Empty>
            ) : (
              <Rows>
                {list.items.slice(0, 8).map((member) => (
                  <Row key={member.id} title={member.full_name} note={statusNote(member)} end={"button" in props ? props.button(member) : <Button look="secondary" onClick={() => props.onPick(member)}>Choose</Button>} />
                ))}
              </Rows>
            )
          }
        </Loaded>
      )}
    </div>
  );
}
