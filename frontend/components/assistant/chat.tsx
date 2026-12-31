"use client";

import { useEffect, useRef, useState } from "react";

import { useGymPath } from "@/components/account";
import { Button, Section, ErrorNote, Loaded } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import type { Chat } from "@/lib/types";

type Message = Pick<Chat["messages"][number], "role" | "content">;

function Conversation({ chat, examples }: { chat: Chat; examples: string[] }) {
  const gym = useGymPath();
  const [threadId, setThreadId] = useState(chat.thread_id);
  const [messages, setMessages] = useState<Message[]>(chat.messages);
  const [text, setText] = useState("");
  const { busy, error, run } = useAction();
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [messages, busy]);

  const send = (question: string) =>
    run(async () => {
      const asked: Message = { role: "user", content: question };
      setMessages((now) => [...now, asked]);
      setText("");
      try {
        const answer = await api<{ thread_id: string; text: string }>(`${gym}/chat`, {
          body: { thread_id: threadId, text: question },
          seconds: 60, // the server itself gives up after 45
        });
        setThreadId(answer.thread_id);
        setMessages((now) => [...now, { role: "assistant", content: answer.text }]);
      } catch (failure) {
        // Give the question back, so nothing has to be typed again.
        setMessages((now) => now.filter((message) => message !== asked));
        setText(question);
        throw failure;
      }
    });

  return (
    <Section>
      <div className="flex h-[55dvh] flex-col gap-3 overflow-y-auto border-b border-line pb-4" aria-live="polite">
        {messages.length === 0 && (
          <div className="flex flex-col items-start gap-3">
            <p className="text-sm text-muted">Ask in English or Roman Urdu. For example:</p>
            {examples.map((example) => (
              <Button key={example} look="secondary" disabled={busy} onClick={() => send(example)}>
                {example}
              </Button>
            ))}
          </div>
        )}
        {messages.map((message, index) => (
          <p
            key={index}
            data-testid={message.role}
            className={`max-w-[85%] rounded-lg px-4 py-2.5 break-words whitespace-pre-line ${
              message.role === "user" ? "self-end bg-ink text-page" : "self-start bg-page ring-1 ring-line ring-inset"
            }`}
          >
            {message.content}
          </p>
        ))}
        {busy && <p className="self-start px-4 py-2.5 text-muted">Looking it up…</p>}
        <div ref={end} />
      </div>
      {error && <ErrorNote>{error.message}</ErrorNote>}
      <form
        className="mt-4 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (text.trim()) send(text.trim());
        }}
      >
        <input
          aria-label="Your question"
          placeholder="Your question"
          value={text}
          maxLength={1000}
          onChange={(event) => setText(event.target.value)}
          className="min-h-11 w-full min-w-0 rounded-md border border-field bg-surface px-3 text-base"
        />
        <Button type="submit" disabled={busy || !text.trim()}>
          Ask
        </Button>
      </form>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted">Answers can be wrong. It gives no medical advice.</p>
        {messages.length > 0 && (
          <Button
            look="plain"
            disabled={busy}
            onClick={() =>
              run(async () => {
                setThreadId((await api<{ thread_id: string }>(`${gym}/chat/new`, { method: "POST" })).thread_id);
                setMessages([]);
              })
            }
          >
            New chat
          </Button>
        )}
      </div>
    </Section>
  );
}

export function Assistant({ examples }: { examples: string[] }) {
  const chat = useApi<Chat>(`${useGymPath()}/chat`);
  return <Loaded from={chat}>{(data) => <Conversation chat={data} examples={examples} />}</Loaded>;
}
