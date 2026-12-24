"use client";

import { useState } from "react";

import { StatusBadge, statusNote } from "@/components/members/status";
import { Button, Card, Empty, Loaded, Row, Rows } from "@/components/ui";
import { phone, rupees } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { MemberList } from "@/lib/types";

export function MemberTable({
  path,
  href,
  onOpen,
}: {
  path: string;
  href?: (id: string) => string;
  onOpen?: (id: string) => void;
}) {
  const [page, setPage] = useState(1);
  const members = useApi<MemberList>(`${path}&page=${page}`);
  return (
    <Card>
      <Loaded from={members}>
        {(list) =>
          list.items.length === 0 ? (
            <Empty>No members found.</Empty>
          ) : (
            <>
              <p className="mb-1 text-sm text-muted">
                {list.total} {list.total === 1 ? "member" : "members"}
              </p>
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
                        {member.balance > 0 && <span className="font-semibold">{rupees(member.balance)} due</span>}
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
              {list.total > list.page_size && (
                <div className="mt-3 flex items-center justify-between gap-2">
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
    </Card>
  );
}
