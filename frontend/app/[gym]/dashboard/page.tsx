"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";

import { useGymPath, useMe } from "@/components/account";
import { CashChart } from "@/components/cash-chart";
import { PaymentDialog, RenewDialog } from "@/components/members/dialogs";
import { NewMember } from "@/components/members/new";
import { StatusBadge, statusNote } from "@/components/members/status";
import { MemberPicker } from "@/components/schedule/member-picker";
import { ActionButton, Button, ButtonLink, Dialog, Empty, ErrorNote, Loaded, Notice, Page, Row, Rows, Section } from "@/components/ui";
import { api } from "@/lib/api";
import { longDay, rupees } from "@/lib/format";
import { useAction, useApi, useToday } from "@/lib/hooks";
import type { Dashboard, DashboardPerson, MemberProfile } from "@/lib/types";

type Number = { label: string; value: ReactNode; href: string };

/** Numbers side by side, each on its own card. Each opens its list. */
function Tiles({ items }: { items: Number[] }) {
  return (
    <ul className="grid grid-cols-2 gap-3 md:grid-cols-4 md:gap-4">
      {items.map(({ label, value, href }) => (
        <li key={label}>
          <Link href={href} className="group flex h-full min-h-20 flex-col justify-between gap-1 rounded-xl border border-line bg-surface p-4 hover:border-field">
            <span className="text-sm text-muted">{label}</span>
            <span className="font-head text-xl leading-tight font-semibold tabular-nums group-hover:underline sm:text-2xl">{value}</span>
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
    <Section title={title} note={note}>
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
              {reminded.includes(person.id) && <span className="self-center text-sm text-good">Reminder sent</span>}
            </Row>
          ))}
        </Rows>
      )}
    </Section>
  );
}

/** Finds who is paying. Someone who owes nothing first needs a renewal or a fee, which their own page has. */
function PayingMember({ onClose, onFound }: { onClose: () => void; onFound: (member: MemberProfile) => void }) {
  const gym = useGymPath();
  const me = useMe();
  const { error, run } = useAction();
  const [settled, setSettled] = useState<MemberProfile>();
  return (
    <Dialog title="Take payment" onClose={onClose}>
      {settled ? (
        <div className="flex flex-col items-start gap-4">
          <Notice>{settled.full_name} owes nothing. Renew the membership or add a fee first.</Notice>
          <ButtonLink href={`/${me.gym_slug}/members/${settled.id}`}>Open {settled.full_name}</ButtonLink>
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          <MemberPicker
            onPick={(picked) =>
              run(async () => {
                const member = await api<MemberProfile>(`${gym}/members/${picked.id}`);
                if (member.balance > 0) onFound(member);
                else setSettled(member);
              })
            }
          />
          {error && <ErrorNote>{error.message}</ErrorNote>}
        </div>
      )}
    </Dialog>
  );
}

export default function DashboardPage() {
  const me = useMe();
  const gym = useGymPath();
  const today = useToday();
  const board = useApi<Dashboard>(`${gym}/dashboard`, today);
  const [dialog, setDialog] = useState<{ kind: "renew" | "pay"; member: MemberProfile }>();
  const [starting, setStarting] = useState<"member" | "payment">();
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
    <Page
      title={longDay(today)}
      actions={
        <>
          <Button look="secondary" onClick={() => setStarting("payment")}>
            Take payment
          </Button>
          <Button onClick={() => setStarting("member")}>New member</Button>
        </>
      }
    >
      <Loaded from={board}>
        {(data) => {
          const due = data.expiring + data.grace; // the API sends only the first five of them
          const active = { label: "Active members", value: data.active, href: to("members?status=active") };
          const more = [
            { label: "Expiring in 7 days", value: data.expiring, href: to("members?status=expiring") },
            { label: "Expired", value: data.expired, href: to("members?status=expired") },
            { label: "Sessions today", value: data.sessions_today, href: to("schedule?view=day") },
          ];
          return (
            <>
              {data.connection === "error" || data.connection === "disconnected" ? (
                <Notice tone="bad">WhatsApp stopped working for your gym. Messages wait until RepDesk connects it again.</Notice>
              ) : (
                data.practice && data.connection === "connected" && <Notice tone="warn">Practice mode: no WhatsApp messages are really sent.</Notice>
              )}
              <Tiles
                items={
                  data.money
                    ? [
                        { label: "Cash today", value: rupees(data.money.cash_today), href: to("fees") },
                        { label: "Cash this month", value: rupees(data.money.cash_month), href: to(`fees?from=${today.slice(0, 8)}01`) },
                        { label: "Still owed", value: rupees(data.money.outstanding), href: to("fees?tab=owing") },
                        active,
                      ]
                    : [active, ...more]
                }
              />
              <div className={`grid items-start gap-6 ${data.money ? "lg:grid-cols-[3fr_2fr]" : ""}`}>
                {data.money && <CashChart days={data.money.cash_days} />}
                <Section title="Needs action">
                  <div className="divide-y divide-line">
                    <Waiting label="Signups waiting" value={data.signups} href={to("members/signups")} />
                    <Waiting label="Failed messages" value={data.failed_messages} href={to("messages?tab=failed")} />
                    <Waiting label="In grace" value={data.grace} href={to("members?status=grace")} />
                    <Waiting label="Members who owe" value={data.owing} href={to("members?status=owing")} />
                  </div>
                </Section>
              </div>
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
              {data.money && (
                <Tiles items={[...more, { label: "Owed by archived members", value: rupees(data.money.archived_owed), href: to("members?status=leftowing") }]} />
              )}
            </>
          );
        }}
      </Loaded>
      {starting === "member" && <NewMember onClose={() => setStarting(undefined)} />}
      {starting === "payment" && (
        <PayingMember
          onClose={() => setStarting(undefined)}
          onFound={(member) => {
            setStarting(undefined);
            setDialog({ kind: "pay", member });
          }}
        />
      )}
      {props && (dialog.kind === "renew" ? <RenewDialog {...props} /> : <PaymentDialog {...props} />)}
    </Page>
  );
}
