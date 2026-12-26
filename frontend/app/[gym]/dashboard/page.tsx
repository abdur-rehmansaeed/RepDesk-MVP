"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { PaymentDialog, RenewDialog } from "@/components/members/dialogs";
import { StatusBadge, statusNote } from "@/components/members/status";
import { ActionButton, Box, Empty, Loaded, Notice, Page, Row, Rows, Section } from "@/components/ui";
import { api } from "@/lib/api";
import { day, rupees, today } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Dashboard, DashboardPerson, MemberProfile } from "@/lib/types";

type Number = { label: string; value: ReactNode; href: string };

/** Numbers side by side. Each opens its list. */
function Strip({ items, large }: { items: Number[]; large?: boolean }) {
  return (
    <ul className={`border-y border-line ${large ? "flex flex-wrap justify-between gap-x-4 gap-y-1 py-1 sm:justify-start sm:gap-x-14" : "grid grid-cols-3 gap-x-3 py-1 md:flex md:justify-between"}`}>
      {items.map(({ label, value, href }) => (
        <li key={label}>
          <Link href={href} className="group -mx-2 flex h-full min-h-11 flex-col justify-between rounded-md px-2 py-2 hover:bg-ink/5">
            <span className="text-sm text-muted">{label}</span>
            <span className={`font-head leading-tight font-semibold tabular-nums group-hover:underline ${large ? "text-lg sm:text-[2rem]" : "text-xl"}`}>{value}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** Something waiting for someone at the gym. With nothing waiting it goes quiet. */
function Waiting({ label, value, href }: Number) {
  return (
    <Link href={href} className="flex min-h-12 items-center justify-between gap-3 hover:underline">
      <span className={value ? "font-semibold" : "text-muted"}>{label}</span>
      <span className={`font-head text-xl font-semibold tabular-nums ${value ? "" : "text-muted"}`}>{value}</span>
    </Link>
  );
}

function People({
  title,
  note,
  empty,
  list,
  action,
  onAct,
}: {
  title: string;
  note?: string;
  empty: string;
  list: DashboardPerson[];
  action: "Renew" | "Take payment";
  onAct: (member: MemberProfile) => void;
}) {
  const gym = useGymPath();
  const me = useMe();
  const [reminded, setReminded] = useState<string[]>([]);
  return (
    <Section title={title} note={note} sub>
      {list.length === 0 ? (
        <Empty>{empty}</Empty>
      ) : (
        <Rows>
          {list.map((person) => (
            <Row
              key={person.id}
              wide
              href={`/${me.gym_slug}/members/${person.id}`}
              title={person.full_name}
              note={statusNote(person)}
              end={
                <span className="flex flex-col items-end gap-1 md:flex-row-reverse md:items-center md:gap-6">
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
    </Section>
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
        {(data) => {
          const due = data.expiring + data.grace; // the API sends only the first five of them
          return (
            <>
              {data.connection === "error" || data.connection === "disconnected" ? (
                <Notice tone="bad">WhatsApp stopped working for your gym. Messages wait until RepDesk connects it again.</Notice>
              ) : (
                data.practice && data.connection === "connected" && <Notice tone="warn">Practice mode: no WhatsApp messages are really sent.</Notice>
              )}
              {data.money ? (
                <Strip
                  large
                  items={[
                    { label: "Cash today", value: rupees(data.money.cash_today), href: to("fees") },
                    { label: "Cash this month", value: rupees(data.money.cash_month), href: to(`fees?from=${today().slice(0, 8)}01`) },
                    { label: "Still owed", value: rupees(data.money.outstanding), href: to("fees?tab=owing") },
                  ]}
                />
              ) : (
                <Strip large items={[{ label: "Members who owe", value: data.owing, href: to("members?status=owing") }]} />
              )}
              <section className="flex flex-col gap-4">
                <h2 className="text-lg font-semibold">Needs action</h2>
                <Box>
                  <div className="divide-y divide-line sm:grid sm:grid-cols-2 sm:gap-8 sm:divide-y-0">
                    <Waiting label="Signups waiting" value={data.signups} href={to("members/signups")} />
                    <Waiting label="Failed messages" value={data.failed_messages} href={to("messages?tab=failed")} />
                  </div>
                </Box>
                <People
                  title="Renewals due"
                  note={due > data.renewals_due.length ? `First ${data.renewals_due.length} of ${due}` : undefined}
                  empty="No memberships are ending soon."
                  list={data.renewals_due}
                  action="Renew"
                  onAct={(member) => setDialog({ kind: "renew", member })}
                />
                <People
                  title="Largest overdue amounts"
                  note={data.overdue.length === 5 ? "Up to 5 are shown" : undefined}
                  empty="Nobody has overdue fees."
                  list={data.overdue}
                  action="Take payment"
                  onAct={(member) => setDialog({ kind: "pay", member })}
                />
              </section>
              <Section title="Members and sessions">
                <Strip
                  items={[
                    { label: "Active", value: data.active, href: to("members?status=active") },
                    { label: "Expiring in 7 days", value: data.expiring, href: to("members?status=expiring") },
                    { label: "In grace", value: data.grace, href: to("members?status=grace") },
                    { label: "Expired", value: data.expired, href: to("members?status=expired") },
                    ...(data.money ? [{ label: "Members who owe", value: data.owing, href: to("members?status=owing") }] : []),
                    { label: "Sessions today", value: data.sessions_today, href: to("schedule?view=day") },
                  ]}
                />
              </Section>
            </>
          );
        }}
      </Loaded>
      {props && (dialog.kind === "renew" ? <RenewDialog {...props} /> : <PaymentDialog {...props} />)}
    </Page>
  );
}
