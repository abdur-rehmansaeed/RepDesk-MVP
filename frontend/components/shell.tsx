"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { Icon, iconOf } from "@/components/icons";
import { useMenu } from "@/components/more";
import { config } from "@/lib/config";
import { signOut } from "@/lib/supabase";

type Item = { href: string; label: string };

/** The frame around every signed-in page: a side menu on wide screens, a bottom bar on phones. */
export function Shell({ title, name, items, children }: { title: string; name: string; items: Item[]; children: ReactNode }) {
  const pathname = usePathname();
  const { open: accountOpen, setOpen: setAccountOpen, box: accountBox, trigger: accountButton } = useMenu<HTMLElement>();
  const { open: moreOpen, setOpen: setMoreOpen, box: moreBox, trigger: moreButton } = useMenu<HTMLElement>();
  const isCurrent = (href: string) => pathname === href || pathname.startsWith(`${href}/`);
  // Phones have room for five buttons.
  const first = items.length > 5 ? items.slice(0, 4) : items;
  const rest = items.slice(first.length);

  const link = (item: Item, look: string, current: string, other: string) => (
    <Link
      key={item.href}
      href={item.href}
      aria-current={isCurrent(item.href) ? "page" : undefined}
      onClick={() => setMoreOpen(false)}
      className={`${look} ${isCurrent(item.href) ? current : other}`}
    >
      <Icon name={iconOf(item.href)} />
      {item.label}
    </Link>
  );
  const bar = "flex min-h-12 min-w-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-md text-center text-xs";

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[14rem_1fr] print:block">
      <aside className="on-ink no-print hidden bg-ink text-white md:block">
        <div className="sticky top-0 flex h-dvh flex-col gap-6 overflow-y-auto px-3 py-5">
          <div className="px-3">
            <p className="font-head text-lg leading-tight font-semibold break-words">{title}</p>
            <p className="mt-1 text-sm text-menu">{config.appName}</p>
          </div>
          <nav aria-label="Main" className="flex flex-col gap-0.5">
            {items.map((item) =>
              link(item, "flex min-h-11 items-center gap-3 rounded-md px-3 text-sm", "bg-accent font-semibold text-white", "text-menu hover:bg-white/10 hover:text-white"),
            )}
          </nav>
          <div className="mt-auto border-t border-white/15 pt-4 text-sm text-menu">
            <p className="px-3 pb-1 font-medium break-words text-white">{name}</p>
            <Link href="/change-password" className="flex min-h-10 items-center rounded-md px-3 hover:bg-white/10 hover:text-white">
              Change password
            </Link>
            <button type="button" onClick={signOut} className="flex min-h-10 w-full items-center rounded-md px-3 hover:bg-white/10 hover:text-white">
              Sign out
            </button>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-col">
        <header ref={accountBox} className="no-print relative flex items-center justify-between gap-3 border-b border-line bg-white px-4 py-1.5 md:hidden">
          <p className="min-w-0 truncate font-head font-semibold">{title}</p>
          <button
            ref={accountButton}
            type="button"
            aria-expanded={accountOpen}
            onClick={() => setAccountOpen(!accountOpen)}
            className="-mr-2 flex min-h-11 items-center gap-1.5 rounded-md px-2 text-sm font-medium"
          >
            <Icon name="account" />
            Account
          </button>
          {accountOpen && (
            <div className="absolute inset-x-0 top-full z-20 border-b border-line bg-white py-2 shadow-md">
              <p className="px-4 py-2 text-sm text-muted">{name}</p>
              <Link href="/change-password" className="flex min-h-11 items-center px-4 text-sm font-medium">
                Change password
              </Link>
              <button type="button" onClick={signOut} className="flex min-h-11 w-full items-center px-4 text-sm font-medium">
                Sign out
              </button>
            </div>
          )}
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 pt-6 pb-28 md:px-10 md:py-9">{children}</main>
        <nav
          ref={moreBox}
          aria-label="Main"
          className="no-print fixed inset-x-0 bottom-0 z-10 flex gap-0.5 border-t border-line bg-white px-1 pt-1 pb-[max(0.25rem,env(safe-area-inset-bottom))] md:hidden"
        >
          {first.map((item) => link(item, bar, "font-semibold text-accent", "text-muted"))}
          {rest.length > 0 && (
            <>
              <button
                ref={moreButton}
                type="button"
                aria-expanded={moreOpen}
                onClick={() => setMoreOpen(!moreOpen)}
                className={`${bar} ${rest.some((item) => isCurrent(item.href)) ? "font-semibold text-accent" : "text-muted"}`}
              >
                <Icon name="more" />
                More
              </button>
              {moreOpen && (
                <div className="absolute inset-x-0 bottom-full border-t border-line bg-white py-2 shadow-[0_-4px_8px_rgb(23_33_31/8%)]">
                  {rest.map((item) => link(item, "flex min-h-12 items-center gap-3 px-5 text-sm font-medium", "font-semibold text-accent", "text-ink"))}
                </div>
              )}
            </>
          )}
        </nav>
      </div>
    </div>
  );
}

/** The frame for sign-in and other single-task pages. On a gym's own page, the gym comes first and our name last. */
export function SmallPage({ title, note, lead, gym, children }: { title: string; note?: ReactNode; lead?: ReactNode; gym?: boolean; children: ReactNode }) {
  const app = <p className="text-sm font-medium text-muted">{config.appName}</p>;
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-md flex-col justify-center gap-6 px-4 py-10">
      <div>
        {gym ? lead : app}
        <h1 className="mt-1 text-[1.625rem] leading-tight font-semibold">{title}</h1>
        {note && <p className="mt-2 text-sm text-muted">{note}</p>}
      </div>
      <div>{children}</div>
      {gym && app}
    </main>
  );
}
