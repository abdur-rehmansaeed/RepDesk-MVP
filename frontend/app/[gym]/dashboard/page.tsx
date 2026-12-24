"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { PaymentDialog, RenewDialog } from "@/components/members/dialogs";
import { StatusBadge, statusNote } from "@/components/members/status";
import { ActionButton, Card, Empty, Loaded, Notice, Page, Row, Rows } from "@/components/ui";
import { api } from "@/lib/api";
import { day, rupees, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Dashboard, DashboardPerson, MemberProfile } from "@/lib/types";

function Numbers({ items }: { items: { label: string; value: ReactNode; href: string; alert?: boolean }[] }) {
  return (
    <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {items.map(({ label, value, href, alert }) => (
        <li key={label}>
          <Link
            href={href}
            className={`flex h-full flex-col justify-between gap-1 rounded-xl border bg-white p-4 hover:border-accent ${alert ? "border-amber-300" : "border-line"}`}
          >
            <span className="text-sm text-muted">{label}</span>
            <span className="text-2xl font-semibold tabular-nums">{value}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function People({
  title,
  empty,
  list,
  action,
  onAct,
}: {
  title: string;
  empty: string;
  list: DashboardPerson[];
  action: "Renew" | "Take payment";
  onAct: (member: MemberProfile) => void;
}) {
  const gym = useGymPath();
  const me = useMe();
  const [reminded, setReminded] = useState<string[]>([]);
  return (
    <Card title={title}>
      {list.length === 0 ? (
        <Empty>{empty}</Empty>
      ) : (
        <Rows>
          {list.map((person) => (
            <Row
              key={person.id}
              href={`/${me.gym_slug}/members/${person.id}`}
              title={person.full_name}
              note={statusNote(person)}
              end={
                <span className="flex flex-col items-end gap-1">
                  <StatusBadge status={person.status} />
                  {person.balance > 0 && <span className="font-semibold">{rupees(person.balance)} due</span>}
                </span>
              }
            >
              <ActionButton action={async () => onAct(await api<MemberProfile>(`${gym}/members/${person.id}`))}>{action}</ActionButton>
              {person.can_message && !reminded.includes(person.id) && (
                <ActionButton
                  look="plain"
                  action={async () => {
                    await api(`${gym}/members/${person.id}/remind`, { method: "POST" });
                    setReminded([...reminded, person.id]);
                  }}
                >
                  Send reminder
                </ActionButton>
              )}
              {reminded.includes(person.id) && <span className="self-center text-sm text-emerald-700">Reminder sent</span>}
            </Row>
          ))}
        </Rows>
      )}
    </Card>
  );
}

export default function DashboardPage() {
  const me = useMe();
  const board = useApi<Dashboard>(`${useGymPath()}/dashboard`);
  const [dialog, setDialog] = useState<{ kind: "renew" | "pay"; member: MemberProfile }>();
  const to = (path: string) => `/${me.gym_slug}/${path}`;
  const props = dialog && {
    member: dialog.member,
    onClose: () => setDialog(undefined),
    onSaved: () => {
      setDialog(undefined);
      board.reload();
    },
  };
  return (
    <Page title="Today" note={day(today())}>
      <Loaded from={board}>
        {(data) => (
          <>
            {data.connection === "error" || data.connection === "disconnected" ? (
              <Notice tone="bad">WhatsApp stopped working for your gym. Messages wait until RepDesk connects it again.</Notice>
            ) : (
              data.practice && data.connection === "connected" && <Notice tone="warn">Practice mode: no WhatsApp messages are really sent.</Notice>
            )}
            {data.money && (
              <Numbers
                items={[
                  { label: "Cash today", value: rupees(data.money.cash_today), href: to("fees") },
                  { label: "Cash this month", value: rupees(data.money.cash_month), href: to(`fees?from=${today().slice(0, 8)}01`) },
                  { label: "Still owed", value: rupees(data.money.outstanding), href: to("fees?tab=owing") },
                  { label: "Members who owe", value: data.owing, href: to("members?status=owing") },
                ]}
              />
            )}
            <Numbers
              items={[
                { label: "Active", value: data.active, href: to("members?status=active") },
                { label: "Expiring in 7 days", value: data.expiring, href: to("members?status=expiring") },
                { label: "In grace", value: data.grace, href: to("members?status=grace") },
                { label: "Expired", value: data.expired, href: to("members?status=expired") },
              ]}
            />
            <Numbers
              items={[
                { label: "Signups waiting", value: data.signups, href: to("members/signups"), alert: data.signups > 0 },
                { label: "Sessions today", value: data.sessions_today, href: to("schedule?view=day") },
                { label: "Failed messages", value: data.failed_messages, href: to("messages?tab=failed"), alert: data.failed_messages > 0 },
                ...(data.money ? [] : [{ label: "Members who owe", value: data.owing, href: to("members?status=owing") }]),
              ]}
            />
            <div className="grid items-start gap-4 lg:grid-cols-2">
              <People
                title="Renewals due first"
                empty="No memberships are ending soon."
                list={data.renewals_due}
                action="Renew"
                onAct={(member) => setDialog({ kind: "renew", member })}
              />
              <People
                title="Largest overdue amounts"
                empty="Nobody has overdue fees."
                list={data.overdue}
                action="Take payment"
                onAct={(member) => setDialog({ kind: "pay", member })}
              />
            </div>
          </>
        )}
      </Loaded>
      {props && (dialog.kind === "renew" ? <RenewDialog {...props} /> : <PaymentDialog {...props} />)}
    </Page>
  );
}
