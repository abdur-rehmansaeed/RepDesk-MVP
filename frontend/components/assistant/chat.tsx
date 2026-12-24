"use client";

import { useEffect, useRef, useState } from "react";

import { useGymPath } from "@/components/account";
import { Button, Card, ErrorNote, Loaded } from "@/components/ui";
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
        const answer = await api<{ thread_id: string; text: string }>(`${gym}/chat`, { body: { thread_id: threadId, text: question } });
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
    <Card>
      <div className="flex h-[55dvh] flex-col gap-3 overflow-y-auto" aria-live="polite">
        {messages.length === 0 && (
          <div className="m-auto flex flex-col items-center gap-3 text-center">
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
            className={`max-w-[85%] rounded-2xl px-4 py-2.5 break-words whitespace-pre-line ${
              message.role === "user" ? "self-end bg-accent text-white" : "self-start bg-page"
            }`}
          >
            {message.content}
          </p>
        ))}
        {busy && <p className="self-start rounded-2xl bg-page px-4 py-2.5 text-muted">Looking it up…</p>}
        <div ref={end} />
      </div>
      {error && <ErrorNote>{error.message}</ErrorNote>}
      <form
        className="mt-3 flex gap-2 border-t border-line pt-3"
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
          className="min-h-11 w-full min-w-0 rounded-lg border border-line bg-white px-3 text-base"
        />
        <Button type="submit" disabled={busy || !text.trim()}>
          Ask
        </Button>
      </form>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-muted">Answers can be wrong. It gives no medical advice.</p>
        {messages.length > 0 && (
          <Button
            look="plain"
            disabled={busy}
            onClick={() => {
              setThreadId(null);
              setMessages([]);
            }}
          >
            New chat
          </Button>
        )}
      </div>
    </Card>
  );
}

export function Assistant({ examples }: { examples: string[] }) {
  const chat = useApi<Chat>(`${useGymPath()}/chat`);
  return <Loaded from={chat}>{(data) => <Conversation chat={data} examples={examples} />}</Loaded>;
}
