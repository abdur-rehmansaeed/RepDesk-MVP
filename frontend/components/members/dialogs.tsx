"use client";

import { useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { CHARGE_KINDS } from "@/components/members/status";
import { Check, Dialog, Field, Form, Loaded, Notice, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { day, rupees, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { MemberProfile, RenewalOptions } from "@/lib/types";

type Props = { member: MemberProfile; onClose: () => void; onSaved: (paymentId?: string | null) => void };

/** Starts or renews a membership and takes the cash in one step. */
export function RenewDialog(props: Props) {
  const gym = useGymPath();
  const options = useApi<RenewalOptions>(`${gym}/members/${props.member.id}/renewal`);
  return (
    <Dialog title={options.data?.is_new === false ? "Renew membership" : "Start membership"} onClose={props.onClose}>
      <Loaded from={options}>
        {(data) =>
          data.plans.length === 0 ? (
            <Notice tone="warn">Add a plan in Settings first.</Notice>
          ) : (
            <RenewForm {...props} options={data} />
          )
        }
      </Loaded>
    </Dialog>
  );
}

function RenewForm({ member, options, onClose, onSaved }: Props & { options: RenewalOptions }) {
  const gym = useGymPath();
  const isOwner = useMe().role === "owner";
  // Made once, so pressing the button twice or retrying cannot record it twice.
  const [key] = useState(() => crypto.randomUUID());
  const [planId, setPlanId] = useState(
    options.plans.find((plan) => plan.id === options.current_plan_id)?.id ?? options.plans[0].id,
  );
  const [admission, setAdmission] = useState(options.is_new);
  const [startsOn, setStartsOn] = useState("");
  const [discount, setDiscount] = useState(0);
  const [received, setReceived] = useState<string>();
  const plan = options.plans.find((option) => option.id === planId)!;
  const total = options.owed + plan.fee + (admission ? plan.admission_fee : 0) - discount;

  return (
    <Form
      submit={options.is_new ? "Start membership" : "Renew membership"}
      onCancel={onClose}
      onSave={async (values) => {
        const saved = await api<{ payment_id: string | null }>(`${gym}/members/${member.id}/memberships`, {
          body: {
            key,
            plan_id: planId,
            starts_on: startsOn || null,
            with_admission: admission && plan.admission_fee > 0,
            amount_received: Number(received ?? total),
            discount,
            discount_reason: values.discount_reason || null,
          },
        });
        onSaved(saved.payment_id);
      }}
    >
      <Select label="Plan" value={planId} onChange={(event) => setPlanId(event.target.value)}>
        {options.plans.map((option) => (
          <option key={option.id} value={option.id}>
            {option.name} · {rupees(option.fee)}
          </option>
        ))}
      </Select>
      {startsOn ? (
        <Field label="Start date" type="date" value={startsOn} onChange={(event) => setStartsOn(event.target.value)} />
      ) : (
        <p>
          <strong className="font-semibold">
            {day(options.starts_on)} to {day(plan.expires_on)}
          </strong>{" "}
          <button type="button" className="min-h-11 font-semibold underline underline-offset-4" onClick={() => setStartsOn(options.starts_on)}>
            Change start
          </button>
        </p>
      )}
      {plan.admission_fee > 0 && (
        <Check
          label={`Add admission fee (${rupees(plan.admission_fee)})`}
          checked={admission}
          onChange={(event) => setAdmission(event.target.checked)}
        />
      )}
      {isOwner && (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field
            label="Discount (Rs)"
            type="number"
            min={0}
            max={plan.fee}
            value={discount}
            onChange={(event) => setDiscount(Number(event.target.value))}
          />
          {discount > 0 && <Field label="Reason for discount" name="discount_reason" minLength={3} required />}
        </div>
      )}
      <Field
        label="Cash received (Rs)"
        type="number"
        min={0}
        max={total}
        value={received ?? total}
        onChange={(event) => setReceived(event.target.value)}
        hint={`Total due: ${rupees(total)}${options.owed ? `, including ${rupees(options.owed)} from before` : ""}`}
        required
      />
    </Form>
  );
}

export function PaymentDialog({ member, onClose, onSaved }: Props) {
  const gym = useGymPath();
  const [key] = useState(() => crypto.randomUUID());
  return (
    <Dialog title="Take payment" onClose={onClose}>
      <Form
        submit="Save payment"
        onCancel={onClose}
        onSave={async (values) => {
          const body = { key, amount: Number(values.amount) };
          onSaved((await api<{ payment_id: string }>(`${gym}/members/${member.id}/payments`, { body })).payment_id);
        }}
      >
        <Field
          label="Cash received (Rs)"
          name="amount"
          type="number"
          min={1}
          max={member.balance}
          defaultValue={member.balance}
          hint={`${member.full_name} owes ${rupees(member.balance)}. Oldest fees are paid first.`}
          required
        />
      </Form>
    </Dialog>
  );
}

export function FreezeDialog({ member, onClose, onSaved }: Props) {
  const gym = useGymPath();
  return (
    <Dialog title="Freeze membership" onClose={onClose}>
      <Form
        submit="Freeze"
        onCancel={onClose}
        onSave={async (values) => {
          await api(`${gym}/memberships/${member.current_membership_id}/freeze`, {
            body: { ...values, reason: values.reason || null },
          });
          onSaved();
        }}
      >
        <div className="grid grid-cols-2 gap-3">
          <Field label="From" name="starts_on" type="date" min={today()} defaultValue={today()} required />
          <Field label="Last frozen day" name="ends_on" type="date" min={today()} required />
        </div>
        <Field label="Reason (optional)" name="reason" />
        <p className="text-sm text-muted">The expiry date moves later by the same number of days.</p>
      </Form>
    </Dialog>
  );
}

export function ChargeDialog({ member, onClose, onSaved }: Props) {
  const gym = useGymPath();
  return (
    <Dialog title="Add a fee" onClose={onClose}>
      <Form
        submit="Add fee"
        onCancel={onClose}
        onSave={async (values) => {
          await api(`${gym}/members/${member.id}/charges`, {
            body: { ...values, amount: Number(values.amount), description: values.description || null },
          });
          onSaved();
        }}
      >
        <Select label="Fee for" name="kind">
          <option value="personal_training">{CHARGE_KINDS.personal_training}</option>
          <option value="admission">{CHARGE_KINDS.admission}</option>
        </Select>
        <Field label="Note (optional)" name="description" />
        <div className="grid grid-cols-2 gap-3">
          <Field label="Amount (Rs)" name="amount" type="number" min={1} required />
          <Field label="Due on" name="due_on" type="date" defaultValue={today()} required />
        </div>
      </Form>
    </Dialog>
  );
}

export function EditDialog({ member, onClose, onSaved }: Props) {
  const gym = useGymPath();
  return (
    <Dialog title="Edit details" onClose={onClose}>
      <Form
        submit="Save details"
        onCancel={onClose}
        onSave={async (values) => {
          const consent = values.whatsapp_consent === "on";
          await api(`${gym}/members/${member.id}`, { method: "PUT", body: { ...values, whatsapp_consent: consent } });
          onSaved();
        }}
      >
        <Field label="Full name" name="full_name" defaultValue={member.full_name} required />
        <Field
          label="Mobile number"
          name="phone"
          type="tel"
          defaultValue={member.phone?.replace("+92", "0")}
          hint={member.has_login ? "They sign in with this number, so their login changes too." : undefined}
          required
        />
        <Field label="Joined on" name="joined_on" type="date" defaultValue={member.joined_on} required />
        <Check label="Agreed to WhatsApp messages" name="whatsapp_consent" defaultChecked={member.can_message} />
      </Form>
    </Dialog>
  );
}

/** Asks for a reason, and for an amount when one is needed. Used for voids, discounts and cancelling. */
export function ReasonDialog({
  title,
  note,
  submit,
  cancel,
  amount,
  onSave,
  onClose,
}: {
  title: string;
  note: string;
  submit: string;
  cancel?: string;
  amount?: { label: string; value: number; max: number };
  onSave: (values: { reason: string; amount: number }) => Promise<unknown>;
  onClose: () => void;
}) {
  return (
    <Dialog title={title} onClose={onClose}>
      <Form submit={submit} onCancel={onClose} cancel={cancel} onSave={(values) => onSave({ reason: values.reason, amount: Number(values.amount) })}>
        <p className="text-sm text-muted">{note}</p>
        {amount && (
          <Field label={amount.label} name="amount" type="number" min={0} max={amount.max} defaultValue={amount.value} required />
        )}
        <Field label="Reason" name="reason" minLength={3} maxLength={300} required />
      </Form>
    </Dialog>
  );
}
