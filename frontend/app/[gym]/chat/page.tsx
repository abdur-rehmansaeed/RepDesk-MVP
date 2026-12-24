"use client";

import { Assistant } from "@/components/assistant/chat";
import { Page } from "@/components/ui";

export default function ChatPage() {
  return (
    <Page title="Assistant">
      <Assistant examples={["When does my plan expire?", "Mere kitne paise baqi hain?", "What are the gym timings?"]} />
    </Page>
  );
}
