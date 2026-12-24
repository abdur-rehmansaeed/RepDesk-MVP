"use client";

import { useParams } from "next/navigation";
import { useState } from "react";

import { Billing } from "@/components/admin/billing";
import { Import } from "@/components/admin/import";
import { SupportMembers } from "@/components/admin/members";
import { Overview } from "@/components/admin/overview";
import { WhatsApp } from "@/components/admin/whatsapp";
import { Badge, Loaded, Page, Tabs } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { GymDetail } from "@/lib/types";

const TABS = [
  { value: "overview", label: "Overview" },
  { value: "billing", label: "Billing" },
  { value: "members", label: "Members" },
  { value: "import", label: "Import" },
  { value: "whatsapp", label: "WhatsApp" },
];

export default function GymPage() {
  const { id } = useParams<{ id: string }>();
  const gym = useApi<GymDetail>(`/admin/gyms/${id}`);
  const [tab, setTab] = useState("overview");
  return (
    <Loaded from={gym}>
      {(data) => (
        <Page
          title={data.name}
          note={`/${data.slug}`}
          actions={data.status === "suspended" ? <Badge tone="bad">Suspended</Badge> : <Badge tone="good">Active</Badge>}
        >
          <Tabs items={TABS} value={tab} onChange={setTab} />
          {tab === "overview" && <Overview gym={data} onChange={gym.reload} />}
          {tab === "billing" && <Billing gym={data} onChange={gym.reload} />}
          {tab === "members" && <SupportMembers gym={data} />}
          {tab === "import" && <Import gym={data} />}
          {tab === "whatsapp" && <WhatsApp gym={data} />}
        </Page>
      )}
    </Loaded>
  );
}
