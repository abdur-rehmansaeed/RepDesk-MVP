"use client";

import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { StatusBadge } from "@/components/members/status";
import { Badge, Button, ButtonLink, Section, Dialog, Empty, Field, Form, Loaded, Notice, Page, Row, Rows, Select, TempPassword } from "@/components/ui";
import { api } from "@/lib/api";
import { day, dayTime, phone, rupees, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { NewLogin, Plan, SignupRequest } from "@/lib/types";

type Approved = { member_id: string; payment_id: string | null; login: NewLogin | null };

function Approve({ request, onClose }: { request: SignupRequest; onClose: () => void }) {
  const gym = useGymPath();
  const me = useMe();
  const known = request.same_phone;
  const [choice, setChoice] = useState(known[0]?.id ?? "new");
  const [discount, setDiscount] = useState(0);
  const [received, setReceived] = useState<string>();
  const [done, setDone] = useState<Approved>();
  const renewing = known.some((member) => member.id === choice);
  // Only for an archived plan. Otherwise the visitor's own choice stands.
  const plans = useApi<Plan[]>(request.plan_archived ? `${gym}/plans` : null).data?.filter((plan) => !plan.archived);
  const [planId, setPlanId] = useState("");
  const plan = request.plan_archived ? (plans?.find((option) => option.id === planId) ?? { fee: 0, admission_fee: 0 }) : request;
  const total = plan.fee + (renewing ? 0 : plan.admission_fee) - discount;

  if (done) {
    return (
      <Dialog title={`${request.full_name} is a member`} onClose={onClose}>
        <div className="flex flex-col gap-4">
          {done.login && <TempPassword name={request.full_name} login={done.login.login} password={done.login.temp_password} />}
          <div className="flex flex-wrap gap-2">
            {done.payment_id && <ButtonLink href={`/${me.gym_slug}/fees/receipts/${done.payment_id}`}>Open receipt</ButtonLink>}
            <ButtonLink look="secondary" href={`/${me.gym_slug}/members/${done.member_id}`}>
              Open member
            </ButtonLink>
          </div>
        </div>
      </Dialog>
    );
  }
  return (
    <Dialog title={`Approve ${request.full_name}`} onClose={onClose}>
      <Form
        submit="Approve signup"
        onCancel={onClose}
        onSave={async (values) => {
          const body = {
            kind: renewing ? "renew" : choice,
            member_id: renewing ? choice : null,
            created_at: request.created_at,
            plan_id: planId || null,
            amount_received: Number(received ?? total),
            discount,
            discount_reason: values.discount_reason || null,
          };
          setDone(await api<Approved>(`${gym}/signups/${request.id}/approve`, { body }));
        }}
      >
        <p className="text-sm text-muted">
          {request.plan_name} from {renewing ? "their next renewal date" : day(request.starts_on > today() ? request.starts_on : today())}
        </p>
        {request.plan_archived && (
          <Select
            label="Plan"
            hint={`${request.plan_name} is archived, so choose another plan with them.`}
            value={planId}
            onChange={(event) => setPlanId(event.target.value)}
            required
          >
            <option value="">Choose a plan</option>
            {plans?.map((option) => (
              <option key={option.id} value={option.id}>
                {option.name} · {rupees(option.fee)}
              </option>
            ))}
          </Select>
        )}
        {known.length > 0 && (
          <Select label="This number is already used" value={choice} onChange={(event) => setChoice(event.target.value)}>
            {known.map((member) => (
              <option key={member.id} value={member.id}>
                Renew {member.full_name}
              </option>
            ))}
            <option value="family">Add {request.full_name} as a new member, without a login</option>
          </Select>
        )}
        {!request.plan_archived && request.quoted_fee !== request.fee + request.admission_fee && (
          <Notice tone="warn">The form showed {rupees(request.quoted_fee)}. The plan&apos;s price has changed since.</Notice>
        )}
        {me.role === "owner" && (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Discount (Rs)" type="number" min={0} max={plan.fee} value={discount} onChange={(event) => setDiscount(Number(event.target.value))} />
            {discount > 0 && <Field label="Reason for discount" name="discount_reason" minLength={3} required />}
          </div>
        )}
        <Field
          label="Cash received (Rs)"
          type="number"
          min={total > 0 ? 1 : 0}
          max={renewing ? undefined : total}
          value={received ?? total}
          onChange={(event) => setReceived(event.target.value)}
          hint={`Total: ${rupees(total)}${!renewing && plan.admission_fee ? `, including ${rupees(plan.admission_fee)} admission` : ""}`}
          required
        />
      </Form>
    </Dialog>
  );
}

function Reject({ request, onClose }: { request: SignupRequest; onClose: () => void }) {
  const gym = useGymPath();
  return (
    <Dialog title={`Reject ${request.full_name}`} onClose={onClose}>
      <Form
        submit="Reject signup"
        onCancel={onClose}
        onSave={async (values) => {
          await api(`${gym}/signups/${request.id}/reject`, { body: { reason: values.reason || null } });
          onClose();
        }}
      >
        <Field label="Reason (optional)" name="reason" minLength={3} maxLength={300} />
      </Form>
    </Dialog>
  );
}

export default function SignupsPage() {
  const me = useMe();
  const signups = useApi<SignupRequest[]>(`${useGymPath()}/signups`);
  const [open, setOpen] = useState<{ request: SignupRequest; action: "approve" | "reject" }>();
  // The list is read again each time, because a visitor may have changed their request.
  const close = () => {
    setOpen(undefined);
    signups.reload();
  };
  return (
    <Page
      title="Signup requests"
      note="From people who scanned your poster. Requests close after 7 days."
      actions={
        <ButtonLink look="secondary" href={`/${me.gym_slug}/members/poster`}>
          Print posters
        </ButtonLink>
      }
    >
      <Section>
        <Loaded from={signups}>
          {(list) =>
            list.length === 0 ? (
              <Empty>No requests are waiting.</Empty>
            ) : (
              <Rows>
                {list.map((request) => (
                  <Row
                    key={request.id}
                    wide
                    title={request.full_name}
                    note={
                      <>
                        {phone(request.phone)} · {request.plan_name}
                        {request.plan_archived && " (archived)"} from {day(request.starts_on)}
                        <span className="block">Sent {dayTime(request.created_at)}</span>
                        {request.same_phone.map((member) => (
                          <span key={member.id} className="block">
                            <Badge tone="warn">Number in use</Badge> {member.full_name} <StatusBadge status={member.status} />
                          </span>
                        ))}
                      </>
                    }
                    end={<span className="font-semibold">{rupees(request.quoted_fee)}</span>}
                  >
                    <Button look="secondary" onClick={() => setOpen({ request, action: "approve" })}>
                      Approve signup
                    </Button>
                    <Button look="plain" onClick={() => setOpen({ request, action: "reject" })}>
                      Reject signup
                    </Button>
                  </Row>
                ))}
              </Rows>
            )
          }
        </Loaded>
      </Section>
      {open?.action === "approve" && <Approve request={open.request} onClose={close} />}
      {open?.action === "reject" && <Reject request={open.request} onClose={close} />}
    </Page>
  );
}
