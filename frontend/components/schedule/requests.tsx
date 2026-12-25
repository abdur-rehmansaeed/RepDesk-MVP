"use client";

import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { MemberPicker } from "@/components/schedule/member-picker";
import { ActionButton, Badge, Button, Card, Dialog, Empty, Field, Form, Loaded, Row, Rows, Select, type Tone } from "@/components/ui";
import { api } from "@/lib/api";
import { day, rupees } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { BookingOptions, Coach, MemberRow, TrainingRequest } from "@/lib/types";

const STATUS: Record<TrainingRequest["status"], { label: string; tone: Tone }> = {
  waiting_payment: { label: "Waiting for payment", tone: "warn" },
  waiting_approval: { label: "Waiting for approval", tone: "info" },
  approved: { label: "Approved", tone: "good" },
  rejected: { label: "Rejected", tone: "bad" },
};

function note(request: TrainingRequest): string {
  const parts = [`Requested ${day(request.requested_at)}`];
  if (request.starts_on) parts.push(`approved ${day(request.starts_on)} to ${day(request.ends_on)}`);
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
  if (list.length === 0) return <Empty>No training requests yet.</Empty>;
  return (
    <>
      <Rows>
        {list.map((request) => {
          const who = { member: request.coach_name, coach: request.member_name }[role as string] ?? `${request.member_name} with ${request.coach_name}`;
          const open = !request.starts_on && request.status !== "rejected";
          const canApprove = request.status === "waiting_approval" || (request.status === "rejected" && request.fee_paid);
          return (
            <Row key={request.id} title={who} note={note(request)} end={<Badge tone={STATUS[request.status].tone}>{STATUS[request.status].label}</Badge>}>
              {role === "owner" && (canApprove || open) && (
                <>
                  {canApprove && (
                    <ActionButton
                      look="primary"
                      action={async () => {
                        await api(`${gym}/training-requests/${request.id}/approve`, { method: "POST" });
                        onChange();
                      }}
                    >
                      Approve
                    </ActionButton>
                  )}
                  {open && (
                    <Button look="danger" onClick={() => setRejecting(request)}>
                      Reject
                    </Button>
                  )}
                </>
              )}
            </Row>
          );
        })}
      </Rows>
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

/** Without a memberId, members ask for themselves. */
function RequestForm({ memberId, onDone }: { memberId?: string; onDone: () => void }) {
  const gym = useGymPath();
  const coaches = useApi<Coach[]>(`${gym}/coaches`);
  return (
    <Loaded from={coaches}>
      {(all) => {
        const trainers = all.filter((coach) => coach.is_active && coach.coach_type !== "general");
        if (trainers.length === 0) return <Empty>No personal trainer is available yet.</Empty>;
        return (
          <Form
            submit="Request training"
            onSave={async (values) => {
              await api(`${gym}/training-requests`, { body: { coach_id: values.trainer, member_id: memberId ?? null } });
              onDone();
            }}
          >
            <Select label="Personal trainer" name="trainer">
              {trainers.map((coach) => (
                <option key={coach.id} value={coach.id}>
                  {coach.display_name} · {rupees(coach.monthly_pt_fee)}
                </option>
              ))}
            </Select>
            <p className="text-sm text-muted">
              The fee for one month is added to the dues and paid at the desk. Sessions can be booked once the owner has approved it.
            </p>
          </Form>
        );
      }}
    </Loaded>
  );
}

/** The member's own requests. Not shown in gyms where training is part of the plan. */
export function MyRequests() {
  const gym = useGymPath();
  const options = useApi<BookingOptions>(`${gym}/booking/options`);
  const requests = useApi<TrainingRequest[]>(`${gym}/training-requests`);
  if (!options.data?.separate_fee) return null;
  return (
    <Card title="Request a personal trainer">
      <Loaded from={requests}>{(list) => (list.length > 0 ? <RequestList list={list} onChange={requests.reload} /> : null)}</Loaded>
      <div className="mt-3">
        <RequestForm onDone={requests.reload} />
      </div>
    </Card>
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
    <Card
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
    </Card>
  );
}
