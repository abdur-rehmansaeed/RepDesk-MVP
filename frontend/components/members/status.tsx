import { Badge, type Tone } from "@/components/ui";
import { day } from "@/lib/format";
import type { Charge, MemberRow, Status } from "@/lib/types";

const STATUS: Record<Status, [Tone, string]> = {
  none: ["quiet", "No plan"],
  upcoming: ["info", "Starts soon"],
  active: ["good", "Active"],
  expiring: ["warn", "Expiring"],
  grace: ["warn", "In grace"],
  expired: ["bad", "Expired"],
  frozen: ["info", "Frozen"],
  archived: ["quiet", "Archived"],
};

export function StatusBadge({ status }: { status: Status }) {
  const [tone, label] = STATUS[status];
  return <Badge tone={tone}>{label}</Badge>;
}

export function statusNote(member: Pick<MemberRow, "expires_on" | "status" | "plan_name" | "frozen_until">): string {
  if (!member.expires_on) return "No membership yet";
  if (member.status === "frozen") return `${member.plan_name} · frozen until ${day(member.frozen_until)}`;
  const past = member.status === "grace" || member.status === "expired";
  return `${member.plan_name} · ${past ? "expired" : "until"} ${day(member.expires_on)}`;
}

export const CHARGE_KINDS: Record<Charge["kind"], string> = {
  membership: "Membership",
  admission: "Admission",
  personal_training: "Personal training",
  opening_balance: "Opening balance",
};

export const chargeName = (charge: { kind: Charge["kind"]; description: string | null }) =>
  charge.description ? `${CHARGE_KINDS[charge.kind]}: ${charge.description}` : CHARGE_KINDS[charge.kind];
