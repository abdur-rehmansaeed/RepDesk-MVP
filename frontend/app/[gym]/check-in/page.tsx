"use client";

import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { CheckedIn, CheckInButton, exerciseName } from "@/components/check-in";
import { MemberPicker } from "@/components/schedule/member-picker";
import { Badge, Button, Dialog, Empty, Field, Loaded, Page, Row, Rows, Section } from "@/components/ui";
import { day, time } from "@/lib/format";
import { useApi, useToday } from "@/lib/hooks";
import type { CheckIn, CheckInDay } from "@/lib/types";

const DESPITE: Record<string, string> = { expired: "expired", frozen: "frozen", upcoming: "not started yet", none: "no membership" };

export default function CheckInPage() {
  const me = useMe();
  const gym = useGymPath();
  const today = useToday();
  const [chosenDay, setChosenDay] = useState<string>();
  const shown = chosenDay ?? today;
  const list = useApi<CheckInDay>(`${gym}/check-ins?day=${shown}`);
  const [latest, setLatest] = useState<CheckIn>();
  const [open, setOpen] = useState<CheckIn>();

  const changed = (set: (checkIn: CheckIn) => void) => (checkIn: CheckIn) => {
    set(checkIn);
    if (latest?.id === checkIn.id) setLatest(checkIn);
    list.reload();
  };
  return (
    <Page title="Check-in">
      <Section>
        {/* Starts empty again after each check-in, ready for the next person. */}
        <MemberPicker
          key={latest?.id}
          button={(member) => (
            <CheckInButton
              member={member}
              onDone={(made) => {
                setLatest(made);
                setChosenDay(undefined);
                list.reload();
              }}
            />
          )}
        />
      </Section>
      <div role="status" className="empty:-mt-6">{latest && <CheckedIn checkIn={latest} onChange={changed(setLatest)} />}</div>
      <Section
        title={shown === today ? "Checked in today" : `Checked in on ${day(shown)}`}
        note={list.data && String(list.data.total)}
        actions={
          <Field label="Day" type="date" max={today} value={shown} onChange={(event) => event.target.value && setChosenDay(event.target.value === today ? undefined : event.target.value)} />
        }
      >
        <Loaded from={list}>
          {(data) =>
            data.items.length === 0 ? (
              <Empty>Nobody was checked in on this day.</Empty>
            ) : (
              <Rows>
                {data.items.map((item) => (
                  <Row
                    key={item.id}
                    href={`/${me.gym_slug}/members/${item.member_id}`}
                    wide
                    title={item.member_name}
                    note={
                      <>
                        {time(item.checked_in_at)} by {item.checked_in_by ?? "–"} · {exerciseName(item.exercise_type)}
                        {item.undone_at && (
                          <span className="block">
                            Undone at {time(item.undone_at)} by {item.undone_by ?? "–"}
                          </span>
                        )}
                      </>
                    }
                    end={
                      <span className="flex flex-col items-end gap-1">
                        {item.despite && <Badge tone="bad">Let in: {DESPITE[item.despite]}</Badge>}
                        {item.undone_at && <Badge>Undone</Badge>}
                      </span>
                    }
                  >
                    {shown === today && !item.undone_at && (
                      <Button look="plain" onClick={() => setOpen(item)}>
                        Change
                      </Button>
                    )}
                  </Row>
                ))}
              </Rows>
            )
          }
        </Loaded>
      </Section>
      {open && (
        <Dialog title="Change a check-in" onClose={() => setOpen(undefined)}>
          <CheckedIn checkIn={open} onChange={changed(setOpen)} />
        </Dialog>
      )}
    </Page>
  );
}
