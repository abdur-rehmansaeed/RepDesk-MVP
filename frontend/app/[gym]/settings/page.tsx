"use client";

import { useState } from "react";

import { Activity } from "@/components/settings/activity";
import { GymProfile, Rules } from "@/components/settings/gym";
import { Plans } from "@/components/settings/plans";
import { Team } from "@/components/settings/team";
import { Page, Tabs } from "@/components/ui";

const TABS = [
  { value: "plans", label: "Plans", show: Plans },
  { value: "team", label: "Staff and coaches", show: Team },
  { value: "rules", label: "Rules", show: Rules },
  { value: "gym", label: "Gym profile", show: GymProfile },
  { value: "activity", label: "Activity", show: Activity },
];

export default function SettingsPage() {
  const [tab, setTab] = useState(TABS[0].value);
  const Show = TABS.find((item) => item.value === tab)!.show;
  return (
    <Page title="Settings">
      <Tabs items={TABS} value={tab} onChange={setTab} />
      <Show />
    </Page>
  );
}
