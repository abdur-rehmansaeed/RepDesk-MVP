"use client";

import { useState } from "react";

import { Assistant } from "@/components/assistant/chat";
import { Documents } from "@/components/assistant/documents";
import { Page, Tabs } from "@/components/ui";

const TABS = [
  { value: "chat", label: "Ask" },
  { value: "documents", label: "Gym information" },
];

export default function AssistantPage() {
  const [tab, setTab] = useState("chat");
  return (
    <Page title="Assistant">
      <Tabs items={TABS} value={tab} onChange={setTab} />
      {tab === "chat" ? <Assistant examples={["Who is overdue?", "Aaj kitna cash aaya?", "Which memberships end soon?"]} /> : <Documents />}
    </Page>
  );
}
