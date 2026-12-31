"use client";

import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { ChangeCoachDialog } from "@/components/schedule/changes";
import { MemberPicker } from "@/components/schedule/member-picker";
import { ActionButton, Badge, Button, Section, Dialog, Empty, Field, Form, Loaded, Row, Rows, Select, type Tone } from "@/components/ui";
import { api } from "@/lib/api";
import { addDays, day, dayTime, rupees, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Coach, MemberRow, TrainingRequest } from "@/lib/types";

const STATUS: Record<TrainingRequest["status"], { label: string; tone: Tone }> = {
  waiting_payment: { label: "Waiting for payment", tone: "warn" },
  waiting_approval: { label: "Waiting for approval", tone: "info" },
  approved: { label: "Approved", tone: "good" },
  rejected: { label: "Rejected", tone: "bad" },
  withdrawn: { label: "Withdrawn", tone: "quiet" },
};

/** Still waiting for payment or the owner. */
const isOpen = (request: TrainingRequest) => request.status === "waiting_payment" || request.status === "waiting_approval";

function note(request: TrainingRequest): string {
  const parts = [];
  if (request.requested_at) parts.push(`Requested ${dayTime(request.requested_at)}`);
  if (request.decided_at) parts.push(`${request.starts_on ? "Approved" : STATUS[request.status].label} ${dayTime(request.decided_at)}`);
  if (request.starts_on) parts.push(`${day(request.starts_on)} to ${day(request.ends_on)}`);
  if (request.fee) parts.push(`${rupees(request.paid ?? 0)} of ${rupees(request.fee)} paid`);
  if (request.reject_reason) parts.push(`reason: ${request.reject_reason}`);
  return parts.join(" · ");
}

function RejectDialog({ request, onClose, onDone }: { request: TrainingRequest; onClose: () => void; onDone: () => void }) {
  const gym = useGymPath();
  return (
    <Dialog title={`Reject ${request.member_name}`} onClose={onClose}>
      <Form
        submit="Reject request"
        onCancel={onClose}
        onSave={async (values) => {
          await api(`${gym}/training-requests/${request.id}/reject`, { body: { reason: values.reason } });
          onDone();
        }}
      >
        <p className="text-sm text-muted">
          {request.paid ? "The money received stays recorded. You can still approve this request later." : "Nothing is paid yet, so the training fee is removed."}
        </p>
        <Field label="Reason, shown to the member" name="reason" minLength={3} maxLength={300} required />
      </Form>
    </Dialog>
  );
}

/** Requests with their status. Only the owner can approve or reject them. */
export function RequestList({ list, onChange }: { list: TrainingRequest[]; onChange: () => void }) {
  const gym = useGymPath();
  const { role } = useMe();
  const [rejecting, setRejecting] = useState<TrainingRequest>();
  const [moving, setMoving] = useState<TrainingRequest>();
  if (list.length === 0) return <Empty>No training requests yet.</Empty>;
  return (
    <>
      <Rows>
        {list.map((request) => {
          const who = { member: request.coach_name, coach: request.member_name }[role as string] ?? `${request.member_name} with ${request.coach_name}`;
          const open = isOpen(request) && !request.starts_on;
          const running = request.starts_on && request.ends_on! >= today();
          const canApprove = request.status === "waiting_approval" || (request.status === "rejected" && request.fee_paid);
          return (
            <Row key={request.id} wide={role === "owner"} title={who} note={note(request)} end={<Badge tone={STATUS[request.status].tone}>{STATUS[request.status].label}</Badge>}>
              {role === "owner" && (canApprove || open || running) && (
                <>
                  {canApprove && (
                    <ActionButton
                      action={async () => {
                        await api(`${gym}/training-requests/${request.id}/approve`, { method: "POST" });
                        onChange();
                      }}
                    >
                      Approve
                    </ActionButton>
                  )}
                  {open && (
                    <Button look="plain" onClick={() => setRejecting(request)}>
                      Reject
                    </Button>
                  )}
                  {running && (
                    <Button look="plain" onClick={() => setMoving(request)}>
                      Change coach
                    </Button>
                  )}
                </>
              )}
              {role === "member" && open && !request.paid && (
                <ActionButton
                  look="plain"
                  confirm={{
                    title: `Withdraw your request for ${request.coach_name}?`,
                    text: request.fee ? `The fee of ${rupees(request.fee)} is taken off your dues. You can ask again later.` : "You can ask again later.",
                    yes: "Withdraw request",
                    no: "Keep request",
                  }}
                  action={async () => {
                    await api(`${gym}/training-requests/${request.id}/withdraw`, { method: "POST" });
                    onChange();
                  }}
                >
                  Withdraw request
                </ActionButton>
              )}
            </Row>
          );
        })}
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
      {rejecting && (
        <RejectDialog
          request={rejecting}
          onClose={() => setRejecting(undefined)}
          onDone={() => {
            setRejecting(undefined);
            onChange();
          }}
        />
      )}
    </>
  );
}

/** Why this member cannot request this coach now. The database checks the same. */
function refusal(requests: TrainingRequest[], coach: Coach): string | undefined {
  const theirs = requests.filter((request) => request.coach_id === coach.id);
  const until = theirs.map((request) => request.ends_on ?? "").sort().at(-1);
  if (until && today() < addDays(until, -6)) {
    return `Training with ${coach.display_name} is approved until ${day(until)}. The next month can be requested from ${day(addDays(until, -6))}.`;
  }
  if (theirs.some((request) => isOpen(request) && !request.starts_on)) return `There is already an open request for ${coach.display_name}.`;
  if (theirs.some((request) => request.status === "rejected" && request.paid)) return `The owner can still approve the earlier request for ${coach.display_name}.`;
}

/** Without a memberId, members ask for themselves. The fee is named and confirmed before it is added. */
export function RequestForm({ memberId, requests, onDone }: { memberId?: string; requests: TrainingRequest[]; onDone: () => void }) {
  const gym = useGymPath();
  const coaches = useApi<Coach[]>(`${gym}/coaches`);
  const [chosen, setChosen] = useState<Coach>();
  if (chosen) {
    const fee = chosen.monthly_pt_fee;
    return (
      <Form
        key="confirm"
        submit={fee ? `Add ${rupees(fee)} and request` : "Confirm request"}
        onCancel={() => setChosen(undefined)}
        onSave={async () => {
          await api(`${gym}/training-requests`, { body: { coach_id: chosen.id, member_id: memberId ?? null } });
          setChosen(undefined);
          onDone();
        }}
      >
        <p>
          One month of training with {chosen.display_name}.{" "}
          {fee ? `${rupees(fee)} is added to the dues now.` : "There is no fee."}
        </p>
        <p className="text-sm text-muted">To change the time of a session that is already booked, use Reschedule on that session instead. It is free.</p>
      </Form>
    );
  }
  return (
    <Loaded from={coaches}>
      {(all) => {
        const trainers = all.filter((coach) => coach.is_active && coach.coach_type !== "general");
        if (trainers.length === 0) return <Empty>No personal trainer is available yet.</Empty>;
        const free = trainers.filter((coach) => !refusal(requests, coach));
        return (
          <div className="flex flex-col gap-4">
            {trainers.map((coach) => {
              const reason = refusal(requests, coach);
              return (
                reason && (
                  <p key={coach.id} className="text-sm text-muted">
                    {reason}
                  </p>
                )
              );
            })}
            {free.length > 0 && (
              <Form submit="Request training" onSave={async (values) => setChosen(free.find((coach) => coach.id === values.trainer))}>
                <Select label="Personal trainer" name="trainer">
                  {free.map((coach) => (
                    <option key={coach.id} value={coach.id}>
                      {coach.display_name} · {rupees(coach.monthly_pt_fee)}
                    </option>
                  ))}
                </Select>
                <p className="text-sm text-muted">
                  The fee for one month is added to the dues and paid at the desk. Sessions can be booked once the owner has approved it.
                </p>
              </Form>
            )}
          </div>
        );
      }}
    </Loaded>
  );
}

/** Every request in the gym, for the owner and staff. */
export function AllRequests() {
  const requests = useApi<TrainingRequest[]>(`${useGymPath()}/training-requests`);
  const [adding, setAdding] = useState(false);
  const [member, setMember] = useState<MemberRow>();
  const close = () => {
    setAdding(false);
    setMember(undefined);
  };
  return (
    <Section
      title="Training requests"
      actions={
        <Button look="secondary" onClick={() => setAdding(true)}>
          New request
        </Button>
      }
    >
      <Loaded from={requests}>{(list) => <RequestList list={list} onChange={requests.reload} />}</Loaded>
      {adding && (
        <Dialog title={member ? `Request training for ${member.full_name}` : "Request training"} onClose={close}>
          {member ? (
            <RequestForm
              memberId={member.id}
              requests={(requests.data ?? []).filter((request) => request.member_id === member.id)}
              onDone={() => {
                close();
                requests.reload();
              }}
            />
          ) : (
            <MemberPicker onPick={setMember} />
          )}
        </Dialog>
      )}
    </Section>
  );
}
