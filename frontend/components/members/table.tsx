"use client";

import Link from "next/link";
import { useState } from "react";

import { StatusBadge, statusNote } from "@/components/members/status";
import { Button, Card, Empty, Loaded, Row, Rows } from "@/components/ui";
import { day, phone, rupees } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { MemberList, MemberRow } from "@/lib/types";

type Open = { href?: (id: string) => string; onOpen?: (id: string) => void };

const dues = (member: MemberRow) => (
  <span className={`font-semibold ${member.overdue > 0 ? "text-bad" : ""}`}>{rupees(member.balance)}</span>
);

/** On computers. A click anywhere on a row opens the member. */
function Wide({ list, href, onOpen }: { list: MemberRow[] } & Open) {
  const head = "py-2 pr-6 text-left text-sm font-normal text-muted";
  const cell = "py-3 pr-6";
  return (
    <Card tight className="overflow-x-auto max-md:hidden">
      <table className="w-full tabular-nums">
        <thead>
          <tr className="border-b border-line">
            <th className={head}>Name</th>
            <th className={head}>Phone</th>
            <th className={head}>Plan</th>
            <th className={head}>Expiry</th>
            <th className={`${head} text-right`}>Dues</th>
            <th className={head}>Status</th>
            {onOpen && <th aria-label="Open" />}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {list.map((member) => (
            <tr key={member.id} className={`relative ${href ? "hover:bg-ink/5" : ""}`}>
              <td className={`${cell} max-w-64 font-semibold break-words`}>
                {href ? (
                  <Link href={href(member.id)} className="after:absolute after:inset-0">
                    {member.full_name}
                  </Link>
                ) : (
                  member.full_name
                )}
              </td>
              <td className={`${cell} whitespace-nowrap`}>{phone(member.phone)}</td>
              <td className={cell}>{member.plan_name ?? "–"}</td>
              <td className={`${cell} whitespace-nowrap`}>{day(member.expires_on)}</td>
              <td className={`${cell} text-right whitespace-nowrap`}>{dues(member)}</td>
              <td className={cell}>
                <StatusBadge status={member.status} />
                {member.status === "frozen" && <span className="block text-sm text-muted">until {day(member.frozen_until)}</span>}
              </td>
              {onOpen && (
                <td className="text-right">
                  <Button look="plain" onClick={() => onOpen(member.id)}>
                    Open
                  </Button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

export function MemberTable({ path, href, onOpen }: { path: string } & Open) {
  const [page, setPage] = useState(1);
  const members = useApi<MemberList>(`${path}&page=${page}`);
  return (
    <section>
      <Loaded from={members}>
        {(list) =>
          list.items.length === 0 ? (
            <Empty>No members found.</Empty>
          ) : (
            <>
              <p className="mb-2 text-sm text-muted">
                {list.total} {list.total === 1 ? "member" : "members"}
              </p>
              <div className="md:hidden">
                <Rows>
                  {list.items.map((member) => (
                    <Row
                      key={member.id}
                      href={href?.(member.id)}
                      title={member.full_name}
                      note={
                        <>
                          {phone(member.phone)}
                          <br />
                          {statusNote(member)}
                        </>
                      }
                      end={
                        <span className="flex flex-col items-end gap-1">
                          <StatusBadge status={member.status} />
                          {member.balance > 0 && <span className={`font-semibold ${member.overdue > 0 ? "text-bad" : ""}`}>{rupees(member.balance)} due</span>}
                        </span>
                      }
                    >
                      {onOpen && (
                        <Button look="plain" onClick={() => onOpen(member.id)}>
                          Open
                        </Button>
                      )}
                    </Row>
                  ))}
                </Rows>
              </div>
              <Wide list={list.items} href={href} onOpen={onOpen} />
              {list.total > list.page_size && (
                <div className="mt-4 flex items-center justify-between gap-2">
                  <Button look="secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>
                    Previous
                  </Button>
                  <span className="text-sm text-muted">
                    Page {page} of {Math.ceil(list.total / list.page_size)}
                  </span>
                  <Button look="secondary" disabled={page * list.page_size >= list.total} onClick={() => setPage(page + 1)}>
                    Next
                  </Button>
                </div>
              )}
            </>
          )
        }
      </Loaded>
    </section>
  );
}
