"use client";

import { useParams, usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { Account, useMe } from "@/components/account";
import { Shell } from "@/components/shell";
import { ACCOUNT, mayOpen, PAGES } from "@/lib/session";

function GymShell({ children }: { children: ReactNode }) {
  const me = useMe();
  const items = PAGES[me.role!].map((page) => ({ href: `/${me.gym_slug}/${page.path}`, label: page.label }));
  return (
    <Shell title={me.gym_name!} items={items} settings={`/${me.gym_slug}/${ACCOUNT}`}>
      {children}
    </Shell>
  );
}

export default function GymLayout({ children }: { children: ReactNode }) {
  const { gym } = useParams<{ gym: string }>();
  const path = usePathname().slice(gym.length + 2);
  return (
    <Account allow={(me) => me.gym_slug === gym && !!me.role && mayOpen(me.role, path)}>
      <GymShell>{children}</GymShell>
    </Account>
  );
}
