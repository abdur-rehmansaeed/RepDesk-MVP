"use client";

import { Badge, Card, Empty, Loaded, Page } from "@/components/ui";
import { day } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Analytics } from "@/lib/types";

const CONNECTION = {
  connected: ["good", "Connected"],
  error: ["bad", "Problem"],
  disconnected: ["warn", "Disconnected"],
  not_connected: ["quiet", "Not connected"],
} as const;

const count = (value: number) => value.toLocaleString("en-PK");

export default function AnalyticsPage() {
  const analytics = useApi<Analytics>("/admin/analytics");
  return (
    <Page title="Analytics" note={analytics.data && `Since ${day(analytics.data.since)}. Members and waiting messages are as of now.`}>
      <Loaded from={analytics}>
        {({ gyms }) => {
          if (gyms.length === 0) return <Empty>No gyms yet.</Empty>;
          const sum = (pick: (gym: Analytics["gyms"][number]) => number) => count(gyms.reduce((total, gym) => total + pick(gym), 0));
          return (
            <>
              <Card title="All gyms">
                <Figures
                  items={[
                    ["Active members", sum((gym) => gym.active_members)],
                    ["24-hour conversations", sum((gym) => gym.conversations)],
                    ["Messages sent", sum((gym) => gym.sent)],
                    ["Failed messages", sum((gym) => gym.failed)],
                  ]}
                />
              </Card>
              <div className="grid gap-4 lg:grid-cols-2">
                {gyms.map((gym) => {
                  const [tone, label] = CONNECTION[gym.connection];
                  return (
                    <Card key={gym.gym_id} title={gym.name}>
                      <div className="mb-3 flex flex-wrap gap-2">
                        {gym.status !== "active" && <Badge tone="bad">Suspended</Badge>}
                        <Badge tone={tone}>WhatsApp: {label}</Badge>
                        {gym.quality_rating && <Badge>Quality: {gym.quality_rating.toLowerCase()}</Badge>}
                      </div>
                      <Figures
                        items={[
                          ["Active members", `${count(gym.active_members)} of ${count(gym.members)}`],
                          ["24-hour conversations", count(gym.conversations)],
                          ["Messages sent", `${count(gym.sent)} (${count(gym.free_replies)} free)`],
                          ["Failed / waiting", `${count(gym.failed)} / ${count(gym.waiting)}`],
                          ["Assistant tokens", count(gym.ai_tokens)],
                        ]}
                      />
                    </Card>
                  );
                })}
              </div>
            </>
          );
        }}
      </Loaded>
    </Page>
  );
}

function Figures({ items }: { items: [string, string][] }) {
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt className="text-sm text-muted">{label}</dt>
          <dd className="font-semibold tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
