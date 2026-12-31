import type { ReactNode } from "react";

import { StatusBadge } from "@/components/members/status";
import { Card } from "@/components/ui";
import { day, phone, rupees } from "@/lib/format";
import type { MemberProfile } from "@/lib/types";

/** The first thing to see on a member's page: is it running, until when, what is owed, and what to do about it. */
export function Summary({ member, actions }: { member: MemberProfile; actions?: ReactNode }) {
  const past = !!member.expires_on && (member.status === "grace" || member.status === "expired");
  const big = "font-head text-[1.75rem] leading-tight font-semibold tabular-nums whitespace-nowrap sm:text-[2rem]";
  return (
    <div>
      <p className="-mt-4 mb-4 text-sm text-muted">
        {member.phone && `${phone(member.phone)} · `}Joined {day(member.joined_on)}
      </p>
      <Card className="flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
        <dl className="flex flex-wrap gap-x-10 gap-y-4 sm:gap-x-14">
          <div className="max-sm:w-full">
            <dt className="mb-1.5 text-sm text-muted">Membership</dt>
            <dd className="flex flex-wrap items-center gap-x-2 gap-y-1 sm:min-h-10">
              <StatusBadge status={member.status} />
              {member.plan_name && <span className="font-semibold">{member.plan_name}</span>}
              {member.status === "frozen" && <span className="w-full text-sm">Frozen until {day(member.frozen_until)}</span>}
            </dd>
          </div>
          <div>
            <dt className="mb-1 text-sm text-muted">{past ? "Expired" : "Expires"}</dt>
            <dd className={member.expires_on ? big : "flex min-h-10 items-center font-semibold"}>{member.expires_on ? day(member.expires_on) : "No membership yet"}</dd>
          </div>
          <div>
            <dt className="mb-1 text-sm text-muted">{member.overdue > 0 ? "Dues, overdue" : "Dues"}</dt>
            <dd data-testid="balance" className={`${big} ${member.overdue ? "text-bad" : ""}`}>
              {rupees(member.balance)}
            </dd>
          </div>
        </dl>
        {actions && <div className="no-print flex flex-wrap items-center gap-2">{actions}</div>}
      </Card>
    </div>
  );
}
