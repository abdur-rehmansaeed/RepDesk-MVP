"use client";

import type { ReactNode } from "react";

import { Account } from "@/components/account";
import { Shell } from "@/components/shell";

const ITEMS = [
  { href: "/admin/gyms", label: "Gyms" },
  { href: "/admin/analytics", label: "Analytics" },
];

function AdminShell({ children }: { children: ReactNode }) {
  return (
    <Shell title="Superadmin" items={ITEMS} settings="/admin/account">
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
