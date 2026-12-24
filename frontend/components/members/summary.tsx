import { StatusBadge, statusNote } from "@/components/members/status";
import { Card } from "@/components/ui";
import { day, phone, rupees } from "@/lib/format";
import type { MemberProfile } from "@/lib/types";

/** The first thing to see on a member's page: is it running, until when, and what is owed. */
export function Summary({ member }: { member: MemberProfile }) {
  return (
    <Card>
      <dl className="grid gap-4 sm:grid-cols-3">
        <div>
          <dt className="mb-1 text-sm text-muted">Membership</dt>
          <dd className="flex flex-col items-start gap-1">
            <StatusBadge status={member.status} />
            <span className="text-sm">{statusNote(member)}</span>
          </dd>
        </div>
        <div>
          <dt className="mb-1 text-sm text-muted">Dues</dt>
          <dd data-testid="balance" className={`text-2xl font-semibold tabular-nums ${member.overdue ? "text-red-700" : ""}`}>
            {rupees(member.balance)}
          </dd>
        </div>
        <div>
          <dt className="mb-1 text-sm text-muted">Mobile</dt>
          <dd>{phone(member.phone)}</dd>
          <dd className="text-sm text-muted">Joined {day(member.joined_on)}</dd>
        </div>
      </dl>
    </Card>
  );
}
