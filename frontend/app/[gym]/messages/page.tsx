"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { useGymPath } from "@/components/account";
import { MESSAGE_NAMES, Reminders } from "@/components/messages";
import { ActionButton, Badge, Button, Section, Empty, Loaded, Notice, Page, Row, Rows, Tabs, type Tone } from "@/components/ui";
import { api } from "@/lib/api";
import { dayTime, phone } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { MessageList } from "@/lib/types";

const TABS = [
  { value: "all", label: "All messages" },
  { value: "waiting", label: "Waiting" },
  { value: "failed", label: "Failed" },
  { value: "reminders", label: "Reminders" },
];

const STATUS: Record<string, [string, Tone]> = {
  queued: ["Waiting", "quiet"],
  held: ["Held", "warn"],
  sending: ["Sending", "quiet"],
  sent: ["Sent", "info"],
  delivered: ["Delivered", "good"],
  read: ["Read", "good"],
  failed: ["Failed", "bad"],
  cancelled: ["Cancelled", "quiet"],
};

function Connection({ list }: { list: MessageList }) {
  if (list.connection === "connected") {
    return list.practice ? <Notice tone="warn">Practice mode: no WhatsApp messages are really sent.</Notice> : null;
  }
  if (list.connection === "not_connected") {
    return <Notice>WhatsApp is not connected yet, so no messages are sent. Contact RepDesk to connect your number.</Notice>;
  }
  return <Notice tone="bad">WhatsApp stopped working for your gym. Messages wait here. Contact RepDesk to connect it again.</Notice>;
}

function Messages({ status }: { status: string }) {
  const gym = useGymPath();
  const [page, setPage] = useState(1);
  const messages = useApi<MessageList>(`${gym}/messages?status=${status}&page=${page}`);
  return (
    <Loaded from={messages}>
      {(list) => (
        <>
          <Connection list={list} />
          <Section>
            <p className="mb-3 text-sm text-muted">
              {list.practice
                ? `This month in practice mode: ${list.paid_this_month} ${list.paid_this_month === 1 ? "message" : "messages"} Meta would charge for, `
                : `This month: ${list.paid_this_month} charged by Meta, `}
              {list.free_this_month} free {list.free_this_month === 1 ? "reply" : "replies"}.
              {list.failed > 0 && ` ${list.failed} failed.`}
            </p>
            {list.items.length === 0 ? (
              <Empty>No messages here.</Empty>
            ) : (
              <Rows>
                {list.items.map((item) => {
                  const [label, tone] = STATUS[item.status];
                  return (
                    <Row
                      key={item.id}
                      title={
                        <>
                          {item.member_name ?? phone(item.to_phone)} · {MESSAGE_NAMES[item.purpose]}
                        </>
                      }
                      note={
                        <>
                          <span className="block whitespace-pre-line">{item.text}</span>
                          {item.last_error && <span className="block text-red-700">{item.last_error}</span>}
                          {item.sent_at ? `Sent ${dayTime(item.sent_at)}` : `Created ${dayTime(item.created_at)}`}
                        </>
                      }
                      end={<Badge tone={tone}>{label}</Badge>}
                    >
                      {item.status === "failed" && item.purpose !== "test" && (
                        <ActionButton
                          action={async () => {
                            await api(`${gym}/messages/${item.id}/retry`, { method: "POST" });
                            messages.reload();
                          }}
                        >
                          Send again
                        </ActionButton>
                      )}
                    </Row>
                  );
                })}
              </Rows>
            )}
            {list.total > list.page_size && (
              <div className="mt-4 flex items-center justify-between">
                <Button look="secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>
                  Newer
                </Button>
                <Button look="secondary" disabled={page * list.page_size >= list.total} onClick={() => setPage(page + 1)}>
                  Older
                </Button>
              </div>
            )}
          </Section>
        </>
      )}
    </Loaded>
  );
}

export default function MessagesPage() {
  const params = useSearchParams();
  const [tab, setTab] = useState(() => params.get("tab") ?? "all");
  return (
    <Page title="WhatsApp messages">
      <Tabs items={TABS} value={tab} onChange={setTab} />
      {tab === "reminders" ? <Reminders /> : <Messages key={tab} status={tab} />}
    </Page>
  );
}
