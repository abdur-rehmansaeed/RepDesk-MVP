"use client";

import { useState } from "react";

import { useGymPath } from "@/components/account";
import { Booking, Bookings } from "@/components/schedule/booking";
import { Calendar } from "@/components/schedule/calendar";
import { CoachHours } from "@/components/schedule/hours";
import { LeftMembers } from "@/components/schedule/left";
import { MemberPicker } from "@/components/schedule/member-picker";
import { AllRequests } from "@/components/schedule/requests";
import { ActionButton, Button, Section, Dialog, Empty, Field, Form, Loaded, Notice, Page, Row, Rows, Select, Tabs } from "@/components/ui";
import { api } from "@/lib/api";
import { addDays, clock, day, phone, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Assignment, Coach, GymSettings, MemberRow, Series } from "@/lib/types";

const TABS = [
  { value: "calendar", label: "Calendar" },
  { value: "bookings", label: "Bookings" },
  { value: "requests", label: "Requests" },
  { value: "trainers", label: "Assigned trainers" },
  { value: "hours", label: "Coach hours" },
];

function BookDialog({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [member, setMember] = useState<MemberRow>();
  return (
    <Dialog title={member ? `Book training for ${member.full_name}` : "Book training"} onClose={onClose}>
      {member ? <Booking memberId={member.id} onDone={onDone} /> : <MemberPicker onPick={setMember} />}
    </Dialog>
  );
}

function AssignDialog({ coaches, onClose, onDone }: { coaches: Coach[]; onClose: () => void; onDone: () => void }) {
  const gym = useGymPath();
  const [member, setMember] = useState<MemberRow>();
  const [days, setDays] = useState<number>();
  if (coaches.length === 0) {
    return (
      <Dialog title="Assign a trainer" onClose={onClose}>
        <Notice tone="warn">Add a general trainer in Settings first.</Notice>
      </Dialog>
    );
  }
  return (
    <Dialog title={member ? `Assign a trainer to ${member.full_name}` : "Assign a trainer"} onClose={days ? onDone : onClose}>
      {days ? (
        <div className="flex flex-col gap-4">
          <Notice tone="good">
            {member!.full_name} has this slot on {days} {days === 1 ? "day" : "days"} in the next month. New days are added automatically.
          </Notice>
          <Button onClick={onDone}>Done</Button>
        </div>
      ) : member ? (
        <Form
          submit="Assign trainer"
          onCancel={onClose}
          onSave={async (values) => {
            const saved = await api<{ days: number }>(`${gym}/assignments`, { body: { ...values, member_id: member.id } });
            setDays(saved.days);
          }}
        >
          <p className="text-sm text-muted">The member keeps this time on every day the trainer works, until their membership ends. No fee is added.</p>
          <Select label="Trainer" name="coach_id">
            {coaches.map((coach) => (
              <option key={coach.id} value={coach.id}>
                {coach.display_name}
              </option>
            ))}
          </Select>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Time" name="start_time" type="time" step={300} required />
            <Field label="From" name="starts_on" type="date" min={today()} defaultValue={addDays(today(), 1)} required />
          </div>
        </Form>
      ) : (
        <MemberPicker onPick={setMember} />
      )}
    </Dialog>
  );
}

function Assignments({ version, onChange }: { version: number; onChange: () => void }) {
  const gym = useGymPath();
  const assignments = useApi<Assignment[]>(`${gym}/assignments?v=${version}`);
  return (
    <Section>
      <Loaded from={assignments}>
        {(list) =>
          list.length === 0 ? (
            <Empty>No member has an assigned trainer.</Empty>
          ) : (
            <Rows>
              {list.map((item) => (
                <Row key={item.id} wide title={`${item.member_name} with ${item.coach_name}`} note={`Daily at ${clock(item.start_time)} since ${day(item.starts_on)}`}>
                  <ActionButton
                    look="plain"
                    confirm={{ title: "End this daily slot?", text: `${item.member_name}'s coming sessions are cancelled.`, yes: "End daily slot", no: "Keep daily slot" }}
                    action={async () => {
                      await api(`${gym}/assignments/${item.id}/end`, { method: "POST" });
                      onChange();
                    }}
                  >
                    End daily slot
                  </ActionButton>
                </Row>
              ))}
            </Rows>
          )
        }
      </Loaded>
    </Section>
  );
}

function AllBookings({ version, onChange }: { version: number; onChange: () => void }) {
  const bookings = useApi<Series[]>(`${useGymPath()}/bookings?v=${version}`);
  return (
    <Section>
      <Loaded from={bookings}>{(list) => <Bookings list={list} showMember onChange={onChange} />}</Loaded>
    </Section>
  );
}

export default function SchedulePage() {
  const gym = useGymPath();
  const coaches = useApi<Coach[]>(`${gym}/coaches`);
  const settings = useApi<GymSettings>(`${gym}/settings`);
  const included = settings.data?.pt_fee_mode === "included"; // nothing to request then
  const [tab, setTab] = useState("calendar");
  const [coachId, setCoachId] = useState("");
  const [open, setOpen] = useState<"book" | "assign">();
  const [version, setVersion] = useState(0);
  const refresh = () => {
    setOpen(undefined);
    setVersion((n) => n + 1);
  };
  return (
    <Page
      title="Schedule"
      actions={
        <>
          <Button onClick={() => setOpen("book")}>Book training</Button>
          <Button look="secondary" onClick={() => setOpen("assign")}>
            Assign trainer
          </Button>
        </>
      }
    >
      <Tabs items={TABS.filter((item) => item.value !== "requests" || !included)} value={tab} onChange={setTab} />
      <Loaded from={coaches}>
        {(all) => {
          const working = all.filter((coach) => coach.is_active);
          if (working.length === 0) return <Empty>Add coaches in Settings to use the schedule.</Empty>;
          const chosen = coachId || (tab === "hours" ? working[0].id : "");
          const number = working.find((coach) => coach.id === chosen)?.contact_phone;
          return (
            <>
              {(tab === "calendar" || tab === "hours") && (
                <div className="max-w-xs">
                  <Select label="Coach" value={chosen} onChange={(event) => setCoachId(event.target.value)}>
                    {tab === "calendar" && <option value="">All coaches</option>}
                    {working.map((coach) => (
                      <option key={coach.id} value={coach.id}>
                        {coach.display_name}
                      </option>
                    ))}
                  </Select>
                  {chosen && (
                    <p className="mt-2 text-sm text-muted">
                      {number ? (
                        <>
                          Contact number:{" "}
                          <a href={`tel:${number}`} className="font-semibold text-ink underline">
                            {phone(number)}
                          </a>
                        </>
                      ) : (
                        "This coach has not saved a contact number."
                      )}
                    </p>
                  )}
                </div>
              )}
              {tab === "calendar" && <LeftMembers onChange={refresh} />}
              {tab === "calendar" && <Calendar coachId={chosen || undefined} version={version} />}
              {tab === "bookings" && <AllBookings version={version} onChange={refresh} />}
              {tab === "requests" && <AllRequests />}
              {tab === "trainers" && <Assignments version={version} onChange={refresh} />}
              {tab === "hours" && <CoachHours key={chosen} coachId={chosen} />}
              {open === "assign" && <AssignDialog coaches={working.filter((coach) => coach.coach_type !== "personal")} onClose={() => setOpen(undefined)} onDone={refresh} />}
            </>
          );
        }}
      </Loaded>
      {open === "book" && <BookDialog onClose={() => setOpen(undefined)} onDone={refresh} />}
    </Page>
  );
}
