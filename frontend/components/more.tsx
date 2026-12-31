"use client";

import Link from "next/link";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui";

type Item = { label: string; onClick: () => void } | { label: string; href: string };

const itemClass = "flex min-h-11 w-full items-center px-4 text-left text-sm font-medium hover:bg-page";

/** Closes on Escape, on a tap elsewhere and when the keyboard leaves it. */
export function useMenu<T extends HTMLElement>() {
  const [open, setOpen] = useState(false);
  const box = useRef<T>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (event: Event) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  return { open, setOpen, box, trigger };
}

/** The less used actions of a page, behind one button. */
export function More({ items }: { items: (Item | false | null | undefined)[] }) {
  const { open, setOpen, box, trigger } = useMenu<HTMLDivElement>();
  const [toRight, setToRight] = useState(false);
  const shown = items.filter((item): item is Item => !!item);
  const entry = (item: Item): ReactNode =>
    "href" in item ? (
      <Link href={item.href} className={itemClass}>
        {item.label}
      </Link>
    ) : (
      <button
        type="button"
        className={itemClass}
        onClick={() => {
          // A dialog gives the keyboard back to where it was, and this item is about to go.
          trigger.current?.focus();
          setOpen(false);
          item.onClick();
        }}
      >
        {item.label}
      </button>
    );
  return (
    <div ref={box} className="relative">
      <Button
        ref={trigger}
        look="secondary"
        aria-expanded={open}
        onClick={() => {
          // Near the left edge the list opens to the right, or it would leave the screen.
          setToRight(trigger.current!.getBoundingClientRect().right < 250);
          setOpen(!open);
        }}
      >
        More
      </Button>
      {open && (
        <ul className={`absolute top-full z-20 mt-1 w-56 rounded-md border border-field bg-surface py-1 shadow-md ${toRight ? "left-0" : "right-0"}`}>
          {shown.map((item) => (
            <li key={item.label}>{entry(item)}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
