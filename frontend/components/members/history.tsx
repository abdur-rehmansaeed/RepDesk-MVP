"use client";

import type { ReactNode } from "react";

import { chargeName } from "@/components/members/status";
import { Badge, Card, Empty, Row, Rows } from "@/components/ui";
import { day, rupees } from "@/lib/format";
import type { Charge, MemberProfile, Membership, Payment } from "@/lib/types";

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
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Fees">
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
                    ? `Voided: ${charge.void_reason}`
                    : `Due ${day(charge.due_on)}${charge.discount_amount ? ` · ${rupees(charge.discount_amount)} off: ${charge.discount_reason}` : ""}`
                }
                end={
                  <span className="flex flex-col items-end gap-1">
                    <span className={charge.voided_at ? "line-through" : ""}>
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
      </Card>
      <Card title="Payments">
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
                    ? `Voided: ${payment.void_reason}`
                    : `${day(payment.received_at)}${payment.imported ? " · imported" : ""}`
                }
                href={receiptHref?.(payment)}
                end={<span className={payment.voided_at ? "line-through" : "font-semibold"}>{rupees(payment.amount)}</span>}
              >
                {!payment.voided_at && paymentActions?.(payment)}
              </Row>
            ))}
          </Rows>
        )}
      </Card>
      <Card title="Memberships">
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
                    ? `Cancelled: ${membership.cancel_reason}`
                    : `${day(membership.starts_on)} to ${day(membership.expires_on)}`
                }
                end={rupees(membership.agreed_fee)}
              >
                {!membership.cancelled_at && membershipActions?.(membership)}
              </Row>
            ))}
          </Rows>
        )}
      </Card>
    </div>
  );
}
