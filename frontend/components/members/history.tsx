"use client";

import type { ReactNode } from "react";

import { chargeName } from "@/components/members/status";
import { Badge, Section, Empty, Row, Rows } from "@/components/ui";
import { day, dayTime, rupees } from "@/lib/format";
import type { Charge, MemberProfile, Membership, Payment } from "@/lib/types";

function discount(charge: Charge): string {
  if (!charge.discount_amount) return "";
  const when = charge.discounted_at ? `, ${dayTime(charge.discounted_at)}` : "";
  return ` · ${rupees(charge.discount_amount)} off: ${charge.discount_reason}${when}`;
}

/** Only the day is known for an imported payment. */
const received = (payment: Payment) => (payment.imported ? `${day(payment.received_at)} · imported` : dayTime(payment.received_at));

/** A member's memberships, fees and payments. The desk adds its actions; everyone else only reads. */
export function History({
  member,
  receiptHref,
  membershipActions,
  chargeActions,
  paymentActions,
}: {
  member: MemberProfile;
  receiptHref?: (payment: Payment) => string;
  membershipActions?: (membership: Membership) => ReactNode;
  chargeActions?: (charge: Charge) => ReactNode;
  paymentActions?: (payment: Payment) => ReactNode;
}) {
  return (
    <div className="grid items-start gap-x-10 gap-y-8 lg:grid-cols-2">
      <Section title="Fees">
        {member.charges.length === 0 ? (
          <Empty>No fees yet.</Empty>
        ) : (
          <Rows>
            {member.charges.map((charge) => (
              <Row
                key={charge.id}
                title={chargeName(charge)}
                note={
                  charge.voided_at
                    ? `Voided ${dayTime(charge.voided_at)}: ${charge.void_reason}`
                    : `Due ${day(charge.due_on)}${discount(charge)}`
                }
                end={
                  <span className="flex flex-col items-end gap-1">
                    <span className={charge.voided_at ? "line-through" : "font-semibold"}>
                      {rupees(charge.amount - charge.discount_amount)}
                    </span>
                    {charge.voided_at ? (
                      <Badge>Voided</Badge>
                    ) : charge.owed === 0 ? (
                      <Badge tone="good">Paid</Badge>
                    ) : (
                      <Badge tone="warn">{rupees(charge.owed)} due</Badge>
                    )}
                  </span>
                }
              >
                {!charge.voided_at && chargeActions?.(charge)}
              </Row>
            ))}
          </Rows>
        )}
      </Section>
      <div className="flex min-w-0 flex-col gap-8">
        <Section title="Payments">
          {member.payments.length === 0 ? (
            <Empty>No payments yet.</Empty>
          ) : (
            <Rows>
              {member.payments.map((payment) => (
                <Row
                  key={payment.id}
                  title={`Receipt ${payment.receipt_no}`}
                  note={
                    payment.voided_at
                      ? `${received(payment)} · Voided ${dayTime(payment.voided_at)}: ${payment.void_reason}`
                      : received(payment)
                  }
                  href={receiptHref?.(payment)}
                  end={<span className={payment.voided_at ? "line-through" : "font-semibold"}>{rupees(payment.amount)}</span>}
                >
                  {!payment.voided_at && paymentActions?.(payment)}
                </Row>
              ))}
            </Rows>
          )}
        </Section>
        <Section title="Memberships">
          {member.memberships.length === 0 ? (
            <Empty>No memberships yet.</Empty>
          ) : (
            <Rows>
              {member.memberships.map((membership) => (
                <Row
                  key={membership.id}
                  title={membership.plan_name}
                  note={
                    membership.cancelled_at
                      ? `Cancelled ${dayTime(membership.cancelled_at)}: ${membership.cancel_reason}`
                      : `${day(membership.starts_on)} to ${day(membership.expires_on)}`
                  }
                  end={<span className="font-semibold">{rupees(membership.agreed_fee)}</span>}
                >
                  {!membership.cancelled_at && membershipActions?.(membership)}
                </Row>
              ))}
            </Rows>
          )}
        </Section>
      </div>
    </div>
  );
}
