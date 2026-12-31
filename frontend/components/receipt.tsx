"use client";

import { useParams, useRouter } from "next/navigation";

import { chargeName } from "@/components/members/status";
import { Button, Loaded, Notice, Page } from "@/components/ui";
import { day, dayTime, rupees } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Receipt } from "@/lib/types";

/** A receipt to show or print. The path decides whose receipts can be opened. */
export function ReceiptPage({ path }: { path: string }) {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const receipt = useApi<Receipt>(`${path}/${id}`);
  return (
    <Loaded from={receipt}>
      {(data) => (
        <Page
          title={`Receipt ${data.receipt_no}`}
          actions={
            <>
              <Button onClick={() => window.print()}>Print</Button>
              <Button look="secondary" onClick={() => router.back()}>
                Back
              </Button>
            </>
          }
        >
          {data.voided_at && <Notice tone="bad">This payment was voided on {dayTime(data.voided_at)}: {data.void_reason}</Notice>}
          <article className="w-full max-w-md rounded-xl border border-line bg-surface p-5 print:border-0 print:p-0">
            <p className="font-head text-lg font-semibold">{data.gym_name}</p>
            <p className="text-sm text-muted">{[data.gym_address, data.gym_phone].filter(Boolean).join(" · ")}</p>
            <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
              <dt className="text-muted">Member</dt>
              <dd className="text-right font-semibold">{data.member_name}</dd>
              <dt className="text-muted">Received</dt>
              <dd className="text-right">{data.imported ? day(data.received_at) : dayTime(data.received_at)}</dd>
              {data.received_by && (
                <>
                  <dt className="text-muted">Received by</dt>
                  <dd className="text-right">{data.received_by}</dd>
                </>
              )}
            </dl>
            <ul className="mt-4 divide-y divide-line border-y border-line text-sm">
              {data.lines.map((line, index) => (
                <li key={index} className="flex justify-between gap-4 py-2">
                  <span>{chargeName(line)}</span>
                  <span className="tabular-nums">{rupees(line.amount)}</span>
                </li>
              ))}
            </ul>
            <p className="mt-3 flex items-baseline justify-between gap-4 font-head text-2xl font-semibold">
              <span>Cash received</span>
              <span className="tabular-nums">{rupees(data.amount)}</span>
            </p>
            <p className="flex justify-between gap-4 text-sm text-muted">
              <span>Still due today</span>
              <span className="tabular-nums">{rupees(data.balance)}</span>
            </p>
          </article>
        </Page>
      )}
    </Loaded>
  );
}
