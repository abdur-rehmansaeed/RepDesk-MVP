"use client";

import type { ReactNode } from "react";

import { Account, useMe } from "@/components/account";
import { Shell } from "@/components/shell";

const ITEMS = [
  { href: "/admin/gyms", label: "Gyms" },
  { href: "/admin/analytics", label: "Analytics" },
];

function AdminShell({ children }: { children: ReactNode }) {
  return (
    <Shell title="Superadmin" name={useMe().full_name} items={ITEMS}>
      {children}
    </Shell>
  );
}

export default function AdminLayout({ children }: { children: ReactNode }) {
  return (
    <Account allow={(me) => me.is_superadmin}>
      <AdminShell>{children}</AdminShell>
    </Account>
  );
}
