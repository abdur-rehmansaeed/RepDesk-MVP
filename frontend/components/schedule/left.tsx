"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { ChangeCoachDialog, plural } from "@/components/schedule/changes";
import { Button, Dialog, Loaded, Notice, Row, Rows, Section } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { Trained } from "@/lib/types";

const total = (list: Trained[]) => list.reduce((sum, item) => sum + item.sessions, 0);

export function LeftList({ list, onChange }: { list: Trained[]; onChange: () => void }) {
  const [moving, setMoving] = useState<Trained>();
  return (
    <>
      <Rows>
        {list.map((item) => (
          <Row key={`${item.coach_id} ${item.member_id}`} title={item.member_name} note={`${item.coach_name} · ${plural(item.sessions, "coming session")}`}>
            <Button look="secondary" onClick={() => setMoving(item)}>
              Move
            </Button>
          </Row>
        ))}
      </Rows>
      {moving && (
        <ChangeCoachDialog
          member={{ id: moving.member_id, name: moving.member_name }}
          coach={{ id: moving.coach_id, name: moving.coach_name }}
          onClose={() => setMoving(undefined)}
          onDone={() => {
            setMoving(undefined);
            onChange();
          }}
        />
      )}
    </>
  );
}

/** On the schedule: members who still train with a coach who is not working. Shows nothing when there are none. */
export function LeftMembers({ onChange }: { onChange: () => void }) {
  const left = useApi<Trained[]>(`${useGymPath()}/coaches/left`);
  if (!left.data?.length) return null;
  return (
    <Section title="Members of a coach who is not working">
      <LeftList
        list={left.data}
        onChange={() => {
          left.reload();
          onChange();
        }}
      />
    </Section>
  );
}

/** Before a coach stops working: how many members and sessions this leaves behind. */
export function LeavingNotice({ coachId }: { coachId: string }) {
  const left = useApi<Trained[]>(`${useGymPath()}/coaches/left?coach_id=${coachId}`);
  return (
    <Loaded from={left}>
      {(list) =>
        list.length > 0 && (
          <Notice tone="warn">
            {plural(list.length, "member")} still {list.length === 1 ? "trains" : "train"} with this coach, with {plural(total(list), "coming session")}. The sessions stay booked. You can move the members to another coach
            after saving.
          </Notice>
        )
      }
    </Loaded>
  );
}

/** After a coach stopped working: closes itself when nobody is left to move. */
export function LeftDialog({ coachId, onClose }: { coachId: string; onClose: () => void }) {
  const left = useApi<Trained[]>(`${useGymPath()}/coaches/left?coach_id=${coachId}`);
  return (
    <Dialog title="Move their members" onClose={onClose}>
      <Loaded from={left}>
        {(list) => (
          <div className="flex flex-col gap-4">
            {list.length === 0 ? <Notice tone="good">Nobody is left to move.</Notice> : <LeftList list={list} onChange={left.reload} />}
            {list.length > 0 && <p className="text-sm text-muted">You or the desk can also do this later, on the Schedule page.</p>}
            <Button look={list.length ? "secondary" : "primary"} onClick={onClose}>
              {list.length ? "Later" : "Done"}
            </Button>
          </div>
        )}
      </Loaded>
    </Dialog>
  );
}
