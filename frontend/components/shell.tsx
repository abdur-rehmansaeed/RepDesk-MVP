"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useState } from "react";

import { config } from "@/lib/config";
import { signOut } from "@/lib/supabase";

type Item = { href: string; label: string };

/** The frame around every signed-in page: a side menu on wide screens, a bottom bar on phones. */
export function Shell({ title, name, items, children }: { title: string; name: string; items: Item[]; children: ReactNode }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const isCurrent = (href: string) => pathname === href || pathname.startsWith(`${href}/`);
  // Phones have room for five buttons.
  const first = items.length > 5 ? items.slice(0, 4) : items;
  const rest = items.slice(first.length);

  const link = (item: Item, look: string) => (
    <Link
      key={item.href}
      href={item.href}
      aria-current={isCurrent(item.href) ? "page" : undefined}
      onClick={() => setOpen(false)}
      className={`${look} ${isCurrent(item.href) ? "bg-accent-soft font-semibold text-accent-dark" : "text-muted hover:text-ink"}`}
    >
      {item.label}
    </Link>
  );

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[13.5rem_1fr]">
      <aside className="no-print hidden border-r border-line bg-white p-4 md:block">
        <div className="sticky top-4 flex flex-col gap-6">
          <div>
            <p className="text-xs font-semibold text-accent">{config.appName}</p>
            <p className="font-semibold break-words">{title}</p>
          </div>
          <nav aria-label="Main" className="flex flex-col gap-1">
            {items.map((item) => link(item, "rounded-lg px-3 py-2.5 text-sm"))}
          </nav>
          <div className="border-t border-line pt-4 text-sm">
            <p className="break-words text-muted">{name}</p>
            <Link href="/change-password" className="mt-2 block py-1.5 hover:underline">
              Change password
            </Link>
            <button type="button" onClick={signOut} className="py-1.5 hover:underline">
              Sign out
            </button>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-col">
        <header className="no-print flex items-center justify-between gap-3 border-b border-line bg-white px-4 py-2.5 md:hidden">
          <p className="min-w-0 truncate font-semibold">{title}</p>
          <button
            type="button"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
            className="min-h-11 rounded-lg px-3 text-sm font-medium text-accent-dark"
          >
            {open ? "Close" : "Account"}
          </button>
        </header>
        {open && (
          <div className="no-print flex flex-col gap-1 border-b border-line bg-white p-3 md:hidden">
            {rest.map((item) => link(item, "rounded-lg px-3 py-3 text-sm"))}
            <p className="px-3 pt-2 text-sm text-muted">{name}</p>
            <Link href="/change-password" className="px-3 py-3 text-sm">
              Change password
            </Link>
            <button type="button" onClick={signOut} className="px-3 py-3 text-left text-sm">
              Sign out
            </button>
          </div>
        )}
        <main className="mx-auto w-full max-w-5xl flex-1 px-4 pt-5 pb-28 md:px-8 md:py-8">{children}</main>
        <nav
          aria-label="Main"
          className="no-print fixed inset-x-0 bottom-0 z-10 flex gap-1 border-t border-line bg-white p-1.5 pb-[max(0.375rem,env(safe-area-inset-bottom))] md:hidden"
        >
          {first.map((item) =>
            link(item, "grid min-h-11 flex-1 place-items-center rounded-lg px-1 text-center text-xs"),
          )}
          {rest.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setOpen(!open);
                window.scrollTo({ top: 0 });
              }}
              className={`min-h-11 flex-1 rounded-lg text-xs ${rest.some((i) => isCurrent(i.href)) ? "bg-accent-soft font-semibold text-accent-dark" : "text-muted"}`}
            >
              More
            </button>
          )}
        </nav>
      </div>
    </div>
  );
}

/** The frame for sign-in and other single-task pages. */
export function SmallPage({ title, note, children }: { title: string; note?: ReactNode; children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-md flex-col justify-center gap-6 px-4 py-10">
      <div>
        <p className="text-sm font-semibold text-accent">{config.appName}</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight">{title}</h1>
        {note && <p className="mt-2 text-sm text-muted">{note}</p>}
      </div>
      <div className="rounded-xl border border-line bg-white p-5">{children}</div>
    </main>
  );
}
