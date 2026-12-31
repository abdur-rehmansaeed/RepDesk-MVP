"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { useMe } from "@/components/account";
import { Icon, iconOf } from "@/components/icons";
import { useMenu } from "@/components/more";
import { Card, TopTitle } from "@/components/ui";
import { config } from "@/lib/config";
import { initials } from "@/lib/format";
import { signOut } from "@/lib/supabase";
import { toggleTheme } from "@/lib/theme";

type Item = { href: string; label: string };

const round = "grid size-11 shrink-0 place-items-center rounded-full";

/** Both icons are on the page and CSS shows the right one, because the server cannot know the choice. */
export function ThemeButton() {
  return (
    <button type="button" onClick={toggleTheme} aria-label="Switch between light and dark" title="Light or dark" className={round}>
      <span className="grid size-9 place-items-center rounded-full border border-field hover:border-ink">
        <Icon name="moon" className="dark:hidden" />
        <Icon name="sun" className="hidden dark:block" />
      </span>
    </button>
  );
}

function AccountButton({ settings }: { settings: string }) {
  const me = useMe();
  const { open, setOpen, box, trigger } = useMenu<HTMLDivElement>();
  const item = "flex min-h-11 w-full items-center px-4 text-left text-sm font-medium hover:bg-page";
  return (
    <div ref={box} className="relative">
      <button ref={trigger} type="button" aria-expanded={open} aria-label={`Account of ${me.full_name}`} onClick={() => setOpen(!open)} className={round}>
        <span className="grid size-9 place-items-center rounded-full bg-accent text-sm font-semibold text-on-accent">{initials(me.full_name)}</span>
      </button>
      {open && (
        <div className="absolute top-full right-0 z-20 mt-1 w-60 rounded-md border border-field bg-surface py-1 shadow-md">
          <p className="border-b border-line px-4 py-2.5 text-sm font-semibold break-words">{me.full_name}</p>
          <Link href={settings} onClick={() => setOpen(false)} className={item}>
            Account settings
          </Link>
          <button type="button" onClick={signOut} className={item}>
            Log out
          </button>
        </div>
      )}
    </div>
  );
}

/** The frame around every signed-in page: a side menu on wide screens, a bottom bar on phones. */
export function Shell({ title, items, settings, children }: { title: string; items: Item[]; settings: string; children: ReactNode }) {
  const pathname = usePathname();
  const { open: moreOpen, setOpen: setMoreOpen, box: moreBox, trigger: moreButton } = useMenu<HTMLElement>();
  const isCurrent = (href: string) => pathname === href || pathname.startsWith(`${href}/`);
  const pageName = [...items, { href: settings, label: "Account settings" }].find((item) => isCurrent(item.href))?.label ?? "";
  // Phones have room for five buttons.
  const first = items.length > 5 ? items.slice(0, 4) : items;
  const rest = items.slice(first.length);

  const current = "bg-accent font-semibold text-on-accent";
  const other = "text-side-muted hover:bg-side-ink/10 hover:text-side-ink";
  const link = (item: Item, look: string) => (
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
      <aside className="on-side no-print hidden border-r border-side-line bg-side text-side-ink md:block">
        <div className="sticky top-0 flex h-dvh flex-col gap-5 overflow-y-auto px-3 py-4">
          <div className="rounded-lg border border-side-line px-3 py-3">
            <p className="font-head leading-tight font-semibold break-words">{title}</p>
            <p className="mt-1 text-xs text-side-muted">{config.appName}</p>
          </div>
          <nav aria-label="Main" className="flex flex-col gap-1">
            {items.map((item) => link(item, "flex min-h-11 items-center gap-3 rounded-md px-3 text-sm"))}
          </nav>
        </div>
      </aside>

      <div className="flex min-w-0 flex-col">
        <header className="no-print sticky top-0 z-30 flex min-h-15 items-center justify-between gap-3 border-b border-line bg-surface px-4 py-1.5 md:px-8">
          <div className="min-w-0">
            <p className="truncate text-xs text-muted md:hidden">{title}</p>
            <p className="truncate font-head text-lg leading-tight font-semibold">{pageName}</p>
          </div>
          <div className="-mr-1 flex items-center gap-1">
            <ThemeButton />
            <AccountButton settings={settings} />
          </div>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 pt-5 pb-28 md:px-8 md:py-7">
          <TopTitle value={pageName}>{children}</TopTitle>
        </main>
        <nav
          ref={moreBox}
          aria-label="Main"
          className="on-side no-print fixed inset-x-0 bottom-0 z-10 flex gap-0.5 border-t border-side-line bg-side px-1 pt-1 pb-[max(0.25rem,env(safe-area-inset-bottom))] md:hidden"
        >
          {first.map((item) => link(item, bar))}
          {rest.length > 0 && (
            <>
              <button
                ref={moreButton}
                type="button"
                aria-expanded={moreOpen}
                onClick={() => setMoreOpen(!moreOpen)}
                className={`${bar} ${rest.some((item) => isCurrent(item.href)) ? current : other}`}
              >
                <Icon name="more" />
                More
              </button>
              {moreOpen && (
                <div className="absolute inset-x-0 bottom-full border-t border-side-line bg-side p-2">
                  {rest.map((item) => link(item, "flex min-h-12 items-center gap-3 rounded-md px-4 text-sm font-medium"))}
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
    <main className="mx-auto flex min-h-dvh w-full max-w-md flex-col justify-center gap-6 px-4 py-14">
      <div className="no-print absolute top-2 right-3">
        <ThemeButton />
      </div>
      <div>
        {gym ? lead : app}
        <h1 className="mt-1 text-[1.625rem] leading-tight font-semibold">{title}</h1>
        {note && <p className="mt-2 text-sm text-muted">{note}</p>}
      </div>
      <Card>{children}</Card>
      {gym && app}
    </main>
  );
}
