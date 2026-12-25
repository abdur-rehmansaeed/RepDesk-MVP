"use client";

import Link from "next/link";
import {
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
  useEffect,
  useId,
  useRef,
} from "react";

import { useAction } from "@/lib/hooks";

const LOOKS = {
  primary: "bg-accent text-white hover:bg-accent-dark",
  secondary: "border border-line bg-white text-ink hover:border-accent-line hover:bg-accent-soft",
  danger: "border border-red-200 bg-white text-red-700 hover:bg-red-50",
  plain: "text-accent-dark hover:bg-accent-soft",
};
type Look = keyof typeof LOOKS;

const buttonClass = (look: Look, extra = "") =>
  `inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4 text-sm font-semibold
   whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-55
   ${LOOKS[look]} ${extra}`;

export function Button({
  look = "primary",
  busy,
  className,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { look?: Look; busy?: boolean }) {
  return (
    <button type="button" {...rest} disabled={busy || rest.disabled} className={buttonClass(look, className)}>
      {busy ? "Please wait…" : children}
    </button>
  );
}

export function ButtonLink({ href, look = "primary", children }: { href: string; look?: Look; children: ReactNode }) {
  return (
    <Link href={href} className={buttonClass(look)}>
      {children}
    </Link>
  );
}

/** A button that runs one request and shows its error below. */
export function ActionButton({
  action,
  confirm,
  look = "secondary",
  className,
  children,
}: {
  action: () => Promise<unknown>;
  confirm?: string;
  look?: Look;
  className?: string;
  children: ReactNode;
}) {
  const { busy, error, run } = useAction();
  return (
    <span className="inline-flex flex-col gap-1">
      <Button look={look} className={className} busy={busy} onClick={() => (!confirm || window.confirm(confirm)) && run(action)}>
        {children}
      </Button>
      {error && <ErrorNote>{error.message}</ErrorNote>}
    </span>
  );
}

const inputClass =
  "min-h-11 w-full rounded-lg border border-line bg-white px-3 text-base disabled:bg-page disabled:text-muted";

function Labelled({ id, label, hint, children }: { id: string; label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children}
      {hint && <p className="text-sm text-muted">{hint}</p>}
    </div>
  );
}

type Extra = { label: string; hint?: ReactNode };

export function Field({ label, hint, className = "", ...rest }: InputHTMLAttributes<HTMLInputElement> & Extra) {
  const id = useId();
  return (
    <Labelled id={id} label={label} hint={hint}>
      <input id={id} {...rest} className={`${inputClass} ${className}`} />
    </Labelled>
  );
}

export function Select({ label, hint, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement> & Extra) {
  const id = useId();
  return (
    <Labelled id={id} label={label} hint={hint}>
      <select id={id} {...rest} className={inputClass}>
        {children}
      </select>
    </Labelled>
  );
}

export function TextArea({ label, hint, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement> & Extra) {
  const id = useId();
  return (
    <Labelled id={id} label={label} hint={hint}>
      <textarea id={id} rows={4} {...rest} className={`${inputClass} py-2`} />
    </Labelled>
  );
}

export function Check({ label, hint, ...rest }: InputHTMLAttributes<HTMLInputElement> & Extra) {
  return (
    <label className="flex min-h-11 items-start gap-3 py-2 text-sm">
      <input type="checkbox" {...rest} className="mt-0.5 size-5 shrink-0 accent-accent" />
      <span>
        <span className="font-medium">{label}</span>
        {hint && <span className="block text-muted">{hint}</span>}
      </span>
    </label>
  );
}

/** Collects its fields by name, runs one save at a time and shows the error above the button. */
export function Form({
  onSave,
  submit,
  children,
  onCancel,
  disabled,
}: {
  onSave: (values: Record<string, string>, form: FormData) => Promise<unknown>;
  submit: string;
  children: ReactNode;
  onCancel?: () => void;
  disabled?: boolean;
}) {
  const { busy, error, run } = useAction();
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const values: Record<string, string> = {};
        form.forEach((value, key) => {
          if (typeof value === "string") values[key] = value;
        });
        run(() => onSave(values, form));
      }}
    >
      {children}
      {error && <ErrorNote>{error.message}</ErrorNote>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={busy} disabled={disabled}>
          {submit}
        </Button>
        {onCancel && (
          <Button look="plain" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onClose={onClose}
      className="m-auto max-h-[92dvh] w-[min(34rem,calc(100vw-1.5rem))] overflow-y-auto rounded-2xl bg-white p-5 text-ink"
    >
      <div className="mb-4 flex items-start justify-between gap-4">
        <h2 id={id} className="text-lg font-semibold">
          {title}
        </h2>
        <button
          type="button"
          aria-label="Close"
          onClick={() => ref.current?.close()}
          className="-mt-2 -mr-2 grid size-11 shrink-0 place-items-center rounded-lg text-2xl leading-none text-muted hover:bg-page"
        >
          ×
        </button>
      </div>
      {children}
    </dialog>
  );
}

export function Page({ title, note, actions, children }: { title: string; note?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold tracking-tight break-words">{title}</h1>
          {note && <p className="mt-1 text-sm text-muted">{note}</p>}
        </div>
        {actions && <div className="no-print flex flex-wrap gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  );
}

export function Card({ title, actions, children }: { title?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="min-w-0 rounded-xl border border-line bg-white p-4 sm:p-5">
      {(title || actions) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          {title && <h2 className="font-semibold">{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

/** Rows that work at phone width: a title and note on the left, a value on the right. */
export function Rows({ children }: { children: ReactNode }) {
  return <ul className="divide-y divide-line">{children}</ul>;
}

export function Row({
  title,
  note,
  end,
  href,
  children,
}: {
  title: ReactNode;
  note?: ReactNode;
  end?: ReactNode;
  href?: string;
  children?: ReactNode;
}) {
  const body = (
    <>
      <span className="min-w-0 flex-1">
        <span className="block font-medium break-words">{title}</span>
        {note && <span className="block text-sm text-muted">{note}</span>}
      </span>
      {end && <span className="shrink-0 text-right text-sm tabular-nums">{end}</span>}
    </>
  );
  const look = "flex items-center gap-3 py-3";
  return (
    <li>
      {href ? (
        <Link href={href} className={`${look} -mx-2 rounded-lg px-2 hover:bg-accent-soft`}>
          {body}
        </Link>
      ) : (
        <div className={look}>{body}</div>
      )}
      {children && <div className="flex flex-wrap gap-2 pb-3">{children}</div>}
    </li>
  );
}

const TONES = {
  good: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  warn: "bg-amber-50 text-amber-900 ring-amber-200",
  bad: "bg-red-50 text-red-800 ring-red-200",
  info: "bg-sky-50 text-sky-800 ring-sky-200",
  quiet: "bg-page text-muted ring-line",
};
export type Tone = keyof typeof TONES;

export function Badge({ tone = "quiet", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-block rounded-md px-2 py-0.5 text-xs font-semibold whitespace-nowrap ring-1 ring-inset ${TONES[tone]}`}>
      {children}
    </span>
  );
}

export function Notice({ tone = "info", children }: { tone?: Tone; children: ReactNode }) {
  return <div className={`rounded-lg px-3 py-2.5 text-sm ring-1 ring-inset ${TONES[tone]}`}>{children}</div>;
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-800 ring-1 ring-red-200 ring-inset">
      {children}
    </p>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-muted">{children}</p>;
}

/** Shows loading and errors, then the data. */
export function Loaded<T>({
  from,
  children,
}: {
  from: { data?: T; error?: Error; reload: () => void };
  children: (data: T) => ReactNode;
}) {
  if (from.data !== undefined) return children(from.data);
  if (from.error) {
    return (
      <div className="flex flex-col items-start gap-3">
        <ErrorNote>{from.error.message}</ErrorNote>
        <Button look="secondary" onClick={from.reload}>
          Try again
        </Button>
      </div>
    );
  }
  return (
    <p role="status" className="py-6 text-center text-sm text-muted">
      Loading…
    </p>
  );
}

/** A temporary password. It is shown once, because nobody can look it up later. */
export function TempPassword({ name, login, password }: { name: string; login: string; password: string }) {
  return (
    <div className="flex flex-col gap-3">
      <Notice tone="warn">
        Write this down or show it to {name} now. It is shown only once, and stops working after 72 hours if unused.
      </Notice>
      <dl className="grid gap-3 rounded-lg bg-page p-4">
        <div>
          <dt className="text-sm text-muted">Signs in with</dt>
          <dd className="font-medium break-words">{login}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted">Temporary password</dt>
          <dd data-testid="temp-password" className="font-mono text-xl font-semibold tracking-wide">
            {password}
          </dd>
        </div>
      </dl>
      <p className="text-sm text-muted">They choose their own password when they first sign in.</p>
    </div>
  );
}

export function Tabs({ items, value, onChange }: { items: { value: string; label: string }[]; value: string; onChange: (value: string) => void }) {
  return (
    <div className="no-print -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
      <div className="flex w-max gap-1 rounded-lg bg-line/60 p-1">
        {items.map((item) => (
          <button
            key={item.value}
            type="button"
            aria-pressed={item.value === value}
            onClick={() => onChange(item.value)}
            className={`min-h-9 rounded-md px-3 text-sm font-medium whitespace-nowrap ${
              item.value === value ? "bg-white shadow-sm" : "text-muted hover:text-ink"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>
    </div>
  );
}
